# Surgical Instrument True Active Time Cost Attribution Simulation Engine

## Project Overview

This project uses SimPy discrete event simulation technology to model the complete lifecycle of surgical instrument packs flowing from the Central Sterile Supply Department (CSSD) to the operating room. The core objective is to calculate the "true active time" and "frozen time" for each instrument, and attribute costs to respective clinical departments, providing data support for operating room efficiency optimization and cost control.

## Features

- **Synthetic Data Generator**: Generates instrument ledgers and surgical demand data with flexible configuration
- **SimPy Discrete Event Simulation Engine**: Simulates complete instrument flow between CSSD and operating rooms
- **Instrument State Machine Model**: Models six-state transitions: RECEIVED → CLEANING → STERILIZING → PACKED → STORED → IN_USE
- **Cost Attribution Calculator**: Calculates instrument holding costs and usage costs per department
- **HTML Gantt Chart Visualization**: Intuitive display of instrument timelines with frozen periods highlighted in red
- **Frozen Time Analysis Engine**: Identifies bottleneck nodes in instrument flow and generates improvement suggestions
- **CLI Interactive Tool**: Run the complete simulation workflow directly from the command line

## Tech Stack

- **Python 3.8+**
- **SimPy 4.0+**: Discrete event simulation
- **Pandas**: Data processing
- **NumPy**: Numerical computation
- **Plotly**: HTML visualization charts
- **Click**: Command-line interaction

## Installation

```bash
pip install -r requirements.txt
```

## Usage Examples

### Quick Start (Run Complete Workflow)

```bash
python main.py all --days 7 --instruments 30
```

### Step-by-Step Execution

```bash
# Generate simulation data only
python main.py simulate --days 7 --instruments 30

# Generate cost report
python main.py report --log output/simulation_log.csv

# Generate Gantt chart
python main.py gantt --log output/simulation_log.csv

# Frozen time analysis
python main.py analyze --log output/simulation_log.csv
```

### CLI Help

```bash
python main.py --help
python main.py simulate --help
python main.py report --help
python main.py gantt --help
python main.py analyze --help
```

## Output Files

| File Name | Format | Description |
|-----------|--------|-------------|
| simulation_log.csv | CSV | Simulation event log, recording start time, end time, and duration for each instrument state |
| cost_report.txt | TXT | Department cost attribution summary (text format), including active cost, frozen cost, and total cost |
| cost_summary_by_dept.csv | CSV | Department cost summary (aggregated by department dimension) |
| cost_detail_by_instrument.csv | CSV | Cost detail per instrument (expanded by instrument dimension) |
| cost_trend_report.html | HTML | Daily cost trend line chart with summary cards and detail tables |
| instrument_gantt.html | HTML | Instrument flow timeline Gantt chart, frozen periods highlighted in red, supports filtering by department |
| bottleneck_report.html | HTML | Frozen time bottleneck analysis report with bottleneck node bar chart |
| bottleneck_nodes.csv | CSV | Bottleneck node statistics including node name, average wait time, and ranking |
| instrument_frozen.csv | CSV | Instrument frozen time detail including frozen count and total frozen time per instrument |
| dept_comparison_report.html | HTML | Department active time vs frozen time comparison bar chart with bottleneck department alerts |
| sample_instruments.csv | CSV | Synthetic instrument ledger data (simulate command input) |
| sample_surgery_demands.csv | CSV | Synthetic surgical demand data (simulate command input) |

## Directory Structure

```
instrument-true-active-time-simulator/
├── README.md
├── README_EN.md
├── requirements.txt
├── main.py
├── src/
│   ├── __init__.py
│   ├── data_generator.py      # Synthetic data generator
│   ├── instrument_state.py    # Instrument state machine model
│   ├── simulation_engine.py   # SimPy simulation engine
│   ├── cost_attributor.py     # Cost attribution calculator
│   ├── gantt_generator.py     # Gantt chart visualization generator
│   ├── frozen_analyzer.py     # Frozen time analysis engine
│   └── cli.py                 # CLI interaction entry point
├── data/
│   ├── config.json            # Simulation parameter configuration
│   ├── sample_instruments.csv  # Sample instrument data
│   └── sample_surgery_demands.csv # Sample surgical demand data
└── output/                    # Simulation output directory
```

## Core Concepts

### True Active Time

Time when an instrument is in IN_USE (during surgery) or STERILIZING (being sterilized) state, considered truly value-creating active time.

### Frozen Time

Time when an instrument is in CLEANING (waiting for cleaning) or STORED (waiting in storage) state. This time is not effectively utilized and represents a "frozen" cost that needs optimization.

### Cost Attribution

Distributes the holding cost and usage cost of each instrument to the actual department using it, facilitating departmental cost accounting and efficiency improvement.

## License

MIT License

---

## Support the Author

If you find this project helpful, feel free to buy me a coffee! ☕

![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Chain | Address |
|-------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
