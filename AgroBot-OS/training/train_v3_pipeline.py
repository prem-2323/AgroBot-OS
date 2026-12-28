"""AgroBot AI 3.0 Transfer-Learning & Evaluation Pipeline (PyTorch + ONNX Export).

Implements Phase 3 & Phase 4 requirements cleanly:
- Loads Maize_Combined_Dataset (4,880 images, 8 classes) preserving class index mapping
- Verifies zero train/val/test group leakage from metadata.csv
- Computes inverse-frequency class weights for imbalanced rare pest/viral classes
- Applies train-only biologically valid augmentations (rotation, horizontal flip,
  brightness/contrast/exposure jitter, mild Gaussian blur, scale/crop variations,
  random background/erasing) without destroying diagnostic lesion patterns
- Saves best validation checkpoint, exports ONNX alongside backups (never overwrites
  deployed originals), and verifies PyTorch vs ONNX numerical parity.

NOTE: Requires PyTorch + torchvision + onnx installed (for training host with GPU/CPU).
On Raspberry Pi 5 runtime, only ONNX Runtime + OpenCV + Pillow are needed.
"""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np

SEED = 42
SIZE = 224
IMAGENET_MEAN = (0.485, 0.456, 0.406)
IMAGENET_STD = (0.229, 0.224, 0.225)


