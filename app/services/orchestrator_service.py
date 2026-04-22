"""
任务驱动编排器：根据问题类型动态调度多Agent分析工具。
"""
from typing import Dict, List, Optional

from app.services.multi_agent_service import multi_agent


class OrchestratorService:
    """在固定Agent能力上层做任务驱动调度。"""

    _SUPPORTED_AGENTS = {"credit", "industry", "risk", "investment"}
    _TASK_MAPPING = {
        "enterprise": ["credit", "risk", "investment", "industry"],
        "industry": ["industry", "investment"],
        "comparison": ["industry", "risk", "investment"],
        "risk_alert": ["risk", "credit"],
        "opportunity": ["industry", "investment"],
    }

    def classify_question(self, question: Optional[str]) -> str:
        if not question:
            return "enterprise"

        text = question.lower()
        if any(keyword in text for keyword in ("对比", "比较", "vs", "哪家", "优于")):
            return "comparison"
        if any(keyword in text for keyword in ("预警", "风险", "违约", "暴雷", "危机")):
            return "risk_alert"
        if any(keyword in text for keyword in ("机会", "增长", "赛道", "布局", "扩张")):
            return "opportunity"
        if any(keyword in text for keyword in ("行业", "赛道", "市场", "渗透率")):
            return "industry"
        return "enterprise"

    def build_agent_plan(
        self,
        question: Optional[str] = None,
        task_type: Optional[str] = None,
        selected_agents: Optional[List[str]] = None,
    ) -> Dict:
        if selected_agents:
            filtered = [item for item in selected_agents if item in self._SUPPORTED_AGENTS]
            if filtered:
                return {
                    "task_type": task_type or "custom",
                    "selected_agents": filtered,
                    "strategy": "manual_override",
                }

        resolved_task = task_type or self.classify_question(question)
        planned_agents = self._TASK_MAPPING.get(resolved_task, self._TASK_MAPPING["enterprise"])
        return {
            "task_type": resolved_task,
            "selected_agents": planned_agents,
            "strategy": "question_driven",
        }

    async def run_analysis(
        self,
        stock_code: str,
        year: Optional[int] = None,
        question: Optional[str] = None,
        task_type: Optional[str] = None,
        selected_agents: Optional[List[str]] = None,
    ) -> Dict:
        plan = self.build_agent_plan(
            question=question,
            task_type=task_type,
            selected_agents=selected_agents,
        )

        result = await multi_agent.run_dynamic_analysis(
            stock_code=stock_code,
            year=year,
            selected_agents=plan["selected_agents"],
            task_type=plan["task_type"],
        )
        result["orchestration"] = plan
        return result


orchestrator_service = OrchestratorService()
