"""投喂作业：扫页、记账、隔离。

walseg-08 口径（路径乙，拍板不改）
----------------------------------
扫描在页编解码闸口即完成载荷中段零字节空洞判定（``PAYLOAD_HOLE``）。
带洞页与其他畸形页一样不进入正式页账：作业页行记 ``reject``、整页原始
字节进隔离廊；其中空洞记录另外写入 ``hole_claims`` 权威裁决账（按内容
指纹去重、并发累加 claim_count）。同批次密实合规页照常 accept，并以
“每批次一行”写入正式段卷（只计合规页数）。填洞草稿区 ``hole_draft_rows``
在乙口径下不写入任何空洞记录，保持零增。
"""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass

from walseg.store.repos import (
    HoleLedgerRepo,
    IngestRepo,
    JournalRepo,
    QuarantineRepo,
    SegmentRepo,
    VolumeRepo,
)
from walseg.store.sqlite_store import SqliteStore
from walseg.wal.page_codec import summarize_records
from walseg.wal.payload_hole import DECISION, HOLE_CODE
from walseg.wal.segment_scan import scan_segment_bytes


@dataclass(slots=True)
class IngestOutcome:
    job_key: str
    good_pages: int
    bad_pages: int
    state: str
    policy: str = DECISION
    hole_pages: int = 0
    hole_instances: int = 0
    hole_claims_new: int = 0
    hole_claims_duplicate: int = 0
    draft_pages: int = 0
    accepted_page_count: int = 0
    quarantined_page_count: int = 0


