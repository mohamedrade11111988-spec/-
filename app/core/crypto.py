"""Encryption at rest for exchange credentials (Fernet: AES-128-CBC + HMAC)."""
from cryptography.fernet import Fernet


def encrypt(plain: str, key: str) -> str:
    return Fernet(key).encrypt(plain.encode()).decode()


def decrypt(token: str, key: str) -> str:
    return Fernet(key).decrypt(token.encode()).decode()


def mask(value: str) -> str:
    return "****" + value[-4:] if len(value) > 8 else "****"
