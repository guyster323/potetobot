# 린트: host/gui_*.py에서 subprocess 직접 호출 금지 (PB-5 / PB-11 유형)

PB-5(`gui_providers.list_orca_bots`)와 PB-11(`gui_onboard._orca_json`, `gui_onboard._ask_orca`)은 요청 처리 코드가 `subprocess.run`을 직접 부르는 문제입니다. 실행 파일이 없거나 자식 프로세스가 시간 초과되면 `FileNotFoundError` / `TimeoutExpired`가 처리되지 않은 채 요청 처리 스레드를 끝내고, 브라우저는 응답 없이 연결이 끊깁니다. 여기에 더해 `gui_onboard._orca_cli()`는 Orca 실행 파일을 단순 `"orca"`로 돌려주고 `gui_providers.orca_executable()`은 설치 경로의 `orca.exe`를 찾아 돌려주는 등 실행 파일 해석 규칙이 둘로 갈라져 있습니다.

## 규칙

- `host/gui_*.py`에서는 `subprocess.run`, `subprocess.call`, `subprocess.check_call`, `subprocess.check_output`을 직접 쓰지 않습니다.
- 이 API는 **모듈 최상위에 정의된 `run_process` 함수의 본문 안에서만** 허용합니다. 이름만 같은 클래스 메서드나, 다른 함수 안에 중첩된 `run_process`는 래퍼로 인정하지 않습니다. 래퍼는 `OSError`/`FileNotFoundError`와 `subprocess.TimeoutExpired`를 잡아 호출자에게 결과 값을 돌려줍니다.
- 실행 파일 위치는 공용 해석기 하나로 찾습니다. 기존 후보: `gui_providers.orca_executable()`.
- `from subprocess import ...`는 실제로 가져온 이름(별칭 포함)으로 판정합니다. `from subprocess import PIPE`만 있으면 지역 함수 `run()`은 걸리지 않고, `from subprocess import run as srun`의 `srun(...)`은 걸립니다. `from subprocess import *`는 `run`, `call`, `check_call`, `check_output`을 모두 가져온 것으로 보고 잡습니다. `run = subprocess.run`처럼 호출 없이 참조만 해도 보고합니다.
- `self.subprocess.run`처럼 속성 경로가 `.subprocess.run`(또는 `call` / `check_call` / `check_output`)인 사용도 잡습니다. 모듈 최상위 래퍼 함수 본문 안이면 허용하고, 같은 이름의 메서드 안이면 허용하지 않습니다.
- `--wrapper` 값은 파이썬 함수 이름이어야 합니다. 식별자가 아니거나 `class`, `for` 같은 예약어이면 종료 코드 2입니다.
- 예외 옵션은 없습니다. 지역 `try/except`로 이미 감싼 호출(`gui_flash.py:96`)이나 `self_test()` 안의 호출(`gui_server.py:469`)도 보고합니다.
- `subprocess.Popen`(오래 사는 자식 프로세스)은 이 린트의 범위 밖입니다. `gui_session.py`의 Popen은 PB-9(포트 리스 미해제)와 관련되어 별도 검사 대상입니다.
- 검사 범위는 `host/gui_*.py`뿐입니다. 다른 `host/*.py`는 보지 않습니다. 호출 없이 이름만 바꿔 담은 변수(`r = subprocess.run; r(...)` 중 `r(...)` 쪽)는 따라가지 않습니다.

## 실행

    python3 tools/checks/no-direct-subprocess-gui/check_gui_subprocess.py [REPO] [--wrapper NAME | --wrapper=NAME]
    python3 tools/checks/no-direct-subprocess-gui/test_check_gui_subprocess.py

종료 코드: 0 = 직접 사용 없음, 1 = 직접 사용 있음, 2 = 실행하지 못함 또는 인자 오류(예: `--wrapper` 값 누락, 파이썬 식별자가 아닌 이름, `class` 같은 예약어). 표준 라이브러리 `ast`, `argparse`, `keyword`만 씁니다. 순수 Python이라 Windows에서도 돌 것으로 보지만 Windows에서는 시험하지 않았습니다. CI에는 연결하지 않았습니다.

## 완료 조건

PB-5 / PB-11을 고친 뒤(공용 래퍼와 공용 해석기로 모은 뒤) 이 린트가 종료 코드 0이면 완료입니다. 현재 main에서는 종료 코드 1로 실패하는 것이 정상입니다.
