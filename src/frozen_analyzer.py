"""
冰冻时段分析引擎
识别器械停滞最长的节点，生成瓶颈分析报告和 HTML 可视化
"""

import csv
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import plotly.graph_objects as go


# 冰冻状态定义
FROZEN_STATES = {"CLEANING", "STORED"}

# 节点名称映射
NODE_NAMES = {
    "CLEANING": "清洗节点",
    "STERILIZING": "灭菌节点",
    "PACKED": "打包节点",
    "STORED": "存储节点",
    "IN_USE": "使用节点",
    "RECEIVED": "回收节点"
}


@dataclass
class BottleneckNode:
    """瓶颈节点统计"""
    node_name: str
    state: str
    total_wait_count: int          # 进入等待的总次数
    total_wait_time: float         # 总等待时长（分钟）
    avg_wait_time: float           # 平均等待时长（分钟）
    max_wait_time: float           # 最大等待时长（分钟）
    min_wait_time: float           # 最小等待时长（分钟）
    instruments_affected: int       # 受影响的器械数量


@dataclass
class InstrumentFrozenRecord:
    """器械冰冻记录"""
    instrument_id: str
    instrument_type: str
    department: str
    total_time: float              # 总时长
    active_time: float              # 活跃时长
    frozen_time: float             # 冰冻时长
    frozen_ratio: float            # 冰冻时长占比（%）
    frozen_episodes: int           # 冰冻次数
    longest_frozen_episode: float  # 最长冰冻时段（分钟）


@dataclass
class FrozenAnalysisResult:
    """冰冻分析结果"""
    bottleneck_nodes: List[BottleneckNode]
    instrument_records: List[InstrumentFrozenRecord]
    overall_frozen_ratio: float
    total_instruments: int
    most_bottleneck_node: str


def load_simulation_log(log_file: str) -> List[Dict]:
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
            logs.append({
                "timestamp": datetime.strptime(row["timestamp"], "%Y-%m-%d %H:%M:%S"),
                "instrument_id": row["instrument_id"],
                "state": row["state"],
                "department": row["department"],
                "duration_minutes": float(row["duration_minutes"]),
                "surgery_id": row["surgery_id"] if row["surgery_id"] else None,
                "event_type": row["event_type"]
            })
    return logs


def calculate_frozen_ratio(instrument_id: str, logs: List[Dict]) -> Tuple[float, int, float]:
    """
    计算单把器械的冰冻时长占比

    Args:
        instrument_id: 器械ID
        logs: 事件日志列表

    Returns:
        (冰冻时长, 冰冻次数, 最长冰冻时段) 元组
    """
    instrument_logs = [log for log in logs if log["instrument_id"] == instrument_id]
    instrument_logs.sort(key=lambda x: x["timestamp"])

    frozen_time = 0.0
    frozen_episodes = 0
    longest_frozen_episode = 0.0
    current_frozen_episode = 0.0

    for log in instrument_logs:
        if log["state"] in FROZEN_STATES:
            frozen_time += log["duration_minutes"]
            current_frozen_episode += log["duration_minutes"]
            frozen_episodes += 1
            longest_frozen_episode = max(longest_frozen_episode, current_frozen_episode)
        else:
            current_frozen_episode = 0.0

    return frozen_time, frozen_episodes, longest_frozen_episode


