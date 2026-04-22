from pydantic import BaseModel
from typing import Optional, List, Dict

# 企业运营分析请求
class EnterpriseAnalysisRequest(BaseModel):
    enterprise_id: str
    start_year: int
    end_year: int
    analysis_dimensions: Optional[List[str]] = None

# 企业运营分析响应
class EnterpriseAnalysisResponse(BaseModel):
    enterprise_id: str
    enterprise_name: str
    industry: str
    analysis_result: Dict
    industry_average: Dict

# 风险洞察请求
class RiskInsightRequest(BaseModel):
    enterprise_id: str
    analysis_period: Optional[str] = "1年"

# 风险洞察响应
class RiskInsightResponse(BaseModel):
    enterprise_id: str
    enterprise_name: str
    risk_insight: Dict