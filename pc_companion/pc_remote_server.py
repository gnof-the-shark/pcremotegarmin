#!/usr/bin/env python3
"""Serveur compagnon PC + configurateur Web + interface Windows pour Garmin Connect IQ PC Remote.

- Sur la montre : vous activez les boutons et choisissez leur nom, icône, couleur et numéro de raccourci (1..30),
  et vous contrôlez directement vos lampes Tuya Smart RGB et votre thermopompe Google Home.
- Sur le PC : vous définissez ce que fait chaque Raccourci 1..30 via http://localhost:8765/ ou shortcuts_config.json.
"""

from __future__ import annotations

import argparse
import base64
import ctypes
import getpass
import io
import json
import logging
import os
import platform
import queue
import secrets
import shlex
import shutil
import socket
import ssl
import subprocess
import sys
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable

try:
    from PIL import Image
except Exception:
    Image = None  # type: ignore

try:
    from smart_home import GoogleHomeThermostatManager, RemoteTunnelManager, TuyaSmartManager
except ImportError:
    from pc_companion.smart_home import GoogleHomeThermostatManager, RemoteTunnelManager, TuyaSmartManager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
LOGGER = logging.getLogger("pc_remote")

APP_DIR_NAME = "GarminPCRemote"
STARTUP_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
STARTUP_VALUE_NAME = "GarminPCRemote"

DEFAULT_CONFIG: dict[str, dict[str, str]] = {
    "1": {"name": "Enter", "type": "hotkey", "value": "enter"},
    "2": {"name": "Coller", "type": "hotkey", "value": "paste"},
    "3": {"name": "Ouvrir Gemini", "type": "open_app", "value": "https://gemini.google.com"},
    "4": {"name": "Ouvrir Terminal", "type": "open_app", "value": "cmd.exe"},
    "5": {"name": "Ouvrir Navigateur", "type": "open_app", "value": "https://www.google.com"},
    "6": {"name": "Play / Pause", "type": "hotkey", "value": "media_play_pause"},
    "7": {"name": "Play (Space)", "type": "hotkey", "value": "space"},
    "8": {"name": "Volume +", "type": "hotkey", "value": "volume_up"},
    "9": {"name": "Volume -", "type": "hotkey", "value": "volume_down"},
    "10": {"name": "Muet", "type": "hotkey", "value": "volume_mute"},
    "11": {"name": "Alt+Tab", "type": "hotkey", "value": "alt_tab"},
    "12": {"name": "Message montre", "type": "type_text", "value": "Envoyé depuis ma montre Garmin !"},
    "13": {"name": "Bureau (Win+D)", "type": "hotkey", "value": "minimize_all"},
    "14": {"name": "Capture écran", "type": "hotkey", "value": "capture_screen"},
    "15": {"name": "Verrouiller PC", "type": "hotkey", "value": "lock_screen"},
    **{str(i): {"name": f"Raccourci {i}", "type": "hotkey", "value": ""} for i in range(16, 31)},
}

SHORTCUT_PRESETS: list[tuple[str, str, str]] = [
    ("Lecture / Pause média", "hotkey", "media_play_pause"),
    ("Stop média", "hotkey", "media_stop"),
    ("Piste suivante", "hotkey", "media_next"),
    ("Piste précédente", "hotkey", "media_prev"),
    ("Volume +", "hotkey", "volume_up"),
    ("Volume -", "hotkey", "volume_down"),
    ("Muet / Son", "hotkey", "volume_mute"),
    ("Couper micro (Win+Alt+K)", "hotkey", "mic_mute"),
    ("Copier (Ctrl+C)", "hotkey", "copy"),
    ("Coller (Ctrl+V)", "hotkey", "paste"),
    ("Couper (Ctrl+X)", "hotkey", "cut"),
    ("Annuler (Ctrl+Z)", "hotkey", "undo"),
    ("Rétablir (Ctrl+Y)", "hotkey", "redo"),
    ("Sauvegarder (Ctrl+S)", "hotkey", "save"),
    ("Tout sélectionner (Ctrl+A)", "hotkey", "select_all"),
    ("Rechercher (Ctrl+F)", "hotkey", "find"),
    ("Alt + Tab (Changer fenêtre)", "hotkey", "alt_tab"),
    ("Fermer fenêtre (Alt+F4)", "hotkey", "close_window"),
    ("Réduire tout / Bureau (Win+D)", "hotkey", "minimize_all"),
    ("Gestionnaire des tâches", "hotkey", "task_manager"),
    ("Bureau virtuel gauche", "hotkey", "desktop_left"),
    ("Bureau virtuel droit", "hotkey", "desktop_right"),
    ("Nouvel onglet (Ctrl+T)", "hotkey", "new_tab"),
    ("Fermer onglet (Ctrl+W)", "hotkey", "close_tab"),
    ("Rouvrir onglet (Ctrl+Shift+T)", "hotkey", "reopen_tab"),
    ("Actualiser page (F5)", "hotkey", "refresh_page"),
    ("Plein écran (F11)", "hotkey", "fullscreen"),
    ("Zoom + (Ctrl+=)", "hotkey", "zoom_in"),
    ("Zoom - (Ctrl+-)", "hotkey", "zoom_out"),
    ("Diapo suivante (Flèche droite)", "hotkey", "slide_next"),
    ("Diapo précédente (Flèche gauche)", "hotkey", "slide_prev"),
    ("Clic gauche souris", "hotkey", "mouse_click"),
    ("Clic droit souris", "hotkey", "mouse_right_click"),
    ("Sélecteur d'émojis (Win+.)", "hotkey", "emoji_picker"),
    ("Dictée vocale (Win+H)", "hotkey", "dictation"),
    ("Paramètres Windows (Win+I)", "hotkey", "open_settings"),
    ("Luminosité PC +", "hotkey", "brightness_up"),
    ("Luminosité PC -", "hotkey", "brightness_down"),
    ("Éteindre l'écran PC", "hotkey", "screen_off"),
    ("Mettre le PC en veille", "hotkey", "sleep_pc"),
    ("Voir écran PC sur montre", "hotkey", "capture_screen"),
    ("Capture d'écran Windows", "hotkey", "screenshot"),
    ("Verrouiller Windows (Win+L)", "hotkey", "lock_screen"),
    ("Faux verrouillage écran", "hotkey", "fake_lock"),
    ("Déverrouiller Windows (DLL)", "hotkey", "real_unlock"),
    ("Verrouiller / Déverrouiller", "hotkey", "real_lock_toggle"),
    ("Lampe Tuya ON/OFF", "hotkey", "tuya_toggle"),
    ("Lampe Tuya Allumer", "hotkey", "tuya_on"),
    ("Lampe Tuya Éteindre", "hotkey", "tuya_off"),
    ("Thermopompe Allumer", "hotkey", "thermo_on"),
    ("Thermopompe Éteindre", "hotkey", "thermo_off"),
    ("Thermopompe +1°C", "hotkey", "thermo_up"),
    ("Thermopompe -1°C", "hotkey", "thermo_down"),
]


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def get_exe_or_script_dir() -> Path:
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def get_data_dir() -> Path:
    """Retourne un dossier persistant accessible en écriture (AppData en mode .exe)."""
    if is_frozen():
        base = Path(os.environ.get("APPDATA", str(Path.home())))
        data_dir = base / APP_DIR_NAME
        data_dir.mkdir(parents=True, exist_ok=True)
        exe_dir = get_exe_or_script_dir()
        for fname in ("shortcuts_config.json", "unlock_cred.dpapi"):
            src = exe_dir / fname
            dst = data_dir / fname
            if src.exists() and not dst.exists():
                try:
                    shutil.copy2(src, dst)
                except Exception:
                    pass
        return data_dir
    return Path(__file__).resolve().parent


def get_unlock_cred_path() -> Path:
    primary = get_data_dir() / "unlock_cred.dpapi"
    if primary.exists():
        return primary
    fallback = get_exe_or_script_dir() / "unlock_cred.dpapi"
    if fallback.exists():
        return fallback
    return primary


def get_bundled_dll_path() -> Path | None:
    candidates = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "GarminUnlockProvider.dll")
    candidates.append(get_exe_or_script_dir() / "GarminUnlockProvider.dll")
    candidates.append(Path(__file__).resolve().parent.parent / "windows_unlock" / "GarminUnlockProvider.dll")
    for p in candidates:
        if p.exists():
            return p
    return None


def get_lan_ips() -> list[str]:
    ips: list[str] = []
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(0.3)
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
        sock.close()
        if ip and not ip.startswith("127.") and not ip.startswith("169.254."):
            ips.append(ip)
    except Exception:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            addr = str(info[4][0])
            if addr and not addr.startswith("127.") and not addr.startswith("169.254.") and addr not in ips:
                ips.append(addr)
    except Exception:
        pass
    return ips


