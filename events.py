# events.py — 事件数据结构与优先队列
# 所有跨文明的异步交互（广播、探测、打击、殖民）均通过事件队列驱动

import heapq
from dataclasses import dataclass, field
from typing import Any, Optional
import numpy as np


# ── 事件类型常量 ──────────────────────────────────────────────
EVT_BROADCAST    = "广播"       # 文明主动发出电磁广播
EVT_DETECTION    = "探测"       # 文明被另一文明探测到
EVT_STRIKE_LAUNCH= "打击发射"   # 发动光粒/二向箔打击
EVT_PHOTON_HIT   = "光粒命中"   # 光粒抵达目标
EVT_FOIL_LAUNCH  = "二向箔发射" # 二向箔投掷
EVT_FOIL_ARRIVE  = "二向箔抵达" # 二向箔到达目标坐标，开始扩散
EVT_COLONY       = "殖民"       # 文明向外扩张殖民


@dataclass(order=True)
class Event:
    """
    单个模拟事件。
    order=True 使 Event 可以直接放入 heapq，按 trigger_step 排序。
    数据字段用 field(compare=False) 排除在比较逻辑之外。
    """
    trigger_step: int                        # 事件触发的模拟步数
    event_type:   str   = field(compare=False)
    source_id:    Optional[int] = field(compare=False, default=None)   # 来源文明 ID
    target_id:    Optional[int] = field(compare=False, default=None)   # 目标文明 ID（可空）
    position:     Optional[Any] = field(compare=False, default=None)   # 事件发生坐标（np.ndarray）
    payload:      Optional[Any] = field(compare=False, default=None)   # 附加数据（字典）

    def describe(self) -> str:
        """返回事件的中文描述字符串，用于日志显示"""
        src = f"文明{self.source_id}" if self.source_id is not None else "未知"
        tgt = f"→ 文明{self.target_id}" if self.target_id is not None else ""
        return f"[步{self.trigger_step:>4}] {self.event_type}  {src} {tgt}"


class EventQueue:
    """基于 heapq 的最小堆优先队列，按触发步数升序排列事件"""

    def __init__(self):
        self._heap: list[Event] = []
        self._history: list[Event] = []   # 已处理事件历史，供可视化回放使用

    def push(self, event: Event) -> None:
        """将事件加入队列"""
        heapq.heappush(self._heap, event)

    def pop_until(self, current_step: int) -> list[Event]:
        """
        弹出所有触发步 <= current_step 的事件，按时间顺序返回。
        """
        due: list[Event] = []
        while self._heap and self._heap[0].trigger_step <= current_step:
            evt = heapq.heappop(self._heap)
            due.append(evt)
            self._history.append(evt)
        return due

    def peek_next_step(self) -> Optional[int]:
        """查看队列中最早的待触发步数（不弹出），队列为空返回 None"""
        if self._heap:
            return self._heap[0].trigger_step
        return None

    def __len__(self) -> int:
        return len(self._heap)

    @property
    def history(self) -> list[Event]:
        return self._history


def make_broadcast_event(step: int, civ_id: int,
                         position: np.ndarray, exposure: float) -> Event:
    """创建广播事件"""
    return Event(
        trigger_step=step,
        event_type=EVT_BROADCAST,
        source_id=civ_id,
        position=position.copy(),
        payload={"exposure": exposure},
    )


def make_detection_event(step: int, detector_id: int, detected_id: int,
                         position: np.ndarray, signal: float) -> Event:
    """创建探测事件"""
    return Event(
        trigger_step=step,
        event_type=EVT_DETECTION,
        source_id=detector_id,
        target_id=detected_id,
        position=position.copy(),
        payload={"signal": signal},
    )


def make_photon_hit_event(step: int, attacker_id: int, target_id: int,
                          position: np.ndarray) -> Event:
    """创建光粒命中事件"""
    return Event(
        trigger_step=step,
        event_type=EVT_PHOTON_HIT,
        source_id=attacker_id,
        target_id=target_id,
        position=position.copy(),
    )


def make_foil_arrive_event(step: int, attacker_id: int, target_id: int,
                           position: np.ndarray) -> Event:
    """创建二向箔抵达事件"""
    return Event(
        trigger_step=step,
        event_type=EVT_FOIL_ARRIVE,
        source_id=attacker_id,
        target_id=target_id,
        position=position.copy(),
        payload={"radius": 0.0},   # 初始扩散半径
    )


def make_colony_event(step: int, civ_id: int, new_position: np.ndarray) -> Event:
    """创建殖民扩张事件"""
    return Event(
        trigger_step=step,
        event_type=EVT_COLONY,
        source_id=civ_id,
        position=new_position.copy(),
    )
