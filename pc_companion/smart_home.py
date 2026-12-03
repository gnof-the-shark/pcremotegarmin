#!/usr/bin/env python3
"""Gestionnaires domotiques (Tuya Smart via QR Code & Google Home / Thermopompe)."""

from __future__ import annotations

import colorsys
import io
import json
import logging
import shutil
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any

LOGGER = logging.getLogger("pc_remote.smart_home")

TUYA_CLIENT_ID = "HA_3y9q4ak7g4ephrvke"
TUYA_SCHEMA = "haauthorize"
LIGHT_CATEGORIES = {"dj", "dd", "fwd", "dc", "xdd", "fsd", "tgq", "tgkg", "tyndj"}
CLIMATE_CATEGORIES = {"kt", "wk", "wnykq", "ktkzq", "rs"}


def generate_qr_png(payload: str, box_size: int = 6) -> bytes:
    """Génère un QR code PNG en mémoire."""
    import qrcode  # type: ignore

    qr = qrcode.QRCode(border=2, box_size=box_size)
    qr.add_data(payload)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


class TuyaSmartManager:
    """Connexion et contrôle Tuya Smart / Smart Life via QR Code (tuya-device-sharing-sdk)."""

    def __init__(self, data_dir: Path) -> None:
        self.session_file = data_dir / "tuya_session.json"
        self._lock = threading.Lock()
        self._manager: Any = None
        self._session: dict[str, Any] = {}
        self._load_session()

    def _load_session(self) -> None:
        if self.session_file.exists():
            try:
                raw = json.loads(self.session_file.read_text(encoding="utf-8"))
                if isinstance(raw, dict) and raw.get("token_info") and raw.get("endpoint"):
                    self._session = raw
            except Exception as exc:
                LOGGER.warning("Erreur lecture session Tuya: %s", exc)

    def _save_session(self, session: dict[str, Any]) -> None:
        self._session = session
        self.session_file.parent.mkdir(parents=True, exist_ok=True)
        self.session_file.write_text(
            json.dumps(session, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def is_connected(self) -> bool:
        return bool(self._session.get("token_info") and self._session.get("endpoint"))

    def disconnect(self) -> None:
        with self._lock:
            self._manager = None
            self._session = {}
            if self.session_file.exists():
                self.session_file.unlink()

    def start_qr_login(self, user_code: str) -> tuple[bool, dict[str, Any]]:
        code = user_code.strip()
        if not code:
            return False, {"error": "Code utilisateur Tuya / Smart Life requis."}
        try:
            from tuya_sharing import LoginControl  # type: ignore

            ctrl = LoginControl()
            resp = ctrl.qr_code(TUYA_CLIENT_ID, TUYA_SCHEMA, code)
            if not resp.get("success"):
                return False, {
                    "error": f"Échec QR Tuya ({resp.get('code', '?')}): {resp.get('msg', 'Vérifiez votre Code utilisateur')}"
                }
            res = resp.get("result", {})
            token = str(res.get("token", ""))
            qrcode_url = str(res.get("qrcode", ""))
            if not token or not qrcode_url:
                return False, {"error": "Réponse QR Tuya incomplète"}
            return True, {
                "token": token,
                "qrcode": qrcode_url,
                "user_code": code,
                "png_bytes": generate_qr_png(qrcode_url, box_size=6),
            }
        except Exception as exc:
            return False, {"error": f"Erreur Tuya QR: {exc}"}

    def poll_qr_login(self, token: str, user_code: str) -> tuple[bool, str]:
        try:
            from tuya_sharing import LoginControl  # type: ignore

            ctrl = LoginControl()
            ok, result = ctrl.login_result(token, TUYA_CLIENT_ID, user_code.strip())
            if not ok:
                return False, str(result.get("msg", "En attente du scan..."))

            endpoint = str(result.get("endpoint", ""))
            terminal_id = str(result.get("terminal_id", ""))
            token_info = {
                "access_token": result.get("access_token", ""),
                "refresh_token": result.get("refresh_token", ""),
                "expire_time": result.get("expire_time", 0),
                "uid": result.get("uid", ""),
                "t": result.get("t", int(time.time() * 1000)),
            }
            session = {
                "user_code": user_code.strip(),
                "terminal_id": terminal_id,
                "endpoint": endpoint,
                "token_info": token_info,
            }
            with self._lock:
                self._save_session(session)
                self._manager = None
            devices = self.refresh_devices()
            return True, f"Connecté à Tuya Smart ! {len(devices)} appareil(s) détecté(s)."
        except Exception as exc:
            return False, f"Erreur vérification Tuya: {exc}"

    def _ensure_manager(self) -> Any:
        if not self.is_connected():
            raise RuntimeError("Compte Tuya Smart non connecté.")
        if self._manager is not None:
            return self._manager

        from tuya_sharing import Manager, SharingTokenListener  # type: ignore

        outer = self

        class _TokenListener(SharingTokenListener):
            def update_token(self, token_info: dict[str, Any]) -> None:
                sess = dict(outer._session)
                sess["token_info"] = token_info
                outer._save_session(sess)

        sess = self._session
        mgr = Manager(
            TUYA_CLIENT_ID,
            sess["user_code"],
            sess["terminal_id"],
            sess["endpoint"],
            dict(sess["token_info"]),
            _TokenListener(),
        )
        mgr.update_device_cache()
        self._manager = mgr
        return mgr

    def refresh_devices(self) -> list[dict[str, Any]]:
        with self._lock:
            mgr = self._ensure_manager()
            mgr.update_device_cache()
            return [self._serialize_device(d) for d in mgr.device_map.values()]

    @staticmethod
    def _is_light(dev: Any) -> bool:
        cat = str(getattr(dev, "category", "")).lower()
        st = getattr(dev, "status", {}) or {}
        fn = getattr(dev, "function", {}) or {}
        if cat in LIGHT_CATEGORIES:
            return True
        keys = set(st.keys()) | set(fn.keys())
        return bool(keys & {"switch_led", "colour_data", "colour_data_v2", "bright_value", "bright_value_v2"})

    @staticmethod
    def _is_climate(dev: Any) -> bool:
        cat = str(getattr(dev, "category", "")).lower()
        st = getattr(dev, "status", {}) or {}
        fn = getattr(dev, "function", {}) or {}
        if cat in CLIMATE_CATEGORIES:
            return True
        keys = set(st.keys()) | set(fn.keys())
        return bool(keys & {"temp_set", "temp_current", "mode"}) and "switch_led" not in keys

    @classmethod
    def _serialize_device(cls, dev: Any) -> dict[str, Any]:
        st = dict(getattr(dev, "status", {}) or {})
        fn = set((getattr(dev, "function", {}) or {}).keys())
        is_light = cls._is_light(dev)
        is_climate = cls._is_climate(dev)

        on_val = bool(st.get("switch_led", st.get("switch", st.get("switch_1", False))))
        bright_pct = 100
        if "bright_value_v2" in st:
            bright_pct = max(1, min(100, round(int(st["bright_value_v2"]) / 10)))
        elif "bright_value" in st:
            bright_pct = max(1, min(100, round(int(st["bright_value"]) * 100 / 255)))
        elif "colour_data_v2" in st and isinstance(st["colour_data_v2"], str) and len(st["colour_data_v2"]) == 12:
            try:
                v = int(st["colour_data_v2"][8:12], 16)
                bright_pct = max(1, min(100, round(v / 10)))
            except Exception:
                pass

        return {
            "id": str(getattr(dev, "id", "")),
            "name": str(getattr(dev, "name", "Appareil Tuya")),
            "category": str(getattr(dev, "category", "")),
            "online": bool(getattr(dev, "online", True)),
            "kind": "light" if is_light else "climate" if is_climate else "other",
            "on": on_val,
            "brightness": bright_pct,
            "work_mode": str(st.get("work_mode", "white")),
            "functions": sorted(fn),
            "status": st,
        }

    def get_lights(self, refresh: bool = True) -> list[dict[str, Any]]:
        devices = self.refresh_devices() if refresh else [
            self._serialize_device(d) for d in self._ensure_manager().device_map.values()
        ]
        lights = [d for d in devices if d["kind"] == "light"]
        return lights if lights else devices

    def get_climate_devices(self, refresh: bool = False) -> list[dict[str, Any]]:
        devices = self.refresh_devices() if refresh else [
            self._serialize_device(d) for d in self._ensure_manager().device_map.values()
        ]
        return [d for d in devices if d["kind"] == "climate"]

    def control_light(
        self,
        device_id: str | None = None,
        power: bool | None = None,
        toggle: bool = False,
        brightness: int | None = None,
        rgb: tuple[int, int, int] | None = None,
        white_mode: bool = False,
    ) -> tuple[bool, dict[str, Any]]:
        try:
            with self._lock:
                mgr = self._ensure_manager()
                if not mgr.device_map:
                    mgr.update_device_cache()
                target = None
                if device_id and device_id in mgr.device_map:
                    target = mgr.device_map[device_id]
                else:
                    for dev in mgr.device_map.values():
                        if self._is_light(dev):
                            target = dev
                            break
                    if target is None and mgr.device_map:
                        target = next(iter(mgr.device_map.values()))
                if target is None:
                    return False, {"error": "Aucune lampe Tuya trouvée sur le compte"}

                st = getattr(target, "status", {}) or {}
                fn = set((getattr(target, "function", {}) or {}).keys())
                all_codes = set(st.keys()) | fn
                switch_code = (
                    "switch_led" if "switch_led" in all_codes else
                    "switch_1" if "switch_1" in all_codes else
                    "switch"
                )
                use_v2 = ("bright_value_v2" in all_codes) or ("colour_data_v2" in all_codes)

                commands: list[dict[str, Any]] = []
                cur_on = bool(st.get(switch_code, False))
                if toggle:
                    power = not cur_on
                if power is not None:
                    commands.append({"code": switch_code, "value": bool(power)})
                    st[switch_code] = bool(power)

                if white_mode:
                    if "work_mode" in all_codes:
                        commands.append({"code": "work_mode", "value": "white"})
                        st["work_mode"] = "white"
                    if power is None and not cur_on:
                        commands.append({"code": switch_code, "value": True})
                        st[switch_code] = True

                if rgb is not None:
                    r, g, b = [max(0, min(255, int(c))) for c in rgb]
                    h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
                    if power is None and not cur_on:
                        commands.append({"code": switch_code, "value": True})
                        st[switch_code] = True
                    if "work_mode" in all_codes:
                        commands.append({"code": "work_mode", "value": "colour"})
                        st["work_mode"] = "colour"
                    bri_pct = brightness if brightness is not None else max(
                        20, self._serialize_device(target)["brightness"]
                    )
                    if use_v2 or "colour_data_v2" in all_codes or "colour_data" not in all_codes:
                        h_i = int(round(h * 360)) % 360
                        s_i = int(round(s * 1000))
                        v_i = max(10, min(1000, int(round(bri_pct * 10 * max(0.2, v)))))
                        payload = json.dumps({"h": h_i, "s": s_i, "v": v_i})
                        code_name = "colour_data_v2" if "colour_data_v2" in all_codes or use_v2 else "colour_data"
                        commands.append({"code": code_name, "value": payload})
                    else:
                        h_i = int(round(h * 360)) % 360
                        s_i = int(round(s * 255))
                        v_i = max(10, min(255, int(round(bri_pct * 255 / 100))))
                        payload = json.dumps({"h": h_i, "s": s_i, "v": v_i})
                        commands.append({"code": "colour_data", "value": payload})
                elif brightness is not None:
                    pct = max(1, min(100, int(brightness)))
                    if power is None and not cur_on:
                        commands.append({"code": switch_code, "value": True})
                        st[switch_code] = True
                    work_mode = str(st.get("work_mode", "white"))
                    if work_mode == "colour" and ("colour_data_v2" in all_codes or "colour_data" in all_codes):
                        raw_col = st.get("colour_data_v2") or st.get("colour_data") or "{}"
                        try:
                            cobj = json.loads(raw_col) if isinstance(raw_col, str) else dict(raw_col)
                        except Exception:
                            cobj = {"h": 0, "s": 1000, "v": 1000}
                        if use_v2 or "colour_data_v2" in all_codes:
                            cobj["v"] = max(10, min(1000, pct * 10))
                            commands.append({"code": "colour_data_v2", "value": json.dumps(cobj)})
                        else:
                            cobj["v"] = max(10, min(255, round(pct * 255 / 100)))
                            commands.append({"code": "colour_data", "value": json.dumps(cobj)})
                    else:
                        if use_v2 or "bright_value_v2" in all_codes:
                            val = max(10, min(1000, pct * 10))
                            commands.append({"code": "bright_value_v2", "value": val})
                            st["bright_value_v2"] = val
                        else:
                            val = max(25, min(255, round(pct * 255 / 100)))
                            commands.append({"code": "bright_value", "value": val})
                            st["bright_value"] = val

                if not commands:
                    return True, self._serialize_device(target)

                mgr.send_commands(target.id, commands)
                return True, self._serialize_device(target)
        except Exception as exc:
            return False, {"error": f"Erreur Tuya: {exc}"}

    def control_climate(
        self,
        device_id: str | None = None,
        power: bool | None = None,
        temp: int | None = None,
        mode: str | None = None,
    ) -> tuple[bool, dict[str, Any]]:
        try:
            with self._lock:
                mgr = self._ensure_manager()
                if not mgr.device_map:
                    mgr.update_device_cache()
                target = None
                if device_id and device_id in mgr.device_map:
                    target = mgr.device_map[device_id]
                else:
                    for dev in mgr.device_map.values():
                        if self._is_climate(dev):
                            target = dev
                            break
                if target is None:
                    return False, {"error": "Aucune thermopompe Tuya trouvée"}

                st = getattr(target, "status", {}) or {}
                fn = set((getattr(target, "function", {}) or {}).keys())
                all_codes = set(st.keys()) | fn
                sw = "switch" if "switch" in all_codes else "Power" if "Power" in all_codes else "switch_1"
                commands: list[dict[str, Any]] = []
                if power is not None:
                    commands.append({"code": sw, "value": bool(power)})
                    st[sw] = bool(power)
                if temp is not None:
                    t_code = "temp_set" if "temp_set" in all_codes else "TempSet"
                    # Certaines clims Tuya utilisent dixièmes de degré (ex: 210) si > 50
                    cur_t = st.get(t_code)
                    scale = 10 if (isinstance(cur_t, int) and cur_t > 60) else 1
                    commands.append({"code": t_code, "value": int(temp) * scale})
                    st[t_code] = int(temp) * scale
                if mode is not None and "mode" in all_codes:
                    commands.append({"code": "mode", "value": mode})
                    st["mode"] = mode

                if commands:
                    mgr.send_commands(target.id, commands)
                return True, self._serialize_device(target)
        except Exception as exc:
            return False, {"error": f"Erreur thermopompe Tuya: {exc}"}


class GoogleHomeThermostatManager:
    """Contrôle la thermopompe Google Home via Google Assistant (OAuth), Home Assistant, Tuya ou Webhook."""

    GOOGLE_SCOPE = ["https://www.googleapis.com/auth/assistant-sdk-prototype"]

    def __init__(self, data_dir: Path, tuya_mgr: TuyaSmartManager | None = None) -> None:
        self.data_dir = data_dir
        self.tuya_mgr = tuya_mgr
        self.cfg_file = data_dir / "google_home_config.json"
        self.token_file = data_dir / "google_assistant_token.json"
        self._lock = threading.Lock()
        self.config: dict[str, Any] = self._load_config()

    def _load_config(self) -> dict[str, Any]:
        defaults: dict[str, Any] = {
            "backend": "auto",  # auto | assistant | home_assistant | tuya | webhook
            "device_name": "thermopompe",
            "language": "fr-CA",
            "temp": 21,
            "power": True,
            "mode": "heat",
            "ha_url": "",
            "ha_token": "",
            "ha_entity": "",
            "webhook_url": "",
        }
        if self.cfg_file.exists():
            try:
                raw = json.loads(self.cfg_file.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    defaults.update(raw)
            except Exception as exc:
                LOGGER.warning("Erreur lecture config Google Home: %s", exc)
        return defaults

    def save_config(self, updates: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            self.config.update(updates)
            self.cfg_file.parent.mkdir(parents=True, exist_ok=True)
            self.cfg_file.write_text(
                json.dumps(self.config, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            return dict(self.config)

    def has_google_auth(self) -> bool:
        return self.token_file.exists()

    def authorize_google_oauth(self, client_secrets_path: str) -> tuple[bool, str]:
        try:
            from google_auth_oauthlib.flow import InstalledAppFlow  # type: ignore

            flow = InstalledAppFlow.from_client_secrets_file(
                client_secrets_path,
                scopes=self.GOOGLE_SCOPE,
            )
            creds = flow.run_local_server(port=0, open_browser=True)
            self.token_file.parent.mkdir(parents=True, exist_ok=True)
            self.token_file.write_text(creds.to_json(), encoding="utf-8")
            if self.config.get("backend") == "auto":
                self.save_config({"backend": "assistant"})
            return True, "Compte Google connecté avec succès !"
        except Exception as exc:
            return False, f"Échec connexion Google OAuth: {exc}"

    def _effective_backend(self) -> str:
        b = str(self.config.get("backend", "auto"))
        if b != "auto":
            return b
        if self.has_google_auth():
            return "assistant"
        if self.config.get("ha_url") and self.config.get("ha_token") and self.config.get("ha_entity"):
            return "home_assistant"
        if self.tuya_mgr and self.tuya_mgr.is_connected():
            try:
                if self.tuya_mgr.get_climate_devices(refresh=False):
                    return "tuya"
            except Exception:
                pass
        if self.config.get("webhook_url"):
            return "webhook"
        return "unconfigured"

    def get_status(self) -> dict[str, Any]:
        backend = self._effective_backend()
        return {
            "ok": True,
            "configured": backend != "unconfigured",
            "backend": backend,
            "device_name": self.config.get("device_name", "thermopompe"),
            "language": self.config.get("language", "fr-CA"),
            "temp": int(self.config.get("temp", 21)),
            "power": bool(self.config.get("power", True)),
            "mode": str(self.config.get("mode", "heat")),
            "google_auth": self.has_google_auth(),
            "ha_url": self.config.get("ha_url", ""),
            "ha_entity": self.config.get("ha_entity", ""),
        }

    def send_assistant_query(self, text_query: str) -> tuple[bool, str]:
        if not self.token_file.exists():
            return False, "Google Assistant non connecté (ajoutez credentials.json dans l'app PC)."
        try:
            import google.oauth2.credentials  # type: ignore
            from google.auth.transport.requests import Request  # type: ignore
            from gassist_text import TextAssistant  # type: ignore

            creds = google.oauth2.credentials.Credentials.from_authorized_user_file(
                str(self.token_file),
                scopes=self.GOOGLE_SCOPE,
            )
            if creds.expired and creds.refresh_token:
                creds.refresh(Request())
                self.token_file.write_text(creds.to_json(), encoding="utf-8")

            lang = str(self.config.get("language", "fr-CA"))
            with TextAssistant(creds, language_code=lang) as assistant:
                resp_text, _html, _audio = assistant.assist(text_query=text_query)
            msg = resp_text.strip() if resp_text else f"Commande envoyée : {text_query}"
            return True, msg
        except Exception as exc:
            return False, f"Erreur Google Assistant: {exc}"

    def control(
        self,
        power: bool | None = None,
        temp: int | None = None,
        temp_delta: int | None = None,
        mode: str | None = None,
        raw_query: str | None = None,
    ) -> tuple[bool, dict[str, Any]]:
        if raw_query:
            ok, msg = self.send_assistant_query(raw_query)
            st = self.get_status()
            st["ok"] = ok
            st["message"] = msg
            return ok, st

        cur_temp = int(self.config.get("temp", 21))
        if temp_delta is not None:
            temp = max(16, min(30, cur_temp + int(temp_delta)))
        elif temp is not None:
            temp = max(16, min(30, int(temp)))

        backend = self._effective_backend()
        name = str(self.config.get("device_name", "thermopompe")).strip() or "thermopompe"

        if backend == "unconfigured":
            return False, {
                "ok": False,
                "error": "Thermopompe non configurée : cliquez sur 'Google Home / Thermopompe' dans l'app Windows.",
            }

        updates: dict[str, Any] = {}
        if power is not None:
            updates["power"] = bool(power)
        if temp is not None:
            updates["temp"] = int(temp)
        if mode is not None:
            updates["mode"] = str(mode)

        if backend == "tuya" and self.tuya_mgr:
            ok, res = self.tuya_mgr.control_climate(power=power, temp=temp, mode=mode)
            if not ok:
                return False, res
            self.save_config(updates)
            st = self.get_status()
            st["message"] = f"Thermopompe Tuya mise à jour"
            return True, st

        if backend == "home_assistant":
            import requests  # type: ignore

            ha_url = str(self.config.get("ha_url", "")).rstrip("/")
            ha_tok = str(self.config.get("ha_token", ""))
            ent = str(self.config.get("ha_entity", ""))
            headers = {"Authorization": f"Bearer {ha_tok}", "Content-Type": "application/json"}
            try:
                if power is True:
                    requests.post(f"{ha_url}/api/services/climate/turn_on", headers=headers, json={"entity_id": ent}, timeout=8).raise_for_status()
                elif power is False:
                    requests.post(f"{ha_url}/api/services/climate/turn_off", headers=headers, json={"entity_id": ent}, timeout=8).raise_for_status()
                if temp is not None:
                    requests.post(f"{ha_url}/api/services/climate/set_temperature", headers=headers, json={"entity_id": ent, "temperature": temp}, timeout=8).raise_for_status()
                if mode is not None:
                    requests.post(f"{ha_url}/api/services/climate/set_hvac_mode", headers=headers, json={"entity_id": ent, "hvac_mode": mode}, timeout=8).raise_for_status()
                self.save_config(updates)
                st = self.get_status()
                st["message"] = f"Home Assistant mis à jour ({ent})"
                return True, st
            except Exception as exc:
                return False, {"ok": False, "error": f"Erreur Home Assistant: {exc}"}

        if backend == "webhook":
            import requests  # type: ignore

            url = str(self.config.get("webhook_url", ""))
            try:
                final_url = url.format(
                    power="on" if (power if power is not None else self.config.get("power")) else "off",
                    temp=temp if temp is not None else cur_temp,
                    mode=mode or self.config.get("mode", "heat"),
                )
                requests.post(final_url, json={"power": power, "temp": temp, "mode": mode}, timeout=8).raise_for_status()
                self.save_config(updates)
                st = self.get_status()
                st["message"] = "Webhook thermopompe envoyé"
                return True, st
            except Exception as exc:
                return False, {"ok": False, "error": f"Erreur Webhook: {exc}"}

        # Backend Google Assistant
        lang = str(self.config.get("language", "fr-CA")).lower()
        is_en = lang.startswith("en")
        queries: list[str] = []
        if power is True:
            queries.append(f"Turn on {name}" if is_en else f"Allume {name}")
        elif power is False:
            queries.append(f"Turn off {name}" if is_en else f"Éteins {name}")
        if mode is not None:
            mode_fr = {"heat": "chauffage", "cool": "climatisation", "auto": "automatique"}.get(mode, mode)
            queries.append(f"Set {name} to {mode} mode" if is_en else f"Mets {name} en mode {mode_fr}")
        if temp is not None:
            queries.append(f"Set {name} to {temp} degrees" if is_en else f"Mets {name} à {temp} degrés")

        last_msg = "OK"
        for q in queries:
            ok, msg = self.send_assistant_query(q)
            if not ok:
                return False, {"ok": False, "error": msg}
            last_msg = msg
        self.save_config(updates)
        st = self.get_status()
        st["message"] = last_msg
        return True, st


CLOUDFLARED_WIN_URL = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"


class RemoteTunnelManager:
    """Gère un tunnel HTTPS Cloudflare Quick Tunnel (2 Wi-Fi différents sans config routeur)."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self._proc: Any = None
        self.public_url: str = ""
        self._lock = threading.Lock()

    def find_binary(self) -> Path | None:
        found = shutil.which("cloudflared")
        if found:
            return Path(found)
        local_bin = self.data_dir / "cloudflared.exe"
        if local_bin.exists() and local_bin.stat().st_size > 1_000_000:
            return local_bin
        return None

    def ensure_binary(self, on_status: Any = None) -> Path:
        existing = self.find_binary()
        if existing is not None:
            return existing
        target = self.data_dir / "cloudflared.exe"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        if on_status:
            on_status("Téléchargement de cloudflared (~35 Mo)...")
        tmp = target.with_suffix(".tmp")
        urllib.request.urlretrieve(CLOUDFLARED_WIN_URL, str(tmp))
        tmp.replace(target)
        return target

    def is_running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def start(self, port: int, on_url: Any = None, on_log: Any = None) -> None:
        import re
        import subprocess

        with self._lock:
            if self.is_running():
                return
            exe = self.ensure_binary(on_status=on_log)
            self.public_url = ""
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            self._proc = subprocess.Popen(
                [str(exe), "tunnel", "--url", f"http://127.0.0.1:{port}", "--no-autoupdate"],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="ignore",
                creationflags=creationflags,
            )

        def _reader() -> None:
            pat = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
            proc = self._proc
            if not proc or not proc.stdout:
                return
            for line in proc.stdout:
                m = pat.search(line)
                if m and not self.public_url:
                    self.public_url = m.group(0)
                    if on_url:
                        on_url(self.public_url)
                    if on_log:
                        on_log(f"Tunnel 2 Wi-Fi actif : {self.public_url}")

        threading.Thread(target=_reader, daemon=True).start()

    def stop(self) -> None:
        with self._lock:
            if self._proc is not None and self._proc.poll() is None:
                try:
                    self._proc.terminate()
                    self._proc.wait(timeout=3)
                except Exception:
                    try:
                        self._proc.kill()
                    except Exception:
                        pass
            self._proc = None
            self.public_url = ""
