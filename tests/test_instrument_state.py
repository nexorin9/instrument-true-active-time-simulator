"""
测试器械状态机模块
"""
import sys
from pathlib import Path

# 添加项目根目录到 sys.path
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from src.instrument_state import (
    StateType,
    StateTransition,
    InstrumentStateMachine,
    get_transition_time,
    sample_transition_time,
    get_next_states,
    is_valid_transition,
    get_state_description,
    get_transition_description,
    STATE_TRANSITION_PARAMS,
    load_config,
    is_config_loaded,
)


class TestStateType:
    """测试状态类型枚举"""

    def test_all_states_exist(self):
        """测试所有状态都存在"""
        expected_states = [
            "RECEIVED", "CLEANING", "STERILIZING",
            "PACKED", "STORED", "IN_USE"
        ]
        for state_name in expected_states:
            assert hasattr(StateType, state_name)
            state = getattr(StateType, state_name)
            assert state.value == state_name

    def test_state_values(self):
        """测试状态值"""
        assert StateType.RECEIVED.value == "RECEIVED"
        assert StateType.CLEANING.value == "CLEANING"
        assert StateType.IN_USE.value == "IN_USE"


class TestInstrumentStateMachine:
    """测试器械状态机类"""

    def test_init(self):
        """测试状态机初始化"""
        sm = InstrumentStateMachine("INS-TEST001", StateType.STORED)
        assert sm.instrument_id == "INS-TEST001"
        assert sm.current_state == StateType.STORED
        assert sm.state_history == []

    def test_valid_transition(self):
        """测试合法状态转移"""
        sm = InstrumentStateMachine("INS-TEST001", StateType.STORED)
        next_state = StateType.IN_USE
        assert sm.can_transition_to(next_state)

        time_cost = sm.transition_to(next_state)
        assert time_cost > 0
        assert sm.current_state == next_state
        assert len(sm.state_history) == 1

    def test_invalid_transition_raises(self):
        """测试非法状态转移抛出异常"""
        sm = InstrumentStateMachine("INS-TEST001", StateType.IN_USE)
        # IN_USE 不能直接转到 RECEIVED，需要先 return_instrument
        # 但这里测试的是 RECEIVED -> CLEANING 这种不合法的
        with pytest.raises(ValueError, match="非法状态转移"):
            sm.transition_to(StateType.CLEANING)

    def test_state_history_recorded(self):
        """测试状态历史记录"""
        sm = InstrumentStateMachine("INS-TEST001", StateType.STORED)
        sm.transition_to(StateType.IN_USE)
        assert len(sm.state_history) == 1
        assert sm.state_history[0].from_state == StateType.STORED
        assert sm.state_history[0].to_state == StateType.IN_USE

    def test_get_total_time_in_state(self):
        """测试计算在某个状态停留的总时长"""
        sm = InstrumentStateMachine("INS-TEST001", StateType.STORED)
        sm.transition_to(StateType.IN_USE)
        # 从 STORED 到 IN_USE 的转移会记录时间
        total = sm.get_total_time_in_state(StateType.STORED)
        assert total >= 0

    def test_reset(self):
        """测试状态机重置"""
        sm = InstrumentStateMachine("INS-TEST001", StateType.IN_USE)
        sm.transition_to(StateType.RECEIVED)
        sm.reset(StateType.STORED)
        assert sm.current_state == StateType.STORED
        assert sm.state_history == []


class TestTransitionFunctions:
    """测试状态转移相关函数"""

    def test_get_transition_time_valid(self):
        """测试获取合法转移的标准时间"""
        time = get_transition_time(StateType.STORED, StateType.IN_USE)
        assert time > 0
        # 检查是否在合理范围内（均值 ± 3*标准差）
        mean, std = STATE_TRANSITION_PARAMS[(StateType.STORED, StateType.IN_USE)]
        assert time < mean + 3 * std

    def test_get_transition_time_invalid(self):
        """测试获取非法转移的标准时间返回 -1"""
        time = get_transition_time(StateType.IN_USE, StateType.CLEANING)
        assert time == -1.0

    def test_sample_transition_time(self):
        """测试抽样转移时间"""
        times = [sample_transition_time(StateType.STORED, StateType.IN_USE) for _ in range(100)]
        # 多次抽样的平均值应该接近均值
        avg_time = sum(times) / len(times)
        mean, std = STATE_TRANSITION_PARAMS[(StateType.STORED, StateType.IN_USE)]
        # 允许一定偏差
        assert abs(avg_time - mean) < std * 2

    def test_get_next_states(self):
        """测试获取下一可转移状态"""
        next_states = get_next_states(StateType.STORED)
        assert StateType.IN_USE in next_states

        next_states = get_next_states(StateType.IN_USE)
        assert StateType.RECEIVED in next_states

    def test_is_valid_transition(self):
        """测试判断状态转移是否合法"""
        assert is_valid_transition(StateType.STORED, StateType.IN_USE) is True
        assert is_valid_transition(StateType.IN_USE, StateType.CLEANING) is False


class TestDescriptionFunctions:
    """测试描述相关函数"""

    def test_get_state_description(self):
        """测试获取状态描述"""
        desc = get_state_description(StateType.RECEIVED)
        assert "已回收" in desc or "CSSD" in desc

        desc = get_state_description(StateType.IN_USE)
        assert "使用中" in desc or "手术室" in desc

    def test_get_transition_description(self):
        """测试获取状态转移描述"""
        desc = get_transition_description(StateType.IN_USE, StateType.RECEIVED)
        assert "送回" in desc or "完毕" in desc

        desc = get_transition_description(StateType.STORED, StateType.IN_USE)
        assert "领用" in desc or "手术室" in desc


class TestConfigLoading:
    """测试配置加载"""

    def test_is_config_loaded_initial(self):
        """测试初始状态配置加载标记"""
        # 初始应该是 False，除非之前运行过
        # 这个测试主要确保函数可调用
        result = is_config_loaded()
        assert isinstance(result, bool)

    def test_load_config_nonexistent(self):
        """测试加载不存在的配置文件"""
        result = load_config("nonexistent_path.json")
        assert result == {}


if __name__ == "__main__":
    pytest.main([__file__, "-v"])