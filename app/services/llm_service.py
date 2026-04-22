import json
from typing import Optional, List, Dict
from openai import AsyncOpenAI
from app.core.config import settings

# 规范化 base_url，避免把具体接口路径误配置到 base_url
def _normalize_base_url(url: str) -> str:
    normalized = (url or "").strip().rstrip("/")
    suffix = "/chat/completions"
    # 有些配置会把完整接口地址写成 base_url，SDK 会再拼接一次 /chat/completions 导致 404
    while normalized.endswith(suffix):
        normalized = normalized[: -len(suffix)].rstrip("/")
    return normalized


# 初始化异步OpenAI客户端（兼容通义千问、文心一言等）
client = AsyncOpenAI(
    base_url=_normalize_base_url(settings.LLM_BASE_URL),
    api_key=settings.LLM_API_KEY,
)


class LLMService:
    def __init__(self):
        self.model = settings.LLM_MODEL_NAME
        self.embedding_model = settings.EMBEDDING_MODEL_NAME

    # 生成文本嵌入向量
    async def create_embedding(self, text: str) -> List[float]:
        response = await client.embeddings.create(input=text, model=self.embedding_model)
        return response.data[0].embedding

    # 通用大模型对话
    async def chat_completion(
            self,
            prompt: str,
            system_prompt: str = "你是专业的企业运营分析与决策支持智能体，具备财务、企业管理、行业分析专业能力，回答精准、严谨、有条理。",
            temperature: float = 0.3,
            stream: bool = False
    ):
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt}
        ]
        response = await client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
            stream=stream
        )
        return response

    # 自然语言转SQL
    async def nl2sql(
            self,
            query: str,
            table_schemas: str,
            industry: Optional[str] = None,
            user_role: Optional[str] = None
    ) -> str:
        system_prompt = f"""
你是专业的SQL生成专家，将用户自然语言查询转换为标准PostgreSQL SQL语句。
【数据库表结构】
{table_schemas}
【规则】
1. 只输出可直接执行的SQL语句，无任何解释、注释、markdown格式
2. 严格匹配表结构，字段名、表名完全一致
3. 仅生成SELECT查询语句，禁止修改、删除数据的操作
4. 针对用户角色{user_role}，仅返回该角色有权限查看的数据
5. 所属行业{industry}，优先使用该行业的指标计算逻辑
"""
        response = await self.chat_completion(prompt=query, system_prompt=system_prompt, temperature=0.1)
        sql = response.choices[0].message.content.strip()
        if sql.startswith("```sql"):
            sql = sql.replace("```sql", "").replace("```", "").strip()
        return sql

    # 企业运营评估
    async def enterprise_operation_analysis(
            self,
            enterprise_base_info: Dict,
            financial_data: List[Dict],
            operation_data: List[Dict],
            industry_avg_data: Dict,
            industry: str
    ) -> Dict:
        prompt = f"""
【企业基础信息】
{json.dumps(enterprise_base_info, ensure_ascii=False, indent=2)}
【企业财务数据】
{json.dumps(financial_data, ensure_ascii=False, indent=2)}
【企业运营数据】
{json.dumps(operation_data, ensure_ascii=False, indent=2)}
【{industry}行业平均指标】
{json.dumps(industry_avg_data, ensure_ascii=False, indent=2)}

完成以下分析，严格按JSON格式输出：
1. 从财务健康度、盈利能力、运营能力、偿债能力、成长能力5个维度，100分制评分，每个维度给出评分和依据
2. 对比行业均值，分析企业核心竞争优势
3. 诊断企业运营核心问题与潜在风险
4. 给出针对性战略优化与运营改进建议

输出JSON结构：
{{
    "total_score": 总评分,
    "dimension_scores": {{
        "financial_health": {{"score": 评分, "basis": "评分依据"}},
        "profitability": {{"score": 评分, "basis": "评分依据"}},
        "operation_ability": {{"score": 评分, "basis": "评分依据"}},
        "solvency": {{"score": 评分, "basis": "评分依据"}},
        "growth_ability": {{"score": 评分, "basis": "评分依据"}}
    }},
    "core_advantages": ["优势1", "优势2"],
    "existing_problems": ["问题1", "问题2"],
    "improvement_suggestions": ["建议1", "建议2"]
}}
"""
        response = await self.chat_completion(prompt=prompt, temperature=0.3)
        content = response.choices[0].message.content.strip()
        if content.startswith("```json"):
            content = content.replace("```json", "").replace("```", "").strip()
        return json.loads(content)

    # 风险与机会洞察
    async def risk_and_opportunity_insight(
            self,
            enterprise_data: Dict,
            industry_data: Dict,
            market_data: Dict,
            knowledge_docs: List[str]
    ) -> Dict:
        prompt = f"""
【企业全量数据】
{json.dumps(enterprise_data, ensure_ascii=False, indent=2)}
【行业数据】
{json.dumps(industry_data, ensure_ascii=False, indent=2)}
【宏观市场数据】
{json.dumps(market_data, ensure_ascii=False, indent=2)}
【相关研报/行业报告】
{json.dumps(knowledge_docs, ensure_ascii=False, indent=2)}

完成以下分析，严格按JSON格式输出：
1. 识别企业潜在风险，分为财务、经营、合规、市场4类，每类给出风险等级、描述、触发信号、应对建议
2. 挖掘企业价值机会，分为业绩增长、市场拓展、行业红利、效率提升4类，每类给出机会描述、价值空间、落地建议
3. 给出未来1-3年行业趋势预判与企业应对策略

输出JSON结构：
{{
    "potential_risks": [{{"risk_type": "类型", "risk_level": "低/中/高/极高", "risk_desc": "描述", "trigger_signal": "触发信号", "suggestion": "建议"}}],
    "value_opportunities": [{{"opportunity_type": "类型", "opportunity_desc": "描述", "value_space": "价值空间", "suggestion": "落地建议"}}],
    "industry_trend_forecast": ["趋势1", "趋势2"],
    "enterprise_strategy": ["策略1", "策略2"]
}}
"""
        response = await self.chat_completion(prompt=prompt, temperature=0.4)
        content = response.choices[0].message.content.strip()
        if content.startswith("```json"):
            content = content.replace("```json", "").replace("```", "").strip()
        return json.loads(content)

    # 定制化报告生成
    async def generate_custom_report(
            self,
            report_type: str,
            report_name: str,
            enterprise_data: List[Dict],
            industry_data: Dict,
            analysis_result: Dict,
            risk_insight: Dict,
            user_role: str
    ) -> Dict:
        role_prompt = {
            "investor": "面向投资者的投资分析专家，重点关注企业投资价值、风险、增长潜力，给出明确投资建议",
            "enterprise_admin": "面向企业管理者的运营专家，重点关注运营问题、行业对标、战略优化，给出可落地改进方案",
            "regulator": "面向监管机构的风控专家，重点关注合规风险、市场异常、系统性风险，给出监管建议"
        }
        system_prompt = role_prompt.get(user_role, "专业企业分析报告撰写专家")

        prompt = f"""
【报告信息】
名称：{report_name}
类型：{report_type}
用户角色：{user_role}
【企业数据】
{json.dumps(enterprise_data, ensure_ascii=False, indent=2)}
【行业数据】
{json.dumps(industry_data, ensure_ascii=False, indent=2)}
【运营评估结果】
{json.dumps(analysis_result, ensure_ascii=False, indent=2)}
【风险与机会洞察】
{json.dumps(risk_insight, ensure_ascii=False, indent=2)}

完成报告撰写，严格按JSON格式输出：
1. 结构完整：报告摘要、核心分析、风险与机会、决策建议、信息来源说明
2. 针对用户角色突出核心内容，归因分析，追溯数据来源，提升可信度
3. 语言专业严谨，符合行业报告规范

输出JSON结构：
{{
    "report_name": "报告名称",
    "report_summary": "300字以内摘要",
    "report_content": "完整报告内容，markdown格式",
    "decision_suggestion": "分点决策建议",
    "source_trace": [{{"source_name": "来源名称", "source_desc": "来源说明", "data_range": "数据范围"}}]
}}
"""
        response = await self.chat_completion(prompt=prompt, system_prompt=system_prompt, temperature=0.3)
        content = response.choices[0].message.content.strip()
        if content.startswith("```json"):
            content = content.replace("```json", "").replace("```", "").strip()
        return json.loads(content)


llm_service = LLMService()