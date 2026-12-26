"""Windows Installer GUI (and --silent mode) for Floating Gemini AI."""

from __future__ import annotations

import ctypes
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import tkinter as tk
from tkinter import messagebox
import winreg

from version import APP_VERSION

APP_NAME = "Floating Gemini AI"
EXE_NAME = "FloatingGeminiAI.exe"
INSTALL_DIR = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Programs" / "FloatingGeminiAI"
UNINSTALL_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\FloatingGeminiAI"
RUN_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"

BG_MAIN = "#12141a"
BG_CARD = "#181b23"
ACCENT = "#6366f1"
ACCENT_HOVER = "#7578ff"
TEXT_PRIMARY = "#eef1f7"
TEXT_MUTED = "#94a3b8"


def _bundled_file(name: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent / "dist"))
    candidate = base / name
    if candidate.exists():
        return candidate
    return Path(__file__).resolve().parent / name


def _create_shortcut(lnk_path: Path, target_path: Path, icon_path: Path, work_dir: Path) -> None:
    lnk_path.parent.mkdir(parents=True, exist_ok=True)
    ps_script = (
        f'$s = (New-Object -ComObject WScript.Shell).CreateShortcut("{lnk_path}");'
        f'$s.TargetPath = "{target_path}";'
        f'$s.WorkingDirectory = "{work_dir}";'
        f'$s.IconLocation = "{icon_path},0";'
        f'$s.Description = "{APP_NAME} - Always on Top Gemini Assistant";'
        f'$s.Save()'
    )
    subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
        check=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def _write_uninstaller(install_dir: Path, desktop_lnk: Path, start_lnk: Path) -> Path:
    uninstall_bat = install_dir / "Uninstall.bat"
    uninstall_bat.write_text(
        "@echo off\r\n"
        f'taskkill /IM "{EXE_NAME}" /F >nul 2>&1\r\n'
        f'reg delete "HKCU\\{RUN_REG_PATH}" /v "FloatingGeminiAI" /f >nul 2>&1\r\n'
        f'reg delete "HKCU\\{UNINSTALL_REG_PATH}" /f >nul 2>&1\r\n'
        f'del /f /q "{desktop_lnk}" >nul 2>&1\r\n'
        f'del /f /q "{start_lnk}" >nul 2>&1\r\n'
        f'cd /d "%TEMP%"\r\n'
        f'start "" /b cmd /c "timeout /t 1 /nobreak >nul & rmdir /s /q ""{install_dir}"""\r\n',
        encoding="utf-8",
    )
    return uninstall_bat


def perform_install(
    create_desktop: bool = True,
    create_start_menu: bool = True,
    enable_autostart: bool = True,
    launch_after: bool = True,
) -> Path:
    """Install FloatingGeminiAI, shortcuts, registry entries, and optionally launch."""
    src_dir = _bundled_file("FloatingGeminiAI")
    src_exe = src_dir / EXE_NAME if src_dir.is_dir() else _bundled_file(EXE_NAME)
    if not src_exe.exists():
        raise FileNotFoundError(f"{EXE_NAME} not found at {src_exe}")

    # Stop running instance cleanly and wait for file locks to release
    for _ in range(10):
        subprocess.run(
            ["taskkill", "/IM", EXE_NAME, "/F", "/T"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if not INSTALL_DIR.exists():
            break
        try:
            shutil.rmtree(INSTALL_DIR)
            break
        except OSError:
            time.sleep(0.4)

    if src_dir.is_dir():
        shutil.copytree(src_dir, INSTALL_DIR, dirs_exist_ok=True)
    else:
        INSTALL_DIR.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_exe, INSTALL_DIR / EXE_NAME)

    dst_exe = INSTALL_DIR / EXE_NAME

    desktop_lnk = Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Desktop" / f"{APP_NAME}.lnk"
    start_menu_lnk = (
        Path(os.environ.get("APPDATA", str(Path.home())))
        / "Microsoft"
        / "Windows"
        / "Start Menu"
        / "Programs"
        / f"{APP_NAME}.lnk"
    )

    if create_desktop:
        _create_shortcut(desktop_lnk, dst_exe, dst_exe, INSTALL_DIR)
    if create_start_menu:
        _create_shortcut(start_menu_lnk, dst_exe, dst_exe, INSTALL_DIR)

    uninstall_bat = _write_uninstaller(INSTALL_DIR, desktop_lnk, start_menu_lnk)

    # Register in Windows Add or Remove Programs (per-user)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_REG_PATH) as key:
        winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, APP_NAME)
        winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, APP_VERSION)
        winreg.SetValueEx(key, "Publisher", 0, winreg.REG_SZ, "Floating Gemini AI")
        winreg.SetValueEx(key, "InstallLocation", 0, winreg.REG_SZ, str(INSTALL_DIR))
        winreg.SetValueEx(key, "DisplayIcon", 0, winreg.REG_SZ, str(dst_exe))
        winreg.SetValueEx(key, "UninstallString", 0, winreg.REG_SZ, f'"{uninstall_bat}"')
        winreg.SetValueEx(key, "NoModify", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(key, "NoRepair", 0, winreg.REG_DWORD, 1)

    # Optional Windows startup
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_REG_PATH) as key:
        if enable_autostart:
            winreg.SetValueEx(key, "FloatingGeminiAI", 0, winreg.REG_SZ, f'"{dst_exe}" --tray')
        else:
            try:
                winreg.DeleteValue(key, "FloatingGeminiAI")
            except FileNotFoundError:
                pass

    if launch_after:
        subprocess.Popen(
            [str(dst_exe)],
            cwd=str(INSTALL_DIR),
            creationflags=getattr(subprocess, "DETACHED_PROCESS", 0),
        )

    return dst_exe


