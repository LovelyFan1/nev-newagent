import pandas as pd
import numpy as np
import os

def generate_mock_data():
    """造假数据用于跑通计算引擎Demo"""
    data = [
        {
            "stock_code": "002594",
            "enterprise_name": "比亚迪",
            "report_date": "2024-09-30",
            "total_assets": 7000.0,
            "operating_revenue": 5000.0,
            "operating_profit": 350.0,
            "current_assets": 4000.0,
            "current_liability": 3500.0,
            "inventory": 1200.0,
            "net_assets": 1500.0,
            "accounts_receivable": 600.0,
            "short_term_loan": 100.0,
            "long_term_loan": 200.0,
            "bonds_payable": 50.0,
            "operating_cashflow": 450.0,
            "capex": 300.0,
            "rd_capitalized": 20.0,
            "rd_total": 200.0,
            "guarantee_amount": 100.0,
            "pledge_ratio": 5.0,
            "deducted_net_profit": 300.0,
            "execution_amount": 0,  # 元
            "dishonest_count": 0,
            "commercial_paper_default": 0,
            "production_volume": 3000000,
            "sales_volume": 2900000,
            "nev_sales_volume": 2900000,
            "industry_nev_penetration": 35.0,
            "recall_count": 50,
            "prev_total_assets": 6000.0,
            "prev_inventory": 1000.0,
            "prev_accounts_receivable": 500.0,
            "prev_net_assets": 1300.0
        },
        {
            "stock_code": "601633",
            "enterprise_name": "长城汽车",
            "report_date": "2024-09-30",
            "total_assets": 2000.0,
            "operating_revenue": 1500.0,
            "operating_profit": 100.0,
            "current_assets": 1200.0,
            "current_liability": 1100.0,
            "inventory": 300.0,
            "net_assets": 800.0,
            "accounts_receivable": 200.0,
            "short_term_loan": 50.0,
            "long_term_loan": 100.0,
            "bonds_payable": 20.0,
            "operating_cashflow": 120.0,
            "capex": 80.0,
            "rd_capitalized": 10.0,
            "rd_total": 80.0,
            "guarantee_amount": 50.0,
            "pledge_ratio": 2.0,
            "deducted_net_profit": 80.0,
            "execution_amount": 1000000,  # 100万
            "dishonest_count": 0,
            "commercial_paper_default": 0,
            "production_volume": 1200000,
            "sales_volume": 900000,  # 产销偏差较大
            "nev_sales_volume": 250000,
            "industry_nev_penetration": 35.0,
            "recall_count": 200,
            "prev_total_assets": 1900.0,
            "prev_inventory": 280.0,
            "prev_accounts_receivable": 180.0,
            "prev_net_assets": 750.0
        },
        {
            "stock_code": "LI",
            "enterprise_name": "理想汽车",
            "report_date": "2024-09-30",
            "total_assets": 1200.0,
            "operating_revenue": 1000.0,
            "operating_profit": 80.0,
            "current_assets": 800.0,
            "current_liability": 500.0,
            "inventory": 150.0,
            "net_assets": 600.0,
            "accounts_receivable": 100.0,
            "short_term_loan": 0.0,
            "long_term_loan": 50.0,
            "bonds_payable": 0.0,
            "operating_cashflow": 150.0,
            "capex": 100.0,
            "rd_capitalized": 0.0,
            "rd_total": 120.0,
            "guarantee_amount": 0.0,
            "pledge_ratio": 0.0,
            "deducted_net_profit": 70.0,
            "execution_amount": 0,
            "dishonest_count": 0,
            "commercial_paper_default": 0,
            "production_volume": 550000,
            "sales_volume": 520000,
            "nev_sales_volume": 520000,
            "industry_nev_penetration": 35.0,
            "recall_count": 10,
            "prev_total_assets": 1000.0,
            "prev_inventory": 120.0,
            "prev_accounts_receivable": 80.0,
            "prev_net_assets": 520.0
        },
        {
            "stock_code": "999999",
            "enterprise_name": "某高风险车企",
            "report_date": "2024-09-30",
            "total_assets": 500.0,
            "operating_revenue": 100.0,
            "operating_profit": -50.0,  # 亏损
            "current_assets": 200.0,
            "current_liability": 450.0, # 高流动负债
            "inventory": 80.0,
            "net_assets": 50.0,
            "accounts_receivable": 50.0,
            "short_term_loan": 200.0,
            "long_term_loan": 100.0,
            "bonds_payable": 50.0,
            "operating_cashflow": 10.0, # 现金流微弱
            "capex": 20.0,
            "rd_capitalized": 15.0, # 高研发资本化
            "rd_total": 20.0,
            "guarantee_amount": 80.0, # 过度担保
            "pledge_ratio": 95.0, # 高质押
            "execution_amount": 200000000,  # 2亿被执行
            "dishonest_count": 3, # 失信
            "commercial_paper_default": 5, # 商票逾期
            "production_volume": 50000,
            "sales_volume": 10000, # 产销严重偏差
            "nev_sales_volume": 500, # 转型失败
            "industry_nev_penetration": 35.0,
            "recall_count": 1000,
            "prev_total_assets": 600.0,
            "prev_inventory": 70.0,
            "prev_accounts_receivable": 60.0,
            "prev_net_assets": 100.0
        }
    ]
    df = pd.DataFrame(data)
    output_path = os.path.join(os.path.dirname(__file__), "mock_enterprise_data.csv")
    df.to_csv(output_path, index=False, encoding="utf-8-sig")
    print(f"Mock data generated at: {output_path}")

if __name__ == "__main__":
    generate_mock_data()
