from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from fastapi.responses import StreamingResponse
import json
import asyncio

# 初始化路由（前缀/data-query，标签分类）
router = APIRouter(prefix="/data-query", tags=["数据查询"])

# 定义自然语言查询请求模型
class NLQueryRequest(BaseModel):
    query: str

# 表结构说明（供AI解析用）
TABLE_SCHEMAS = """
表名: enterprise_info（企业基础信息）
字段: id, enterprise_name(企业名称), industry(行业), area(地区), listed_status(是否上市)

表名: financial_report（财报数据）
字段: id, enterprise_id, report_year(年份), total_assets(总资产), net_profit(净利润)
"""

# 自然语言转SQL查询（POST /api/v1/data-query/nl-query）
@router.post("/nl-query")
def natural_language_query(request: NLQueryRequest):
    """自然语言查询接口 - 模拟转SQL并返回结果"""
    if not request.query:
        raise HTTPException(status_code=400, detail="查询语句不能为空")
    # 模拟返回结果
    return {
        "sql": f"SELECT * FROM enterprise_info WHERE industry LIKE '%{request.query}%'",
        "data": [
            {"enterprise_name": "测试企业1", "industry": "制造业", "area": "北京"},
            {"enterprise_name": "测试企业2", "industry": "金融业", "area": "上海"}
        ],
        "total": 2
    }

# 流式查询接口（POST /api/v1/data-query/stream-query）
@router.post("/stream-query")
async def stream_query(request: NLQueryRequest):
    """流式返回查询结果"""
    async def generate():
        yield json.dumps({"step": 1, "msg": "解析查询语句..."}) + "\n"
        await asyncio.sleep(1)
        yield json.dumps({"step": 2, "sql": "SELECT * FROM enterprise_info"}) + "\n"
        await asyncio.sleep(1)
        yield json.dumps({"step": 3, "data": [{"enterprise_name": "测试企业"}]}) + "\n"
    return StreamingResponse(generate(), media_type="application/json")

# 测试接口（GET /api/v1/data-query/test）
@router.get("/test")
def test_data_query():
    """验证数据查询模块路由是否生效"""
    return {"msg": "数据查询模块接口正常", "status": "success"}