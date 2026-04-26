"""
HTML 甘特图生成器
用 Plotly 输出器械流转时间线甘特图，标注「冰冻时段」高亮显示
"""

import csv
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import plotly.graph_objects as go


# 状态颜色映射
STATE_COLORS = {
    "IN_USE": "#28a745",       # 绿色 - 活跃使用
    "STERILIZING": "#007bff",   # 蓝色 - 灭菌中
    "CLEANING": "#ffc107",      # 黄色 - 清洗中
    "PACKED": "#6c757d",        # 灰蓝色 - 已打包
    "STORED": "#adb5bd",        # 浅灰色 - 存储中
    "RECEIVED": "#17a2b8",     # 青色 - 已接收
}

# 冰冻状态（需要高亮的时段）
FROZEN_STATES = {"CLEANING", "STORED"}


@dataclass
class GanttEvent:
    """甘特图事件"""
    instrument_id: str
    state: str
    start_time: datetime
    end_time: datetime
    duration_minutes: float
    department: str
    surgery_id: Optional[str] = None
    is_frozen: bool = False


def accumulate_multi_day(events: List[GanttEvent], days: int) -> List[GanttEvent]:
    """
    将事件按天数累计显示，将不同天的同一器械事件按天序排列

    Args:
        events: 原始事件列表
        days: 总天数

    Returns:
        累计后的事件列表（天数间隔以24小时为单位）
    """
    if not events or days <= 1:
        return events

    from datetime import timedelta

    # 按器械ID分组
    events_by_instrument = {}
    for event in events:
        if event.instrument_id not in events_by_instrument:
            events_by_instrument[event.instrument_id] = []
        events_by_instrument[event.instrument_id].append(event)

    accumulated = []
    day_offset = timedelta(days=1)

    for ins_id, ins_events in events_by_instrument.items():
        # 按时间排序
        sorted_events = sorted(ins_events, key=lambda x: x.start_time)

        for event in sorted_events:
            # 计算该事件属于第几天（从0开始）
            first_time = sorted_events[0].start_time
            day_num = (event.start_time - first_time).days

            if day_num >= days:
                continue  # 跳过超出范围的事件

            # 创建新的事件，添加天数偏移
            acc_event = GanttEvent(
                instrument_id=f"{event.instrument_id}",
                state=event.state,
                start_time=event.start_time + day_num * day_offset,
                end_time=event.end_time + day_num * day_offset,
                duration_minutes=event.duration_minutes,
                department=event.department,
                surgery_id=event.surgery_id,
                is_frozen=event.is_frozen
            )
            accumulated.append(acc_event)

    return accumulated


