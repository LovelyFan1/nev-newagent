import uuid
from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, Float, DateTime, Boolean, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.ext.declarative import declarative_base

Base = declarative_base()

class User(Base):
    __tablename__ = "sys_user"
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    username = Column(String(50), unique=True, nullable=False)
    email = Column(String(100), unique=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(50))
    role = Column(String(20))
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class Enterprise(Base):
    __tablename__ = "enterprise_info"
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    enterprise_code = Column(String(20), unique=True)
    enterprise_name = Column(String(100))
    industry = Column(String(50))
    area = Column(String(50))
    listed_status = Column(Boolean, default=False)
    description = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class FinancialReport(Base):
    __tablename__ = "financial_report"
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    enterprise_id = Column(String(36), ForeignKey("enterprise_info.id", ondelete="CASCADE"))
    report_type = Column(String(20))
    report_year = Column(Integer)
    total_assets = Column(Float)
    net_profit = Column(Float)
    created_at = Column(DateTime, default=datetime.utcnow)

class KnowledgeDocument(Base):
    __tablename__ = "knowledge_document"
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    title = Column(String(255))
    content = Column(Text)
    document_type = Column(String(20))
    enterprise_id = Column(String(36), ForeignKey("enterprise_info.id", ondelete="SET NULL"))
    embedding = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

class Report(Base):
    __tablename__ = "report"
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey("sys_user.id", ondelete="CASCADE"))
    report_name = Column(String(255))
    created_at = Column(DateTime, default=datetime.utcnow)


class NevCleanedMetric(Base):
    """清洗后新能源车企指标明细（来自 CSV 导入，供 Agent 证据链引用）。"""

    __tablename__ = "nev_cleaned_metric"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    company_name = Column(String(120), nullable=False, index=True)
    stock_code = Column(String(32), nullable=False, index=True)
    data_type = Column(String(40))
    metric_name = Column(String(120))
    value_raw = Column(String(120))
    report_year = Column(Integer, nullable=False, index=True)
    unit = Column(String(32))
    data_source = Column(Text)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)