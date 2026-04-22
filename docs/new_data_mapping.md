# 新数据源映射设计（第一版）

## 1. 设计目标与范围

- 目标：基于全新 36 个汽车行业数据文件建立统一映射层，为后续指标引擎改造提供可直接接入的数据契约。
- 范围：仅做数据源分析、实体映射和加载框架设计，不改动现有指标计算引擎。
- 数据基线：以 `数据解释/汽车行业数据文件分析报告.md` 为主；`汽车行业数据文件汇总表.xlsx` 在当前仓库内未检索到，待文件补充后执行字段级复核。

## 2. 统一实体与内部指标命名建议

建议将外部文件映射到如下逻辑实体（可落地为 SQLite 表 / Parquet 文件 / JSON 视图）：

- `enterprise_profile`：企业静态信息（上市信息、地域、成立时间、控制权等）
- `enterprise_financial_metric`：企业财务与财务能力指标（按年）
- `enterprise_event`：资本市场事件（IPO、并购、诉讼）
- `enterprise_patent_metric`：企业专利指标（按年，分专利类型）
- `industry_sales_metric`：行业产销指标（按月，支持车型/车企/用途/地区）
- `industry_battery_metric`：动力电池产量/装车量/销量相关指标
- `charging_infra_metric`：充电设施规模、运营商电量、地区维度充电桩
- `global_ev_metric`：全球国家维度销量/保有量/渗透率
- `market_signal_metric`：支付交易等高频市场信号

建议统一内部指标键（示例）：

- `revenue` <- 营业总收入
- `operating_cost` <- 营业总成本
- `operating_profit` <- 营业利润
- `net_profit` <- 净利润
- `roe` <- 净资产收益率
- `gross_margin` <- 销售毛利率
- `rd_expense` <- 研发支出
- `sales_volume` <- 销量（可细分 `sales_volume_bev`, `sales_volume_phev`）
- `production_volume` <- 产量
- `battery_installation` <- 动力电池装车量
- `charging_pile_count` <- 充电桩数量
- `patent_count` <- 专利数量（增加 `patent_type`）

## 3. 多 Sheet 文件拆分策略（重点）

## 3.1 `锂电-新能源汽车产业数据库240427_0714230635.xlsx`（15 Sheets）

拆分原则：每个 Sheet 作为独立数据实体（同库不同表），统一保留 `source_file`, `source_sheet`, `period`, `region`, `enterprise`, `product` 元信息列。

- `全球新能源汽车销量` -> `industry_sales_metric`（全球总览）
- `全球新能源车分地区销量` -> `industry_sales_metric`（`dim=region`）
- `全球新能源车分车型销量` -> `industry_sales_metric`（`dim=model`）
- `欧洲主要国家产销` -> `global_ev_metric`
- `Sheet2`（需二次确认业务含义）-> `industry_sales_metric_staging`
- `美国新能源车销量` -> `global_ev_metric`
- `各区域新能源车渗透率` -> `global_ev_metric`（指标键 `ev_penetration_rate`）
- `中汽协产销` -> `industry_sales_metric`（国内权威口径）
- `乘联会销量` -> `industry_sales_metric`（终端销量口径）
- `月销量按车企（乘联会）` -> `industry_sales_metric`（`dim=enterprise`）
- `月销量按车型（乘联会）` -> `industry_sales_metric`（`dim=model`）
- `乘用车产销-按用途（上险）` -> `industry_sales_metric`（`dim=usage`）
- `国内重点车型销量速递` -> `industry_sales_metric`
- `（推广目录2021）` -> `industry_policy_catalog`（政策目录实体）
- `中国充电桩数量` -> `charging_infra_metric`

## 3.2 `新能源车行业数据库-20250529.xlsx`（15 Sheets）

- `首页` -> `dataset_dictionary`（仅做说明页，不入核心指标）
- `全球新能源乘用车销量` -> `global_ev_metric`
- `德国/挪威/英国/法国/瑞典/意大利/西班牙新能源汽车销量` -> `global_ev_metric`（`region` 对应国家）
- `中国新能源汽车销量-中汽协` -> `industry_sales_metric`
- `中国新能源汽车销量-乘联会` -> `industry_sales_metric`
- `新能源汽车销量汇总-中汽协乘联会` -> `industry_sales_metric_reconcile`（口径对账表）
- `纯电插混产销占比-中汽协` -> `industry_sales_metric`（指标键 `bev_share`, `phev_share`）
- `核心新能源车企销量-月度` -> `industry_sales_metric`（企业维度）
- `充电桩-充电联盟` -> `charging_infra_metric`

## 4. 36 个文件映射总表（用途 + 关键字段）

