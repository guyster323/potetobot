# 버그 유형: 한 항목의 파싱 실패가 전체 작업을 실패로 끝냄

PB-1(`host/peer_main.c`의 512바이트 `fgets`), PB-3(`host/channel.c`의 `poteto_channel_match` / `count_chat_id`), PB-8(`host/channel.c`의 `fill_chat` / `collect_open_chats`)이 같은 유형입니다.
한 줄이나 한 행이 길이 제한, 잘못된 이스케이프, `null` 등으로 파싱에 실패하면, 같은 묶음에 있는 정상 항목까지 버려지거나 프로세스가 종료됩니다.

## 실행 요구사항

- bash와 gcc, python3가 필요합니다. gcc 옵션으로 GNU ld의 `--gc-sections`를 씁니다.
- Linux에서 확인했습니다.
- Windows에서는 Git Bash와 MinGW gcc가 필요합니다. MSVC(cl)는 지원하지 않습니다. 이 검사는 Windows에서 시험하지 않았습니다.

## 실행

저장소 루트에서 실행합니다. 다른 위치의 저장소를 검사하려면 경로를 인자로 줍니다.

**저장소 루트 기준은 `dup_detect.py`와 `repro_check.sh`가 같습니다.** `host/channel.c`와 `host/peer_main.c`가 둘 다 있는 디렉터리만 potetobot 루트입니다. 하나만 있으면 루트로 보지 않습니다. 고른 경로는 심볼릭 링크를 따라간 실제 경로이고, 출력의 `repo:` 줄에 나옵니다.

**인자를 주지 않으면 검사하는 저장소:** 현재 디렉터리가 위 기준의 potetobot 루트이면 현재 디렉터리를 검사합니다. 그렇지 않으면 **스크립트가 들어 있는 저장소**를 검사합니다(현재 디렉터리가 아님). 예를 들어 다른 저장소의 하위 폴더에서 이 스크립트를 절대 경로로 부르면, 그 폴더가 아니라 스크립트가 있는 저장소를 검사합니다.

종료 코드 2(ERROR)는 준비 단계 실패(컴파일 실패, 도구 없음, 잘못된 경로)에서도 `SUMMARY: ERROR, could not decide (exit 2)` 줄을 출력합니다. `python3`가 없으면 `could not stub grok_bot_is_driving` 대신 `python3: command not found`를 출력합니다. `dup_detect.py`는 검사한 파일이 0개이거나 `host/`를 읽지 못하면 traceback 없이 `ERROR`를 출력하고 종료 코드 2로 끝납니다. 검사 도중 코드 파일이나 하위 디렉터리를 읽지 못해도 같습니다. 조용히 건너뛰고 `No candidates`로 끝내지 않습니다. 저장소가 `build/` 같은 이름의 폴더 아래에 있어도 저장소 안의 파일은 검사합니다.

    bash tools/checks/one-bad-item-fails-all/repro_check.sh [REPO]
    python3 tools/checks/one-bad-item-fails-all/dup_detect.py [REPO]
    python3 tools/checks/one-bad-item-fails-all/test_dup_detect.py

PB-8 프로브는 Windows 전용(`_WIN32` 분기)인 정적 함수 `fill_chat` / `collect_open_chats`를 Linux에서 컴파일하기 위해 `-D_WIN32`와 `win_stub/windows.h`(이 검사에 필요한 최소한의 선언만 담은 스텁)를 씁니다.

## 두 스크립트의 역할

- **완료 판정은 `repro_check.sh`가 합니다.** 버그를 고쳤는지는 이 스크립트의 종료 코드로만 판단합니다.
- **`dup_detect.py`는 사람이 검토할 후보 목록입니다.** 정적 휴리스틱이라 오탐과 미탐이 있을 수 있고, 후보가 남아 있어도(예: 호출자 쪽에서 고친 경우 `fill_chat`) 완료 판정에는 쓰지 않습니다. 새 후보가 늘었는지 확인하는 용도입니다.

## 종료 코드

- `repro_check.sh`: 0 = 이 유형이 재현되지 않음(고쳐짐), 1 = 이 유형이 아직 있음(PRESENT), 2 = ERROR. 컴파일이나 실행을 못 했거나 프로브가 예상 밖의 결과를 냈다는 뜻이며, PRESENT로 취급하지 않습니다.
- `dup_detect.py`: 0 = 후보 없음, 1 = 후보 있음, 2 = ERROR(실행하지 못함, 검사한 파일 0개, 저장소 표지나 검사 중 파일·하위 디렉터리를 읽지 못하는 경우 포함).
- `test_dup_detect.py`: 합성 파일로 `dup_detect.py`의 규칙을 검사합니다. 0 = 통과.

## 검사 내용

- PB-1: 한글 165자 SAY 줄은 통과하고 166자 SAY 줄은 `rejected line`으로 거부되어 exit 3이 되는지 봅니다.
- PB-3: 정상 행 옆에 긴 본문, 서로게이트 이모지, 긴 thread_id 행을 두고 `poteto_channel_match`가 정상 행을 돌려주는지 봅니다.
- PB-8: 채팅 목록에 정상 채팅 `c2`와 함께 `null` 제목, 96바이트 이상 제목(한글 32자), 서로게이트 이모지 제목의 채팅을 두고, `collect_open_chats`가 성공(rc=0)하고 정상 채팅 `c2`를 목록에 남기는지 봅니다. 93바이트 제목(한글 31자)은 경계 확인용으로 함께 출력합니다.

## dup_detect 휴리스틱

1. 작은 `fgets()` 버퍼와, 거부된 줄에서 함수/프로세스를 끝내는 코드가 같은 함수에 있는 경우.
2. 객체/행을 도는 루프에서 한 항목의 파싱 실패가 `return -1`로 이어지는 경우.
3. 루프 안에서 `take_string(...) != 0`이면 `return -1` 하는 경우(`fill_chat`). 함수가 객체 중괄호를 직접 돌지 않아도 잡습니다.
4. 전파: 이미 후보인 같은 파일의 함수를 루프 **본문 안에서** 부르고, 그 호출이 실패하면 `return -1` 하는 경우(`collect_open_chats`). 함수 어딘가에 루프가 있어도, 실패 처리가 그 루프 밖에 있으면 후보로 보지 않습니다. 더 이상 새 후보가 나오지 않을 때까지 반복합니다.
5. Python(AST): 한 함수 안에서, 줄을 읽는 루프의 본문에 `sys.exit()`나 새 예외 `raise`가 있는 경우. 줄을 읽는 루프는 `readline()` 호출, `splitlines()`/`readlines()`/stdin 순회, 그리고 `for line in fh`(반복 변수가 `line`이고 이터레이터가 이름)입니다. 중첩 함수 안의 루프는 그 함수의 루프이지 바깥 함수의 루프가 아닙니다. `except` 안의 단순 재발생(`raise`)은 줄 파싱 실패가 아니라서 제외합니다.

정적 검사이므로 후보는 "사람이 확인할 목록"입니다.

## 완료 조건

버그를 고친 뒤 `repro_check.sh`가 종료 코드 0으로 끝나면 완료입니다. `dup_detect.py`는 완료 판정에 쓰지 않고, 후보 목록을 사람이 검토합니다.
