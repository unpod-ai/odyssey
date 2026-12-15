"""Product read keys: the `read_keys` table in the shared index file.

Single writer: only the `odyssey api read-key` CLI writes this table (the
per-table single-writer rule the index already follows -- `products` is the
collector's, the index tables are the indexer's). The API itself only looks a
key up.

A key is stored as its sha256 (`odyssey_store.auth.hash_api_key`, the same
function the collector uses for ingest keys), so the database never holds one
that could be replayed. The plaintext exists once, in `create`'s return value.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional

from odyssey_store.auth import hash_api_key
from odyssey_store.db import connect

__all__ = [
    "ReadKey",
    "CreatedReadKey",
    "create",
    "list_keys",
    "revoke",
    "lookup",
    "any_active",
]

# Distinguishable at a glance from an ingest key or the admin key, so one
# pasted into the wrong place is easy to spot in a log or a config file.
_PREFIX = "odr_"


@dataclass(frozen=True)
class ReadKey:
    id: int
    product_slug: str
    name: str
    revoked: bool
    created_at: str


@dataclass(frozen=True)
class CreatedReadKey:
    key: ReadKey
    plaintext: str


def create(db_uri: str, product_slug: str, name: str) -> CreatedReadKey:
    plaintext = _PREFIX + secrets.token_urlsafe(32)
    created_at = datetime.now(timezone.utc).isoformat()
    conn = connect(db_uri)
    try:
        cur = conn.execute(
            "INSERT INTO read_keys (product_slug, name, key_hash, revoked, created_at) "
            "VALUES (?, ?, ?, 0, ?)",
            (product_slug, name, hash_api_key(plaintext), created_at),
        )
        conn.commit()
        key_id = int(cur.lastrowid or 0)
    finally:
        conn.close()
    return CreatedReadKey(
        key=ReadKey(key_id, product_slug, name, False, created_at),
        plaintext=plaintext,
    )


def list_keys(db_uri: str, product_slug: Optional[str] = None) -> List[ReadKey]:
    sql = "SELECT id, product_slug, name, revoked, created_at FROM read_keys"
    params: tuple = ()
    if product_slug is not None:
        sql += " WHERE product_slug = ?"
        params = (product_slug,)
    sql += " ORDER BY product_slug, id"
    conn = connect(db_uri)
    try:
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()
    return [
        ReadKey(
            r["id"], r["product_slug"], r["name"], bool(r["revoked"]), r["created_at"]
        )
        for r in rows
    ]


def revoke(db_uri: str, key_id: int) -> bool:
    conn = connect(db_uri)
    try:
        cur = conn.execute(
            "UPDATE read_keys SET revoked = 1 WHERE id = ? AND revoked = 0", (key_id,)
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def lookup(db_uri: str, plaintext: str) -> Optional[ReadKey]:
    """The active key whose hash matches, or None."""
    conn = connect(db_uri)
    try:
        row = conn.execute(
            "SELECT id, product_slug, name, revoked, created_at FROM read_keys "
            "WHERE key_hash = ? AND revoked = 0",
            (hash_api_key(plaintext),),
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        return None
    return ReadKey(
        row["id"], row["product_slug"], row["name"], False, row["created_at"]
    )


def any_active(db_uri: str) -> bool:
    conn = connect(db_uri)
    try:
        row = conn.execute(
            "SELECT 1 FROM read_keys WHERE revoked = 0 LIMIT 1"
        ).fetchone()
    finally:
        conn.close()
    return row is not None
