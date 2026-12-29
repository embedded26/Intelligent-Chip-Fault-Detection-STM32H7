# Intelligent Chip Fault Detection on STM32H7

[![CI](https://github.com/embedded26/Intelligent-Chip-Fault-Detection-STM32H7/actions/workflows/ci.yml/badge.svg)](https://github.com/embedded26/Intelligent-Chip-Fault-Detection-STM32H7/actions/workflows/ci.yml)

Finds faults on chip packages, such as missing or bent pins, scratches and cracks, with a camera and a small neural network on an **STM32H747I-DISCO** board.

> [!IMPORTANT]
> **This is a part of the system, not a finished inspection device.** The C library around the network and the dataset checker work and are tested. There is no dataset, no trained network, no camera and display firmware, and no measured accuracy here yet.

```
Camera ──▶ Preparation ──▶ YOLO11, 8 bit ──▶ Evaluation ──▶ Display and log
 open       ready            open              ready          log text ready
```

## Status

| Part | State |
|---|---|
| Image preparation: RGB565 frame to network input, scaled without distortion | Ready, tested on a PC and on an emulated STM32H747 |
| Evaluation: network output to faults with position, class and score | Ready, tested the same way |
| Log text for the serial port | Ready |
| Dataset layout and checker | Ready |
| Dataset with labelled images | Missing |
| Trained and converted network | Missing. [First estimate](docs/model-interface.md#does-yolo11-fit-this-chip) of memory and speed |
| Firmware with camera, display and UART | Missing |
| Run on a real board | Not done |

## Build and test

On Ubuntu 24.04:

```
sudo apt install gcc make python3 cppcheck gcc-arm-none-eabi libnewlib-arm-none-eabi qemu-system-arm \
    curl python3-venv
git clone https://github.com/embedded26/Intelligent-Chip-Fault-Detection-STM32H7.git
cd Intelligent-Chip-Fault-Detection-STM32H7
make test          # on the PC, with memory checks
make test-board    # the same C tests on an emulated STM32H747I-DISCO
make test-target   # the same C tests on a second emulator, with another Cortex-M7 chip
make lib           # build/libcfd.a for the STM32H7
```

`make test-board` downloads [Renode](https://renode.io) to `.renode` on its first use. It runs the tests from the flash of
the STM32H747, with data in its 512 KB of AXI SRAM and the stack in its fast memory, and reads the result from USART1.
This shows that the library works with the chip's processor, memory map and serial port. It does **not** show speed: the
emulator has no caches, no real memory timing and no exact cycle count.

The tests cover normal cases, wrong arguments, random network outputs, and a comparison with an independent version of the same steps in Python.

## Use the library

```c
#include "cfd/cfd.h"

cfd_letterbox_t box;
cfd_fault_t faults[16];
char line[64];

cfd_letterbox_init(&box, 640, 480, 256, 256);
cfd_preprocess_rgb565(frame, 640, &box, input_quant, input, sizeof(input));
/* run the network here */
int32_t count = cfd_postprocess(&output, &box, (cfd_limits_t){0.5f, 0.45f}, faults, 16);
for (int32_t i = 0; i < count; i++) {
	cfd_format_fault(&faults[i], line, sizeof(line)); /* crack 87% at 120,64 size 32x18 */
}
```

The functions return a negative value for a wrong argument or a buffer that is too small. [`include/cfd/cfd.h`](include/cfd/cfd.h) describes each one, [docs/model-interface.md](docs/model-interface.md) describes the tensors.

## Structure

```
include/cfd/   public header
src/           library in C11, no heap, no dependencies
tests/         tests for the PC, the emulated chip and the dataset checker
dataset/       class list and required layout, no images
tools/         check_dataset.py, emulator download
docs/          network interface, memory and speed estimate
```

## Next steps

1. Collect and label images. `tools/check_dataset.py` checks them.
2. Train YOLO11n and measure the accuracy on chips that were not used for training.
3. Convert it with ST Edge AI, then measure memory and time on the board.
4. Write the firmware for camera, display and serial port.

## Background

The topic comes from M.Tech research at VIT, in collaboration with an industry partner, on bringing AI-based inspection into automotive and industrial embedded systems.

## Licence

[MIT](LICENSE). Ultralytics YOLO11, which is planned for training, is under AGPL-3.0 or a commercial licence. It is not part of this repository.

**Daksh Patel** · [LinkedIn](https://www.linkedin.com/in/daksh-patel-55b688180/)
