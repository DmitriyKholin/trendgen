"""
Шифрование чувствительных токенов (Instagram/Meta access_token).
Fernet (AES-128-CBC + HMAC) — симметричное, обратимое.
Ключ: TOKEN_ENCRYPTION_KEY в .env (url-safe base64, 32 bytes).
"""
from __future__ import annotations

import os

from cryptography.fernet import Fernet, InvalidToken
from dotenv import load_dotenv

load_dotenv()

_fernet: Fernet | None = None


def _get_fernet() -> Fernet:
    global _fernet
    if _fernet is not None:
        return _fernet

    key = os.getenv("TOKEN_ENCRYPTION_KEY", "").strip()
    if not key:
        raise RuntimeError(
            "TOKEN_ENCRYPTION_KEY не задан. "
            "Сгенерируй: python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\""
        )
    try:
        _fernet = Fernet(key.encode() if isinstance(key, str) else key)
    except Exception as e:
        raise RuntimeError(
            f"TOKEN_ENCRYPTION_KEY невалиден (нужен Fernet key): {e}"
        ) from e
    return _fernet


def encrypt_token(plain: str) -> str:
    if not plain:
        raise ValueError("Пустой token для шифрования")
    return _get_fernet().encrypt(plain.encode("utf-8")).decode("utf-8")


def decrypt_token(encrypted: str) -> str:
    if not encrypted:
        raise ValueError("Пустой encrypted token")
    try:
        return _get_fernet().decrypt(encrypted.encode("utf-8")).decode("utf-8")
    except InvalidToken as e:
        raise ValueError(
            "Не удалось расшифровать token (неверный TOKEN_ENCRYPTION_KEY или повреждённые данные)"
        ) from e