# Potetobot

**Parlez à un bot avec le bouton KEY3 d'un ESP32, par un PC Windows.**

Un écran rond de 480 × 480 anime un personnage et montre la réponse dans une bulle. La page web locale affiche la connexion, le bot et le personnage.

[English](README.md) · [한국어](README.ko.md) · [简体中文](README.zh-CN.md) · [हिन्दी](README.hi.md) · [Español](README.es.md) · [العربية](README.ar.md) · **Français** · [বাংলা](README.bn.md)

[Écran](#screen) · [Connexion](#connection) · [Démarrage rapide](#start) · [Vérification](#checks) · [Limites](#limits) · [Crédits](#credits)

<a id="screen"></a>
## La page d'accueil a trois commandes

| Zone | Ce que vous pouvez faire |
| --- | --- |
| **Connexion** | Voir l'état de la connexion et de l'envoi vocal. Choisir le port de la carte, puis connecter ou déconnecter. |
| **Bot** | Choisir Orca Bot ou Grok Bot. Avec Orca, choisir un bot détecté, puis une conversation si plusieurs sont ouvertes. |
| **Personnage ESP32** | Choisir un personnage à prévisualiser. Avec un paquet approuvé correspondant, ouvrir **More settings → Install character** pour l'installer sur la carte. |

**Transcript and replies** apparaît quand il y a un résultat. **More settings** contient aussi la langue, les demandes de texte directes, l'essai virtuel et le diagnostic. L'interface est en coréen et en anglais. Whisper a une langue de reconnaissance séparée : coréen, chinois mandarin, japonais et anglais.

| Poteto au repos | Sunny au repos |
| --- | --- |
| <img src="assets/frames/poteto/idle/f00.png" alt="Poteto avec des lunettes rondes à côté d'une patate douce" width="220"> | <img src="assets/frames/sunny/idle/f00.png" alt="Sunny avec des lunettes de soleil et un journal" width="220"> |

Ce sont des images du projet. Les contrôles du navigateur sur le premier écran ont utilisé une connexion et des bots simulés.

<a id="connection"></a>
## Le PC relie la carte et le bot

```mermaid
flowchart LR
    Web["Navigateur sur 127.0.0.1"] <-->|"Session et choix"| Host["Hôte Windows"]
    Board["ESP32-S3 et KEY3"] -->|"Série USB · trames audio"| Host
    Host -->|"Série USB · indications d'écran"| Board
    Host <-->|"Voix approuvée ou demande de texte explicite"| Bot["Orca Bot ou route Grok Bot disponible"]
```

Maintenez KEY3 pour capter la parole et relâchez-le pour transcrire. Whisper tourne sur le PC. Une nouvelle session laisse l'envoi vocal automatique arrêté. Vous pouvez lire la transcription en local, puis utiliser **Sending options** pour approuver l'envoi automatique des prochaines phrases ou pour l'arrêter. **More settings → Send a message** n'envoie que le texte que vous soumettez. Recharger la page relit la session active, y compris son approbation, depuis l'hôte.

L'hôte écoute en boucle locale. La découverte des bots Orca utilise `orca bot list --json`. Une conversation fermée ou ambiguë bloque la remise tant que la route n'est pas fixée. Grok Bot utilise les contrôles d'accessibilité de l'application de bureau Windows quand la conversation est prête. Un lien de partage Grok ouvre l'application et peut remplir le brouillon. Envoyer depuis ce lien demande une action séparée dans l'application.

<a id="start"></a>
## Démarrage rapide

Ces étapes utilisent l'hôte Windows et une carte Potetobot déjà provisionnée.

1. **Préparez le PC.** Utilisez Windows avec Python et les Visual Studio C++ Build Tools. L'hôte construit ses aides natives de route et de requête quand il en a besoin. Installez Pillow pour les outils d'images et Whisper pour la transcription.

   ```powershell
   python -m pip install Pillow openai-whisper
   ```

2. **Ouvrez la page locale.** Depuis la racine du dépôt, démarrez l'hôte et ouvrez [Potetobot sur ce PC](http://127.0.0.1:8765/).

   ```powershell
   python .\host\gui_server.py
   ```

3. **Choisissez un bot et connectez la carte.** Installez Orca pour que l'hôte trouve son CLI. Pour Orca Bot, ouvrez une conversation du bot choisi. Pour Grok Bot, ouvrez l'application de bureau Windows et placez la conversation au premier plan. Branchez l'ESP32 en USB, choisissez son port sous **Connection**, puis **Connect**. Laissez l'envoi vocal par défaut arrêté pour vérifier la transcription.

4. **Vérifiez l'écran et la transcription.** Prévisualisez un personnage. Maintenez puis relâchez KEY3 pour une courte phrase, puis ouvrez **Transcript and replies** après la transcription. Pour remettre au bot les prochaines transcriptions vocales, activez l'approbation sous **Sending options**.

Pour une construction depuis les sources, ouvrez un environnement ESP-IDF 5.5 et lancez les commandes ci-dessous depuis la racine du dépôt. La construction embarque la table et le blob Poteto suivis dans `firmware/main` et produit `firmware/build/potetobot.bin`.

```powershell
Set-Location .\firmware
idf.py build
```

Pour un autre personnage, utilisez une copie de travail du checkout et lancez `python tools/gen_frames.py --character sunny` à sa racine avant de construire. Le générateur remplace la table et le blob de cette copie. Les choix sont `poteto`, `sunny`, `A1` et `grok`. Sans option, le générateur produit le paquet Poteto par défaut.

| Détail de la carte | Valeur |
| --- | --- |
| Cible | Waveshare ESP32-S3-Touch-AMOLED-2.16 |
| Écran | 480 × 480 |
| Série USB | 115200, 8N1 |
| Application d'usine | Décalage `0x10000`, capacité 8 388 608 octets |
| Partition de la police de bulle | Décalage `0x810000`, capacité 2 097 152 octets |

Pour le pair série manuel, facultatif, produisez une table d'hôte avec tous les personnages pris en charge. Construisez-la depuis un shell développeur Visual Studio à la racine du dépôt.

```powershell
python tools/gen_frames.py --peer-table
cl /nologo /O2 /I firmware\main /Fe:host\build\potetobot-peer.exe host\peer_main.c firmware\main\schedule.c host\build\peer_frame_table.c firmware\main\say.c
```

<a id="checks"></a>
## Ce que couvrent les contrôles

| Portée | Preuve et limites |
| --- | --- |
| Page web simplifiée | `python -B tests/test_web_browser.py` utilise Chromium et une API simulée pour vérifier la sélection, la conversation et l'approbation dans une demande de connexion, la restauration en GET seul, les commandes d'installation et le clavier. Installez Playwright et Chromium pour le lancer. |
| Budget de construction | `python -B tests/test_frame_budget.py` vérifie le budget de 8 068 962 octets. Le blob Poteto par défaut fait 6 096 752 octets. |
| Paquets | `python -B tests/test_character_pack.py` vérifie les images, les expressions vocales et l'installation virtuelle. Ajoutez `--approved` pour exiger et vérifier les quatre images d'application fournies à part. |
| Hôte | `python -B host/gui_server.py --self-test` utilise un port de test en boucle locale, une série simulée et un substitut local d'Orca. `python -B tests/test_upload_write.py` vérifie l'installation avec un faux esptool. |
| Historique de la carte | Le [relevé d'essais](TESTLIST.md) documente un flash et un démarrage physiques antérieurs, puis les contrôles d'hôte simulés. L'essai physique de ce candidat intégré reste en attente. La police fournie dessine un repli pour les kana japonais. |
| Installation des personnages | L'hôte en service vérifie la cible ESP32-S3, l'empreinte et la taille de l'image choisie, et le port, avant d'écrire. L'installation dépend de l'image d'application approuvée et du lanceur esptool configuré. Un checkout des sources n'a pas ces fichiers locaux par défaut. |
| Plateforme | L'hôte mesuré est Windows. Le traitement des ports sous macOS et Linux, et un aller-retour Grok réel avec cette page, restent non vérifiés. |

La langue de l'interface et la langue de reconnaissance sont des champs séparés de `%APPDATA%\potetobot\gui.json`.

Depuis la racine du dépôt, ces commandes se sont terminées avec le code 0. `tests/test_frame_budget.py` a affiché `budget ok 8068962 blob 6096752`. `tests/test_history_gate.py` a affiché `history gate ok`. `tests/test_web_browser.py` a affiché `web browser ok`. `host/gui_server.py --self-test` a affiché `gui self-test ok`. `host/mvp_host.py --self-test` a affiché `60s cut ok`, `nosend ok` et `self-test ok`. `tests/test_character_pack.py` a affiché `character pack ok` et ces tailles de blobs d'images : Poteto 6 096 752 octets, Sunny 5 391 832, A1 2 538 974 et Grok 1 431 634. Ces blobs ne sont pas les images d'application approuvées du tableau ci-dessous. `tests/test_upload_write.py` a affiché `upload write ok`. `tests/test_host_defects.py` a affiché `host defects ok`.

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

## L'installation utilise des images d'application approuvées

Placez les images déjà approuvées aux chemins locaux ci-dessous. L'hôte compare la taille exacte, le SHA-256, le personnage et les expressions vocales à [la table d'approbation](host/gui_packs.py). Une image nouvellement construite doit être revue et son entrée mise à jour avant l'installation. L'application est écrite à `0x10000` sur une carte provisionnée avec la même table de partitions et la même police.

| Personnage | Image locale | Octets approuvés |
| --- | --- | ---: |
| Poteto | `firmware/packs/poteto/potetobot.bin` | 6 416 528 |
| Sunny | `firmware/packs/sunny/potetobot.bin` | 5 711 648 |
| A1 | `firmware/packs/A1/potetobot.bin` | 2 858 560 |
| Grok | `firmware/packs/grok/potetobot.bin` | 1 751 264 |

Sur une installation existante, l'hôte vérifie aussi les anciens répertoires de construction locaux indiqués dans la table. Un checkout neuf ne montre que les aperçus. Pour activer l'installation, fournissez les images à part et utilisez l'esptool installé par ESP-IDF 5.5. Lancez l'hôte depuis cet environnement, ou pointez `POTETOBOT_ESPTOOL_PYTHON` vers son Python. L'installateur cherche aussi un Python ESP-IDF 5.5 local sous le répertoire d'outils configuré.

<a id="limits"></a>
## La reconnaissance s'arrête à 60 secondes, et l'envoi vocal reste arrêté

Une phrase est de l'audio mono 16 kHz en entiers signés de 16 bits. `host/aud_frame.py` s'arrête à 1 920 000 octets, soit 60,0 secondes. Un total plus long est refusé et n'est pas renvoyé. La langue de reconnaissance par défaut est le coréen (`ko`). Le chinois (`zh`), le japonais (`ja`) et l'anglais (`en`) utilisent le même plafond. `python -B host/mvp_host.py --self-test` a affiché `60s cut ok` après avoir assemblé une coupe de 200 000 octets, au-delà de l'ancien plafond de 6,0 secondes et de 192 000 octets. Cette exécution n'a pas transcrit un enregistrement de 60 secondes.

Une session arrêtée commence avec `autoSend` à false. Sur la page coréenne, l'indicateur affiche 음성 무발송. Sur la page anglaise, il affiche « Automatic voice sending off ». `python -B tests/test_web_browser.py` s'est terminé avec le code 0 dans Chromium face à une API simulée. Le premier affichage n'a enregistré aucun POST. Le corps de connexion vérifié avait `autoSend` à false, et l'indicateur affichait 음성 무발송. Activer puis retirer l'approbation a changé cet indicateur et n'a pas appelé un bot réel. Une valeur `autoSend` qui n'est pas booléenne est refusée par l'autotest de l'hôte.

Cette exécution n'a pas ouvert de port de carte, n'a pas utilisé de microphone, n'a pas flashé le micrologiciel et n'a pas envoyé de demande à un agent réel. L'autotest de l'hôte a listé les ports série du PC, puis a utilisé un port simulé. L'essai physique de cette page reste en attente. La police de la bulle dessine encore un repli pour les kana japonais.

<a id="credits"></a>
## D'où viennent les éléments

- Les images de Poteto, Sunny et des autres personnages sont dans [assets/frames](assets/frames). Le générateur de paquets est [tools/gen_frames.py](tools/gen_frames.py). [Le générateur de dessins](tools/draw_board_packs.py) dessine à part les images de carte A1 et Grok en 480 × 480 et fabrique le mouvement de Sunny à partir de ses originaux.
- Les aperçus WebP A1, B1, I1, E1, R3 et T1 d'Orca sont © 2026 Lovecast Inc. A1 a ses propres images de carte. B1, I1, E1, R3 et T1 sont des aperçus de navigateur. [Attribution des avatars et avis MIT](assets/avatars/NOTICE).
- La police de la bulle et le repli ASCII utilisent GNU Unifont 16.0.04. [Licence et origine de la police](firmware/font/LICENSE.txt).
