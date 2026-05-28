"""BCrypt (contraseñas) y AES-256-GCM (datos personales reversibles)."""

from __future__ import annotations

import base64
import os

import bcrypt
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def _aes_key_bytes() -> bytes:
    raw = os.getenv("SIMPE_AES_KEY", "").strip()
    if not raw:
        raise ValueError("Falta SIMPE_AES_KEY en el archivo .env")
    key = base64.urlsafe_b64decode(raw.encode("ascii"))
    if len(key) != 32:
        raise ValueError("SIMPE_AES_KEY debe decodificar a exactamente 32 bytes")
    return key


def encrypt_text(plain: str) -> str:
    if plain is None:
        return ""
    text = str(plain)
    if not text:
        return ""
    nonce = os.urandom(12)
    ciphertext = AESGCM(_aes_key_bytes()).encrypt(nonce, text.encode("utf-8"), None)
    return base64.b64encode(nonce + ciphertext).decode("ascii")


def decrypt_text(token: str) -> str:
    if not token:
        return ""
    blob = base64.b64decode(token.encode("ascii"))
    nonce, ciphertext = blob[:12], blob[12:]
    return AESGCM(_aes_key_bytes()).decrypt(nonce, ciphertext, None).decode("utf-8")


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("ascii")


def verify_password(plain: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False
