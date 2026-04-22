"""
对 /api/v1/agent/query 发起 20 条「车企+时间范围+情况」类问题，检查状态、证据条数与来源。

需先启动 API（默认 http://127.0.0.1:8001）并导入 nev_cleaned_metric 数据。

用法:
  python scripts/backtest_agent_20.py

环境变量:
  AGENT_BASE_URL  默认 http://127.0.0.1:8001
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


QUERIES: list[tuple[str, str]] = [
    ("比亚迪汽车最近一年的经营情况怎么样", "近1年"),
    ("比亚迪股份有限公司近三年整体风险与业绩变化如何", "近3年"),
    ("蔚来汽车企业最近三年的财报情况怎么样", "近3年"),
    ("蔚来汽车最近一年销量和盈利情况怎么样", "近1年"),
    ("理想汽车最近一年经营情况怎么样", "近1年"),
    ("理想汽车近三年研发投入与销量走势如何", "近3年"),
    ("小鹏汽车最近一年情况怎么样", "近1年"),
    ("小鹏汽车近三年亏损是否在收窄", "近3年"),
    ("长城汽车最近一年新能源汽车表现如何", "近1年"),
    ("长城汽车近三年财务概况怎么样", "近3年"),
    ("吉利汽车最近一年情况怎么样", "近1年"),
    ("特斯拉中国最近一年全球业务概况如何", "近1年"),
    ("重庆长安汽车最近一年经营情况怎么样", "近1年"),
    ("赛力斯汽车最近一年情况怎么样", "近1年"),
    ("广汽埃安最近一年产销情况如何", "近1年"),
    ("上汽通用五菱最近一年新能源销量如何", "近1年"),
    ("零跑汽车最近一年经营情况怎么样", "近1年"),
    ("极氪汽车近三年收入与销量变化如何", "近3年"),
    ("吉利汽车近三年营收与利润走势如何", "近3年"),
    ("特斯拉中国近三年营收与利润规模如何", "近3年"),
]


def _project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _post_json(url: str, payload: dict) -> dict:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> None:
    base = os.getenv("AGENT_BASE_URL", "http://127.0.0.1:8001").rstrip("/")
    endpoint = f"{base}/api/v1/agent/query"

    out_dir = _project_root() / "data"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    report_path = out_dir / f"backtest_agent_20_{stamp}.json"

    results: list[dict] = []
    for question, time_range in QUERIES:
        row: dict = {"question": question, "time_range": time_range}
        try:
            body = _post_json(
                endpoint,
                {
                    "question": question,
                    "time_range": time_range,
                    "session_id": None,
                    "output_mode": "answer",
                },
            )
            row["status"] = body.get("status")
            row["session_id"] = body.get("session_id")
            ev = body.get("evidence") or []
            row["evidence_count"] = len(ev)
            row["evidence_source_types"] = sorted(
                {str(x.get("source_type")) for x in ev if isinstance(x, dict)}
            )
            row["has_db_cleaned"] = any(
                (x.get("source_type") == "db_cleaned") for x in ev if isinstance(x, dict)
            )
            ans = body.get("answer") or {}
            row["intent_type"] = ans.get("intent_type")
            row["risk_level"] = ans.get("risk_level")
            row["answer_preview"] = (ans.get("user_facing_reply") or ans.get("summary") or "")[:400]
            row["error"] = None
        except urllib.error.HTTPError as e:
            row["error"] = f"HTTP {e.code}: {e.read().decode('utf-8', errors='replace')[:500]}"
        except Exception as e:
            row["error"] = str(e)
        results.append(row)
        print(
            f"[{'OK' if not row.get('error') else 'ERR'}] ev={row.get('evidence_count')} "
            f"db={row.get('has_db_cleaned')} :: {question[:40]}..."
        )

    summary = {
        "endpoint": endpoint,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "total": len(results),
        "ok": sum(1 for r in results if not r.get("error")),
        "with_db_cleaned": sum(1 for r in results if r.get("has_db_cleaned")),
        "avg_evidence": (
            sum(r.get("evidence_count") or 0 for r in results) / max(len(results), 1)
        ),
        "results": results,
    }
    report_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n[OK] 报告已写入 {report_path}")
    print(
        f"统计: 成功 {summary['ok']}/{summary['total']}，"
        f"含 db_cleaned 证据 {summary['with_db_cleaned']} 条问题，"
        f"平均证据数 {summary['avg_evidence']:.1f}"
    )


if __name__ == "__main__":
    main()
