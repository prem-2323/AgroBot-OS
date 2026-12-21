# AI model report

## Verified original evaluation

| Metric | MobileNetV2 FP32 | INT8 dual-head |
|---|---:|---:|
| Maize-only held-out count | 732 | 732 |
| Correct before additional 2.0 confidence filtering | 681 | 671 |
| Accuracy | 93.03% | 91.67% |
| Original reported macro F1 | 92.45% | — |
| Original reported weighted F1 | 93.17% | — |
| ONNX file size | 8,915,168 bytes | 2,747,016 bytes |

The original report records 93.03% accuracy, 0.2129 loss, and baseline precision, recall and F1 for all eight conditions. The INT8 build report records 732/732 maize accepted, 671 correctly classified, 128/128 bean leaf images rejected and 395/400 everyday images rejected. Its confusion matrix includes 732 maize and 528 non-maize examples; the 91.67% figure refers to maize-only classification/rejection, not the full 1,260-image set.

Both original ONNX artifacts were loaded on the Windows host and evaluated again on all 732 held-out maize images with the project's 224×224 RGB and ImageNet preprocessing. Results reproduced 681 and 671 correct predictions respectively. The packaged INT8 files in the two deployment folders were byte-identical. Original model artifacts are retained.

## OS 2.0 uncertainty handling

The maize-presence threshold (0.11861196160316467) is the original validation-selected threshold. Featureless frames are rejected. For an accepted maize image, the runtime applies a configurable 0.65 condition-confidence threshold and exposes the top three class scores. Below that threshold the result is uncertain and receives no disease label or automatic water action.

A local held-out check at this default policy produced 691 accepted images, 41 uncertain images, zero maize-presence rejections and 646 correct among accepted images (93.49%). Coverage was 691/732 (94.40%). These are descriptive held-out results; the new default threshold has not been calibrated on field data.

## Input and output tensor verification

- Both model inputs: float32, RGB, channel-first [batch, 3, 224, 224], ImageNet mean/std, EXIF orientation correction.
- FP32 input name: input; output probabilities [batch,8].
- INT8 input name: image, fixed batch 1; outputs conditions [1,8] and maize_leaf [1,1].
- ONNX Runtime CPU provider, four intra-op threads, one inter-op thread; quantized internal model operations.

## Recorded local CPU benchmark

| File | Median | P95 | Runs |
|---|---:|---:|---:|
| FP32 baseline | 4.24 ms | 5.53 ms | 30 |
| INT8 dual head | 9.43 ms | 11.05 ms | 30 |

Measured on the Windows laptop with ONNX Runtime 1.32.0 using one preprocessed held-out image and five warm-up runs. Model loading and decoding were excluded. The smaller INT8 model was slower on this host; Raspberry Pi latency remains a physical-device measurement. The dashboard reports actual per-frame inference latency for recorded inspections.

## Dataset

4,880 images, eight labels, 3,415 training, 733 validation and 732 test. All image hashes were compared against metadata and matched, including one JPEG with .jpeg extension. No metadata group spans splits. Eighteen near-duplicate pairs and six conflicting-label review entries were reported by the dataset preparation; eight images were excluded. Rare classes have small support. The original dataset reports, confusion matrices and model evaluation JSON are retained alongside the project. The dashboard packages representative held-out sample images and copies of the two confusion matrices in resources/.

The baseline model covers image-level classification, not lesion localization. Grad-CAM requires suitable spatial activations and gradients from a differentiable model and is unavailable from the deployed INT8 inference graph. New model training was unnecessary to reproduce the benchmark; no unsupported field performance is claimed.

## Source artifacts

- ../Maize_Combined_Dataset/DATASET_SUMMARY_REPORT.md
- ../Maize_Combined_Dataset/model_evaluation_report.md and test_confusion_matrix.png
- ../Raspberry Pi 5/evaluation.json, model.json and classification_confusion_matrix.png
- resources/model_information.json contains derived local test and benchmark data.

## Reproduce the local check

From the full repository with the project environment installed, run `AgroBot-OS/.venv/Scripts/python.exe AgroBot-OS/tests/evaluate_models.py` on Windows (or the corresponding virtual environment Python on Linux). The script prints image SHA verification, held-out counts and CPU timing. It reads both models and the dataset.