class InstallerUI:
    def __init__(self) -> None:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass

        self.root = tk.Tk()
        self.root.title(f"{APP_NAME} — Setup")
        self.root.configure(bg=BG_MAIN)
        self.root.resizable(False, False)
        self.root.geometry("430x330")

        ico = _bundled_file("app.ico")
        if ico.exists():
            try:
                self.root.iconbitmap(str(ico))
            except Exception:
                pass

        card = tk.Frame(self.root, bg=BG_CARD, padx=22, pady=20)
        card.pack(fill="both", expand=True, padx=14, pady=14)

        tk.Label(
            card,
            text=APP_NAME,
            fg=TEXT_PRIMARY,
            bg=BG_CARD,
            font=("Segoe UI Semibold", 14),
            anchor="w",
        ).pack(fill="x")

        tk.Label(
            card,
            text="Always-on-top Gemini assistant • Shortcut: Ctrl+Alt+G • 0–100% Transparency",
            fg=TEXT_MUTED,
            bg=BG_CARD,
            font=("Segoe UI", 8),
            anchor="w",
        ).pack(fill="x", pady=(2, 12))

        tk.Label(
            card,
            text=f"Install folder: {INSTALL_DIR}",
            fg=TEXT_MUTED,
            bg=BG_CARD,
            font=("Segoe UI", 8),
            anchor="w",
            wraplength=360,
            justify="left",
        ).pack(fill="x", pady=(0, 12))

        self.desktop_var = tk.BooleanVar(value=True)
        self.start_menu_var = tk.BooleanVar(value=True)
        self.autostart_var = tk.BooleanVar(value=True)
        self.launch_var = tk.BooleanVar(value=True)

        opts = [
            ("Create Desktop shortcut", self.desktop_var),
            ("Create Start Menu shortcut", self.start_menu_var),
            ("Start with Windows (taaki shortcut key hamesha kaam kare)", self.autostart_var),
            ("Install ke baad turant open karein", self.launch_var),
        ]
        for label, var in opts:
            tk.Checkbutton(
                card,
                text=label,
                variable=var,
                bg=BG_CARD,
                fg=TEXT_PRIMARY,
                selectcolor=BG_MAIN,
                activebackground=BG_CARD,
                activeforeground=TEXT_PRIMARY,
                font=("Segoe UI", 9),
                anchor="w",
            ).pack(fill="x", pady=2)

        btn_row = tk.Frame(card, bg=BG_CARD)
        btn_row.pack(fill="x", side="bottom", pady=(14, 0))

        self.install_btn = tk.Button(
            btn_row,
            text="Install Now",
            command=self._on_install,
            bg=ACCENT,
            fg="#ffffff",
            activebackground=ACCENT_HOVER,
            activeforeground="#ffffff",
            relief="flat",
            font=("Segoe UI Semibold", 10),
            padx=18,
            pady=6,
            cursor="hand2",
        )
        self.install_btn.pack(side="right")

        tk.Button(
            btn_row,
            text="Cancel",
            command=self.root.destroy,
            bg=BG_MAIN,
            fg=TEXT_MUTED,
            relief="flat",
            font=("Segoe UI", 9),
            padx=12,
            pady=6,
            cursor="hand2",
        ).pack(side="right", padx=(0, 8))

    def _on_install(self) -> None:
        self.install_btn.configure(state="disabled", text="Installing...")
        self.root.update_idletasks()
        try:
            dst = perform_install(
                create_desktop=self.desktop_var.get(),
                create_start_menu=self.start_menu_var.get(),
                enable_autostart=self.autostart_var.get(),
                launch_after=self.launch_var.get(),
            )
            messagebox.showinfo(
                "Installed!",
                f"{APP_NAME} install ho gaya hai:\n{dst}\n\nShortcut Key: Ctrl+Alt+G",
            )
            self.root.destroy()
        except Exception as exc:
            self.install_btn.configure(state="normal", text="Install Now")
            messagebox.showerror("Install Failed", str(exc))

    def run(self) -> None:
        self.root.mainloop()


if __name__ == "__main__":
    if "--silent" in sys.argv[1:]:
        no_launch = "--no-launch" in sys.argv[1:]
        installed_path = perform_install(
            create_desktop=True,
            create_start_menu=True,
            enable_autostart=True,
            launch_after=not no_launch,
        )
        print(f"INSTALLED_OK: {installed_path}")
    else:
        InstallerUI().run()
