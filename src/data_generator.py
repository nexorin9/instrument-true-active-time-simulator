"""
手术器械流转合成数据生成器
用于生成器械台账和手术需求数据，支持 SimPy 仿真引擎使用
"""

import csv
import random
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import List, Optional
from pathlib import Path


# 器械类型枚举
INSTRUMENT_TYPES = [
    "止血钳", "手术剪", "持针器", "手术刀柄", "缝合针",
    "拉钩", "手术镊", "吸引器头", "电凝镊", "手术钳",
    "扩张器", "取石钳", "胆道镜器械", "腹腔镜器械", "关节镜器械"
]

# 科室列表
DEPARTMENTS = [
    "骨科", "普外科", "神经外科", "心外科", "胸外科",
    "泌尿外科", "烧伤科", "血管外科", "肛肠科", "妇科", "产科"
]

# 医生姓名库
DOCTOR_NAMES = [
    "张伟", "王芳", "李强", "赵敏", "刘洋", "陈静", "杨帆", "周涛",
    "吴霞", "郑明", "孙杰", "林梅", "马超", "胡彬", "徐丽", "高建",
    "韩磊", "董琳", "冯军", "谢娟"
]

# 器械护士姓名库
NURSE_NAMES = [
    "李娜", "王丽", "张小芳", "刘晓燕", "陈秀英", "杨秀兰",
    "周雪梅", "吴玉兰", "郑红", "孙丽丽"
]

# 手术类型
SURGERY_TYPES = [
    "腹腔镜胆囊切除术", "阑尾切除术", "疝气修补术", "结肠切除术",
    "胃大部切除术", "甲状腺切除术", "乳腺改良根治术", "肺癌根治术",
    "髋关节置换术", "膝关节置换术", "脊柱减压术", "骨折内固定术",
    "剖宫产术", "子宫切除术", "肾切除术", "膀胱手术"
]


@dataclass
class Instrument:
    """器械台账"""
    instrument_id: str           # 器械唯一标识
    instrument_type: str         # 器械类型
    department: str               # 初始所属科室

    @classmethod
    def create(cls, instrument_type: str = None, department: str = None) -> "Instrument":
        """创建随机器械

        Raises:
            ValueError: 当 instrument_type 为空字符串时
        """
        # 如果传入空字符串，使用随机类型
        if instrument_type == "":
            instrument_type = None
        return cls(
            instrument_id=f"INS-{uuid.uuid4().hex[:8].upper()}",
            instrument_type=instrument_type or random.choice(INSTRUMENT_TYPES),
            department=department or random.choice(DEPARTMENTS)
        )

    def to_dict(self) -> dict:
        return {
            "instrument_id": self.instrument_id,
            "instrument_type": self.instrument_type,
            "department": self.department
        }


@dataclass
class SurgeryDemand:
    """手术需求"""
    surgery_id: str                      # 手术唯一标识
    surgery_type: str                    # 手术类型
    required_instruments: List[str]      # 所需器械包（器械ID列表）
    surgeon_id: str                       # 主刀医生ID
    instrument_nurse_id: str              # 器械护士ID
    anesthesia_doctor_id: str             # 麻醉医生ID
    department: str                      # 手术科室
    start_time: datetime                 # 手术开始时间
    end_time: datetime                   # 手术结束时间
    day_index: int                        # 第几天（从0开始）

    @property
    def duration_minutes(self) -> int:
        """手术时长（分钟）"""
        return int((self.end_time - self.start_time).total_seconds() / 60)

    def to_dict(self) -> dict:
        return {
            "surgery_id": self.surgery_id,
            "surgery_type": self.surgery_type,
            "required_instruments": ";".join(self.required_instruments),
            "surgeon_id": self.surgeon_id,
            "instrument_nurse_id": self.instrument_nurse_id,
            "anesthesia_doctor_id": self.anesthesia_doctor_id,
            "department": self.department,
            "start_time": self.start_time.strftime("%Y-%m-%d %H:%M:%S"),
            "end_time": self.end_time.strftime("%Y-%m-%d %H:%M:%S"),
            "duration_minutes": self.duration_minutes,
            "day_index": self.day_index
        }


