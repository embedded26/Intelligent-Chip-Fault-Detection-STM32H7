/* Arm MPS2 board AN500 with a Cortex-M7, as QEMU emulates it. For tests only. */

ENTRY(reset)

MEMORY
{
	code (rx)  : ORIGIN = 0x00000000, LENGTH = 4M
	data (rwx) : ORIGIN = 0x20000000, LENGTH = 4M
}

SECTIONS
{
	.text : { KEEP(*(.vectors)) *(.text*) *(.rodata*) KEEP(*(.init)) KEEP(*(.fini)) . = ALIGN(8); } > code
	.ARM.exidx : { *(.ARM.exidx*) } > code
	.preinit_array : { __preinit_array_start = .; KEEP(*(.preinit_array*)) __preinit_array_end = .; } > code
	.init_array : { __init_array_start = .; KEEP(*(SORT(.init_array.*))) KEEP(*(.init_array*)) __init_array_end = .; } > code
	.fini_array : { __fini_array_start = .; KEEP(*(.fini_array*)) __fini_array_end = .; } > code
	.data : ALIGN(8) { data_start = .; *(.data*) . = ALIGN(8); data_end = .; } > data AT > code
	data_load = LOADADDR(.data);
	.bss (NOLOAD) : ALIGN(8) { bss_start = .; *(.bss*) *(COMMON) . = ALIGN(8); bss_end = .; } > data
	end = .;
	stack_top = ORIGIN(data) + LENGTH(data);
	__stack = stack_top;
}
