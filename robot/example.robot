*** Settings ***
Library    WanEmuLibrary.py
Suite Setup       Connect To Wan Emulator    %{WANEMU_BASE_URL}    %{WANEMU_USER}    %{WANEMU_PASS}    verify_tls=False
Suite Teardown    Disconnect From Wan Emulator

*** Test Cases ***
Enable Random Loss On East.1
    Set Loss Impairment    engine_id=1    dir_id=1    path_id=1
    ...    Loss_Mode=Random Rate    Loss_BurstSize=1-1
    ...    Loss_BurstCycle=2.0    Loss_Iterations=0    Loss_Action=${TRUE}
    ${settings}=    Get Loss Impairment    engine_id=1    dir_id=1    path_id=1
    Should Be Equal    ${settings}[Loss_Mode]    Random Rate
    Should Be True    ${settings}[Loss_Action]

Set Path 1 To Impair Mode
    Set Path Mode    engine_id=1    dir_id=1    path_id=1    mode=Impair
    ${mode}=    Get Path Mode    engine_id=1    dir_id=1    path_id=1
    Should Be Equal    ${mode}[Mode]    Impair

Statistics Can Be Read And Reset
    ${stats}=    Get Statistics    port_id=0
    Log    ${stats}
    Reset Statistics
