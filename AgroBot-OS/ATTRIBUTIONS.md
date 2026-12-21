# Third-Party Licenses & Dataset Attributions

## Software & Libraries

- **React & React DOM** (MIT License) — Frontend UI framework
- **Vite & TypeScript** (MIT / Apache-2.0 License) — Frontend build & type system
- **Lucide React** (ISC License) — UI iconography
- **Recharts** (MIT License) — Telemetry and dataset visualization charts
- **FastAPI & Starlette** (MIT / BSD-3-Clause) — Local edge API server
- **Uvicorn** (BSD-3-Clause) — ASGI server
- **ONNX Runtime** (MIT License) — Offline local model inference
- **OpenCV (opencv-python-headless)** (Apache-2.0 License) — Image processing
- **PySerial** (BSD-3-Clause) — USB serial communication with ESP32
- **psutil** (BSD-3-Clause) — Host telemetry metrics
- **ESP32 Arduino Core** (LGPL-2.1) — Microcontroller firmware target

## AI Model & Dataset Attribution

- **Base Architecture**: MobileNetV2 (Sandler et al., CVPR 2018, Apache-2.0 / ImageNet pretrained weights)
- **Maize Combined Dataset (4,880 images, 8 classes)**: Compiled from agricultural maize leaf disease and pest image collections (`Common_Rust`, `Fall_Armyworm`, `Grasshopper`, `Healthy`, `Leaf_Beetle`, `Leaf_Blight`, `Leaf_Spot`, `Maize_Streak_Virus`) with deduplication, corruption filtering, and held-out split verification documented in `Maize_Combined_Dataset/DATASET_SUMMARY_REPORT.md`.
- **Non-Maize Rejection Samples**: Bean leaf and everyday background test sets used strictly for out-of-distribution rejection verification in `resources/model_information.json`.
