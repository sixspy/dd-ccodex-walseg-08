"""仓储读写。"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any

from walseg.store.sqlite_store import SqliteStore


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class OperatorRepo:
    def __init__(self, store: SqliteStore) -> None:
        self.store = store

    def by_login(self, login: str):
        return self.store.fetchone("SELECT * FROM operators WHERE login = ?", (login,))

    def insert(self, login: str, display_name: str, password_hash: str, role: str = "loader") -> int:
        self.store.execute(
            "INSERT INTO operators(login, display_name, password_hash, role, created_at) VALUES (?,?,?,?,?)",
            (login, display_name, password_hash, role, utc_now()),
        )
        row = self.store.fetchone("SELECT id FROM operators WHERE login = ?", (login,))
        return int(row["id"]) if row else 0


class SessionRepo:
    def __init__(self, store: SqliteStore) -> None:
        self.store = store

    def save(self, token: str, operator_id: int, expires_at: str) -> None:
        self.store.execute(
            "INSERT OR REPLACE INTO sessions(token, operator_id, expires_at) VALUES (?,?,?)",
            (token, operator_id, expires_at),
        )

    def get(self, token: str):
        return self.store.fetchone("SELECT * FROM sessions WHERE token = ?", (token,))


class VolumeRepo:
    def __init__(self, store: SqliteStore) -> None:
        self.store = store

    def list_volumes(self) -> list[dict[str, Any]]:
        rows = self.store.fetchall("SELECT * FROM segment_volumes ORDER BY vol_key")
        return [dict(row) for row in rows]

    def by_key(self, vol_key: str):
        return self.store.fetchone("SELECT * FROM segment_volumes WHERE vol_key = ?", (vol_key,))

    def bump_used_pages(self, volume_id: int, delta: int) -> None:
        self.store.execute(
            "UPDATE segment_volumes SET used_pages = used_pages + ? WHERE id = ?",
            (delta, volume_id),
        )


class SegmentRepo:
    def __init__(self, store: SqliteStore) -> None:
        self.store = store

    def list_for_volume(self, volume_id: int) -> list[dict[str, Any]]:
        rows = self.store.fetchall(
            "SELECT * FROM segment_files WHERE volume_id = ? ORDER BY seg_no, id",
            (volume_id,),
        )
        return [dict(row) for row in rows]

    def next_seg_no(self, volume_id: int) -> int:
        row = self.store.fetchone(
            "SELECT COALESCE(MAX(seg_no), 0) + 1 AS next_no FROM segment_files WHERE volume_id = ?",
            (volume_id,),
        )
        return int(row["next_no"]) if row else 1

    def upsert_segment(
        self,
        volume_id: int,
        seg_no: int,
        epoch: int,
        path_label: str,
        byte_size: int,
        page_count: int,
        formal_status: str,
    ) -> None:
        self.store.execute(
            """
            INSERT INTO segment_files(volume_id, seg_no, epoch, path_label, byte_size, page_count, formal_status)
            VALUES (?,?,?,?,?,?,?)
            ON CONFLICT(volume_id, seg_no) DO UPDATE SET
                epoch=excluded.epoch,
                path_label=excluded.path_label,
                byte_size=excluded.byte_size,
                page_count=excluded.page_count,
                formal_status=excluded.formal_status
            """,
            (volume_id, seg_no, epoch, path_label, byte_size, page_count, formal_status),
        )

    def insert_batch_segment(
        self,
        volume_id: int,
        seg_no: int,
        epoch: int,
        path_label: str,
        byte_size: int,
        accepted_pages: int,
        rejected_pages: int,
        hole_pages: int,
        formal_status: str,
        batch_key: str,
        policy: str,
        content_fingerprint: str = "",
    ) -> int:
        """walseg-08 乙口径：每个投喂批次一行正式段账。

        ``page_count`` 与 ``accepted_page_count`` 都只计密实合规页；
        带洞页计入 ``hole_page_count`` 备忘但绝不进入正式页数。
        """
        self.store.execute(
            """
            INSERT INTO segment_files(
                volume_id, seg_no, epoch, path_label, byte_size, page_count, formal_status,
                batch_key, accepted_page_count, rejected_page_count, hole_page_count,
                policy, content_fingerprint
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                volume_id,
                seg_no,
                epoch,
                path_label,
                byte_size,
                accepted_pages,
                formal_status,
                batch_key,
                accepted_pages,
                rejected_pages,
                hole_pages,
                policy,
                content_fingerprint,
            ),
        )
        row = self.store.fetchone(
            "SELECT id FROM segment_files WHERE volume_id = ? AND batch_key = ?",
            (volume_id, batch_key),
        )
        return int(row["id"]) if row else 0


class IngestRepo:
    def __init__(self, store: SqliteStore) -> None:
        self.store = store

    def create_job(self, job_key: str, operator_id: int, volume_id: int, source_name: str) -> int:
        self.store.execute(
            """
            INSERT INTO ingest_jobs(job_key, operator_id, volume_id, source_name, state, created_at)
            VALUES (?,?,?,?,'running',?)
            """,
            (job_key, operator_id, volume_id, source_name, utc_now()),
        )
        row = self.store.fetchone("SELECT id FROM ingest_jobs WHERE job_key = ?", (job_key,))
        return int(row["id"]) if row else 0

    def finish_job(
        self,
        job_id: int,
        state: str,
        good: int,
        bad: int,
        hole_pages: int = 0,
        policy: str = "",
    ) -> None:
        self.store.execute(
            """
            UPDATE ingest_jobs
            SET state = ?, good_pages = ?, bad_pages = ?, hole_pages = ?, policy = ?,
                finished_at = ?
            WHERE id = ?
            """,
            (state, good, bad, hole_pages, policy, utc_now(), job_id),
        )

    def add_page_row(
        self,
        job_id: int,
        page_index: int,
        lsn: int | None,
        verdict: str,
        error_code: str | None,
        preview: list[dict],
    ) -> None:
        self.store.execute(
            """
            INSERT INTO ingest_page_rows(job_id, page_index, lsn, verdict, error_code, preview_json)
            VALUES (?,?,?,?,?,?)
            """,
            (job_id, page_index, lsn, verdict, error_code, json.dumps(preview, ensure_ascii=False)),
        )

    def job_detail(self, job_key: str) -> dict[str, Any] | None:
        job = self.store.fetchone("SELECT * FROM ingest_jobs WHERE job_key = ?", (job_key,))
        if job is None:
            return None
        pages = self.store.fetchall(
            "SELECT * FROM ingest_page_rows WHERE job_id = ? ORDER BY page_index",
            (job["id"],),
        )
        payload = dict(job)
        payload["pages"] = [dict(row) for row in pages]
        return payload


