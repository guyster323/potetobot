# Potetobot

**用 ESP32 上的 KEY3 按钮，经 Windows 电脑和机器人说话。**

一块 480 × 480 的圆屏播放角色动画，并把回答画在气泡里。本机网页显示连接、机器人和角色。

[English](README.md) · [한국어](README.ko.md) · **简体中文** · [हिन्दी](README.hi.md) · [Español](README.es.md) · [العربية](README.ar.md) · [Français](README.fr.md) · [বাংলা](README.bn.md)

[画面](#screen) · [连接](#connection) · [快速开始](#start) · [验证](#checks) · [限制](#limits) · [来源](#credits)

<a id="screen"></a>
## 首页有三项操作

| 区域 | 可以做的事 |
| --- | --- |
| **连接** | 查看连接和语音发送状态。选择板子的端口，然后连接或断开。 |
| **机器人** | 选择 Orca Bot 或 Grok Bot。使用 Orca 时，选一个已发现的机器人；有多个打开的对话时再选一个对话。 |
| **ESP32 角色** | 选择要预览的角色。有匹配的已批准包时，打开 **More settings → Install character** 安装到板子上。 |

有结果时出现 **Transcript and replies**。**More settings** 里还有语言、直接文本请求、虚拟测试和诊断。界面语言是韩语和英语。Whisper 另有识别语言：韩语、普通话、日语和英语。

| Poteto 待机 | Sunny 待机 |
| --- | --- |
| <img src="assets/frames/poteto/idle/f00.png" alt="戴圆眼镜、旁边有红薯的 Poteto" width="220"> | <img src="assets/frames/sunny/idle/f00.png" alt="戴太阳镜、拿着报纸的 Sunny" width="220"> |

这些是仓库里的角色帧。首屏浏览器检查使用的是模拟连接和模拟机器人数据。

<a id="connection"></a>
## 电脑连接板子和机器人

```mermaid
flowchart LR
    Web["127.0.0.1 上的浏览器"] <-->|"会话与选择"| Host["Windows 主机"]
    Board["ESP32-S3 与 KEY3"] -->|"USB 串口 · 音频帧"| Host
    Host -->|"USB 串口 · 画面提示"| Board
    Host <-->|"已批准的语音或显式文本请求"| Bot["Orca Bot 或可用的 Grok Bot 路径"]
```

按住 KEY3 采集语音，松开后转写。Whisper 在电脑上运行。新会话默认关闭自动语音发送。可以先在本地查看转写，再用 **Sending options** 批准或关闭以后语句的自动发送。**More settings → Send a message** 只发送你提交的文本。重新加载页面会从主机读回当前会话，包括批准状态。

主机监听环回地址。Orca 机器人发现使用 `orca bot list --json`。对话已关闭或无法确定时，在路径明确之前不会投递。Grok Bot 在对话就绪时使用 Windows 桌面应用的辅助功能控件。Grok 分享链接可以打开应用并填入草稿。从该链接发送需要在应用里另行操作。

<a id="start"></a>
## 快速开始

这些步骤使用 Windows 主机和一块已经完成配置的 Potetobot 板。

1. **准备电脑。** 使用带 Python 和 Visual Studio C++ Build Tools 的 Windows。主机按需要构建本机路由和请求辅助程序。帧工具安装 Pillow，语音转写安装 Whisper。

   ```powershell
   python -m pip install Pillow openai-whisper
   ```

2. **打开本地页面。** 在仓库根目录启动主机，并打开 [这台电脑上的 Potetobot](http://127.0.0.1:8765/)。

   ```powershell
   python .\host\gui_server.py
   ```

3. **选择机器人并连接板子。** 安装 Orca，让主机能够发现它的 CLI。Orca Bot 要先打开所选机器人的对话。Grok Bot 要打开 Windows 桌面应用并聚焦该对话。用 USB 连接 ESP32，在 **Connection** 下选择端口，再选择 **Connect**。检查转写时保持默认的语音发送关闭。

4. **检查画面和转写。** 预览一个角色。短句期间按住再松开 KEY3，转写结束后打开 **Transcript and replies**。若要让以后的语音转写发给机器人，在 **Sending options** 中打开批准。

从源码构建时，打开 ESP-IDF 5.5 环境，并在仓库根目录运行下面的命令。构建嵌入 `firmware/main` 中已跟踪的 Poteto 帧表和 blob，并生成 `firmware/build/potetobot.bin`。

```powershell
Set-Location .\firmware
idf.py build
```

要构建其他角色，先使用检出的临时副本，在其根目录、构建之前运行 `python tools/gen_frames.py --character sunny`。生成器会替换该副本中的帧表和 blob。可选值为 `poteto`、`sunny`、`A1` 和 `grok`。不加选项时生成默认的 Poteto 包。

| 板子 | 值 |
| --- | --- |
| 目标 | Waveshare ESP32-S3-Touch-AMOLED-2.16 |
| 屏幕 | 480 × 480 |
| USB 串口 | 115200, 8N1 |
| 出厂应用 | 偏移 `0x10000`，容量 8,388,608 字节 |
| 气泡字体分区 | 偏移 `0x810000`，容量 2,097,152 字节 |

可选的手动串口对等程序需要一张包含全部受支持角色的主机表。在仓库根目录的 Visual Studio 开发者 shell 中构建。

```powershell
python tools/gen_frames.py --peer-table
cl /nologo /O2 /I firmware\main /Fe:host\build\potetobot-peer.exe host\peer_main.c firmware\main\schedule.c host\build\peer_frame_table.c firmware\main\say.c
```

<a id="checks"></a>
## 检查覆盖的范围

| 范围 | 证据与限制 |
| --- | --- |
| 简化网页 | `python -B tests/test_web_browser.py` 用 Chromium 和模拟 API 检查选择、连接请求中的对话与批准、仅 GET 的恢复、安装控件和键盘操作。运行它需要安装 Playwright 和 Chromium。 |
| 板子构建预算 | `python -B tests/test_frame_budget.py` 检查 8,068,962 字节的帧预算。默认 Poteto blob 为 6,096,752 字节。 |
| 包检查 | `python -B tests/test_character_pack.py` 检查帧、语音表情和虚拟安装。加上 `--approved` 会要求并核对应单独提供的四份应用镜像。 |
| 主机检查 | `python -B host/gui_server.py --self-test` 使用环回测试端口、模拟串口和本地 Orca 替身。`python -B tests/test_upload_write.py` 用假的 esptool 检查安装。 |
| 板子记录 | [测试记录](TESTLIST.md) 记载了此前的实机烧录与启动，以及后来的模拟主机检查。这一集成候选的实机测试仍未进行。附带字体对日文假名显示后备字形。 |
| 角色安装 | 运行中的主机在写入前检查 ESP32-S3 目标、所选镜像的哈希与大小，以及端口。安装依赖已批准的应用镜像和配置的 esptool 运行器。源码检出默认没有这些本地镜像文件。 |
| 平台 | 已测量的主机是 Windows。这一网页候选在 macOS 和 Linux 上的端口处理，以及真实的 Grok 往返，尚未验证。 |

界面语言和语音识别语言是 `%APPDATA%\potetobot\gui.json` 里的两个字段。

在仓库根目录，下面的命令退出码为 0。`tests/test_frame_budget.py` 打印了 `budget ok 8068962 blob 6096752`。`tests/test_history_gate.py` 打印了 `history gate ok`。`tests/test_web_browser.py` 打印了 `web browser ok`。`host/gui_server.py --self-test` 打印了 `gui self-test ok`。`host/mvp_host.py --self-test` 打印了 `60s cut ok`、`nosend ok` 和 `self-test ok`。`tests/test_character_pack.py` 打印了 `character pack ok`，以及这些帧 blob 大小：Poteto 6,096,752 字节，Sunny 5,391,832，A1 2,538,974，Grok 1,431,634。这些 blob 不是下面表格中的已批准应用镜像。`tests/test_upload_write.py` 打印了 `upload write ok`。`tests/test_host_defects.py` 打印了 `host defects ok`。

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

## 角色安装使用已批准的应用镜像

把先前批准的镜像放在下面的本地路径。主机对照 [批准表](host/gui_packs.py) 检查精确大小、SHA-256、角色和语音表情。新构建的镜像要先经过复查并更新批准项，然后才能安装。应用写在已按相同分区布局和字体完成配置的板子的 `0x10000`。

| 角色 | 本地镜像 | 批准字节数 |
| --- | --- | ---: |
| Poteto | `firmware/packs/poteto/potetobot.bin` | 6,416,528 |
| Sunny | `firmware/packs/sunny/potetobot.bin` | 5,711,648 |
| A1 | `firmware/packs/A1/potetobot.bin` | 2,858,560 |
| Grok | `firmware/packs/grok/potetobot.bin` | 1,751,264 |

对已有环境，主机还会检查批准表中记载的旧本地构建目录。全新检出只显示角色预览。要启用安装，请另行提供镜像，并使用 ESP-IDF 5.5 安装的 esptool。从该 ESP-IDF 环境启动主机，或让 `POTETOBOT_ESPTOOL_PYTHON` 指向它的 Python。安装程序也会在配置的工具目录下查找本地 ESP-IDF 5.5 Python 环境。

<a id="limits"></a>
## 识别在 60 秒停止，语音发送保持关闭

一条语句是 16 kHz 单声道有符号 16 位音频。`host/aud_frame.py` 停在 1,920,000 字节，也就是 60.0 秒。更长的总量会被拒绝，不会返回。默认识别语言是韩语（`ko`）。中文（`zh`）、日语（`ja`）和英语（`en`）使用同一个上限。`python -B host/mvp_host.py --self-test` 在组装一段 200,000 字节的截断后打印了 `60s cut ok`。这段长度超过旧的 6.0 秒上限 192,000 字节。这次运行没有转写一段 60 秒录音。

停止的会话从 `autoSend` false 开始。韩语页面的状态是 음성 무발송。英语页面是 “Automatic voice sending off”。`python -B tests/test_web_browser.py` 在带模拟 API 的 Chromium 中退出码为 0。首次绘制没有记录 POST。它检查的连接正文里 `autoSend` 为 false，状态为 음성 무발송。打开再关闭批准只改变该状态，没有调用真实机器人。非布尔的 `autoSend` 值会被主机自检拒绝。

这次运行没有打开板子端口，没有使用麦克风，没有烧录固件，也没有向真实代理发送请求。主机自检列出了这台电脑的串口，然后使用模拟端口。这个页面的实机测试仍未进行。气泡字体对日文假名仍然绘制后备字形。

<a id="credits"></a>
## 素材从哪里来

- Poteto、Sunny 和其他角色帧在 [assets/frames](assets/frames)。帧包生成器是 [tools/gen_frames.py](tools/gen_frames.py)。[角色画稿生成器](tools/draw_board_packs.py) 单独绘制 480 × 480 的 A1 和 Grok 板载帧，并从 Sunny 的原图制作动作帧。
- Orca 的 A1、B1、I1、E1、R3、T1 WebP 预览 © 2026 Lovecast Inc.。A1 另有单独绘制的板载图像。B1、I1、E1、R3 和 T1 是浏览器预览。[头像署名和 MIT 声明](assets/avatars/NOTICE)。
- 气泡字体和 ASCII 后备使用 GNU Unifont 16.0.04。[字体许可和来源声明](firmware/font/LICENSE.txt)。
