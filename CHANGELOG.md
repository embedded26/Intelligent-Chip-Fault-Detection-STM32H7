# Changelog

## 3.0.0 - 2026-12-30

### Added
- A network that finds missing and bent pins, scratches, cracks and molten spots. It is trained on real faults on circuit
  boards (VisA) and on generated faults on photographs of chips (Open Images), with its measured accuracy, limits and the
  complete training code.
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
- A release workflow that builds and signs everything for a version and leaves a draft, which a person reads and publishes. It can be rehearsed.
- CodeQL and a check of new dependencies on every pull request.
- Issue forms, also for results on real hardware, and release notes in `docs/releases/`.

### Changed
- The README states what exists and what is missing.
