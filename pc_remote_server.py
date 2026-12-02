#!/usr/bin/env python3
"""Serveur compagnon PC + configurateur Web pour Garmin Connect IQ PC Remote.

- Sur la montre : vous activez les boutons et choisissez leur nom, icône, couleur et numéro de raccourci (1..10).
- Sur le PC : vous définissez ce que fait chaque Raccourci 1..10 via http://localhost:8765/ ou shortcuts_config.json
  (raccourci clavier, ouvrir une application/URL, taper du texte précis, exécuter une commande).
"""

from __future__ import annotations

import argparse
import ctypes
import json
import logging
import os
import platform
import shlex
import ssl
import subprocess
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
LOGGER = logging.getLogger("pc_remote")

DEFAULT_CONFIG: dict[str, dict[str, str]] = {
    "1": {"name": "Lecture / Pause", "type": "hotkey", "value": "media_play_pause"},
    "2": {"name": "Volume +", "type": "hotkey", "value": "volume_up"},
    "3": {"name": "Volume -", "type": "hotkey", "value": "volume_down"},
    "4": {"name": "Muet", "type": "hotkey", "value": "volume_mute"},
    "5": {"name": "Verrouiller PC", "type": "hotkey", "value": "lock_screen"},
    "6": {"name": "Ouvrir Navigateur", "type": "open_app", "value": "https://www.google.com"},
    "7": {"name": "Taper un texte", "type": "type_text", "value": "Bonjour !"},
    "8": {"name": "Capture écran", "type": "hotkey", "value": "screenshot"},
    "9": {"name": "Commande perso", "type": "command", "value": ""},
    "10": {"name": "Raccourci 10", "type": "hotkey", "value": ""},
}


