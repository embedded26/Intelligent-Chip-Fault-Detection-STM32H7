*** Settings ***
Documentation     The C tests on the Cortex-M7 of an emulated STM32H747I-DISCO.
Test Timeout      3 minutes

*** Test Cases ***
Tests Pass On The STM32H747
    Execute Command    mach create "disco"
    Execute Command    machine LoadPlatformDescription @platforms/boards/stm32h747-disco.repl
    Execute Command    sysbus LoadELF @${CURDIR}/../../build/test_h747.elf
    Create Log Tester    0
    Create Terminal Tester    sysbus.usart1    timeout=120    defaultPauseEmulation=true
    ${line}=    Wait For Line On Uart    ^(PASS|FAIL).*    treatAsRegex=true
    Should Match Regexp    ${line.Line}    ^PASS: [1-9]\\d+ checks, 0 failures
    Wait For Line On Uart    EXIT 0
    # The clock after reset is 64 MHz: 64 MHz / 115200 = 555.6
    ${divider}=    Execute Command    sysbus ReadDoubleWord 0x4001100C
    Should Be Equal As Integers    ${divider}    556
    Should Not Be In Log    non existing peripheral
