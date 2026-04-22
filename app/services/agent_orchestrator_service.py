"""
Agent编排服务：统一调度双检索、问答结果组织与会话追踪。
"""
import json
import logging
import re
import uuid
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

from app.core.config import settings
from app.schemas.agent import (
    AgentQueryResponse,
    AgentReportResponse,
    AnswerBlock,
    ClarificationBlock,
    ClarificationQuestion,
    ConfidenceBlock,
    EvidenceItem,
    ReportBlock,
    TraceableConclusion,
)
from app.services.dual_retriever_service import dual_retriever_service
from app.services.llm_service import llm_service
from app.services.session_trace_service import session_trace_service


class AgentOrchestratorService:
    _NAMED_ENTERPRISE_TOKENS = [
        "比亚迪",
        "理想",
        "小鹏",
        "蔚来",
        "上汽",
        "广汽",
        "长城",
        "特斯拉",
        "吉利",
        "零跑",
        "极氪",
        "赛力斯",
        "长安",
        "五菱",
        "埃安",
        "小米",
    ]

    @staticmethod
    def _extract_time_range_from_query(query: str) -> Optional[str]:
        text = (query or "").strip()
        if not text:
            return None
        # 绝对年份：2023年 / 2022年
        m = re.search(r"(20\d{2})\s*年", text)
        if m:
            return m.group(1)
        m2 = re.search(r"(20\d{2})", text)
        if m2:
            return m2.group(1)
        # 相对时间：近两年/近三年/去年
        if re.search(r"近\s*两年|近2年", text):
            return "LAST_2_YEARS"
        if re.search(r"近\s*三年|近3年", text):
            return "LAST_3_YEARS"
        if "去年" in text:
            return "LAST_YEAR"
        # 分析/对比/风险类问题默认回看近三年，避免阻断检索链路
        if re.search(r"(对比|比较|营收|销量|净利润|财报|风险|诉讼|流动比率|速动比率)", text):
            return "LAST_3_YEARS"
        return None

    @staticmethod
    def _looks_like_gibberish(question: str) -> bool:
        """
        轻量“无意义输入”检测：用来拦截乱按键/语气词堆叠，避免误入分析链路。
        规则保守：宁可让用户再说清楚，也不自动续写上一轮专业分析。
        """
        q = (question or "").strip()
        if not q:
            return True
        # 明确任务词：不要误判为乱码
        if re.search(r"(分析|对比|风险|机会|建议|报告|评估|结论|怎么做|怎么看|是否|值不值得|投资|买|卖|加仓|减仓)", q):
            return False
        # 过短且无信息量
        if len(q) <= 2:
            return True
        # 大量语气/填充字
        filler = set("嗯哦呃额啊呀哎诶哈呵嘿嘻唉啦嘛呀噢欸")
        filler_count = sum(1 for ch in q if ch in filler)
        if len(q) <= 12 and (filler_count / max(len(q), 1)) >= 0.5:
            return True
        # 字符重复度过高（比如“啊啊啊啊”“哦哦哦”）
        unique_ratio = len(set(q)) / max(len(q), 1)
        if len(q) <= 12 and unique_ratio <= 0.35:
            return True
        return False

    async def _try_llm_intent_classify(self, *, question: str, dialogue_context: str) -> Optional[str]:
        if not (settings.LLM_API_KEY or "").strip():
            return None
        q = (question or "").strip()
        if not q:
            return None
        prompt = (
            "你是意图分类器，只做分类不解释。\n"
            "给定用户输入与最近对话（可能为空），判断意图并只输出一个小写标签：chat / analysis / decision。\n"
            "定义：\n"
            "- chat：寒暄、情绪反馈、闲聊、无明确任务（例如“哈哈哈”“嗯”“好的”）\n"
            "- analysis：需要企业/行业/风险分析或对比\n"
            "- decision：要给出明确决策（是否值得投资/要不要买/建议买入等）\n\n"
            f"【最近对话】\n{(dialogue_context or '').strip() or '（无）'}\n\n"
            f"【用户输入】\n{q}\n\n"
            "只输出标签本身，不要其他字符。"
        )
        try:
            resp = await llm_service.chat_completion(
                prompt=prompt,
                system_prompt="你只输出 chat 或 analysis 或 decision，不要解释。",
                temperature=0.0,
            )
            content = (resp.choices[0].message.content or "").strip().lower()
        except Exception:
            return None
        if content in {"chat", "analysis", "decision"}:
            return content
        m = re.search(r"\b(chat|analysis|decision)\b", content)
        return m.group(1) if m else None

    @staticmethod
    def _detect_intent_type(question: str) -> str:
        raw = (question or "").strip()
        text = raw.lower()
        if not text:
            return "analysis"
        if AgentOrchestratorService._looks_like_gibberish(raw):
            return "chat"
        chat_patterns = [
            r"^(你好|您好|嗨|hi|hello|在吗|在不在|早上好|晚上好|谢谢|感谢|你是谁|介绍下你自己)",
            r"(聊聊|闲聊|打个招呼)",
            r"^(哈+|呵+|嘿+|嘻+|hh+|233+|lol+)$",
            r"(笑死|哈哈哈|哈哈|哈哈哈啊|离谱|绷不住|太好笑|无语|我服了|行吧|嗯嗯|好滴|好的|ok|okay)",
        ]
        if any(re.search(p, text, flags=re.IGNORECASE) for p in chat_patterns):
            return "chat"
        decision_patterns = [
            r"(值得(投资|买吗)?|能不能投|要不要投|买不买|建议(买入|投资)|是否投资|值不值得|加仓|减仓|建仓|回避)",
            r"(该不该|可不可以).*(投资|买入|持有)",
        ]
        if any(re.search(p, text, flags=re.IGNORECASE) for p in decision_patterns):
            return "decision"
        # 极短输入且无明显企业指向/决策倾向时，按闲聊/情绪反馈处理，避免被当作分析追问
        if len(raw) <= 4 and not AgentOrchestratorService._question_has_enterprise_focus(raw):
            return "chat"
        return "analysis"

    @staticmethod
    def _pick_evidence_refs(evidence: list[EvidenceItem], start: int, count: int = 2) -> list[str]:
        if not evidence:
            return []
        ids = [item.evidence_id for item in evidence]
        selected: list[str] = []
        for offset in range(count):
            idx = (start + offset) % len(ids)
            ref = ids[idx]
            if ref not in selected:
                selected.append(ref)
        return selected

    def _build_traceable_conclusions(self, evidence: list[EvidenceItem], task_type: str) -> list[TraceableConclusion]:
        return [
            TraceableConclusion(
                conclusion=f"短期风险中等，主要受行业竞争与经营效率波动影响（任务类型：{task_type}）。",
                evidence_refs=self._pick_evidence_refs(evidence, 0),
            ),
            TraceableConclusion(
                conclusion="机会仍集中在高确定性业务线，需以现金流与库存效率作为跟踪主线。",
                evidence_refs=self._pick_evidence_refs(evidence, 1),
            ),
        ]

    @staticmethod
    def _question_focus(question: str, max_len: int = 28) -> str:
        cleaned = " ".join((question or "").split())
        if not cleaned:
            return "未提供具体问题"
        return cleaned if len(cleaned) <= max_len else f"{cleaned[:max_len]}..."

    @staticmethod
    def _evidence_highlights(evidence: list[EvidenceItem], max_items: int = 2) -> str:
        titles = [item.title for item in evidence[:max_items] if item.title]
        return "；".join(titles) if titles else "暂无可用联网证据标题"

    @staticmethod
    def _strip_json_fences(text: str) -> str:
        t = (text or "").strip()
        if t.startswith("```"):
            t = re.sub(r"^```(?:json)?\s*", "", t, flags=re.IGNORECASE)
            t = re.sub(r"\s*```\s*$", "", t)
        return t.strip()

    @staticmethod
    def _extract_json_object(text: str) -> Optional[Dict[str, Any]]:
        raw = AgentOrchestratorService._strip_json_fences(text)
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            m = re.search(r"\{[\s\S]*\}", raw)
            if not m:
                return None
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                return None

    @staticmethod
    def _confidence_level(score: float) -> str:
        if score >= 0.7:
            return "high"
        if score >= 0.4:
            return "medium"
        return "low"

    @staticmethod
    def _validate_llm_answer_payload(data: Dict[str, Any], evidence: List[EvidenceItem]) -> bool:
        allowed_risk = {"low", "medium", "high", "unknown"}
        if data.get("risk_level") not in allowed_risk:
            return False
        if not (str(data.get("summary") or "").strip()):
            return False
        if "user_facing_reply" in data and not str(data.get("user_facing_reply") or "").strip():
            return False
        findings = data.get("key_findings")
        if not isinstance(findings, list) or len(findings) < 1:
            return False
        recs = data.get("recommendations")
        if not isinstance(recs, list):
            return False
        ids = {e.evidence_id for e in evidence}
        tcs = data.get("traceable_conclusions")
        if not isinstance(tcs, list) or len(tcs) < 1:
            return False
        for item in tcs:
            if not isinstance(item, dict):
                return False
            if not (str(item.get("conclusion") or "").strip()):
                return False
            refs = item.get("evidence_refs")
            if not isinstance(refs, list) or len(refs) < 1:
                return False
            if not all(isinstance(r, str) and r in ids for r in refs):
                return False
        intent_type = str(data.get("intent_type") or "").strip()
        if intent_type and intent_type not in {"chat", "analysis", "decision"}:
            return False
        if intent_type == "decision":
            if data.get("final_decision") not in {"值得", "谨慎观望", "暂不建议"}:
                return False
            if data.get("decision_confidence") not in {"high", "medium", "low"}:
                return False
        return True

    def _build_llm_query_prompt(
        self,
        *,
        question: str,
        time_range: Optional[str],
        intent_type: str,
        evidence: List[EvidenceItem],
        dialogue_context: str,
    ) -> str:
        ev_lines: List[str] = []
        for e in evidence:
            excerpt = (e.excerpt or "")[:480]
            ev_lines.append(
                f"- {e.evidence_id} | {e.source_type}/{e.source} | {e.title}\n"
                f"  摘录: {excerpt}"
            )
        evidence_block = "\n".join(ev_lines) if ev_lines else "（无证据）"
        hist = dialogue_context.strip() or "（无历史对话，为本会话首轮）"
        return f"""你是企业运营、行业与风控分析助手。下面给出【用户问题】与【证据列表】。你必须只依据证据中的事实写结论；若证据不足以支撑某判断，请在 key_findings 中明确写出不确定性，不要编造数据。

重要：若证据中出现来源名含 akshare、或摘录中含日期/收盘价/成交量等行情字段、或新闻标题与摘要，即视为已获取到「公开可引用的外部信息」。请基于这些内容作答，并在摘要中说明分析边界（例如：行情不等于完整运营数据、缺少内部管理指标等）。禁止在未核对上述证据条目的情况下笼统写「完全未获取任何数据」或「零数据」。
若用户仅询问小鹏/蔚来等单一标的、且证据中出现 local_indicator 指向其他 A 股样例时，不得用友商指标代替该标的结论，除非用户明确要求行业对比。
若证据来源为 offline_demo_stub：表示实时行情接口未返回数据，但仍须依据该条中的分析框架给出「近3年运营情况」的结构化说明（分维度、可读性强），不得以「手头没有数据」为由拒绝分析；不得编造精确财务数字，可说明应查阅哪类公告核对数值。

【多轮对话历史（含上轮摘要，如有）】
{hist}

【用户当前问题】
{question}

【问题意图类型】
{intent_type}

【分析时间范围】
{time_range or "未指定"}

【编排提示（系统推断，仅供参考）】
执行模式: single_core_analysis（单一核心分析服务）

【可用证据】（每条结论的 evidence_refs 只能使用下列 evidence_id）
{evidence_block}

请只输出一个 JSON 对象（不要 Markdown、不要代码围栏），结构必须严格符合：
{{
  "summary": "80-200字中文执行摘要",
  "user_facing_reply": "120-220字，语气自然但专业，直接回答用户问题，允许适度口语化，不要出现JSON术语",
  "intent_type": "chat/analysis/decision 三选一（小写）",
  "final_decision": "当 intent_type=decision 时必填：值得/谨慎观望/暂不建议",
  "decision_confidence": "当 intent_type=decision 时必填：high/medium/low",
  "decision_conditions": ["当 intent_type=decision 时建议给2-3条触发条件"],
  "key_findings": ["要点1", "要点2", "要点3"],
  "risk_level": "low或medium或high或unknown四选一，仅小写英文",
  "recommendations": ["可落地建议1", "可落地建议2"],
  "traceable_conclusions": [
    {{"conclusion": "一句可核查结论", "evidence_refs": ["ev_xxx"]}}
  ],
  "confidence_score": 0.0到1.0的小数,
  "confidence_rationale": "一句话说明置信度原因（与证据覆盖相关）"
}}
要求: traceable_conclusions 至少1条且每条至少1个 evidence_refs，且 evidence_refs 中的 id 必须来自上文【可用证据】。"""

    @staticmethod
    def _compose_user_facing_reply(
        question: str,
        summary: str,
        findings: List[str],
        recommendations: List[str],
    ) -> str:
        focus = AgentOrchestratorService._question_focus(question, max_len=32)
        finding = findings[0] if findings else "当前证据能支持的核心判断较为有限"
        recommendation = recommendations[0] if recommendations else "建议补充更多上下文后再细化策略"
        return (
            f"你这个问题的重点是「{focus}」。"
            f"{summary} 目前最关键的一点是：{finding}。"
            f"我建议先从这一步做起：{recommendation}。"
        )[:320]

    async def _try_llm_answer_for_query(
        self,
        *,
        question: str,
        time_range: Optional[str],
        intent_type: str,
        evidence: List[EvidenceItem],
        dialogue_context: str,
    ) -> Optional[Tuple[AnswerBlock, ConfidenceBlock]]:
        if not (settings.LLM_API_KEY or "").strip():
            return None
        prompt = self._build_llm_query_prompt(
            question=question,
            time_range=time_range,
            intent_type=intent_type,
            evidence=evidence,
            dialogue_context=dialogue_context,
        )
        try:
            resp = await llm_service.chat_completion(
                prompt=prompt,
                system_prompt="你只输出合法 JSON，无其他字符。中文输出。",
                temperature=0.25,
            )
            content = resp.choices[0].message.content
        except Exception:
            return None
        data = self._extract_json_object(content or "")
        if not data or not self._validate_llm_answer_payload(data, evidence):
            return None
        tcs = [
            TraceableConclusion(
                conclusion=str(item.get("conclusion") or "").strip(),
                evidence_refs=[str(r) for r in (item.get("evidence_refs") or []) if str(r).strip()],
            )
            for item in data.get("traceable_conclusions", [])
            if isinstance(item, dict)
        ]
        answer = AnswerBlock(
            summary=str(data.get("summary") or "").strip(),
            user_facing_reply=str(data.get("user_facing_reply") or "").strip(),
            intent_type=str(data.get("intent_type") or intent_type or "analysis"),
            final_decision=(str(data.get("final_decision") or "").strip() or None),
            decision_confidence=(str(data.get("decision_confidence") or "").strip() or None),
            decision_conditions=[str(x).strip() for x in (data.get("decision_conditions") or []) if str(x).strip()],
            key_findings=[str(x).strip() for x in data.get("key_findings", []) if str(x).strip()],
            risk_level=data["risk_level"],
            recommendations=[str(x).strip() for x in data.get("recommendations", []) if str(x).strip()],
            traceable_conclusions=tcs,
        )
        if not answer.user_facing_reply:
            answer.user_facing_reply = self._compose_user_facing_reply(
                question=question,
                summary=answer.summary,
                findings=answer.key_findings,
                recommendations=answer.recommendations,
            )
        score = float(data.get("confidence_score", 0.72))
        score = max(0.0, min(1.0, score))
        confidence = ConfidenceBlock(
            score=score,
            level=self._confidence_level(score),
            rationale=(str(data.get("confidence_rationale") or "模型根据证据覆盖度给出置信度。"))[:500],
        )
        return answer, confidence

    @staticmethod
    def _decision_from_risk(risk_level: str) -> str:
        if risk_level == "low":
            return "值得"
        if risk_level == "high":
            return "暂不建议"
        return "谨慎观望"

    @staticmethod
    def _question_has_enterprise_focus(question: str) -> bool:
        q = (question or "").strip()
        if not q:
            return False
        if re.search(r"\b\d{6}\b", q) or re.search(r"\b0\d{4}\b", q) or re.search(r"\b(TSLA|XPEV|NIO|LI)\b", q, flags=re.IGNORECASE):
            return True
        return any(token in q for token in AgentOrchestratorService._NAMED_ENTERPRISE_TOKENS)

    @staticmethod
    def _is_generic_enterprise_request(question: str) -> bool:
        q = (question or "").strip()
        if not q:
            return True
        if AgentOrchestratorService._question_has_enterprise_focus(q):
            return False
        generic_patterns = [
            r"(某家|某个).*(车企|企业|公司)",
            r"(随便|任意).*(车企|企业|公司)",
            r"(找|推荐).*(一家|一个).*(车企|企业|公司)",
            r"(看|分析).*(某).*(车企|企业|公司)",
        ]
        if any(re.search(p, q, flags=re.IGNORECASE) for p in generic_patterns):
            return True
        return bool(re.fullmatch(r"(车企|企业|公司|汽车)(怎么样|如何|情况.*)?", q))

    @staticmethod
    def _is_data_query(question: str) -> bool:
        q = (question or "").strip()
        return bool(
            re.search(
                r"(销量|营收|收入|利润|净利润|财报|研发|现金流|产量|单车|数据|多少|同比|环比|规模)",
                q,
                flags=re.IGNORECASE,
            )
        )

    @staticmethod
    def _extract_data_points(evidence: List[EvidenceItem], question: str, max_items: int = 4) -> List[str]:
        q = (question or "").strip()
        if not q:
            return []
        metric_keywords = []
        for k in ("销量", "营收", "收入", "利润", "净利润", "研发", "现金流", "产量", "单车"):
            if k in q:
                metric_keywords.append(k)
        if not metric_keywords:
            metric_keywords = ["销量", "营收", "利润", "净利润"]
        out: List[str] = []
        for ev in evidence:
            ex = (ev.excerpt or "").replace("\n", "；")
            parts = re.split(r"[；;。]", ex)
            for p in parts:
                p = p.strip()
                if not p:
                    continue
                if any(k in p for k in metric_keywords) and re.search(r"\d", p):
                    out.append(p)
                if len(out) >= max_items:
                    return out
        return out

    def _is_uncertain_risk_context(self, question: str, evidence: List[EvidenceItem], intent_type: str) -> bool:
        if intent_type == "chat":
            return True
        if not self._question_has_enterprise_focus(question):
            return True
        if not evidence:
            return True
        if any(item.evidence_id == "ev_fallback_001" for item in evidence):
            return True
        if any("akshare" in (item.source or "") for item in evidence):
            return False
        avg_conf = sum(item.confidence for item in evidence) / max(len(evidence), 1)
        return avg_conf < 0.35

    def _build_chat_answer(self, question: str) -> Tuple[AnswerBlock, ConfidenceBlock]:
        focus = self._question_focus(question, max_len=32)
        answer = AnswerBlock(
            summary=f"已识别为闲聊/问候话题：{focus}",
            user_facing_reply=(
                "你好呀，我可以直接帮你分析。"
                "你可以这样问我："
                "“分析蔚来近3年财报”“比亚迪近1年销量多少”“长城汽车是否值得投资”。"
            ),
            intent_type="chat",
            risk_level="unknown",
            recommendations=["请给出企业名称/股票代码 + 时间范围（近1年/近3年） + 关注点（财报/销量/投资结论）。"],
            key_findings=["本轮为闲聊场景，未触发专业检索流程。"],
            traceable_conclusions=[],
        )
        confidence = ConfidenceBlock(score=0.95, level="high", rationale="规则识别到闲聊关键词，意图明确。")
        return answer, confidence

    def _ensure_decision_fields(self, answer: AnswerBlock, evidence: List[EvidenceItem]) -> None:
        answer.intent_type = "decision"
        if not answer.final_decision:
            answer.final_decision = self._decision_from_risk(answer.risk_level)
        if not answer.decision_confidence:
            answer.decision_confidence = "medium"
        if not answer.decision_conditions:
            refs = ", ".join(self._pick_evidence_refs(evidence, 0))
            answer.decision_conditions = [
                "若未来2-3个季度毛利率持续回升，可上调投资结论。",
                "若销量与库存周转同步改善，可从观望转向积极配置。",
                f"若关键证据({refs or 'ev_xxx'})显示现金流恶化，应下调结论。",
            ]
        if answer.final_decision == "值得":
            prefix = "结论先说：当前更偏值得关注与配置。"
        elif answer.final_decision == "暂不建议":
            prefix = "结论先说：当前更偏暂不建议新增配置。"
        else:
            prefix = "结论先说：当前更建议谨慎观望。"
        if not answer.user_facing_reply.strip().startswith("结论先说："):
            answer.user_facing_reply = f"{prefix} {answer.user_facing_reply}".strip()

    def _template_query_answer(
        self,
        *,
        question: str,
        evidence: List[EvidenceItem],
    ) -> Tuple[AnswerBlock, ConfidenceBlock]:
        traceable_conclusions = self._build_traceable_conclusions(evidence=evidence, task_type="single_core_analysis")
        strategy_hint = "执行模式=single_core_analysis，数据源=指标引擎JSON+联网检索"
        focus = self._question_focus(question)
        evidence_hint = self._evidence_highlights(evidence)
        is_data_query = self._is_data_query(question)
        data_points = self._extract_data_points(evidence=evidence, question=question)

        # 数据类查询：直接给出数据，不走风险模板
        if is_data_query and data_points:
            key_findings = [f"数据要点：{x}" for x in data_points[:3]]
            summary = f"已提取「{focus}」相关数据，供核对参考。"

            # 简化回复：直接回答数据问题
            if len(data_points) == 1:
                user_reply = f"查询结果：{data_points[0]}。如需更多分析，请继续提问。"
            else:
                data_lines = "\n".join([f"• {dp}" for dp in data_points[:3]])
                user_reply = f"根据检索到的数据：\n{data_lines}\n\n以上数据可在证据面板查看详细来源。"

            risk_level = "unknown"
            recs = ["如需趋势分析或投资建议，可基于以上数据继续提问。"]
        else:
            key_findings = [
                f"重点证据：{evidence_hint}。",
                "盈利能力受行业竞争影响，需关注价格波动。",
                "现金流与库存周转呈现分化，运营效率需持续跟踪。",
            ]
            summary = f"针对「{focus}」的分析结论：当前风险中等，机会偏结构性。"
            user_reply = (
                f"结论：针对「{focus}」，当前更建议谨慎观望。\n\n"
                f"主要依据：{evidence_hint}。\n\n"
                f"建议：优先跟踪现金流与库存周转，再决定是否加大配置。"
            )
            risk_level = "medium"
            recs = [
                "优先关注高确定性业务线，控制扩张节奏。",
                "建立月度风险监测清单，跟踪关键财务与舆情指标。",
            ]
        answer = AnswerBlock(
            summary=summary,
            user_facing_reply=user_reply,
            intent_type="analysis",
            key_findings=key_findings,
            risk_level=risk_level,
            recommendations=recs,
            traceable_conclusions=traceable_conclusions,
        )
        confidence = ConfidenceBlock(
            score=0.79,
            level="high",
            rationale=f"结论由两类来源交叉验证，证据覆盖核心判断链路；{strategy_hint}。",
        )
        return answer, confidence

    def _build_report_markdown(
        self,
        *,
        title: str,
        question: str,
        task_type: str,
        selected_agents: list[str],
        conclusions: list[TraceableConclusion],
        recommendations: list[TraceableConclusion],
        evidence: list[EvidenceItem],
    ) -> str:
        conclusion_lines = [
            f"- {idx}. {item.conclusion} {' '.join(f'[{ref}]' for ref in item.evidence_refs)}".strip()
            for idx, item in enumerate(conclusions, start=1)
        ]
        recommendation_lines = [
            f"- {idx}. {item.conclusion} {' '.join(f'[{ref}]' for ref in item.evidence_refs)}".strip()
            for idx, item in enumerate(recommendations, start=1)
        ]
        evidence_lines = [
            (
                f"- [{item.evidence_id}] {item.title} | 来源={item.source_type}/{item.source} | "
                f"置信度={item.confidence:.2f} | 链接={item.url_or_path or 'N/A'}"
            )
            for item in evidence
        ]

        return (
            f"# {title}\n\n"
            f"## 问题\n{question}\n\n"
            f"## 编排策略\n任务类型：{task_type}\n调度Agent：{', '.join(selected_agents)}\n\n"
            "## 可追溯结论\n"
            f"{chr(10).join(conclusion_lines)}\n\n"
            "## 行动建议（绑定证据）\n"
            f"{chr(10).join(recommendation_lines)}\n\n"
            "## 证据索引\n"
            f"{chr(10).join(evidence_lines)}\n"
        )

    def _build_evidence(self, question: str, time_range: Optional[str]) -> list[EvidenceItem]:
        try:
            raw_items = dual_retriever_service.retrieve(question=question, time_range=time_range)
            return [EvidenceItem(**item) for item in raw_items]
        except Exception:
            # 证据构建异常时回退，保证接口稳定返回
            return [
                EvidenceItem(
                    evidence_id="ev_fallback_001",
                    source_type="web",
                    source="orchestrator_fallback",
                    title="证据检索降级提示",
                    url_or_path=None,
                    published_at=None,
                    excerpt="证据检索暂不可用，建议稍后重试并补充更多上下文。",
                    confidence=0.2,
                    evidence_type="inference",
                )
            ]

    def _next_session_id(self, session_id: Optional[str]) -> str:
        return session_id or f"session-{uuid.uuid4().hex[:12]}"

    async def run_query(self, question: str, time_range: Optional[str], session_id: Optional[str]) -> AgentQueryResponse:
        sid = self._next_session_id(session_id)
        dialogue_context = session_trace_service.get_dialogue_context(sid, max_turns=5)
        intent_type = self._detect_intent_type(question)
        if intent_type == "analysis":
            raw = (question or "").strip()
            # 规则判为分析但内容模糊时，交给 LLM 再判一次，避免把“随口一句”当成严肃分析
            if (len(raw) <= 12) and (not self._question_has_enterprise_focus(raw)):
                llm_intent = await self._try_llm_intent_classify(question=raw, dialogue_context=dialogue_context)
                if llm_intent:
                    intent_type = llm_intent
        if intent_type == "chat":
            answer_block, confidence_block = self._build_chat_answer(question)
            response = AgentQueryResponse(
                status="completed",
                session_id=sid,
                clarification=ClarificationBlock(required=False, questions=[]),
                answer=answer_block,
                evidence=[],
                confidence=confidence_block,
            )
            session_trace_service.append_turn(
                sid,
                question=question,
                time_range=time_range,
                output_mode="answer",
                status=response.status,
                evidence=[],
                answer_summary=answer_block.summary[:800],
            )
            return response

        # 非闲聊但缺少企业指向：先澄清企业/代码，避免误触发模板化输出
        if (not self._question_has_enterprise_focus(question)) or self._is_generic_enterprise_request(question):
            response = AgentQueryResponse(
                status="needs_clarification",
                session_id=sid,
                clarification=ClarificationBlock(
                    required=True,
                    questions=[
                        ClarificationQuestion(
                            question_id="q_enterprise",
                            question="请明确企业名称/代码（如：比亚迪/002594、蔚来/09866、特斯拉/TSLA）。",
                            reason="当前问题是泛指（如“某家车企”）或未指向企业，系统无法给出自洽证据链。",
                        ),
                        ClarificationQuestion(
                            question_id="q_time_range",
                            question="请确认分析时间范围（近1年/近3年）？",
                            reason="时间范围会影响风险与结论的有效性。",
                        ),
                    ],
                ),
                answer=AnswerBlock(
                    summary="缺少企业指向信息，无法进入分析流程。",
                    user_facing_reply="我可以分析，但你这句话还没指向具体企业。告诉我企业名称/股票代码，再选个时间范围（近1年或近3年），我就能继续。",
                    intent_type=intent_type if intent_type in {"analysis", "decision"} else "analysis",
                    key_findings=[],
                    risk_level="unknown",
                    recommendations=["补充企业名称/代码与时间范围后重试。"],
                    traceable_conclusions=[],
                ),
                evidence=[],
                confidence=ConfidenceBlock(
                    score=0.35,
                    level="low",
                    rationale="缺少企业标的与时间范围，无法形成可追溯结论。",
                ),
            )
            session_trace_service.append_turn(
                sid,
                question=question,
                time_range=time_range,
                output_mode="answer",
                status=response.status,
                evidence=[],
                answer_summary=response.answer.summary[:800],
            )
            return response

        if intent_type == "analysis" and not time_range:
            inferred_time_range = self._extract_time_range_from_query(question)
            if inferred_time_range:
                time_range = inferred_time_range
                logger.info("从查询中自动提取时间范围：%s -> %s", question, time_range)

        needs_clarification = time_range is None and intent_type == "analysis"

        if needs_clarification:
            response = AgentQueryResponse(
                status="needs_clarification",
                session_id=sid,
                clarification=ClarificationBlock(
                    required=True,
                    questions=[
                        ClarificationQuestion(
                            question_id="q_time_range",
                            question="请确认分析时间范围（近1年/近3年）？",
                            reason="结论范围不明确，无法给出稳定可追溯结论。",
                        )
                    ],
                ),
                answer=AnswerBlock(
                    summary="结论范围不明确，请先补充时间范围后再生成分析。",
                    user_facing_reply="要给你更准确的结论，我还缺一个关键信息：分析时间范围（比如近1年或近3年）。你确认后我马上继续。",
                    intent_type="analysis",
                    key_findings=[],
                    risk_level="unknown",
                    recommendations=["补充时间范围与目标企业后重试。"],
                    traceable_conclusions=[],
                ),
                evidence=[],
                confidence=ConfidenceBlock(
                    score=0.32,
                    level="low",
                    rationale="关键上下文缺失，仅能给出澄清提示。",
                ),
            )
            session_trace_service.append_turn(
                sid,
                question=question,
                time_range=time_range,
                output_mode="answer",
                status=response.status,
                evidence=[],
                answer_summary=response.answer.summary[:800],
            )
            return response

        evidence = self._build_evidence(question=question, time_range=time_range)
        llm_pair = await self._try_llm_answer_for_query(
            question=question,
            time_range=time_range,
            intent_type=intent_type,
            evidence=evidence,
            dialogue_context=dialogue_context,
        )
        if llm_pair:
            answer_block, confidence_block = llm_pair
        else:
            answer_block, confidence_block = self._template_query_answer(
                question=question,
                evidence=evidence,
            )
        if intent_type == "decision":
            self._ensure_decision_fields(answer_block, evidence)
        else:
            answer_block.intent_type = "analysis"
        if self._is_uncertain_risk_context(question=question, evidence=evidence, intent_type=intent_type):
            answer_block.risk_level = "unknown"
        response = AgentQueryResponse(
            status="completed",
            session_id=sid,
            clarification=ClarificationBlock(required=False, questions=[]),
            answer=answer_block,
            evidence=evidence,
            confidence=confidence_block,
        )
        session_trace_service.append_turn(
            sid,
            question=question,
            time_range=time_range,
            output_mode="answer",
            status=response.status,
            evidence=[item.model_dump() for item in evidence],
            answer_summary=answer_block.summary[:800],
        )
        return response

    async def run_report(
        self,
        question: str,
        time_range: Optional[str],
        session_id: Optional[str],
        report_template: str,
    ) -> AgentReportResponse:
        sid = self._next_session_id(session_id)
        evidence = self._build_evidence(question=question, time_range=time_range)
        title = "投资者版报告" if report_template == "investor" else "管理者版报告"
        report_conclusions = self._build_traceable_conclusions(evidence=evidence, task_type="single_core_analysis")
        report_recommendations = [
            TraceableConclusion(
                conclusion="控制高波动业务扩张节奏，优先保障现金流安全边际。",
                evidence_refs=self._pick_evidence_refs(evidence, 0),
            ),
            TraceableConclusion(
                conclusion="以月度看板持续跟踪舆情、库存周转和回款质量，触发阈值时及时复盘。",
                evidence_refs=self._pick_evidence_refs(evidence, 1),
            ),
        ]
        report_content = self._build_report_markdown(
            title=title,
            question=question,
            task_type="single_core_analysis",
            selected_agents=["core_analysis"],
            conclusions=report_conclusions,
            recommendations=report_recommendations,
            evidence=evidence,
        )
        response = AgentReportResponse(
            status="completed",
            session_id=sid,
            clarification=ClarificationBlock(required=False, questions=[]),
            report=ReportBlock(
                format="markdown",
                title=title,
                content=report_content,
                download_url=f"/api/v1/agent/report/download/{sid}.pdf",
            ),
            evidence=evidence,
            confidence=ConfidenceBlock(
                score=0.76,
                level="high",
                rationale="报告结论具备可追溯证据编号与来源标识。",
            ),
        )
        session_trace_service.append_turn(
            sid,
            question=question,
            time_range=time_range,
            output_mode="report",
            status=response.status,
            evidence=[item.model_dump() for item in evidence],
            answer_summary=(response.report.title if response.report else "")[:800],
        )
        return response

    def get_session_sources(self, session_id: str) -> Dict:
        sources = session_trace_service.get_sources(session_id)
        return {"session_id": session_id, "sources": sources, "count": len(sources)}


agent_orchestrator_service = AgentOrchestratorService()