def rank_instruments_by_frozen(logs: List[Dict]) -> List[InstrumentFrozenRecord]:
    """
    按冰冻时长排序器械

    Args:
        logs: 事件日志列表

    Returns:
        器械冰冻记录列表（按冰冻时长降序）
    """
    # 获取所有唯一的器械
    instrument_ids = set(log["instrument_id"] for log in logs)

    records = []
    for ins_id in instrument_ids:
        ins_logs = [log for log in logs if log["instrument_id"] == ins_id]

        # 计算活跃时长
        active_time = sum(
            log["duration_minutes"]
            for log in ins_logs
            if log["state"] not in FROZEN_STATES
        )

        # 计算冰冻时长
        frozen_time, frozen_episodes, longest_episode = calculate_frozen_ratio(ins_id, logs)
        total_time = active_time + frozen_time

        # 计算冰冻占比
        frozen_ratio = (frozen_time / total_time * 100) if total_time > 0 else 0.0

        # 获取器械类型和科室（从第一条记录获取）
        first_log = ins_logs[0] if ins_logs else None
        instrument_type = first_log["instrument_id"][:4] if first_log else "未知"  # 简单类型推断

        # 从 department 字段获取科室
        department = first_log["department"] if first_log else "未知"

        records.append(InstrumentFrozenRecord(
            instrument_id=ins_id,
            instrument_type=instrument_type,
            department=department,
            total_time=total_time,
            active_time=active_time,
            frozen_time=frozen_time,
            frozen_ratio=frozen_ratio,
            frozen_episodes=frozen_episodes,
            longest_frozen_episode=longest_episode
        ))

    # 按冰冻时长降序排序
    records.sort(key=lambda x: x.frozen_time, reverse=True)
    return records


def detect_bottleneck_nodes(logs: List[Dict]) -> List[BottleneckNode]:
    """
    统计各节点平均等待时长，识别瓶颈节点

    Args:
        logs: 事件日志列表

    Returns:
        瓶颈节点列表（按总等待时长降序）
    """
    # 按节点统计等待时长
    node_stats = defaultdict(lambda: {
        "total_wait_time": 0.0,
        "wait_count": 0,
        "min_wait_time": float("inf"),
        "max_wait_time": 0.0,
        "instruments": set()
    })

    # 获取每个器械的日志
    instrument_ids = set(log["instrument_id"] for log in logs)

    for ins_id in instrument_ids:
        ins_logs = [log for log in logs if log["instrument_id"] == ins_id]
        ins_logs.sort(key=lambda x: x["timestamp"])

        for log in ins_logs:
            state = log["state"]
            duration = log["duration_minutes"]

            if state in FROZEN_STATES and duration > 0:
                stats = node_stats[state]
                stats["total_wait_time"] += duration
                stats["wait_count"] += 1
                stats["min_wait_time"] = min(stats["min_wait_time"], duration)
                stats["max_wait_time"] = max(stats["max_wait_time"], duration)
                stats["instruments"].add(ins_id)

    # 转换为 BottleneckNode 对象
    bottlenecks = []
    for state, stats in node_stats.items():
        if stats["wait_count"] > 0:
            avg_time = stats["total_wait_time"] / stats["wait_count"]
            bottlenecks.append(BottleneckNode(
                node_name=NODE_NAMES.get(state, state),
                state=state,
                total_wait_count=stats["wait_count"],
                total_wait_time=stats["total_wait_time"],
                avg_wait_time=avg_time,
                max_wait_time=stats["max_wait_time"],
                min_wait_time=stats["min_wait_time"] if stats["min_wait_time"] != float("inf") else 0.0,
                instruments_affected=len(stats["instruments"])
            ))

    # 按总等待时长降序排序
    bottlenecks.sort(key=lambda x: x.total_wait_time, reverse=True)
    return bottlenecks


def analyze_frozen(logs: List[Dict]) -> FrozenAnalysisResult:
    """
    执行完整的冰冻时段分析

    Args:
        logs: 事件日志列表

    Returns:
        冰冻分析结果
    """
    # 检测瓶颈节点
    bottleneck_nodes = detect_bottleneck_nodes(logs)

    # 排序器械冰冻记录
    instrument_records = rank_instruments_by_frozen(logs)

    # 计算总体冰冻占比
    total_active = sum(r.active_time for r in instrument_records)
    total_frozen = sum(r.frozen_time for r in instrument_records)
    overall_frozen_ratio = (total_frozen / (total_active + total_frozen) * 100) if (total_active + total_frozen) > 0 else 0.0

    # 找出最大瓶颈节点
    most_bottleneck_node = bottleneck_nodes[0].node_name if bottleneck_nodes else "无"

    return FrozenAnalysisResult(
        bottleneck_nodes=bottleneck_nodes,
        instrument_records=instrument_records,
        overall_frozen_ratio=overall_frozen_ratio,
        total_instruments=len(instrument_records),
        most_bottleneck_node=most_bottleneck_node
    )


