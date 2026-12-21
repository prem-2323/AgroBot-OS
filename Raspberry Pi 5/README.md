# Maize leaf classification on Raspberry Pi 5

Give the classifier a close-up photo of one maize leaf. If the model accepts the photo, it returns one of the eight conditions in `model.json`. The runner returns `no_maize_leaf` for a featureless frame or a maize-presence score below the validation threshold. It treats a frame as featureless when each resized color channel spans at most two intensity levels out of 255. The score applies to the whole image. A wide shot with several overlapping leaves is outside the tested use case.

## Run on the Pi

Copy this folder to a Pi 5 with **64-bit Raspberry Pi OS**. In a terminal opened inside the copied folder, run

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python classify.py /path/to/photo.jpg
```

To measure inference latency on your Pi, run

```bash
.venv/bin/python classify.py /path/to/photo.jpg --benchmark 50
```

The benchmark reports median and 95th-percentile latency after warm-up. It excludes model loading and photo decoding. The runner uses four CPU inference threads. You only need `classify.py`, `requirements.txt`, `model.json`, and `maize_leaf_int8.onnx` on the Pi. ARM64 Linux wheels are available for the CPU runtime. [ONNX Runtime Python guide](https://onnxruntime.ai/docs/get-started/with-python)

## Model and evaluation

The original MobileNetV2 supplies the shared features and eight condition scores. A second head learns maize presence from project images, bean leaves, and ordinary object photographs. Both heads run in one forward pass. The input is one 224 × 224 RGB image with ImageNet normalization. Convolution and linear-layer weights are quantized per channel using representative training images. [ONNX Runtime quantization guide](https://onnxruntime.ai/docs/performance/model-optimizations/quantization.html)

The build selects the maize-presence threshold on the quantized model's validation outputs. It uses the lower 0.5th percentile of maize scores, capped at 0.99, and raises the threshold if needed to keep each negative source's validation false accepts at or below 2%. The held-out counts in `evaluation.json` show how often a maize leaf is accepted, how often it is both accepted and correctly classified, and how often each negative source is rejected. These sources cover a limited range of objects and plant species. Field performance on grasses, other crops, distant leaves, soil, and tools needs local camera testing.

## Rebuild on a CUDA workstation

Keep this folder beside the original `model` and `Maize_Combined_Dataset` directories. Use a Python environment with CUDA-enabled PyTorch and matching torchvision, ONNX, ONNX Runtime, NumPy, and Pillow. Pass the same writable cache directory to both commands. On Windows the existing project environment is available at `..\..\.venv\Scripts\python.exe` when running from this folder.

```bash
python prepare_negatives.py /path/to/build-cache
python build_model.py /path/to/build-cache
```

The first command downloads the bean dataset and Imagenette and prepares the negative examples. The second extracts features and trains the maize-presence head on CUDA. It stops if CUDA is unavailable. Image decoding, model conversion, INT8 calibration, and deployment evaluation use the host CPU. The condition classifier retains its original learned weights. [AI Lab Makerere Beans](https://huggingface.co/datasets/AI-Lab-Makerere/beans) · [Imagenette](https://github.com/fastai/imagenette)
