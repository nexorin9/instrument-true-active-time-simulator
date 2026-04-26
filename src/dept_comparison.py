"""
科室对比可视化模块
生成各科室「活跃时长 vs 冰冻时长」对比柱状图，帮助科主任快速识别本科室瓶颈
"""

from pathlib import Path
from typing import List, Dict, Tuple

try:
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots
    PLOTLY_AVAILABLE = True
except ImportError:
    PLOTLY_AVAILABLE = False


def create_dept_comparison_chart(
    dept_data: List[Dict],
    output_path: str = None
) -> str:
    """
    生成科室对比柱状图（活跃时长 vs 冰冻时长）

    Args:
        dept_data: 科室数据列表，每项包含 department, total_active_time, total_frozen_time, avg_frozen_ratio
        output_path: 输出文件路径（可选）

    Returns:
        HTML 字符串或文件路径
    """
    if not PLOTLY_AVAILABLE:
        return "// plotly not available, skipping dept comparison chart"

    if not dept_data:
        return "// no data for dept comparison"

    # 提取数据
    departments = [d["department"] for d in dept_data]
    active_times = [d["total_active_time"] for d in dept_data]
    frozen_times = [d["total_frozen_time"] for d in dept_data]
    frozen_ratios = [d["avg_frozen_ratio"] for d in dept_data]

    # 创建分组柱状图
    fig = make_subplots(
        rows=1, cols=2,
        column_widths=[0.7, 0.3],
        specs=[[{"type": "bar"}, {"type": "bar"}]],
        subplot_titles=("各科室活跃时长 vs 冰冻时长", "冰冻时长占比 (%)")
    )

    # 活跃时长柱状图
    fig.add_trace(
        go.Bar(
            x=departments,
            y=active_times,
            name="活跃时长 (分钟)",
            marker_color="#2ecc71",
            text=[f"{v:.1f}" for v in active_times],
            textposition="outside",
            hovertemplate="<b>%{x}</b><br>活跃时长: %{y:.2f} 分钟<extra></extra>"
        ),
        row=1, col=1
    )

    # 冰冻时长柱状图
    fig.add_trace(
        go.Bar(
            x=departments,
            y=frozen_times,
            name="冰冻时长 (分钟)",
            marker_color="#e74c3c",
            text=[f"{v:.1f}" for v in frozen_times],
            textposition="outside",
            hovertemplate="<b>%{x}</b><br>冰冻时长: %{y:.2f} 分钟<extra></extra>"
        ),
        row=1, col=1
    )

    # 冰冻占比折线图（放在第二列）
    fig.add_trace(
        go.Bar(
            x=departments,
            y=frozen_ratios,
            name="冰冻占比 (%)",
            marker_color="#f39c12",
            text=[f"{v:.1f}%" for v in frozen_ratios],
            textposition="outside",
            hovertemplate="<b>%{x}</b><br>冰冻占比: %{y:.2f}%<extra></extra>"
        ),
        row=1, col=2
    )

    # 添加 50% 参考线
    fig.add_hline(
        y=50,
        line_dash="dash",
        line_color="red",
        annotation_text="50% 警戒线",
        row=1, col=2
    )

    fig.update_layout(
        title=dict(
            text="各科室活跃时长 vs 冰冻时长对比",
            font=dict(size=18)
        ),
        barmode="group",
        showlegend=True,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.08,
            xanchor="center",
            x=0.5
        ),
        template="plotly_white",
        height=500,
        hovermode="x unified"
    )

    # 更新轴标签
    fig.update_xaxes(title_text="科室", row=1, col=1)
    fig.update_xaxes(title_text="科室", row=1, col=2)
    fig.update_yaxes(title_text="时长 (分钟)", row=1, col=1)
    fig.update_yaxes(title_text="冰冻占比 (%)", range=[0, max(frozen_ratios) * 1.2] if frozen_ratios else [0, 100], row=1, col=2)

    if output_path:
        fig.write_html(output_path)
        return output_path

    return fig.to_html(full_html=False, include_plotlyjs="cdn")


def generate_dept_comparison_report(
    dept_data: List[Dict],
    output_dir: str
) -> str:
    """
    生成科室对比 HTML 报告

    Args:
        dept_data: 科室数据列表
        output_dir: 输出目录

    Returns:
        生成的 HTML 报告文件路径
    """
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    report_file = output_path / "dept_comparison_report.html"

    if not dept_data:
        empty_html = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>科室对比报告</title></head>