class IngestPipeline:
    def __init__(self, store: SqliteStore) -> None:
        self.store = store
        self.jobs = IngestRepo(store)
        self.volumes = VolumeRepo(store)
        self.segments = SegmentRepo(store)
        self.journal = JournalRepo(store)
        self.quarantine = QuarantineRepo(store)
        self.hole_ledger = HoleLedgerRepo(store)

    def run(
        self,
        operator_id: int,
        vol_key: str,
        source_name: str,
        raw: bytes,
        strict_crc: bool = True,
    ) -> IngestOutcome:
        volume = self.volumes.by_key(vol_key)
        if volume is None:
            raise ValueError("段卷不存在")
        volume_id = int(volume["id"])

        # 同一 seg_vol 的“判定→落账”在本进程内串行；跨进程靠 UNIQUE 约束。
        with self.store.lock_for(volume_id):
            return self._run_locked(
                operator_id, volume_id, vol_key, source_name, raw, strict_crc
            )

    def _run_locked(
        self,
        operator_id: int,
        volume_id: int,
        vol_key: str,
        source_name: str,
        raw: bytes,
        strict_crc: bool,
    ) -> IngestOutcome:
        job_key = f"ing-{secrets.token_hex(6)}"
        job_id = self.jobs.create_job(job_key, operator_id, volume_id, source_name)
        rows = scan_segment_bytes(raw, strict_crc=strict_crc)

        good = 0
        bad = 0
        hole_pages = 0
        hole_instances = 0
        claims_new = 0
        claims_duplicate = 0
        max_epoch = 0
        max_lsn = 0

        for row in rows:
            if row.ok and row.page is not None:
                good += 1
                header = row.page.header
                max_epoch = max(max_epoch, header.epoch)
                max_lsn = max(max_lsn, header.lsn)
                preview = summarize_records(row.page.records)
                self.jobs.add_page_row(job_id, row.index, header.lsn, "accept", None, preview)
                continue

            bad += 1
            code = row.code or "UNKNOWN"
            details = row.details or {}
            self.jobs.add_page_row(job_id, row.index, None, "reject", code, [])
            chunk = raw[row.offset : row.offset + 512] if row.offset + 512 <= len(raw) else b""
            chunk_hex = chunk.hex()
            # 隔离廊：任何畸形页都保留整页原始字节与错误码，独立留证计数。
            self.quarantine.add(volume_id, row.index, code, chunk_hex)

            if code != HOLE_CODE:
                continue

            # walseg-08：逐处空洞登记权威裁决账（一页可能含多处空洞）。
            page_holes = details.get("holes") or []
            threshold = int(details.get("min_run_bytes") or 0)
            for hole in page_holes:
                hole_instances += 1
                is_new, claim_count = self.hole_ledger.claim_hole(
                    volume_id,
                    fingerprint=str(hole["fingerprint"]),
                    page_index=row.index,
                    record_offset=int(hole["record_offset"]),
                    rtype=int(hole["rtype"]),
                    payload_offset=int(hole["payload_offset"]),
                    hole_offset=int(hole["page_offset"]),
                    hole_len=int(hole["length"]),
                    batch_key=job_key,
                    raw_hex=chunk_hex,
                )
                if is_new:
                    claims_new += 1
                else:
                    claims_duplicate += 1
                self.journal.append(
                    volume_id,
                    max_epoch or 1,
                    max_lsn,
                    "hole_quarantine",
                    f"{job_key}:page={row.index} "
                    f"hole@{hole['page_offset']}+{hole['length']} "
                    f"rtype=0x{int(hole['rtype']):02x} "
                    f"min_run={threshold} fp={str(hole['fingerprint'])[:12]} "
                    f"claim={claim_count} policy=B",
                )
            if page_holes:
                hole_pages += 1

        page_count = good + bad
        if hole_pages > 0 and good > 0:
            state = "done_with_hole_isolated"
        elif hole_pages > 0 and good == 0:
            state = "rejected_hole_only"
        elif bad == 0:
            state = "done"
        else:
            state = "done_with_rejects"

        self.jobs.finish_job(
            job_id,
            state,
            good,
            bad,
            hole_pages=hole_pages,
            policy=DECISION,
        )

        # 正式段卷账实：只随合规页增长。
        self.volumes.bump_used_pages(volume_id, good)

        if hole_pages > 0:
            if good > 0:
                # 乙口径核心落账：合规页成正式段行；带洞页已在隔离廊/裁决账。
                seg_no = self.segments.next_seg_no(volume_id)
                self.segments.insert_batch_segment(
                    volume_id,
                    seg_no=seg_no,
                    epoch=max_epoch or 1,
                    path_label=source_name,
                    byte_size=len(raw),
                    accepted_pages=good,
                    rejected_pages=bad,
                    hole_pages=hole_pages,
                    formal_status="formal",
                    batch_key=job_key,
                    policy=DECISION,
                    content_fingerprint=hashlib.sha256(raw).hexdigest(),
                )
                self.journal.append(
                    volume_id,
                    max_epoch or 1,
                    max_lsn,
                    "ingest",
                    f"{source_name}:formal_accepted={good}/{page_count} "
                    f"hole_isolated={hole_pages} policy=B draft=0",
                )
            else:
                # 整批无合规页：正式段卷零增；全部带洞页在隔离廊留证。
                self.journal.append(
                    volume_id,
                    max_epoch or 1,
                    max_lsn,
                    "ingest",
                    f"{source_name}:no_compliant_page accepted=0/{page_count} "
                    f"hole_isolated={hole_pages} formal_delta=0 policy=B draft=0",
                )
        else:
            # 既有口径：无空洞时维持“好页/坏页”混收段记账，不改变历史行为。
            max_epoch_for_seg = max_epoch or 1
            self.segments.upsert_segment(
                volume_id,
                seg_no=max_epoch_for_seg,
                epoch=max_epoch_for_seg,
                path_label=source_name,
                byte_size=len(raw),
                page_count=page_count,
                formal_status="formal" if bad == 0 else "mixed",
            )
            self.journal.append(
                volume_id,
                max_epoch_for_seg,
                max_lsn,
                "ingest",
                f"{source_name}:{good}/{page_count}",
            )

        # 乙口径：填洞草稿区刻意不写入（draft_pages 恒为 0）。
        return IngestOutcome(
            job_key=job_key,
            good_pages=good,
            bad_pages=bad,
            state=state,
            policy=DECISION,
            hole_pages=hole_pages,
            hole_instances=hole_instances,
            hole_claims_new=claims_new,
            hole_claims_duplicate=claims_duplicate,
            draft_pages=0,
            accepted_page_count=good,
            quarantined_page_count=bad,
        )
