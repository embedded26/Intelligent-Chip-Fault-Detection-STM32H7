# Intelligent Chip Fault Detection on STM32H7

Real-time visual detection of chip and package defects using a **YOLOv11** object-detection model deployed on the **STM32H747I-DISCO** board.

Developed as part of M.Tech research at VIT, in collaboration with an industry partner, to bring AI-based inspection into automotive and industrial embedded systems.

## Overview

Manual visual inspection of chips is slow and inconsistent. This project trains a lightweight YOLOv11 detector on images of good and faulty chips, then quantizes and deploys it on a dual-core Cortex-M7/M4 microcontroller so that inspection runs at the edge without a PC or GPU.

```
Camera ──▶ Frame capture (DCMI) ──▶ Pre-processing ──▶ YOLOv11 (int8) ──▶ Post-processing (NMS) ──▶ LCD overlay + UART log
```

## Hardware

| Item | Details |
|---|---|
| Board | STM32H747I-DISCO (Cortex-M7 @ 480 MHz + Cortex-M4) |
| Camera | Camera module on the DCMI interface |
| Display | On-board 4" LCD for bounding-box overlay |
| Debug | ST-LINK, UART logging |

## Software stack

- **Training:** Python, Ultralytics YOLOv11, custom labelled dataset
- **Model conversion:** ONNX → int8 quantization → STM32Cube.AI (X-CUBE-AI)
- **Firmware:** Embedded C, STM32CubeIDE, HAL drivers for DCMI, LTDC and UART

## Repository structure

```
├── dataset/        # dataset description and label format (images not included)
├── training/       # training and export scripts
├── model/          # exported and quantized model files
├── firmware/       # STM32CubeIDE project
└── docs/           # block diagram and test notes
```

## Getting started

1. **Train** – run the scripts in `training/` to train and export the model to ONNX.
2. **Quantize and convert** – import the ONNX model into STM32Cube.AI and generate the C code.
3. **Build and flash** – open `firmware/` in STM32CubeIDE, build and flash via ST-LINK.
4. **Run** – point the camera at the chip; detections are drawn on the LCD and logged over UART.

## Fault classes

Examples: missing pins, bent pins, surface scratches, cracks, misalignment. The class list is defined in `training/` and can be extended.

## Status

Active development. Next steps include improving accuracy on small defects and measuring latency and memory use on target.

## Author

**Daksh Patel** · [LinkedIn](https://www.linkedin.com/in/daksh-patel-55b688180/)
