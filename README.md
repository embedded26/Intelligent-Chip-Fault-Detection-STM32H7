# Intelligent Chip Fault Detection on STM32H7

[![CI](https://github.com/embedded26/Intelligent-Chip-Fault-Detection-STM32H7/actions/workflows/ci.yml/badge.svg)](https://github.com/embedded26/Intelligent-Chip-Fault-Detection-STM32H7/actions/workflows/ci.yml)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/embedded26/Intelligent-Chip-Fault-Detection-STM32H7/badge)](https://scorecard.dev/viewer/?uri=github.com/embedded26/Intelligent-Chip-Fault-Detection-STM32H7)

Finds faults on chips and circuit boards, such as missing or bent pins, scratches and cracks, with a small neural network that runs entirely inside the **STM32H747** of an STM32H747I-DISCO board.

> [!IMPORTANT]
> **This is not a finished inspection device.** The network is trained on photographs of circuit boards with real faults
> and of chips with generated faults. On chips it has never seen, it reports 328 of 696 pictures with a fault and, by
> mistake, 88 of 696 without one. **It is not proven on real faulty chips.** The program has run on an emulated
> STM32H747, not on a real one. The camera and display firmware is missing.

```
Camera ──▶ Preparation ──▶ Network, 8 bit ──▶ Evaluation ──▶ Display and log
 open       ready           ready              ready          log text ready
```

## Status

| Part | State |
|---|---|
| Image preparation: RGB565 frame to network input, scaled without distortion | Ready, tested on a PC and on an emulated STM32H747 |
| Evaluation: network output to faults with position, class and score | Ready, tested the same way |
| Log text for the serial port | Ready |
| Dataset layout and checker | Ready |
| Network, trained on public photographs of boards and chips | Ready. [Measured accuracy and limits](model/README.md) |
| Program for the chip, from RGB565 picture to list of faults | Ready, tested on an emulated STM32H747 |
| Proof on real faulty chips | Not done. There are no free pictures of them, so the faults on chips are generated |
| Drivers for camera and display | Missing |
| Run on a real board | Not done |

## Build and test

On Ubuntu 24.04:

```
sudo apt install gcc make python3 cppcheck gcc-arm-none-eabi libnewlib-arm-none-eabi \
    libstdc++-arm-none-eabi-newlib qemu-system-arm curl python3-venv
git clone https://github.com/embedded26/Intelligent-Chip-Fault-Detection-STM32H7.git
cd Intelligent-Chip-Fault-Detection-STM32H7
make test          # on the PC, with memory checks
make test-board    # the same C tests on an emulated STM32H747I-DISCO
make test-network  # the trained network on the emulated STM32H747I-DISCO
make test-target   # the same C tests on a second emulator, with another Cortex-M7 chip
make lib           # build/libcfd.a for the STM32H7
```

`make test-board` downloads [Renode](https://renode.io) to `.renode` on its first use. It runs the tests from the flash of
the STM32H747, with data in its 512 KB of AXI SRAM and the stack in its fast memory, and reads the result from USART1.
This shows that the library works with the chip's processor, memory map and serial port. It does **not** show speed: the
emulator has no caches, no real memory timing and no exact cycle count.

`make test-network` builds [TensorFlow Lite Micro](https://github.com/tensorflow/tflite-micro) with Arm's CMSIS-NN once
and then runs the whole program on two pictures. Every byte that the network returns must be the same as on a PC, and so
must the list of faults:

```
memory 498152 bytes
faulty fault bent 88% at 143,23 size 38x47
faulty fault bent 31% at 157,37 size 28x44
faulty faults 2
good faults 0
```

A second run changes one bit of the network in the flash. The program must notice it and refuse to work.

The tests of the library cover normal cases, wrong arguments, random network outputs, and a comparison with an independent version of the same steps in Python.

## Use the library

```c
#include "cfd/cfd.h"

cfd_letterbox_t box;
cfd_fault_t faults[16];
char line[64];

if (cfd_frame_contrast(frame, 640, 640, 480) < CFD_LOWEST_CONTRAST)
	return; /* covered lens or no light: not a good chip, but no picture */
cfd_letterbox_init(&box, 640, 480, 256, 256);
cfd_preprocess_rgb565(frame, 640, &box, input_quant, input, sizeof(input));
/* run the network here */
int32_t count = cfd_postprocess(&output, &box, (cfd_limits_t){0.5f, 0.45f, NULL}, faults, 16);
for (int32_t i = 0; i < count; i++) {
	cfd_format_fault(&faults[i], line, sizeof(line)); /* crack 87% at 120,64 size 32x18 */
}
```

The functions return a negative value for a wrong argument or a buffer that is too small. [`include/cfd/cfd.h`](include/cfd/cfd.h) describes each one, [docs/model-interface.md](docs/model-interface.md) describes the tensors.

## Structure

```
include/cfd/   public header
src/           library in C11, no heap, no dependencies
app/           program for the chip: picture, network, list of faults
model/         the network, its measured accuracy, two test pictures
training/      generated faults, training, conversion to 8 bits, measurement
tests/         tests for the PC, the emulated chip and the dataset checker
dataset/       class list and layout for your own chip images
tools/         check_dataset.py, download of the emulator, build of TensorFlow Lite Micro
docs/          network interface, memory use
```

## Next steps

1. Collect and label images of real faulty chips. `tools/check_dataset.py` checks them.
2. Train on them, and measure the accuracy on chips that were not used for training.
3. Write the drivers for camera and display.
4. Measure time and accuracy on a real board.

## Background

The topic comes from M.Tech research at VIT, in collaboration with an industry partner, on bringing AI-based inspection into automotive and industrial embedded systems.

## Licence

[MIT](LICENSE) for the code. The network and the pictures in `model/` are derived from VisA by
Amazon (CC BY 4.0) and from photographs in Open Images (CC BY 2.0). [`model/README.md`](model/README.md#source-of-the-data)
names the sources.

**Daksh Patel** · [LinkedIn](https://www.linkedin.com/in/daksh-patel-55b688180/)
