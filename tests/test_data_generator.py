"""
测试数据生成器模块
"""
import sys
from pathlib import Path

# 添加项目根目录到 sys.path
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from datetime import datetime, timedelta
from src.data_generator import (
    Instrument,
    SurgeryDemand,
    generate_instruments,
    generate_surgery_demands,
    save_instruments_to_csv,
    save_surgery_demands_to_csv,
    load_instruments_from_csv,
    load_surgery_demands_from_csv,
    INSTRUMENT_TYPES,
    DEPARTMENTS,
)


class TestInstrument:
    """测试 Instrument 类"""

    def test_create_instrument_random(self):
        """测试创建随机器械"""
        ins = Instrument.create()
        assert ins.instrument_id is not None
        assert ins.instrument_id.startswith("INS-")
        assert len(ins.instrument_id) == 12  # INS- + 8 hex chars
        assert ins.instrument_type in INSTRUMENT_TYPES
        assert ins.department in DEPARTMENTS

    def test_create_instrument_with_params(self):
        """测试使用指定参数创建器械"""
        ins = Instrument.create(instrument_type="止血钳", department="骨科")
        assert ins.instrument_type == "止血钳"
        assert ins.department == "骨科"
        assert ins.instrument_id.startswith("INS-")

    def test_create_instrument_empty_string(self):
        """测试传入空字符串时使用随机类型"""
        ins = Instrument.create(instrument_type="", department="骨科")
        assert ins.instrument_type in INSTRUMENT_TYPES
        assert ins.department == "骨科"

    def test_to_dict(self):
        """测试转换为字典"""
        ins = Instrument.create(instrument_type="止血钳", department="骨科")
        d = ins.to_dict()
        assert d["instrument_id"] == ins.instrument_id
        assert d["instrument_type"] == "止血钳"
        assert d["department"] == "骨科"


class TestGenerateInstruments:
    """测试 generate_instruments 函数"""

    def test_generate_instruments_positive(self):
        """测试生成正常数量器械"""
        instruments = generate_instruments(10, seed=42)
        assert len(instruments) == 10
        for ins in instruments:
            assert isinstance(ins, Instrument)
            assert ins.instrument_type in INSTRUMENT_TYPES
            assert ins.department in DEPARTMENTS

    def test_generate_instruments_deterministic(self):
        """测试相同种子产生相同结果"""
        instruments1 = generate_instruments(5, seed=123)
        instruments2 = generate_instruments(5, seed=123)
        assert len(instruments1) == len(instruments2)
        for i1, i2 in zip(instruments1, instruments2):
            # instrument_id 使用 uuid.uuid4()，不受 random.seed 影响
            # 只验证类型和科室的确定性
            assert i1.instrument_type == i2.instrument_type
            assert i1.department == i2.department

    def test_generate_instruments_zero_raises(self):
        """测试生成 0 把器械时抛出异常"""
        with pytest.raises(ValueError, match="器械数量必须大于 0"):
            generate_instruments(0)

    def test_generate_instruments_negative_raises(self):
        """测试生成负数器械时抛出异常"""
        with pytest.raises(ValueError, match="器械数量必须大于 0"):
            generate_instruments(-5)


class TestGenerateSurgeryDemands:
    """测试 generate_surgery_demands 函数"""

    def test_generate_surgery_demands_basic(self):
        """测试基本生成功能"""
        instruments = generate_instruments(20, seed=42)
        demands = generate_surgery_demands(instruments, days=3, seed=42)
        assert len(demands) > 0
        for demand in demands:
            assert isinstance(demand, SurgeryDemand)
            assert demand.surgery_id.startswith("SUR-")
            assert demand.surgery_type is not None
            assert len(demand.required_instruments) > 0

    def test_generate_surgery_demands_empty_instruments_raises(self):
        """测试空器械列表时抛出异常"""
        with pytest.raises(ValueError, match="器械列表不能为空"):
            generate_surgery_demands([], days=3)

    def test_generate_surgery_demands_zero_days_raises(self):
        """测试天数为 0 时抛出异常"""
        instruments = generate_instruments(5, seed=42)
        with pytest.raises(ValueError, match="天数必须大于 0"):
            generate_surgery_demands(instruments, days=0)

    def test_generate_surgery_demands_negative_days_raises(self):
        """测试天数为负时抛出异常"""
        instruments = generate_instruments(5, seed=42)
        with pytest.raises(ValueError, match="天数必须大于 0"):
            generate_surgery_demands(instruments, days=-1)

    def test_generate_surgery_demands_duration(self):
        """测试手术时长计算"""
        instruments = generate_instruments(10, seed=42)
        demands = generate_surgery_demands(instruments, days=1, seed=42)
        for demand in demands:
            assert demand.duration_minutes > 0
            assert demand.end_time > demand.start_time


class TestSurgeryDemand:
    """测试 SurgeryDemand 类"""

    def test_duration_minutes_property(self):
        """测试手术时长计算属性"""
        start = datetime(2026, 4, 1, 8, 0, 0)
        end = datetime(2026, 4, 1, 10, 30, 0)
        demand = SurgeryDemand(
            surgery_id="SUR-TEST-001",
            surgery_type="腹腔镜胆囊切除术",
            required_instruments=["INS-001", "INS-002"],
            surgeon_id="张伟",
            instrument_nurse_id="李娜",
            anesthesia_doctor_id="王芳",
            department="普外科",
            start_time=start,
            end_time=end,
            day_index=0
        )
        assert demand.duration_minutes == 150

    def test_to_dict(self):
        """测试转换为字典"""
        start = datetime(2026, 4, 1, 8, 0, 0)
        end = datetime(2026, 4, 1, 10, 0, 0)
        demand = SurgeryDemand(
            surgery_id="SUR-TEST-001",
            surgery_type="腹腔镜胆囊切除术",
            required_instruments=["INS-001", "INS-002"],
            surgeon_id="张伟",
            instrument_nurse_id="李娜",
            anesthesia_doctor_id="王芳",
            department="普外科",
            start_time=start,
            end_time=end,
            day_index=0
        )
        d = demand.to_dict()
        assert d["surgery_id"] == "SUR-TEST-001"
        assert d["surgery_type"] == "腹腔镜胆囊切除术"
        assert "INS-001;INS-002" in d["required_instruments"]


class TestCSVOperations:
    """测试 CSV 读写操作"""

    def test_save_and_load_instruments(self, tmp_path):
        """测试保存和加载器械台账"""
        instruments = generate_instruments(5, seed=42)
        csv_path = tmp_path / "test_instruments.csv"

        save_instruments_to_csv(instruments, str(csv_path))
        assert csv_path.exists()

        loaded = load_instruments_from_csv(str(csv_path))
        assert len(loaded) == len(instruments)
        for orig, loaded_ins in zip(instruments, loaded):
            assert loaded_ins.instrument_id == orig.instrument_id
            assert loaded_ins.instrument_type == orig.instrument_type
            assert loaded_ins.department == orig.department

    def test_save_and_load_surgery_demands(self, tmp_path):
        """测试保存和加载手术需求"""
        instruments = generate_instruments(10, seed=42)
        demands = generate_surgery_demands(instruments, days=2, seed=42)
        csv_path = tmp_path / "test_demands.csv"

        save_surgery_demands_to_csv(demands, str(csv_path))
        assert csv_path.exists()

        loaded = load_surgery_demands_from_csv(str(csv_path))
        assert len(loaded) == len(demands)

    def test_load_nonexistent_file_raises(self):
        """测试加载不存在的文件时抛出异常"""
        with pytest.raises(FileNotFoundError):
            load_instruments_from_csv("nonexistent_file.csv")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])