from pydantic import BaseModel
from typing import Optional, List, Dict

class NLQueryRequest(BaseModel):
    query: str
    industry: Optional[str] = None
    enterprise_id: Optional[str] = None

class QueryResponse(BaseModel):
    query: str
    generated_sql: str
    query_result: List[Dict]
    related_knowledge: List[Dict]