def create_bottleneck_bar_chart(bottlenecks: List[BottleneckNode]) -> go.Figure:
    """
    创建瓶颈节点柱状图

    Args:
        bottlenecks: 瓶颈节点列表

    Returns:
        Plotly Figure 对象
    """
    if not bottlenecks:
        # 返回空图表
        fig = go.Figure()
        fig.update_layout(
            title="瓶颈节点分析 - 无数据",
            xaxis=dict(title="节点"),
            yaxis=dict(title="等待时长（分钟）")
        )
        return fig

    node_names = [b.node_name for b in bottlenecks]
    avg_times = [b.avg_wait_time for b in bottlenecks]
    max_times = [b.max_wait_time for b in bottlenecks]

    fig = go.Figure()

    # 平均等待时长
    fig.add_trace(go.Bar(
        x=node_names,
        y=avg_times,
        name="平均等待时长",
        marker_color="#007bff",
        text=[f"{t:.1f}分钟" for t in avg_times],
        textposition="auto"
    ))

    # 最大等待时长
    fig.add_trace(go.Bar(
        x=node_names,
        y=max_times,
        name="最大等待时长",
        marker_color="#dc3545",
        text=[f"{t:.1f}分钟" for t in max_times],
        textposition="auto"
    ))

    fig.update_layout(
        title="瓶颈节点等待时长分析",
        xaxis=dict(title="节点", tickangle=-15),
        yaxis=dict(title="等待时长（分钟）"),
        barmode="group",
        height=400,
        plot_bgcolor="#ffffff",
        paper_bgcolor="#ffffff",
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1
        )
    )

    return fig


def create_instrument_frozen_chart(records: List[InstrumentFrozenRecord], top_n: int = 20) -> go.Figure:
    """
    创建器械冰冻时长排名图

    Args:
        records: 器械冰冻记录列表
        top_n: 显示前N个

    Returns:
        Plotly Figure 对象
    """
    # 取前N个
    top_records = records[:top_n] if len(records) > top_n else records

    if not top_records:
        fig = go.Figure()
        fig.update_layout(title="器械冰冻时长排名 - 无数据")
        return fig

    instrument_ids = [r.instrument_id[-8:] for r in top_records]  # 截取后8位
    frozen_times = [r.frozen_time for r in top_records]
    frozen_ratios = [r.frozen_ratio for r in top_records]

    fig = go.Figure()

    # 冰冻时长
    fig.add_trace(go.Bar(
        x=instrument_ids,
        y=frozen_times,
        name="冰冻时长（分钟）",
        marker_color="#ff6b6b",
        text=[f"{t:.1f}分钟" for t in frozen_times],
        textposition="auto"
    ))

    # 冰冻占比（次坐标轴）
    fig.add_trace(go.Scatter(
        x=instrument_ids,
        y=frozen_ratios,
        name="冰冻占比（%）",
        yaxis="y2",
        mode="lines+markers",
        marker_color="#dc3545",
        line=dict(width=2)
    ))

    fig.update_layout(
        title=f"器械冰冻时长排名（Top {len(top_records)}）",
        xaxis=dict(title="器械ID（后8位）", tickangle=-30),
        yaxis=dict(title="冰冻时长（分钟）", side="left"),
        yaxis2=dict(
            title="冰冻占比（%）",
            side="right",
            overlaying="y",
            tickformat=".1f",
            showgrid=False
        ),
        height=450,
        plot_bgcolor="#ffffff",
        paper_bgcolor="#ffffff",
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.05,
            xanchor="right",
            x=1
        )
    )

    return fig