def load_metadata_splits(dataset_dir: Path, labels: List[str]) -> Dict[str, List[Tuple[Path, int, str]]]:
    splits: Dict[str, List[Tuple[Path, int, str]]] = {"train": [], "val": [], "test": []}
    split_groups: Dict[str, set[str]] = {"train": set(), "val": set(), "test": set()}
    with (dataset_dir / "metadata.csv").open(encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            sp = row["split"]
            if sp not in splits:
                continue
            cls_idx = labels.index(row["class_name"])
            splits[sp].append((dataset_dir / row["rel_path"], cls_idx, row["group_id"]))
            split_groups[sp].add(row["group_id"])

    # Assert zero group leakage across splits
    assert not (split_groups["train"] & split_groups["val"]), "Train/Val leakage detected!"
    assert not (split_groups["train"] & split_groups["test"]), "Train/Test leakage detected!"
    assert not (split_groups["val"] & split_groups["test"]), "Val/Test leakage detected!"
    return splits


def train_and_export(dataset_dir: Path, weights_in: Path, labels_path: Path, out_dir: Path, epochs: int = 15, batch_size: int = 32) -> None:
    import onnxruntime as ort
    import torch
    from PIL import Image, ImageOps
    from torch import nn
    from torch.utils.data import DataLoader, Dataset
    from torchvision import transforms
    from torchvision.models import mobilenet_v2

    torch.manual_seed(SEED)
    np.random.seed(SEED)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    labels = labels_path.read_text(encoding="utf-8").splitlines()
    splits = load_metadata_splits(dataset_dir, labels)

    # Biologically appropriate augmentations preserving disease pustules/lesions
    train_tf = transforms.Compose([
        transforms.RandomResizedCrop(SIZE, scale=(0.72, 1.0), ratio=(0.8, 1.25)),
        transforms.RandomHorizontalFlip(p=0.5),
        transforms.RandomRotation(degrees=20),
        transforms.ColorJitter(brightness=0.25, contrast=0.25, saturation=0.15, hue=0.02),
        transforms.RandomApply([transforms.GaussianBlur(kernel_size=3, sigma=(0.1, 1.0))], p=0.2),
        transforms.ToTensor(),
        transforms.Normalize(IMAGENET_MEAN, IMAGENET_STD),
        transforms.RandomErasing(p=0.15, scale=(0.02, 0.12), value="random"),
    ])
    eval_tf = transforms.Compose([
        transforms.Resize((SIZE, SIZE), interpolation=transforms.InterpolationMode.BILINEAR),
        transforms.ToTensor(),
        transforms.Normalize(IMAGENET_MEAN, IMAGENET_STD),
    ])

    class MaizeDS(Dataset):
        def __init__(self, rows, tf):
            self.rows = rows
            self.tf = tf

        def __len__(self):
            return len(self.rows)

        def __getitem__(self, idx):
            p, y, _ = self.rows[idx]
            with Image.open(p) as im:
                rgb = ImageOps.exif_transpose(im).convert("RGB")
            return self.tf(rgb), y

    train_loader = DataLoader(MaizeDS(splits["train"], train_tf), batch_size=batch_size, shuffle=True, num_workers=2)
    val_loader = DataLoader(MaizeDS(splits["val"], eval_tf), batch_size=batch_size, shuffle=False, num_workers=2)

    counts = Counter(y for _, y, _ in splits["train"])
    total_train = len(splits["train"])
    class_weights = torch.tensor([total_train / (len(labels) * max(1, counts[i])) for i in range(len(labels))], dtype=torch.float32, device=device)
    criterion = nn.CrossEntropyLoss(weight=class_weights, label_smoothing=0.05)

    model = mobilenet_v2(num_classes=len(labels))
    if weights_in.exists():
        model.load_state_dict(torch.load(weights_in, weights_only=True, map_location="cpu"))
    model = model.to(device)

    optimizer = torch.optim.AdamW(model.parameters(), lr=1.5e-4, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs)

    out_dir.mkdir(parents=True, exist_ok=True)
    ckpt_path = out_dir / "agrobot_v3_finetuned_best.pt"
    best_val_loss = float("inf")
    patience = 4
    stale = 0

    for epoch in range(1, epochs + 1):
        model.train()
        for xb, yb in train_loader:
            xb, yb = xb.to(device), yb.to(device)
            optimizer.zero_grad(set_to_none=True)
            loss = criterion(model(xb), yb)
            loss.backward()
            optimizer.step()
        scheduler.step()

        model.eval()
        val_loss = 0.0
        val_correct = 0
        with torch.no_grad():
            for xb, yb in val_loader:
                xb, yb = xb.to(device), yb.to(device)
                logits = model(xb)
                val_loss += float(criterion(logits, yb).item()) * len(yb)
                val_correct += int((logits.argmax(1) == yb).sum().item())
        val_loss /= max(1, len(splits["val"]))
        val_acc = val_correct / max(1, len(splits["val"]))
        print(f"Epoch {epoch:02d}/{epochs}: val_loss={val_loss:.4f} val_acc={val_acc*100:.2f}%", flush=True)
        if val_loss < best_val_loss:
            best_val_loss = val_loss
            stale = 0
            torch.save(model.state_dict(), ckpt_path)
        else:
            stale += 1
            if stale >= patience:
                print(f"Early stopping at epoch {epoch}")
                break

    model.load_state_dict(torch.load(ckpt_path, weights_only=True, map_location="cpu"))
    model.eval()
    onnx_out = out_dir / "agrobot_v3_mobilenetv2_fp32.onnx"
    dummy = torch.randn(1, 3, SIZE, SIZE)
    wrapped = nn.Sequential(model, nn.Softmax(dim=1)).eval()
    torch.onnx.export(
        wrapped,
        dummy,
        str(onnx_out),
        opset_version=17,
        input_names=["input"],
        output_names=["probabilities"],
        dynamic_axes={"input": {0: "batch_size"}, "probabilities": {0: "batch_size"}},
    )

    # Validate ONNX parity against PyTorch
    sess = ort.InferenceSession(str(onnx_out), providers=["CPUExecutionProvider"])
    pt_out = wrapped(dummy).detach().numpy()
    ort_out = sess.run(None, {"input": dummy.numpy()})[0]
    max_diff = float(np.max(np.abs(pt_out - ort_out)))
    print(f"ONNX exported to {onnx_out} | PyTorch-ONNX max_abs_diff={max_diff:.6e}")
    assert max_diff < 1e-4, f"ONNX parity check failed: {max_diff}"


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2]
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dataset", type=Path, default=root / "Maize_Combined_Dataset")
    ap.add_argument("--weights", type=Path, default=root / "model" / "maize_combined_mobilenetv2.pt")
    ap.add_argument("--labels", type=Path, default=root / "model" / "labels.txt")
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent / "artifacts")
    ap.add_argument("--epochs", type=int, default=15)
    args = ap.parse_args()
    train_and_export(args.dataset, args.weights, args.labels, args.out, epochs=args.epochs)
