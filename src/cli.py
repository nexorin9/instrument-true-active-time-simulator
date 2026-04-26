"""
手术器械真实活跃时长成本归因仿真引擎 - CLI 交互界面
提供仿真参数配置、运行仿真、查看报告、导出数据的完整命令行工具
"""

import click
from pathlib import Path
from datetime import datetime

from .data_generator import (
    generate_instruments,
    generate_surgery_demands,
    save_instruments_to_csv,
    save_surgery_demands_to_csv,
    load_instruments_from_csv,
    load_surgery_demands_from_csv
)
from .simulation_engine import InstrumentSimulation
from .cost_attributor import (
    load_simulation_log as load_cost_log,
    load_instruments_from_csv as load_instruments,
    attribute_cost_by_dept,
    generate_cost_report,
    generate_cost_report_csv,
    generate_cost_trend_report,
    print_cost_summary
)
from .gantt_generator import generate_gantt_from_log
from .dept_comparison import generate_dept_comparison_report
from .frozen_analyzer import (
    load_simulation_log as load_frozen_log,
    analyze_frozen,
    generate_bottleneck_report,
    generate_frozen_csv
)


# 默认路径配置
DEFAULT_DATA_DIR = Path("data")
DEFAULT_OUTPUT_DIR = Path("output")


@click.group()
@click.version_option(version="1.0.0")
def cli():
    """
    手术器械真实活跃时长成本归因仿真引擎

    用于仿真手术器械包从消毒供应室（CSSD）到手术室的流转全生命周期，
    计算每把器械的「真实活跃时长」和「冰冻时长」，归因到各科室成本分摊。
    """
    pass


@cli.command()
@click.option("--days", "-d", default=7, help="仿真运行的天数范围（默认：7天）。影响生成的手术需求数量和仿真日志时长。")
@click.option("--instruments", "-n", default=30, help="参与仿真的器械数量（默认：30把）。数量越多，CSSD负载越高，冰冻时段分析越全面。")
@click.option("--seed", "-s", default=42, help="随机数种子（默认：42）。固定种子可复现仿真结果，便于调试和对比实验。")
@click.option("--output-dir", "-o", default=None, help="输出文件存放目录（默认：output/）。包含仿真日志、CSV报表、HTML报告等。")
def simulate(days, instruments, seed, output_dir):
    """
    运行仿真引擎，生成仿真日志

    示例：
        python main.py simulate --days 7 --instruments 30
    """
    output_path = Path(output_dir) if output_dir else DEFAULT_OUTPUT_DIR
    output_path.mkdir(parents=True, exist_ok=True)

    click.echo(f"=== 运行仿真 ===")
    click.echo(f"器械数量: {instruments}")
    click.echo(f"仿真天数: {days}")
    click.echo(f"随机种子: {seed}")

    # 生成合成数据
    click.echo("\n[1/3] 生成器械数据...")
    inst_list = generate_instruments(instruments, seed=seed)
    click.echo(f"  生成 {len(inst_list)} 把器械")

    # 保存器械数据
    instruments_csv = output_path / "sample_instruments.csv"
    save_instruments_to_csv(inst_list, str(instruments_csv))
    click.echo(f"  已保存到 {instruments_csv}")

    click.echo("\n[2/3] 生成手术需求数据...")
    surgery_demands = generate_surgery_demands(inst_list, days=days, seed=seed)
    click.echo(f"  生成 {len(surgery_demands)} 台手术")

    # 保存手术需求
    demands_csv = output_path / "sample_surgery_demands.csv"
    save_surgery_demands_to_csv(surgery_demands, str(demands_csv))
    click.echo(f"  已保存到 {demands_csv}")

    # 运行仿真
    click.echo("\n[3/3] 运行 SimPy 仿真...")
    sim = InstrumentSimulation(
        instruments=inst_list,
        surgery_demands=surgery_demands,
        seed=seed
    )
    sim.run()

    # 保存日志
    log_file = output_path / "simulation_log.csv"
    sim.save_log_to_csv(str(log_file))
    click.echo(f"  仿真完成，共 {len(sim.event_log)} 条事件记录")
    click.echo(f"  日志已保存到 {log_file}")

    click.echo("\n✅ 仿真完成！")


