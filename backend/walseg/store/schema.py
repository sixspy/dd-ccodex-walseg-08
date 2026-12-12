"""建表语句。"""

SCHEMA_SQL = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS operators (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    login TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'loader',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    operator_id INTEGER NOT NULL,
    expires_at TEXT NOT NULL,
    FOREIGN KEY(operator_id) REFERENCES operators(id)
);

CREATE TABLE IF NOT EXISTS segment_volumes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    vol_key TEXT NOT NULL UNIQUE,
    shard_id INTEGER NOT NULL,
    quota_pages INTEGER NOT NULL,
    used_pages INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'open',
    note TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS segment_files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    volume_id INTEGER NOT NULL,
    seg_no INTEGER NOT NULL,
    epoch INTEGER NOT NULL,
    path_label TEXT NOT NULL,
    byte_size INTEGER NOT NULL DEFAULT 0,
    page_count INTEGER NOT NULL DEFAULT 0,
    formal_status TEXT NOT NULL DEFAULT 'draft',
    batch_key TEXT NOT NULL DEFAULT '',
    accepted_page_count INTEGER NOT NULL DEFAULT 0,
    rejected_page_count INTEGER NOT NULL DEFAULT 0,
    hole_page_count INTEGER NOT NULL DEFAULT 0,
    policy TEXT NOT NULL DEFAULT '',
    content_fingerprint TEXT NOT NULL DEFAULT '',
    FOREIGN KEY(volume_id) REFERENCES segment_volumes(id),
    UNIQUE(volume_id, seg_no)
);

-- walseg-08 路径乙：带洞记录的权威隔离裁决账。
-- 同一 (volume_id, fingerprint) 只占一条裁决，并发双通道递交同一带洞
-- 记录时靠唯一约束 + claim_count 计数，杜绝两边均升格/重复落账。
CREATE TABLE IF NOT EXISTS hole_claims (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    volume_id INTEGER NOT NULL,
    fingerprint TEXT NOT NULL,
    code TEXT NOT NULL DEFAULT 'PAYLOAD_HOLE',
    page_index INTEGER NOT NULL DEFAULT 0,
    record_offset INTEGER NOT NULL DEFAULT 0,
    rtype INTEGER NOT NULL DEFAULT 0,
    payload_offset INTEGER NOT NULL DEFAULT 0,
    hole_offset INTEGER NOT NULL DEFAULT 0,
    hole_len INTEGER NOT NULL DEFAULT 0,
    batch_key TEXT NOT NULL DEFAULT '',
    claim_count INTEGER NOT NULL DEFAULT 1,
    raw_hex TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    UNIQUE(volume_id, fingerprint),
    FOREIGN KEY(volume_id) REFERENCES segment_volumes(id)
);

-- walseg-08 填洞草稿区。选定乙口径后，载荷中段空洞定性为畸形证据直入
-- 隔离廊，本区对 PAYLOAD_HOLE 保持零增；表与计数保留，供三面账实核对。
CREATE TABLE IF NOT EXISTS hole_draft_rows (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    volume_id INTEGER NOT NULL,
    batch_key TEXT NOT NULL DEFAULT '',
    page_index INTEGER NOT NULL DEFAULT 0,
    record_offset INTEGER NOT NULL DEFAULT 0,
    rtype INTEGER NOT NULL DEFAULT 0,
    hole_offset INTEGER NOT NULL DEFAULT 0,
    hole_len INTEGER NOT NULL DEFAULT 0,
    fingerprint TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft',
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    UNIQUE(volume_id, fingerprint),
    FOREIGN KEY(volume_id) REFERENCES segment_volumes(id)
);

CREATE INDEX IF NOT EXISTS idx_hole_claims_volume ON hole_claims(volume_id);
CREATE INDEX IF NOT EXISTS idx_hole_draft_volume ON hole_draft_rows(volume_id);
CREATE UNIQUE INDEX IF NOT EXISTS ux_segment_files_batch
    ON segment_files(volume_id, batch_key) WHERE batch_key <> '';


CREATE TABLE IF NOT EXISTS ingest_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_key TEXT NOT NULL UNIQUE,
    operator_id INTEGER NOT NULL,
    volume_id INTEGER NOT NULL,
    source_name TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'queued',
    good_pages INTEGER NOT NULL DEFAULT 0,
    bad_pages INTEGER NOT NULL DEFAULT 0,
    hole_pages INTEGER NOT NULL DEFAULT 0,
    policy TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    finished_at TEXT,
    FOREIGN KEY(operator_id) REFERENCES operators(id),
    FOREIGN KEY(volume_id) REFERENCES segment_volumes(id)
);

CREATE TABLE IF NOT EXISTS ingest_page_rows (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER NOT NULL,
    page_index INTEGER NOT NULL,
    lsn INTEGER,
    verdict TEXT NOT NULL,
    error_code TEXT,
    preview_json TEXT NOT NULL DEFAULT '[]',
    FOREIGN KEY(job_id) REFERENCES ingest_jobs(id)
);

CREATE TABLE IF NOT EXISTS journal_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    volume_id INTEGER NOT NULL,
    seg_no INTEGER NOT NULL,
    lsn INTEGER NOT NULL,
    action TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY(volume_id) REFERENCES segment_volumes(id)
);

CREATE TABLE IF NOT EXISTS quarantine_rows (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    volume_id INTEGER NOT NULL,
    page_index INTEGER NOT NULL,
    error_code TEXT NOT NULL,
    raw_hex TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(volume_id) REFERENCES segment_volumes(id)
);
"""
