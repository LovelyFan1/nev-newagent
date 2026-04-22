"""
企业评估服务 - 基于指标数据的企业风控分析
修复：chat()→chat_completion()，路由冲突，session混用，schema不匹配
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional, Dict, List

from app.services.indicator_service import indicator_service
from app.services.llm_service import llm_service

router = APIRouter(
    prefix="/enterprise-eval",
    tags=["企业评估"]
)


class EnterpriseEvalRequest(BaseModel):
    stock_code: str
    year: Optional[int] = None


class EnterpriseEvalResponse(BaseModel):
    stock_code: str
    enterprise_name: str
    risk_level: str
    risk_grade: str
    indicators: Dict
    analysis: Optional[str] = None


@router.get("/test")
def test_enterprise_eval():
    return {"msg": "企业评估路由正常"}


@router.post("/evaluate", response_model=EnterpriseEvalResponse)
async def evaluate_enterprise(request: EnterpriseEvalRequest):
    """
    基于指标数据的企业风控评估
    - 读取指标引擎输出的结构化指标
    - 调用LLM生成专业分析
    """
    # 从指标服务获取数据
    data = indicator_service.get_enterprise_indicators(
        request.stock_code, year=request.year
    )
    if data is None:
        raise HTTPException(
            status_code=404,
            detail=f"未找到股票代码 {request.stock_code} 的指标数据"
        )

    analysis = None
    try:
        # 构建LLM分析提示
        prompt = f"""你是企业风控分析师，请根据以下指标数据进行专业分析：

企业名称：{data['enterprise_name']}
报告期：{data.get('report_date', 'N/A')}

财务健康指标：{data['indicators'].get('financial_health', {})}
行业地位指标：{data['indicators'].get('industry_position', {})}
法律风险指标：{data['indicators'].get('legal_risk', {})}
运营能力指标：{data['indicators'].get('operation', {})}

综合风险等级：{data['overall'].get('risk_level_color', 'N/A')}
风险等级：{data['overall'].get('risk_level_grade', 'N/A')}
核心预警：{data['overall'].get('key_warnings', [])}

请输出：
1. 经营状况综合评估
2. 核心风险点分析
3. 发展建议"""

        response = await llm_service.chat_completion(prompt=prompt)
        analysis = response.choices[0].message.content
    except Exception as e:
        analysis = f"LLM分析暂时不可用：{str(e)}"

    return EnterpriseEvalResponse(
        stock_code=data["stock_code"],
        enterprise_name=data["enterprise_name"],
        risk_level=data["overall"].get("risk_level_color", "N/A"),
        risk_grade=data["overall"].get("risk_level_grade", "N/A"),
        indicators=data["indicators"],
        analysis=analysis
    )
