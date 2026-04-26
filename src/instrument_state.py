"""
手术器械状态机模型
定义器械流转的六个状态及其转移时间、触发条件
"""

import json
import random
from enum import Enum
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Dict, Tuple, Union


class StateType(Enum):
    """器械状态枚举"""
    RECEIVED = "RECEIVED"           # 已回收（使用后回到CSSD）
    CLEANING = "CLEANING"           # 清洗中
    STERILIZING = "STERILIZING"     # 灭菌中
    PACKED = "PACKED"              # 已打包
    STORED = "STORED"              # 存储中（待领用）
    IN_USE = "IN_USE"              # 使用中（手术室）


@dataclass
class StateTransition:
    """状态转移记录"""
    instrument_id: str
    from_state: StateType
    to_state: StateType
    transition_time_minutes: float  # 转移耗时（分钟）


# 各状态标准转移时间配置 (均值分钟, 标准差分钟)
STATE_TRANSITION_PARAMS: Dict[Tuple[StateType, StateType], Tuple[float, float]] = {
    # 器械使用后回收流程
    (StateType.IN_USE, StateType.RECEIVED): (5.0, 1.0),     # 使用完毕，护士送回CSSD

    # 清洗流程
    (StateType.RECEIVED, StateType.CLEANING): (2.0, 0.5),  # 交接登记后进入清洗
    (StateType.CLEANING, StateType.STERILIZING): (25.0, 5.0),  # 清洗完成后进入灭菌

    # 灭菌流程
    (StateType.STERILIZING, StateType.PACKED): (35.0, 5.0),  # 灭菌完成后打包

    # 打包后存储或直接领用
    (StateType.PACKED, StateType.STORED): (2.0, 0.5),     # 打包完毕进入存储区
    (StateType.PACKED, StateType.IN_USE): (3.0, 1.0),     # 紧急手术直接使用（跳存储）

    # 存储区领用
    (StateType.STORED, StateType.IN_USE): (3.0, 1.0),     # 从存储区领用到手术室
}

# 配置加载标记
_config_loaded = False


def load_config(config_path: Union[str, Path] = None) -> Dict:
    """
    从 JSON 配置文件加载参数，更新模块级 STATE_TRANSITION_PARAMS。

    Args:
        config_path: 配置文件路径，默认为 data/config.json

    Returns:
        加载的配置字典
    """
    global STATE_TRANSITION_PARAMS, _config_loaded

    if config_path is None:
        # 尝试从默认路径加载
        config_path = Path(__file__).parent.parent / "data" / "config.json"
    else:
        config_path = Path(config_path)

    if not config_path.exists():
        return {}

    with open(config_path, "r", encoding="utf-8") as f:
        config = json.load(f)

    # 更新状态转移参数
    if "state_transitions" in config:
        trans_config = config["state_transitions"]
        for key, value in trans_config.items():
            # key 格式: "IN_USE_to_RECEIVED"
            parts = key.split("_to_")
            if len(parts) == 2:
                try:
                    from_state = StateType[parts[0]]
                    to_state = StateType[parts[1]]
                    mean = float(value["mean"])
                    std = float(value["std"])
                    STATE_TRANSITION_PARAMS[(from_state, to_state)] = (mean, std)
                except (KeyError, ValueError):
                    pass  # 忽略无效的状态转换键

    _config_loaded = True
    return config


def is_config_loaded() -> bool:
    """检查配置是否已加载"""
    return _config_loaded


def get_transition_time(from_state: StateType, to_state: StateType) -> float:
    """
    获取状态转移的标准时间（分钟）

    Args:
        from_state: 当前状态
        to_state: 下一状态

    Returns:
        转移时间（分钟），如果转移不合法返回-1
    """
    key = (from_state, to_state)
    if key not in STATE_TRANSITION_PARAMS:
        return -1.0

    mean, std = STATE_TRANSITION_PARAMS[key]
    # 使用截断正态分布，确保时间非负
    transition_time = random.gauss(mean, std)
    return max(0.1, transition_time)  # 最小0.1分钟


def sample_transition_time(from_state: StateType, to_state: StateType) -> float:
    """
    抽样获取状态转移时间（带随机性）

    Args:
        from_state: 当前状态
        to_state: 下一状态

    Returns:
        抽样得到的转移时间（分钟）
    """
    return get_transition_time(from_state, to_state)


def get_next_states(current_state: StateType) -> list:
    """
    获取当前状态可以转移到的所有下一状态

    Args:
        current_state: 当前状态

    Returns:
        可转移到的状态列表
    """
    next_states = []
    for (from_s, to_s), _ in STATE_TRANSITION_PARAMS.items():
        if from_s == current_state:
            next_states.append(to_s)
    return next_states


def is_valid_transition(from_state: StateType, to_state: StateType) -> bool:
    """
    判断状态转移是否合法

    Args:
        from_state: 当前状态
        to_state: 目标状态

    Returns:
        是否合法
    """
    return (from_state, to_state) in STATE_TRANSITION_PARAMS