def create_department_frozen_chart(records: List[InstrumentFrozenRecord]) -> go.Figure:
    """
    创建科室冰冻对比图

    Args:
        records: 器械冰冻记录列表

    Returns:
        Plotly Figure 对象
    """
    # 按科室汇总
    dept_stats = defaultdict(lambda: {"frozen_time": 0.0, "active_time": 0.0, "count": 0})

    for record in records:
        dept_stats[record.department]["frozen_time"] += record.frozen_time
        dept_stats[record.department]["active_time"] += record.active_time
        dept_stats[record.department]["count"] += 1

    # 计算各科室平均冰冻占比
    dept_data = []
    for dept, stats in dept_stats.items():
        total = stats["frozen_time"] + stats["active_time"]
        ratio = (stats["frozen_time"] / total * 100) if total > 0 else 0.0
        avg_frozen = stats["frozen_time"] / stats["count"] if stats["count"] > 0 else 0.0
        dept_data.append({
            "department": dept,
            "frozen_time": stats["frozen_time"],
            "avg_frozen_per_instrument": avg_frozen,
            "frozen_ratio": ratio,
            "instrument_count": stats["count"]
        })

    # 按总冰冻时长排序
    dept_data.sort(key=lambda x: x["frozen_time"], reverse=True)

    if not dept_data:
        fig = go.Figure()
        fig.update_layout(title="科室冰冻对比 - 无数据")
        return fig

    departments = [d["department"] for d in dept_data]
    frozen_times = [d["frozen_time"] for d in dept_data]
    avg_frozen_ratios = [d["frozen_ratio"] for d in dept_data]

    fig = go.Figure()

    # 总冰冻时长
    fig.add_trace(go.Bar(
        x=departments,
        y=frozen_times,
        name="总冰冻时长",
        marker_color="#ff6b6b",
        text=[f"{t:.1f}分钟" for t in frozen_times],
        textposition="auto"
    ))

    # 平均冰冻占比
    fig.add_trace(go.Scatter(
        x=departments,
        y=avg_frozen_ratios,
        name="平均冰冻占比（%）",
        yaxis="y2",
        mode="lines+markers",
        marker_color="#dc3545",
        line=dict(width=2)
    ))

    fig.update_layout(
        title="科室冰冻时长对比",
        xaxis=dict(title="科室", tickangle=-15),
        yaxis=dict(title="总冰冻时长（分钟）", side="left"),
        yaxis2=dict(
            title="平均冰冻占比（%）",
            side="right",
            overlaying="y",
            tickformat=".1f",
            showgrid=False
        ),
        height=400,
        plot_bgcolor="#ffffff",
        paper_bgcolor="#ffffff",
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1
        )
    )

    return fig


