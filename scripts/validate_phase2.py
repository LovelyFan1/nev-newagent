import json
import re
from pathlib import Path
from typing import Any, Dict, List

import requests


API_URL = "http://127.0.0.1:8001/api/v1/agent/query"
TIMEOUT_SECONDS = 30
RESULTS_DIR = Path(__file__).resolve().parent / "test_results"

TEST_CASES = [
    {"query": "比亚迪2023年销量是多少", "desc": "单企业销量提取"},
    {"query": "长城汽车2022年净利润", "desc": "单企业财务指标"},
    {"query": "对比比亚迪、长城汽车、蔚来的营收", "desc": "多企业财务对比"},
    {"query": "小米汽车近两年销量", "desc": "无数据企业兜底"},
    {"query": "上汽集团去年的总资产", "desc": "相对时间解析"},
    {"query": "比亚迪诉讼风险", "desc": "司法数据加载"},
    {"query": "比亚迪的流动比率和速动比率", "desc": "衍生指标计算"},
]


def sanitize_filename(text: str, max_len: int = 60) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|]+', "_", text).strip()
    cleaned = re.sub(r"\s+", "_", cleaned)
    return cleaned[:max_len] if cleaned else "untitled_query"


def extract_answer_preview(resp_json: Dict[str, Any], max_len: int = 500) -> str:
    answer = resp_json.get("answer")
    if isinstance(answer, dict):
        for key in ("user_facing_reply", "summary"):
            val = answer.get(key)
            if isinstance(val, str) and val.strip():
                return val[:max_len]
    return ""


def print_case_result(idx: int, case: Dict[str, str], status_code: int, resp_json: Dict[str, Any]) -> int:
    evidence = resp_json.get("evidence", [])
    evidence_count = len(evidence) if isinstance(evidence, list) else 0
    answer_preview = extract_answer_preview(resp_json, max_len=500)
    has_charts = "charts" in resp_json

    print("=" * 80)
    print(f"[用例{idx}] {case['desc']}")
    print(f"查询语句: {case['query']}")
    print(f"HTTP状态码: {status_code}")
    print(f"证据数量: {evidence_count}")
    print("前3条证据:")
    if evidence_count == 0:
        print("  - 无")
    else:
        for i, ev in enumerate(evidence[:3], start=1):
            source = ev.get("source", "N/A") if isinstance(ev, dict) else "N/A"
            excerpt = ev.get("excerpt", "") if isinstance(ev, dict) else ""
            excerpt = str(excerpt)[:200]
            print(f"  - [{i}] source={source} | excerpt={excerpt}")

    print(f"LLM回答前500字符: {answer_preview}")
    print(f"是否包含 charts 字段: {has_charts}")
    return evidence_count


def main() -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    summary_rows: List[Dict[str, Any]] = []
    print(f"开始验证 Phase2 接口，目标地址: {API_URL}")
    print(f"结果输出目录: {RESULTS_DIR}")

    for idx, case in enumerate(TEST_CASES, start=1):
        payload = {
            "question": case["query"],
            "time_range": None,
            "output_mode": "answer",
            "session_id": None,
        }
        status_code = 0
        response_json: Dict[str, Any] = {}
        success = False
        error_message = ""
        evidence_count = 0

        try:
            resp = requests.post(API_URL, json=payload, timeout=TIMEOUT_SECONDS)
            status_code = resp.status_code
            try:
                response_json = resp.json()
            except ValueError:
                response_json = {"raw_text": resp.text}

            if status_code == 200 and isinstance(response_json, dict):
                evidence_obj = response_json.get("evidence", [])
                if isinstance(evidence_obj, list):
                    evidence_count = len(evidence_obj)
                success = evidence_count > 0
            else:
                success = False

            evidence_count = print_case_result(idx, case, status_code, response_json)
        except requests.exceptions.ConnectionError:
            error_message = (
                "连接失败：无法访问本地服务。请先执行 `python 一键启动.py` 启动后端。"
            )
            print("=" * 80)
            print(f"[用例{idx}] {case['desc']}")
            print(f"查询语句: {case['query']}")
            print(error_message)
        except requests.exceptions.Timeout:
            error_message = f"请求超时：超过 {TIMEOUT_SECONDS}s 未返回。"
            print("=" * 80)
            print(f"[用例{idx}] {case['desc']}")
            print(f"查询语句: {case['query']}")
            print(error_message)
        except Exception as exc:  # noqa: BLE001
            error_message = f"未知异常: {exc}"
            print("=" * 80)
            print(f"[用例{idx}] {case['desc']}")
            print(f"查询语句: {case['query']}")
            print(error_message)

        filename = f"{idx:02d}_{sanitize_filename(case['query'])}.json"
        out_path = RESULTS_DIR / filename
        with out_path.open("w", encoding="utf-8") as f:
            json.dump(
                {
                    "case_index": idx,
                    "description": case["desc"],
                    "query": case["query"],
                    "status_code": status_code,
                    "success": success,
                    "error_message": error_message,
                    "response": response_json,
                },
                f,
                ensure_ascii=False,
                indent=2,
            )

        summary_rows.append(
            {
                "idx": idx,
                "desc": case["desc"],
                "query": case["query"],
                "status_code": status_code,
                "evidence_count": evidence_count,
                "success": success,
            }
        )

    print("\n" + "=" * 80)
    print("测试汇总")
    print("=" * 80)
    header = f"{'序号':<4} {'状态':<6} {'HTTP':<6} {'证据数':<8} {'说明':<18} 查询"
    print(header)
    print("-" * len(header))
    for row in summary_rows:
        mark = "PASS" if row["success"] and row["status_code"] == 200 else "FAIL"
        print(
            f"{row['idx']:<4} {mark:<6} {row['status_code']:<6} "
            f"{row['evidence_count']:<8} {row['desc']:<18} {row['query']}"
        )


if __name__ == "__main__":
    main()
