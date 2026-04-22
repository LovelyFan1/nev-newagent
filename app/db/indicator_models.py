"""
指标定义表和指标快照表 - SQLAlchemy模型
第一阶段产物：指标Schema设计 + MySQL表结构 + 向量数据库预留

说明：Enterprise表已在 app/db/models.py 中定义
     此文件只定义与指标相关的扩展表
"""

import uuid
from datetime import datetime
from sqlalchemy import Column, String, Integer, Float, DateTime, Boolean, ForeignKey, Text, JSON, DECIMAL, Index
from sqlalchemy.orm import relationship
from app.db.models import Base


class IndicatorCategory(Base):
    """指标分类表 - 4个维度"""
    __tablename__ = "indicator_category"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    category_code = Column(String(30), unique=True, nullable=False)  # financial_health / industry_position / legal_risk / operation
    category_name = Column(String(50), nullable=False)  # 财务健康 / 行业地位 / 法律风险 / 运营能力
    description = Column(Text)
    sort_order = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    indicators = relationship("IndicatorDefinition", back_populates="category")


class IndicatorDefinition(Base):
    """指标定义表 - 31个核心风控指标"""
    __tablename__ = "indicator_definition"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    indicator_code = Column(String(50), unique=True, nullable=False)  # e.g., current_ratio, roe, nev_penetration
    indicator_name = Column(String(100), nullable=False)
    description = Column(Text)  # 计算公式/业务含义
    category_id = Column(String(36), ForeignKey("indicator_category.id", ondelete="SET NULL"))
    importance_level = Column(String(10))  # 核心 / 重要 / 可选
    risk_level = Column(String(10))  # 高 / 中 / 低
    data_source = Column(String(50))  # 财报 / 乘联会 / 司法 / 中汽协
    frequency = Column(String(10))  # Q(季度) / M(月度) / T(实时)
    unit = Column(String(20))  # 亿元 / % / 倍 / 次
    formula = Column(Text)
    input_fields = Column(JSON)  # 依赖的输入字段列表
    default_value = Column(Float)
    missing_handling = Column(String(50))
    threshold_red = Column(Float)
    threshold_orange = Column(Float)
    threshold_yellow = Column(Float)
    is_active = Column(Boolean, default=True)
    sort_order = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    category = relationship("IndicatorCategory", back_populates="indicators")
    snapshots = relationship("IndicatorSnapshot", back_populates="indicator")

    __table_args__ = (
        Index("idx_indicator_code", "indicator_code"),
        Index("idx_category_id", "category_id"),
        Index("idx_is_active", "is_active"),
    )


class IndicatorSnapshot(Base):
    """指标快照表 - 每个企业每期的指标计算结果"""
    __tablename__ = "indicator_snapshot"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    enterprise_id = Column(String(36), ForeignKey("enterprise_info.id", ondelete="CASCADE"))
    indicator_id = Column(String(36), ForeignKey("indicator_definition.id", ondelete="CASCADE"))
    report_date = Column(DateTime, nullable=False)
    report_year = Column(Integer)
    value = Column(DECIMAL(18, 6))
    value_formatted = Column(String(50))
    raw_value = Column(DECIMAL(18, 6))
    is_valid = Column(Boolean, default=True)
    data_quality_score = Column(Float)
    confidence = Column(Float)
    calculation_notes = Column(Text)
    snapshot_vector = Column(Text)  # 向量化（JSON，用于RAG）
    source_file = Column(String(255))
    created_at = Column(DateTime, default=datetime.utcnow)

    indicator = relationship("IndicatorDefinition", back_populates="snapshots")

    __table_args__ = (
        Index("idx_enterprise_date", "enterprise_id", "report_date"),
        Index("idx_indicator_date", "indicator_id", "report_date"),
        Index("idx_report_year", "report_year"),
    )


class EnterpriseIndicatorScore(Base):
    """企业综合评分表 - 综合风险等级"""
    __tablename__ = "enterprise_indicator_score"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    enterprise_id = Column(String(36), ForeignKey("enterprise_info.id", ondelete="CASCADE"))
    report_date = Column(DateTime, nullable=False)
    report_year = Column(Integer)
    risk_level_color = Column(String(10))  # RED / ORANGE / YELLOW / GREEN
    risk_level_grade = Column(String(2))   # D / C / B / A
    overall_score = Column(Float)
    confidence = Column(Float)
    key_warnings = Column(JSON)
    risk_reasons = Column(Text)
    financial_health_score = Column(Float)
    industry_position_score = Column(Float)
    legal_risk_score = Column(Float)
    operation_score = Column(Float)
    score_vector = Column(Text)  # 评分向量（JSON，用于Agent）
    analysis_report = Column(Text)
    calculation_notes = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        Index("idx_enterprise_score_date", "enterprise_id", "report_date"),
        Index("idx_risk_level", "risk_level_color"),
    )