def load_simulation_log(log_file: str) -> List[GanttEvent]:
    """
    从 CSV 文件加载仿真日志

    Args:
        log_file: 日志文件路径

    Returns:
        甘特图事件列表
    """
    events = []
    with open(log_file, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            state = row["state"]
            duration = float(row["duration_minutes"])

            # 计算结束时间
            start_time = datetime.strptime(row["timestamp"], "%Y-%m-%d %H:%M:%S")
            end_time = start_time

            # 根据状态判断是否是冰冻时段
            is_frozen = state in FROZEN_STATES

            events.append(GanttEvent(
                instrument_id=row["instrument_id"],
                state=state,
                start_time=start_time,
                end_time=end_time,
                duration_minutes=duration,
                department=row["department"],
                surgery_id=row["surgery_id"] if row["surgery_id"] else None,
                is_frozen=is_frozen
            ))
    return events


def build_gantt_data(
    log: List[GanttEvent],
    instrument_ids: List[str] = None,
    departments: List[str] = None
) -> Tuple[List[str], List[go.Bar]]:
    """
    构建甘特图数据

    Args:
        log: 事件日志列表
        instrument_ids: 要显示的器械ID列表（None表示全部）
        departments: 要显示的科室列表（None表示全部）

    Returns:
        (器械ID列表, Plotly Bar列表)
    """
    # 按科室过滤
    if departments is not None:
        filtered_log = [e for e in log if e.department in departments]
    else:
        filtered_log = log

    if instrument_ids is None:
        # 获取所有唯一的器械ID
        instrument_ids = sorted(set(e.instrument_id for e in filtered_log))

    # 按器械ID和时间排序
    sorted_events = sorted(
        [e for e in filtered_log if e.instrument_id in instrument_ids],
        key=lambda x: (x.instrument_id, x.start_time)
    )

    bars = []

    for ins_id in instrument_ids:
        ins_events = [e for e in sorted_events if e.instrument_id == ins_id]

        if not ins_events:
            continue

        # 计算每把器械的累计时间（用于定位条形位置）
        cumulative_times = []
        current_time = None

        for event in ins_events:
            if current_time is None:
                cumulative_times.append(event)
                current_time = event.start_time
            else:
                # 计算与上一个事件的间隔
                gap = (event.start_time - current_time).total_seconds() / 60
                if gap > 0:
                    # 有时间间隔，可能存在冰冻等待
                    cumulative_times.append(event)
                else:
                    cumulative_times.append(event)
                current_time = event.start_time

        # 为每个事件创建条形
        for event in ins_events:
            # 计算条形的起点（相对于第一个事件的时间）
            first_event_time = ins_events[0].start_time
            start_offset = (event.start_time - first_event_time).total_seconds() / 60

            # 确定颜色
            if event.is_frozen:
                color = "#ff0000"  # 冰冻时段用红色
            else:
                color = STATE_COLORS.get(event.state, "#adb5bd")

            # 创建悬停文本
            hover_text = (
                f"<b>{event.instrument_id}</b><br>"
                f"状态: {event.state}<br>"
                f"科室: {event.department}<br>"
                f"时长: {event.duration_minutes:.2f}分钟<br>"
                f"开始: {event.start_time.strftime('%H:%M:%S')}<br>"
            )
            if event.surgery_id:
                hover_text += f"手术ID: {event.surgery_id}<br>"
            if event.is_frozen:
                hover_text += "<b style='color:red'>⚠ 冰冻时段</b>"

            bar = go.Bar(
                base=start_offset,
                width=event.duration_minutes if event.duration_minutes > 0 else 0.1,
                y=[event.instrument_id],
                orientation="h",
                marker=dict(color=color),
                text=event.state,
                hovertext=hover_text,
                hoverinfo="text",
                showlegend=True,
                name=event.state
            )
            bars.append(bar)

    return instrument_ids, bars


def create_gantt_chart(
    gantt_data: Tuple[List[str], List[go.Bar]],
    title: str = "手术器械流转甘特图",
    multi_day: bool = False
) -> go.Figure:
    """
    创建甘特图

    Args:
        gantt_data: (器械ID列表, Plotly Bar列表)
        title: 图表标题

    Returns:
        Plotly Figure 对象
    """
    instrument_ids, bars = gantt_data

    # 创建图例用的额外 trace（去重）
    legend_states = set()
    unique_bars = []

    for bar in bars:
        state = bar.text[0] if isinstance(bar.text, (list, tuple)) else bar.text
        if state not in legend_states:
            legend_states.add(state)
            unique_bars.append(go.Bar(
                base=bar.base,
                width=bar.width,
                y=bar.y,
                orientation=bar.orientation,
                marker=dict(color=STATE_COLORS.get(state, "#adb5bd")),
                text=bar.text,
                hovertext=bar.hovertext,
                hoverinfo="text",
                showlegend=True,
                name=state
            ))

    fig = go.Figure(data=unique_bars if unique_bars else bars)

    # 更新布局
    if multi_day:
        xaxis_title = "时间（天，24小时=1天）"
        tickformat = "d天%H点"
    else:
        xaxis_title = "时间（分钟，从首事件开始）"
        tickformat = "%H:%M"

    fig.update_layout(
        title=dict(
            text=title,
            font=dict(size=20)
        ),
        xaxis=dict(
            title=xaxis_title,
            tickformat=tickformat,
            showgrid=True,
            gridcolor="#e9ecef"
        ),
        yaxis=dict(
            title="器械ID",
            showgrid=True,
            gridcolor="#e9ecef",
            categoryorder="array",
            categoryarray=list(reversed(instrument_ids)) if instrument_ids else []
        ),
        barmode="overlay",
        height=max(400, len(instrument_ids) * 30 + 150) if instrument_ids else 400,
        plot_bgcolor="#ffffff",
        paper_bgcolor="#ffffff",
        legend=dict(
            title=dict(text="<b>状态</b>"),
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1,
            bgcolor="rgba(255,255,255,0.8)"
        ),
        hoverlabel=dict(
            bgcolor="white",
            font_size=12,
            font_family="Arial"
        )
    )

    # 添加状态颜色说明
    annotations = []
    legend_items = [
        ("IN_USE", "绿色 - 手术使用中"),
        ("STERILIZING", "蓝色 - 灭菌中"),
        ("CLEANING", "黄色 - 清洗中"),
        ("PACKED", "灰蓝色 - 已打包待灭菌"),
        ("STORED", "浅灰色 - 存储区等待"),
        ("RECEIVED", "青色 - 已回收待处理"),
    ]

    for i, (state, desc) in enumerate(legend_items):
        annotations.append(dict(
            x=1.02,
            y=0.95 - i * 0.06,
            xref="paper",
            yref="paper",
            text=f"<span style='color:{STATE_COLORS[state]}'>●</span> {desc}",
            showarrow=False,
            font=dict(size=10),
            align="left"
        ))

    # 添加冰冻提示
    annotations.append(dict(
        x=1.02,
        y=0.95 - len(legend_items) * 0.06,
        xref="paper",
        yref="paper",
        text="<span style='color:red'>●</span> 红色高亮 = 冰冻时段",
        showarrow=False,
        font=dict(size=10, color="red"),
        align="left"
    ))

    fig.update_layout(annotations=annotations)

    return fig


def save_html(fig: go.Figure, output_path: str) -> None:
    """
    保存甘特图为 HTML 文件

    Args:
        fig: Plotly Figure 对象
        output_path: 输出文件路径
    """
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    fig.write_html(
        output_path,
        include_plotlyjs=True,
        full_html=True,
        config=dict(
            displayModeBar=True,
            responsive=True
        )
    )


def generate_gantt_from_log(
    log_file: str,
    output_path: str,
    instrument_ids: List[str] = None,
    departments: List[str] = None,
    title: str = "手术器械流转甘特图",
    days: int = 1
) -> None:
    """
    从日志文件生成甘特图的便捷函数

    Args:
        log_file: 日志文件路径
        output_path: 输出 HTML 文件路径
        instrument_ids: 要显示的器械ID列表（None表示全部）
        departments: 要显示的科室列表（None表示全部）
        title: 图表标题
        days: 多天累计模式（>1时启用天数偏移显示）
    """
    # 加载日志
    events = load_simulation_log(log_file)

    # 多天累计处理
    if days > 1:
        events = accumulate_multi_day(events, days)
        title = f"{title}（{days}天累计）"

    # 构建甘特图数据
    gantt_data = build_gantt_data(events, instrument_ids, departments)

    # 创建图表
    fig = create_gantt_chart(gantt_data, title, multi_day=(days > 1))

    # 保存
    save_html(fig, output_path)


if __name__ == "__main__":
    import sys
    from pathlib import Path

    # 测试甘特图生成器
    print("=== 甘特图生成器测试 ===\n")

    log_file = "output/simulation_log.csv"

    if not Path(log_file).exists():
        print(f"错误：仿真日志文件不存在: {log_file}")
        print("请先运行仿真引擎生成日志文件")
        sys.exit(1)

    # 生成甘特图
    output_path = "output/instrument_gantt.html"
    print(f"从 {log_file} 加载日志...")
    print(f"生成甘特图到 {output_path}...")

    generate_gantt_from_log(
        log_file=log_file,
        output_path=output_path,
        title="手术器械流转时间线甘特图"
    )

    print(f"\n甘特图已生成: {output_path}")
    print("请用浏览器打开查看！")
