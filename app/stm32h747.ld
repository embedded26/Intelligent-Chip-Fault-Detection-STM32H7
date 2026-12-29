/*
 * STM32H747XI, Cortex-M7 side, for the program that runs the network.
 *
 * The network needs almost all of the AXI SRAM for its layers. What stays for the whole run is in the SRAM
 * of domain D2, and the variables and the stack are in the DTCM.
 */

ENTRY(reset)

MEMORY
{
	flash (rx)  : ORIGIN = 0x08000000, LENGTH = 1M
	dtcm  (rwx) : ORIGIN = 0x20000000, LENGTH = 128K
	axi   (rwx) : ORIGIN = 0x24000000, LENGTH = 512K
	d2    (rwx) : ORIGIN = 0x30000000, LENGTH = 288K
}

SECTIONS
{
	.text : { KEEP(*(.vectors)) *(.text*) *(.rodata*) KEEP(*(.init)) KEEP(*(.fini)) . = ALIGN(8); } > flash
	.ARM.exidx : { *(.ARM.exidx*) } > flash
	.preinit_array : { __preinit_array_start = .; KEEP(*(.preinit_array*)) __preinit_array_end = .; } > flash
	.init_array : { __init_array_start = .; KEEP(*(SORT(.init_array.*))) KEEP(*(.init_array*)) __init_array_end = .; } > flash
	.fini_array : { __fini_array_start = .; KEEP(*(.fini_array*)) __fini_array_end = .; } > flash
	.layers (NOLOAD) : { *(.layers) } > axi
	.lasting (NOLOAD) : { *(.lasting) } > d2
	.data : ALIGN(8) { data_start = .; *(.data*) . = ALIGN(8); data_end = .; } > dtcm AT > flash
	data_load = LOADADDR(.data);
	.bss (NOLOAD) : ALIGN(8) { bss_start = .; *(.bss*) *(COMMON) . = ALIGN(8); bss_end = .; } > dtcm
	end = .;
	stack_top = ORIGIN(dtcm) + LENGTH(dtcm);
	heap_end = stack_top - 32K;
	ASSERT(end + 4K <= heap_end, "no room for the heap and the stack")
}
