# Potetobot

**Use the KEY3 button on an ESP32 to talk to a bot through your Windows PC.**

A round 480 × 480 display animates a character and shows the reply in a speech bubble. The local web page shows the connection, bot, and character.

**English** · [한국어](README.ko.md) · [简体中文](README.zh-CN.md) · [हिन्दी](README.hi.md) · [Español](README.es.md) · [العربية](README.ar.md) · [Français](README.fr.md) · [বাংলা](README.bn.md)

[Product screen](#screen) · [Connection flow](#connection) · [Quick start](#start) · [Verification](#checks) · [Limits](#limits) · [Asset credits](#credits)

<a id="screen"></a>
## The home page has three controls

| Area | What you can do |
| --- | --- |
| **Connection** | Check the connection and voice-sending status. Choose the board's port and connect or disconnect. |
| **Bot** | Choose Orca Bot or Grok Bot. For Orca, pick a detected bot and choose a conversation when several are open. |
| **ESP32 character** | Choose a character to preview. With a matching approved pack, open **More settings → Install character** to install it on the board. |

**Transcript and replies** appears when there is a result. **More settings** also holds language, direct text requests, the virtual test, and diagnostics. The interface is available in Korean and English. Whisper has a separate language setting for Korean, Mandarin Chinese, Japanese, and English.

| Poteto idle | Sunny idle |
| --- | --- |
| <img src="assets/frames/poteto/idle/f00.png" alt="Poteto wearing round glasses beside a sweet potato" width="220"> | <img src="assets/frames/sunny/idle/f00.png" alt="Sunny wearing sunglasses and holding a newspaper" width="220"> |

These are character frames from the project. The first-screen browser checks used mock connection and bot data.

<a id="connection"></a>
## The PC connects the board and the bot

```mermaid
flowchart LR
    Web["Browser on 127.0.0.1"] <-->|"Session and choices"| Host["Windows host"]
    Board["ESP32-S3 and KEY3"] -->|"USB serial · audio frames"| Host
    Host -->|"USB serial · display cues"| Board
    Host <-->|"Approved voice or explicit text request"| Bot["Orca Bot or available Grok Bot route"]
```

Hold KEY3 to capture speech and release it to transcribe. Whisper runs on the PC. By default, a new session keeps automatic voice sending off. You can check a transcript locally, then use **Sending options** to approve automatic sending for future utterances or turn it off. **More settings → Send a message** sends the text you submit as a separate action. Reloading the page reads the active session, including its approval status, from the host.

The host listens on loopback. Orca bot discovery uses `orca bot list --json`. A closed or ambiguous Orca conversation blocks delivery until the route is resolved. Grok Bot uses the Windows desktop app's accessibility controls when a conversation is ready. A Grok share link opens the app and can fill its draft field. Sending from that link requires a separate action in the app.

<a id="start"></a>
## Quick start

These steps use the Windows host and an already provisioned Potetobot board.

1. **Prepare the PC.** Use Windows with Python and the Visual Studio C++ Build Tools. The host builds its native route and request helpers as needed. Install Pillow for frame tooling and Whisper for voice transcription.

   ```powershell
   python -m pip install Pillow openai-whisper
   ```

2. **Open the local page.** From the repository root, start the host and open [Potetobot on this PC](http://127.0.0.1:8765/).

   ```powershell
   python .\host\gui_server.py
   ```

3. **Choose a bot and connect the board.** Install Orca so the host can discover its CLI. For Orca Bot, open a conversation for the selected bot. For Grok Bot, open the Windows desktop app and focus the conversation. Connect the ESP32 over USB, choose its port under **Connection**, and select **Connect**. Keep the default voice-sending setting off to check transcription.

4. **Check the screen and transcript.** Preview a character. Hold and release KEY3 for a short utterance, then open **Transcript and replies** after transcription. To deliver future voice transcripts to the bot, enable approval under **Sending options**.

For a source build, open an ESP-IDF 5.5 environment and run the commands below from the repository root. The build embeds the tracked Poteto frame table and blob from `firmware/main` and produces `firmware/build/potetobot.bin`.

```powershell
Set-Location .\firmware
idf.py build
```

To build a different character, use a scratch copy of the checkout and run `python tools/gen_frames.py --character sunny` from its root before building. The generator replaces the frame table and blob in that scratch copy. Supported choices are `poteto`, `sunny`, `A1`, and `grok`. With no option, the generator produces the default Poteto pack.

| Board detail | Value |
| --- | --- |
| Target | Waveshare ESP32-S3-Touch-AMOLED-2.16 |
| Display | 480 × 480 |
| USB serial | 115200, 8N1 |
| Factory application | Offset `0x10000`, capacity 8,388,608 bytes |
| Bubble font partition | Offset `0x810000`, capacity 2,097,152 bytes |

For the optional manual serial peer, generate a host table with all supported characters. Build it from a Visual Studio developer shell at the repository root.

```powershell
python tools/gen_frames.py --peer-table
cl /nologo /O2 /I firmware\main /Fe:host\build\potetobot-peer.exe host\peer_main.c firmware\main\schedule.c host\build\peer_frame_table.c firmware\main\say.c
```

<a id="checks"></a>
## What the checks cover

| Scope | Evidence and limits |
| --- | --- |
| Simplified web page | `python -B tests/test_web_browser.py` uses Chromium and a mock API to check selection, the selected conversation and approval in a connect request, GET-only restoration, installation controls, and keyboard operation. Install Playwright and Chromium to run it. |
| Board build budget | `python -B tests/test_frame_budget.py` checks the 8,068,962-byte frame budget. The default Poteto blob is 6,096,752 bytes. |
| Pack checks | `python -B tests/test_character_pack.py` checks frames, voice expressions, and virtual installation. Add `--approved` to require and verify all four separately supplied application images. |
| Host checks | `python -B host/gui_server.py --self-test` uses a loopback test port, simulated serial, and a local Orca stand-in. `python -B tests/test_upload_write.py` checks installation with a fake esptool. |
| Board history | The [test record](TESTLIST.md) documents a prior physical flash and boot and the later simulated host checks. Physical testing of the integrated candidate is pending. The bundled font displays a fallback for Japanese kana. |
| Character installation | The operating host checks the ESP32-S3 target, the selected image's hash and size, and the port before writing. Install depends on the approved application image and the configured esptool runner. A source checkout lacks the local image files by default. |
| Platform | Windows is the measured host. macOS and Linux port handling and a live Grok round trip with this web candidate remain unverified. |

The interface language and speech-recognition language use separate fields in `%APPDATA%\potetobot\gui.json`.

From the repository root, these commands exited 0. `tests/test_frame_budget.py` printed `budget ok 8068962 blob 6096752`. `tests/test_history_gate.py` printed `history gate ok`. `tests/test_web_browser.py` printed `web browser ok`. `host/gui_server.py --self-test` printed `gui self-test ok`. `host/mvp_host.py --self-test` printed `60s cut ok`, `nosend ok`, and `self-test ok`. `tests/test_character_pack.py` printed `character pack ok` and these frame-blob sizes: Poteto 6,096,752 bytes, Sunny 5,391,832, A1 2,538,974, and Grok 1,431,634. Those blobs are not the approved application images in the table below. `tests/test_upload_write.py` printed `upload write ok`. `tests/test_host_defects.py` printed `host defects ok`.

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

## Character installation uses approved application images

Place previously approved images in the local paths below. The host checks the image's exact size, SHA-256, character, and voice expressions against [the approval table](host/gui_packs.py). Newly built images need review and an updated approval entry before installation. The application is written at `0x10000` on a provisioned board with the matching partition layout and font.

| Character | Local image | Approved bytes |
| --- | --- | ---: |
| Poteto | `firmware/packs/poteto/potetobot.bin` | 6,416,528 |
| Sunny | `firmware/packs/sunny/potetobot.bin` | 5,711,648 |
| A1 | `firmware/packs/A1/potetobot.bin` | 2,858,560 |
| Grok | `firmware/packs/grok/potetobot.bin` | 1,751,264 |

For existing setups, the host also checks the former local build directories documented in the approval table. A fresh checkout shows character previews. To enable installation, provide the images separately and use the esptool installed by ESP-IDF 5.5. Launch the host from that ESP-IDF environment, or point `POTETOBOT_ESPTOOL_PYTHON` to its Python executable. The installer also discovers a local ESP-IDF 5.5 Python environment under the configured tool directory.

<a id="limits"></a>
## Recognition stops at 60 seconds, and voice sending stays off

One utterance is 16 kHz mono signed 16-bit audio. `host/aud_frame.py` stops at 1,920,000 bytes, which is 60.0 seconds. A longer total is rejected and is not returned. Korean (`ko`) is the default recognition language. Chinese (`zh`), Japanese (`ja`), and English (`en`) use that same cap. `python -B host/mvp_host.py --self-test` printed `60s cut ok` after assembling a 200,000-byte cut, which is past the old 6.0-second cap of 192,000 bytes. This run did not transcribe a 60-second recording.

A stopped session starts with `autoSend` false. On the Korean page the gate reads 음성 무발송. The English page reads "Automatic voice sending off". `python -B tests/test_web_browser.py` exited 0 in Chromium against a mock API. The first paint recorded no POST. The connect body it checked had `autoSend` false, and the gate read 음성 무발송. Turning approval on and off changed that gate and did not call a live bot. A non-boolean `autoSend` value is rejected by the host self-test.

This run did not open a board port, use a microphone, flash firmware, or send a request to a live agent. The host self-test listed the PC's serial ports and then used a simulated port. Physical testing of this page remains pending. The bubble font still draws a fallback for Japanese kana.

<a id="credits"></a>
## Where the assets come from

- Poteto, Sunny, and the other character frames live in [assets/frames](assets/frames). The frame pack generator is [tools/gen_frames.py](tools/gen_frames.py). [The character artwork generator](tools/draw_board_packs.py) draws the separate 480 × 480 A1 and Grok board frames and makes Sunny motion frames from its originals.
- Orca's A1, B1, I1, E1, R3, and T1 WebP previews are © 2026 Lovecast Inc. A1 has its own separately drawn board images. B1, I1, E1, R3, and T1 are browser previews. [Avatar attribution and MIT notice](assets/avatars/NOTICE).
- The bubble font and ASCII fallback use GNU Unifont 16.0.04. [Font license and source notice](firmware/font/LICENSE.txt).
