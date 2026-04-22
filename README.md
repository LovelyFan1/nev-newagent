# 企业运营分析与决策支持系统

## 快速启动

### 1. 安装依赖
```bash
pip install -r requirements.txt
```

### 2. 启动后端（两种方式）

**方式A：完整整合版（推荐）**
```bash
python final_login.py
```
- 端口：8001
- 已集成登录接口 `/api/login`
- 已挂载前端页面
- 包含 PDF 下载接口

**方式B：仅 API**
```bash
cd 比赛项目1.1
uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload
```

### 3. 访问
- 接口文档：http://127.0.0.1:8001/docs
- 前端登录：http://127.0.0.1:8001/
- 前端后台：http://127.0.0.1:8001/web/index.html

---

## 核心功能

### 指标查询 API
| 接口 | 说明 |
|------|------|
| `GET /api/v1/indicators/` | 全量企业指标列表 |
| `GET /api/v1/indicators/{stock_code}` | 单企业指标（含历史年份） |
| `GET /api/v1/indicators/{stock_code}/{year}` | 按年查询 |

### 评分 API
| 接口 | 说明 |
|------|------|
| `GET /api/v1/scoring/rank` | 企业综合评分排行 |
| `GET /api/v1/scoring/{stock_code}` | 单企业评分详情 |

### 指标引擎（离线）
```bash
cd ../指标计算引擎
python indicator_calc.py        # 生成 output_indicators/*.json
python data_converter.py        # 合并清洗后数据 -> merged_data/*.csv
```

---

## 数据流程

```
清洗后数据/ (CSV)
  → data_converter.py (合并)
  → merged_data/merged_enterprise_data.csv
  → indicator_calc.py (计算31指标)
  → output_indicators/*_YYYY_企业名.json (9条)
  → IndicatorService (API桥接)
  → ScoringService (综合评分)
  → MultiAgentCoordinator (5 Agent分析)
```

---

## 测试账号
- 用户名：`user123`
- 密码：`12345`
