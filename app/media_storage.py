"""Сховище файлів фотографій (FR-014) поза Git і поза каталогом статики.

`LocalStorage` зберігає байти у `LINKUP_MEDIA_DIR` (локально `./media`, у Docker — іменований том `/data/media`).
Ключ генерує лише сервер (`secrets.token_hex(16)`), а шлях будується з перевіреного ключа й фіксованого
варіанта. Ім'я файлу від користувача ніде не використовується, тож path traversal неможливий.

Зовнішнє сховище (S3-сумісне тощо) підключається новим класом з тими самими трьома методами
`save`, `read`, `delete`; решта коду працює лише через `storage`.
"""
from __future__ import annotations

import logging
import os
import re
import secrets
import tempfile
from pathlib import Path

log = logging.getLogger("linkup.media")

KEY = re.compile(r"^[0-9a-f]{32}$")
VARIANTS = ("full", "thumb")


def new_key() -> str:
    return secrets.token_hex(16)


class LocalStorage:
    def __init__(self, root: Path):
        self.root = root.resolve()

    def _path(self, key: str, variant: str) -> Path:
        if not KEY.fullmatch(key) or variant not in VARIANTS:
            raise ValueError("invalid media key")
        path = (self.root / key[:2] / f"{key}-{variant}.webp").resolve()
        if self.root not in path.parents:  # захист у глибину: ключ уже перевірено регулярним виразом
            raise ValueError("invalid media path")
        return path

    def save(self, key: str, variant: str, data: bytes) -> None:
        path = self._path(key, variant)
        path.parent.mkdir(parents=True, exist_ok=True)
        # Запис у тимчасовий файл і атомарна заміна: читач ніколи не побачить половину зображення.
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".upload-")
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
            os.replace(tmp, path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    def read(self, key: str, variant: str) -> bytes | None:
        try:
            return self._path(key, variant).read_bytes()
        except (FileNotFoundError, ValueError):
            return None

    def delete(self, key: str) -> None:
        for variant in VARIANTS:
            try:
                self._path(key, variant).unlink(missing_ok=True)
            except (OSError, ValueError) as error:  # файл-сирота не ламає запит
                log.error("Media delete failed: %s", type(error).__name__)


storage = LocalStorage(Path(os.getenv("LINKUP_MEDIA_DIR", "media")))
