from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
import secrets

USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,32}$")
PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 128
PBKDF2_ITERATIONS = 600_000
SESSION_TTL_SECONDS = 7 * 24 * 60 * 60


def validate_username(username: object) -> str:
    if not isinstance(username, str):
        raise ValueError("用户名格式有误")
    value = username.strip()
    if not USERNAME_RE.fullmatch(value):
        raise ValueError("用户名需为 3–32 位，仅限字母、数字、点、下划线和短横线")
    return value


def validate_password(password: object) -> str:
    if not isinstance(password, str):
        raise ValueError("密码格式有误")
    if not PASSWORD_MIN_LENGTH <= len(password) <= PASSWORD_MAX_LENGTH:
        raise ValueError("密码长度需为 8–128 位")
    if password != password.strip():
        raise ValueError("密码首尾请勿包含空格")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise ValueError("密码强度不足，需同时包含字母和数字")
    return password


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS
    )
    return "pbkdf2_sha256${}${}${}".format(
        PBKDF2_ITERATIONS,
        base64.b64encode(salt).decode("ascii"),
        base64.b64encode(digest).decode("ascii"),
    )


def verify_password(password: object, encoded: str) -> bool:
    if not isinstance(password, str) or not isinstance(encoded, str):
        return False
    try:
        algorithm, iterations_raw, salt_raw, digest_raw = encoded.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        iterations = int(iterations_raw)
        salt = base64.b64decode(salt_raw, validate=True)
        expected = base64.b64decode(digest_raw, validate=True)
    except (ValueError, TypeError):
        return False
    candidate = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, iterations
    )
    return hmac.compare_digest(candidate, expected)


def new_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# Used to keep response timing similar when the submitted username does not exist.
DUMMY_PASSWORD_HASH = hash_password("strmbank-timing-equalizer")