class CompanionSettings:
    """Stocke les préférences locales de l'application compagnon (port, jeton)."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> dict[str, Any]:
        if self.path.exists():
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    return {
                        "port": int(raw.get("port", 8765)),
                        "token": str(raw.get("token", "")),
                    }
            except Exception:
                pass
        return {"port": 8765, "token": ""}

    def save(self, port: int, token: str) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps({"port": int(port), "token": str(token)}, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )


class ConfigStore:
    """Charge et sauvegarde la configuration des raccourcis 1..30 dans un fichier JSON."""

    def __init__(self, path: Path) -> None:
        self.path = path
        if not self.path.exists():
            self.save(DEFAULT_CONFIG)

    def load(self) -> dict[str, dict[str, str]]:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                merged = {k: dict(v) for k, v in DEFAULT_CONFIG.items()}
                for k, v in raw.items():
                    if str(k) in merged and isinstance(v, dict):
                        merged[str(k)] = {
                            "name": str(v.get("name", merged[str(k)]["name"])),
                            "type": str(v.get("type", "hotkey")),
                            "value": str(v.get("value", "")),
                        }
                return merged
        except Exception as exc:
            LOGGER.warning("Erreur lecture config %s: %s", self.path, exc)
        return {k: dict(v) for k, v in DEFAULT_CONFIG.items()}

    def save(self, data: dict[str, Any]) -> dict[str, dict[str, str]]:
        cleaned: dict[str, dict[str, str]] = {}
        for i in range(1, 31):
            k = str(i)
            entry = data.get(k, DEFAULT_CONFIG[k])
            if not isinstance(entry, dict):
                entry = DEFAULT_CONFIG[k]
            action_type = str(entry.get("type", "hotkey"))
            if action_type not in {"hotkey", "open_app", "type_text", "command", "google_assistant"}:
                action_type = "hotkey"
            cleaned[k] = {
                "name": str(entry.get("name", f"Raccourci {k}")),
                "type": action_type,
                "value": str(entry.get("value", "")),
            }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(cleaned, indent=2, ensure_ascii=False), encoding="utf-8")
        return cleaned


class ActionExecutor:
    """Exécute les actions sur le PC (hotkey, open_app, type_text, command, google_assistant)."""

    def __init__(
        self,
        dry_run: bool = False,
        tuya_mgr: TuyaSmartManager | None = None,
        thermo_mgr: GoogleHomeThermostatManager | None = None,
    ) -> None:
        self.dry_run = dry_run
        self.system = platform.system().lower()
        self._pyautogui = self._try_import_pyautogui()
        self._lock_proc: subprocess.Popen[bytes] | None = None
        self._last_screenshot: Any = None
        self.tuya_mgr = tuya_mgr
        self.thermo_mgr = thermo_mgr

    @staticmethod
    def _try_import_pyautogui() -> Any:
        try:
            import pyautogui  # type: ignore

            pyautogui.FAILSAFE = False
            return pyautogui
        except Exception:
            return None

    def execute_action(self, action_type: str, value: str) -> tuple[bool, str]:
        val = (value or "").strip()
        if not val:
            return False, "Action vide (non configurée)"

        if self.dry_run:
            return True, f"[DRY-RUN] {action_type}: {val}"

        if action_type == "hotkey":
            return self._execute_hotkey(val)
        if action_type == "open_app":
            return self._open_app(val)
        if action_type == "type_text":
            return self._type_text(value)
        if action_type == "command":
            return self._run_command(val)
        if action_type == "google_assistant":
            if self.thermo_mgr is None:
                return False, "Gestionnaire Google Assistant indisponible"
            return self.thermo_mgr.send_assistant_query(val)
        return False, f"Type d'action inconnu: {action_type}"

    def _execute_hotkey(self, shortcut: str) -> tuple[bool, str]:
        cleaned = shortcut.strip().lower()
        if cleaned == "fake_lock":
            return self._toggle_fake_lock()
        if cleaned == "capture_screen":
            return self._capture_screen()
        if cleaned == "real_unlock":
            return self._real_unlock()
        if cleaned == "real_lock_toggle":
            return self._real_lock_toggle()
        if cleaned == "lock_screen":
            return self._lock_screen()
        if cleaned == "screenshot":
            return self._hotkey(["win", "shift", "s"] if "windows" in self.system else ["ctrl", "shift", "p"])
        if cleaned == "screen_off":
            return self._screen_off()
        if cleaned == "sleep_pc":
            return self._sleep_pc()
        if cleaned == "brightness_up":
            return self._adjust_brightness(10)
        if cleaned == "brightness_down":
            return self._adjust_brightness(-10)
        if cleaned == "mouse_click":
            return self._mouse_click(right=False)
        if cleaned == "mouse_right_click":
            return self._mouse_click(right=True)

        # Raccourcis rapides domotiques
        if cleaned in {"tuya_toggle", "tuya_on", "tuya_off"}:
            if not self.tuya_mgr or not self.tuya_mgr.is_connected():
                return False, "Tuya Smart non connecté"
            ok, res = self.tuya_mgr.control_light(
                power=True if cleaned == "tuya_on" else False if cleaned == "tuya_off" else None,
                toggle=(cleaned == "tuya_toggle"),
            )
            return ok, res.get("error", f"Lampe Tuya {'allumée' if res.get('on') else 'éteinte'}")
        if cleaned in {"thermo_on", "thermo_off", "thermo_up", "thermo_down"}:
            if not self.thermo_mgr:
                return False, "Thermopompe non configurée"
            ok, res = self.thermo_mgr.control(
                power=True if cleaned == "thermo_on" else False if cleaned == "thermo_off" else None,
                temp_delta=1 if cleaned == "thermo_up" else -1 if cleaned == "thermo_down" else None,
            )
            return ok, res.get("error", res.get("message", "Thermopompe mise à jour"))

        media_map = {
            "media_play_pause": ("playpause", 0xB3),
            "media_stop": ("stop", 0xB2),
            "volume_up": ("volumeup", 0xAF),
            "volume_down": ("volumedown", 0xAE),
            "volume_mute": ("volumemute", 0xAD),
            "media_next": ("nexttrack", 0xB0),
            "media_prev": ("prevtrack", 0xB1),
        }
        if cleaned in media_map:
            key_name, vk_code = media_map[cleaned]
            return self._press_media_key(key_name, vk_code)

        preset_combos: dict[str, list[str]] = {
            "alt_tab": ["alt", "tab"],
            "close_window": ["alt", "f4"],
            "minimize_all": ["win", "d"],
            "task_manager": ["ctrl", "shift", "esc"],
            "desktop_left": ["ctrl", "win", "left"],
            "desktop_right": ["ctrl", "win", "right"],
            "new_tab": ["ctrl", "t"],
            "close_tab": ["ctrl", "w"],
            "reopen_tab": ["ctrl", "shift", "t"],
            "refresh_page": ["f5"],
            "fullscreen": ["f11"],
            "copy": ["ctrl", "c"],
            "paste": ["ctrl", "v"],
            "cut": ["ctrl", "x"],
            "undo": ["ctrl", "z"],
            "redo": ["ctrl", "y"],
            "save": ["ctrl", "s"],
            "select_all": ["ctrl", "a"],
            "find": ["ctrl", "f"],
            "emoji_picker": ["win", "."],
            "dictation": ["win", "h"],
            "mic_mute": ["win", "alt", "k"],
            "open_settings": ["win", "i"],
            "zoom_in": ["ctrl", "="],
            "zoom_out": ["ctrl", "-"],
            "slide_next": ["right"],
            "slide_prev": ["left"],
            "page_up": ["pageup"],
            "page_down": ["pagedown"],
        }
        if cleaned in preset_combos:
            return self._hotkey(preset_combos[cleaned])

        parts = [p.strip() for p in cleaned.split("+") if p.strip()]
        if not parts:
            return False, "Raccourci clavier invalide"
        return self._hotkey(parts)

    def _screen_off(self) -> tuple[bool, str]:
        if "windows" in self.system and hasattr(ctypes, "windll"):
            try:
                ctypes.windll.user32.SendMessageW(0xFFFF, 0x0112, 0xF170, 2)  # type: ignore[attr-defined]
                return True, "Écran PC mis en veille"
            except Exception as exc:
                return False, f"Échec extinction écran: {exc}"
        return False, "screen_off uniquement supporté sous Windows"

    def _sleep_pc(self) -> tuple[bool, str]:
        if "windows" in self.system:
            try:
                subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])
                return True, "Mise en veille du PC lancée"
            except Exception as exc:
                return False, f"Échec mise en veille: {exc}"
        if "darwin" in self.system:
            subprocess.Popen(["pmset", "sleepnow"])
            return True, "PC mis en veille"
        subprocess.Popen(["systemctl", "suspend"])
        return True, "PC mis en veille"

    def _adjust_brightness(self, delta: int) -> tuple[bool, str]:
        if "windows" not in self.system:
            return False, "Luminosité PC uniquement supportée sous Windows"
        ps = (
            "$m = Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness -ErrorAction SilentlyContinue | Select-Object -First 1; "
            "if (-not $m) { exit 2 }; "
            f"$n = [Math]::Max(5, [Math]::Min(100, [int]$m.CurrentBrightness + ({int(delta)}))); "
            "(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods | Select-Object -First 1) | "
            "Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{Timeout=1; Brightness=$n} | Out-Null; "
            "Write-Output $n"
        )
        try:
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            res = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps],
                capture_output=True,
                text=True,
                timeout=5,
                creationflags=creationflags,
            )
            if res.returncode == 0:
                val = res.stdout.strip()
                return True, f"Luminosité écran PC : {val}%"
            return False, "Réglage luminosité non supporté sur cet écran (moniteur externe ?)"
        except Exception as exc:
            return False, f"Erreur luminosité: {exc}"

    def _mouse_click(self, right: bool = False) -> tuple[bool, str]:
        if "windows" in self.system and hasattr(ctypes, "windll"):
            try:
                user32 = ctypes.windll.user32  # type: ignore[attr-defined]
                down, up = (0x0008, 0x0010) if right else (0x0002, 0x0004)
                user32.mouse_event(down, 0, 0, 0, 0)
                user32.mouse_event(up, 0, 0, 0, 0)
                return True, "Clic droit exécuté" if right else "Clic gauche exécuté"
            except Exception as exc:
                LOGGER.warning("mouse_event failed: %s", exc)
        if self._pyautogui is not None:
            if right:
                self._pyautogui.rightClick()
            else:
                self._pyautogui.click()
            return True, "Clic droit exécuté" if right else "Clic gauche exécuté"
        return False, "Installez pyautogui pour simuler la souris"

    def _press_media_key(self, key_name: str, vk_code: int) -> tuple[bool, str]:
        if "windows" in self.system and hasattr(ctypes, "windll"):
            try:
                user32 = ctypes.windll.user32  # type: ignore[attr-defined]
                user32.keybd_event(vk_code, 0, 0, 0)
                user32.keybd_event(vk_code, 0, 2, 0)
                return True, f"Touche média Windows envoyée: {key_name}"
            except Exception as exc:
                LOGGER.warning("Échec windll pour %s: %s", key_name, exc)

        if self._pyautogui is not None:
            self._pyautogui.press(key_name)
            return True, f"Touche exécutée: {key_name}"
        return False, f"Installez pyautogui pour '{key_name}' (pip install pyautogui)"

    def _capture_screen(self) -> tuple[bool, str]:
        if self.dry_run:
            if Image is not None:
                self._last_screenshot = Image.new("RGB", (1920, 1080), (15, 23, 42))
            return True, "Capture prête"
        try:
            from PIL import ImageGrab  # type: ignore

            self._last_screenshot = ImageGrab.grab(all_screens=False)
            return True, "Capture effectuée"
        except Exception:
            if self._pyautogui is not None:
                self._last_screenshot = self._pyautogui.screenshot()
                return True, "Capture effectuée"
            return False, "Installez pillow et pyautogui (pip install pillow pyautogui)"

    def _crop_screen_tile(self, cx: float, cy: float, zoom: float, out_w: int, out_h: int, fresh: bool):
        if Image is None:
            return None
        if fresh or self._last_screenshot is None:
            ok, _ = self._capture_screen()
            if not ok or self._last_screenshot is None:
                return None
        img = self._last_screenshot
        iw, ih = img.size
        z = max(1.0, min(6.0, zoom))
        if z <= 1.05:
            side = max(iw, ih)
            canvas = Image.new("RGB", (side, side), (0, 0, 0))
            canvas.paste(img.convert("RGB"), ((side - iw) // 2, (side - ih) // 2))
            return canvas.resize((out_w, out_h))
        crop_w = max(60, int(iw / z))
        crop_h = max(60, int(ih / z))
        side = min(crop_w, crop_h) if out_w == out_h else crop_w
        half_w = min(iw // 2, side // 2)
        half_h = min(ih // 2, int(side * (out_h / max(1, out_w))) // 2)
        center_x = max(half_w, min(iw - half_w, int(cx * iw)))
        center_y = max(half_h, min(ih - half_h, int(cy * ih)))
        box = (center_x - half_w, center_y - half_h, center_x + half_w, center_y + half_h)
        return img.crop(box).resize((out_w, out_h))

    def get_screen_tile_png(self, cx: float, cy: float, zoom: float, out_w: int, out_h: int, fresh: bool) -> bytes | None:
        tw = max(64, min(600, out_w))
        th = max(64, min(600, out_h))
        tile = self._crop_screen_tile(cx, cy, zoom, tw, th, fresh)
        if tile is None:
            return None
        buf = io.BytesIO()
        tile.convert("RGB").save(buf, format="JPEG", quality=72)
        return buf.getvalue()

    def get_screen_tile_json(self, cx: float, cy: float, zoom: float, out_w: int, out_h: int, fresh: bool) -> dict[str, Any] | None:
        tw = max(32, min(110, out_w))
        th = max(32, min(110, out_h))
        tile = self._crop_screen_tile(cx, cy, zoom, tw, th, fresh)
        if tile is None:
            return None
        alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
        rgb = tile.convert("RGB")
        data = rgb.getdata()
        encoded = "".join(alphabet[((r >> 6) << 4) | ((g >> 6) << 2) | (b >> 6)] for r, g, b in data)
        return {"ok": True, "w": tw, "h": th, "d": encoded}

    def _toggle_fake_lock(self) -> tuple[bool, str]:
        if self._lock_proc is not None and self._lock_proc.poll() is None:
            self._lock_proc.terminate()
            self._lock_proc = None
            return True, "Écran déverrouillé"

        try:
            cmd = [sys.executable, "--fake-lock-overlay"] if is_frozen() else [
                sys.executable,
                str(Path(__file__).resolve()),
                "--fake-lock-overlay",
            ]
            self._lock_proc = subprocess.Popen(cmd)
            return True, "Écran verrouillé (faux verrouillage actif)"
        except Exception as exc:
            return False, f"Échec faux verrouillage: {exc}"

    @staticmethod
    def _dpapi_protect(plaintext: bytes) -> bytes:
        class DATA_BLOB(ctypes.Structure):
            _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]

        crypt32 = ctypes.windll.crypt32  # type: ignore[attr-defined]
        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        buf = (ctypes.c_ubyte * len(plaintext)).from_buffer_copy(plaintext)
        in_blob = DATA_BLOB(len(plaintext), buf)
        out_blob = DATA_BLOB()
        if not crypt32.CryptProtectData(ctypes.byref(in_blob), "GarminPCRemote", None, None, None, 0, ctypes.byref(out_blob)):
            raise OSError("CryptProtectData failed")
        try:
            return ctypes.string_at(out_blob.pbData, out_blob.cbData)
        finally:
            kernel32.LocalFree(out_blob.pbData)

    @staticmethod
    def _dpapi_unprotect(ciphertext: bytes) -> bytes:
        class DATA_BLOB(ctypes.Structure):
            _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]

        crypt32 = ctypes.windll.crypt32  # type: ignore[attr-defined]
        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        buf = (ctypes.c_ubyte * len(ciphertext)).from_buffer_copy(ciphertext)
        in_blob = DATA_BLOB(len(ciphertext), buf)
        out_blob = DATA_BLOB()
        if not crypt32.CryptUnprotectData(ctypes.byref(in_blob), None, None, None, None, 0, ctypes.byref(out_blob)):
            raise OSError("CryptUnprotectData failed")
        try:
            return ctypes.string_at(out_blob.pbData, out_blob.cbData)
        finally:
            kernel32.LocalFree(out_blob.pbData)

    def _real_unlock(self) -> tuple[bool, str]:
        if "windows" not in self.system:
            return False, "real_unlock est uniquement disponible sous Windows"
        cred_file = get_unlock_cred_path()
        if not cred_file.exists():
            return False, "Configurez d'abord le mot de passe de déverrouillage (--setup-unlock)"
        try:
            info = json.loads(cred_file.read_text(encoding="utf-8"))
            user = str(info["username"])
            pwd = self._dpapi_unprotect(base64.b64decode(info["password_dpapi"])).decode("utf-8")
            pipe_path = r"\\.\pipe\GarminPCUnlock"
            kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
            GENERIC_READ_WRITE = 0xC0000000
            OPEN_EXISTING = 3
            INVALID_HANDLE = ctypes.c_void_p(-1).value
            kernel32.WaitNamedPipeW(pipe_path, 2000)
            h = kernel32.CreateFileW(pipe_path, GENERIC_READ_WRITE, 0, None, OPEN_EXISTING, 0, None)
            if h == INVALID_HANDLE or h == -1:
                err = ctypes.GetLastError()
                return False, f"Pipe inaccessible (code {err}) : écran non verrouillé ou DLL absente"
            try:
                msg_bytes = f"UNLOCK|{user}|{pwd}\n".encode("utf-8")
                written = ctypes.c_uint32(0)
                if not kernel32.WriteFile(h, msg_bytes, len(msg_bytes), ctypes.byref(written), None):
                    return False, f"Échec WriteFile (code {ctypes.GetLastError()})"
                buf = ctypes.create_string_buffer(64)
                read_n = ctypes.c_uint32(0)
                kernel32.ReadFile(h, buf, 63, ctypes.byref(read_n), None)
                resp = buf.value.decode("utf-8", errors="ignore").strip()
            finally:
                kernel32.CloseHandle(h)
            if resp in ("OK", ""):
                return True, "Session Windows déverrouillée"
            return False, f"Réponse Credential Provider inattendue: {resp}"
        except Exception as exc:
            return False, f"Échec déverrouillage réel: {exc}"

    def _real_lock_toggle(self) -> tuple[bool, str]:
        if "windows" in self.system and os.path.exists(r"\\.\pipe\GarminPCUnlock"):
            return self._real_unlock()
        return self._lock_screen()

    def _lock_screen(self) -> tuple[bool, str]:
        try:
            if "windows" in self.system and hasattr(ctypes, "windll"):
                ctypes.windll.user32.LockWorkStation()  # type: ignore[attr-defined]
                return True, "Session Windows verrouillée"
            if "darwin" in self.system:
                subprocess.Popen(["pmset", "displaysleepnow"])
                return True, "Écran macOS mis en veille"
            subprocess.Popen(["xdg-screensaver", "lock"])
            return True, "Session Linux verrouillée"
        except Exception as exc:
            return False, f"Échec verrouillage: {exc}"

    def _hotkey(self, keys: list[str]) -> tuple[bool, str]:
        alias = {
            "control": "ctrl",
            "cmd": "command",
            "super": "win",
            "windows": "win",
            "return": "enter",
            "esc": "escape",
        }
        normalized = [alias.get(k, k) for k in keys]
        if self._pyautogui is not None:
            if len(normalized) == 1:
                self._pyautogui.press(normalized[0])
            else:
                self._pyautogui.hotkey(*normalized)
            return True, f"Raccourci exécuté: {'+'.join(normalized)}"
        if "linux" in self.system:
            try:
                combo = "+".join("Control_L" if k == "ctrl" else "Alt_L" if k == "alt" else k for k in normalized)
                subprocess.run(["xdotool", "key", combo], check=True)
                return True, f"Raccourci exécuté via xdotool: {combo}"
            except Exception as exc:
                return False, f"Installez pyautogui ou xdotool ({exc})"
        return False, f"Installez pyautogui pour '{'+'.join(normalized)}' (pip install pyautogui)"

    def _open_app(self, target: str) -> tuple[bool, str]:
        try:
            if target.startswith(("http://", "https://")):
                webbrowser.open(target)
                return True, f"URL ouverte: {target}"
            if "windows" in self.system:
                os.startfile(target)  # type: ignore[attr-defined]
                return True, f"Application ouverte: {target}"
            if "darwin" in self.system:
                subprocess.Popen(["open", target])
                return True, f"Application ouverte: {target}"
            subprocess.Popen(shlex.split(target))
            return True, f"Application lancée: {target}"
        except Exception as exc:
            return False, f"Impossible d'ouvrir '{target}': {exc}"

    @staticmethod
    def _send_unicode_text_windows(text: str) -> None:
        """Envoie du texte Unicode (accents, AZERTY, symboles) via SendInput Win32."""
        INPUT_KEYBOARD = 1
        KEYEVENTF_UNICODE = 0x0004
        KEYEVENTF_KEYUP = 0x0002

        class MOUSEINPUT(ctypes.Structure):
            _fields_ = [
                ("dx", ctypes.c_long),
                ("dy", ctypes.c_long),
                ("mouseData", ctypes.c_uint32),
                ("dwFlags", ctypes.c_uint32),
                ("time", ctypes.c_uint32),
                ("dwExtraInfo", ctypes.c_size_t),
            ]

        class KEYBDINPUT(ctypes.Structure):
            _fields_ = [
                ("wVk", ctypes.c_uint16),
                ("wScan", ctypes.c_uint16),
                ("dwFlags", ctypes.c_uint32),
                ("time", ctypes.c_uint32),
                ("dwExtraInfo", ctypes.c_size_t),
            ]

        class HARDWAREINPUT(ctypes.Structure):
            _fields_ = [
                ("uMsg", ctypes.c_uint32),
                ("wParamL", ctypes.c_uint16),
                ("wParamH", ctypes.c_uint16),
            ]

        class _INPUT_UNION(ctypes.Union):
            _fields_ = [
                ("mi", MOUSEINPUT),
                ("ki", KEYBDINPUT),
                ("hi", HARDWAREINPUT),
            ]

        class INPUT(ctypes.Structure):
            _anonymous_ = ("_u",)
            _fields_ = [("type", ctypes.c_uint32), ("_u", _INPUT_UNION)]

        utf16 = text.encode("utf-16-le")
        code_units = [int.from_bytes(utf16[i:i + 2], "little") for i in range(0, len(utf16), 2)]
        if not code_units:
            return
        events = (INPUT * (len(code_units) * 2))()
        for idx, unit in enumerate(code_units):
            if unit == 0x000A:
                events[2 * idx].type = INPUT_KEYBOARD
                events[2 * idx].ki = KEYBDINPUT(0x0D, 0, 0, 0, 0)
                events[2 * idx + 1].type = INPUT_KEYBOARD
                events[2 * idx + 1].ki = KEYBDINPUT(0x0D, 0, KEYEVENTF_KEYUP, 0, 0)
            else:
                events[2 * idx].type = INPUT_KEYBOARD
                events[2 * idx].ki = KEYBDINPUT(0, unit, KEYEVENTF_UNICODE, 0, 0)
                events[2 * idx + 1].type = INPUT_KEYBOARD
                events[2 * idx + 1].ki = KEYBDINPUT(0, unit, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, 0)
        user32 = ctypes.windll.user32  # type: ignore[attr-defined]
        sent = user32.SendInput(len(events), ctypes.byref(events), ctypes.sizeof(INPUT))
        if sent == 0:
            raise OSError(f"SendInput failed (err={ctypes.GetLastError()})")

    def _type_text(self, text: str) -> tuple[bool, str]:
        if "windows" in self.system and hasattr(ctypes, "windll"):
            try:
                self._send_unicode_text_windows(text)
                return True, f"Texte tapé ({len(text)} car.)"
            except Exception as exc:
                LOGGER.warning("SendInput Unicode a échoué, fallback pyautogui: %s", exc)
        if self._pyautogui is not None:
            self._pyautogui.write(text, interval=0.01)
            return True, f"Texte tapé ({len(text)} car.)"
        if "linux" in self.system:
            try:
                subprocess.run(["xdotool", "type", "--delay", "10", text], check=True)
                return True, f"Texte tapé via xdotool ({len(text)} car.)"
            except Exception as exc:
                return False, f"Installez pyautogui ou xdotool ({exc})"
        return False, "Installez pyautogui pour taper du texte (pip install pyautogui)"

    @staticmethod
    def _run_command(cmd: str) -> tuple[bool, str]:
        try:
            subprocess.Popen(cmd, shell=True)
            return True, f"Commande lancée: {cmd}"
        except Exception as exc:
            return False, f"Échec commande: {exc}"


CONFIG_HTML = """<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Garmin PC Remote — Configurateur & Domotique</title>
<style>
  body{font-family:system-ui,-apple-system,sans-serif;background:#0f172a;color:#f8fafc;margin:0;padding:24px}
  .wrap{max-width:1040px;margin:0 auto}
  h1{margin:0 0 6px;font-size:1.55rem;color:#38bdf8}
  p{color:#94a3b8;margin:0 0 14px;line-height:1.45}
  .grid-top{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:16px}
  .info-box{background:#1e293b;border:1px solid #334155;border-radius:10px;padding:14px 16px}
  .url-pill{font-family:ui-monospace,Consolas,monospace;background:#0f172a;color:#38bdf8;border:1px solid #38bdf8;border-radius:6px;padding:6px 10px;font-size:.9rem;display:inline-block;margin:6px 6px 6px 0;word-break:break-all}
  .smart-row{display:flex;gap:8px;flex-wrap:wrap;margin-top:8px;align-items:center}
  .card{background:#1e293b;border:1px solid #334155;border-radius:10px;padding:12px;margin-bottom:10px;display:grid;grid-template-columns:105px 140px 165px 175px 1fr 82px;gap:8px;align-items:center}
  .slot{font-weight:700;color:#e2e8f0}
  input,select{background:#0f172a;color:#f8fafc;border:1px solid #475569;border-radius:6px;padding:8px;font-size:.86rem;width:100%;box-sizing:border-box}
  button{background:#38bdf8;color:#0f172a;border:0;border-radius:6px;padding:8px 13px;font-weight:700;cursor:pointer}
  button:hover{opacity:.92}
  button.test{background:#334155;color:#f8fafc}
  button.green{background:#22c55e;color:#052e16}
  .bar{display:flex;gap:12px;align-items:center;margin-top:16px;flex-wrap:wrap}
  #msg{color:#22c55e;font-weight:600}
  @media(max-width:920px){.grid-top{grid-template-columns:1fr}.card{grid-template-columns:1fr}}
</style>
</head>
<body>
<div class="wrap">
  <h1>Garmin PC Remote — Raccourcis PC & Domotique</h1>
  <p>Dans Connect IQ, choisissez le numéro de raccourci (<strong>1 à 30</strong>) de chaque bouton, ou utilisez les modes dédiés <strong>LAMPE RGB</strong> et <strong>THERMOPOMPE</strong> sur la montre.</p>

  <div class="grid-top">
    <div class="info-box">
      <div style="font-size:.82rem;color:#94a3b8">URL locale (même Wi-Fi / Bluetooth) :</div>
      <span class="url-pill" id="lanUrl">Détection...</span>
      <button class="test" onclick="copyText(detectedUrl)">Copier</button>
      <div id="remoteWrap" style="display:none;margin-top:8px">
        <div style="font-size:.82rem;color:#94a3b8">URL distante (2 Wi-Fi différents) :</div>
        <span class="url-pill" id="remoteUrl" style="border-color:#22c55e;color:#22c55e"></span>
        <button class="test" onclick="copyText(remoteUrlVal)">Copier</button>
      </div>
      <input id="tokInput" type="password" placeholder="Code secret (si activé)" style="margin-top:8px;display:none">
    </div>

    <div class="info-box">
      <div style="font-size:.88rem;font-weight:700;color:#e2e8f0">Test rapide Domotique</div>
      <div id="smartInfo" style="font-size:.82rem;color:#94a3b8;margin-top:4px">Chargement...</div>
      <div class="smart-row">
        <button class="test" onclick="tuyaTest({toggle:true})">Lampe Tuya ON/OFF</button>
        <button class="test" onclick="tuyaTest({rgb:[56,189,248],brightness:80})">Bleu</button>
        <button class="test" onclick="tuyaTest({rgb:[239,68,68],brightness:80})">Rouge</button>
        <button class="test" onclick="thermoTest({power:true})">Thermo ON</button>
        <button class="test" onclick="thermoTest({power:false})">Thermo OFF</button>
      </div>
    </div>
  </div>

  <div id="list"></div>
  <div class="bar">
    <button class="green" onclick="saveAll()">Enregistrer tout</button>
    <span id="msg"></span>
  </div>
</div>
<script>
let cfg = {};
let presets = [];
let detectedUrl = window.location.origin;
let remoteUrlVal = '';

function escHtml(s){
  return String(s||'')
    .replace(/&/g,'&amp;')
    .replace(/</g,'&lt;')
    .replace(/>/g,'&gt;')
    .replace(/"/g,'&quot;')
    .replace(/'/g,'&#39;');
}

function copyText(txt){
  navigator.clipboard.writeText(txt).then(()=>{
    document.getElementById('msg').textContent = 'Copié : ' + txt;
  });
}

async function loadInfo(){
  try{
    const r = await fetch('/api/info');
    if(!r.ok) return;
    const info = await r.json();
    if(info.lan_ips && info.lan_ips.length){
      detectedUrl = info.proto + '://' + info.lan_ips[0] + ':' + info.port;
    }
    document.getElementById('lanUrl').textContent = detectedUrl;
    if(info.remote_url){
      remoteUrlVal = info.remote_url;
      document.getElementById('remoteUrl').textContent = info.remote_url;
      document.getElementById('remoteWrap').style.display = 'block';
    }
    if(info.has_token){
      document.getElementById('tokInput').style.display = 'block';
    }
    presets = info.presets || [];
    const tuyaStr = info.tuya_connected ? 'Tuya connecté' : 'Tuya non connecté (utilisez l\\'app Windows)';
    const thStr = info.thermo_configured ? ('Thermopompe: ' + info.thermo_backend) : 'Thermopompe non configurée';
    document.getElementById('smartInfo').textContent = tuyaStr + ' · ' + thStr;
  }catch(e){}
}

function applyPreset(k, idx){
  if(idx === '') return;
  const p = presets[Number(idx)];
  if(!p) return;
  document.getElementById('n_'+k).value = p.label;
  document.getElementById('t_'+k).value = p.type;
  document.getElementById('v_'+k).value = p.value;
}

async function loadCfg(){
  const r = await fetch('/api/config');
  cfg = await r.json();
  const list = document.getElementById('list');
  list.innerHTML = '';
  const presetOpts = '<option value="">-- Modèle rapide --</option>' +
    presets.map((p, idx) => `<option value="${idx}">${escHtml(p.label)}</option>`).join('');
  for(let i=1;i<=30;i++){
    const k = String(i), item = cfg[k] || {name:'Raccourci '+k, type:'hotkey', value:''};
    const row = document.createElement('div');
    row.className = 'card';
    row.innerHTML = `
      <div class="slot">Raccourci ${k}</div>
      <select onchange="applyPreset('${k}', this.value)">${presetOpts}</select>
      <input id="n_${k}" value="${escHtml(item.name || ('Raccourci '+k))}" placeholder="Nom mémo">
      <select id="t_${k}">
        <option value="hotkey" ${item.type==='hotkey'?'selected':''}>Raccourci clavier</option>
        <option value="open_app" ${item.type==='open_app'?'selected':''}>Ouvrir une app / URL</option>
        <option value="type_text" ${item.type==='type_text'?'selected':''}>Taper du texte précis</option>
        <option value="command" ${item.type==='command'?'selected':''}>Exécuter une commande</option>
        <option value="google_assistant" ${item.type==='google_assistant'?'selected':''}>Commande Google Assistant</option>
      </select>
      <input id="v_${k}" value="${escHtml(item.value)}" placeholder="Ex: alt_tab, spotify, Bonjour !, code .">
      <button class="test" onclick="testSlot(${k})">Tester</button>
    `;
    list.appendChild(row);
  }
}

async function saveAll(){
  const payload = {};
  for(let i=1;i<=30;i++){
    const k = String(i);
    payload[k] = {
      name: document.getElementById('n_'+k).value || ('Raccourci '+k),
      type: document.getElementById('t_'+k).value,
      value: document.getElementById('v_'+k).value
    };
  }
  const r = await fetch('/api/config',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
  const res = await r.json();
  document.getElementById('msg').textContent = res.ok ? 'Enregistré !' : ('Erreur: '+res.error);
}

async function testSlot(k){
  await saveAll();
  const tok = document.getElementById('tokInput').value;
  const body = {slot:k, label:'Test '+k};
  if(tok) body.token = tok;
  const r = await fetch('/shortcut',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const res = await r.json();
  document.getElementById('msg').textContent = res.message || res.error || 'OK';
}

async function tuyaTest(payload){
  const tok = document.getElementById('tokInput').value;
  if(tok) payload.token = tok;
  const r = await fetch('/api/smart/tuya/control',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
  const res = await r.json();
  document.getElementById('msg').textContent = res.ok ? ('Tuya OK ('+(res.device?.name||'')+')') : ('Tuya: '+(res.error||'Erreur'));
}

async function thermoTest(payload){
  const tok = document.getElementById('tokInput').value;
  if(tok) payload.token = tok;
  const r = await fetch('/api/smart/thermostat/control',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
  const res = await r.json();
  document.getElementById('msg').textContent = res.ok ? (res.message || 'Thermopompe OK') : ('Thermopompe: '+(res.error||'Erreur'));
}

loadInfo().then(loadCfg);
</script>
</body>
</html>
"""


def make_handler(
    store: ConfigStore,
    executor: ActionExecutor,
    token_getter: Callable[[], str],
    proto: str = "http",
    on_log: Callable[[str], None] | None = None,
    tuya_mgr: TuyaSmartManager | None = None,
    thermo_mgr: GoogleHomeThermostatManager | None = None,
    tunnel_mgr: RemoteTunnelManager | None = None,
) -> type[BaseHTTPRequestHandler]:
    def emit_log(msg: str) -> None:
        LOGGER.info(msg)
        if on_log is not None:
            try:
                on_log(msg)
            except Exception:
                pass

    class PCRemoteHandler(BaseHTTPRequestHandler):
        def _is_local_client(self) -> bool:
            ip = self.client_address[0] if self.client_address else ""
            return ip in ("127.0.0.1", "::1", "::ffff:127.0.0.1")

        def _is_authorized(self, token_val: str = "") -> bool:
            tok = token_getter()
            if not tok:
                return True
            hdr_tok = self.headers.get("X-Auth-Token", "")
            return token_val == tok or hdr_tok == tok

        def _check_config_access(self, token_val: str = "") -> bool:
            if self._is_local_client():
                return True
            return self._is_authorized(token_val)

        def _send_json(self, status: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_html(self, html: str) -> None:
            body = html.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path.rstrip("/") or "/"
            qs = urllib.parse.parse_qs(parsed.query)
            tok = qs.get("token", [""])[0]

            if path == "/screen_json":
                if not self._is_authorized(tok):
                    self._send_json(401, {"ok": False, "error": "Unauthorized"})
                    return
                try:
                    cx = float(qs.get("cx", ["0.5"])[0])
                    cy = float(qs.get("cy", ["0.5"])[0])
                    zoom = float(qs.get("zoom", ["2.5"])[0])
                    w = int(qs.get("w", ["90"])[0])
                    h = int(qs.get("h", ["90"])[0])
                except ValueError:
                    self._send_json(400, {"ok": False, "error": "Paramètres invalides"})
                    return
                fresh = qs.get("fresh", ["0"])[0] == "1"
                payload = executor.get_screen_tile_json(cx, cy, zoom, w, h, fresh)
                if payload is None:
                    self._send_json(500, {"ok": False, "error": "Capture impossible"})
                    return
                emit_log(f"GET /screen_json {payload['w']}x{payload['h']} zoom={zoom:.1f}")
                self._send_json(200, payload)
                return

            if path == "/screen":
                if not self._is_authorized(tok):
                    self._send_json(401, {"ok": False, "error": "Unauthorized"})
                    return
                try:
                    cx = float(qs.get("cx", ["0.5"])[0])
                    cy = float(qs.get("cy", ["0.5"])[0])
                    zoom = float(qs.get("zoom", ["2.5"])[0])
                    w = int(qs.get("w", ["390"])[0])
                    h = int(qs.get("h", ["390"])[0])
                except ValueError:
                    self._send_json(400, {"ok": False, "error": "Paramètres invalides"})
                    return
                fresh = qs.get("fresh", ["0"])[0] == "1"
                png_bytes = executor.get_screen_tile_png(cx, cy, zoom, w, h, fresh)
                if png_bytes is None:
                    self._send_json(500, {"ok": False, "error": "Capture impossible"})
                    return
                self.send_response(200)
                emit_log(f"GET /screen {w}x{h} ({len(png_bytes)} octets)")
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Content-Length", str(len(png_bytes)))
                self.end_headers()
                self.wfile.write(png_bytes)
                return

            if path == "/":
                self._send_html(CONFIG_HTML)
                return
            if path == "/health":
                self._send_json(200, {"status": "ok", "service": "garmin-pc-remote"})
                return

            if path == "/api/info":
                if not self._check_config_access(tok):
                    self._send_json(401, {"ok": False, "error": "Unauthorized"})
                    return
                th_status = thermo_mgr.get_status() if thermo_mgr else {"configured": False, "backend": "unconfigured"}
                self._send_json(200, {
                    "lan_ips": get_lan_ips(),
                    "port": self.server.server_address[1],
                    "proto": proto,
                    "has_token": bool(token_getter()),
                    "remote_url": tunnel_mgr.public_url if (tunnel_mgr and tunnel_mgr.is_running()) else "",
                    "config_path": str(store.path),
                    "unlock_configured": get_unlock_cred_path().exists(),
                    "tuya_connected": tuya_mgr.is_connected() if tuya_mgr else False,
                    "thermo_configured": th_status.get("configured", False),
                    "thermo_backend": th_status.get("backend", "unconfigured"),
                    "presets": [{"label": lbl, "type": tp, "value": val} for lbl, tp, val in SHORTCUT_PRESETS],
                })
                return

            if path == "/api/config":
                if not self._check_config_access(tok):
                    self._send_json(401, {"ok": False, "error": "Unauthorized"})
                    return
                self._send_json(200, store.load())
                return

            if path == "/api/smart/tuya/status":
                if not self._is_authorized(tok):
                    self._send_json(401, {"ok": False, "error": "Unauthorized"})
                    return
                if not tuya_mgr or not tuya_mgr.is_connected():
                    self._send_json(200, {"ok": True, "connected": False, "lights": [], "climates": []})
                    return
                try:
                    lights = tuya_mgr.get_lights(refresh=True)
                    climates = tuya_mgr.get_climate_devices(refresh=False)
                    self._send_json(200, {
                        "ok": True,
                        "connected": True,
                        "lights": lights,
                        "climates": climates,
                    })
                except Exception as exc:
                    self._send_json(500, {"ok": False, "error": str(exc)})
                return

            if path == "/api/smart/thermostat/status":
                if not self._is_authorized(tok):
                    self._send_json(401, {"ok": False, "error": "Unauthorized"})
                    return
                if not thermo_mgr:
                    self._send_json(500, {"ok": False, "error": "Thermopompe non initialisée"})
                    return
                self._send_json(200, thermo_mgr.get_status())
                return

            self._send_json(404, {"ok": False, "error": "Not found"})

        def do_POST(self) -> None:
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path.rstrip("/") or "/"
            qs = urllib.parse.parse_qs(parsed.query)
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length > 0 else b"{}"
                data = json.loads(raw.decode("utf-8"))
                if not isinstance(data, dict):
                    raise ValueError("JSON object expected")
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": f"Invalid JSON: {exc}"})
                return

            tok = str(data.get("token", qs.get("token", [""])[0]))

            if path == "/api/config":
                if not self._check_config_access(tok):
                    self._send_json(401, {"ok": False, "error": "Unauthorized"})
                    return
                saved = store.save(data)
                emit_log("Configuration des raccourcis enregistrée")
                self._send_json(200, {"ok": True, "config": saved})
                return

            if path == "/api/smart/tuya/control":
                if not self._is_authorized(tok):
                    self._send_json(401, {"ok": False, "error": "Unauthorized"})
                    return
                if not tuya_mgr or not tuya_mgr.is_connected():
                    self._send_json(400, {"ok": False, "error": "Tuya Smart non connecté (configurez dans l'app Windows)"})
                    return
                rgb_raw = data.get("rgb")
                rgb_tuple = None
                if isinstance(rgb_raw, (list, tuple)) and len(rgb_raw) == 3:
                    rgb_tuple = (int(rgb_raw[0]), int(rgb_raw[1]), int(rgb_raw[2]))
                elif "r" in data and "g" in data and "b" in data:
                    rgb_tuple = (int(data["r"]), int(data["g"]), int(data["b"]))
                power_val = data.get("power")
                if isinstance(power_val, str):
                    power_val = power_val.lower() in ("1", "true", "on")
                bri_val = data.get("brightness")
                bri_int = int(bri_val) if bri_val is not None else None
                ok, res = tuya_mgr.control_light(
                    device_id=data.get("device_id"),
                    power=bool(power_val) if power_val is not None else None,
                    toggle=bool(data.get("toggle", False)),
                    brightness=bri_int,
                    rgb=rgb_tuple,
                    white_mode=bool(data.get("white", False)),
                )
                emit_log(f"Tuya Lampe -> {'OK' if ok else res.get('error')}")
                self._send_json(200 if ok else 400, {"ok": ok, "device": res} if ok else {"ok": False, **res})
                return

            if path == "/api/smart/thermostat/control":
                if not self._is_authorized(tok):
                    self._send_json(401, {"ok": False, "error": "Unauthorized"})
                    return
                if not thermo_mgr:
                    self._send_json(500, {"ok": False, "error": "Thermopompe non initialisée"})
                    return
                power_val = data.get("power")
                if isinstance(power_val, str):
                    power_val = power_val.lower() in ("1", "true", "on")
                temp_val = int(data["temp"]) if data.get("temp") is not None else None
                delta_val = int(data["temp_delta"]) if data.get("temp_delta") is not None else None
                ok, res = thermo_mgr.control(
                    power=bool(power_val) if power_val is not None else None,
                    temp=temp_val,
                    temp_delta=delta_val,
                    mode=str(data["mode"]) if data.get("mode") is not None else None,
                    raw_query=str(data["query"]) if data.get("query") is not None else None,
                )
                emit_log(f"Thermopompe -> {res.get('message', res.get('error', 'OK'))}")
                self._send_json(200 if ok else 400, res)
                return

            if path != "/shortcut":
                self._send_json(404, {"ok": False, "error": "Not found"})
                return

            if not self._is_authorized(tok):
                self._send_json(401, {"ok": False, "error": "Unauthorized"})
                return

            slot = str(data.get("slot", "")).strip()
            label = str(data.get("label", ""))
            if slot:
                cfg = store.load()
                if slot not in cfg:
                    self._send_json(400, {"ok": False, "error": f"Slot inconnu: {slot}"})
                    return
                entry = cfg[slot]
                ok, msg = executor.execute_action(entry["type"], entry["value"])
                emit_log(f"Raccourci {slot} ({label}) [{entry['type']}] -> {msg}")
                payload: dict[str, Any] = {"ok": ok, "message": msg, "slot": slot, "type": entry["type"]}
                if ok and entry["value"].strip().lower() == "capture_screen":
                    payload["action"] = "show_screen"
                self._send_json(200 if ok else 400, payload)
                return

            shortcut = str(data.get("shortcut", ""))
            ok, msg = executor.execute_action("hotkey", shortcut)
            emit_log(f"Raccourci direct ({shortcut}) -> {msg}")
            self._send_json(200 if ok else 400, {"ok": ok, "message": msg, "shortcut": shortcut})

        def log_message(self, format: str, *args: Any) -> None:
            LOGGER.debug(format, *args)

    return PCRemoteHandler


def create_server(
    host: str = "0.0.0.0",
    port: int = 8765,
    token: str = "",
    dry_run: bool = False,
    config_path: Path | None = None,
    ssl_cert: str | None = None,
    ssl_key: str | None = None,
    on_log: Callable[[str], None] | None = None,
    token_getter: Callable[[], str] | None = None,
    tuya_mgr: TuyaSmartManager | None = None,
    thermo_mgr: GoogleHomeThermostatManager | None = None,
    tunnel_mgr: RemoteTunnelManager | None = None,
) -> ThreadingHTTPServer:
    data_dir = config_path.parent if config_path else get_data_dir()
    cfg_file = config_path or (data_dir / "shortcuts_config.json")
    store = ConfigStore(cfg_file)
    if tuya_mgr is None:
        tuya_mgr = TuyaSmartManager(data_dir)
    if thermo_mgr is None:
        thermo_mgr = GoogleHomeThermostatManager(data_dir, tuya_mgr=tuya_mgr)
    executor = ActionExecutor(dry_run=dry_run, tuya_mgr=tuya_mgr, thermo_mgr=thermo_mgr)
    proto = "https" if (ssl_cert and ssl_key) else "http"
    handler = make_handler(
        store,
        executor,
        token_getter or (lambda: token),
        proto=proto,
        on_log=on_log,
        tuya_mgr=tuya_mgr,
        thermo_mgr=thermo_mgr,
        tunnel_mgr=tunnel_mgr,
    )
    server = ThreadingHTTPServer((host, port), handler)
    if ssl_cert and ssl_key:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(certfile=ssl_cert, keyfile=ssl_key)
        server.socket = ctx.wrap_socket(server.socket, server_side=True)
    return server


def run_fake_lock_overlay() -> int:
    import tkinter as tk

    r = tk.Tk()
    r.configure(bg="black", cursor="none")
    r.attributes("-fullscreen", True, "-topmost", True)
    r.bind("<Control-Alt-u>", lambda _e: r.destroy())
    lbl = tk.Label(
        r,
        text="SYSTÈME VERROUILLÉ",
        fg="#38bdf8",
        bg="black",
        font=("Segoe UI", 28, "bold"),
    )
    lbl.pack(expand=True)
    r.mainloop()
    return 0


def save_dpapi_credentials(username: str, password: str) -> Path:
    blob = ActionExecutor._dpapi_protect(password.encode("utf-8"))
    out_file = get_data_dir() / "unlock_cred.dpapi"
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(
        json.dumps(
            {
                "username": username,
                "password_dpapi": base64.b64encode(blob).decode("ascii"),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return out_file


def is_windows_startup_enabled() -> bool:
    if "windows" not in platform.system().lower():
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, STARTUP_REG_PATH, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, STARTUP_VALUE_NAME)
            return True
    except Exception:
        return False


def set_windows_startup(enabled: bool) -> tuple[bool, str]:
    if "windows" not in platform.system().lower():
        return False, "Uniquement disponible sous Windows"
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, STARTUP_REG_PATH, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                if is_frozen():
                    cmd = f'"{sys.executable}" --minimized'
                else:
                    cmd = f'"{sys.executable}" "{Path(__file__).resolve()}" --minimized'
                winreg.SetValueEx(key, STARTUP_VALUE_NAME, 0, winreg.REG_SZ, cmd)
                return True, "Démarrage automatique activé"
            try:
                winreg.DeleteValue(key, STARTUP_VALUE_NAME)
            except FileNotFoundError:
                pass
            return True, "Démarrage automatique désactivé"
    except Exception as exc:
        return False, f"Erreur registre: {exc}"


def run_elevated_command(executable: str, arguments: str) -> bool:
    """Lance une commande avec élévation UAC sous Windows."""
    ret = ctypes.windll.shell32.ShellExecuteW(None, "runas", executable, arguments, None, 1)  # type: ignore[attr-defined]
    return int(ret) > 32


def run_gui(args: argparse.Namespace) -> int:
    import tkinter as tk
    from tkinter import filedialog, messagebox, simpledialog

    data_dir = get_data_dir()
    settings_store = CompanionSettings(data_dir / "companion_settings.json")
    saved_settings = settings_store.load()
    port = args.port if args.port_explicit else int(saved_settings["port"])
    active_token = [args.token if args.token_explicit else str(saved_settings["token"])]
    cfg_path = Path(args.config) if args.config else None

    tuya_mgr = TuyaSmartManager(data_dir)
    thermo_mgr = GoogleHomeThermostatManager(data_dir, tuya_mgr=tuya_mgr)
    tunnel_mgr = RemoteTunnelManager(data_dir)

    log_queue: queue.Queue[str] = queue.Queue()

    def push_log(msg: str) -> None:
        log_queue.put(msg)

    try:
        server = create_server(
            host=args.host,
            port=port,
            token=active_token[0],
            dry_run=args.dry_run,
            config_path=cfg_path,
            ssl_cert=args.ssl_cert,
            ssl_key=args.ssl_key,
            on_log=push_log,
            token_getter=lambda: active_token[0],
            tuya_mgr=tuya_mgr,
            thermo_mgr=thermo_mgr,
            tunnel_mgr=tunnel_mgr,
        )
    except OSError as exc:
        root_err = tk.Tk()
        root_err.withdraw()
        messagebox.showerror(
            "Garmin PC Remote",
            f"Impossible de démarrer le serveur sur le port {port}.\n"
            f"Vérifiez qu'une autre instance n'est pas déjà ouverte.\n\nDétail : {exc}",
        )
        root_err.destroy()
        return 1

    proto = "https" if (args.ssl_cert and args.ssl_key) else "http"
    lan_ips = get_lan_ips()
    primary_url = f"{proto}://{lan_ips[0] if lan_ips else '127.0.0.1'}:{port}"
    local_web_url = f"{proto}://localhost:{port}/"

    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()

    root = tk.Tk()
    root.title("Garmin PC Remote — Compagnon PC")
    root.geometry("690x630")
    root.minsize(620, 560)
    root.configure(bg="#0f172a")
    if args.minimized:
        root.iconify()

    def copy_text(val: str, label: str) -> None:
        root.clipboard_clear()
        root.clipboard_append(val)
        status_lbl.config(text=f"{label} copié : {val}", fg="#22c55e")

    def open_web() -> None:
        webbrowser.open(local_web_url)

    def add_firewall() -> None:
        if "windows" not in platform.system().lower():
            return
        cmd_args = (
            f'/c netsh advfirewall firewall delete rule name="Garmin PC Remote" >nul 2>&1 & '
            f'netsh advfirewall firewall add rule name="Garmin PC Remote" dir=in action=allow protocol=TCP localport={port}'
        )
        if run_elevated_command("cmd.exe", cmd_args):
            push_log(f"Règle Pare-feu Windows ajoutée pour le port TCP {port}")
            status_lbl.config(text=f"Pare-feu autorisé (port {port})", fg="#22c55e")
        else:
            messagebox.showwarning("Pare-feu", "Élévation refusée ou annulée.")

    def toggle_startup() -> None:
        ok, msg = set_windows_startup(bool(startup_var.get()))
        status_lbl.config(text=msg, fg="#22c55e" if ok else "#ef4444")
        if not ok:
            startup_var.set(is_windows_startup_enabled())

    def toggle_remote_tunnel() -> None:
        if tunnel_mgr.is_running():
            tunnel_mgr.stop()
            remote_btn.config(text="Activer accès à distance (2 Wi-Fi)", bg="#0ea5e9")
            remote_entry.config(state="normal")
            remote_entry.delete(0, "end")
            remote_entry.insert(0, "Désactivé (cliquez pour générer une URL HTTPS)")
            remote_entry.config(state="readonly")
            push_log("Tunnel 2 Wi-Fi arrêté")
            status_lbl.config(text="Accès à distance désactivé", fg="#94a3b8")
            return

        # Sécurisation automatique si aucun jeton n'est encore défini
        if not active_token[0]:
            gen_tok = secrets.token_urlsafe(8)
            active_token[0] = gen_tok
            token_entry.delete(0, "end")
            token_entry.insert(0, gen_tok)
            settings_store.save(port, gen_tok)
            push_log(f"Code secret généré automatiquement pour sécuriser l'accès à distance : {gen_tok}")

        remote_btn.config(text="Démarrage tunnel...", state="disabled")
        status_lbl.config(text="Connexion au tunnel HTTPS Cloudflare...", fg="#facc15")

        def _on_url(url: str) -> None:
            def _ui() -> None:
                remote_entry.config(state="normal")
                remote_entry.delete(0, "end")
                remote_entry.insert(0, url)
                remote_entry.config(state="readonly")
                remote_btn.config(text="Arrêter accès à distance (2 Wi-Fi)", bg="#ef4444", state="normal")
                status_lbl.config(text=f"2 Wi-Fi actif ! Copiez l'URL distante + Code secret dans Connect IQ.", fg="#22c55e")
            root.after(0, _ui)

        def _worker() -> None:
            try:
                tunnel_mgr.start(
                    port,
                    on_url=_on_url,
                    on_log=lambda m: push_log(m),
                )
            except Exception as exc:
                def _err() -> None:
                    remote_btn.config(text="Activer accès à distance (2 Wi-Fi)", bg="#0ea5e9", state="normal")
                    status_lbl.config(text=f"Erreur tunnel : {exc}", fg="#ef4444")
                    messagebox.showerror("Tunnel 2 Wi-Fi", str(exc))
                root.after(0, _err)

        threading.Thread(target=_worker, daemon=True).start()

    def open_tuya_dialog() -> None:
        win = tk.Toplevel(root)
        win.title("Tuya Smart / Smart Life — Connexion QR Code")
        win.geometry("460x500")
        win.configure(bg="#0f172a")
        win.transient(root)

        tk.Label(win, text="Connecter vos lampes Tuya Smart RGB", font=("Segoe UI", 12, "bold"), fg="#38bdf8", bg="#0f172a").pack(pady=(14, 4))
        tk.Label(
            win,
            text="Dans l'app Smart Life / Tuya Smart :\nMoi → Paramètres (engrenage) → Compte et sécurité → Code utilisateur",
            font=("Segoe UI", 9),
            fg="#cbd5e1",
            bg="#0f172a",
            justify="center",
        ).pack(padx=14, pady=(0, 10))

        frm = tk.Frame(win, bg="#0f172a")
        frm.pack(pady=4)
        tk.Label(frm, text="Code utilisateur :", fg="#e2e8f0", bg="#0f172a").pack(side="left", padx=(0, 6))
        code_ent = tk.Entry(frm, width=20, bg="#1e293b", fg="#f8fafc", insertbackground="#f8fafc", relief="flat", bd=5)
        code_ent.pack(side="left")

        qr_lbl = tk.Label(win, bg="#0f172a")
        qr_lbl.pack(pady=10)
        info_lbl = tk.Label(
            win,
            text="Statut : Connecté" if tuya_mgr.is_connected() else "Entrez votre Code utilisateur et cliquez sur Générer QR",
            fg="#22c55e" if tuya_mgr.is_connected() else "#94a3b8",
            bg="#0f172a",
            wraplength=420,
        )
        info_lbl.pack(pady=4)

        polling = [False]

        def start_qr() -> None:
            ucode = code_ent.get().strip()
            ok, res = tuya_mgr.start_qr_login(ucode)
            if not ok:
                info_lbl.config(text=res.get("error", "Erreur"), fg="#ef4444")
                return
            img_b64 = base64.b64encode(res["png_bytes"]).decode("ascii")
            photo = tk.PhotoImage(data=img_b64)
            qr_lbl.image = photo  # type: ignore[attr-defined]
            qr_lbl.config(image=photo)
            info_lbl.config(text="Scannez ce QR code avec votre app Tuya Smart / Smart Life...", fg="#facc15")
            polling[0] = True
            token_val = res["token"]

            def poll_loop() -> None:
                if not polling[0] or not win.winfo_exists():
                    return
                done, msg = tuya_mgr.poll_qr_login(token_val, ucode)
                if done:
                    polling[0] = False
                    info_lbl.config(text=msg, fg="#22c55e")
                    push_log(msg)
                    tuya_status_btn.config(text="Tuya Smart (Connecté ✓)", bg="#166534")
                else:
                    win.after(2500, poll_loop)

            win.after(2500, poll_loop)

        btn_row = tk.Frame(win, bg="#0f172a")
        btn_row.pack(pady=8)
        tk.Button(btn_row, text="Générer QR Code", command=start_qr, bg="#38bdf8", fg="#0f172a", font=("Segoe UI", 9, "bold"), relief="flat", padx=12, pady=6).pack(side="left", padx=6)
        if tuya_mgr.is_connected():
            def do_disc() -> None:
                tuya_mgr.disconnect()
                tuya_status_btn.config(text="Tuya Smart (Lampe RGB)", bg="#334155")
                info_lbl.config(text="Déconnecté de Tuya Smart.", fg="#94a3b8")
            tk.Button(btn_row, text="Déconnecter", command=do_disc, bg="#7f1d1d", fg="#f8fafc", relief="flat", padx=10, pady=6).pack(side="left", padx=6)

        win.protocol("WM_DELETE_WINDOW", lambda: (polling.__setitem__(0, False), win.destroy()))

    def open_thermo_dialog() -> None:
        win = tk.Toplevel(root)
        win.title("Thermopompe Google Home")
        win.geometry("500x440")
        win.configure(bg="#0f172a")
        win.transient(root)

        cfg = thermo_mgr.config
        tk.Label(win, text="Configurer votre Thermopompe (Google Home)", font=("Segoe UI", 12, "bold"), fg="#38bdf8", bg="#0f172a").pack(pady=(14, 8))

        form = tk.Frame(win, bg="#1e293b", padx=14, pady=12)
        form.pack(fill="x", padx=16)

        tk.Label(form, text="Mode de contrôle :", fg="#e2e8f0", bg="#1e293b").grid(row=0, column=0, sticky="w", pady=4)
        backend_var = tk.StringVar(value=str(cfg.get("backend", "auto")))
        tk.OptionMenu(form, backend_var, "auto", "assistant", "home_assistant", "tuya", "webhook").grid(row=0, column=1, sticky="ew", pady=4)

        tk.Label(form, text="Nom dans Google Home :", fg="#e2e8f0", bg="#1e293b").grid(row=1, column=0, sticky="w", pady=4)
        name_ent = tk.Entry(form, bg="#0f172a", fg="#f8fafc", insertbackground="#f8fafc", relief="flat", bd=4)
        name_ent.insert(0, str(cfg.get("device_name", "thermopompe")))
        name_ent.grid(row=1, column=1, sticky="ew", pady=4)

        tk.Label(form, text="Langue Assistant :", fg="#e2e8f0", bg="#1e293b").grid(row=2, column=0, sticky="w", pady=4)
        lang_ent = tk.Entry(form, bg="#0f172a", fg="#f8fafc", insertbackground="#f8fafc", relief="flat", bd=4)
        lang_ent.insert(0, str(cfg.get("language", "fr-CA")))
        lang_ent.grid(row=2, column=1, sticky="ew", pady=4)

        tk.Label(form, text="Home Assistant URL (opt.) :", fg="#e2e8f0", bg="#1e293b").grid(row=3, column=0, sticky="w", pady=4)
        ha_url_ent = tk.Entry(form, bg="#0f172a", fg="#f8fafc", insertbackground="#f8fafc", relief="flat", bd=4)
        ha_url_ent.insert(0, str(cfg.get("ha_url", "")))
        ha_url_ent.grid(row=3, column=1, sticky="ew", pady=4)

        tk.Label(form, text="Home Assistant Token (opt.) :", fg="#e2e8f0", bg="#1e293b").grid(row=4, column=0, sticky="w", pady=4)
        ha_tok_ent = tk.Entry(form, show="*", bg="#0f172a", fg="#f8fafc", insertbackground="#f8fafc", relief="flat", bd=4)
        ha_tok_ent.insert(0, str(cfg.get("ha_token", "")))
        ha_tok_ent.grid(row=4, column=1, sticky="ew", pady=4)

        tk.Label(form, text="Entité climate.* (opt.) :", fg="#e2e8f0", bg="#1e293b").grid(row=5, column=0, sticky="w", pady=4)
        ha_ent_ent = tk.Entry(form, bg="#0f172a", fg="#f8fafc", insertbackground="#f8fafc", relief="flat", bd=4)
        ha_ent_ent.insert(0, str(cfg.get("ha_entity", "")))
        ha_ent_ent.grid(row=5, column=1, sticky="ew", pady=4)

        tk.Label(form, text="Webhook URL (opt.) :", fg="#e2e8f0", bg="#1e293b").grid(row=6, column=0, sticky="w", pady=4)
        wh_ent = tk.Entry(form, bg="#0f172a", fg="#f8fafc", insertbackground="#f8fafc", relief="flat", bd=4)
        wh_ent.insert(0, str(cfg.get("webhook_url", "")))
        wh_ent.grid(row=6, column=1, sticky="ew", pady=4)
        form.columnconfigure(1, weight=1)

        msg_lbl = tk.Label(
            win,
            text="Google Assistant OAuth : Connecté ✓" if thermo_mgr.has_google_auth() else "Pour Google Home direct : sélectionnez votre credentials.json Google OAuth.",
            fg="#22c55e" if thermo_mgr.has_google_auth() else "#94a3b8",
            bg="#0f172a",
            wraplength=460,
        )
        msg_lbl.pack(pady=8)

        def save_th() -> None:
            thermo_mgr.save_config({
                "backend": backend_var.get(),
                "device_name": name_ent.get().strip() or "thermopompe",
                "language": lang_ent.get().strip() or "fr-CA",
                "ha_url": ha_url_ent.get().strip(),
                "ha_token": ha_tok_ent.get().strip(),
                "ha_entity": ha_ent_ent.get().strip(),
                "webhook_url": wh_ent.get().strip(),
            })
            st = thermo_mgr.get_status()
            if st["configured"]:
                thermo_btn.config(text="Google Home / Thermo (OK ✓)", bg="#166534")
            msg_lbl.config(text=f"Enregistré (backend actif : {st['backend']})", fg="#22c55e")

        def connect_google() -> None:
            save_th()
            path = filedialog.askopenfilename(
                parent=win,
                title="Sélectionnez le fichier OAuth credentials.json (Google Cloud)",
                filetypes=[("Fichiers JSON", "*.json"), ("Tous les fichiers", "*.*")],
            )
            if not path:
                return
            ok, m = thermo_mgr.authorize_google_oauth(path)
            msg_lbl.config(text=m, fg="#22c55e" if ok else "#ef4444")
            if ok:
                thermo_btn.config(text="Google Home / Thermo (OK ✓)", bg="#166534")
                push_log(m)

        b_row = tk.Frame(win, bg="#0f172a")
        b_row.pack(pady=6)
        tk.Button(b_row, text="Enregistrer", command=save_th, bg="#22c55e", fg="#052e16", font=("Segoe UI", 9, "bold"), relief="flat", padx=12, pady=6).pack(side="left", padx=5)
        tk.Button(b_row, text="Connecter Google (credentials.json)", command=connect_google, bg="#38bdf8", fg="#0f172a", font=("Segoe UI", 9, "bold"), relief="flat", padx=12, pady=6).pack(side="left", padx=5)

    def setup_unlock_gui() -> None:
        default_user = getpass.getuser()
        user = simpledialog.askstring(
            "Déverrouillage Windows",
            "Nom d'utilisateur Windows (ex: MonPC\\MonNom ou MonNom) :",
            initialvalue=default_user,
            parent=root,
        )
        if not user:
            return
        pwd = simpledialog.askstring(
            "Déverrouillage Windows",
            "Mot de passe / PIN Windows (chiffré localement par DPAPI) :",
            show="*",
            parent=root,
        )
        if pwd is None:
            return
        try:
            out_file = save_dpapi_credentials(user.strip(), pwd)
            push_log(f"Identifiants DPAPI enregistrés dans {out_file}")
            status_lbl.config(text="Mot de passe enregistré (DPAPI)", fg="#22c55e")
        except Exception as exc:
            messagebox.showerror("Erreur DPAPI", str(exc))

    def install_unlock_dll() -> None:
        dll_src = get_bundled_dll_path()
        if dll_src is None:
            messagebox.showinfo(
                "Module Windows Unlock",
                "GarminUnlockProvider.dll introuvable. Consultez windows_unlock/README_UNLOCK.md sur GitHub.",
            )
            return
        cmd_args = (
            f'/c copy /Y "{dll_src}" "C:\\Windows\\System32\\GarminUnlockProvider.dll" && '
            f'regsvr32 /s "C:\\Windows\\System32\\GarminUnlockProvider.dll"'
        )
        if run_elevated_command("cmd.exe", cmd_args):
            push_log("Installation de GarminUnlockProvider.dll lancée (UAC)")
            status_lbl.config(text="DLL installée dans System32", fg="#22c55e")
        else:
            messagebox.showwarning("Installation DLL", "Élévation refusée ou annulée.")

    def save_companion_prefs() -> None:
        try:
            new_port = int(port_entry.get().strip())
            if not (1 <= new_port <= 65535):
                raise ValueError("Port invalide")
        except ValueError:
            messagebox.showerror("Port invalide", "Entrez un port entre 1 et 65535.")
            return
        new_tok = token_entry.get().strip()
        active_token[0] = new_tok
        settings_store.save(new_port, new_tok)
        if new_port != port:
            messagebox.showinfo(
                "Port modifié",
                "Code secret appliqué immédiatement. Relancez l'application pour appliquer le nouveau port.",
            )
        else:
            status_lbl.config(text="Code secret enregistré et appliqué immédiatement", fg="#22c55e")

    # Header
    hdr = tk.Frame(root, bg="#0f172a", padx=18, pady=10)
    hdr.pack(fill="x")
    hdr_top = tk.Frame(hdr, bg="#0f172a")
    hdr_top.pack(fill="x")
    tk.Label(hdr_top, text="Garmin PC Remote", font=("Segoe UI", 16, "bold"), fg="#38bdf8", bg="#0f172a").pack(side="left")
    tk.Label(
        hdr,
        text="Serveur compagnon actif — contrôle PC, 2 Wi-Fi à distance, Tuya Smart & Google Home.",
        font=("Segoe UI", 9),
        fg="#94a3b8",
        bg="#0f172a",
    ).pack(anchor="w")

    # Local & Remote Connection card
    card = tk.Frame(root, bg="#1e293b", padx=14, pady=10, highlightbackground="#334155", highlightthickness=1)
    card.pack(fill="x", padx=18, pady=(0, 8))
    tk.Label(card, text="URL locale (même Wi-Fi / Bluetooth) :", font=("Segoe UI", 9, "bold"), fg="#e2e8f0", bg="#1e293b").pack(anchor="w")
    url_row = tk.Frame(card, bg="#1e293b")
    url_row.pack(fill="x", pady=(4, 8))
    url_box = tk.Entry(url_row, font=("Consolas", 10, "bold"), fg="#38bdf8", bg="#0f172a", relief="flat", bd=5)
    url_box.insert(0, primary_url)
    url_box.config(state="readonly", readonlybackground="#0f172a")
    url_box.pack(side="left", fill="x", expand=True, padx=(0, 6))
    tk.Button(url_row, text="Copier URL locale", command=lambda: copy_text(primary_url, "URL locale"), bg="#38bdf8", fg="#0f172a", font=("Segoe UI", 9, "bold"), relief="flat", padx=10, pady=5).pack(side="left", padx=(0, 6))
    tk.Button(url_row, text="Configurer Raccourcis (Web)", command=open_web, bg="#22c55e", fg="#052e16", font=("Segoe UI", 9, "bold"), relief="flat", padx=10, pady=5).pack(side="left")

    tk.Label(card, text="Accès à distance (2 Wi-Fi différents montre / PC) :", font=("Segoe UI", 9, "bold"), fg="#e2e8f0", bg="#1e293b").pack(anchor="w")
    rem_row = tk.Frame(card, bg="#1e293b")
    rem_row.pack(fill="x", pady=(4, 0))
    remote_entry = tk.Entry(rem_row, font=("Consolas", 9), fg="#22c55e", bg="#0f172a", relief="flat", bd=5)
    remote_entry.insert(0, "Désactivé (cliquez pour générer une URL HTTPS)")
    remote_entry.config(state="readonly", readonlybackground="#0f172a")
    remote_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
    tk.Button(rem_row, text="Copier", command=lambda: copy_text(remote_entry.get(), "URL distante") if tunnel_mgr.public_url else None, bg="#334155", fg="#f8fafc", font=("Segoe UI", 9), relief="flat", padx=8, pady=5).pack(side="left", padx=(0, 6))
    remote_btn = tk.Button(rem_row, text="Activer accès à distance (2 Wi-Fi)", command=toggle_remote_tunnel, bg="#0ea5e9", fg="#0f172a", font=("Segoe UI", 9, "bold"), relief="flat", padx=10, pady=5)
    remote_btn.pack(side="left")

    # Smart Home & Windows options
    opts = tk.Frame(root, bg="#1e293b", padx=14, pady=10, highlightbackground="#334155", highlightthickness=1)
    opts.pack(fill="x", padx=18, pady=(0, 8))

    row1 = tk.Frame(opts, bg="#1e293b")
    row1.pack(fill="x", pady=(0, 8))
    tk.Label(row1, text="Port :", fg="#cbd5e1", bg="#1e293b", font=("Segoe UI", 9)).pack(side="left")
    port_entry = tk.Entry(row1, width=7, bg="#0f172a", fg="#f8fafc", insertbackground="#f8fafc", relief="flat", bd=4)
    port_entry.insert(0, str(port))
    port_entry.pack(side="left", padx=(6, 12))

    tk.Label(row1, text="Code secret :", fg="#cbd5e1", bg="#1e293b", font=("Segoe UI", 9)).pack(side="left")
    token_entry = tk.Entry(row1, width=18, bg="#0f172a", fg="#f8fafc", insertbackground="#f8fafc", relief="flat", bd=4)
    token_entry.insert(0, active_token[0])
    token_entry.pack(side="left", padx=(6, 8))
    tk.Button(row1, text="Appliquer", command=save_companion_prefs, bg="#334155", fg="#f8fafc", font=("Segoe UI", 8, "bold"), relief="flat", padx=8, pady=4).pack(side="left", padx=(0, 6))
    tk.Button(row1, text="Copier code", command=lambda: copy_text(token_entry.get(), "Code secret"), bg="#334155", fg="#f8fafc", font=("Segoe UI", 8), relief="flat", padx=8, pady=4).pack(side="left")

    row2 = tk.Frame(opts, bg="#1e293b")
    row2.pack(fill="x", pady=(0, 6))
    tuya_status_btn = tk.Button(
        row2,
        text="Tuya Smart (Connecté ✓)" if tuya_mgr.is_connected() else "Tuya Smart (Lampe RGB)",
        command=open_tuya_dialog,
        bg="#166534" if tuya_mgr.is_connected() else "#334155",
        fg="#f8fafc",
        font=("Segoe UI", 9, "bold"),
        relief="flat",
        padx=10,
        pady=5,
    )
    tuya_status_btn.pack(side="left", padx=(0, 8))
    th_ok = thermo_mgr.get_status().get("configured", False)
    thermo_btn = tk.Button(
        row2,
        text="Google Home / Thermo (OK ✓)" if th_ok else "Google Home (Thermopompe)",
        command=open_thermo_dialog,
        bg="#166534" if th_ok else "#334155",
        fg="#f8fafc",
        font=("Segoe UI", 9, "bold"),
        relief="flat",
        padx=10,
        pady=5,
    )
    thermo_btn.pack(side="left", padx=(0, 8))
    tk.Button(row2, text="Autoriser Pare-feu", command=add_firewall, bg="#334155", fg="#f8fafc", font=("Segoe UI", 9), relief="flat", padx=10, pady=5).pack(side="left")

    row3 = tk.Frame(opts, bg="#1e293b")
    row3.pack(fill="x")
    tk.Button(row3, text="Mot de passe Unlock (DPAPI)", command=setup_unlock_gui, bg="#334155", fg="#f8fafc", font=("Segoe UI", 9), relief="flat", padx=10, pady=4).pack(side="left", padx=(0, 8))
    if get_bundled_dll_path() is not None:
        tk.Button(row3, text="Installer DLL Unlock", command=install_unlock_dll, bg="#334155", fg="#f8fafc", font=("Segoe UI", 9), relief="flat", padx=10, pady=4).pack(side="left", padx=(0, 8))

    startup_var = tk.BooleanVar(value=is_windows_startup_enabled())
    tk.Checkbutton(
        row3,
        text="Démarrer avec Windows",
        variable=startup_var,
        command=toggle_startup,
        fg="#e2e8f0",
        bg="#1e293b",
        selectcolor="#0f172a",
        activebackground="#1e293b",
        activeforeground="#e2e8f0",
        font=("Segoe UI", 9),
    ).pack(side="right")

    # Activity log
    log_frame = tk.Frame(root, bg="#0f172a", padx=18)
    log_frame.pack(fill="both", expand=True)
    tk.Label(log_frame, text="Journal d'activité :", fg="#94a3b8", bg="#0f172a", font=("Segoe UI", 9)).pack(anchor="w")
    log_text = tk.Text(log_frame, height=8, bg="#0b1120", fg="#cbd5e1", font=("Consolas", 9), relief="flat", bd=6, state="disabled")
    log_text.pack(fill="both", expand=True, pady=(4, 6))

    bottom_bar = tk.Frame(root, bg="#0f172a", padx=18, pady=6)
    bottom_bar.pack(fill="x")
    status_lbl = tk.Label(bottom_bar, text=f"En écoute sur {primary_url}", fg="#38bdf8", bg="#0f172a", font=("Segoe UI", 9))
    status_lbl.pack(side="left")

    tray_icon_ref: list[Any] = [None]
    is_quitting = [False]

    def _create_tray_image() -> Any:
        from PIL import Image as PilImage, ImageDraw  # type: ignore

        img = PilImage.new("RGBA", (64, 64), (15, 23, 42, 255))
        draw = ImageDraw.Draw(img)
        draw.ellipse((6, 6, 58, 58), outline=(56, 189, 248, 255), width=6)
        draw.ellipse((20, 20, 44, 44), fill=(56, 189, 248, 255))
        return img

    def restore_from_tray() -> None:
        root.deiconify()
        root.state("normal")
        root.lift()
        root.focus_force()

    def hide_to_tray() -> None:
        if tray_icon_ref[0] is not None:
            root.withdraw()
        else:
            root.iconify()

    def quit_app() -> None:
        if is_quitting[0]:
            return
        is_quitting[0] = True
        if tray_icon_ref[0] is not None:
            try:
                tray_icon_ref[0].stop()
            except Exception:
                pass
        tunnel_mgr.stop()
        try:
            server.shutdown()
            server.server_close()
        except Exception:
            pass
        root.destroy()

    tk.Button(bottom_bar, text="Quitter", command=quit_app, bg="#7f1d1d", fg="#f8fafc", font=("Segoe UI", 8, "bold"), relief="flat", padx=10, pady=4).pack(side="right")
    tk.Button(bottom_bar, text="Réduire dans la tray", command=hide_to_tray, bg="#334155", fg="#f8fafc", font=("Segoe UI", 8, "bold"), relief="flat", padx=10, pady=4).pack(side="right", padx=(0, 6))

    try:
        import pystray  # type: ignore

        tray_menu = pystray.Menu(
            pystray.MenuItem("Ouvrir Garmin PC Remote", lambda _i, _m: root.after(0, restore_from_tray), default=True),
            pystray.MenuItem("Configurer Raccourcis (Web)", lambda _i, _m: webbrowser.open(local_web_url)),
            pystray.MenuItem("Quitter", lambda _i, _m: root.after(0, quit_app)),
        )
        t_icon = pystray.Icon("GarminPCRemote", _create_tray_image(), "Garmin PC Remote", tray_menu)
        tray_icon_ref[0] = t_icon
        threading.Thread(target=t_icon.run, daemon=True).start()
    except Exception as exc:
        LOGGER.warning("Tray icon indisponible (%s)", exc)

    if args.minimized:
        root.after(50, hide_to_tray)

    push_log(f"Serveur démarré : {primary_url} (config : {data_dir / 'shortcuts_config.json'})")
    if not args.minimized and not (data_dir / "companion_settings.json").exists():
        root.after(600, open_web)

    def poll_logs() -> None:
        while not log_queue.empty():
            line = log_queue.get_nowait()
            log_text.config(state="normal")
            log_text.insert("end", line + "\n")
            log_text.see("end")
            log_text.config(state="disabled")
        root.after(200, poll_logs)

    def on_unmap(_event: Any) -> None:
        if not is_quitting[0] and tray_icon_ref[0] is not None:
            try:
                if root.state() == "iconic":
                    root.after(10, hide_to_tray)
            except Exception:
                pass

    def on_close() -> None:
        if tray_icon_ref[0] is not None:
            hide_to_tray()
        else:
            quit_app()

    root.bind("<Unmap>", on_unmap)
    root.protocol("WM_DELETE_WINDOW", on_close)
    root.after(200, poll_logs)
    root.mainloop()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Serveur compagnon & configurateur Garmin PC Remote")
    parser.add_argument("--host", default="0.0.0.0", help="Adresse d'écoute (défaut: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8765, help="Port HTTP/HTTPS (défaut: 8765)")
    parser.add_argument("--token", default=os.environ.get("PC_REMOTE_TOKEN", ""), help="Code secret optionnel")
    parser.add_argument("--config", default=None, help="Chemin du fichier shortcuts_config.json")
    parser.add_argument("--dry-run", action="store_true", help="Simuler les actions sans les exécuter")
    parser.add_argument("--ssl-cert", default=None, help="Chemin du certificat TLS (.pem)")
    parser.add_argument("--ssl-key", default=None, help="Chemin de la clé privée TLS (.pem)")
    parser.add_argument("--setup-unlock", action="store_true", help="Configurer le mot de passe Windows (DPAPI) pour real_unlock")
    parser.add_argument("--headless", action="store_true", help="Exécuter en mode console sans fenêtre graphique")
    parser.add_argument("--minimized", action="store_true", help="Démarrer réduit")
    parser.add_argument("--fake-lock-overlay", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    args.port_explicit = "--port" in sys.argv
    args.token_explicit = "--token" in sys.argv or "PC_REMOTE_TOKEN" in os.environ

    if args.fake_lock_overlay:
        return run_fake_lock_overlay()

    if args.setup_unlock:
        if "windows" not in platform.system().lower():
            print("Erreur: --setup-unlock fonctionne uniquement sous Windows.")
            return 1
        user = input(f"Nom d'utilisateur Windows [{getpass.getuser()}]: ").strip() or getpass.getuser()
        pwd = getpass.getpass("Mot de passe / PIN Windows: ")
        out_file = save_dpapi_credentials(user, pwd)
        print(f"Identifiants chiffrés enregistrés dans {out_file}")
        return 0

    use_gui = (
        not args.headless
        and not args.dry_run
        and "windows" in platform.system().lower()
    )
    if use_gui:
        try:
            return run_gui(args)
        except Exception as exc:
            LOGGER.warning("Interface graphique indisponible (%s), bascule en mode console.", exc)

    cfg_path = Path(args.config) if args.config else None
    server = create_server(
        host=args.host,
        port=args.port,
        token=args.token,
        dry_run=args.dry_run,
        config_path=cfg_path,
        ssl_cert=args.ssl_cert,
        ssl_key=args.ssl_key,
    )
    proto = "https" if (args.ssl_cert and args.ssl_key) else "http"
    LOGGER.info("Configurateur PC : %s://localhost:%d/", proto, args.port)
    for ip in get_lan_ips():
        LOGGER.info("URL montre (LAN) : %s://%s:%d/shortcut", proto, ip, args.port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        LOGGER.info("Arrêt du serveur.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
