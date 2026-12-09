# 버그 유형: 한 항목의 파싱 실패가 전체 작업을 실패로 끝냄

PB-1(`host/peer_main.c`의 512바이트 `fgets`), PB-3(`host/channel.c`의 `poteto_channel_match` / `count_chat_id`), PB-8(`host/channel.c`의 `fill_chat` / `collect_open_chats`)이 같은 유형입니다.
한 줄이나 한 행이 길이 제한, 잘못된 이스케이프, `null` 등으로 파싱에 실패하면, 같은 묶음에 있는 정상 항목까지 버려지거나 프로세스가 종료됩니다.

## 실행

저장소 루트에서 실행합니다. 다른 위치의 저장소를 검사하려면 경로를 인자로 줍니다.

    bash tools/checks/one-bad-item-fails-all/repro_check.sh [REPO]
    python3 tools/checks/one-bad-item-fails-all/dup_detect.py [REPO]

필요한 것: bash, gcc, python3. PB-8 프로브는 Windows 전용(`_WIN32` 분기)인 정적 함수 `fill_chat` / `collect_open_chats`를 Linux에서 컴파일하기 위해 `-D_WIN32`와 `win_stub/windows.h`(이 검사에 필요한 최소한의 선언만 담은 스텁)를 씁니다.

## 종료 코드

- `repro_check.sh`: 0 = 이 유형이 재현되지 않음(고쳐짐), 1 = 이 유형이 아직 있음, 2 = 실행하지 못함.
- `dup_detect.py`: 0 = 후보 없음, 1 = 후보 있음, 2 = 실행하지 못함.

## 검사 내용

- PB-1: 한글 165자 SAY 줄은 통과하고 166자 SAY 줄은 `rejected line`으로 거부되어 exit 3이 되는지 봅니다.
- PB-3: 정상 행 옆에 긴 본문, 서로게이트 이모지, 긴 thread_id 행을 두고 `poteto_channel_match`가 정상 행을 돌려주는지 봅니다.
- PB-8: 채팅 목록에 정상 채팅 `c2`와 함께 `null` 제목, 96바이트 이상 제목(한글 32자), 서로게이트 이모지 제목의 채팅을 두고, `collect_open_chats`가 성공(rc=0)하고 정상 채팅 `c2`를 목록에 남기는지 봅니다. 93바이트 제목(한글 31자)은 경계 확인용으로 함께 출력합니다.

## dup_detect 휴리스틱

1. 작은 `fgets()` 버퍼와, 거부된 줄에서 함수/프로세스를 끝내는 코드가 같은 함수에 있는 경우.
2. 객체/행을 도는 루프에서 한 항목의 파싱 실패가 `return -1`로 이어지는 경우.
3. (PB-8 확장) 루프 안에서 `take_string(...) != 0`이면 `return -1` 하는 경우. 함수가 객체 중괄호를 직접 돌지 않아도 잡습니다. 확장 전에는 `fill_chat`이 후보에서 빠져 있었습니다.

정적 검사이므로 후보는 "사람이 확인할 목록"입니다. 오탐이 있을 수 있습니다.

## 완료 조건

버그를 고친 뒤 `repro_check.sh`가 종료 코드 0으로 끝나고, `dup_detect.py`의 후보에서 해당 함수가 사라지면 완료입니다.
