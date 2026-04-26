"""
测试成本归因计算器模块
"""
import sys
from pathlib import Path

# 添加项目根目录到 sys.path
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from datetime import datetime, timedelta
from src.cost_attributor import (
    COST_PARAMS,
    InstrumentCostRecord,
    DeptCostSummary,
    calculate_active_time,
    calculate_frozen_time,
    calculate_instrument_costs,
    attribute_cost_by_dept,
    calculate_daily_trend,
)
from src.instrument_state import StateType
from src.simulation_engine import EventLog


def create_mock_logs():
    """创建模拟事件日志用于测试"""
    base_time = datetime(2026, 4, 1, 8, 0, 0)
    logs = [
        # 器械1：100分钟活跃，20分钟冰冻
        EventLog(base_time, "INS-001", "IN_USE", "骨科", 60.0, "SUR-001", "使用"),
        EventLog(base_time + timedelta(minutes=60), "INS-001", "STERILIZING", "骨科", 40.0, None, "灭菌"),
        EventLog(base_time + timedelta(minutes=100), "INS-001", "CLEANING", "骨科", 10.0, None, "清洗"),
        EventLog(base_time + timedelta(minutes=110), "INS-001", "STORED", "骨科", 10.0, None, "存储"),
        # 器械2：50分钟活跃，50分钟冰冻
        EventLog(base_time, "INS-002", "IN_USE", "普外科", 30.0, "SUR-002", "使用"),
        EventLog(base_time + timedelta(minutes=30), "INS-002", "STERILIZING", "普外科", 20.0, None, "灭菌"),
        EventLog(base_time + timedelta(minutes=50), "INS-002", "CLEANING", "普外科", 25.0, None, "清洗"),
        EventLog(base_time + timedelta(minutes=75), "INS-002", "STORED", "普外科", 25.0, None, "存储"),
        # 器械3：全部冰冻
        EventLog(base_time, "INS-003", "CLEANING", "神经外科", 50.0, None, "清洗"),
        EventLog(base_time + timedelta(minutes=50), "INS-003", "STORED", "神经外科", 50.0, None, "存储"),
    ]
    return logs


class TestCostParams:
    """测试成本参数"""

    def test_cost_params_structure(self):
        """测试成本参数字典结构"""
        assert "active_usage_cost" in COST_PARAMS
        assert "sterilizing_cost" in COST_PARAMS
        assert "cleaning_wait_cost" in COST_PARAMS
        assert "stored_wait_cost" in COST_PARAMS
        assert "frozen_penalty" in COST_PARAMS

    def test_cost_params_values(self):
        """测试成本参数值"""
        assert COST_PARAMS["active_usage_cost"] == 2.0
        assert COST_PARAMS["sterilizing_cost"] == 1.5
        assert COST_PARAMS["frozen_penalty"] == 0.5


class TestInstrumentCostRecord:
    """测试器械成本记录数据类"""

    def test_create_record(self):
        """测试创建成本记录"""
        record = InstrumentCostRecord(
            instrument_id="INS-001",
            instrument_type="止血钳",
            department="骨科",
            active_time_minutes=100.0,
            frozen_time_minutes=20.0,
            total_time_minutes=120.0,
            active_cost=200.0,
            frozen_cost=2.0,
            total_cost=202.0
        )

        assert record.instrument_id == "INS-001"
        assert record.active_time_minutes == 100.0
        assert record.total_cost == 202.0


class TestDeptCostSummary:
    """测试科室成本汇总数据类"""

    def test_create_summary(self):
        """测试创建科室汇总"""
        summary = DeptCostSummary(
            department="骨科",
            instrument_count=5,
            total_active_time=500.0,
            total_frozen_time=100.0,
            total_cost=1050.0,
            active_cost=1000.0,
            frozen_cost=50.0,
            avg_frozen_ratio=16.67
        )

        assert summary.department == "骨科"
        assert summary.instrument_count == 5
        assert summary.avg_frozen_ratio == 16.67


class TestCalculateActiveTime:
    """测试计算活跃时长"""

    def test_calculate_active_time(self):
        """测试计算活跃时长"""
        logs = create_mock_logs()

        active, frozen = calculate_active_time("INS-001", logs)
        # IN_USE(60) + STERILIZING(40) = 100
        assert active == 100.0
        # CLEANING(10) + STORED(10) = 20
        assert frozen == 20.0

    def test_calculate_active_time_not_found(self):
        """测试计算不存在的器械"""
        logs = create_mock_logs()
        active, frozen = calculate_active_time("INS-NONEXISTENT", logs)
        assert active == 0.0
        assert frozen == 0.0


