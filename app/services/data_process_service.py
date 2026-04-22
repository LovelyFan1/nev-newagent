from typing import List, Dict
import pandas as pd
import numpy as np


class DataProcessService:
    """数据处理服务：清洗、转换、标准化"""

    @staticmethod
    def clean_financial_data(data: List[Dict]) -> List[Dict]:
        """清洗财务数据，处理缺失值、异常值"""
        df = pd.DataFrame(data)

        # 处理缺失值
        numeric_cols = ['total_assets', 'total_liabilities', 'operating_revenue', 'net_profit']
        df[numeric_cols] = df[numeric_cols].fillna(0)

        # 处理异常值（负值修正）
        df['net_profit'] = df['net_profit'].apply(lambda x: max(x, 0))

        # 转换为字典
        return df.to_dict('records')

    @staticmethod
    def normalize_operation_data(data: List[Dict]) -> List[Dict]:
        """标准化运营数据，统一单位和格式"""
        df = pd.DataFrame(data)

        # 统一日期格式
        if 'data_date' in df.columns:
            df['data_date'] = pd.to_datetime(df['data_date']).dt.strftime('%Y-%m-%d')

        # 标准化数值（万元）
        if 'sales_volume' in df.columns:
            df['sales_volume'] = df['sales_volume'].apply(lambda x: x / 10000 if x > 10000 else x)

        return df.to_dict('records')

    @staticmethod
    def calculate_growth_rate(data: List[Dict], field: str) -> List[Dict]:
        """计算增长率"""
        df = pd.DataFrame(data).sort_values('report_year')
        if len(df) < 2:
            return data

        df[f'{field}_growth_rate'] = df[field].pct_change() * 100
        df[f'{field}_growth_rate'] = df[f'{field}_growth_rate'].fillna(0)

        return df.to_dict('records')


data_process_service = DataProcessService()