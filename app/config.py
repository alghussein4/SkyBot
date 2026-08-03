"""Per-user SkyBot settings (API key), stored outside the install folder.

The installed app lives in Program Files, which is read-only for non-admin
users and shared between Windows accounts. So the key goes in the user's own
profile instead:  %APPDATA%\\SkyBot\\config.json

Resolution order for the key:
  1. %APPDATA%\\SkyBot\\config.json   (what the in-app box writes)
  2. .env next to the project         (developer convenience)
  3. process environment variables
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

import httpx
from dotenv import dotenv_values

PROJECT_ROOT = Path(__file__).resolve().parent.parent

CONFIG_DIR = Path(os.environ.get("APPDATA") or Path.home()) / "SkyBot"
CONFIG_FILE = CONFIG_DIR / "config.json"

# Key prefix -> (provider, default model, friendly name)
PROVIDERS = {
    "AIza": ("gemini", "gemini-2.5-flash", "Google Gemini"),
    "sk-ant-": ("anthropic", "claude-opus-4-8", "Anthropic Claude"),
    "gsk_": ("groq", "llama-3.3-70b-versatile", "Groq"),
}


def provider_for_key(key: str) -> tuple[str, str, str] | None:
    for prefix, info in PROVIDERS.items():
        if key.startswith(prefix):
            return info
    return None


# ------------------------------------------------------------------ storage

AUDIT_LOG = CONFIG_DIR / "key-events.log"


def _audit(event: str) -> None:
    """Record key add/remove/read-failure. Without this a vanished key is
    indistinguishable from one that was never set, and there is no trail."""
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        with open(AUDIT_LOG, "a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  {event}\n")
    except Exception:
        pass


def load_config() -> dict:
    if not CONFIG_FILE.exists():
        return {}
    try:
        return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except Exception as exc:
        # Previously this returned {} silently, so a corrupt or locked file
        # looked exactly like "no key configured".
        _audit(f"READ FAILED ({exc.__class__.__name__}: {exc}) — "
               f"treating as no key")
        return {}


def save_config(data: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


def clear_key() -> None:
    had = bool(load_config().get("api_key"))
    cfg = load_config()
    cfg.pop("api_key", None)
    cfg.pop("provider", None)
    cfg.pop("model", None)
    save_config(cfg)
    _audit(f"KEY CLEARED (a key {'was' if had else 'was not'} present)")


def set_key(key: str, model: str = "") -> dict:
    info = provider_for_key(key)
    provider, default_model = (info[0], info[1]) if info else ("gemini", "gemini-2.5-flash")
    cfg = load_config()
    cfg.update({"api_key": key.strip(), "provider": provider,
                "model": model.strip() or default_model})
    save_config(cfg)
    _audit(f"KEY SAVED (provider={provider}, ...{key.strip()[-4:]})")
    return cfg


def get_key() -> tuple[str, str, str, str]:
    """(key, provider, model, source). Empty key -> extractive mode."""
    cfg = load_config()
    if cfg.get("api_key"):
        return (cfg["api_key"], cfg.get("provider", "gemini"),
                cfg.get("model", "gemini-2.5-flash"), "settings")

    env_file = dotenv_values(PROJECT_ROOT / ".env")
    for source, values in (("`.env` file", env_file), ("environment", os.environ)):
        for var in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "GROQ_API_KEY"):
            key = (values.get(var) or "").strip()
            if key:
                info = provider_for_key(key)
                provider, model = (info[0], info[1]) if info else ("gemini", "gemini-2.5-flash")
                override = (values.get("SKYBOT_MODEL") or "").strip()
                return key, provider, override or model, source
    return "", "", "", "none"


def masked(key: str) -> str:
    if len(key) < 12:
        return "•" * len(key)
    return f"{key[:6]}{'•' * 10}{key[-4:]}"


# ------------------------------------------------------------------ validation

def validate_key(key: str) -> tuple[bool, str]:
    """Check the key against the provider before saving it, so the user gets a
    clear answer now instead of a confusing failure on their first question."""
    key = key.strip()
    if len(key) < 20:
        return False, "That doesn't look like an API key — it's too short."
    info = provider_for_key(key)
    if not info:
        return False, ("Unrecognized key format. Expected a Google Gemini key "
                       "(starts with AIza), Anthropic (sk-ant-), or Groq (gsk_).")
    provider, _, friendly = info
    try:
        if provider == "gemini":
            r = httpx.get("https://generativelanguage.googleapis.com/v1beta/models",
                          params={"key": key}, timeout=15)
        elif provider == "anthropic":
            r = httpx.get("https://api.anthropic.com/v1/models", timeout=15,
                          headers={"x-api-key": key, "anthropic-version": "2023-06-01"})
        else:
            r = httpx.get("https://api.groq.com/openai/v1/models", timeout=15,
                          headers={"Authorization": f"Bearer {key}"})
    except Exception as exc:
        return False, f"Could not reach {friendly} to check the key ({exc.__class__.__name__}). Check your internet connection."

    if r.status_code == 200:
        return True, f"{friendly} key verified."
    if r.status_code in (400, 401, 403):
        return False, (f"{friendly} rejected this key. Copy it again from the provider "
                       f"— make sure there are no missing characters or extra spaces.")
    if r.status_code == 429:
        return False, f"{friendly} says this key is rate-limited right now. Try again shortly."
    return False, f"{friendly} returned HTTP {r.status_code} while checking the key."
