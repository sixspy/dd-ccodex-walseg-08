"""切口 08 · 页型 0xa8 · 载荷中间空洞（walseg-08 / WS-HOL-08）。

本切口已接线：权威判定与落账口径见
:mod:`walseg.wal.payload_hole` 与 :mod:`walseg.ingest.pipeline`。

拍板口径（单选，不再改口）：路径乙 ``B_isolate_corridor`` ——
带洞记录所属页在解码闸口判 ``PAYLOAD_HOLE`` 并剥离进隔离廊独立留证
计数（``quarantine_rows`` + ``hole_claims`` 指纹去重账），同批密实
合规页照常写入正式段卷；填洞草稿区 ``hole_draft_rows`` 零增。
"""

from __future__ import annotations

from walseg.wal.payload_hole import (
    DECISION,
    DECISION_B_ISOLATE,
    DECISION_LABEL,
    HOLE_CODE,
    STRESS_MEM_CAP_MB,
    hole_min_run_bytes,
)

CUT_ID = 8
PAGE_TYPE = 0xA8
SLUG = 'payload_hole'
TITLE = '载荷中间空洞'
SYMPTOM = '记录体出现未声明空洞仍齐套'
H3_AXIS = "拒页 vs 隔离页卷"

#: walseg-08 复现样本编号与规范文件（由 scripts/build_ws_hol_08.py 生成）。
SAMPLE_ID = "WS-HOL-08"
SAMPLE_FIXTURE = "fixtures/samples/WS-HOL-08.bin"
SAMPLE_MANIFEST = "fixtures/samples/WS-HOL-08.manifest.json"


def wired() -> bool:
    """切口 08 已接入真实解码闸、投喂流水线与三面账。"""
    return True


def decision_bundle() -> dict:
    """供 /api/cut/walseg-08 与验收脚本读取的单一决策事实源。"""
    return {
        "cut_id": CUT_ID,
        "page_type": PAGE_TYPE,
        "slug": SLUG,
        "title": TITLE,
        "code": HOLE_CODE,
        "decision": DECISION,
        "decision_path": DECISION_B_ISOLATE,
        "decision_label": DECISION_LABEL,
        "hole_min_run_bytes": hole_min_run_bytes(),
        "stress_mem_cap_mb": STRESS_MEM_CAP_MB,
        "sample_id": SAMPLE_ID,
        "sample_fixture": SAMPLE_FIXTURE,
        "sample_manifest": SAMPLE_MANIFEST,
    }