def generate_bottleneck_report(
    result: FrozenAnalysisResult,
    output_path: str
) -> None:
    """
    生成瓶颈分析 HTML 报告

    Args:
        result: 冰冻分析结果
        output_path: 输出文件路径
    """
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)

    # 生成图表
    bottleneck_chart = create_bottleneck_bar_chart(result.bottleneck_nodes)
    instrument_chart = create_instrument_frozen_chart(result.instrument_records, top_n=20)
    dept_chart = create_department_frozen_chart(result.instrument_records)

    # 生成瓶颈节点 HTML 表格
    bottleneck_rows = ""
    for bn in result.bottleneck_nodes:
        bottleneck_rows += f"""
        <tr>
            <td>{bn.node_name}</td>
            <td>{bn.state}</td>
            <td>{bn.total_wait_count}</td>
            <td>{bn.total_wait_time:.2f}</td>
            <td>{bn.avg_wait_time:.2f}</td>
            <td>{bn.max_wait_time:.2f}</td>
            <td>{bn.instruments_affected}</td>
        </tr>
        """

    # 生成器械冰冻记录 HTML 表格（前30条）
    instrument_rows = ""
    for rec in result.instrument_records[:30]:
        instrument_rows += f"""
        <tr>
            <td>{rec.instrument_id}</td>
            <td>{rec.department}</td>
            <td>{rec.frozen_time:.2f}</td>
            <td>{rec.active_time:.2f}</td>
            <td>{rec.frozen_ratio:.2f}%</td>
            <td>{rec.frozen_episodes}</td>
            <td>{rec.longest_frozen_episode:.2f}</td>
        </tr>
        """

    # 组装 HTML
    html_content = f"""
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>冰冻时段分析报告</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
            margin: 0;
            padding: 20px;
            background-color: #f5f5f5;
        }}
        .container {{
            max-width: 1400px;
            margin: 0 auto;
        }}
        h1 {{
            color: #333;
            border-bottom: 3px solid #dc3545;
            padding-bottom: 10px;
        }}
        h2 {{
            color: #555;
            margin-top: 30px;
            border-left: 4px solid #dc3545;
            padding-left: 10px;
        }}
        .summary-cards {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 15px;
            margin: 20px 0;
        }}
        .card {{
            background: white;
            border-radius: 8px;
            padding: 20px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        }}
        .card-title {{
            color: #666;
            font-size: 14px;
            margin-bottom: 5px;
        }}
        .card-value {{
            color: #333;
            font-size: 24px;
            font-weight: bold;
        }}
        .card-value.warning {{
            color: #dc3545;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
            background: white;
            border-radius: 8px;
            overflow: hidden;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
            margin: 15px 0;
        }}
        th {{
            background-color: #dc3545;
            color: white;
            padding: 12px;
            text-align: left;
            font-weight: 500;
        }}
        td {{
            padding: 10px 12px;
            border-bottom: 1px solid #eee;
        }}
        tr:hover {{
            background-color: #f8f8f8;
        }}
        .chart-container {{
            background: white;
            border-radius: 8px;
            padding: 20px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
            margin: 20px 0;
        }}
        .warning-text {{
            color: #dc3545;
            font-weight: bold;
        }}
    </style>
</head>
<body>
    <div class="container">
        <h1>手术器械冰冻时段分析报告</h1>

        <div class="summary-cards">
            <div class="card">
                <div class="card-title">总体冰冻占比</div>
                <div class="card-value warning">{result.overall_frozen_ratio:.2f}%</div>
            </div>
            <div class="card">
                <div class="card-title">器械总数</div>
                <div class="card-value">{result.total_instruments}</div>
            </div>
            <div class="card">
                <div class="card-title">最大瓶颈节点</div>
                <div class="card-value warning">{result.most_bottleneck_node}</div>
            </div>
            <div class="card">
                <div class="card-title">瓶颈节点数量</div>
                <div class="card-value">{len(result.bottleneck_nodes)}</div>
            </div>
        </div>

        <h2>瓶颈节点分析</h2>
        <div class="chart-container">
            {bottleneck_chart.to_html(full_html=False, include_plotlyjs=False)}
        </div>

        <table>
            <thead>
                <tr>
                    <th>节点名称</th>
                    <th>状态</th>
                    <th>等待次数</th>
                    <th>总等待时长(分钟)</th>
                    <th>平均等待时长(分钟)</th>
                    <th>最大等待时长(分钟)</th>
                    <th>受影响器械数</th>
                </tr>
            </thead>
            <tbody>
                {bottleneck_rows}
            </tbody>
        </table>

        <h2>器械冰冻排名（Top 30）</h2>
        <div class="chart-container">
            {instrument_chart.to_html(full_html=False, include_plotlyjs=False)}
        </div>

        <table>
            <thead>
                <tr>
                    <th>器械ID</th>
                    <th>科室</th>
                    <th>冰冻时长(分钟)</th>
                    <th>活跃时长(分钟)</th>
                    <th>冰冻占比(%)</th>
                    <th>冰冻次数</th>
                    <th>最长冰冻时段(分钟)</th>
                </tr>
            </thead>
            <tbody>
                {instrument_rows}
            </tbody>
        </table>

        <h2>科室冰冻对比</h2>
        <div class="chart-container">
            {dept_chart.to_html(full_html=False, include_plotlyjs=False)}
        </div>

        <p style="color: #666; margin-top: 30px;">
            <strong>分析说明：</strong><br>
            - 冰冻时段定义：器械处于 <span class="warning-text">清洗中（CLEANING）</span> 或 <span class="warning-text">存储中等待（STORED）</span> 的状态<br>
            - 冰冻占比 = 冰冻时长 / 总流转时长 × 100%<br>
            - 瓶颈节点：冰冻等待最严重的环节，是优化流转效率的关键
        </p>
    </div>
</body>
</html>
"""

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html_content)


