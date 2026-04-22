"""
多Agent协作流 - 信用/行研/风控/投研/首席分析师
基于 llm_service 实现多角色协同分析
"""
import json
import logging
import re
from typing import Dict, List, Optional
from app.services.llm_service import llm_service
from app.services.indicator_service import indicator_service
from app.services.scoring_service import scoring_service

logger = logging.getLogger(__name__)


def _safe_json_parse(text: str) -> Optional[Dict]:
    """安全解析 JSON，带错误处理"""
    if not text:
        return None
    text = text.strip()
    # 移除 markdown 代码块
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```\s*$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        logger.error(f"JSON 解析失败: {str(e)[:100]}, 原始文本: {text[:200]}")
        return None


class BaseAgent:
    """Agent基类"""

    def __init__(self, name: str, role: str, task: str):
        self.name = name
        self.role = role
        self.task = task

    async def analyze(self, enterprise_data: Dict, context: Dict) -> Dict:
        """子类实现具体分析逻辑"""
        raise NotImplementedError

    async def llm_call(self, prompt: str, system_hint: str = "") -> str:
        """调用LLM的通用方法"""
        system = system_hint or self.role
        response = await llm_service.chat_completion(prompt=prompt, system_prompt=system, temperature=0.3)
        return response.choices[0].message.content


class CreditAnalystAgent(BaseAgent):
    """信用分析师Agent"""

    def __init__(self):
        super().__init__(
            name="信用分析师",
            role="你是一位资深信用分析师，专注于企业偿债能力和信用状况评估。",
            task="评估企业信用等级和违约风险"
        )

    async def analyze(self, enterprise_data: Dict, context: Dict) -> Dict:
        ind = enterprise_data.get("indicators", {})
        fh = ind.get("financial_health", {})
        lr = ind.get("legal_risk", {})

        prompt = f"""
基于以下数据，分析企业信用状况：

企业：{enterprise_data.get('enterprise_name')}
财务数据：流动比率={fh.get('current_ratio')}, 速动比率={fh.get('quick_ratio')}, 现金流覆盖={fh.get('cashflow_coverage')}
法律数据：被执行比例={lr.get('execution_ratio')}, 失信次数={lr.get('dishonest_count')}, 商票逾期={lr.get('commercial_paper_default')}

请从以下维度分析（输出JSON）：
1. 信用等级（AAA/AA/A/BBB/BB/B/CCC/CC/C/D）
2. 违约概率评估（低/中/高）
3. 主要信用风险点
4. 历史信用记录摘要

输出格式：{{"credit_rating": "AA", "default_prob": "低", "risk_points": ["..."], "history_summary": "..."}}
"""
        try:
            text = await self.llm_call(prompt)
            data = _safe_json_parse(text)
            if data is None:
                return {"error": "响应格式解析失败", "raw": text[:500]}
            return data
        except Exception as e:
            logger.error(f"Agent调用失败: {str(e)}")
            return {"error": str(e)}


class IndustryResearchAgent(BaseAgent):
    """行业研究员Agent"""

    def __init__(self):
        super().__init__(
            name="行业研究员",
            role="你是一位汽车行业研究员，专注于新能源汽车市场分析和行业趋势。",
            task="分析企业行业地位和竞争格局"
        )

    async def analyze(self, enterprise_data: Dict, context: Dict) -> Dict:
        ind = enterprise_data.get("indicators", {})
        ip = ind.get("industry_position", {})

        prompt = f"""
基于以下数据，分析企业在汽车行业中的地位：

企业：{enterprise_data.get('enterprise_name')}
行业数据：NEV渗透率={ip.get('nev_penetration')}, NEV差距={ip.get('nev_gap')}, 产销偏差={ip.get('sales_deviation_rate')}, 单车营收={ip.get('revenue_per_vehicle')}

请从以下维度分析（输出JSON）：
1. 行业地位评级（领先/主流/落后）
2. 核心竞争优势
3. 主要竞争劣势
4. 市场份额评估

输出格式：{{"position_rating": "领先", "advantages": ["..."], "disadvantages": ["..."], "market_share": "..."}}
"""
        try:
            text = await self.llm_call(prompt)
            data = _safe_json_parse(text)
            if data is None:
                return {"error": "响应格式解析失败", "raw": text[:500]}
            return data
        except Exception as e:
            logger.error(f"Agent调用失败: {str(e)}")
            return {"error": str(e)}


class RiskControlAgent(BaseAgent):
    """风控分析师Agent"""

    def __init__(self):
        super().__init__(
            name="风控分析师",
            role="你是一位资深风控分析师，专注于企业运营风险识别和预警。",
            task="识别企业运营风险和预警信号"
        )

    async def analyze(self, enterprise_data: Dict, context: Dict) -> Dict:
        ind = enterprise_data.get("indicators", {})
        op = ind.get("operation", {})
        fh = ind.get("financial_health", {})
        overall = enterprise_data.get("overall", {})

        prompt = f"""
基于以下数据，识别企业运营风险：

企业：{enterprise_data.get('enterprise_name')}
财务：资产周转率={fh.get('asset_turnover')}, 存货周转率={fh.get('inventory_turnover')}
运营：研发资本化率={op.get('rd_capitalization_ratio')}, 自由现金流={op.get('free_cashflow')}, 对外担保比例={op.get('guarantee_ratio')}, 召回密度={op.get('recall_density')}
风险评估：{overall.get('risk_level_color')}级，预警项={overall.get('key_warnings', [])}

请从以下维度分析（输出JSON）：
1. 风险雷达图得分（财务/经营/合规/市场各0-100）
2. 重大风险项（高危+触发条件）
3. 早期预警信号
4. 风险传导路径

输出格式：{{"risk_radar": {{"financial": 80, "operation": 70, "compliance": 90, "market": 60}}, "critical_risks": ["..."], "early_warnings": ["..."], "transmission_path": "..."}}
"""
        try:
            text = await self.llm_call(prompt)
            data = _safe_json_parse(text)
            if data is None:
                return {"error": "响应格式解析失败", "raw": text[:500]}
            return data
        except Exception as e:
            logger.error(f"Agent调用失败: {str(e)}")
            return {"error": str(e)}


class InvestmentResearchAgent(BaseAgent):
    """投研分析师Agent"""

    def __init__(self):
        super().__init__(
            name="投研分析师",
            role="你是一位投资分析师，专注于企业投资价值和成长性评估。",
            task="评估企业投资价值和成长潜力"
        )

    async def analyze(self, enterprise_data: Dict, context: Dict) -> Dict:
        ind = enterprise_data.get("indicators", {})
        fh = ind.get("financial_health", {})
        ip = ind.get("industry_position", {})

        prompt = f"""
基于以下数据，评估企业投资价值：

企业：{enterprise_data.get('enterprise_name')}
财务：ROE={fh.get('roe')}, 营业利润率={fh.get('operating_profit_margin')}, 资产增长率={fh.get('asset_growth') if 'asset_growth' in fh else 'N/A'}, 营收增长率={fh.get('revenue_growth') if 'revenue_growth' in fh else 'N/A'}
行业：NEV渗透率={ip.get('nev_penetration')}, NEV差距={ip.get('nev_gap')}, 单车营收={ip.get('revenue_per_vehicle')}

请从以下维度分析（输出JSON）：
1. 投资评级（强烈推荐/推荐/中性/回避）
2. 估值水平（低估/合理/高估）
3. 成长性评估（高增长/稳定/放缓）
4. 核心投资逻辑
5. 主要风险因素

输出格式：{{"investment_rating": "推荐", "valuation": "合理", "growth": "高增长", "investment_logic": ["..."], "risk_factors": ["..."]}}
"""
        try:
            text = await self.llm_call(prompt)
            data = _safe_json_parse(text)
            if data is None:
                return {"error": "响应格式解析失败", "raw": text[:500]}
            return data
        except Exception as e:
            logger.error(f"Agent调用失败: {str(e)}")
            return {"error": str(e)}


class ChiefAnalystAgent(BaseAgent):
    """首席分析师Agent - 汇总所有Agent结果"""

    def __init__(self):
        super().__init__(
            name="首席分析师",
            role="你是一位首席分析师，整合各方观点，输出最终投资建议。",
            task="汇总各Agent分析，输出最终决策建议"
        )

    async def analyze(self, enterprise_data: Dict, context: Dict) -> Dict:
        sub_results = context.get("sub_agent_results", {})

        prompt = f"""
你是首席分析师，整合以下多Agent分析结果，给出最终建议：

企业：{enterprise_data.get('enterprise_name')}
综合评分：{context.get('total_score')}分，{context.get('grade')}级

信用分析：{json.dumps(sub_results.get('credit'), ensure_ascii=False, indent=2) if sub_results.get('credit') else 'N/A'}
行研分析：{json.dumps(sub_results.get('industry'), ensure_ascii=False, indent=2) if sub_results.get('industry') else 'N/A'}
风控分析：{json.dumps(sub_results.get('risk'), ensure_ascii=False, indent=2) if sub_results.get('risk') else 'N/A'}
投研分析：{json.dumps(sub_results.get('investment'), ensure_ascii=False, indent=2) if sub_results.get('investment') else 'N/A'}

请输出最终分析报告（JSON格式）：
{{
    "executive_summary": "1-2段执行摘要",
    "overall_rating": "A/B/C/D",
    "key_findings": ["核心发现1", "核心发现2", ...],
    "investment_decision": "强烈推荐/推荐/中性/回避",
    "action_items": ["行动项1", "行动项2", ...],
    "confidence_level": "高/中/低",
    "next_review_date": "YYYY-MM-DD"
}}
"""
        try:
            text = await self.llm_call(prompt)
            data = _safe_json_parse(text)
            if data is None:
                return {"error": "响应格式解析失败", "raw": text[:500]}
            return data
        except Exception as e:
            logger.error(f"Agent调用失败: {str(e)}")
            return {"error": str(e)}


class MultiAgentCoordinator:
    """
    多Agent协调器 - 管理Agent协作流程
    模式：串行（信用→行研→风控→投研→首席汇总）
    """

    def __init__(self):
        self.agents = {
            "credit": CreditAnalystAgent(),
            "industry": IndustryResearchAgent(),
            "risk": RiskControlAgent(),
            "investment": InvestmentResearchAgent(),
            "chief": ChiefAnalystAgent(),
        }

    async def _run_sub_agents(self, ent_data: Dict, selected_agents: List[str]) -> Dict:
        """按给定Agent列表并发执行。"""
        import asyncio

        sub_tasks = {
            key: self.agents[key].analyze(ent_data, {})
            for key in selected_agents
            if key in self.agents and key != "chief"
        }

        semaphore = asyncio.Semaphore(2)

        async def _run_with_limit(task):
            async with semaphore:
                return await task

        sub_results = {}
        limited_tasks = [_run_with_limit(task) for task in sub_tasks.values()]
        completed = await asyncio.gather(*limited_tasks, return_exceptions=True)
        for key, result in zip(sub_tasks.keys(), completed):
            if isinstance(result, Exception):
                sub_results[key] = {"error": str(result)}
            else:
                sub_results[key] = result
        return sub_results

    async def run_dynamic_analysis(
        self,
        stock_code: str,
        year: Optional[int] = None,
        selected_agents: Optional[List[str]] = None,
        task_type: Optional[str] = None,
    ) -> Dict:
        """
        运行任务驱动分析流程：按计划动态调度子Agent，再由Chief汇总。
        """
        ent_data = indicator_service.get_enterprise_indicators(stock_code, year=year)
        if ent_data is None:
            return {"error": f"未找到股票代码 {stock_code} 的数据"}

        score_data = scoring_service.score_enterprise(stock_code, year=year)
        planned_agents = selected_agents or ["credit", "industry", "risk", "investment"]
        sub_results = await self._run_sub_agents(ent_data, planned_agents)

        context = {
            "sub_agent_results": sub_results,
            "total_score": score_data.get("total_score") if score_data else None,
            "grade": score_data.get("grade") if score_data else None,
        }
        chief_result = await self.agents["chief"].analyze(ent_data, context)

        return {
            "stock_code": ent_data["stock_code"],
            "enterprise_name": ent_data["enterprise_name"],
            "report_date": ent_data["report_date"],
            "task_type": task_type or "enterprise",
            "selected_agents": planned_agents,
            "scoring": score_data,
            "sub_agents": sub_results,
            "chief_summary": chief_result,
        }

    async def run_full_analysis(
        self,
        stock_code: str,
        year: Optional[int] = None
    ) -> Dict:
        """
        运行完整多Agent分析流程
        """
        return await self.run_dynamic_analysis(
            stock_code=stock_code,
            year=year,
            selected_agents=["credit", "industry", "risk", "investment"],
            task_type="fixed_pipeline",
        )


# 全局实例
multi_agent = MultiAgentCoordinator()
