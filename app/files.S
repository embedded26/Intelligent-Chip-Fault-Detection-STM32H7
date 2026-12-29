/* SPDX-License-Identifier: MIT */
/* The network and the test pictures, in the flash. */

	.syntax unified
	.section .rodata.files, "a"

	.macro file name, path
	.global \name
	.balign 16
\name:
	.incbin "\path"
	.endm

	file network_file, "model/visa_pcb.tflite"
	file frame_faulty, "model/frame_faulty.bin"
	file frame_good, "model/frame_good.bin"