说明：以下“关键字段”是从报告中的维度与指标定义抽象出的落地字段契约，用于加载层标准化。

| 序号 | 文件 | 目标实体 | 用途 | 关键字段映射（外部 -> 内部） | 建议存储 |
|---|---|---|---|---|---|
| 1 | 1汽车分品牌产销...xlsx | industry_sales_metric | 品牌/车型月度产销 | 数据日期->period, 企业/品牌->enterprise, 车型->product, 销量/产量->sales_volume/production_volume | 先导入SQLite，保留原始宽表 |
| 2 | 32汽车产量统计分省...xls | industry_sales_metric | 分省汽车总产量 | 月份->period, 省份->region, 产量指标列->production_volume | 转长表后入SQLite |
| 3 | 2新能源汽车分厂商产销...xlsx | industry_sales_metric | 厂商维度新能源产销 | 厂商->enterprise, 产品->product, 产量/销量->production_volume/sales_volume | SQLite |
| 4 | 3新能源汽车总体产销...xlsx | industry_sales_metric | 行业总体产销走势 | 指标->metric_name, 产品->product, 值->metric_value | JSON快照 + SQLite |
| 5 | 锂电-新能源汽车产业数据库...xlsx | 多实体（15表） | 综合数据库核心来源 | 见第3节 | Sheet拆分后入SQLite |
| 6 | 新能源车行业数据库-20250529.xlsx | 多实体（15表） | 国际/国内销量及充电补充 | 见第3节 | Sheet拆分后入SQLite |
| 7 | 10国内充电设施数量...xls | charging_infra_metric | 国内分省充电设施规模 | 月份->period, 省份->region, 设施数量->charging_pile_count | SQLite |
| 8 | 11全球各国充电桩保有量...xls | charging_infra_metric | 全球国家维度充电桩存量 | 年份->period, 国家->region, 保有量->charging_pile_count | SQLite |
| 9 | 12公共充电桩运营商充电电量...xls | charging_infra_metric | 运营商电量利用率监测 | 月份->period, 运营商->enterprise, 电量->charging_energy | SQLite |
| 10 | 13公共充电桩数量分公司...xls | charging_infra_metric | 企业维度桩数量竞争格局 | 月份->period, 公司->enterprise, 数量->charging_pile_count | SQLite |
| 11 | 充电桩数量（月，201602-202212...）.xls | charging_infra_metric | 分省历史充电桩规模 | 月份->period, 省份->region, 数量->charging_pile_count | SQLite |
| 12 | 14动力电池产量分材料类型...xls | industry_battery_metric | 电池材料结构变化 | 月份->period, 材料类型->material_type, 产量->battery_output | SQLite |
| 13 | 15配套动力电池企业数量...xls | industry_battery_metric | 电池供应商数量变化 | 月份->period, 企业数量->battery_supplier_count | JSON + SQLite |
| 14 | 16动力电池装车量分车型...xls | industry_battery_metric | 车型维度装车量 | 月份->period, 车型->product, 装车量->battery_installation | SQLite |
| 15 | 17动力电池装车量分材料类型...xls | industry_battery_metric | 装车材料结构 | 月份->period, 材料类型->material_type, 装车量->battery_installation | SQLite |
| 16 | 18动力电池销量分材料类型...xls | industry_battery_metric | 电池销量结构 | 月份->period, 材料类型->material_type, 销量->battery_sales | SQLite |
| 17 | 19汽车上市公司专利数量-外观设计...xls | enterprise_patent_metric | 外观专利趋势 | 年份->period, 企业->enterprise, 数量->patent_count, 类型->patent_type=design | SQLite |
| 18 | 20汽车上市公司专利数量-发明授权...xls | enterprise_patent_metric | 发明授权能力 | 年份->period, 企业->enterprise, 数量->patent_count, 类型->patent_type=invention_granted | SQLite |
| 19 | 21汽车上市公司专利数量-发明专利...xls | enterprise_patent_metric | 发明专利储备 | 年份->period, 企业->enterprise, 数量->patent_count, 类型->patent_type=invention | SQLite |
| 20 | 22汽车上市公司专利数量-实用新型...xls | enterprise_patent_metric | 实用新型活跃度 | 年份->period, 企业->enterprise, 数量->patent_count, 类型->patent_type=utility_model | SQLite |
| 21 | 23汽车A股上市公司基本信息...xlsx | enterprise_profile | 企业主数据主表 | 企业名称->enterprise, 所在地->region, 上市日期->listed_date, 成立日期->founded_date | SQLite（主数据） |
| 22 | 24汽车A股上市公司财务摘要...xlsx | enterprise_financial_metric | 核心财务总览 | 营业总收入->revenue, 营业总成本->operating_cost, 营业利润->operating_profit, 净利润->net_profit | 转长表入SQLite |
| 23 | 25汽车A股上市公司营运能力指标...xlsx | enterprise_financial_metric | 营运效率评估 | 固定资产周转率->fixed_asset_turnover, 总资产周转率->asset_turnover | 转长表入SQLite |
| 24 | 26汽车A股上市公司偿债能力指标...xlsx | enterprise_financial_metric | 偿债风险评估 | 流动比率->current_ratio, 速动比率->quick_ratio, 资产负债率->debt_asset_ratio | 转长表入SQLite |
| 25 | 27汽车A股上市公司成长能力指标...xlsx | enterprise_financial_metric | 成长性评估 | 营收同比->revenue_yoy, EPS同比->eps_yoy, 净利同比->net_profit_yoy | 转长表入SQLite |
| 26 | 28汽车A股上市公司盈利能力指标...xlsx | enterprise_financial_metric | 盈利质量评估 | 销售毛利率->gross_margin, ROE->roe, 净利率->net_margin | 转长表入SQLite |
| 27 | 29汽车A股上市公司研发投入...xlsx | enterprise_financial_metric | 技术投入强度评估 | 研发支出->rd_expense, 研发费用率->rd_ratio | 转长表入SQLite |
| 28 | 29汽车上市公司并购重组数据...xlsx | enterprise_event | 并购重组风险事件 | 公告日期->event_date, 企业->enterprise, 交易金额->deal_amount, 进度->event_status | SQLite事件表 |
| 29 | 30汽车上市公司IPO发行数据...xlsx | enterprise_event | IPO历史及融资规模 | 上市日期->event_date, 企业->enterprise, 发行价->ipo_price, 募资额->fund_raised | SQLite事件表 |
| 30 | 31汽车上市公司诉讼仲裁数据...xlsx | enterprise_event | 法务风险跟踪 | 公告日期/起诉日期->event_date, 企业->enterprise, 案由->event_type, 涉案金额->case_amount | SQLite事件表 |
| 31 | 5全球电动汽车新车销量（纯电）...xls | global_ev_metric | 全球BEV销量 | 国家->region, 年份->period, 销量->sales_volume_bev | SQLite |
| 32 | 6全球电动汽车新车销量（插混）...xls | global_ev_metric | 全球PHEV销量 | 国家->region, 年份->period, 销量->sales_volume_phev | SQLite |
| 33 | 7全球电动汽车保有量（插混）...xls | global_ev_metric | 全球PHEV保有量 | 国家->region, 年份->period, 保有量->stock_volume_phev | SQLite |
| 34 | 8全球电动汽车保有量（纯电）...xls | global_ev_metric | 全球BEV保有量 | 国家->region, 年份->period, 保有量->stock_volume_bev | SQLite |
| 35 | 9全球电动汽车市场份额...xls | global_ev_metric | 全球市场渗透率 | 国家->region, 年份->period, 市场份额->ev_market_share | SQLite |
| 36 | 4支付交易数据（周）...xls | market_signal_metric | 高频市场景气度信号 | 周期->period, 企业->enterprise, 交易额/笔数->payment_amount/payment_count | JSON + SQLite |

