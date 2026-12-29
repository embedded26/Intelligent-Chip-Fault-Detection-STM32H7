# Changelog

## Unreleased

### Added
- The C tests also run on an emulated STM32H747I-DISCO, from the chip's own flash and memory.
- C library for the steps around the network: image preparation, evaluation of the network output, log
  text. No heap, about 3 KB of code on a Cortex-M7.
- Tests on a PC with memory checks, on an emulated Cortex-M7, and against an independent version in Python.
- Dataset layout, class list and a checker that finds label errors and chips that are in more than one part.
- Description of the network interface, with a first estimate of memory and speed.
- Automatic checks, licence, security contact.

### Changed
- The README states what exists and what is missing.
