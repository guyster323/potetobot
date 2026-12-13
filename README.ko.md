# Potetobot

**ESP32의 KEY3 버튼으로 Windows PC를 거쳐 봇과 이야기한다.**

둥근 480 × 480 화면이 캐릭터를 움직이고, 답은 말풍선에 나온다. 이 PC의 웹 페이지에서 연결, 봇, 캐릭터를 본다.

[English](README.md) · **한국어** · [简体中文](README.zh-CN.md) · [हिन्दी](README.hi.md) · [Español](README.es.md) · [العربية](README.ar.md) · [Français](README.fr.md) · [বাংলা](README.bn.md)

[화면](#screen) · [연결](#connection) · [빠른 시작](#start) · [검증](#checks) · [한계](#limits) · [출처](#credits)

<a id="screen"></a>
## 첫 화면에는 조작 세 가지가 있다

| 영역 | 할 수 있는 일 |
| --- | --- |
| **연결** | 연결 상태와 음성 전송 상태를 본다. 보드 포트를 고르고 연결하거나 끊는다. |
| **봇** | Orca Bot 또는 Grok Bot을 고른다. Orca에서는 찾은 봇을 고르고, 열린 대화가 여러 개면 하나를 고른다. |
| **ESP32 캐릭터** | 미리 볼 캐릭터를 고른다. 맞는 승인 팩이 있으면 **추가 설정 → 캐릭터 설치**에서 보드에 설치한다. |

결과가 있으면 **전사 및 답변**이 나온다. **추가 설정**에는 언어, 직접 텍스트 요청, 가상 시험, 진단이 있다. 화면 언어는 한국어와 영어다. Whisper 인식 언어는 한국어, 표준 중국어, 일본어, 영어 중에서 따로 고른다.

| 포테토 대기 | 써니 대기 |
| --- | --- |
| <img src="assets/frames/poteto/idle/f00.png" alt="둥근 안경을 쓰고 고구마 옆에 있는 포테토" width="220"> | <img src="assets/frames/sunny/idle/f00.png" alt="선글라스를 쓰고 신문을 든 써니" width="220"> |

이 그림은 저장소의 캐릭터 프레임이다. 첫 화면 브라우저 검사는 모의 연결과 모의 봇 데이터를 썼다.

<a id="connection"></a>
## PC가 보드와 봇을 잇는다

```mermaid
flowchart LR
    Web["127.0.0.1 브라우저"] <-->|"세션과 선택"| Host["Windows 호스트"]
    Board["ESP32-S3와 KEY3"] -->|"USB 시리얼 · 오디오 프레임"| Host
    Host -->|"USB 시리얼 · 화면 큐"| Board
    Host <-->|"승인된 음성 또는 명시적 텍스트 요청"| Bot["Orca Bot 또는 준비된 Grok Bot 경로"]
```

KEY3를 누르고 있는 동안 음성을 받고, 떼면 전사한다. Whisper는 PC에서 돈다. 새 세션은 음성 자동 전송이 꺼진 채로 시작한다. 전사를 로컬에서 확인한 뒤 **전송 설정**에서 이후 발화의 자동 전송을 승인하거나 끈다. **추가 설정 → 직접 메시지 보내기**는 입력한 텍스트만 따로 보낸다. 페이지를 다시 열면 호스트에 있는 현재 세션과 승인 상태를 읽는다.

호스트는 루프백에서 듣는다. Orca 봇 목록은 `orca bot list --json`을 쓴다. 닫혔거나 어느 대화인지 불명확하면 경로가 정해질 때까지 전달하지 않는다. Grok Bot은 대화가 준비된 Windows 데스크톱 앱의 접근성 컨트롤을 쓴다. Grok 공유 링크는 앱을 열고 빈 입력칸을 채울 수 있다. 그 링크에서 보내는 동작은 앱에서 따로 한다.

<a id="start"></a>
## 빠른 시작

이미 프로비저닝된 Potetobot 보드와 Windows 호스트를 쓴다.

1. **PC를 준비한다.** Windows, Python, Visual Studio C++ Build Tools가 필요하다. 호스트는 필요할 때 네이티브 경로와 요청 도우미를 빌드한다. 프레임 도구에는 Pillow, 음성 전사에는 Whisper를 설치한다.

   ```powershell
   python -m pip install Pillow openai-whisper
   ```

2. **로컬 페이지를 연다.** 저장소 루트에서 호스트를 시작하고 [이 PC의 Potetobot](http://127.0.0.1:8765/)을 연다.

   ```powershell
   python .\host\gui_server.py
   ```

3. **봇을 고르고 보드를 연결한다.** 호스트가 CLI를 찾도록 Orca를 설치한다. Orca Bot은 고른 봇의 대화를 열어 둔다. Grok Bot은 Windows 데스크톱 앱에서 그 대화를 포커스한다. ESP32를 USB로 연결하고 **연결**에서 포트를 고른 다음 **연결**을 누른다. 전사를 확인할 때는 음성 전송 기본값인 꺼짐을 유지한다.

4. **화면과 전사를 확인한다.** 캐릭터를 미리 본다. 짧은 발화 동안 KEY3를 눌렀다 떼고, 전사가 끝나면 **전사 및 답변**을 연다. 이후 음성 전사를 봇에 전달하려면 **전송 설정**에서 승인을 켠다.

소스에서 빌드하려면 ESP-IDF 5.5 환경을 열고 저장소 루트에서 아래를 실행한다. 빌드는 `firmware/main`에 있는 포테토 프레임 표와 blob을 넣고 `firmware/build/potetobot.bin`을 만든다.

```powershell
Set-Location .\firmware
idf.py build
```

다른 캐릭터를 빌드하려면 체크아웃의 스크래치 복사본 루트에서 빌드 전에 `python tools/gen_frames.py --character sunny`를 실행한다. 생성기는 그 복사본의 프레임 표와 blob을 바꾼다. 고를 수 있는 값은 `poteto`, `sunny`, `A1`, `grok`다. 옵션이 없으면 기본 포테토 팩을 만든다.

| 보드 | 값 |
| --- | --- |
| 대상 | Waveshare ESP32-S3-Touch-AMOLED-2.16 |
| 화면 | 480 × 480 |
| USB 시리얼 | 115200, 8N1 |
| 팩토리 앱 | 오프셋 `0x10000`, 용량 8,388,608바이트 |
| 말풍선 글꼴 파티션 | 오프셋 `0x810000`, 용량 2,097,152바이트 |

수동 시리얼 피어가 필요하면 지원 캐릭터 전체의 호스트 표를 만든다. Visual Studio 개발자 셸의 저장소 루트에서 빌드한다.

```powershell
python tools/gen_frames.py --peer-table
cl /nologo /O2 /I firmware\main /Fe:host\build\potetobot-peer.exe host\peer_main.c firmware\main\schedule.c host\build\peer_frame_table.c firmware\main\say.c
```

<a id="checks"></a>
## 검사가 다루는 범위

| 범위 | 근거와 한계 |
| --- | --- |
| 단순 웹 페이지 | `python -B tests/test_web_browser.py`는 Chromium과 모의 API로 선택, 연결 요청의 대화와 승인, GET만 하는 복원, 설치 조작, 키보드 동작을 확인한다. Playwright와 Chromium이 필요하다. |
| 보드 빌드 예산 | `python -B tests/test_frame_budget.py`는 8,068,962바이트 프레임 예산을 확인한다. 기본 포테토 blob은 6,096,752바이트다. |
| 팩 검사 | `python -B tests/test_character_pack.py`는 프레임, 음성 표정, 가상 설치를 확인한다. 따로 공급된 승인 앱 이미지 네 개를 요구하고 검증하려면 `--approved`를 붙인다. |
| 호스트 검사 | `python -B host/gui_server.py --self-test`는 루프백 시험 포트, 모의 시리얼, 로컬 Orca 대역을 쓴다. `python -B tests/test_upload_write.py`는 가짜 esptool로 설치를 확인한다. |
| 보드 이력 | [시험 기록](TESTLIST.md)에 이전 실기 플래시와 부팅, 그 뒤의 모의 호스트 검사가 있다. 이 통합 후보의 실기 시험은 아직이다. 포함된 글꼴은 일본어 가나를 대체 글리프로 그린다. |
| 캐릭터 설치 | 운영 호스트는 쓰기 전에 ESP32-S3 대상, 고른 이미지의 해시와 크기, 포트를 확인한다. 설치는 승인된 앱 이미지와 설정된 esptool 실행기에 의존한다. 소스 체크아웃에는 그 로컬 이미지가 기본적으로 없다. |
| 플랫폼 | 측정한 호스트는 Windows다. 이 웹 후보의 macOS·Linux 포트 처리와 실제 Grok 왕복은 확인하지 않았다. |

화면 언어와 음성 인식 언어는 `%APPDATA%\potetobot\gui.json`의 서로 다른 필드다.

저장소 루트에서 아래 명령은 종료 코드 0이었다. `tests/test_frame_budget.py`는 `budget ok 8068962 blob 6096752`를 출력했다. `tests/test_history_gate.py`는 `history gate ok`를 출력했다. `tests/test_web_browser.py`는 `web browser ok`를 출력했다. `host/gui_server.py --self-test`는 `gui self-test ok`를 출력했다. `host/mvp_host.py --self-test`는 `60s cut ok`, `nosend ok`, `self-test ok`를 출력했다. `tests/test_character_pack.py`는 `character pack ok`와 프레임 blob 크기를 출력했다. 포테토 6,096,752바이트, 써니 5,391,832, A1 2,538,974, 그록 1,431,634다. 이 blob은 아래 표의 승인 앱 이미지가 아니다. `tests/test_upload_write.py`는 `upload write ok`를 출력했다. `tests/test_host_defects.py`는 `host defects ok`를 출력했다.

```powershell
python -B tests/test_frame_budget.py
python -B tests/test_history_gate.py
python -B tests/test_web_browser.py
python -B host/gui_server.py --self-test
python -B host/mvp_host.py --self-test
python -B tests/test_character_pack.py
python -B tests/test_upload_write.py
python -B tests/test_host_defects.py
```

## 캐릭터 설치는 승인된 앱 이미지를 쓴다

이전에 승인된 이미지를 아래 로컬 경로에 둔다. 호스트는 [승인 표](host/gui_packs.py)와 대조해 크기, SHA-256, 캐릭터, 음성 표정을 확인한다. 새로 빌드한 이미지는 검토와 승인 표 갱신 뒤에야 설치할 수 있다. 앱은 맞는 파티션과 글꼴이 있는 프로비저닝된 보드의 `0x10000`에 쓴다.

| 캐릭터 | 로컬 이미지 | 승인 바이트 |
| --- | --- | ---: |
| 포테토 | `firmware/packs/poteto/potetobot.bin` | 6,416,528 |
| 써니 | `firmware/packs/sunny/potetobot.bin` | 5,711,648 |
| A1 | `firmware/packs/A1/potetobot.bin` | 2,858,560 |
| 그록 | `firmware/packs/grok/potetobot.bin` | 1,751,264 |

이미 쓰던 환경에서는 승인 표에 적힌 이전 로컬 빌드 디렉터리도 확인한다. 새 체크아웃은 캐릭터 미리보기만 보여 준다. 설치를 켜려면 이미지를 따로 두고 ESP-IDF 5.5가 설치한 esptool을 쓴다. 그 ESP-IDF 환경에서 호스트를 띄우거나 `POTETOBOT_ESPTOOL_PYTHON`으로 그 Python을 가리킨다. 설치기는 설정된 도구 디렉터리 아래의 로컬 ESP-IDF 5.5 Python도 찾는다.

<a id="limits"></a>
## 인식은 60초에서 멈추고, 음성 전송은 꺼져 있다

한 발화는 16 kHz 모노 부호 있는 16비트 오디오다. `host/aud_frame.py`는 1,920,000바이트, 즉 60.0초에서 멈춘다. 더 긴 합계는 거부되고 반환되지 않는다. 기본 인식 언어는 한국어(`ko`)다. 중국어(`zh`), 일본어(`ja`), 영어(`en`)도 같은 한도를 쓴다. `python -B host/mvp_host.py --self-test`는 200,000바이트 절단을 조립한 뒤 `60s cut ok`를 출력했다. 그 길이는 예전 6.0초 한도인 192,000바이트를 넘는다. 이번 실행은 60초 녹음을 전사하지 않았다.

멈춘 세션은 `autoSend`가 false다. 한국어 화면의 상태 줄은 음성 무발송이다. 영어 화면은 "Automatic voice sending off"다. `python -B tests/test_web_browser.py`는 모의 API를 둔 Chromium에서 종료 코드 0이었다. 첫 화면 뒤에는 POST가 없었다. 확인한 연결 본문의 `autoSend`는 false였고, 상태 줄은 음성 무발송이었다. 승인을 켰다 꺼도 그 상태 줄만 바뀌었고 실제 봇을 호출하지 않았다. 불리언이 아닌 `autoSend` 값은 호스트 자체 시험이 거부한다.

이번 실행은 보드 포트를 열지 않았고, 마이크를 쓰지 않았고, 펌웨어를 플래시하지 않았고, 실제 에이전트에 요청을 보내지 않았다. 호스트 자체 시험은 PC의 시리얼 포트 목록을 본 뒤 모의 포트를 썼다. 이 페이지의 실기 시험은 아직이다. 말풍선 글꼴은 일본어 가나를 여전히 대체 글리프로 그린다.

<a id="credits"></a>
## 그림과 글꼴의 출처

- 포테토, 써니와 다른 캐릭터 프레임은 [assets/frames](assets/frames)에 있다. 프레임 팩 생성기는 [tools/gen_frames.py](tools/gen_frames.py)다. [캐릭터 그림 생성기](tools/draw_board_packs.py)는 480 × 480의 A1·그록 보드 프레임을 따로 그리고, 써니 동작 프레임은 원본에서 만든다.
- Orca의 A1, B1, I1, E1, R3, T1 WebP 미리보기는 © 2026 Lovecast Inc.다. A1에는 따로 그린 보드 이미지가 있다. B1, I1, E1, R3, T1은 브라우저 미리보기다. [아바타 표시와 MIT 고지](assets/avatars/NOTICE).
- 말풍선 글꼴과 ASCII 대체는 GNU Unifont 16.0.04를 쓴다. [글꼴 라이선스와 출처](firmware/font/LICENSE.txt).
