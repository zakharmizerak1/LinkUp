"""Хешування паролів (SEC-008): Argon2id для нових хешів, сумісність зі старими PBKDF2.

Параметри за замовчуванням — мінімальна конфігурація OWASP Password Storage Cheat Sheet для Argon2id:
19 MiB пам'яті, 2 ітерації, 1 потік (≈40 мс на сучасному процесорі). Значення налаштовуються змінними
`LINKUP_ARGON2_MEMORY_KIB`, `LINKUP_ARGON2_TIME_COST`, `LINKUP_ARGON2_PARALLELISM`.

Ресурси. Кожне обчислення тримає `memory_cost` KiB, а синхронні маршрути FastAPI виконуються в пулі
потоків (до 40). Семафор `LINKUP_HASH_CONCURRENCY` (за замовчуванням 4) обмежує одночасні обчислення,
тож пікова пам'ять на процес ≈ 4 × 19 MiB, а хвиля входів чекає в черзі замість вичерпання пам'яті.

Сумісність. Хеші `pbkdf2_sha256$<ітерації>$…` і найперші хеші без префікса (180 000 ітерацій)
перевіряються як раніше; після успішного входу `needs_rehash()` повертає True і пароль перехешовується.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import threading

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError


def _positive(name: str, default: int) -> int:
    value = int(os.getenv(name, default))
    if value <= 0:
        raise RuntimeError(f"{name} must be positive")
    return value


MEMORY_KIB = _positive("LINKUP_ARGON2_MEMORY_KIB", 19 * 1024)
TIME_COST = _positive("LINKUP_ARGON2_TIME_COST", 2)
PARALLELISM = _positive("LINKUP_ARGON2_PARALLELISM", 1)
if MEMORY_KIB < 8 * PARALLELISM:
    raise RuntimeError("LINKUP_ARGON2_MEMORY_KIB must be at least 8 × parallelism")

_hasher = PasswordHasher(time_cost=TIME_COST, memory_cost=MEMORY_KIB, parallelism=PARALLELISM,
                         hash_len=32, salt_len=16, type=Type.ID)
_slots = threading.BoundedSemaphore(_positive("LINKUP_HASH_CONCURRENCY", 4))


def hash_password(password: str) -> str:
    with _slots:
        return _hasher.hash(password)


def _verify_pbkdf2(password: str, stored: str) -> bool:
    if stored.startswith("pbkdf2_sha256$"):
        _, rounds, encoded = stored.split("$", 2)
        iterations = int(rounds)
    else:  # hashes issued by the first local build
        encoded, iterations = stored, 180_000
    raw = base64.urlsafe_b64decode(encoded.encode())
    salt, expected = raw[:16], raw[16:]
    with _slots:
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    return hmac.compare_digest(expected, actual)


def verify_password(password: str, stored: str) -> bool:
    try:
        if stored.startswith("$argon2"):
            with _slots:
                return _hasher.verify(stored, password)
        return _verify_pbkdf2(password, stored)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False
    except Exception:  # malformed legacy value: never authenticate, never crash the login
        return False


def needs_rehash(stored: str) -> bool:
    """True for every legacy PBKDF2 hash and for Argon2 hashes with outdated parameters."""
    if not stored.startswith("$argon2id$"):
        return True
    try:
        return _hasher.check_needs_rehash(stored)
    except InvalidHashError:
        return True


# Невідомий email перевіряється проти справжнього Argon2id-хеша з тими самими параметрами, тож час
# відповіді не розкриває існування акаунта (SEC-006).
DUMMY_HASH = hash_password(secrets.token_urlsafe(24))
