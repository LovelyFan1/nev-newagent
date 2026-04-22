"""
会话与证据追溯持久化服务（JSON文件存储）。
"""
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


def _validate_session_id(session_id: str) -> str:
    """验证 session_id 格式，防止路径遍历攻击

    只允许：字母、数字、连字符、下划线
    """
    if not session_id:
        raise ValueError("session_id 不能为空")

    if not re.match(r'^[a-zA-Z0-9_-]+$', session_id):
        raise ValueError(f"非法 session_id 格式: {session_id}")

    # 防止路径遍历
    if ".." in session_id or session_id.startswith("/"):
        raise ValueError(f"非法 session_id: {session_id}")

    return session_id


class SessionTraceService:
    def __init__(self):
        current_file = Path(__file__).resolve()
        project_root = current_file.parents[2]
        self._store_dir = project_root / "data" / "agent_sessions"
        self._store_dir.mkdir(parents=True, exist_ok=True)

    def _session_file(self, session_id: str) -> Path:
        safe_id = _validate_session_id(session_id)
        return self._store_dir / f"{safe_id}.json"

    def _load(self, session_id: str) -> Dict[str, Any]:
        path = self._session_file(session_id)
        if not path.exists():
            return {
                "session_id": session_id,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "updated_at": datetime.now(timezone.utc).isoformat(),
                "turns": [],
            }
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)

    def _save(self, session_id: str, payload: Dict[str, Any]) -> None:
        payload["updated_at"] = datetime.now(timezone.utc).isoformat()
        with self._session_file(session_id).open("w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)

    def append_turn(
        self,
        session_id: str,
        *,
        question: str,
        time_range: Optional[str],
        output_mode: str,
        status: str,
        evidence: List[Dict[str, Any]],
        answer_summary: Optional[str] = None,
    ) -> None:
        session = self._load(session_id)
        session["turns"].append(
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "question": question,
                "time_range": time_range,
                "output_mode": output_mode,
                "status": status,
                "evidence": evidence,
                "answer_summary": answer_summary,
            }
        )
        self._save(session_id, session)

    def get_sources(self, session_id: str) -> List[Dict[str, Any]]:
        session = self._load(session_id)
        turns = session.get("turns", [])
        if not turns:
            return []
        latest = turns[-1]
        return latest.get("evidence", [])

    def get_dialogue_context(self, session_id: str, max_turns: int = 5) -> str:
        """供多轮对话拼入 LLM prompt：最近若干轮的提问与上轮回答摘要。"""
        session = self._load(session_id)
        turns = session.get("turns", [])
        if not turns:
            return ""
        recent = turns[-max_turns:]
        lines: List[str] = []
        for idx, turn in enumerate(recent, start=1):
            q = (turn.get("question") or "").strip()
            tr = turn.get("time_range") or ""
            st = turn.get("status") or ""
            summ = (turn.get("answer_summary") or "").strip()
            summ_short = summ[:400] + ("…" if len(summ) > 400 else "")
            lines.append(
                f"[轮次{idx}] 问题: {q}\n"
                f"  时间范围: {tr or '未填'} | 状态: {st}\n"
                f"  上轮回答摘要: {summ_short or '无'}"
            )
        return "\n\n".join(lines)


session_trace_service = SessionTraceService()