class ConfigStore:
    """Charge et sauvegarde la configuration des raccourcis 1..10 dans un fichier JSON."""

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
        for i in range(1, 11):
            k = str(i)
            entry = data.get(k, DEFAULT_CONFIG[k])
            if not isinstance(entry, dict):
                entry = DEFAULT_CONFIG[k]
            action_type = str(entry.get("type", "hotkey"))
            if action_type not in {"hotkey", "open_app", "type_text", "command"}:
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
    """Exécute les 4 types d'actions sur le PC (hotkey, open_app, type_text, command)."""

    def __init__(self, dry_run: bool = False) -> None:
        self.dry_run = dry_run
        self.system = platform.system().lower()
        self._pyautogui = self._try_import_pyautogui()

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
        return False, f"Type d'action inconnu: {action_type}"

    def _execute_hotkey(self, shortcut: str) -> tuple[bool, str]:
        cleaned = shortcut.strip().lower()
        if cleaned == "lock_screen":
            return self._lock_screen()
        if cleaned == "screenshot":
            return self._hotkey(["win", "shift", "s"] if "windows" in self.system else ["ctrl", "shift", "p"])

        media_map = {
            "media_play_pause": ("playpause", 0xB3),
            "volume_up": ("volumeup", 0xAF),
            "volume_down": ("volumedown", 0xAE),
            "volume_mute": ("volumemute", 0xAD),
            "media_next": ("nexttrack", 0xB0),
            "media_prev": ("prevtrack", 0xB1),
        }
        if cleaned in media_map:
            key_name, vk_code = media_map[cleaned]
            return self._press_media_key(key_name, vk_code)

        parts = [p.strip() for p in cleaned.split("+") if p.strip()]
        if not parts:
            return False, "Raccourci clavier invalide"
        return self._hotkey(parts)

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

    def _type_text(self, text: str) -> tuple[bool, str]:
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
<title>Garmin PC Remote — Raccourcis PC</title>
<style>
  body{font-family:system-ui,-apple-system,sans-serif;background:#0f172a;color:#f8fafc;margin:0;padding:24px}
  .wrap{max-width:860px;margin:0 auto}
  h1{margin:0 0 6px;font-size:1.5rem;color:#38bdf8}
  p{color:#94a3b8;margin:0 0 20px}
  .card{background:#1e293b;border:1px solid #334155;border-radius:10px;padding:14px;margin-bottom:12px;display:grid;grid-template-columns:130px 180px 1fr 90px;gap:10px;align-items:center}
  .slot{font-weight:700;color:#e2e8f0}
  input,select{background:#0f172a;color:#f8fafc;border:1px solid #475569;border-radius:6px;padding:8px;font-size:.9rem;width:100%;box-sizing:border-box}
  button{background:#38bdf8;color:#0f172a;border:0;border-radius:6px;padding:9px 14px;font-weight:700;cursor:pointer}
  button.test{background:#334155;color:#f8fafc}
  .bar{display:flex;gap:12px;align-items:center;margin-top:16px}
  #msg{color:#22c55e;font-weight:600}
  @media(max-width:700px){.card{grid-template-columns:1fr}}
</style>
</head>
<body>
<div class="wrap">
  <h1>Garmin PC Remote — Configuration des Raccourcis</h1>
  <p>Dans Connect IQ, choisissez le numéro de raccourci (1 à 10) de chaque bouton. Ici, définissez l'action exacte sur votre PC.</p>
  <div id="list"></div>
  <div class="bar">
    <button onclick="saveAll()">Enregistrer</button>
    <span id="msg"></span>
  </div>
</div>
<script>
let cfg = {};
async function loadCfg(){
  const r = await fetch('/api/config');
  cfg = await r.json();
  const list = document.getElementById('list');
  list.innerHTML = '';
  for(let i=1;i<=10;i++){
    const k = String(i), item = cfg[k] || {name:'Raccourci '+k, type:'hotkey', value:''};
    const row = document.createElement('div');
    row.className = 'card';
    row.innerHTML = `
      <div class="slot">Raccourci ${k}</div>
      <select id="t_${k}">
        <option value="hotkey" ${item.type==='hotkey'?'selected':''}>Raccourci clavier</option>
        <option value="open_app" ${item.type==='open_app'?'selected':''}>Ouvrir une app / URL</option>
        <option value="type_text" ${item.type==='type_text'?'selected':''}>Taper du texte précis</option>
        <option value="command" ${item.type==='command'?'selected':''}>Exécuter une commande</option>
      </select>
      <input id="v_${k}" value="${(item.value||'').replace(/"/g,'&quot;')}" placeholder="Ex: ctrl+alt+l, spotify, Bonjour !, code .">
      <button class="test" onclick="testSlot(${k})">Tester</button>
    `;
    list.appendChild(row);
  }
}
async function saveAll(){
  const payload = {};
  for(let i=1;i<=10;i++){
    const k = String(i);
    payload[k] = {
      name: (cfg[k] && cfg[k].name) || ('Raccourci '+k),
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
  const r = await fetch('/shortcut',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({slot:k,label:'Test '+k})});
  const res = await r.json();
  document.getElementById('msg').textContent = res.message || res.error || 'OK';
}
loadCfg();
</script>
</body>
</html>
"""


def make_handler(
    store: ConfigStore,
    executor: ActionExecutor,
    auth_token: str,
) -> type[BaseHTTPRequestHandler]:
    class PCRemoteHandler(BaseHTTPRequestHandler):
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
            path = self.path.rstrip("/") or "/"
            if path == "/":
                self._send_html(CONFIG_HTML)
                return
            if path == "/health":
                self._send_json(200, {"status": "ok", "service": "garmin-pc-remote"})
                return
            if path == "/api/config":
                self._send_json(200, store.load())
                return
            self._send_json(404, {"ok": False, "error": "Not found"})

        def do_POST(self) -> None:
            path = self.path.rstrip("/")
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length > 0 else b"{}"
                data = json.loads(raw.decode("utf-8"))
                if not isinstance(data, dict):
                    raise ValueError("JSON object expected")
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": f"Invalid JSON: {exc}"})
                return

            if path == "/api/config":
                saved = store.save(data)
                self._send_json(200, {"ok": True, "config": saved})
                return

            if path != "/shortcut":
                self._send_json(404, {"ok": False, "error": "Not found"})
                return

            if auth_token and data.get("token", "") != auth_token:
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
                LOGGER.info("Raccourci %s (%s) [%s] -> %s | ok=%s", slot, label, entry["type"], msg, ok)
                self._send_json(200 if ok else 400, {"ok": ok, "message": msg, "slot": slot, "type": entry["type"]})
                return

            # Compatibilité directe si un champ 'shortcut' est envoyé
            shortcut = str(data.get("shortcut", ""))
            ok, msg = executor.execute_action("hotkey", shortcut)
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
) -> ThreadingHTTPServer:
    cfg_file = config_path or (Path(__file__).resolve().parent / "shortcuts_config.json")
    store = ConfigStore(cfg_file)
    executor = ActionExecutor(dry_run=dry_run)
    handler = make_handler(store, executor, token)
    server = ThreadingHTTPServer((host, port), handler)
    if ssl_cert and ssl_key:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(certfile=ssl_cert, keyfile=ssl_key)
        server.socket = ctx.wrap_socket(server.socket, server_side=True)
    return server


def main() -> int:
    parser = argparse.ArgumentParser(description="Serveur compagnon & configurateur Garmin PC Remote")
    parser.add_argument("--host", default="0.0.0.0", help="Adresse d'écoute (défaut: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8765, help="Port HTTP/HTTPS (défaut: 8765)")
    parser.add_argument("--token", default=os.environ.get("PC_REMOTE_TOKEN", ""), help="Code secret optionnel")
    parser.add_argument("--config", default=None, help="Chemin du fichier shortcuts_config.json")
    parser.add_argument("--dry-run", action="store_true", help="Simuler les actions sans les exécuter")
    parser.add_argument("--ssl-cert", default=None, help="Chemin du certificat TLS (.pem)")
    parser.add_argument("--ssl-key", default=None, help="Chemin de la clé privée TLS (.pem)")
    args = parser.parse_args()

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
    LOGGER.info("Endpoint montre  : %s://%s:%d/shortcut", proto, args.host, args.port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        LOGGER.info("Arrêt du serveur.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
