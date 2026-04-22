import os
from indicator_calc import IndicatorEngine

def main():
    print("=== 汽车行业风控计算引擎 Demo 启动 ===")

    # 1. 初始化计算引擎（直接读取新数据源）
    print("\n[Step 1] 初始化指标计算引擎（新数据源）...")
    engine = IndicatorEngine()

    # 2. 验证数据完整性
    print("\n[Step 2] 验证数据完整度报告:")
    val_report = engine.validate_data()
    for ent, info in val_report.items():
        print(f" - {ent}: 完整度 {info['completeness']*100}% | 是否有效: {info['is_valid']}")
        if info['missing_fields']:
            print(f"   缺失字段: {info['missing_fields'][:5]}...")

    # 3. 执行核心指标计算并批量导出
    print("\n[Step 3] 执行31个指标计算并批量导出JSON...")
    output_dir = os.path.join(os.path.dirname(__file__), "output_indicators")
    engine.batch_export(output_dir)

    # 4. 抽样展示一个企业分析结果
    print("\n[Step 4] 抽样展示分析结果内容:")
    sample_code = str(engine.results_df.iloc[0]["stock_code"])
    target_json = engine.export_json(sample_code)

    print("\n--- 企业判定结果 ---")
    print(f"公司名称: {target_json['enterprise_name']}")
    print(f"风险等级: {target_json['overall']['risk_level_grade']} ({target_json['overall']['risk_level_color']})")
    print(f"核心预警: {', '.join(target_json['overall']['key_warnings'])}")
    print(f"计算备注: {target_json['overall']['calculation_notes']}")

    print("\n--- 指标快照 (部分) ---")
    print(f"【财务】现金流覆盖率: {target_json['indicators']['financial_health']['cashflow_coverage']}")
    print(f"【行业】产销偏差率: {target_json['indicators']['industry_position']['sales_deviation_rate']}")
    print(f"【法律】被执行比率: {target_json['indicators']['legal_risk']['execution_ratio']}")

    print("\n=== Demo 运行成功 ===")

if __name__ == "__main__":
    main()
