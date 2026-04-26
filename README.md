# 手术器械真实活跃时长成本归因仿真引擎

## 项目简介

本项目使用 SimPy 离散事件仿真技术，模拟手术器械包从消毒供应室（CSSD）到手术室的完整流转生命周期。核心目标是计算每把器械的「真实活跃时长」与「冰冻时长」，并将成本归因到各临床科室，为手术室效率优化和成本管控提供数据支撑。

## 功能特性

- **合成数据生成器**：生成器械台账和手术需求数据，支持灵活配置
- **SimPy 离散事件仿真引擎**：模拟器械在 CSSD 与手术室之间的完整流转
- **器械状态机模型**：建模 RECEIVED → CLEANING → STERILIZING → PACKED → STORED → IN_USE 六状态转换
- **成本归因计算器**：计算各科室的器械持有成本与使用成本
- **HTML 甘特图可视化**：直观展示器械时间线，冰冻时段红色高亮标注
- **冰冻时段分析引擎**：识别器械流转瓶颈节点，生成改进建议
- **CLI 交互工具**：通过命令行即可运行完整仿真流程

## 技术栈

- **Python 3.8+**
- **SimPy 4.0+**：离散事件仿真
- **Pandas**：数据处理
- **NumPy**：数值计算
- **Plotly**：HTML 可视化图表
- **Click**：命令行交互

## 安装说明

```bash
pip install -r requirements.txt
```

## 使用示例

### 快速开始（运行完整流程）

```bash
python main.py all --days 7 --instruments 30
```

### 分步运行

```bash
# 仅生成仿真数据
python main.py simulate --days 7 --instruments 30

# 生成成本报表
python main.py report --log output/simulation_log.csv

# 生成甘特图
python main.py gantt --log output/simulation_log.csv

# 冰冻时段分析
python main.py analyze --log output/simulation_log.csv
```

### CLI 帮助

```bash
python main.py --help
python main.py simulate --help
python main.py report --help
python main.py gantt --help
python main.py analyze --help
```

## 输出文件说明

| 文件名 | 格式 | 说明 |
|--------|------|------|
| simulation_log.csv | CSV | 仿真事件日志，记录每把器械各状态的开始时间、结束时间、停留时长 |
| cost_report.txt | TXT | 科室成本归因汇总表（文本格式），含活跃成本、冰冻成本、总成本 |
| cost_summary_by_dept.csv | CSV | 各科室成本汇总表（按科室维度聚合） |
| cost_detail_by_instrument.csv | CSV | 每把器械的成本明细表（按器械维度展开） |
| cost_trend_report.html | HTML | 每日成本趋势折线图，含汇总卡片和明细表格 |
| instrument_gantt.html | HTML | 器械流转时间线甘特图，冰冻时段红色高亮，支持按科室过滤 |
| bottleneck_report.html | HTML | 冰冻时段瓶颈分析报告，含瓶颈节点柱状图 |
| bottleneck_nodes.csv | CSV | 瓶颈节点统计表，含节点名称、平均等待时长、排名 |
| instrument_frozen.csv | CSV | 器械冰冻时长明细表，含每把器械的冰冻次数、总冰冻时长 |
| dept_comparison_report.html | HTML | 各科室活跃时长 vs 冰冻时长对比柱状图，含瓶颈科室提示 |
| sample_instruments.csv | CSV | 合成的器械台账数据（simulate 命令输入） |
| sample_surgery_demands.csv | CSV | 合成的手术需求数据（simulate 命令输入） |

## 目录结构

```
instrument-true-active-time-simulator/
├── README.md
├── requirements.txt
├── main.py
├── src/
│   ├── __init__.py
│   ├── data_generator.py      # 合成数据生成器
│   ├── instrument_state.py    # 器械状态机模型
│   ├── simulation_engine.py   # SimPy 仿真引擎
│   ├── cost_attributor.py     # 成本归因计算器
│   ├── gantt_generator.py     # 甘特图可视化生成器
│   ├── frozen_analyzer.py     # 冰冻时段分析引擎
│   └── cli.py                 # CLI 交互入口
├── data/
│   ├── config.json            # 仿真参数配置
│   ├── sample_instruments.csv  # 示例器械数据
│   └── sample_surgery_demands.csv # 示例手术需求
└── output/                    # 仿真输出目录
```

## 核心概念

### 真实活跃时长

器械处于 IN_USE（手术使用中）或 STERILIZING（灭菌中）状态的时间，视为真正创造价值的活跃时间。

### 冰冻时长

器械处于 CLEANING（清洗等待）或 STORED（存储等待）状态的时间，这些时间未被有效利用，属于需要优化的"冰冻"成本。

### 成本归因

将每把器械的持有成本和使用成本，按照实际使用科室进行分摊，便于科室成本核算和效率改进。

## License

MIT License

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
