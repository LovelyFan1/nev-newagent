"""
指标服务 - 从指标引擎输出(JSON)读取企业指标数据
Phase3 → Phase5/6 数据桥接
支持多年度数据：2594_2022_比亚迪.json, 2594_2023_比亚迪.json
"""
import json
import logging
import os
from pathlib import Path
from typing import Optional, List, Dict

logger = logging.getLogger(__name__)

# 输出目录路径：项目根目录/指标计算引擎/output_indicators
_current_file = os.path.abspath(__file__)
# 比赛项目1.1/app/services/indicator_service.py -> 比赛项目1.1/
_project_root = os.path.dirname(os.path.dirname(os.path.dirname(_current_file)))
INDICATOR_OUTPUT_DIR = Path(_project_root) / "指标计算引擎" / "output_indicators"


class IndicatorService:
    """单例模式：缓存已加载的企业指标数据"""

    _MAX_CACHE_SIZE = 100  # 最多缓存100个企业
    _instance: Optional["IndicatorService"] = None
    _cache: Dict[str, dict] = {}
    _cache_order: List[str] = []  # 记录添加顺序，用于LRU

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._cache = {}
            cls._instance._cache_order = []
        return cls._instance

    def _evict_if_needed(self):
        """缓存超过上限时清理最老的条目（LRU）"""
        if len(self._cache) >= self._MAX_CACHE_SIZE:
            oldest = self._cache_order.pop(0)
            self._cache.pop(oldest, None)
            logger.debug(f"缓存已满，清理最老条目: {oldest}")

    def _add_to_cache(self, key: str, value: dict):
        self._evict_if_needed()
        self._cache[key] = value
        self._cache_order.append(key)

    def _strip_code(self, stock_code: str) -> str:
        """去除前导零：002594 -> 2594"""
        return str(stock_code).lstrip("0") or "0"

    def _get_file_path(self, stock_code: str, year: Optional[int] = None) -> Optional[Path]:
        """根据股票代码+年份查找对应的JSON文件"""
        dir_path = INDICATOR_OUTPUT_DIR
        if not dir_path.exists():
            return None

        raw = str(stock_code)
        code_stripped = self._strip_code(raw)
        code_6 = raw.zfill(6)

        # 优先匹配带年份的文件名，其次匹配不带年份的
        if year is not None:
            year_patterns = [
                f"{code_stripped}_{year}_*.json",   # 2594_2022_比亚迪.json
                f"{code_6}_{year}_*.json",           # 002594_2022_比亚迪.json
            ]
            for pattern in year_patterns:
                matches = list(dir_path.glob(pattern))
                if matches:
                    return matches[0]

        # 回退：不带年份的文件名
        fallback_patterns = [
            f"{code_stripped}_*.json",
            f"{code_6}_*.json",
            f"{code_stripped}.json",
            f"{code_6}.json",
        ]
        # 如果不指定年份，优先返回最近年份
        for pattern in fallback_patterns:
            matches = sorted(dir_path.glob(pattern), reverse=True)
            if matches:
                return matches[0]

        return None

    def get_enterprise_indicators(
        self, stock_code: str, year: Optional[int] = None
    ) -> Optional[dict]:
        """
        获取单个企业的指标数据
        stock_code: 支持6位(如002594)或4位(如2594)
        year: 可选，按年份过滤
        """
        cache_key = f"{str(stock_code).zfill(6)}_{year or 'latest'}"

        if cache_key in self._cache:
            data = self._cache[cache_key]
        else:
            path = self._get_file_path(stock_code, year=year)
            if path is None:
                return None
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            self._add_to_cache(cache_key, data)

        # 二次年份验证（防止缓存命中但年份不匹配）
        if year is not None:
            if not str(data.get("report_date", "")).startswith(str(year)):
                return None

        return data

    def get_all_indicators(self, year: Optional[int] = None) -> List[dict]:
        """获取所有企业的指标数据"""
        dir_path = INDICATOR_OUTPUT_DIR
        if not dir_path.exists():
            return []
        results = []
        for json_file in sorted(dir_path.glob("*.json")):
            with open(json_file, encoding="utf-8") as f:
                data = json.load(f)
            if year is not None:
                if not str(data.get("report_date", "")).startswith(str(year)):
                    continue
            results.append(data)
        return results

    def reload(self):
        """清除缓存，强制重新加载"""
        self._cache.clear()


# 全局单例实例
indicator_service = IndicatorService()
