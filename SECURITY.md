# Security

Please [report a vulnerability privately](https://github.com/embedded26/Intelligent-Chip-Fault-Detection-STM32H7/security/advisories/new), with the file,
the steps and the effect. Do not open a public issue for it. You get an answer within 5 working days.

The library has no network interface. It checks all sizes and accepts any tensor content. It cannot
check that a pointer really leads to a buffer of the stated size. That is up to the caller.