def generate_frozen_csv(
    result: FrozenAnalysisResult,
    output_dir: str
) -> Tuple[str, str]:
    """
    生成冰冻分析 CSV 文件

    Args:
        result: 冰冻分析结果
        output_dir: 输出目录

    Returns:
        (瓶颈节点CSV路径, 器械冰冻CSV路径)
    """
    Path(output_dir).mkdir(parents=True, exist_ok=True)

    # 瓶颈节点 CSV
    bottleneck_path = Path(output_dir) / "bottleneck_nodes.csv"
    with open(bottleneck_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow([
            "节点名称", "状态", "等待次数", "总等待时长(分钟)",
            "平均等待时长(分钟)", "最大等待时长(分钟)", "受影响器械数"
        ])
        for bn in result.bottleneck_nodes:
            writer.writerow([
                bn.node_name, bn.state, bn.total_wait_count,
                f"{bn.total_wait_time:.2f}", f"{bn.avg_wait_time:.2f}",
                f"{bn.max_wait_time:.2f}", bn.instruments_affected
            ])

    # 器械冰冻 CSV
    instrument_path = Path(output_dir) / "instrument_frozen.csv"
    with open(instrument_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow([
            "器械ID", "科室", "总时长(分钟)", "活跃时长(分钟)",
            "冰冻时长(分钟)", "冰冻占比(%)", "冰冻次数", "最长冰冻时段(分钟)"
        ])
        for rec in result.instrument_records:
            writer.writerow([
                rec.instrument_id, rec.department,
                f"{rec.total_time:.2f}", f"{rec.active_time:.2f}",
                f"{rec.frozen_time:.2f}", f"{rec.frozen_ratio:.2f}",
                rec.frozen_episodes, f"{rec.longest_frozen_episode:.2f}"
            ])

    return str(bottleneck_path), str(instrument_path)


if __name__ == "__main__":
    import sys
    from pathlib import Path

    # 测试冰冻时段分析器
    print("=== 冰冻时段分析器测试 ===\n")

    log_file = "output/simulation_log.csv"

    if not Path(log_file).exists():
        print(f"错误：仿真日志文件不存在: {log_file}")
        print("请先运行仿真引擎生成日志文件")
        sys.exit(1)

    # 加载日志
    print(f"从 {log_file} 加载日志...")
    logs = load_simulation_log(log_file)
    print(f"  共 {len(logs)} 条事件记录")

    # 执行分析
    print("\n执行冰冻时段分析...")
    result = analyze_frozen(logs)

    # 打印汇总
    print(f"\n=== 分析结果汇总 ===")
    print(f"总体冰冻占比: {result.overall_frozen_ratio:.2f}%")
    print(f"器械总数: {result.total_instruments}")
    print(f"最大瓶颈节点: {result.most_bottleneck_node}")

    print("\n瓶颈节点排序:")
    for bn in result.bottleneck_nodes:
        print(f"  {bn.node_name}: 平均{bn.avg_wait_time:.2f}分钟, 共{bn.total_wait_count}次等待")

    # 生成报告
    output_path = "output/bottleneck_report.html"
    print(f"\n生成瓶颈分析报告: {output_path}")
    generate_bottleneck_report(result, output_path)

    # 生成 CSV
    print("\n生成 CSV 文件...")
    bottleneck_csv, instrument_csv = generate_frozen_csv(result, "output")
    print(f"  瓶颈节点: {bottleneck_csv}")
    print(f"  器械冰冻: {instrument_csv}")

    print("\n冰冻时段分析完成！")