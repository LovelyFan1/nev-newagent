import os
from pydantic_settings import BaseSettings
from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
env_path = os.path.join(BASE_DIR, ".env")
load_dotenv(dotenv_path=env_path, encoding="utf-8")

class Settings(BaseSettings):
    # MySQL
    MYSQL_USER: str = os.getenv("MYSQL_USER", "root")
    MYSQL_PASSWORD: str = os.getenv("MYSQL_PASSWORD", "147258369")
    MYSQL_HOST: str = os.getenv("MYSQL_HOST", "localhost")
    MYSQL_PORT: int = int(os.getenv("MYSQL_PORT", 3306))
    MYSQL_DB: str = os.getenv("MYSQL_DB", "enterprise_risk")

    # JWT（必须改这里的密钥）
    API_V1_PREFIX: str = "/api/v1"
    JWT_SECRET_KEY: str = os.getenv("JWT_SECRET_KEY", "my_very_secure_secret_123456789")
    JWT_ALGORITHM: str = os.getenv("JWT_ALGORITHM", "HS256")
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("JWT_ACCESS_TOKEN_EXPIRE_MINUTES", 1440))

    # 大模型配置
    LLM_BASE_URL: str = os.getenv("LLM_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
    LLM_API_KEY: str = os.getenv("LLM_API_KEY", "")
    LLM_MODEL_NAME: str = os.getenv("LLM_MODEL_NAME", "qwen-max")
    EMBEDDING_MODEL_NAME: str = os.getenv("EMBEDDING_MODEL_NAME", "text-embedding-v2")

    PROJECT_NAME: str = "企业风控分析系统"
    VERSION: str = "1.0"

    # AkShare 拉取行情/新闻（需外网；测试可通过环境变量关闭以加速）
    ENABLE_AKSHARE: bool = os.getenv("ENABLE_AKSHARE", "true").lower() in ("1", "true", "yes")

    # 新汽车行业数据根目录（36个新数据文件）
    NEW_DATA_ROOT_DIR: str = os.getenv(
        "NEW_DATA_ROOT_DIR",
        os.path.join(BASE_DIR, "新能源汽车数据 汽车产量 销量"),
    )

settings = Settings()