@cli.command()
@click.option("--log", "-l", default=None, help="仿真日志CSV文件路径（默认：output/simulation_log.csv）。由 simulate 命令生成。")
@click.option("--instruments", "-i", default=None, help="器械台账CSV文件路径（默认：data/sample_instruments.csv）。用于关联器械与科室。")
@click.option("--output-dir", "-o", default=None, help="输出报表文件存放目录（默认：output/）。包含成本报表、趋势报告等。")
def report(log, instruments, output_dir):
    """
    生成成本归因报表

    示例：
        python main.py report --log output/simulation_log.csv
    """
    output_path = Path(output_dir) if output_dir else DEFAULT_OUTPUT_DIR
    output_path.mkdir(parents=True, exist_ok=True)

    # 确定日志文件路径
    if log is None:
        log_file = output_path / "simulation_log.csv"
    else:
        log_file = Path(log)

    if not log_file.exists():
        click.echo(f"❌ 错误：仿真日志文件不存在: {log_file}", err=True)
        click.echo("  请先运行仿真：python main.py simulate", err=True)
        return

    # 确定器械文件路径
    if instruments is None:
        instruments_file = DEFAULT_DATA_DIR / "sample_instruments.csv"
    else:
        instruments_file = Path(instruments)

    click.echo(f"=== 生成成本归因报表 ===")
    click.echo(f"日志文件: {log_file}")

    # 加载数据
    click.echo("\n[1/2] 加载数据...")
    logs = load_cost_log(str(log_file))
    click.echo(f"  共 {len(logs)} 条事件记录")

    if instruments_file.exists():
        instruments_dict = load_instruments(str(instruments_file))
        click.echo(f"  器械台账: {len(instruments_dict)} 把器械")
    else:
        # 从日志中提取器械信息
        click.echo("  器械台账文件不存在，从日志中提取...")
        instrument_ids = set(log.instrument_id for log in logs)
        instruments_dict = {
            ins_id: {"instrument_id": ins_id, "instrument_type": "未知", "department": "未知"}
            for ins_id in instrument_ids
        }
        click.echo(f"  共 {len(instruments_dict)} 把器械")

    # 计算成本归因
    click.echo("\n[2/2] 计算成本归因...")
    results = attribute_cost_by_dept(instruments_dict, logs)

    # 打印汇总
    _, dept_summaries = results
    print_cost_summary(dept_summaries)

    # 生成报表
    report_file = output_path / "cost_report.txt"
    generate_cost_report(results, str(report_file))
    click.echo(f"\n  报表已保存到 {report_file}")

    # 生成 CSV
    summary_csv, detail_csv = generate_cost_report_csv(results, str(output_path))
    click.echo(f"  科室汇总 CSV: {summary_csv}")
    click.echo(f"  器械明细 CSV: {detail_csv}")

    # 生成成本趋势报告
    click.echo("\n生成成本趋势报告...")
    trend_report = generate_cost_trend_report(logs, str(output_path))
    click.echo(f"  趋势报告: {trend_report}")

    # 生成科室对比报告
    click.echo("\n生成科室对比报告...")
    # 将 DeptCostSummary 转换为字典格式
    dept_data = [
        {
            "department": s.department,
            "instrument_count": s.instrument_count,
            "total_active_time": s.total_active_time,
            "total_frozen_time": s.total_frozen_time,
            "avg_frozen_ratio": s.avg_frozen_ratio
        }
        for s in dept_summaries
    ]
    dept_report = generate_dept_comparison_report(dept_data, str(output_path))
    click.echo(f"  科室对比报告: {dept_report}")

    click.echo("\n✅ 成本报表生成完成！")


@cli.command()
@click.option("--log", "-l", default=None, help="仿真日志CSV文件路径（默认：output/simulation_log.csv）。")
@click.option("--instruments", "-n", default=None, help="限制甘特图显示的器械数量（默认：全部显示）。用于快速预览时可设较小值。")
@click.option("--dept-filter", "-d", default=None, help="按科室名称过滤甘特图（如：骨科,心外科），多个科室用逗号分隔。不设置则显示全部。")
@click.option("--days", default=1, help="多天累计甘特图模式（>1时启用天数偏移显示）。便于观察器械在多天内的使用规律。")
@click.option("--output-dir", "-o", default=None, help="输出甘特图HTML文件存放目录（默认：output/）。")
def gantt(log, instruments, dept_filter, days, output_dir):
    """
    生成甘特图可视化

    示例：
        python main.py gantt --log output/simulation_log.csv
        python main.py gantt --log output/simulation_log.csv --days 7
    """
    output_path = Path(output_dir) if output_dir else DEFAULT_OUTPUT_DIR
    output_path.mkdir(parents=True, exist_ok=True)

    # 确定日志文件路径
    if log is None:
        log_file = output_path / "simulation_log.csv"
    else:
        log_file = Path(log)

    if not log_file.exists():
        click.echo(f"❌ 错误：仿真日志文件不存在: {log_file}", err=True)
        click.echo("  请先运行仿真：python main.py simulate", err=True)
        return

    click.echo(f"=== 生成甘特图 ===")
    click.echo(f"日志文件: {log_file}")
    if days > 1:
        click.echo(f"多天累计模式: {days} 天")

    # 解析器械数量限制
    instrument_limit = int(instruments) if instruments else None

    # 解析科室过滤
    departments = None
    if dept_filter:
        departments = [d.strip() for d in dept_filter.split(",")]
        click.echo(f"科室过滤: {departments}")

    # 生成甘特图
    gantt_file = output_path / "instrument_gantt.html"
    click.echo("\n生成甘特图...")

    generate_gantt_from_log(
        log_file=str(log_file),
        output_path=str(gantt_file),
        instrument_ids=None,  # 全部器械
        departments=departments,
        title="手术器械流转时间线甘特图",
        days=days
    )

    click.echo(f"  甘特图已保存到 {gantt_file}")
    click.echo("\n✅ 甘特图生成完成！请用浏览器打开查看。")


