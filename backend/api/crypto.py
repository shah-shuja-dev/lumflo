"""Encrypt, decrypt and mask RTSP source URLs (plan.md risk 9).

RTSP urls carry credentials (rtsp://user:pass@host). We store them encrypted,
never log them, and mask the userinfo wherever they surface in the API. File
paths and other plain refs pass through unchanged (only values we encrypt get
the "enc:" prefix, so decrypt is idempotent on plaintext).
"""
from __future__ import annotations

import base64
import hashlib
import re

from cryptography.fernet import Fernet
from django.conf import settings

_PREFIX = "enc:"
_ephemeral = None


def _fernet() -> Fernet:
    global _ephemeral
    key = settings.RTSP_KEY
    if key:
        return Fernet(base64.urlsafe_b64encode(
            hashlib.sha256(key.encode()).digest()))
    if _ephemeral is None:           # dev fallback: survives the process only
        _ephemeral = Fernet(Fernet.generate_key())
    return _ephemeral


def encrypt_url(plain: str) -> str:
    if not plain or plain.startswith(_PREFIX):
        return plain
    return _PREFIX + _fernet().encrypt(plain.encode()).decode()


def decrypt_url(stored: str) -> str:
    if not stored or not stored.startswith(_PREFIX):
        return stored
    return _fernet().decrypt(stored[len(_PREFIX):].encode()).decode()


def mask_url(url: str) -> str:
    """Hide the password in rtsp://user:pass@host -> rtsp://user:***@host."""
    return re.sub(r"(://[^:/@]+):([^@]+)@", r"\1:***@", url or "")
