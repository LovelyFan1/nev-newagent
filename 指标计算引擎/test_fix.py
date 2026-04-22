import os, glob, io, sys, json

base = r'C:\Users\0\desktop'
matches = glob.glob(os.path.join(base, '*', '*', '*', 'mock_enterprise_data.csv'))
csv_path = matches[0]
ind_dir = os.path.dirname(csv_path)
sys.path.insert(0, ind_dir)

import pandas as pd
import numpy as np
import indicator_calc as ic

with open(csv_path, encoding='utf-8') as f:
    csv_content = f.read()

df_data = pd.read_csv(io.StringIO(csv_content), encoding='utf-8')

engine = ic.IndicatorEngine.__new__(ic.IndicatorEngine)
engine.csv_path = csv_path
engine.df = df_data
engine.df['report_date'] = pd.to_datetime(engine.df['report_date']).dt.strftime('%Y-%m-%d')
engine.results_df = None
engine.validation_report = {}
engine._unit_warnings = []
engine._data_warnings = []

engine.validate_data()
engine.calc_indicators()

print('=== WARNINGS ===')
for w in engine._unit_warnings + engine._data_warnings:
    print(f'  {w}')
print()

for code in ['002594', '601633', 'LI', '999999']:
    r = engine.export_json(code)
    print(f'{code} ({r["enterprise_name"]}):')
    print(f'  risk={r["overall"]["risk_level_color"]}({r["overall"]["risk_level_grade"]})')
    print(f'  current_ratio={r["indicators"]["financial_health"]["current_ratio"]}')
    print(f'  execution_ratio={r["indicators"]["legal_risk"]["execution_ratio"]}')
    print(f'  revenue_per_vehicle={r["indicators"]["industry_position"]["revenue_per_vehicle"]}')
    print(f'  nev_penetration={r["indicators"]["industry_position"]["nev_penetration"]}')
    print(f'  data_warnings={r["data_quality"]["data_warnings"]}')
    print(f'  key_warnings={r["overall"]["key_warnings"]}')
    print()

# Also test batch export
import tempfile
output_dir = os.path.join(ind_dir, 'output_indicators_test')
engine.batch_export(output_dir)

# Read one output file and verify JSON is valid
for fname in os.listdir(output_dir):
    fpath = os.path.join(output_dir, fname)
    with open(fpath, encoding='utf-8') as f:
        data = json.load(f)
    print(f'JSON valid: {fname}')
    break