## 5. 存储与加载分层建议

- `raw` 层：原始文件（Excel/XLS）按文件名归档，不做覆盖修改。
- `staging` 层：按文件或 Sheet 清洗后的长表（推荐 Parquet 或 SQLite 临时表）。
- `serving` 层：统一实体表（上述 9 类实体），供风险引擎和检索服务调用。
- 对于宽表（年份列展开）统一转换为长表字段：`period`, `metric_name`, `metric_value`。

## 6. 关键实现建议（下一阶段可直接执行）

- 建立企业主键映射：`enterprise_alias` 字典（简称/全称/证券简称 -> 标准企业名）。
- 建立指标别名映射：中文原始指标 -> 内部 `metric_key`。
- 建立口径标记：如中汽协、乘联会、上险数、全球口径，统一写入 `stat_caliber` 字段。
- 增加数据质量字段：`is_estimated`, `missing_ratio`, `source_confidence`。

## 7. 待确认事项

- `汽车行业数据文件汇总表.xlsx` 文件未在当前仓库检索到，建议补充后执行一次自动对表（文件名、sheet名、字段名、行列数）。
- `锂电...xlsx` 中 `Sheet2` 业务语义需补充命名后再进入正式实体。
- 报告中若干日期被解析为 `1970-01-01`，加载层需按原始文本重新解析，避免误判时间范围。
