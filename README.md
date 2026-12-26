# Floating AI (Windows)

A lightweight, always-on-top floating Windows AI assistant powered by the Google Gemini API — with **0–100% transparency**, **global shortcut (`Ctrl+Alt+G`)**, **single-click hide**, **drag-to-select screen area OCR**, **continuous auto-watch on page change**, and **one-click GitHub auto-updates**.

Built purely with **Python 3.11 standard library + Windows Win32 API** (zero Electron/Chromium bloat, zero external runtime dependencies).

---

## Quick Auto-Download & Install (Windows)

### Option 1: Direct Installer Download (Recommended)
Download the latest Windows installer directly from GitHub Releases:

- **[Download FloatingGeminiAI_Setup.exe](https://github.com/rawh00l/floating-ai/releases/latest/download/FloatingGeminiAI_Setup.exe)**

Double-click `FloatingGeminiAI_Setup.exe` and click **Install Now**. It installs to `%LOCALAPPDATA%\Programs\FloatingGeminiAI`, creates Desktop & Start Menu shortcuts, optionally enables Windows startup, and supports clean uninstall from **Windows Settings → Apps**.

### Option 2: 1-Command PowerShell Auto-Downloader
Open **PowerShell** and run:

```powershell
irm https://raw.githubusercontent.com/rawh00l/floating-ai/main/install.ps1 | iex
```

This automatically downloads the latest `FloatingGeminiAI_Setup.exe` from GitHub Releases and launches the installer.

### Option 3: Run from Source (No Build Needed)
Requires **Python 3.11+** on Windows:

```powershell
git clone https://github.com/rawh00l/floating-ai.git
cd floating-ai
python app.py
```

Or double-click `Launch Floating AI.vbs` / `run.bat` to start without a console window.

---

## Key Features

- **Always on Top (`HWND_TOPMOST`):** Stays pinned above browsers, editors, and normal Windows apps even while you click or type in other windows.
- **0% – 100% Transparency Slider:** Adjust opacity from completely solid (`0%` transparency) down to completely invisible (`100%` transparency). Pressing the global shortcut or clicking **Reset Transparency** in the system tray restores visibility anytime.
- **Global Shortcut (`Ctrl+Alt+G`):** Show, hide, and focus the app from anywhere on your PC (customizable in `⚙` Settings).
- **Single-Click Hide & System Tray:** Click **`Hide`** once to minimize to the background while keeping the global shortcut and system tray icon active.
- **Shortcut Screen Prompt:** Opening from hidden state with `Ctrl+Alt+G` shows a quick inline prompt (`Screen read? [ Select Area ] [ Full ] [ No ]`) — type immediately or click `No` for normal chat.
- **Region OCR + Continuous Auto-Watch (`Area` + `Watch`):**
  1. Click **`Area`** (or **`Select Area`**) and drag over any region of your screen.
  2. Dedicated **`OCRWorker`** extracts visible text from that spot.
  3. Dedicated **`AnswerWorker`** automatically answers/solves the extracted text.
  4. **`Watch`** monitors that region locally (`BitBlt` + fast strided pixel diff, zero API calls while idle) and automatically re-runs **OCR → Answer** whenever content in that spot changes, until you toggle **`Watch`** off.
- **Automatic Model Discovery & Fallback:** Automatically queries `/v1beta/models` for the newest compatible Flash model (`auto` mode) and falls back seamlessly across available models on `404` / `429 (limit: 0)` / `503` / timeout.
- **In-App Auto-Updater:** Open `⚙` Settings and click **`v1.0.0 • Update`** to check GitHub Releases and auto-download/install newer versions.

---

## First-Time Setup Guide

1. Launch **Floating AI** from Desktop or Start Menu (or press `Ctrl+Alt+G`).
2. Get a free API key from [Google AI Studio](https://aistudio.google.com/apikey).
3. In the top Settings (`⚙`) bar, paste your **API Key** and click **Save** (right next to the input box).
4. Optional settings in `⚙`:
   - **Model:** Leave on **`auto`** (recommended) or pick any compatible model from the dropdown.
   - **Key:** Customize your global shortcut (e.g., `Ctrl+Alt+G`, `Ctrl+Shift+Space`, `F8`).
   - **Start with Windows:** Keep the background shortcut ready after reboot (`--tray` silent start).
5. Ask anything in the bottom box (`Enter` to send, `Shift+Enter` for newline), or use **`Area`** / **`Screen`** to read your screen.

---

## Keyboard & UI Controls

| Control | Action |
| :--- | :--- |
| **`Ctrl+Alt+G`** | Show / Hide & focus window from anywhere |
| **`Trans` Slider (`0%`–`100%`)** | Adjust window transparency |
| **`Hide`** | Single-click hide (keeps shortcut & tray active) |
| **`×`** | Quit application completely |
| **`Area`** | Drag-select a screen region for OCR + Auto-Watch |
| **`Watch`** | Toggle continuous auto-OCR & answer on region change |
| **`Screen`** | Read selected region (or full screen if no area is set) |
| **`Copy` / `Clear`** | Copy last answer / clear chat & OCR dedup history |
| **Bottom-right `◢`** | Drag to resize window (`300×170` minimum; prompt bar always stays visible) |

---

## Building the Windows `.exe` Locally

```powershell
python -m pip install -r requirements-dev.txt
python make_icon.py
python -m PyInstaller --noconfirm --clean --onedir --windowed --icon "app.ico" --add-data "app.ico;." --name "FloatingGeminiAI" "app.py"
python -m PyInstaller --noconfirm --clean --onefile --windowed --icon "app.ico" --add-data "app.ico;." --add-data "dist\FloatingGeminiAI;FloatingGeminiAI" --name "FloatingGeminiAI_Setup" "installer.py"
```

The final installer will be created at `dist\FloatingGeminiAI_Setup.exe`.

---

## Privacy & Credentials

- Your API key and settings are stored **locally only** in `%APPDATA%\FloatingGeminiAI\config.json` (never committed or transmitted anywhere except directly to `generativelanguage.googleapis.com` over HTTPS).
- Screen captures stay in memory and are only sent to the API when you trigger `Screen`, `Area`, or `Watch` on a changed frame.
- `config.json`, `build/`, and `dist/` are excluded via `.gitignore`.

---

## License

[MIT](LICENSE)
