"""
将「清洗后数据」目录下的 nev_companies_data_2022_2024.csv 导入 MySQL 表 nev_cleaned_metric。

用法（在项目根目录 比赛项目1.1 下）:
  python scripts/import_nev_cleaned_csv.py

可选环境变量:
  NEV_CSV_PATH  CSV 绝对路径
  MYSQL_*       见 app.core.config
"""
from __future__ import annotations

import csv
import os
import sys
import uuid
from pathlib import Path


def _project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _write_cache_json(rows_out: list[dict]) -> Path:
    cache_dir = _project_root() / "data"
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / "nev_cleaned_cache.json"
    import json as _json

    path.write_text(_json.dumps(rows_out, ensure_ascii=False, indent=0), encoding="utf-8")
    return path


def _default_csv_path() -> Path:
    root = _project_root()
    env = os.getenv("NEV_CSV_PATH")
    if env:
        return Path(env)
    return root.parent / "清洗后数据" / "nev_companies_data_2022_2024.csv"


def main() -> None:
    sys.path.insert(0, str(_project_root()))

    from app.db.session import SessionLocal, init_db
    from app.db.models import NevCleanedMetric

    csv_path = _default_csv_path()
    if not csv_path.is_file():
        print(f"[FAIL] CSV 不存在: {csv_path}")
        sys.exit(1)

    print(f"[OK] 读取 {csv_path}")

    rows_out: list[dict] = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            y = row.get("报告期") or ""
            try:
                report_year = int(float(str(y).strip()))
            except ValueError:
                continue
            rows_out.append(
                {
                    "company_name": (row.get("公司名称") or "").strip(),
                    "stock_code": (row.get("股票代码") or "").strip() or "NA",
                    "data_type": (row.get("数据类型") or "").strip(),
                    "metric_name": (row.get("指标名称") or "").strip(),
                    "value_raw": str(row.get("数值") if row.get("数值") is not None else "").strip(),
                    "report_year": report_year,
                    "unit": (row.get("单位") or "").strip(),
                    "data_source": (row.get("数据来源") or "").strip(),
                    "notes": (row.get("备注") or "").strip(),
                }
            )

    cache_json = _write_cache_json(rows_out)
    print(f"[OK] 已写入本地缓存（无 MySQL 时 Agent 仍可用）: {cache_json}")

    try:
        init_db()
    except Exception as e:
        print(f"[WARN] MySQL 建表/连接失败，已跳过数据库导入: {e}")
        return

    db = SessionLocal()
    try:
        deleted = db.query(NevCleanedMetric).delete()
        print(f"[OK] 已清空旧数据 deleted={deleted}")
        batch: list[NevCleanedMetric] = []
        for r in rows_out:
            batch.append(
                NevCleanedMetric(
                    id=str(uuid.uuid4()),
                    company_name=r["company_name"],
                    stock_code=r["stock_code"],
                    data_type=r["data_type"],
                    metric_name=r["metric_name"],
                    value_raw=r["value_raw"][:120],
                    report_year=r["report_year"],
                    unit=r["unit"][:32] if r["unit"] else None,
                    data_source=r["data_source"] or None,
                    notes=r["notes"] or None,
                )
            )
            if len(batch) >= 500:
                db.add_all(batch)
                db.commit()
                batch.clear()
        if batch:
            db.add_all(batch)
            db.commit()
        total = db.query(NevCleanedMetric).count()
        print(f"[OK] 导入完成 nev_cleaned_metric 行数={total}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
