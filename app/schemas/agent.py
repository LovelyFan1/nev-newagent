from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class AgentQueryRequest(BaseModel):
    question: str = Field(..., min_length=3, description="用户自然语言问题")
    time_range: Optional[str] = Field(default=None, description="可选时间范围，例如近1年")
    output_mode: Literal["answer", "report"] = Field(default="answer")
    session_id: Optional[str] = Field(default=None, description="会话ID，用于多轮上下文")


class AgentReportRequest(BaseModel):
    question: str = Field(..., min_length=3, description="报告主题问题")
    time_range: Optional[str] = Field(default=None, description="可选时间范围")
    report_template: Literal["investor", "manager"] = Field(default="investor")
    session_id: Optional[str] = Field(default=None, description="会话ID")


class ClarificationQuestion(BaseModel):
    question_id: str
    question: str
    reason: str


class ClarificationBlock(BaseModel):
    required: bool
    questions: List[ClarificationQuestion] = Field(default_factory=list)


class EvidenceItem(BaseModel):
    evidence_id: str
    source_type: Literal["local_indicator", "local_document", "web", "db_cleaned"]
    source: str
    title: str
    url_or_path: Optional[str] = None
    published_at: Optional[str] = None
    excerpt: str
    confidence: float = Field(..., ge=0.0, le=1.0)
    evidence_type: Literal["fact", "opinion", "inference"] = "fact"


class ConfidenceBlock(BaseModel):
    score: float = Field(..., ge=0.0, le=1.0)
    level: Literal["low", "medium", "high"]
    rationale: str


class TraceableConclusion(BaseModel):
    conclusion: str
    evidence_refs: List[str] = Field(default_factory=list)


class AnswerBlock(BaseModel):
    summary: str
    user_facing_reply: str = Field(default="", description="面向前端展示的自然语言回复")
    intent_type: Literal["chat", "analysis", "decision"] = "analysis"
    final_decision: Optional[Literal["值得", "谨慎观望", "暂不建议"]] = Field(
        default=None,
        description="决策型问题的最终结论",
    )
    decision_confidence: Optional[Literal["high", "medium", "low"]] = Field(
        default=None,
        description="决策结论置信等级",
    )
    decision_conditions: List[str] = Field(default_factory=list, description="触发结论升级/降级的条件")
    key_findings: List[str] = Field(default_factory=list)
    risk_level: Literal["low", "medium", "high", "unknown"]
    recommendations: List[str] = Field(default_factory=list)
    traceable_conclusions: List[TraceableConclusion] = Field(default_factory=list)


class ReportBlock(BaseModel):
    format: Literal["markdown", "pdf"]
    title: str
    content: str
    download_url: Optional[str] = None


class AgentQueryResponse(BaseModel):
    status: Literal["needs_clarification", "completed", "failed"]
    session_id: str
    clarification: ClarificationBlock
    answer: AnswerBlock
    evidence: List[EvidenceItem] = Field(default_factory=list)
    confidence: ConfidenceBlock


class AgentReportResponse(BaseModel):
    status: Literal["needs_clarification", "completed", "failed"]
    session_id: str
    clarification: ClarificationBlock
    report: Optional[ReportBlock] = None
    evidence: List[EvidenceItem] = Field(default_factory=list)
    confidence: ConfidenceBlock