@cli.command()
@click.option("--log", "-l", default=None, help="仿真日志CSV文件路径（默认：output/simulation_log.csv）。")
@click.option("--export-csv", is_flag=True, default=False, help="导出CSV格式的冰冻分析结果（瓶颈节点CSV + 器械冰冻CSV），方便在Excel中进一步分析。")
@click.option("--output-dir", "-o", default=None, help="输出分析报告HTML文件存放目录（默认：output/）。")
def analyze(log, export_csv, output_dir):
    """
    执行冰冻时段分析

    示例：
        python main.py analyze --log output/simulation_log.csv
        python main.py analyze --log output/simulation_log.csv --export-csv
    """
    output_path = Path(output_dir) if output_dir else DEFAULT_OUTPUT_DIR
    output_path.mkdir(parents=True, exist_ok=True)

    # 确定日志文件路径
    if log is None:
        log_file = output_path / "simulation_log.csv"
    else:
        log_file = Path(log)

    if not log_file.exists():
        click.echo(f"❌ 错误：仿真日志文件不存在: {log_file}", err=True)
        click.echo("  请先运行仿真：python main.py simulate", err=True)
        return

    click.echo(f"=== 冰冻时段分析 ===")
    click.echo(f"日志文件: {log_file}")

    # 加载日志
    click.echo("\n[1/2] 加载日志数据...")
    logs = load_frozen_log(str(log_file))
    click.echo(f"  共 {len(logs)} 条事件记录")

    # 执行分析
    click.echo("\n[2/2] 执行冰冻时段分析...")
    result = analyze_frozen(logs)

    # 打印汇总
    click.echo(f"\n=== 分析结果汇总 ===")
    click.echo(f"总体冰冻占比: {result.overall_frozen_ratio:.2f}%")
    click.echo(f"器械总数: {result.total_instruments}")
    click.echo(f"最大瓶颈节点: {result.most_bottleneck_node}")

    click.echo("\n瓶颈节点排序（按总等待时长）:")
    for bn in result.bottleneck_nodes[:5]:
        click.echo(
            f"  {bn.node_name}: 平均{bn.avg_wait_time:.2f}分钟, "
            f"共{bn.total_wait_count}次等待, {bn.instruments_affected}把器械受影响"
        )

    # 生成报告
    report_file = output_path / "bottleneck_report.html"
    click.echo(f"\n生成瓶颈分析报告: {report_file}")
    generate_bottleneck_report(result, str(report_file))

    # 导出 CSV
    if export_csv:
        bottleneck_csv, instrument_csv = generate_frozen_csv(result, str(output_path))
        click.echo(f"  瓶颈节点 CSV: {bottleneck_csv}")
        click.echo(f"  器械冰冻 CSV: {instrument_csv}")

    click.echo("\n✅ 冰冻时段分析完成！")


