# Intelligent Chip Fault Detection on STM32H7

> [!IMPORTANT]
> **Status: design outline.** This repository contains only this README. No source code, dataset, trained model, firmware or test results are published here yet, so nothing below can be built or run from this repository. The text describes the intended design.

A design for visual detection of chip and package defects using a **YOLOv11** object-detection model on the **STM32H747I-DISCO** board.

The topic comes from M.Tech research at VIT, in collaboration with an industry partner, on bringing AI-based inspection into automotive and industrial embedded systems.

## Overview

Manual visual inspection of chips is slow and inconsistent. The plan is to train a lightweight YOLOv11 detector on images of good and faulty chips, then quantize it for a dual-core Cortex-M7/M4 microcontroller so that inspection can run at the edge without a PC or GPU. Whether the model fits the memory and speed limits of this chip has not been shown yet.

```
Camera ──▶ Frame capture (DCMI) ──▶ Pre-processing ──▶ YOLOv11 (int8) ──▶ Post-processing (NMS) ──▶ LCD overlay + UART log
```

## Target hardware

| Item | Details |
|---|---|
| Board | STM32H747I-DISCO (Cortex-M7 @ 480 MHz + Cortex-M4) |
| Camera | Camera module on the DCMI interface |
| Display | On-board 4" LCD for bounding-box overlay |
| Debug | ST-LINK, UART logging |

## Planned software stack

- **Training:** Python, Ultralytics YOLOv11, custom labelled dataset
- **Model conversion:** ONNX → int8 quantization → STM32Cube.AI (X-CUBE-AI)
- **Firmware:** Embedded C, STM32CubeIDE, HAL drivers for DCMI, LTDC and UART

## Planned repository structure

None of these folders exist yet.

```
├── dataset/        # dataset description and label format (images not included)
├── training/       # training and export scripts
├── model/          # exported and quantized model files
├── firmware/       # STM32CubeIDE project
└── docs/           # block diagram and test notes
```

## What is needed first

1. A labelled dataset, or a description of one that others can obtain.
2. A trained model with accuracy measured on held-out images.
3. A memory and latency budget for the STM32H747, then measurements on the board.

Setup instructions will be added with the source.

## Intended fault classes

Examples: missing pins, bent pins, surface scratches, cracks, misalignment.

## Author

**Daksh Patel** · [LinkedIn](https://www.linkedin.com/in/daksh-patel-55b688180/)
