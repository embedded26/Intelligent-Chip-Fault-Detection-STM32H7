*** Settings ***
Documentation     The trained network on the Cortex-M7 of an emulated STM32H747I-DISCO.
Library           OperatingSystem
Library           String
Test Timeout      8 minutes

*** Keywords ***
Create Board
    Execute Command    mach create "disco"
    Execute Command    machine LoadPlatformDescription @platforms/boards/stm32h747-disco.repl
    Execute Command    sysbus LoadELF @${CURDIR}/../../build/detect.elf
    Create Log Tester    0
    Create Terminal Tester    sysbus.usart1    timeout=400    defaultPauseEmulation=true

*** Test Cases ***
Network Returns The Same Bytes As On A PC
    Create Board
    Register Failing Uart String    FAIL
    Wait For Line On Uart    ^memory \\d+ bytes    treatAsRegex=true
    ${expected}=    Get File    ${CURDIR}/../../model/expected.txt
    @{lines}=    Split To Lines    ${expected}
    FOR    ${line}    IN    @{lines}
        ${seen}=    Wait For Next Line On Uart
        Should Be Equal As Strings    ${seen.Line}    ${line}
    END
    Wait For Line On Uart    PASS
    Wait For Line On Uart    EXIT 0
    Should Not Be In Log    non existing peripheral

Damaged Network File Is Refused
    Create Board
    # One bit of the weights changes in the flash
    ${address}=    Execute Command    sysbus GetSymbolAddress "network_file"
    ${address}=    Strip String    ${address}
    ${address}=    Evaluate    int("${address}", 16) + 200000
    ${byte}=    Execute Command    sysbus ReadByte ${address}
    ${byte}=    Strip String    ${byte}
    ${byte}=    Evaluate    int("${byte}", 16) ^ 1
    Execute Command    sysbus WriteByte ${address} ${byte}
    Wait For Line On Uart    FAIL: the network file is damaged
    Wait For Line On Uart    EXIT 1
