/* STM32H747XI, Cortex-M7 side: flash bank 1, AXI SRAM and DTCM. For tests only. */

ENTRY(reset)

MEMORY
{
	flash (rx)  : ORIGIN = 0x08000000, LENGTH = 1M
	dtcm  (rwx) : ORIGIN = 0x20000000, LENGTH = 128K
	axi   (rwx) : ORIGIN = 0x24000000, LENGTH = 512K
}

SECTIONS
{
	.text : { KEEP(*(.vectors)) *(.text*) *(.rodata*) KEEP(*(.init)) KEEP(*(.fini)) . = ALIGN(8); } > flash
	.ARM.exidx : { *(.ARM.exidx*) } > flash
	.preinit_array : { __preinit_array_start = .; KEEP(*(.preinit_array*)) __preinit_array_end = .; } > flash
	.init_array : { __init_array_start = .; KEEP(*(SORT(.init_array.*))) KEEP(*(.init_array*)) __init_array_end = .; } > flash
	.fini_array : { __fini_array_start = .; KEEP(*(.fini_array*)) __fini_array_end = .; } > flash
	.data : ALIGN(8) { data_start = .; *(.data*) . = ALIGN(8); data_end = .; } > axi AT > flash
	data_load = LOADADDR(.data);
	.bss (NOLOAD) : ALIGN(8) { bss_start = .; *(.bss*) *(COMMON) . = ALIGN(8); bss_end = .; } > axi
	end = .;
	heap_end = ORIGIN(axi) + LENGTH(axi);
	stack_top = ORIGIN(dtcm) + LENGTH(dtcm);
}
