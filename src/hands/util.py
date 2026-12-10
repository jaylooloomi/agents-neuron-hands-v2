"""共用小工具：時間、ID、JSON、雜湊與文字正規化。"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_EPOCH = 1735689600  # 2025-01-01T00:00:00Z


def utcnow_iso() -> str:
    """UTC 時間，ISO 8601 毫秒精度並以 Z 結尾，例如 2026-12-10T03:04:05.123Z。"""
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _b32(value: int, length: int) -> str:
    chars = []
    for _ in range(length):
        chars.append(_CROCKFORD[value & 31])
        value >>= 5
    return "".join(reversed(chars))


def new_id(prefix: str) -> str:
    """產生依建立秒數排序的短 ID：前綴＋7 碼時間＋5 碼亂數（Crockford base32）。"""
    seconds = max(0, int(time.time()) - _EPOCH)
    return prefix + _b32(seconds, 7) + _b32(secrets.randbits(25), 5)


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: os.PathLike | str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def normalize_newlines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def fold(text: str) -> str:
    """搜尋比對用的正規化：NFKC（全形轉半形等）＋ casefold。"""
    return unicodedata.normalize("NFKC", text).casefold()


def atomic_write_text(path: Path, text: str) -> None:
    """先寫入同目錄暫存檔再取代，避免讀到寫一半的檔案。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}.tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)


def atomic_write_json(path: Path, value: Any) -> None:
    atomic_write_text(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def read_json(path: Path) -> Any:
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)
