"""
成本归因计算器
计算每把器械的「真实活跃时长」和「冰冻时长」，归因到各科室成本分摊
"""

import csv
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .instrument_state import StateType
from .simulation_engine import EventLog

try:
    import plotly.graph_objects as go
    import plotly.express as px
    from plotly.subplots import make_subplots
    PLOTLY_AVAILABLE = True
except ImportError:
    PLOTLY_AVAILABLE = False


# 成本参数（每分钟成本：元/分钟）
COST_PARAMS = {
    "active_usage_cost": 2.0,       # IN_USE 活跃使用成本（元/分钟）
    "sterilizing_cost": 1.5,         # STERILIZING 灭菌成本（元/分钟）
    "cleaning_wait_cost": 0.3,       # CLEANING 等待清洗成本（元/分钟）
    "stored_wait_cost": 0.2,         # STORED 等待领用成本（元/分钟）
    "frozen_penalty": 0.5,           # 冰冻惩罚系数（乘以冰冻时长）
}


@dataclass
class InstrumentCostRecord:
    """单把器械的成本记录"""
    instrument_id: str
    instrument_type: str
    department: str
    active_time_minutes: float      # 真实活跃时长（IN_USE + STERILIZING）
    frozen_time_minutes: float      # 冰冻时长（CLEANING等待 + STORED等待）
    total_time_minutes: float       # 总时长
    active_cost: float              # 活跃成本
    frozen_cost: float              # 冰冻成本
    total_cost: float               # 总成本


@dataclass
class DeptCostSummary:
    """科室成本汇总"""
    department: str
    instrument_count: int
    total_active_time: float
    total_frozen_time: float
    total_cost: float
    active_cost: float
    frozen_cost: float
    avg_frozen_ratio: float         # 平均冰冻时长占比


