@echo off
REM 手术器械真实活跃时长成本归因仿真引擎 - 示例运行脚本
REM 用法: run_example.bat

echo ============================================
echo 手术器械真实活跃时长成本归因仿真引擎
echo 示例运行脚本
echo ============================================
echo.

REM 获取脚本所在目录
set SCRIPT_DIR=%~dp0
cd /d "%SCRIPT_DIR%"

REM 检查依赖
echo 检查依赖...
python -c "import simpy, pandas, numpy, plotly, click" 2>nul
if errorlevel 1 (
    echo 错误：缺少依赖包，请先运行: pip install -r requirements.txt
    exit /b 1
)

REM 运行完整流程
echo.
echo 开始运行仿真（7天，30把器械）...
echo.

python main.py all --days 7 --instruments 30 --export-csv

echo.
echo ============================================
echo 仿真完成！输出文件位于 output/ 目录：
echo   - simulation_log.csv       : 仿真事件日志
echo   - cost_report.txt          : 成本归因报表
echo   - cost_summary_by_dept.csv : 科室成本汇总
echo   - instrument_gantt.html    : 器械流转甘特图
echo   - bottleneck_report.html   : 冰冻时段分析报告
echo ============================================
pause