def generate_instruments(n: int, seed: int = 42) -> List[Instrument]:
    """
    生成 n 把器械

    Args:
        n: 器械数量
        seed: 随机种子，用于复现

    Returns:
        器械列表

    Raises:
        ValueError: 当 n <= 0 时
    """
    if n <= 0:
        raise ValueError(f"器械数量必须大于 0，当前值: {n}")

    random.seed(seed)
    instruments = []

    for i in range(n):
        # 每种器械类型尽量均匀分布
        instrument_type = INSTRUMENT_TYPES[i % len(INSTRUMENT_TYPES)]
        department = random.choice(DEPARTMENTS)
        instrument = Instrument.create(instrument_type=instrument_type, department=department)
        instruments.append(instrument)

    return instruments


def _get_required_instrument_count(surgery_type: str) -> int:
    """根据手术类型确定所需器械数量"""
    # 大型手术需要更多器械
    large_surgeries = ["肺癌根治术", "结肠切除术", "髋关节置换术", "膝关节置换术", "胃癌根治术"]
    medium_surgeries = ["腹腔镜胆囊切除术", "阑尾切除术", "甲状腺切除术", "子宫切除术", "肾切除术"]

    if surgery_type in large_surgeries:
        return random.randint(8, 15)
    elif surgery_type in medium_surgeries:
        return random.randint(5, 10)
    else:
        return random.randint(3, 7)


def generate_surgery_demands(
    instruments: List[Instrument],
    days: int,
    seed: int = 42,
    surgeries_per_day_range: tuple = (5, 15)
) -> List[SurgeryDemand]:
    """
    生成指定天数的手术需求

    Args:
        instruments: 可用器械列表
        surgeries_per_day_range: 每天手术数量范围

    Returns:
        手术需求列表

    Raises:
        ValueError: 当器械列表为空、days <= 0、或手术时间非法（结束时间早于开始时间）时
    """
    random.seed(seed)

    if not instruments:
        raise ValueError("器械列表不能为空")

    if days <= 0:
        raise ValueError(f"天数必须大于 0，当前值: {days}")

    if surgeries_per_day_range[0] <= 0:
        raise ValueError(f"每天手术数量下限必须大于 0，当前值: {surgeries_per_day_range[0]}")

    # 创建器械ID到器械对象的映射
    instrument_map = {ins.instrument_id: ins for ins in instruments}

    surgery_demands = []
    base_date = datetime(2026, 4, 1, 8, 0, 0)  # 基准日期

    for day in range(days):
        # 每天手术数量
        num_surgeries = random.randint(*surgeries_per_day_range)

        for surgery_idx in range(num_surgeries):
            # 随机选择手术类型
            surgery_type = random.choice(SURGERY_TYPES)

            # 确定所需器械数量
            required_count = _get_required_instrument_count(surgery_type)

            # 随机选择所需器械（从剩余器械中选）
            available_instruments = list(instrument_map.keys())
            if len(available_instruments) < required_count:
                required_count = len(available_instruments)

            required_instrument_ids = random.sample(available_instruments, required_count)

            # 生成手术时间
            # 每天手术从8:00开始，每台手术间隔1-3小时
            surgery_start_hour = 8 + surgery_idx * random.randint(1, 3)
            if surgery_start_hour >= 20:  # 超过20点不安排手术
                break

            surgery_start = base_date + timedelta(days=day, hours=surgery_start_hour)
            # 手术时长1-4小时
            surgery_duration = random.randint(60, 240)
            surgery_end = surgery_start + timedelta(minutes=surgery_duration)

            # 校验手术时间合法性
            if surgery_end <= surgery_start:
                continue  # 跳过无效手术数据

            # 随机选择医护人员
            department = random.choice(DEPARTMENTS)

            surgery_demand = SurgeryDemand(
                surgery_id=f"SUR-{base_date.strftime('%Y%m%d')}-{day:02d}-{surgery_idx+1:03d}",
                surgery_type=surgery_type,
                required_instruments=required_instrument_ids,
                surgeon_id=random.choice(DOCTOR_NAMES),
                instrument_nurse_id=random.choice(NURSE_NAMES),
                anesthesia_doctor_id=random.choice(DOCTOR_NAMES),
                department=department,
                start_time=surgery_start,
                end_time=surgery_end,
                day_index=day
            )
            surgery_demands.append(surgery_demand)

    return surgery_demands


