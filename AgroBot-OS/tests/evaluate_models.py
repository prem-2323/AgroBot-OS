"""Recheck model artifacts and dataset integrity without changing the original files."""
import argparse
import csv
import hashlib
import json
import platform
import time
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "Maize_Combined_Dataset"
LABELS = (ROOT / "model" / "labels.txt").read_text().splitlines()
INT8 = ROOT / "AgroBot-OS" / "models"


def image_tensor(path):
    with Image.open(path) as source:
        rgb = ImageOps.exif_transpose(source).convert("RGB").resize((224, 224), Image.Resampling.BILINEAR)
        pixels = np.asarray(rgb, dtype=np.float32) / 255
    mean = np.array([.485, .456, .406], dtype=np.float32)
    std = np.array([.229, .224, .225], dtype=np.float32)
    return np.ascontiguousarray(((pixels - mean) / std).transpose(2, 0, 1)[None])


def session(path):
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    options.inter_op_num_threads = 1
    return ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])


def benchmark(model, tensor, runs):
    input_name = model.get_inputs()[0].name
    for _ in range(5):
        model.run(None, {input_name: tensor})
    samples = []
    for _ in range(runs):
        start = time.perf_counter()
        model.run(None, {input_name: tensor})
        samples.append((time.perf_counter() - start) * 1000)
    return {"median_ms": round(float(np.median(samples)), 2),
            "p95_ms": round(float(np.percentile(samples, 95)), 2), "runs": runs}


def main(runs):
    with (DATASET / "metadata.csv").open(encoding="utf-8-sig") as file:
        rows = list(csv.DictReader(file))
    mismatches = [row["rel_path"] for row in rows
                  if hashlib.sha256((DATASET / row["rel_path"]).read_bytes()).hexdigest() != row["sha256"]]
    test = [row for row in rows if row["split"] == "test"]
    baseline = session(ROOT / "model" / "agrobot_v2_mobilenetv2_fp32.onnx")
    leaf = session(INT8 / "maize_leaf_int8.onnx")
    threshold = json.loads((INT8 / "model.json").read_text())["leaf_threshold"]
    results = {"images": len(test), "original_correct": 0, "int8_accepted": 0, "int8_correct": 0,
               "runtime_accepted": 0, "runtime_correct": 0, "runtime_uncertain": 0}
    for row in test:
        tensor = image_tensor(DATASET / row["rel_path"])
        label = LABELS.index(row["class_name"])
        original = baseline.run(None, {baseline.get_inputs()[0].name: tensor})[0][0]
        conditions, presence = leaf.run(None, {leaf.get_inputs()[0].name: tensor})
        probs = conditions[0]
        results["original_correct"] += int(original.argmax() == label)
        accepted = presence.item() >= threshold
        results["int8_accepted"] += int(accepted)
        results["int8_correct"] += int(accepted and probs.argmax() == label)
        if accepted and probs.max() >= .65:
            results["runtime_accepted"] += 1
            results["runtime_correct"] += int(probs.argmax() == label)
        elif accepted:
            results["runtime_uncertain"] += 1
    tensor = image_tensor(DATASET / test[0]["rel_path"])
    print(json.dumps({"verified_images": len(rows), "sha256_mismatches": mismatches,
                      "holdout": results, "benchmark": {"host": platform.platform(),
                      "runtime": ort.__version__, "threads": 4,
                      "original": benchmark(baseline, tensor, runs),
                      "int8": benchmark(leaf, tensor, runs)}}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=30)
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs must be positive")
    main(args.runs)