def load_simulation_log(log_file: str) -> List[EventLog]:
    """
    从 CSV 文件加载仿真日志

    Args:
        log_file: 日志文件路径

    Returns:
        事件日志列表
    """
    logs = []
    with open(log_file, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            logs.append(EventLog(
                timestamp=datetime.strptime(row["timestamp"], "%Y-%m-%d %H:%M:%S"),
                instrument_id=row["instrument_id"],
                state=row["state"],
                department=row["department"],
                duration_minutes=float(row["duration_minutes"]),
                surgery_id=row["surgery_id"] if row["surgery_id"] else None,
                event_type=row["event_type"]
            ))
    return logs


def load_instruments_from_csv(file_path: str) -> Dict[str, dict]:
    """
    从 CSV 文件加载器械台账

    Args:
        file_path: CSV 文件路径

    Returns:
        器械ID到器械信息的字典
    """
    instruments = {}
    with open(file_path, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            instruments[row["instrument_id"]] = {
                "instrument_id": row["instrument_id"],
                "instrument_type": row["instrument_type"],
                "department": row["department"]
            }
    return instruments


def calculate_active_time(instrument_id: str, logs: List[EventLog]) -> Tuple[float, float]:
    """
    计算单把器械的活跃时长

    Args:
        instrument_id: 器械ID
        logs: 事件日志列表

    Returns:
        (活跃时长, 冰冻时长) 元组，单位：分钟
    """
    instrument_logs = [log for log in logs if log.instrument_id == instrument_id]

    # 按时间排序
    instrument_logs.sort(key=lambda x: x.timestamp)

    active_time = 0.0
    frozen_time = 0.0

    # 真实活跃状态：IN_USE, STERILIZING
    active_states = {StateType.IN_USE.value, StateType.STERILIZING.value}
    # 冰冻状态：CLEANING, STORED
    frozen_states = {StateType.CLEANING.value, StateType.STORED.value}

    for log in instrument_logs:
        if log.state in active_states:
            active_time += log.duration_minutes
        elif log.state in frozen_states:
            frozen_time += log.duration_minutes

    return active_time, frozen_time


def calculate_frozen_time(instrument_id: str, logs: List[EventLog]) -> float:
    """
    计算单把器械的冰冻时长

    Args:
        instrument_id: 器械ID
        logs: 事件日志列表

    Returns:
        冰冻时长，单位：分钟
    """
    _, frozen_time = calculate_active_time(instrument_id, logs)
    return frozen_time


def calculate_instrument_costs(
    instrument_id: str,
    logs: List[EventLog],
    instrument_info: Dict[str, dict],
    cost_params: Dict = None
) -> InstrumentCostRecord:
    """
    计算单把器械的成本

    Args:
        instrument_id: 器械ID
        logs: 事件日志列表
        instrument_info: 器械台账信息
        cost_params: 成本参数

    Returns:
        器械成本记录
    """
    params = cost_params or COST_PARAMS

    # 校验成本参数
    if not params.get("active_usage_cost") or params["active_usage_cost"] < 0:
        params["active_usage_cost"] = COST_PARAMS["active_usage_cost"]
    if not params.get("stored_wait_cost") or params["stored_wait_cost"] < 0:
        params["stored_wait_cost"] = COST_PARAMS["stored_wait_cost"]
    if not params.get("frozen_penalty") or params["frozen_penalty"] < 0:
        params["frozen_penalty"] = COST_PARAMS["frozen_penalty"]

    active_time, frozen_time = calculate_active_time(instrument_id, logs)
    total_time = active_time + frozen_time

    # 计算成本
    active_cost = active_time * params["active_usage_cost"]
    frozen_cost = frozen_time * params["stored_wait_cost"] * params.get("frozen_penalty", 1.0)
    total_cost = active_cost + frozen_cost

    info = instrument_info.get(instrument_id, {
        "instrument_type": "未知",
        "department": "未知"
    })

    return InstrumentCostRecord(
        instrument_id=instrument_id,
        instrument_type=info.get("instrument_type", "未知"),
        department=info.get("department", "未知"),
        active_time_minutes=active_time,
        frozen_time_minutes=frozen_time,
        total_time_minutes=total_time,
        active_cost=active_cost,
        frozen_cost=frozen_cost,
        total_cost=total_cost
    )


def attribute_cost_by_dept(
    instruments: Dict[str, dict],
    logs: List[EventLog],
    cost_params: Dict = None
) -> Tuple[List[InstrumentCostRecord], List[DeptCostSummary]]:
    """
    将器械成本归因到各科室

    Args:
        instruments: 器械台账字典
        logs: 事件日志列表
        cost_params: 成本参数

    Returns:
        (器械成本记录列表, 科室成本汇总列表)
    """
    if not instruments:
        # 返回空结果
        return [], []

    # 计算每把器械的成本
    instrument_records = []
    for ins_id in instruments.keys():
        record = calculate_instrument_costs(ins_id, logs, instruments, cost_params)
        instrument_records.append(record)

    # 按科室汇总
    dept_stats = defaultdict(lambda: {
        "instrument_count": 0,
        "total_active_time": 0.0,
        "total_frozen_time": 0.0,
        "active_cost": 0.0,
        "frozen_cost": 0.0,
        "total_cost": 0.0
    })

    for record in instrument_records:
        dept = record.department
        stats = dept_stats[dept]
        stats["instrument_count"] += 1
        stats["total_active_time"] += record.active_time_minutes
        stats["total_frozen_time"] += record.frozen_time_minutes
        stats["active_cost"] += record.active_cost
        stats["frozen_cost"] += record.frozen_cost
        stats["total_cost"] += record.total_cost

    # 生成科室汇总
    dept_summaries = []
    for dept, stats in sorted(dept_stats.items()):
        total_time = stats["total_active_time"] + stats["total_frozen_time"]
        avg_frozen_ratio = (stats["total_frozen_time"] / total_time * 100) if total_time > 0 else 0.0

        dept_summaries.append(DeptCostSummary(
            department=dept,
            instrument_count=stats["instrument_count"],
            total_active_time=stats["total_active_time"],
            total_frozen_time=stats["total_frozen_time"],
            total_cost=stats["total_cost"],
            active_cost=stats["active_cost"],
            frozen_cost=stats["frozen_cost"],
            avg_frozen_ratio=avg_frozen_ratio
        ))

    return instrument_records, dept_summaries


def generate_cost_report(
    results: Tuple[List[InstrumentCostRecord], List[DeptCostSummary]],
    output_path: str,
    include_instrument_details: bool = True
) -> None:
    """
    生成成本报表

    Args:
        results: (器械成本记录列表, 科室成本汇总列表)
        output_path: 输出文件路径
        include_instrument_details: 是否包含器械明细
    """
    instrument_records, dept_summaries = results

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w", newline="", encoding="utf-8-sig") as f:
        # 写入科室汇总
        f.write("=" * 80 + "\n")
        f.write("科室成本汇总\n")
        f.write("=" * 80 + "\n")

        writer = csv.writer(f)
        writer.writerow([
            "科室", "器械数量", "活跃时长(分钟)", "冰冻时长(分钟)",
            "活跃成本(元)", "冰冻成本(元)", "总成本(元)", "冰冻时长占比(%)"
        ])

        total_cost = 0.0
        for summary in dept_summaries:
            writer.writerow([
                summary.department,
                summary.instrument_count,
                f"{summary.total_active_time:.2f}",
                f"{summary.total_frozen_time:.2f}",
                f"{summary.active_cost:.2f}",
                f"{summary.frozen_cost:.2f}",
                f"{summary.total_cost:.2f}",
                f"{summary.avg_frozen_ratio:.2f}"
            ])
            total_cost += summary.total_cost

        writer.writerow([])  # 空行
        writer.writerow(["合计", "", "", "", "", "", f"{total_cost:.2f}"])

        # 写入器械明细
        if include_instrument_details:
            f.write("\n" + "=" * 80 + "\n")
            f.write("器械成本明细\n")
            f.write("=" * 80 + "\n")

            detail_writer = csv.writer(f)
            detail_writer.writerow([
                "器械ID", "器械类型", "所属科室", "活跃时长(分钟)", "冰冻时长(分钟)",
                "总时长(分钟)", "活跃成本(元)", "冰冻成本(元)", "总成本(元)"
            ])

            for record in sorted(instrument_records, key=lambda x: x.total_cost, reverse=True):
                detail_writer.writerow([
                    record.instrument_id,
                    record.instrument_type,
                    record.department,
                    f"{record.active_time_minutes:.2f}",
                    f"{record.frozen_time_minutes:.2f}",
                    f"{record.total_time_minutes:.2f}",
                    f"{record.active_cost:.2f}",
                    f"{record.frozen_cost:.2f}",
                    f"{record.total_cost:.2f}"
                ])


def generate_cost_report_csv(
    results: Tuple[List[InstrumentCostRecord], List[DeptCostSummary]],
    output_dir: str
) -> Tuple[str, str]:
    """
    生成 CSV 格式的成本报表

    Args:
        results: (器械成本记录列表, 科室成本汇总列表)
        output_dir: 输出目录

    Returns:
        (科室汇总CSV路径, 器械明细CSV路径)
    """
    instrument_records, dept_summaries = results
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    # 科室汇总 CSV
    dept_summary_path = output_path / "cost_summary_by_dept.csv"
    with open(dept_summary_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow([
            "科室", "器械数量", "活跃时长(分钟)", "冰冻时长(分钟)",
            "活跃成本(元)", "冰冻成本(元)", "总成本(元)", "冰冻时长占比(%)"
        ])

        for summary in dept_summaries:
            writer.writerow([
                summary.department,
                summary.instrument_count,
                f"{summary.total_active_time:.2f}",
                f"{summary.total_frozen_time:.2f}",
                f"{summary.active_cost:.2f}",
                f"{summary.frozen_cost:.2f}",
                f"{summary.total_cost:.2f}",
                f"{summary.avg_frozen_ratio:.2f}"
            ])

    # 器械明细 CSV
    instrument_detail_path = output_path / "cost_detail_by_instrument.csv"
    with open(instrument_detail_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow([
            "器械ID", "器械类型", "所属科室", "活跃时长(分钟)", "冰冻时长(分钟)",
            "总时长(分钟)", "活跃成本(元)", "冰冻成本(元)", "总成本(元)"
        ])

        for record in sorted(instrument_records, key=lambda x: x.total_cost, reverse=True):
            writer.writerow([
                record.instrument_id,
                record.instrument_type,
                record.department,
                f"{record.active_time_minutes:.2f}",
                f"{record.frozen_time_minutes:.2f}",
                f"{record.total_time_minutes:.2f}",
                f"{record.active_cost:.2f}",
                f"{record.frozen_cost:.2f}",
                f"{record.total_cost:.2f}"
            ])

    return str(dept_summary_path), str(instrument_detail_path)


def print_cost_summary(dept_summaries: List[DeptCostSummary]) -> None:
    """
    打印科室成本汇总到控制台

    Args:
        dept_summaries: 科室成本汇总列表
    """
    print("\n" + "=" * 80)
    print("科室成本汇总")
    print("=" * 80)
    print(f"{'科室':<10} {'器械数':>8} {'活跃时长':>12} {'冰冻时长':>12} {'总成本':>12} {'冰冻占比':>10}")
    print("-" * 80)

    total_cost = 0.0
    for summary in dept_summaries:
        print(
            f"{summary.department:<10} "
            f"{summary.instrument_count:>8} "
            f"{summary.total_active_time:>10.1f}m "
            f"{summary.total_frozen_time:>10.1f}m "
            f"{summary.total_cost:>10.2f}元 "
            f"{summary.avg_frozen_ratio:>8.1f}%"
        )
        total_cost += summary.total_cost

    print("-" * 80)
    print(f"{'合计':<10} {'':>8} {'':>12} {'':>12} {total_cost:>10.2f}元")


def calculate_daily_trend(logs: List[EventLog]) -> List[Dict]:
    """
    计算每日成本趋势

    Args:
        logs: 事件日志列表

    Returns:
        每日成本趋势列表，每项包含：
        date, active_cost, frozen_cost, total_cost,
        active_time, frozen_time, total_time
    """
    # 按日期分组
    daily_data = defaultdict(lambda: {
        "active_time": 0.0,
        "frozen_time": 0.0,
        "total_time": 0.0,
        "active_cost": 0.0,
        "frozen_cost": 0.0,
        "total_cost": 0.0
    })

    # 真实活跃状态和冰冻状态
    active_states = {StateType.IN_USE.value, StateType.STERILIZING.value}
    frozen_states = {StateType.CLEANING.value, StateType.STORED.value}

    for log in logs:
        date_key = log.timestamp.strftime("%Y-%m-%d")
        entry = daily_data[date_key]

        if log.state in active_states:
            entry["active_time"] += log.duration_minutes
            entry["active_cost"] += log.duration_minutes * COST_PARAMS["active_usage_cost"]
        elif log.state in frozen_states:
            entry["frozen_time"] += log.duration_minutes
            entry["frozen_cost"] += (
                log.duration_minutes *
                COST_PARAMS["stored_wait_cost"] *
                COST_PARAMS.get("frozen_penalty", 1.0)
            )

    # 计算总成本并排序
    result = []
    for date_key in sorted(daily_data.keys()):
        entry = daily_data[date_key]
        entry["total_time"] = entry["active_time"] + entry["frozen_time"]
        entry["total_cost"] = entry["active_cost"] + entry["frozen_cost"]
        entry["date"] = date_key
        result.append(entry)

    return result


def create_cost_trend_chart(daily_costs: List[Dict], output_path: str = None) -> str:
    """
    生成每日成本趋势折线图（HTML）

    Args:
        daily_costs: 每日成本趋势列表
        output_path: 输出文件路径（可选）

    Returns:
        HTML 字符串或文件路径
    """
    if not PLOTLY_AVAILABLE:
        return "// plotly not available, skipping trend chart"

    if not daily_costs:
        return "// no data for trend chart"

    dates = [d["date"] for d in daily_costs]
    active_costs = [d["active_cost"] for d in daily_costs]
    frozen_costs = [d["frozen_cost"] for d in daily_costs]
    total_costs = [d["total_cost"] for d in daily_costs]

    fig = make_subplots(specs=[[{"secondary_y": True}]])

    # 活跃成本线
    fig.add_trace(
        go.Scatter(
            x=dates,
            y=active_costs,
            name="活跃成本（元）",
            mode="lines+markers",
            line=dict(color="#2ecc71", width=2),
            marker=dict(size=8)
        ),
        secondary_y=False
    )

    # 冰冻成本线
    fig.add_trace(
        go.Scatter(
            x=dates,
            y=frozen_costs,
            name="冰冻成本（元）",
            mode="lines+markers",
            line=dict(color="#e74c3c", width=2),
            marker=dict(size=8)
        ),
        secondary_y=False
    )

    # 总成本线
    fig.add_trace(
        go.Scatter(
            x=dates,
            y=total_costs,
            name="总成本（元）",
            mode="lines+markers",
            line=dict(color="#3498db", width=3, dash="dash"),
            marker=dict(symbol="diamond", size=10)
        ),
        secondary_y=False
    )

    fig.update_layout(
        title=dict(
            text="每日成本趋势",
            font=dict(size=20)
        ),
        xaxis_title="日期",
        yaxis_title="成本（元）",
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="center",
            x=0.5
        ),
        template="plotly_white",
        hovermode="x unified"
    )

    fig.update_yaxes(title_text="成本（元）", secondary_y=False)

    if output_path:
        fig.write_html(output_path)
        return output_path

    return fig.to_html(full_html=False, include_plotlyjs="cdn")


def generate_cost_trend_report(
    logs: List[EventLog],
    output_dir: str
) -> str:
    """
    生成成本趋势分析报告

    Args:
        logs: 事件日志列表
        output_dir: 输出目录

    Returns:
        生成的 HTML 报告文件路径
    """
    daily_costs = calculate_daily_trend(logs)

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    report_file = output_path / "cost_trend_report.html"

    if not daily_costs:
        # 无数据时生成空报告
        empty_html = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>成本趋势报告</title></head>
<body><h1>成本趋势报告</h1><p>暂无数据</p></body></html>"""
        with open(report_file, "w", encoding="utf-8") as f:
            f.write(empty_html)
        return str(report_file)

    trend_html = create_cost_trend_chart(daily_costs)

    # 构建完整 HTML 页面
    html_content = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="utf-8">
    <title>每日成本趋势分析报告</title>
    <style>
        body {{ font-family: Arial, sans-serif; margin: 40px; background: #f5f5f5; }}
        .container {{ max-width: 1200px; margin: 0 auto; background: white; padding: 30px; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.1); }}
        h1 {{ color: #2c3e50; border-bottom: 3px solid #3498db; padding-bottom: 10px; }}
        h2 {{ color: #34495e; margin-top: 30px; }}
        table {{ width: 100%; border-collapse: collapse; margin: 20px 0; }}
        th, td {{ padding: 12px; text-align: right; border: 1px solid #ddd; }}
        th {{ background: #3498db; color: white; }}
        tr:nth-child(even) {{ background: #f9f9f9; }}
        tr:hover {{ background: #f1f1f1; }}
        .summary {{ display: flex; gap: 20px; margin: 20px 0; }}
        .card {{ flex: 1; padding: 20px; border-radius: 8px; color: white; text-align: center; }}
        .card-active {{ background: linear-gradient(135deg, #2ecc71, #27ae60); }}
        .card-frozen {{ background: linear-gradient(135deg, #e74c3c, #c0392b); }}
        .card-total {{ background: linear-gradient(135deg, #3498db, #2980b9); }}
        .card h3 {{ margin: 0; font-size: 14px; opacity: 0.9; }}
        .card .value {{ font-size: 28px; font-weight: bold; margin: 10px 0 0 0; }}
    </style>
</head>
<body>
    <div class="container">
        <h1>每日成本趋势分析报告</h1>

        <div class="summary">
            <div class="card card-active">
                <h3>总活跃成本</h3>
                <div class="value">{sum(d['active_cost'] for d in daily_costs):.2f} 元</div>
            </div>
            <div class="card card-frozen">
                <h3>总冰冻成本</h3>
                <div class="value">{sum(d['frozen_cost'] for d in daily_costs):.2f} 元</div>
            </div>
            <div class="card card-total">
                <h3>总成本</h3>
                <div class="value">{sum(d['total_cost'] for d in daily_costs):.2f} 元</div>
            </div>
        </div>

        <h2>成本趋势折线图</h2>
        {trend_html}

        <h2>每日成本明细</h2>
        <table>
            <thead>
                <tr>
                    <th>日期</th>
                    <th>活跃时长(分钟)</th>
                    <th>冰冻时长(分钟)</th>
                    <th>总时长(分钟)</th>
                    <th>活跃成本(元)</th>
                    <th>冰冻成本(元)</th>
                    <th>总成本(元)</th>
                </tr>
            </thead>
            <tbody>
                {''.join(f'''<tr>
                    <td style="text-align:center">{d['date']}</td>
                    <td>{d['active_time']:.2f}</td>
                    <td>{d['frozen_time']:.2f}</td>
                    <td>{d['total_time']:.2f}</td>
                    <td>{d['active_cost']:.2f}</td>
                    <td>{d['frozen_cost']:.2f}</td>
                    <td><strong>{d['total_cost']:.2f}</strong></td>
                </tr>''' for d in daily_costs)}
            </tbody>
        </table>
    </div>
</body>
</html>"""

    with open(report_file, "w", encoding="utf-8") as f:
        f.write(html_content)

    return str(report_file)


if __name__ == "__main__":
    import sys
    from pathlib import Path

    # 测试成本归因计算器
    print("=== 成本归因计算器测试 ===\n")

    # 检查示例数据是否存在
    log_file = "output/simulation_log.csv"
    instruments_file = "data/sample_instruments.csv"

    if not Path(log_file).exists():
        print(f"错误：仿真日志文件不存在: {log_file}")
        print("请先运行仿真引擎生成日志文件")
        sys.exit(1)

    # 加载数据
    print(f"加载仿真日志: {log_file}")
    logs = load_simulation_log(log_file)
    print(f"  共 {len(logs)} 条事件记录")

    # 加载器械台账（如果存在）
    instruments = {}
    if Path(instruments_file).exists():
        print(f"加载器械台账: {instruments_file}")
        instruments = load_instruments_from_csv(instruments_file)
        print(f"  共 {len(instruments)} 把器械")
    else:
        # 从日志中提取器械信息
        print("从日志中提取器械信息...")
        instrument_ids = set(log.instrument_id for log in logs)
        for ins_id in instrument_ids:
            instruments[ins_id] = {
                "instrument_id": ins_id,
                "instrument_type": "未知",
                "department": "未知"
            }
        print(f"  共 {len(instruments)} 把器械")

    # 计算成本归因
    print("\n计算成本归因...")
    results = attribute_cost_by_dept(instruments, logs)

    # 打印汇总
    _, dept_summaries = results
    print_cost_summary(dept_summaries)

    # 生成报表
    output_path = "output/cost_report.csv"
    print(f"\n生成成本报表: {output_path}")
    generate_cost_report(results, output_path)

    # 生成 CSV
    print("\n生成 CSV 报表...")
    summary_csv, detail_csv = generate_cost_report_csv(results, "output")
    print(f"  科室汇总: {summary_csv}")
    print(f"  器械明细: {detail_csv}")

    print("\n成本归因计算完成！")