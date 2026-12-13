# Potetobot

**Habla con un bot desde el botón KEY3 de un ESP32 a través de un PC con Windows.**

Una pantalla redonda de 480 × 480 anima un personaje y muestra la respuesta en un globo. La página web local muestra la conexión, el bot y el personaje.

[English](README.md) · [한국어](README.ko.md) · [简体中文](README.zh-CN.md) · [हिन्दी](README.hi.md) · **Español** · [العربية](README.ar.md) · [Français](README.fr.md) · [বাংলা](README.bn.md)

[Pantalla](#screen) · [Conexión](#connection) · [Inicio rápido](#start) · [Verificación](#checks) · [Límites](#limits) · [Créditos](#credits)

<a id="screen"></a>
## La página de inicio tiene tres controles

| Zona | Qué puedes hacer |
| --- | --- |
| **Conexión** | Ver el estado de la conexión y del envío de voz. Elegir el puerto de la placa y conectar o desconectar. |
| **Bot** | Elegir Orca Bot o Grok Bot. Con Orca, elige un bot detectado y, si hay varias conversaciones abiertas, una de ellas. |
| **Personaje ESP32** | Elegir un personaje para previsualizarlo. Con un paquete aprobado que coincida, abre **More settings → Install character** para instalarlo en la placa. |

**Transcript and replies** aparece cuando hay un resultado. **More settings** también contiene el idioma, las peticiones de texto directas, la prueba virtual y el diagnóstico. La interfaz está en coreano e inglés. Whisper tiene un idioma de reconocimiento aparte: coreano, chino mandarín, japonés e inglés.

| Poteto en espera | Sunny en espera |
| --- | --- |
| <img src="assets/frames/poteto/idle/f00.png" alt="Poteto con gafas redondas junto a un boniato" width="220"> | <img src="assets/frames/sunny/idle/f00.png" alt="Sunny con gafas de sol y un periódico" width="220"> |

Son fotogramas del proyecto. Las comprobaciones del navegador en la primera pantalla usaron una conexión y bots simulados.

<a id="connection"></a>
## El PC une la placa y el bot

```mermaid
flowchart LR
    Web["Navegador en 127.0.0.1"] <-->|"Sesión y elecciones"| Host["Host de Windows"]
    Board["ESP32-S3 y KEY3"] -->|"Serie USB · fotogramas de audio"| Host
    Host -->|"Serie USB · avisos de pantalla"| Board
    Host <-->|"Voz aprobada o petición de texto explícita"| Bot["Orca Bot o ruta Grok Bot disponible"]
```

Mantén KEY3 para capturar la voz y suéltalo para transcribir. Whisper se ejecuta en el PC. Una sesión nueva deja apagado el envío automático de voz. Puedes revisar la transcripción en local y usar **Sending options** para aprobar el envío automático de las siguientes frases o para apagarlo. **More settings → Send a message** envía solo el texto que entregas. Al recargar, la página lee del host la sesión activa, incluido el estado de aprobación.

El host escucha en loopback. El descubrimiento de bots de Orca usa `orca bot list --json`. Una conversación cerrada o ambigua bloquea la entrega hasta que la ruta queda resuelta. Grok Bot usa los controles de accesibilidad de la aplicación de escritorio de Windows cuando la conversación está lista. Un enlace compartido de Grok abre la aplicación y puede rellenar el borrador. Enviar desde ese enlace exige una acción aparte en la aplicación.

<a id="start"></a>
## Inicio rápido

Estos pasos usan el host de Windows y una placa Potetobot ya aprovisionada.

1. **Prepara el PC.** Usa Windows con Python y las Visual Studio C++ Build Tools. El host construye sus ayudas nativas de ruta y de petición cuando las necesita. Instala Pillow para las herramientas de fotogramas y Whisper para la transcripción.

   ```powershell
   python -m pip install Pillow openai-whisper
   ```

2. **Abre la página local.** Desde la raíz del repositorio, arranca el host y abre [Potetobot en este PC](http://127.0.0.1:8765/).

   ```powershell
   python .\host\gui_server.py
   ```

3. **Elige un bot y conecta la placa.** Instala Orca para que el host encuentre su CLI. Para Orca Bot, abre una conversación del bot elegido. Para Grok Bot, abre la aplicación de escritorio de Windows y enfoca la conversación. Conecta el ESP32 por USB, elige su puerto en **Connection** y pulsa **Connect**. Deja apagado el envío de voz predeterminado para comprobar la transcripción.

4. **Revisa la pantalla y la transcripción.** Previsualiza un personaje. Mantén y suelta KEY3 durante una frase corta y, tras la transcripción, abre **Transcript and replies**. Para entregar al bot las transcripciones de voz siguientes, activa la aprobación en **Sending options**.

Para una compilación desde el código, abre un entorno ESP-IDF 5.5 y ejecuta estos comandos desde la raíz del repositorio. La compilación incrusta la tabla y el blob de fotogramas de Poteto que están en `firmware/main` y produce `firmware/build/potetobot.bin`.

```powershell
Set-Location .\firmware
idf.py build
```

Para otro personaje, usa una copia de trabajo del checkout y ejecuta `python tools/gen_frames.py --character sunny` en su raíz antes de compilar. El generador sustituye la tabla y el blob de esa copia. Los valores admitidos son `poteto`, `sunny`, `A1` y `grok`. Sin opción, el generador produce el paquete Poteto predeterminado.

| Detalle de la placa | Valor |
| --- | --- |
| Objetivo | Waveshare ESP32-S3-Touch-AMOLED-2.16 |
| Pantalla | 480 × 480 |
| Serie USB | 115200, 8N1 |
| Aplicación de fábrica | Desplazamiento `0x10000`, capacidad 8.388.608 bytes |
| Partición de la fuente del globo | Desplazamiento `0x810000`, capacidad 2.097.152 bytes |

Para el par serie manual opcional, genera una tabla del host con todos los personajes admitidos. Compílala desde un shell de desarrollador de Visual Studio en la raíz del repositorio.

```powershell
python tools/gen_frames.py --peer-table
cl /nologo /O2 /I firmware\main /Fe:host\build\potetobot-peer.exe host\peer_main.c firmware\main\schedule.c host\build\peer_frame_table.c firmware\main\say.c
```

<a id="checks"></a>
## Qué cubren las comprobaciones

| Ámbito | Evidencia y límites |
| --- | --- |
| Página web simplificada | `python -B tests/test_web_browser.py` usa Chromium y una API simulada para comprobar la selección, la conversación y la aprobación en una petición de conexión, la restauración solo con GET, los controles de instalación y el teclado. Instala Playwright y Chromium para ejecutarlo. |
| Presupuesto de compilación | `python -B tests/test_frame_budget.py` comprueba el presupuesto de 8.068.962 bytes. El blob Poteto predeterminado ocupa 6.096.752 bytes. |
| Paquetes | `python -B tests/test_character_pack.py` comprueba fotogramas, expresiones de voz e instalación virtual. Añade `--approved` para exigir y verificar las cuatro imágenes de aplicación suministradas aparte. |
| Host | `python -B host/gui_server.py --self-test` usa un puerto de prueba en loopback, serie simulada y un sustituto local de Orca. `python -B tests/test_upload_write.py` comprueba la instalación con un esptool falso. |
| Historial de la placa | El [registro de pruebas](TESTLIST.md) documenta un flasheo y arranque físicos anteriores y las comprobaciones simuladas posteriores. La prueba física de este candidato integrado sigue pendiente. La fuente incluida dibuja un respaldo para el kana japonés. |
| Instalación de personajes | El host en marcha comprueba el objetivo ESP32-S3, el hash y el tamaño de la imagen elegida, y el puerto, antes de escribir. La instalación depende de la imagen de aplicación aprobada y del ejecutor esptool configurado. Un checkout de fuentes no trae esos archivos locales. |
| Plataforma | El host medido es Windows. El manejo de puertos en macOS y Linux y un recorrido real de Grok con esta página siguen sin verificarse. |

El idioma de la interfaz y el idioma de reconocimiento usan campos distintos en `%APPDATA%\potetobot\gui.json`.

Desde la raíz del repositorio, estos comandos salieron con código 0. `tests/test_frame_budget.py` imprimió `budget ok 8068962 blob 6096752`. `tests/test_history_gate.py` imprimió `history gate ok`. `tests/test_web_browser.py` imprimió `web browser ok`. `host/gui_server.py --self-test` imprimió `gui self-test ok`. `host/mvp_host.py --self-test` imprimió `60s cut ok`, `nosend ok` y `self-test ok`. `tests/test_character_pack.py` imprimió `character pack ok` y estos tamaños de blob de fotogramas: Poteto 6.096.752 bytes, Sunny 5.391.832, A1 2.538.974 y Grok 1.431.634. Esos blobs no son las imágenes de aplicación aprobadas de la tabla siguiente. `tests/test_upload_write.py` imprimió `upload write ok`. `tests/test_host_defects.py` imprimió `host defects ok`.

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

## La instalación usa imágenes de aplicación aprobadas

Coloca las imágenes ya aprobadas en las rutas locales de abajo. El host compara el tamaño exacto, el SHA-256, el personaje y las expresiones de voz con [la tabla de aprobación](host/gui_packs.py). Una imagen recién compilada necesita revisión y una entrada actualizada antes de instalarse. La aplicación se escribe en `0x10000` de una placa aprovisionada con la misma disposición de particiones y la misma fuente.

| Personaje | Imagen local | Bytes aprobados |
| --- | --- | ---: |
| Poteto | `firmware/packs/poteto/potetobot.bin` | 6.416.528 |
| Sunny | `firmware/packs/sunny/potetobot.bin` | 5.711.648 |
| A1 | `firmware/packs/A1/potetobot.bin` | 2.858.560 |
| Grok | `firmware/packs/grok/potetobot.bin` | 1.751.264 |

En instalaciones anteriores, el host también revisa los directorios de compilación locales antiguos que figuran en la tabla. Un checkout nuevo solo muestra vistas previas. Para activar la instalación, aporta las imágenes por separado y usa el esptool de ESP-IDF 5.5. Arranca el host desde ese entorno, o apunta `POTETOBOT_ESPTOOL_PYTHON` a su Python. El instalador también busca un Python local de ESP-IDF 5.5 bajo el directorio de herramientas configurado.

<a id="limits"></a>
## El reconocimiento se detiene a los 60 segundos y el envío de voz sigue apagado

Una frase es audio mono de 16 kHz con muestras de 16 bits con signo. `host/aud_frame.py` se detiene en 1.920.000 bytes, que son 60,0 segundos. Un total mayor se rechaza y no se devuelve. El idioma de reconocimiento predeterminado es el coreano (`ko`). El chino (`zh`), el japonés (`ja`) y el inglés (`en`) usan el mismo tope. `python -B host/mvp_host.py --self-test` imprimió `60s cut ok` tras ensamblar un corte de 200.000 bytes, por encima del antiguo tope de 6,0 segundos y 192.000 bytes. Esta ejecución no transcribió una grabación de 60 segundos.

Una sesión detenida empieza con `autoSend` en false. En la página en coreano el indicador dice 음성 무발송. En la página en inglés dice «Automatic voice sending off». `python -B tests/test_web_browser.py` salió con código 0 en Chromium contra una API simulada. El primer pintado no registró ningún POST. El cuerpo de conexión comprobado tenía `autoSend` en false y el indicador decía 음성 무발송. Activar y desactivar la aprobación cambió ese indicador y no llamó a un bot real. Un `autoSend` que no es booleano lo rechaza la autoprueba del host.

Esta ejecución no abrió un puerto de la placa, no usó un micrófono, no flasheó el firmware y no envió una petición a un agente real. La autoprueba del host enumeró los puertos serie del PC y después usó un puerto simulado. La prueba física de esta página sigue pendiente. La fuente del globo sigue dibujando un respaldo para el kana japonés.

<a id="credits"></a>
## De dónde salen los materiales

- Los fotogramas de Poteto, Sunny y los demás personajes están en [assets/frames](assets/frames). El generador de paquetes es [tools/gen_frames.py](tools/gen_frames.py). [El generador de dibujos](tools/draw_board_packs.py) dibuja por separado los fotogramas de placa de A1 y Grok a 480 × 480 y crea el movimiento de Sunny a partir de sus originales.
- Las vistas WebP de A1, B1, I1, E1, R3 y T1 de Orca son © 2026 Lovecast Inc. A1 tiene imágenes de placa dibujadas aparte. B1, I1, E1, R3 y T1 son vistas del navegador. [Atribución de avatares y aviso MIT](assets/avatars/NOTICE).
- La fuente del globo y el respaldo ASCII usan GNU Unifont 16.0.04. [Licencia y origen de la fuente](firmware/font/LICENSE.txt).
