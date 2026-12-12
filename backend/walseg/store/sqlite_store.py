"""连接管理与迁移。"""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from walseg.store.schema import SCHEMA_SQL

#: 旧库（walseg-08 之前创建）需要补齐的列：表 -> [(列名, 列声明)]。
_COLUMN_MIGRATIONS: dict[str, list[tuple[str, str]]] = {
    "segment_files": [
        ("batch_key", "TEXT NOT NULL DEFAULT ''"),
        ("accepted_page_count", "INTEGER NOT NULL DEFAULT 0"),
        ("rejected_page_count", "INTEGER NOT NULL DEFAULT 0"),
        ("hole_page_count", "INTEGER NOT NULL DEFAULT 0"),
        ("policy", "TEXT NOT NULL DEFAULT ''"),
        ("content_fingerprint", "TEXT NOT NULL DEFAULT ''"),
    ],
    "ingest_jobs": [
        ("hole_pages", "INTEGER NOT NULL DEFAULT 0"),
        ("policy", "TEXT NOT NULL DEFAULT ''"),
    ],
}


class SqliteStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        # 同进程内按段卷串行化“判定-落账”，是 walseg-08 防并发双升的
        # 第一道闸；跨进程则由表上的 UNIQUE 约束兜底。
        self._volume_locks_guard = threading.Lock()
        self._volume_locks: dict[int, threading.RLock] = {}
        self._init_db()

    def lock_for(self, volume_id: int) -> threading.RLock:
        """返回某一段卷专用的可重入写锁。"""
        with self._volume_locks_guard:
            lock = self._volume_locks.get(volume_id)
            if lock is None:
                lock = threading.RLock()
                self._volume_locks[volume_id] = lock
            return lock

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, check_same_thread=False, timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=8000")
        # WAL 下 NORMAL 在该实验台足够稳，且显著降低风暴下的逐语句 fsync 开销。
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA temp_store=MEMORY")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA_SQL)
            self._migrate_columns(conn)
            conn.commit()

    def _migrate_columns(self, conn: sqlite3.Connection) -> None:
        for table, columns in _COLUMN_MIGRATIONS.items():
            existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
            if not existing:
                continue  # 新库已由 SCHEMA_SQL 建齐
            for name, declaration in columns:
                if name not in existing:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {declaration}")
        # 旧库补建分批唯一索引（新库的 SCHEMA_SQL 已含）。
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS ux_segment_files_batch "
            "ON segment_files(volume_id, batch_key) WHERE batch_key <> ''"
        )

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        conn = self._connect()
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def execute(self, sql: str, params: tuple = ()) -> None:
        with self.connection() as conn:
            conn.execute(sql, params)

    def fetchone(self, sql: str, params: tuple = ()) -> sqlite3.Row | None:
        with self.connection() as conn:
            cur = conn.execute(sql, params)
            return cur.fetchone()

    def fetchall(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        with self.connection() as conn:
            cur = conn.execute(sql, params)
            return list(cur.fetchall())
