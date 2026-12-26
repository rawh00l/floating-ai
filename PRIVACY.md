# Privacy Policy — Floating AI

_Last updated: December 26, 2026_

Floating AI (both the **Windows Desktop Application** and the **Chrome / Edge Browser Extension**) is designed with a local-first, privacy-respecting architecture.

## 1. Data Stored Locally
- **API Key & Preferences:** Your Google Gemini API key, selected model preference, global shortcut, window position, and transparency settings are stored **only locally on your device**:
  - Windows App: `%APPDATA%\FloatingGeminiAI\config.json`
  - Browser Extension: `chrome.storage.local`
- We do **not** operate any backend server, database, analytics tracker, or telemetry service.

## 2. Network Requests
- **AI Responses & Screen/Tab OCR:** Prompts and any user-initiated screen, region, or tab captures are sent **directly** from your device to Google's Gemini API (`https://generativelanguage.googleapis.com`) using your own API key.
- **Auto-Updates (Windows App only):** Checking for updates queries the public GitHub Releases API (`https://api.github.com/repos/rawh00l/floating-ai/releases/latest`).

## 3. Data Collection, Sharing & Sale
- Floating AI does **not** collect, log, store, sell, or share any personal data, browsing history, or screenshots with the developer or any third party outside the user-configured Gemini API request.

## 4. Permissions Explanation (Browser Extension)
- `activeTab` & `scripting`: Used strictly when you press `Alt+Shift+G` or click the extension controls to display the floating overlay, read selected/visible page text, or capture the active tab.
- `storage`: Used solely to persist your API key, model choice, and transparency preference locally.

## 5. Contact
For questions or issues, please open an issue at:
https://github.com/rawh00l/floating-ai/issues
