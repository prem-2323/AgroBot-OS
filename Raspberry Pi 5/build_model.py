"""Train the maize-presence head on CUDA, quantize, and evaluate the Pi model."""
import argparse
import csv
import json
import random
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import torch
from onnxruntime.quantization import CalibrationDataReader, QuantFormat, QuantType, quantize_static
from onnxruntime.quantization.shape_inference import quant_pre_process
from torch import nn
from torchvision.models import mobilenet_v2

from classify import HERE, SIZE, image_tensor, open_session

ROOT = HERE.parent
SEED = 42


class LeafModel(nn.Module):
    def __init__(self, classes):
        super().__init__()
        base = mobilenet_v2(num_classes=len(classes))
        state = torch.load(ROOT / "model/maize_combined_mobilenetv2.pt",
                           weights_only=True, map_location="cpu")
        base.load_state_dict(state)
        self.features = base.features.requires_grad_(False)
        self.conditions = base.classifier[1].requires_grad_(False)
        self.presence = nn.Sequential(nn.Linear(base.last_channel, 64), nn.ReLU(),
                                      nn.Dropout(0.2), nn.Linear(64, 1))

    def embed(self, batch):
        return self.features(batch).mean((2, 3))

    def forward(self, batch):
        features = self.embed(batch)
        return self.conditions(features).softmax(1), self.presence(features).sigmoid()


def read_splits(cache, classes):
    splits = defaultdict(list)
    data = ROOT / "Maize_Combined_Dataset"
    with (data / "metadata.csv").open(encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            splits[row["split"]].append((data / row["rel_path"], classes.index(row["class_name"]), "maize"))
    with (cache / "negatives.csv").open() as f:
        for row in csv.DictReader(f):
            splits[row["split"]].append((cache / row["path"], -1, row["source"]))
    return splits


def cuda_features(model, rows):
    chunks = []
    with torch.no_grad(), ThreadPoolExecutor(6) as pool:
        for start in range(0, len(rows), 32):
            arrays = list(pool.map(image_tensor, [r[0] for r in rows[start:start + 32]]))
            images = torch.from_numpy(np.stack(arrays)).cuda()
            chunks.append(model.embed(images))
    return torch.cat(chunks)


def train(model, splits):
    features = cuda_features(model, splits["train"])
    val_features = cuda_features(model, splits["val"])
    targets = torch.tensor([r[1] >= 0 for r in splits["train"]], device="cuda").float()[:, None]
    val_targets = torch.tensor([r[1] >= 0 for r in splits["val"]], device="cuda").float()[:, None]
    optimizer = torch.optim.AdamW(model.presence.parameters(), lr=0.001)
    loss_fn = nn.BCEWithLogitsLoss()
    best_loss = float("inf")
    for epoch in range(30):
        model.presence.train()
        for idx in torch.randperm(len(features), device="cuda").split(128):
            optimizer.zero_grad(set_to_none=True)
            loss_fn(model.presence(features[idx]), targets[idx]).backward()
            optimizer.step()
        model.presence.eval()
        with torch.no_grad():
            loss = loss_fn(model.presence(val_features), val_targets).item()
        if loss < best_loss:
            best_loss = loss
            best_epoch = epoch
            best = {k: v.detach().clone() for k, v in model.presence.state_dict().items()}
        elif epoch - best_epoch >= 5:
            break
    model.presence.load_state_dict(best)
    return best_epoch + 1


class Calibration(CalibrationDataReader):
    def __init__(self, rows):
        groups = defaultdict(list)
        for path, label, source in rows:
            groups[(label, source)].append(path)
        rng = random.Random(SEED)
        paths = []
        for group in groups.values():
            paths.extend(rng.sample(sorted(group), min(16, len(group))))
        self.paths = iter(paths)

    def get_next(self):
        path = next(self.paths, None)
        return None if path is None else {"image": image_tensor(path)[None]}


def predict(path, rows):
    session = open_session(path)
    conditions, scores = [], []
    for row in rows:
        condition, score = session.run(None, {"image": image_tensor(row[0])[None]})
        conditions.append(int(condition.argmax()))
        scores.append(score.item())
    return np.array(conditions), np.array(scores)


def threshold_for(rows, scores):
    # Prefer rejection while retaining 99.5% of validation maize where possible.
    # Cap the positive-derived threshold before sigmoid saturation.
    sources = np.array([r[2] for r in rows])
    positive_floor = np.quantile(scores[sources == "maize"], 0.005, method="lower")
    thresholds = [min(0.99, float(positive_floor))]
    for source in sorted(set(sources) - {"maize"}):
        values = np.sort(scores[sources == source])[::-1]
        thresholds.append(float(np.nextafter(values[int(0.02 * len(values))], np.inf)))
    return max(thresholds)


def metrics(rows, pred, scores, threshold):
    y = np.array([r[1] for r in rows])
    positive = y >= 0
    accepted = scores >= threshold
    sources = np.array([r[2] for r in rows])
    negatives = {}
    for source in sorted(set(sources) - {"maize"}):
        mask = sources == source
        negatives[source] = {"rejected": int((mask & ~accepted).sum()), "total": int(mask.sum())}
    return {"maize_count": int(positive.sum()), "maize_accepted": int((positive & accepted).sum()),
            "condition_correct_before_rejection": int((positive & (y == pred)).sum()),
            "maize_accepted_and_correct": int((positive & accepted & (y == pred)).sum()),
            "non_maize": negatives}


def main(cache):
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA GPU required for training.")
    torch.manual_seed(SEED)
    classes = (ROOT / "model/labels.txt").read_text().splitlines()
    model = LeafModel(classes).cuda().eval()
    splits = read_splits(cache, classes)
    print("Training on", torch.cuda.get_device_name(), {k: len(v) for k, v in splits.items()}, flush=True)
    epoch = train(model, splits)
    raw = cache / "leaf.fp32.onnx"
    preprocessed = cache / "leaf.prepared.onnx"
    output = HERE / "maize_leaf_int8.onnx"
    torch.onnx.export(model.eval(), torch.zeros(1, 3, SIZE, SIZE, device="cuda"), str(raw),
                      opset_version=17, input_names=["image"], output_names=["conditions", "maize_leaf"])
    print("Quantizing convolutions and linear layers", flush=True)
    quant_pre_process(str(raw), str(preprocessed), skip_optimization=True, skip_symbolic_shape=True)
    quantize_static(str(preprocessed), str(output), Calibration(splits["train"]),
                    quant_format=QuantFormat.QDQ, activation_type=QuantType.QInt8,
                    weight_type=QuantType.QInt8, per_channel=True, op_types_to_quantize=["Conv", "Gemm"])
    print("Calibrating leaf decision on validation images", flush=True)
    val_pred, val_scores = predict(output, splits["val"])
    threshold = threshold_for(splits["val"], val_scores)
    config = {"model": output.name, "classes": classes, "leaf_threshold": threshold}
    print("Evaluating exported model on held-out images", flush=True)
    test_pred, test_scores = predict(output, splits["test"])
    report = {"training_gpu": torch.cuda.get_device_name(), "selected_epoch": epoch,
              "fp32_bytes": raw.stat().st_size, "int8_bytes": output.stat().st_size,
              "validation": metrics(splits["val"], val_pred, val_scores, threshold),
              "test": metrics(splits["test"], test_pred, test_scores, threshold)}
    (HERE / "model.json").write_text(json.dumps(config, indent=2) + "\n")
    (HERE / "evaluation.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    main(parser.parse_args().cache)
