"""
独立进程冒烟：不受 pytest conftest 中 ENABLE_AKSHARE=false 影响。
用法: python tests/smoke_xpeng_query.py
"""
import os
import sys

# 必须在 import app 之前
os.environ.setdefault("ENABLE_AKSHARE", "true")

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi.testclient import TestClient

from app.main import app


def main() -> int:
    client = TestClient(app)
    q = "小鹏汽车近3年运营情况"
    r = client.post(
        "/api/v1/agent/query",
        json={"question": q, "time_range": "近3年"},
    )
    if r.status_code != 200:
        print("FAIL status", r.status_code, r.text[:500])
        return 1
    data = r.json()
    if data.get("status") != "completed":
        print("FAIL expected completed, got", data.get("status"))
        return 1
    ev = data.get("evidence") or []
    ids = [e.get("evidence_id") for e in ev]
    has_stub = "ev_stub_xpeng_001" in ids
    has_ak = any((i or "").startswith("ev_ak_") for i in ids)
    # 只问小鹏时不应再附带友商「本地指标摘要」
    for e in ev:
        if e.get("source_type") != "local_indicator":
            continue
        t = e.get("title") or ""
        if "比亚迪" in t or "长城" in t:
            print("FAIL unexpected peer local_indicator title:", t)
            return 1
    if not has_stub and not has_ak:
        print("FAIL no stub and no ak evidence, ids=", ids)
        return 1
    ans = data.get("answer") or {}
    if not (ans.get("user_facing_reply") or "").strip():
        print("FAIL empty user_facing_reply")
        return 1
    print("OK status=completed evidence_ids=", ids)
    print("stub=", has_stub, "akshare=", has_ak)
    print("reply_preview=", (ans.get("user_facing_reply") or "")[:200])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
