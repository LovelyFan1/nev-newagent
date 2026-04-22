import json
import numpy as np
from typing import List, Dict, Optional
from sqlalchemy.orm import Session
from app.db.models import KnowledgeDocument

class MySQLVectorStore:
    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def _vector_to_str(vector: np.ndarray) -> str:
        return json.dumps(vector.tolist())

    @staticmethod
    def _str_to_vector(vector_str: str) -> np.ndarray:
        return np.array(json.loads(vector_str))

    def add_documents(self, documents: List[Dict]):
        for doc in documents:
            embedding_str = self._vector_to_str(doc["embedding"])
            db_doc = KnowledgeDocument(
                title=doc["title"],
                content=doc["content"],
                document_type=doc["document_type"],
                embedding=embedding_str
            )
            self.db.add(db_doc)
        self.db.commit()

    def similarity_search(
        self,
        query_embedding: np.ndarray,
        top_k: int = 5,
        filter: Optional[Dict] = None
    ) -> List[Dict]:
        query = self.db.query(KnowledgeDocument)
        docs = query.all()

        similarities = []
        for doc in docs:
            doc_embedding = self._str_to_vector(doc.embedding)
            dot_product = np.dot(query_embedding, doc_embedding)
            norm_query = np.linalg.norm(query_embedding)
            norm_doc = np.linalg.norm(doc_embedding)
            similarity = dot_product / (norm_query * norm_doc) if (norm_query * norm_doc != 0) else 0
            similarities.append((similarity, doc))

        similarities.sort(key=lambda x: x[0], reverse=True)
        top_docs = similarities[:top_k]

        result = []
        for sim, doc in top_docs:
            result.append({
                "id": doc.id,
                "title": doc.title,
                "content": doc.content,
                "similarity": float(sim)
            })
        return result

# 全局实例
from app.db.session import SessionLocal
vector_store = MySQLVectorStore(SessionLocal())