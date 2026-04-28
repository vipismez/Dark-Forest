# weapons.py — 武器系统：光粒（点目标）和二向箔（区域降维）

import numpy as np
import config
import physics
from events import (EventQueue, make_photon_hit_event,
                    make_foil_arrive_event, EVT_PHOTON_HIT, EVT_FOIL_ARRIVE)


class ActiveFoil:
    """
    一个正在扩散的二向箔实例。
    由 WeaponSystem 统一管理，每步调用 expand() 扩大半径。
    """

    def __init__(self, foil_id: int, attacker_id: int, target_id: int,
                 center: np.ndarray, arrive_step: int):
        self.foil_id     = foil_id
        self.attacker_id = attacker_id
        self.target_id   = target_id
        self.center      = center.copy()
        self.arrive_step = arrive_step      # 开始扩散的步数
        self.radius      = 0.0             # 当前扩散半径（光年）
        self.active      = True             # False 表示已达到最大半径

    def expand(self, current_step: int) -> None:
        """每步扩大二向箔半径"""
        if not self.active:
            return
        elapsed = current_step - self.arrive_step
        self.radius = config.DARK_FOIL_SPEED * elapsed
        if self.radius >= config.DARK_FOIL_MAX_RADIUS:
            self.radius = config.DARK_FOIL_MAX_RADIUS
            self.active = False   # 停止扩散

    def covers(self, pos: np.ndarray) -> bool:
        """判断目标坐标是否已被二向箔覆盖"""
        return physics.foil_covers_point(self.center, self.radius, pos)

    def __repr__(self) -> str:
        return (f"二向箔(id={self.foil_id}, 攻击方={self.attacker_id}, "
                f"中心={self.center.round(0)}, 半径={self.radius:.1f}光年, "
                f"{'扩散中' if self.active else '已停止'})")


class WeaponSystem:
    """
    统一管理武器的发射调度与命中处理。
    - 光粒：放入事件队列，命中时通知 Universe
    - 二向箔：放入事件队列（飞行阶段）+ 维护 ActiveFoil 列表（扩散阶段）
    """

    def __init__(self, event_queue: EventQueue):
        self._eq             = event_queue
        self._foil_counter   = 0
        self.active_foils: list[ActiveFoil] = []   # 当前扩散中的二向箔列表
        self.foil_history:  list[ActiveFoil] = []   # 已停止扩散的二向箔（用于回放）

    # ── 发射接口 ──────────────────────────────────────────────

    def launch_photon(self, current_step: int, attacker_id: int,
                      target_id: int, target_pos: np.ndarray,
                      attacker_pos: np.ndarray) -> str:
        """
        发射光粒：计算飞行时间并向事件队列投递命中事件。
        返回日志字符串。
        """
        if not config.PHOTON_STRIKE_ENABLED:
            return ""
        dist = physics.distance_3d(attacker_pos, target_pos)
        flight = physics.photon_travel_steps(dist)
        hit_step = current_step + flight
        evt = make_photon_hit_event(hit_step, attacker_id, target_id, target_pos)
        self._eq.push(evt)
        return (f"文明{attacker_id} 向文明{target_id} 发射光粒"
                f"（距离 {dist:.0f} 光年，预计步 {hit_step} 命中）")

    def launch_foil(self, current_step: int, attacker_id: int,
                    target_id: int, target_pos: np.ndarray,
                    attacker_pos: np.ndarray) -> str:
        """
        投掷二向箔：计算飞行时间并向事件队列投递抵达事件。
        返回日志字符串。
        """
        if not config.DARK_FOIL_ENABLED:
            return ""
        dist = physics.distance_3d(attacker_pos, target_pos)
        flight = physics.foil_travel_steps(dist)
        arrive_step = current_step + flight
        evt = make_foil_arrive_event(arrive_step, attacker_id, target_id, target_pos)
        self._eq.push(evt)
        return (f"文明{attacker_id} 向文明{target_id} 投掷二向箔"
                f"（距离 {dist:.0f} 光年，预计步 {arrive_step} 抵达）")

    # ── 事件处理 ──────────────────────────────────────────────

    def on_foil_arrive(self, attacker_id: int, target_id: int,
                       center: np.ndarray, arrive_step: int) -> ActiveFoil:
        """
        二向箔抵达目标，创建 ActiveFoil 并加入扩散列表。
        """
        self._foil_counter += 1
        foil = ActiveFoil(
            foil_id=self._foil_counter,
            attacker_id=attacker_id,
            target_id=target_id,
            center=center,
            arrive_step=arrive_step,
        )
        self.active_foils.append(foil)
        return foil

    # ── 每步更新 ──────────────────────────────────────────────

    def step(self, current_step: int) -> None:
        """
        扩展所有正在扩散的二向箔；将已停止扩散的移入历史列表。
        """
        still_active: list[ActiveFoil] = []
        for foil in self.active_foils:
            foil.expand(current_step)
            if foil.active:
                still_active.append(foil)
            else:
                self.foil_history.append(foil)
        self.active_foils = still_active

    def check_foil_coverage(self, pos: np.ndarray) -> bool:
        """
        判断某坐标是否被任意一个（含已停止的）二向箔覆盖。
        """
        for foil in self.active_foils:
            if foil.covers(pos):
                return True
        for foil in self.foil_history:
            if foil.covers(pos):
                return True
        return False

    def all_foils(self) -> list[ActiveFoil]:
        """返回所有二向箔（扩散中 + 已停止），供可视化使用"""
        return self.active_foils + self.foil_history