def save_instruments_to_csv(instruments: List[Instrument], output_path: str) -> None:
    """
    保存器械台账到 CSV 文件

    Args:
        instruments: 器械列表
        output_path: 输出文件路径
    """
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=["instrument_id", "instrument_type", "department"])
        writer.writeheader()
        for ins in instruments:
            writer.writerow(ins.to_dict())


def save_surgery_demands_to_csv(surgery_demands: List[SurgeryDemand], output_path: str) -> None:
    """
    保存手术需求到 CSV 文件

    Args:
        surgery_demands: 手术需求列表
        output_path: 输出文件路径
    """
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w", newline="", encoding="utf-8-sig") as f:
        fieldnames = [
            "surgery_id", "surgery_type", "required_instruments",
            "surgeon_id", "instrument_nurse_id", "anesthesia_doctor_id",
            "department", "start_time", "end_time", "duration_minutes", "day_index"
        ]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for demand in surgery_demands:
            writer.writerow(demand.to_dict())


def load_instruments_from_csv(file_path: str) -> List[Instrument]:
    """
    从 CSV 文件加载器械台账

    Args:
        file_path: CSV 文件路径

    Returns:
        器械列表

    Raises:
        FileNotFoundError: 当文件不存在时
        ValueError: 当必需字段缺失时
    """
    instruments = []
    with open(file_path, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row_num, row in enumerate(reader, start=2):
            # 跳过空行
            if not row or not row.get("instrument_id"):
                continue
            # 校验必需字段
            if not row.get("instrument_type"):
                row["instrument_type"] = random.choice(INSTRUMENT_TYPES)
            if not row.get("department"):
                row["department"] = random.choice(DEPARTMENTS)
            instruments.append(Instrument(
                instrument_id=row["instrument_id"],
                instrument_type=row["instrument_type"],
                department=row["department"]
            ))
    return instruments


def load_surgery_demands_from_csv(file_path: str) -> List[SurgeryDemand]:
    """
    从 CSV 文件加载手术需求

    Args:
        file_path: CSV 文件路径

    Returns:
        手术需求列表

    Raises:
        FileNotFoundError: 当文件不存在时
        ValueError: 当必需字段缺失或时间格式错误时
    """
    surgery_demands = []
    with open(file_path, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row_num, row in enumerate(reader, start=2):
            # 跳过空行
            if not row or not row.get("surgery_id"):
                continue
            try:
                start_time = datetime.strptime(row["start_time"], "%Y-%m-%d %H:%M:%S")
                end_time = datetime.strptime(row["end_time"], "%Y-%m-%d %H:%M:%S")
            except (ValueError, KeyError) as e:
                raise ValueError(f"CSV 第 {row_num} 行时间格式错误: {e}")

            # 校验手术时间合法性（结束时间应晚于开始时间）
            if end_time <= start_time:
                continue  # 跳过时间不合法的手术

            # 处理空器械列表
            required_instruments = row.get("required_instruments", "")
            if not required_instruments:
                required_instruments = []
            else:
                required_instruments = required_instruments.split(";")

            surgery_demands.append(SurgeryDemand(
                surgery_id=row["surgery_id"],
                surgery_type=row.get("surgery_type", "未知手术类型"),
                required_instruments=required_instruments,
                surgeon_id=row.get("surgeon_id", "未知医生"),
                instrument_nurse_id=row.get("instrument_nurse_id", "未知护士"),
                anesthesia_doctor_id=row.get("anesthesia_doctor_id", "未知麻醉医生"),
                department=row.get("department", "未知科室"),
                start_time=start_time,
                end_time=end_time,
                day_index=int(row.get("day_index", 0))
            ))
    return surgery_demands


if __name__ == "__main__":
    # 测试数据生成
    print("生成测试数据...")

    # 生成30把器械
    instruments = generate_instruments(30)
    print(f"生成 {len(instruments)} 把器械")

    # 保存器械台账
    save_instruments_to_csv(instruments, "data/test_instruments.csv")
    print("器械台账已保存到 data/test_instruments.csv")

    # 生成7天手术需求
    demands = generate_surgery_demands(instruments, days=7)
    print(f"生成 {len(demands)} 台手术需求")

    # 保存手术需求
    save_surgery_demands_to_csv(demands, "data/test_surgery_demands.csv")
    print("手术需求已保存到 data/test_surgery_demands.csv")

    print("测试数据生成完成！")
