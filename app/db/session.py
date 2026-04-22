from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.core.config import settings

# 拼接 MySQL 连接字符串
SQLALCHEMY_DATABASE_URL = (
    f"mysql+pymysql://{settings.MYSQL_USER}:{settings.MYSQL_PASSWORD}@"
    f"{settings.MYSQL_HOST}:{settings.MYSQL_PORT}/{settings.MYSQL_DB}"
)

# 创建数据库引擎
engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    pool_pre_ping=True,
    connect_args={"charset": "utf8mb4"}
)

# 创建会话工厂
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# 依赖函数：获取数据库会话
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# 初始化数据库表（可选，启动时自动建表）
def init_db():
    from app.db.models import Base as ModelsBase
    from app.db.models import (
        Enterprise,
        FinancialReport,
        KnowledgeDocument,
        NevCleanedMetric,
        Report,
        User,
    )
    from app.db.indicator_models import (
        EnterpriseIndicatorScore,
        IndicatorCategory,
        IndicatorDefinition,
        IndicatorSnapshot,
    )

    _ = (
        User,
        Enterprise,
        FinancialReport,
        KnowledgeDocument,
        Report,
        NevCleanedMetric,
        IndicatorCategory,
        IndicatorDefinition,
        IndicatorSnapshot,
        EnterpriseIndicatorScore,
    )
    ModelsBase.metadata.create_all(bind=engine)