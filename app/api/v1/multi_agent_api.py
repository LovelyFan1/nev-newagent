"""
多Agent分析API - 提供前端可调用的接口
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional, Dict, List

from app.services.orchestrator_service import orchestrator_service

router = APIRouter(
    prefix="/multi-agent",
    tags=["多Agent分析"]
)


class MultiAgentRequest(BaseModel):
    stock_code: str
    year: Optional[int] = None
    question: Optional[str] = None
    task_type: Optional[str] = None
    selected_agents: Optional[List[str]] = None


class MultiAgentResponse(BaseModel):
    stock_code: str
    enterprise_name: str
    report_date: str
    scoring: Optional[Dict] = None
    sub_agents: Optional[Dict] = None
    chief_summary: Optional[Dict] = None
    orchestration: Optional[Dict] = None
    error: Optional[str] = None


@router.get("/test")
def test_multi_agent():
    return {
        "msg": "多Agent分析路由正常",
        "agents": ["credit", "industry", "risk", "investment", "chief"],
        "available_stocks": ["002594", "601633", "LI", "999999"]
    }


@router.post("/analyze", response_model=MultiAgentResponse)
async def analyze_enterprise(request: MultiAgentRequest):
    """
    触发多Agent协同分析（任务驱动编排）
    - 根据问题/任务类型动态调度子Agent
    - 支持手动覆盖 selected_agents
    """
    try:
        result = await orchestrator_service.run_analysis(
            stock_code=request.stock_code,
            year=request.year,
            question=request.question,
            task_type=request.task_type,
            selected_agents=request.selected_agents,
        )

        if "error" in result:
            raise HTTPException(status_code=404, detail=result["error"])

        return MultiAgentResponse(
            stock_code=result["stock_code"],
            enterprise_name=result["enterprise_name"],
            report_date=result["report_date"],
            scoring=result.get("scoring"),
            sub_agents=result.get("sub_agents"),
            chief_summary=result.get("chief_summary"),
            orchestration=result.get("orchestration"),
        )
    except HTTPException:
        raise
    except Exception as e:
        return MultiAgentResponse(
            stock_code=request.stock_code,
            enterprise_name="N/A",
            report_date="N/A",
            error=f"分析失败：{str(e)}"
        )


@router.get("/status/{stock_code}")
async def check_analysis_status(stock_code: str):
    """检查企业分析状态"""
    from app.services.indicator_service import indicator_service
    from app.services.scoring_service import scoring_service

    # 检查数据是否存在
    data = indicator_service.get_enterprise_indicators(stock_code)
    score = scoring_service.score_enterprise(stock_code)

    return {
        "stock_code": stock_code,
        "has_indicator_data": data is not None,
        "has_score_data": score is not None,
        "enterprise_name": data["enterprise_name"] if data else None,
        "current_score": score["total_score"] if score else None,
        "grade": score["grade"] if score else None,
    }