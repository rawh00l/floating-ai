# Floating AI — Windows Desktop App & Chrome Extension

[![Latest Release](https://img.shields.io/github/v/release/rawh00l/floating-ai?label=Download%20Latest&color=6366f1)](https://github.com/rawh00l/floating-ai/releases/latest)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11%20%7C%20Chrome%20MV3-blue)](#downloads)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

A lightweight, always-on-top floating AI assistant powered by the Gemini API — available both as a **standalone Windows `.exe` app** (works above every app & browser) and as a **Chrome / Edge / Brave Manifest V3 Extension** (works directly inside browser tabs).

---

## Downloads

| Edition | Best For | Direct Download |
| :--- | :--- | :--- |
| **Windows Desktop App (`.exe`)** | System-wide floating window above all apps, `Ctrl+Alt+G` everywhere, continuous region **Auto-Watch OCR** | **[Download FloatingGeminiAI_Setup.exe](https://github.com/rawh00l/floating-ai/releases/latest/download/FloatingGeminiAI_Setup.exe)** |
| **Chrome / Edge Extension (`.zip`)** | Instant floating Shadow DOM widget inside browser tabs (`Alt+Shift+G`), tab/area capture & page text reader | **[Download FloatingAI-ChromeExtension.zip](https://github.com/rawh00l/floating-ai/releases/latest/download/FloatingAI-ChromeExtension.zip)** |

### 1-Command Auto-Download & Install (Windows `.exe`)
Run this in **PowerShell** to automatically download and install the latest Windows `.exe`:

```powershell
irm https://raw.githubusercontent.com/rawh00l/floating-ai/main/install.ps1 | iex
```

---

## Windows App vs Chrome Extension

| Feature | Windows App (`.exe`) | Chrome Extension (MV3) |
| :--- | :---: | :---: |
| Always on top above browsers & all apps | ✅ (`HWND_TOPMOST`) | Inside active tab |
| `0% – 100%` Transparency slider | ✅ | ✅ |
| Global shortcut | `Ctrl+Alt+G` (system-wide) | `Alt+Shift+G` (browser) |
| Single-click Hide + restore | ✅ (+ System Tray) | ✅ (`Hide` button) |
| Drag-to-select Area OCR → Auto-Answer | ✅ | ✅ |
| Continuous Auto-Watch on page change | ✅ (`OCRWorker` + `AnswerWorker`) | Manual `Area` / `Tab` / `Text` |
| Auto-model discovery (`auto`) & fallback | ✅ | ✅ |
| In-app GitHub auto-updater | ✅ | — |

---

## Quick Start Guide

### A. Windows Desktop App (`FloatingGeminiAI_Setup.exe`)
1. **[Download FloatingGeminiAI_Setup.exe](https://github.com/rawh00l/floating-ai/releases/latest/download/FloatingGeminiAI_Setup.exe)** and run it (installs to `%LOCALAPPDATA%\Programs\FloatingGeminiAI` with Desktop & Start Menu shortcuts, no admin required).
2. Create a free API key at [Google AI Studio](https://aistudio.google.com/apikey).
3. Open **Floating AI** → in the `⚙` Settings bar, paste your **API Key** and click **Save** (right next to the input box).
4. Use it anywhere:
   - **`Ctrl+Alt+G`**: Show / Hide & focus from anywhere on your PC. Pressing it while hidden opens a quick prompt (`Screen read? [ Select Area ] [ Full ] [ No ]`).
   - **`Trans` Slider (`0%–100%`)**: Make the window as translucent or invisible as you want (`100%` = invisible; press `Ctrl+Alt+G` or use the tray icon to bring it back).
   - **`Area` + `Watch`**: Drag-select any region of your screen. `OCRWorker` extracts text from that spot and `AnswerWorker` automatically answers it — and whenever the content in that region changes, it repeats automatically until you click **`Watch`** off.
   - **`Update` (`⚙` Settings)**: One-click check & auto-download for newer GitHub Releases.

---

### B. Chrome / Edge / Brave Extension (`chrome-extension/`)

#### Install in 30 Seconds (Any Chromium Browser)
1. **[Download FloatingAI-ChromeExtension.zip](https://github.com/rawh00l/floating-ai/releases/latest/download/FloatingAI-ChromeExtension.zip)** and extract it to a folder (or use the `chrome-extension/` folder from this repo).
2. Open `chrome://extensions` (or `edge://extensions`).
3. Turn ON **Developer mode** (top-right toggle).
4. Click **Load unpacked** and select the extracted folder (containing `manifest.json`).
5. Click the **Floating AI** toolbar icon → paste your Gemini API key → click **Save**.
6. Press **`Alt+Shift+G`** on any webpage (or click **Open Floating Overlay**) to toggle the draggable, resizable, `0%–100%` transparent floating widget inside that tab:
   - **`Area`**: Drag-select any section of the webpage → OCR → Answer.
   - **`Tab`**: Capture the visible tab screenshot → OCR → Answer.
   - **`Text`**: Read highlighted text (or visible page text) instantly.

#### Publishing to the Chrome Web Store (Public Store Listing)
`FloatingAI-ChromeExtension.zip` is already Manifest V3 compliant with minimal permissions (`activeTab`, `scripting`, `storage`) and scoped `host_permissions` (`https://generativelanguage.googleapis.com/*`). To make it publicly installable by anyone from the Chrome Web Store:
1. Open the [Chrome Web Store Developer Dashboard](https://chrome.google.com/webstore/devconsole) (requires a Google developer account).
2. Click **New Item** and upload `FloatingAI-ChromeExtension.zip`.
3. Fill in the store listing description, screenshots, and privacy justification:
   - `activeTab` & `scripting`: Injects the floating assistant overlay and captures the active tab only when triggered by user click or `Alt+Shift+G`.
   - `storage`: Stores the user's API key, model preference, and transparency slider value locally in `chrome.storage.local`.
   - Single-purpose & data use: Only sends user prompts or user-captured tab/area images directly to `generativelanguage.googleapis.com` using the user's own API key.
4. Submit for review.

---

## Run or Build from Source (Developers)

Requires **Python 3.11+** on Windows (runtime uses Python standard library only):

```powershell
git clone https://github.com/rawh00l/floating-ai.git
cd floating-ai
python app.py
```

To build `FloatingGeminiAI_Setup.exe` and `FloatingAI-ChromeExtension.zip` locally:

```powershell
python -m pip install -r requirements-dev.txt
python make_icon.py
python -m PyInstaller --noconfirm --clean --onedir --windowed --icon "app.ico" --add-data "app.ico;." --name "FloatingGeminiAI" "app.py"
python -m PyInstaller --noconfirm --clean --onefile --windowed --icon "app.ico" --add-data "app.ico;." --add-data "dist\FloatingGeminiAI;FloatingGeminiAI" --name "FloatingGeminiAI_Setup" "installer.py"
Compress-Archive -Path "chrome-extension\*" -DestinationPath "dist\FloatingAI-ChromeExtension.zip" -Force
```

---

## Privacy & Security

- **Desktop App:** API keys and settings are stored **locally only** in `%APPDATA%\FloatingGeminiAI\config.json`.
- **Browser Extension:** API keys and preferences are stored **locally only** in `chrome.storage.local`.
- **No Middleman Server:** Requests go directly from your machine/browser to `https://generativelanguage.googleapis.com`.
- `config.json`, `build/`, and `dist/` are excluded via `.gitignore`.

---

## License

[MIT](LICENSE)
