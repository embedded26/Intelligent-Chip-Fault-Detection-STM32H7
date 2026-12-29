# Changelog

## Unreleased

### Added
- A network that finds bent pins, melted spots, scratches and missing parts on circuit boards, trained on the public
  dataset VisA, with its measured accuracy, limits and the complete training code.
- A program for the STM32H747 that goes from an RGB565 picture to the list of faults with the memory inside the chip.
- `make test-network` runs it on an emulated STM32H747I-DISCO. All bytes must match the PC, and a damaged network file
  must be refused.
- The C tests also run on an emulated STM32H747I-DISCO, from the chip's own flash and memory.
- C library for the steps around the network: image preparation, evaluation of the network output, log
  text. No heap, about 3 KB of code on a Cortex-M7.
- Tests on a PC with memory checks, on an emulated Cortex-M7, and against an independent version in Python.
- Dataset layout, class list and a checker that finds label errors and chips that are in more than one part.
- Description of the network interface and of the memory use.
- Automatic checks, licence, security contact.

### Changed
- The README states what exists and what is missing.
