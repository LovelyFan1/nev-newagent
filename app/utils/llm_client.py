import os
import json
import requests
import time
from dotenv import load_dotenv

load_dotenv()


class KimiClient:
    def __init__(self):
        self.api_key = os.getenv("LLM_API_KEY")
        base_url = os.getenv("LLM_BASE_URL", "https://api.moonshot.cn/v1")
        if not base_url.endswith("/chat/completions"):
            base_url = base_url.rstrip("/") + "/chat/completions"
        self.base_url = base_url
        self.model = os.getenv("LLM_MODEL_NAME", "moonshot-v1-8k")

        if not self.api_key:
            raise Exception("请在.env文件中配置LLM_API_KEY")

    def analyze_enterprise_risk(self, file_content: str) -> dict:
        prompt = f"""
请严格按照以下要求分析企业风控内容，输出纯JSON格式（无任何多余文字、注释）：

### 分析要求
1. 从文件内容中提取企业核心信息+风险维度；
2. 风险等级仅允许：低/中/高；
3. 风控建议需具体、可落地；
4. 输出必须是标准JSON，无换行、无多余符号。

### 文件内容
{file_content[:2000]}

### 输出格式（必须严格遵守）
{{
    "企业名称": "xxx",
    "成立时间": "xxx",
    "注册资本": "xxx",
    "信用风险": "低/中/高",
    "经营风险": "低/中/高",
    "市场风险": "低/中/高",
    "风控建议": "xxx"
}}
        """

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        data = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": "你是专业的企业风控分析师，仅输出JSON格式结果"},
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.1,
            "stream": False
        }

        max_retries = 3
        retry_delay = 3
        for attempt in range(max_retries):
            try:
                response = requests.post(
                    url=self.base_url,
                    headers=headers,
                    json=data,
                    timeout=60,
                    proxies={"http": None, "https": None}
                )
                response.raise_for_status()
                result = response.json()
                llm_response = result["choices"][0]["message"]["content"].strip()
                return json.loads(llm_response)

            except requests.exceptions.HTTPError as e:
                if response.status_code == 429:
                    if attempt < max_retries - 1:
                        time.sleep(retry_delay)
                        continue
                    else:
                        raise Exception("请求次数超限，请稍后重试")
                else:
                    raise Exception(f"API请求失败：{str(e)}")
            except Exception as e:
                raise Exception(f"分析失败：{str(e)}")


def get_kimi_client():
    return KimiClient()


kimi_client = get_kimi_client()