@cli.command()
@click.option("--days", "-d", default=7, help="仿真运行的天数范围（默认：7天）。")
@click.option("--instruments", "-n", default=30, help="参与仿真的器械数量（默认：30把）。")
@click.option("--seed", "-s", default=42, help="随机数种子（默认：42）。固定种子可复现结果。")
@click.option("--output-dir", "-o", default=None, help="所有输出文件的存放目录（默认：output/）。")
@click.option("--export-csv", is_flag=True, default=False, help="在冰冻分析时导出CSV格式结果，便于Excel进一步分析。")
def all(days, instruments, seed, output_dir, export_csv):
    """
    运行完整流程：仿真 → 成本报表 → 甘特图 → 冰冻分析

    示例：
        python main.py all --days 7 --instruments 30
    """
    output_path = Path(output_dir) if output_dir else DEFAULT_OUTPUT_DIR
    output_path.mkdir(parents=True, exist_ok=True)

    click.echo(f"{'='*60}")
    click.echo(f"手术器械真实活跃时长成本归因仿真引擎 - 完整流程")
    click.echo(f"{'='*60}")
    click.echo(f"器械数量: {instruments}")
    click.echo(f"仿真天数: {days}")
    click.echo(f"随机种子: {seed}")
    click.echo(f"输出目录: {output_path}")
    click.echo(f"{'='*60}\n")

    # Step 1: 生成数据
    click.echo("【Step 1/4】生成器械和手术数据...")
    inst_list = generate_instruments(instruments, seed=seed)
    click.echo(f"  ✅ 生成 {len(inst_list)} 把器械")

    surgery_demands = generate_surgery_demands(inst_list, days=days, seed=seed)
    click.echo(f"  ✅ 生成 {len(surgery_demands)} 台手术")

    # 保存数据
    instruments_csv = output_path / "sample_instruments.csv"
    demands_csv = output_path / "sample_surgery_demands.csv"
    save_instruments_to_csv(inst_list, str(instruments_csv))
    save_surgery_demands_to_csv(surgery_demands, str(demands_csv))
    click.echo(f"  ✅ 数据已保存")

    # Step 2: 运行仿真
    click.echo("\n【Step 2/4】运行 SimPy 仿真...")
    sim = InstrumentSimulation(
        instruments=inst_list,
        surgery_demands=surgery_demands,
        seed=seed
    )
    sim.run()
    log_file = output_path / "simulation_log.csv"
    sim.save_log_to_csv(str(log_file))
    click.echo(f"  ✅ 仿真完成，{len(sim.event_log)} 条事件记录")

    # Step 3: 成本归因
    click.echo("\n【Step 3/4】计算成本归因...")
    logs = load_cost_log(str(log_file))
    instruments_dict = load_instruments(str(instruments_csv))
    results = attribute_cost_by_dept(instruments_dict, logs)
    _, dept_summaries = results
    print_cost_summary(dept_summaries)

    report_file = output_path / "cost_report.txt"
    generate_cost_report(results, str(report_file))
    summary_csv, detail_csv = generate_cost_report_csv(results, str(output_path))

    # 成本趋势报告
    trend_report = generate_cost_trend_report(logs, str(output_path))
    click.echo(f"  ✅ 成本报表已生成（含趋势报告: {trend_report}）")

    # 科室对比报告
    dept_data = [
        {
            "department": s.department,
            "instrument_count": s.instrument_count,
            "total_active_time": s.total_active_time,
            "total_frozen_time": s.total_frozen_time,
            "avg_frozen_ratio": s.avg_frozen_ratio
        }
        for s in dept_summaries
    ]
    dept_report = generate_dept_comparison_report(dept_data, str(output_path))
    click.echo(f"  ✅ 科室对比报告已生成: {dept_report}")

    # Step 4: 甘特图
    click.echo("\n【Step 4/4】生成甘特图...")
    gantt_file = output_path / "instrument_gantt.html"
    generate_gantt_from_log(
        log_file=str(log_file),
        output_path=str(gantt_file),
        title="手术器械流转时间线甘特图"
    )
    click.echo(f"  ✅ 甘特图已生成")

    # 冰冻分析
    click.echo("\n【附加】冰冻时段分析...")
    frozen_logs = load_frozen_log(str(log_file))
    frozen_result = analyze_frozen(frozen_logs)
    bottleneck_report = output_path / "bottleneck_report.html"
    generate_bottleneck_report(frozen_result, str(bottleneck_report))

    if export_csv:
        bottleneck_csv, instrument_csv = generate_frozen_csv(frozen_result, str(output_path))
        click.echo(f"  ✅ CSV 已导出")

    # 汇总
    click.echo(f"\n{'='*60}")
    click.echo("✅ 完整流程执行完毕！")
    click.echo(f"{'='*60}")
    click.echo(f"输出文件清单：")
    click.echo(f"  📊 仿真日志: {log_file}")
    click.echo(f"  💰 成本报表: {report_file}")
    click.echo(f"  📈 科室汇总: {summary_csv}")
    click.echo(f"  📋 器械明细: {detail_csv}")
    click.echo(f"  📉 甘特图: {gantt_file}")
    click.echo(f"  📈 趋势报告: {trend_report}")
    click.echo(f"  📊 科室对比: {dept_report}")
    click.echo(f"  🔍 冰冻分析: {bottleneck_report}")
    if export_csv:
        click.echo(f"  📁 CSV 导出: bottleneck_nodes.csv, instrument_frozen.csv")
    click.echo(f"{'='*60}")


if __name__ == "__main__":
    cli()