<body><h1>科室对比报告</h1><p>暂无数据</p></body></html>"""
        with open(report_file, "w", encoding="utf-8") as f:
            f.write(empty_html)
        return str(report_file)

    chart_html = create_dept_comparison_chart(dept_data)

    # 按冰冻时长占比排序，找出瓶颈科室
    sorted_by_frozen = sorted(dept_data, key=lambda x: x["avg_frozen_ratio"], reverse=True)
    bottleneck_depts = sorted_by_frozen[:3] if len(sorted_by_frozen) >= 3 else sorted_by_frozen

    # 构建 HTML
    html_content = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="utf-8">
    <title>科室对比分析报告</title>
    <style>
        body {{ font-family: Arial, sans-serif; margin: 40px; background: #f5f5f5; }}
        .container {{ max-width: 1200px; margin: 0 auto; background: white; padding: 30px; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.1); }}
        h1 {{ color: #2c3e50; border-bottom: 3px solid #3498db; padding-bottom: 10px; }}
        h2 {{ color: #34495e; margin-top: 30px; }}
        .alert {{ background: #fff3cd; border: 1px solid #ffc107; border-radius: 4px; padding: 15px; margin: 20px 0; }}
        .alert h3 {{ margin: 0 0 10px 0; color: #856404; }}
        table {{ width: 100%; border-collapse: collapse; margin: 20px 0; }}
        th, td {{ padding: 12px; text-align: right; border: 1px solid #ddd; }}
        th {{ background: #3498db; color: white; text-align: center; }}
        th:first-child, td:first-child {{ text-align: left; }}
        tr:nth-child(even) {{ background: #f9f9f9; }}
        tr:hover {{ background: #f1f1f1; }}
        .rank-badge {{ display: inline-block; width: 24px; height: 24px; border-radius: 50%; text-align: center; line-height: 24px; font-weight: bold; }}
        .rank-1 {{ background: #e74c3c; color: white; }}
        .rank-2 {{ background: #f39c12; color: white; }}
        .rank-3 {{ background: #95a5a6; color: white; }}
    </style>
</head>
<body>
    <div class="container">
        <h1>各科室活跃时长 vs 冰冻时长对比报告</h1>

        <div class="alert">
            <h3>⚠️ 瓶颈科室提示（冰冻时长占比 TOP 3）</h3>
            <ul>
                {''.join(f'<li><strong>{i+1}. {d["department"]}</strong>：冰冻占比 {d["avg_frozen_ratio"]:.1f}%，活跃时长 {d["total_active_time"]:.1f} 分钟，冰冻时长 {d["total_frozen_time"]:.1f} 分钟</li>' for i, d in enumerate(bottleneck_depts))}
            </ul>
        </div>

        <h2>科室对比图表</h2>
        {chart_html}

        <h2>科室数据明细</h2>
        <table>
            <thead>
                <tr>
                    <th>排名</th>
                    <th>科室</th>
                    <th>器械数量</th>
                    <th>活跃时长 (分钟)</th>
                    <th>冰冻时长 (分钟)</th>
                    <th>总时长 (分钟)</th>
                    <th>冰冻占比 (%)</th>
                </tr>
            </thead>
            <tbody>
                {''.join(f'''<tr>
                    <td style="text-align:center"><span class="rank-badge rank-{i+1}">{i+1}</span></td>
                    <td>{d['department']}</td>
                    <td>{d.get('instrument_count', '-')}</td>
                    <td>{d['total_active_time']:.2f}</td>
                    <td>{d['total_frozen_time']:.2f}</td>
                    <td>{d['total_active_time'] + d['total_frozen_time']:.2f}</td>
                    <td><strong style="color:{'#e74c3c' if d['avg_frozen_ratio'] > 50 else '#f39c12' if d['avg_frozen_ratio'] > 30 else '#2ecc71'}">{d['avg_frozen_ratio']:.2f}%</strong></td>
                </tr>''' for i, d in enumerate(sorted_by_frozen))}
            </tbody>
        </table>
    </div>
</body>
</html>"""

    with open(report_file, "w", encoding="utf-8") as f:
        f.write(html_content)

    return str(report_file)


if __name__ == "__main__":
    # 测试科室对比可视化
    print("=== 科室对比可视化测试 ===\n")

    # 构造示例数据
    sample_dept_data = [
        {"department": "骨科", "instrument_count": 8, "total_active_time": 1200.5, "total_frozen_time": 800.3, "avg_frozen_ratio": 40.0},
        {"department": "心外科", "instrument_count": 5, "total_active_time": 900.2, "total_frozen_time": 1100.8, "avg_frozen_ratio": 55.0},
        {"department": "神经外科", "instrument_count": 6, "total_active_time": 1500.0, "total_frozen_time": 500.5, "avg_frozen_ratio": 25.0},
        {"department": "普外科", "instrument_count": 10, "total_active_time": 2000.0, "total_frozen_time": 600.0, "avg_frozen_ratio": 23.1},
        {"department": "泌尿外科", "instrument_count": 4, "total_active_time": 700.0, "total_frozen_time": 350.0, "avg_frozen_ratio": 33.3},
    ]

    print("生成科室对比图表...")
    chart = create_dept_comparison_chart(sample_dept_data, "output/dept_comparison.html")
    print(f"图表已保存: {chart}")

    print("\n生成科室对比报告...")
    report = generate_dept_comparison_report(sample_dept_data, "output")
    print(f"报告已保存: {report}")

    print("\n科室对比可视化完成！")