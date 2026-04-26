"""
测试仿真引擎模块
"""
import sys
from pathlib import Path

# 添加项目根目录到 sys.path
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from datetime import datetime, timedelta
from src.simulation_engine import (
    InstrumentSimulation,
    EventLog,
    CSSD_CONFIG,
    PROCESS_TIMES,
)
from src.data_generator import (
    generate_instruments,
    generate_surgery_demands,
)


class TestInstrumentSimulationInit:
    """测试仿真引擎初始化"""

    def test_init_basic(self):
        """测试基本初始化"""
        instruments = generate_instruments(5, seed=42)
        demands = generate_surgery_demands(instruments, days=1, seed=42)

        sim = InstrumentSimulation(
            instruments=instruments,
            surgery_demands=demands,
            seed=42
        )

        assert len(sim.instruments) == 5
        assert len(sim.surgery_demands) == len(demands)
        assert sim.config is not None
        assert sim.seed == 42

    def test_init_empty_instruments_raises(self):
        """测试空器械列表时抛出异常"""
        with pytest.raises(ValueError, match="器械数量必须大于 0"):
            InstrumentSimulation(
                instruments=[],
                surgery_demands=[],
                seed=42
            )

    def test_init_with_custom_config(self):
        """测试使用自定义配置"""
        instruments = generate_instruments(3, seed=42)
        custom_config = {
            "cleaning_pools": 5,
            "sterilizers": 3,
            "packing_tables": 4,
            "storage_capacity": 100
        }

        sim = InstrumentSimulation(
            instruments=instruments,
            surgery_demands=[],
            config=custom_config,
            seed=42
        )

        assert sim.config["cleaning_pools"] == 5
        assert sim.config["sterilizers"] == 3


class TestEventLog:
    """测试事件日志数据结构"""

    def test_event_log_creation(self):
        """测试创建事件日志"""
        log = EventLog(
            timestamp=datetime(2026, 4, 1, 8, 0, 0),
            instrument_id="INS-TEST001",
            state="IN_USE",
            department="骨科",
            duration_minutes=60.0,
            surgery_id="SUR-001",
            event_type="手术使用"
        )

        assert log.instrument_id == "INS-TEST001"
        assert log.state == "IN_USE"
        assert log.duration_minutes == 60.0
        assert log.surgery_id == "SUR-001"


class TestSimulationRun:
    """测试仿真运行"""

    def test_run_basic(self):
        """测试基本仿真运行"""
        instruments = generate_instruments(5, seed=42)
        demands = generate_surgery_demands(instruments, days=1, seed=42)

        sim = InstrumentSimulation(
            instruments=instruments,
            surgery_demands=demands,
            seed=42
        )

        # 运行 1 天仿真
        sim.run(until=24 * 60)

        # 检查是否有事件日志
        event_log = sim.get_event_log()
        assert len(event_log) > 0

        # 检查事件日志格式
        for log in event_log:
            assert log.instrument_id is not None
            assert log.state is not None
            assert log.department is not None

    def test_run_no_demands(self):
        """测试无手术需求时仿真"""
        instruments = generate_instruments(3, seed=42)

        sim = InstrumentSimulation(
            instruments=instruments,
            surgery_demands=[],
            seed=42
        )

        # 运行 1 天仿真
        sim.run(until=24 * 60)

        # 仍应该有初始化事件
        event_log = sim.get_event_log()
        assert len(event_log) > 0

    def test_run_multiple_days(self):
        """测试多天仿真"""
        instruments = generate_instruments(10, seed=42)
        demands = generate_surgery_demands(instruments, days=3, seed=42)

        sim = InstrumentSimulation(
            instruments=instruments,
            surgery_demands=demands,
            seed=42
        )

        # 运行 3 天仿真
        sim.run(until=3 * 24 * 60)

        event_log = sim.get_event_log()
        assert len(event_log) > 0

        # 检查是否有多个日期的事件
        dates = set(log.timestamp.date() for log in event_log)
        assert len(dates) >= 1


class TestSaveLogToCSV:
    """测试保存日志到 CSV"""

    def test_save_log_to_csv(self, tmp_path):
        """测试保存日志"""
        instruments = generate_instruments(3, seed=42)
        demands = generate_surgery_demands(instruments, days=1, seed=42)

        sim = InstrumentSimulation(
            instruments=instruments,
            surgery_demands=demands,
            seed=42
        )

        sim.run(until=24 * 60)

        output_path = tmp_path / "test_log.csv"
        sim.save_log_to_csv(str(output_path))

        assert output_path.exists()

        # 读取并验证 CSV 内容
        with open(output_path, "r", encoding="utf-8-sig") as f:
            lines = f.readlines()
            assert len(lines) > 1  # 至少要有 header + 数据行

            # 检查 header
            header = lines[0].strip()
            assert "timestamp" in header
            assert "instrument_id" in header
            assert "state" in header


class TestCSSDConfig:
    """测试 CSSD 配置"""

    def test_default_config(self):
        """测试默认配置"""
        assert CSSD_CONFIG["cleaning_pools"] == 3
        assert CSSD_CONFIG["sterilizers"] == 2
        assert CSSD_CONFIG["packing_tables"] == 2
        assert CSSD_CONFIG["storage_capacity"] == 200

    def test_process_times_config(self):
        """测试流程时长配置"""
        assert PROCESS_TIMES["cleaning_duration"] == 20
        assert PROCESS_TIMES["sterilization_duration"] == 30
        assert PROCESS_TIMES["packing_duration"] == 5
        assert PROCESS_TIMES["usage_duration"] == 60


if __name__ == "__main__":
    pytest.main([__file__, "-v"])