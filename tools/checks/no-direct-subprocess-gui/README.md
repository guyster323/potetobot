# 린트: host/gui_*.py에서 subprocess.run 직접 호출 금지 (PB-5 / PB-11 유형)

PB-5(`gui_providers.list_orca_bots`)와 PB-11(`gui_onboard._orca_json`, `gui_onboard._ask_orca`)은 요청 처리 코드가 `subprocess.run`을 직접 부르는 문제입니다. 실행 파일이 없거나 자식 프로세스가 시간 초과되면 `FileNotFoundError` / `TimeoutExpired`가 처리되지 않은 채 요청 처리 스레드를 끝내고, 브라우저는 응답 없이 연결이 끊깁니다. 여기에 더해 `gui_onboard._orca_cli()`는 Orca 실행 파일을 단순 `"orca"`로 돌려주고 `gui_providers.orca_executable()`은 설치 경로의 `orca.exe`를 찾아 돌려주는 등 실행 파일 해석 규칙이 둘로 갈라져 있습니다.

## 규칙

- `host/gui_*.py`에서는 `subprocess.run`을 직접 부르지 않습니다.
- 외부 명령은 예외를 결과 값으로 바꾸는 공용 래퍼 하나로만 실행합니다(기본 이름 `run_process`). 래퍼는 `OSError`/`FileNotFoundError`와 `subprocess.TimeoutExpired`를 잡아 호출자에게 결과를 돌려줍니다.
- 실행 파일 위치는 공용 해석기 하나로 찾습니다. 기존 후보: `gui_providers.orca_executable()`.
- 지역 `try/except`로 감싼 직접 호출도 직접 호출로 봅니다(래퍼가 한 곳이어야 하므로).
- `subprocess.Popen`(오래 사는 자식 프로세스)은 이 린트의 범위 밖입니다.

## 실행

    python3 tools/checks/no-direct-subprocess-gui/check_gui_subprocess.py [REPO] [--wrapper NAME]
    python3 tools/checks/no-direct-subprocess-gui/test_check_gui_subprocess.py

종료 코드: 0 = 직접 호출 없음, 1 = 직접 호출 있음, 2 = 실행하지 못함. 표준 라이브러리 `ast`만 씁니다.

## 완료 조건

PB-5 / PB-11을 고친 뒤(공용 래퍼와 공용 해석기로 모은 뒤) 이 린트가 종료 코드 0이면 완료입니다. 현재 main에서는 종료 코드 1로 실패하는 것이 정상입니다.

저장소에는 CI나 별도 린트 설정이 없어서, 기존 `tests/`의 독립 실행 스크립트처럼 `python3`로 직접 실행하는 검사로 두었습니다.
