from pydantic import BaseModel
from typing import Optional, List, Dict

class ReportGenerateRequest(BaseModel):
    report_name: str
    report_type: str  # 企业分析/行业分析/投资建议/风险评估
    enterprise_ids: List[str]
    industry: Optional[str] = None
    analysis_result: Optional[Dict] = None
    risk_insight: Optional[Dict] = None

class ReportResponse(BaseModel):
    report_id: str
    report_name: str
    status: str
    message: str