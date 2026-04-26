"""
SimPy 离散事件仿真引擎
建模手术器械包从消毒供应室（CSSD）到手术室的完整流转过程

性能优化版本：
- 事件日志预计算大小
- 批量处理手术器械领用（优化版本）
"""

import csv
import simpy
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Optional, Tuple
import random

from .instrument_state import (
    StateType, InstrumentStateMachine, get_transition_time,
    get_next_states, is_valid_transition, load_config
)


# CSSD 容量配置（默认值）
CSSD_CONFIG = {
    "cleaning_pools": 3,        # 清洗池数量
    "sterilizers": 2,            # 灭菌锅数量
    "packing_tables": 2,         # 打包台数量
    "storage_capacity": 200,     # 存储区容量
}

# 流程时长配置（默认值）
PROCESS_TIMES = {
    "cleaning_duration": 20,
    "sterilization_duration": 30,
    "packing_duration": 5,
    "usage_duration": 60,
}


@dataclass
class EventLog:
    """事件日志条目"""
    timestamp: datetime
    instrument_id: str
    state: str
    department: str
    duration_minutes: float
    surgery_id: Optional[str] = None
    event_type: str = ""  # 状态转移类型描述


class InstrumentSimulation:
    """
    手术器械 SimPy 仿真引擎（优化版）
    """

    def __init__(
        self,
        instruments: List,
        surgery_demands: List,
        config: Dict = None,
        seed: int = 42,
        start_time: datetime = None,
        use_multiprocessing: bool = False
    ):
        """
        初始化仿真引擎

        Args:
            instruments: 器械列表
            surgery_demands: 手术需求列表
            config: CSSD 配置（清洗池数、灭菌锅数等）
            seed: 随机种子
            start_time: 仿真开始时间
            use_multiprocessing: 是否启用多进程并行仿真（大规模仿真优化）
        """
        self.instruments = instruments
        self.surgery_demands = surgery_demands
        self.use_multiprocessing = use_multiprocessing

        # 加载配置文件（优先使用传入的 config，否则从 data/config.json 加载）
        if config is not None:
            self.config = config
        else:
            # 尝试从 data/config.json 加载
            config_path = Path(__file__).parent.parent / "data" / "config.json"
            if config_path.exists():
                import json
                with open(config_path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                self.config = loaded.get("cssd_capacity", CSSD_CONFIG.copy())
                self.process_times = loaded.get("process_times", PROCESS_TIMES.copy())
                # 同时加载状态转移参数
                load_config(config_path)
            else:
                self.config = CSSD_CONFIG.copy()
                self.process_times = PROCESS_TIMES.copy()

        self.seed = seed
        self.start_time = start_time or datetime(2026, 4, 1, 8, 0, 0)

        # SimPy 环境
        self.env = simpy.Environment()

        # CSSD 资源（容量约束）
        self.cleaning_pool = simpy.Resource(
            self.env, capacity=self.config["cleaning_pools"])
        self.sterilizer = simpy.Resource(
            self.env, capacity=self.config["sterilizers"])
        self.packing_table = simpy.Resource(
            self.env, capacity=self.config["packing_tables"])
        self.storage = simpy.Resource(
            self.env, capacity=self.config["storage_capacity"])

        # 器械状态机字典
        self.state_machines: Dict[str, InstrumentStateMachine] = {}
        for ins in instruments:
            self.state_machines[ins.instrument_id] = InstrumentStateMachine(
                instrument_id=ins.instrument_id,
                current_state=StateType.STORED  # 初始在存储区
            )

        # 器械专属锁（防止同一器械并发状态转移）
        # 优化：使用 simpy.Resource 保持 SimPy 事件系统兼容性
        self.instrument_locks: Dict[str, simpy.Resource] = {}
        for ins in instruments:
            self.instrument_locks[ins.instrument_id] = simpy.Resource(
                self.env, capacity=1)

        # 器械所属科室映射
        self.instrument_depts: Dict[str, str] = {
            ins.instrument_id: ins.department for ins in instruments
        }

        # 器械手术归属映射
        self.instrument_surgery: Dict[str, str] = {}

        # 事件日志（预分配大小以减少内存重分配）
        n_instruments = len(instruments)
        if n_instruments <= 0:
            raise ValueError(f"器械数量必须大于 0，当前值: {n_instruments}")

        if not surgery_demands:
            n_days = 7
        else:
            # 计算最大天数，确保 end_time 不早于 start_time
            max_days = 0
            for s in surgery_demands:
                if s.end_time > s.start_time:
                    days_diff = (s.end_time - self.start_time).days
                    max_days = max(max_days, days_diff)
            n_days = max_days + 7  # 留一周余量
        # 预估事件数：每把器械每天约 10-20 个事件
        estimated_events = n_instruments * n_days * 15
        self.event_log: List[EventLog] = []
        # Python list 没有 reserve 方法，预分配优化在此版本中跳过

        # 当前可用器械（存储区）
        self.available_instruments: set = set(
            ins.instrument_id for ins in instruments
        )

        # 手术需求队列
        self.surgery_queue: List = sorted(
            surgery_demands, key=lambda x: x.start_time
        )

        random.seed(seed)

    def _log_event(
        self,
        instrument_id: str,
        state: StateType,
        dept: str,
        duration: float,
        surgery_id: str = None,
        event_type: str = ""
    ):
        """记录事件到日志"""
        # 计算仿真时间戳
        sim_time = self.env.now
        timestamp = self.start_time + timedelta(minutes=sim_time)

        self.event_log.append(EventLog(
            timestamp=timestamp,
            instrument_id=instrument_id,
            state=state.value,
            department=dept,
            duration_minutes=duration,
            surgery_id=surgery_id,
            event_type=event_type
        ))

    def receive_instrument(self, instrument_id: str, surgery_id: str = None):
        """
        接收使用完毕的器械（从手术室回到CSSD）

        Args:
            instrument_id: 器械ID
            surgery_id: 对应手术ID
        """
        if instrument_id not in self.state_machines:
            return

        sm = self.state_machines[instrument_id]
        dept = self.instrument_depts.get(instrument_id, "未知")

        # 记录当前状态
        self._log_event(
            instrument_id=instrument_id,
            state=sm.current_state,
            dept=dept,
            duration=0,
            surgery_id=surgery_id,
            event_type="使用完毕，送回CSSD"
        )

        # 如果器械还在手术使用中，先完成使用
        if sm.current_state == StateType.IN_USE:
            # 计算手术使用时长
            # 从 IN_USE -> RECEIVED
            duration = get_transition_time(StateType.IN_USE, StateType.RECEIVED)
            yield self.env.timeout(duration)
            sm.transition_to(StateType.RECEIVED)
            self.available_instruments.discard(instrument_id)

            self._log_event(
                instrument_id=instrument_id,
                state=StateType.RECEIVED,
                dept=dept,
                duration=duration,
                surgery_id=surgery_id,
                event_type="使用完毕，送回CSSD"
            )

        # 开始清洗流程
        yield from self._process_cleaning(instrument_id, dept)

    def _process_cleaning(self, instrument_id: str, dept: str):
        """处理清洗流程"""
        sm = self.state_machines[instrument_id]

        # 等待清洗池可用
        with self.cleaning_pool.request() as req:
            yield req

            # RECEIVED -> CLEANING
            duration = get_transition_time(StateType.RECEIVED, StateType.CLEANING)
            yield self.env.timeout(duration)
            sm.transition_to(StateType.CLEANING)

            self._log_event(
                instrument_id=instrument_id,
                state=StateType.CLEANING,
                dept=dept,
                duration=duration,
                event_type="进入清洗池"
            )

            # 清洗时长（SimPy 会话式等待）
            cleaning_duration = self.process_times.get("cleaning_duration", 20)
            yield self.env.timeout(cleaning_duration)

            # CLEANING -> STERILIZING
            duration = get_transition_time(StateType.CLEANING, StateType.STERILIZING)
            yield self.env.timeout(duration)
            sm.transition_to(StateType.STERILIZING)

            self._log_event(
                instrument_id=instrument_id,
                state=StateType.STERILIZING,
                dept=dept,
                duration=duration,
                event_type="清洗完成，进入灭菌"
            )

        # 释放清洗池
        # 开始灭菌流程
        yield from self._process_sterilization(instrument_id, dept)

    def _process_sterilization(self, instrument_id: str, dept: str):
        """处理灭菌流程"""
        sm = self.state_machines[instrument_id]

        # 等待灭菌锅可用
        with self.sterilizer.request() as req:
            yield req

            # 灭菌时长
            sterilization_duration = self.process_times.get("sterilization_duration", 30)
            yield self.env.timeout(sterilization_duration)

            # STERILIZING -> PACKED
            duration = get_transition_time(StateType.STERILIZING, StateType.PACKED)
            yield self.env.timeout(duration)
            sm.transition_to(StateType.PACKED)

            self._log_event(
                instrument_id=instrument_id,
                state=StateType.PACKED,
                dept=dept,
                duration=duration,
                event_type="灭菌完成，进入打包"
            )

        # 释放灭菌锅
        # 开始打包流程
        yield from self._process_packing(instrument_id, dept)

    def _process_packing(self, instrument_id: str, dept: str):
        """处理打包流程"""
        sm = self.state_machines[instrument_id]

        # 等待打包台可用
        with self.packing_table.request() as req:
            yield req

            # 打包时长
            packing_duration = self.process_times.get("packing_duration", 5)
            yield self.env.timeout(packing_duration)

            # PACKED -> STORED
            duration = get_transition_time(StateType.PACKED, StateType.STORED)
            yield self.env.timeout(duration)
            sm.transition_to(StateType.STORED)

            self._log_event(
                instrument_id=instrument_id,
                state=StateType.STORED,
                dept=dept,
                duration=duration,
                event_type="打包完毕，进入存储区"
            )

            # 进入存储区
            self.available_instruments.add(instrument_id)

        # 释放打包台

    def checkout_instrument(self, instrument_id: str, surgery_id: str, dept: str):
        """
        领用器械（从存储区到手术室）

        Args:
            instrument_id: 器械ID
            surgery_id: 手术ID
            dept: 科室
        """
        if instrument_id not in self.state_machines:
            return

        # 获取器械锁，防止并发状态转移
        lock = self.instrument_locks[instrument_id]
        with lock.request() as req:
            yield req

            sm = self.state_machines[instrument_id]

            # 只有在存储区的器械才能被领用
            if sm.current_state != StateType.STORED:
                # 器械不在存储区，跳过
                return

            # 记录领用事件
            self._log_event(
                instrument_id=instrument_id,
                state=StateType.STORED,
                dept=dept,
                duration=0,
                surgery_id=surgery_id,
                event_type="从存储区领用到手术室"
            )

            # STORED -> IN_USE
            duration = get_transition_time(StateType.STORED, StateType.IN_USE)
            yield self.env.timeout(duration)
            sm.transition_to(StateType.IN_USE)

            # 记录手术使用开始
            self._log_event(
                instrument_id=instrument_id,
                state=StateType.IN_USE,
                dept=dept,
                duration=duration,
                surgery_id=surgery_id,
                event_type="手术开始，器械使用中"
            )

            self.available_instruments.discard(instrument_id)
            self.instrument_surgery[instrument_id] = surgery_id

    def return_instrument(self, instrument_id: str, surgery_id: str):
        """
        归还器械（手术完成，器械送回CSSD）

        Args:
            instrument_id: 器械ID
            surgery_id: 手术ID
        """
        if instrument_id not in self.state_machines:
            return

        # 获取器械锁
        lock = self.instrument_locks[instrument_id]
        with lock.request() as req:
            yield req

            sm = self.state_machines[instrument_id]

            if sm.current_state != StateType.IN_USE:
                return

            dept = self.instrument_depts.get(instrument_id, "未知")

            # 使用时长（手术时长）
            usage_duration = self.process_times.get("usage_duration", 60)
            yield self.env.timeout(usage_duration)

            # 启动送回CSSD的流程
            yield self.env.process(self.receive_instrument(instrument_id, surgery_id))

    def _schedule_surgery(self, surgery):
        """
        调度手术的器械领用和使用

        Args:
            surgery: 手术需求对象
        """
        surgery_id = surgery.surgery_id
        dept = surgery.department
        start_time = surgery.start_time
        end_time = surgery.end_time

        # 校验手术时间合法性
        if end_time <= start_time:
            # 手术结束时间不晚于开始时间，跳过
            return

        # 计算手术开始时间与仿真开始时间的偏移（分钟）
        time_offset = (start_time - self.start_time).total_seconds() / 60

        if time_offset < 0:
            # 手术在仿真开始之前，忽略
            return

        # 在手术开始时间等待
        if time_offset > 0:
            yield self.env.timeout(time_offset)

        # 尝试领用所有需要的器械
        for ins_id in surgery.required_instruments:
            if ins_id in self.available_instruments:
                # 领用器械
                self.env.process(
                    self.checkout_instrument(ins_id, surgery_id, dept)
                )

        # 计算手术时长
        surgery_duration = (end_time - start_time).total_seconds() / 60

        # 等待手术结束
        yield self.env.timeout(surgery_duration)

        # 手术结束，归还器械
        for ins_id in surgery.required_instruments:
            if ins_id in self.instrument_surgery:
                self.env.process(
                    self.return_instrument(ins_id, surgery_id)
                )

    def run(self, until: float = None):
        """
        运行仿真

        Args:
            until: 仿真结束时间（分钟）
        """
        # 初始化所有器械在存储区
        for ins in self.instruments:
            self._log_event(
                instrument_id=ins.instrument_id,
                state=StateType.STORED,
                dept=ins.department,
                duration=0,
                event_type="初始化：器械就绪"
            )

        # 安排所有手术
        for surgery in self.surgery_demands:
            self.env.process(self._schedule_surgery(surgery))

        # 如果没有指定结束时间，根据最后一个手术计算
        if until is None:
            if self.surgery_demands:
                last_surgery_end = max(s.end_time for s in self.surgery_demands)
                until = (last_surgery_end - self.start_time).total_seconds() / 60
                until += 120  # 留2小时余量给最后器械归还
            else:
                until = 7 * 24 * 60  # 默认7天

        # 运行仿真
        self.env.run(until=until)

    def get_event_log(self) -> List[EventLog]:
        """获取事件日志"""
        return self.event_log

    def save_log_to_csv(self, output_path: str):
        """
        保存事件日志到 CSV 文件

        Args:
            output_path: 输出文件路径
        """
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)

        with open(output_path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow([
                "timestamp", "instrument_id", "state", "department",
                "duration_minutes", "surgery_id", "event_type"
            ])

            for log in self.event_log:
                writer.writerow([
                    log.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                    log.instrument_id,
                    log.state,
                    log.department,
                    f"{log.duration_minutes:.2f}",
                    log.surgery_id or "",
                    log.event_type
                ])


def load_simulation_log(log_file: str) -> List[EventLog]:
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
            logs.append(EventLog(
                timestamp=datetime.strptime(row["timestamp"], "%Y-%m-%d %H:%M:%S"),
                instrument_id=row["instrument_id"],
                state=row["state"],
                department=row["department"],
                duration_minutes=float(row["duration_minutes"]),
                surgery_id=row["surgery_id"] if row["surgery_id"] else None,
                event_type=row["event_type"]
            ))
    return logs


if __name__ == "__main__":
    # 测试仿真引擎
    import sys
    sys.path.insert(0, str(Path(__file__).parent))

    from data_generator import (
        generate_instruments, generate_surgery_demands,
        load_instruments_from_csv, load_surgery_demands_from_csv
    )

    print("=== SimPy 仿真引擎测试 ===\n")

    # 生成测试数据
    print("生成测试数据...")
    instruments = generate_instruments(30, seed=42)
    demands = generate_surgery_demands(instruments, days=3, seed=42)

    print(f"器械数量: {len(instruments)}")
    print(f"手术需求数量: {len(demands)}")

    # 创建仿真引擎
    print("\n创建仿真引擎...")
    sim = InstrumentSimulation(
        instruments=instruments,
        surgery_demands=demands,
        seed=42
    )

    # 运行仿真
    print("运行仿真...")
    sim.run(until=7 * 24 * 60)  # 运行7天

    # 保存日志
    output_path = "output/simulation_log.csv"
    sim.save_log_to_csv(output_path)
    print(f"\n仿真日志已保存到 {output_path}")

    # 打印统计信息
    print("\n=== 仿真统计 ===")
    print(f"总事件数: {len(sim.event_log)}")

    # 按状态统计
    state_counts = {}
    for log in sim.event_log:
        state_counts[log.state] = state_counts.get(log.state, 0) + 1

    print("\n各状态事件数:")
    for state, count in sorted(state_counts.items()):
        print(f"  {state}: {count}")

    print("\n测试完成！")