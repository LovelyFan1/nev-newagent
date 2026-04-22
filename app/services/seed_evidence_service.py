"""
当外网/AkShare 不可用且用户点名特定港股标的时，提供离线占位证据，避免误用仓库内其他 A 股样例指标。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

_STUB_DIR = Path(__file__).resolve().parent.parent / "data" / "evidence_stubs"


def _load_json(name: str) -> List[Dict[str, Any]]:
    path = _STUB_DIR / name
    if not path.is_file():
        return []
    try:
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def maybe_append_stub(question: str, ak_evidence: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    若问句涉及小鹏且 AkShare 未产出任何 ev_ak_*，则附加离线说明类证据，防止双检索误拉友商本地 JSON。
    """
    q = question or ""
    if "小鹏" not in q and "小鹏汽车" not in q:
        return []
    has_ak = any((item.get("evidence_id") or "").startswith("ev_ak_") for item in ak_evidence)
    if has_ak:
        return []
    return _load_json("xiaopeng_operating.json")
