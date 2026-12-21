# AgroBotProject · AgroBot OS 2.0

AgroBot is a supervised agricultural rover prototype combining Raspberry Pi edge AI, an ESP32 actuator controller and a responsive browser console. This repository contains the software and the original maize model evidence for the BIRAC E-YUVA Fellowship evaluation.

![AgroBot OS overview](AgroBot-OS/docs/screenshots/overview.png)

## Run on a Windows laptop

```powershell
powershell -ExecutionPolicy Bypass -File .\AgroBot-OS\start.ps1 -Install
```

Open http://localhost:8000. The launcher uses simulation, with real ONNX inference for uploaded leaf images and physical serial/relay outputs disabled.

## Repository

| Directory | Contents |
|---|---|
| AgroBot-OS | Product console, backend, firmware, tests, deployment and submission documentation |
| Maize_Combined_Dataset | 4,880 labelled images; metadata and original evaluation reports |
| model | Original MobileNetV2 weights and FP32 ONNX artifact |
| Raspberry Pi 5 | Standalone INT8 classifier, build script and evaluation artifacts |

The reproduced maize-only held-out accuracies are 93.03% FP32 and 91.67% INT8. Physical rover acceptance is subject to the bench checklist.

[Product README](AgroBot-OS/README.md) · [Submission report](AgroBot-OS/SUBMISSION_REPORT.md) · [AI model report](AgroBot-OS/AI_MODEL_REPORT.md) · [Test report](AgroBot-OS/TEST_REPORT.md) · [Demo guide](AgroBot-OS/DEMO_GUIDE.md) · [Hardware setup](AgroBot-OS/HARDWARE_SETUP.md)