class TestCalculateFrozenTime:
    """测试计算冰冻时长"""

    def test_calculate_frozen_time(self):
        """测试计算冰冻时长"""
        logs = create_mock_logs()
        frozen = calculate_frozen_time("INS-002", logs)
        # CLEANING(25) + STORED(25) = 50
        assert frozen == 50.0

    def test_calculate_frozen_time_all_frozen(self):
        """测试计算全部为冰冻的器械"""
        logs = create_mock_logs()
        frozen = calculate_frozen_time("INS-003", logs)
        # CLEANING(50) + STORED(50) = 100
        assert frozen == 100.0


class TestCalculateInstrumentCosts:
    """测试计算器械成本"""

    def test_calculate_instrument_costs(self):
        """测试计算器械成本"""
        logs = create_mock_logs()
        instrument_info = {
            "INS-001": {
                "instrument_id": "INS-001",
                "instrument_type": "止血钳",
                "department": "骨科"
            }
        }

        record = calculate_instrument_costs("INS-001", logs, instrument_info)

        assert record.instrument_id == "INS-001"
        assert record.instrument_type == "止血钳"
        assert record.department == "骨科"
        assert record.active_time_minutes == 100.0
        assert record.frozen_time_minutes == 20.0
        # 成本计算验证
        assert record.active_cost == 100.0 * COST_PARAMS["active_usage_cost"]

    def test_calculate_instrument_costs_not_found(self):
        """测试计算不存在的器械"""
        logs = create_mock_logs()
        instrument_info = {}

        record = calculate_instrument_costs("INS-NONEXISTENT", logs, instrument_info)

        assert record.instrument_type == "未知"
        assert record.department == "未知"


class TestAttributeCostByDept:
    """测试成本归因到科室"""

    def test_attribute_cost_by_dept(self):
        """测试成本归因"""
        logs = create_mock_logs()
        instruments = {
            "INS-001": {"instrument_id": "INS-001", "instrument_type": "止血钳", "department": "骨科"},
            "INS-002": {"instrument_id": "INS-002", "instrument_type": "手术剪", "department": "普外科"},
            "INS-003": {"instrument_id": "INS-003", "instrument_type": "持针器", "department": "神经外科"},
        }

        instrument_records, dept_summaries = attribute_cost_by_dept(instruments, logs)

        assert len(instrument_records) == 3

        # 检查科室汇总
        dept_dict = {s.department: s for s in dept_summaries}
        assert "骨科" in dept_dict
        assert "普外科" in dept_dict
        assert "神经外科" in dept_dict

        # 骨科汇总验证
        bone_dept = dept_dict["骨科"]
        assert bone_dept.instrument_count == 1
        assert bone_dept.total_active_time == 100.0
        assert bone_dept.total_frozen_time == 20.0

    def test_attribute_cost_empty_instruments(self):
        """测试空器械列表"""
        logs = create_mock_logs()
        instrument_records, dept_summaries = attribute_cost_by_dept({}, logs)

        assert instrument_records == []
        assert dept_summaries == []


class TestCalculateDailyTrend:
    """测试计算每日成本趋势"""

    def test_calculate_daily_trend(self):
        """测试计算每日趋势"""
        logs = create_mock_logs()
        trend = calculate_daily_trend(logs)

        assert len(trend) >= 1
        for day in trend:
            assert "date" in day
            assert "active_time" in day
            assert "frozen_time" in day
            assert "active_cost" in day
            assert "frozen_cost" in day
            assert "total_cost" in day

    def test_calculate_daily_trend_empty(self):
        """测试空日志"""
        trend = calculate_daily_trend([])
        assert trend == []


class TestCostCalculationEdgeCases:
    """测试成本计算边界情况"""

    def test_zero_duration(self):
        """测试零时长"""
        logs = [
            EventLog(datetime(2026, 4, 1, 8, 0, 0), "INS-001", "IN_USE", "骨科", 0.0, None, ""),
        ]
        active, frozen = calculate_active_time("INS-001", logs)
        assert active == 0.0
        assert frozen == 0.0

    def test_negative_cost_params_fallback(self):
        """测试负成本参数时使用默认值"""
        logs = create_mock_logs()
        instrument_info = {
            "INS-001": {"instrument_id": "INS-001", "instrument_type": "止血钳", "department": "骨科"}
        }

        # 使用负数成本参数
        bad_params = {
            "active_usage_cost": -1.0,
            "stored_wait_cost": -0.5,
            "frozen_penalty": -0.1,
        }

        record = calculate_instrument_costs("INS-001", logs, instrument_info, bad_params)
        # 应该回退到默认值
        assert record.active_cost >= 0
        assert record.frozen_cost >= 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])