def get_state_description(state: StateType) -> str:
    """
    获取状态的中文描述

    Args:
        state: 状态枚举

    Returns:
        中文描述
    """
    descriptions = {
        StateType.RECEIVED: "已回收（使用后回到CSSD）",
        StateType.CLEANING: "清洗中",
        StateType.STERILIZING: "灭菌中",
        StateType.PACKED: "已打包",
        StateType.STORED: "存储中（待领用）",
        StateType.IN_USE: "使用中（手术室）"
    }
    return descriptions.get(state, "未知状态")


def get_transition_description(from_state: StateType, to_state: StateType) -> str:
    """
    获取状态转移的中文描述

    Args:
        from_state: 当前状态
        to_state: 下一状态

    Returns:
        转移描述
    """
    descriptions = {
        (StateType.IN_USE, StateType.RECEIVED): "使用完毕，送回CSSD",
        (StateType.RECEIVED, StateType.CLEANING): "交接登记，进入清洗",
        (StateType.CLEANING, StateType.STERILIZING): "清洗完成，进入灭菌",
        (StateType.STERILIZING, StateType.PACKED): "灭菌完成，进入打包",
        (StateType.PACKED, StateType.STORED): "打包完毕，进入存储区",
        (StateType.PACKED, StateType.IN_USE): "紧急手术，直接领用",
        (StateType.STORED, StateType.IN_USE): "从存储区领用到手术室"
    }
    return descriptions.get((from_state, to_state), f"{from_state.value} -> {to_state.value}")


@dataclass
class InstrumentStateMachine:
    """器械状态机"""
    instrument_id: str
    current_state: StateType
    state_history: list = None

    def __post_init__(self):
        if self.state_history is None:
            self.state_history = []

    def transition_to(self, next_state: StateType) -> float:
        """
        执行状态转移

        Args:
            next_state: 目标状态

        Returns:
            转移耗时（分钟）

        Raises:
            ValueError: 如果转移不合法
        """
        if not is_valid_transition(self.current_state, next_state):
            valid_next = get_next_states(self.current_state)
            raise ValueError(
                f"非法状态转移: {self.current_state.value} -> {next_state.value}, "
                f"合法的下一状态: {[s.value for s in valid_next]}"
            )

        transition_time = sample_transition_time(self.current_state, next_state)

        # 记录转移
        self.state_history.append(StateTransition(
            instrument_id=self.instrument_id,
            from_state=self.current_state,
            to_state=next_state,
            transition_time_minutes=transition_time
        ))

        self.current_state = next_state
        return transition_time

    def can_transition_to(self, next_state: StateType) -> bool:
        """
        判断是否可以转移到目标状态

        Args:
            next_state: 目标状态

        Returns:
            是否可以转移
        """
        return is_valid_transition(self.current_state, next_state)

    def get_total_time_in_state(self, state: StateType) -> float:
        """
        计算在某个状态停留的总时长

        Returns:
            总时长（分钟）
        """
        total = 0.0
        for trans in self.state_history:
            if trans.from_state == state or trans.to_state == state:
                if trans.from_state == state:
                    total += trans.transition_time_minutes
        return total

    def reset(self, initial_state: StateType = StateType.RECEIVED):
        """
        重置状态机

        Args:
            initial_state: 初始状态
        """
        self.current_state = initial_state
        self.state_history = []


if __name__ == "__main__":
    # 测试状态机
    print("=== 器械状态机测试 ===\n")

    # 测试各状态描述
    print("状态说明:")
    for state in StateType:
        print(f"  {state.value}: {get_state_description(state)}")

    print("\n状态转移及耗时 (均值, 标准差):")
    for (from_s, to_s), (mean, std) in STATE_TRANSITION_PARAMS.items():
        desc = get_transition_description(from_s, to_s)
        print(f"  {from_s.value} -> {to_s.value}: {desc} ({mean}±{std}分钟)")

    # 测试状态机
    print("\n状态转移模拟:")
    sm = InstrumentStateMachine("INS-TEST001", StateType.IN_USE)
    print(f"  初始状态: {sm.current_state.value}")

    # 模拟一个完整的流转周期
    transitions = [
        StateType.RECEIVED,
        StateType.CLEANING,
        StateType.STERILIZING,
        StateType.PACKED,
        StateType.STORED,
    ]

    for next_state in transitions:
        try:
            time_cost = sm.transition_to(next_state)
            print(f"  -> {next_state.value}: 耗时 {time_cost:.2f} 分钟")
        except ValueError as e:
            print(f"  转移失败: {e}")

    # 领用
    print(f"\n  从存储区领用到手术室:")
    time_cost = sm.transition_to(StateType.IN_USE)
    print(f"  -> {StateType.IN_USE.value}: 耗时 {time_cost:.2f} 分钟")

    print("\n状态历史记录:")
    for i, trans in enumerate(sm.state_history):
        desc = get_transition_description(trans.from_state, trans.to_state)
        print(f"  {i+1}. {trans.from_state.value} -> {trans.to_state.value}: {desc} ({trans.transition_time_minutes:.2f}分钟)")
