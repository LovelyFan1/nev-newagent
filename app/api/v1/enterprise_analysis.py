from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

# 初始化路由（前缀/enterprise-analysis，标签分类）
router = APIRouter(prefix="/enterprise-analysis", tags=["企业分析"])

# 定义企业分析请求模型
class AnalysisRequest(BaseModel):
    enterprise_name: str
    industry: str
    financial_data: dict = None

# 企业风控分析（POST /api/v1/enterprise-analysis/analyze）
@router.post("/analyze")
def analyze_enterprise(request: AnalysisRequest):
    """企业风控分析接口"""
    if not request.enterprise_name:
        raise HTTPException(status_code=400, detail="企业名称不能为空")
    # 模拟分析结果
    return {
        "enterprise_name": request.enterprise_name,
        "industry": request.industry,
        "risk_level": "低风险",
        "analysis": f"{request.enterprise_name}（{request.industry}）经营状况良好，财务指标正常，无重大风控隐患。",
        "financial_summary": request.financial_data or {"total_assets": "1000万", "net_profit": "50万"}
    }

# 测试接口（GET /api/v1/enterprise-analysis/test）
@router.get("/test")
def test_enterprise_analysis():
    """验证企业分析模块路由是否生效"""
    return {"msg": "企业分析模块接口正常", "status": "success"}