class JournalRepo:
    def __init__(self, store: SqliteStore) -> None:
        self.store = store

    def append(self, volume_id: int, seg_no: int, lsn: int, action: str, detail: str = "") -> None:
        self.store.execute(
            """
            INSERT INTO journal_entries(volume_id, seg_no, lsn, action, detail, created_at)
            VALUES (?,?,?,?,?,?)
            """,
            (volume_id, seg_no, lsn, action, detail, utc_now()),
        )

    def list_recent(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self.store.fetchall(
            "SELECT * FROM journal_entries ORDER BY id DESC LIMIT ?",
            (limit,),
        )
        return [dict(row) for row in rows]


class QuarantineRepo:
    def __init__(self, store: SqliteStore) -> None:
        self.store = store

    def add(self, volume_id: int, page_index: int, error_code: str, raw_hex: str) -> None:
        self.store.execute(
            """
            INSERT INTO quarantine_rows(volume_id, page_index, error_code, raw_hex, created_at)
            VALUES (?,?,?,?,?)
            """,
            (volume_id, page_index, error_code, raw_hex, utc_now()),
        )

    def list_for_volume(self, volume_id: int) -> list[dict[str, Any]]:
        rows = self.store.fetchall(
            "SELECT * FROM quarantine_rows WHERE volume_id = ? ORDER BY id DESC",
            (volume_id,),
        )
        return [dict(row) for row in rows]


class HoleLedgerRepo:
    """walseg-08 载荷空洞权威账：裁决去重账 + 填洞草稿区。"""

    def __init__(self, store: SqliteStore) -> None:
        self.store = store

    def claim_hole(
        self,
        volume_id: int,
        *,
        fingerprint: str,
        page_index: int,
        record_offset: int,
        rtype: int,
        payload_offset: int,
        hole_offset: int,
        hole_len: int,
        batch_key: str,
        raw_hex: str,
        code: str = "PAYLOAD_HOLE",
    ) -> tuple[bool, int]:
        """登记一条带洞记录的隔离裁决。

        返回 ``(是否首次裁决, 累计递交通道数)``。同一指纹并发/重复递交时
        只保留一条裁决账，``claim_count`` 累加，从存储层杜绝同一带洞记录
        被两条通道各升格/各记一笔的竞态。
        """
        existing = self.store.fetchone(
            "SELECT claim_count FROM hole_claims WHERE volume_id = ? AND fingerprint = ?",
            (volume_id, fingerprint),
        )
        if existing is None:
            try:
                self.store.execute(
                    """
                    INSERT INTO hole_claims(
                        volume_id, fingerprint, code, page_index, record_offset, rtype,
                        payload_offset, hole_offset, hole_len, batch_key, claim_count,
                        raw_hex, created_at
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,1,?,?)
                    """,
                    (
                        volume_id,
                        fingerprint,
                        code,
                        page_index,
                        record_offset,
                        rtype,
                        payload_offset,
                        hole_offset,
                        hole_len,
                        batch_key,
                        raw_hex,
                        utc_now(),
                    ),
                )
                return True, 1
            except sqlite3.IntegrityError:
                # 跨进程并发撞上唯一约束：转累加路径。
                pass
        self.store.execute(
            "UPDATE hole_claims SET claim_count = claim_count + 1 "
            "WHERE volume_id = ? AND fingerprint = ?",
            (volume_id, fingerprint),
        )
        row = self.store.fetchone(
            "SELECT claim_count FROM hole_claims WHERE volume_id = ? AND fingerprint = ?",
            (volume_id, fingerprint),
        )
        return False, int(row["claim_count"]) if row else 1

    def list_claims(self, volume_id: int) -> list[dict[str, Any]]:
        rows = self.store.fetchall(
            "SELECT * FROM hole_claims WHERE volume_id = ? ORDER BY id",
            (volume_id,),
        )
        return [dict(row) for row in rows]

    def claim_count_total(self, volume_id: int) -> int:
        row = self.store.fetchone(
            "SELECT COALESCE(SUM(claim_count), 0) AS n FROM hole_claims WHERE volume_id = ?",
            (volume_id,),
        )
        return int(row["n"]) if row else 0

    def list_draft(self, volume_id: int) -> list[dict[str, Any]]:
        rows = self.store.fetchall(
            "SELECT * FROM hole_draft_rows WHERE volume_id = ? ORDER BY id DESC",
            (volume_id,),
        )
        return [dict(row) for row in rows]

    def draft_count(self, volume_id: int) -> int:
        row = self.store.fetchone(
            "SELECT COUNT(*) AS n FROM hole_draft_rows WHERE volume_id = ?",
            (volume_id,),
        )
        return int(row["n"]) if row else 0
