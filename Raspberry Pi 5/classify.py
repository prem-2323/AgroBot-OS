"""Classify a close-up photograph with the Raspberry Pi ONNX model."""
import argparse
import json
import time
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps

HERE = Path(__file__).resolve().parent
SIZE = 224
MEAN = np.array([0.485, 0.456, 0.406], np.float32)
STD = np.array([0.229, 0.224, 0.225], np.float32)


def image_tensor(path):
    with Image.open(path) as source:
        rgb = ImageOps.exif_transpose(source).convert("RGB")
        rgb = rgb.resize((SIZE, SIZE), Image.Resampling.BILINEAR)
        pixels = np.asarray(rgb, dtype=np.float32) / 255.0
    return np.ascontiguousarray(((pixels - MEAN) / STD).transpose(2, 0, 1))


def open_session(path, threads=4):
    options = ort.SessionOptions()
    options.intra_op_num_threads = threads
    options.inter_op_num_threads = 1
    return ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])


def classify(session, config, tensor):
    # A frame with no visible structure cannot support a condition prediction.
    channel_ranges = np.ptp(tensor, axis=(1, 2)) * STD
    if channel_ranges.max() <= 2 / 255:
        return {"status": "no_maize_leaf", "reason": "featureless_frame"}
    conditions, leaf = session.run(None, {"image": tensor[None]})
    score = float(leaf.item())
    result = {"maize_leaf_score": round(score, 5)}
    if score < config["leaf_threshold"]:
        return {"status": "no_maize_leaf", **result}
    index = int(conditions[0].argmax())
    return {"status": "maize_leaf", "condition": config["classes"][index],
            "condition_score": round(float(conditions[0, index]), 5), **result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--benchmark", type=int, default=0, metavar="RUNS",
                        help="time repeated inference calls on this device after warm-up")
    args = parser.parse_args()
    if args.benchmark < 0:
        parser.error("--benchmark must be zero or positive")
    config = json.loads((HERE / "model.json").read_text())
    session = open_session(HERE / config["model"])
    tensor = image_tensor(args.image)
    result = classify(session, config, tensor)
    if args.benchmark:
        for _ in range(5):
            classify(session, config, tensor)
        times = []
        for _ in range(args.benchmark):
            start = time.perf_counter()
            classify(session, config, tensor)
            times.append((time.perf_counter() - start) * 1000)
        result["inference_ms_median"] = round(float(np.median(times)), 2)
        result["inference_ms_p95"] = round(float(np.percentile(times, 95)), 2)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
