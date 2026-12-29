# Chip fault detection
#
#   make test         tests on a PC, with memory checks, and the comparison with Python
#   make test-target  the same tests on an emulated Cortex-M7
#   make lib          static library for the STM32H7 (Cortex-M7)
#   make lint         static analysis

HOST_CC ?= gcc
CROSS   ?= arm-none-eabi-
PYTHON  ?= python3
BUILD   := build

SOURCES := $(wildcard src/*.c)
HEADERS := include/cfd/cfd.h
WARN    := -std=c11 -Wall -Wextra -Wshadow -Wconversion -Wdouble-promotion -Wundef -Werror
CFLAGS  := $(WARN) -Iinclude -g
M7      := -mcpu=cortex-m7 -mthumb -mfpu=fpv5-d16 -mfloat-abi=hard -ffp-contract=off
TARGET  := $(CFLAGS) $(M7) -O2 -ffunction-sections -fdata-sections

.PHONY: all lib test test-target lint clean
all: lib

$(BUILD):
	mkdir -p $@

$(BUILD)/%.o: src/%.c $(HEADERS) | $(BUILD)
	$(CROSS)gcc $(TARGET) -c $< -o $@

$(BUILD)/libcfd.a: $(SOURCES:src/%.c=$(BUILD)/%.o)
	$(CROSS)ar rcs $@ $^

lib: $(BUILD)/libcfd.a
	$(CROSS)size -t $<

$(BUILD)/test_cfd: tests/test_cfd.c $(SOURCES) $(HEADERS) | $(BUILD)
	$(HOST_CC) $(CFLAGS) -O1 -fsanitize=address,undefined -fno-sanitize-recover=all \
	    $(filter %.c,$^) -lm -o $@

$(BUILD)/libcfd.so: $(SOURCES) $(HEADERS) | $(BUILD)
	$(HOST_CC) $(CFLAGS) -O2 -ffp-contract=off -fPIC -shared $(SOURCES) -lm -o $@

test: $(BUILD)/test_cfd $(BUILD)/libcfd.so
	$(BUILD)/test_cfd
	$(PYTHON) tests/test_reference.py $(BUILD)/libcfd.so
	$(PYTHON) -m unittest discover -s tests -p 'test_dataset.py'

$(BUILD)/test_m7.elf: tests/test_cfd.c tests/target/startup.c $(BUILD)/libcfd.a tests/target/an500.ld
	$(CROSS)gcc $(TARGET) -nostartfiles -T tests/target/an500.ld --specs=rdimon.specs \
	    -Wl,--gc-sections tests/test_cfd.c tests/target/startup.c $(BUILD)/libcfd.a -lm -o $@

test-target: $(BUILD)/test_m7.elf
	timeout 60 qemu-system-arm -M mps2-an500 -nographic -semihosting -kernel $<

lint:
	cppcheck --quiet --std=c11 --enable=warning,portability,performance --error-exitcode=1 \
	    --suppress=missingIncludeSystem -Iinclude src tests/test_cfd.c

clean:
	rm -rf $(BUILD)
