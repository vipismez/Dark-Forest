# civilization.py — 文明实体、状态机与决策逻辑

import numpy as np
from enum import Enum, auto
import config
import physics


class CivState(Enum):
    DORMANT       = auto()   # 孕育中（尚未激活）
    EMERGING      = auto()   # 刚诞生
    EXPANDING     = auto()   # 扩张期
    BROADCASTING  = auto()   # 广播暴露
    HIDING        = auto()   # 主动隐藏
    DESTROYED     = auto()   # 被光粒摧毁
    DIMENSIONIZED = auto()   # 被二向箔二维化（永久死亡陷阱）


class Personality(Enum):
    HIDER    = "HIDER"      # 隐藏者
    EXPLORER = "EXPLORER"   # 探索者
    CLEANSER = "CLEANSER"   # 清理者


_DORMANT_STEPS = 10   # 文明从 DORMANT 到 EMERGING 所需最少步数


class Civilization:
    """
    代表一个宇宙文明的完整状态与行为逻辑。
    """

    _id_counter = 0

    def __init__(self, position: np.ndarray, rng: np.random.Generator,
                 birth_step: int = 0):
        Civilization._id_counter += 1
        self.civ_id: int = Civilization._id_counter
        self.position: np.ndarray = position.copy()

        # 技术值（对数正态分布初始化）
        self.tech: float = float(rng.lognormal(
            mean=config.TECH_INIT_MU, sigma=config.TECH_INIT_SIGMA))

        # 暴露度
        self.exposure: float = 0.0

        # 活动半径（受光速限制逐步扩张；技术值只决定上限）
        self.activity_radius: float = 0.0

        # 广播强度（0~1，由性格和状态动态决定）
        self.broadcast_intensity: float = 0.0

        # 战争会暂时压制互动范围上限，并在冷却后缓慢恢复
        self.activity_cap_factor: float = 1.0
        self.activity_freeze_steps: int = 0
        self.tech_growth_factor: float = 1.0
        self.tech_penalty_steps: int = 0

        # 性格
        self.personality: Personality = _sample_personality(rng)

        # 状态
        self.state: CivState = CivState.DORMANT
        self.birth_step: int = birth_step
        self.dormant_end_step: int = birth_step + _DORMANT_STEPS

        # 已知的其他文明信息 {civ_id: {"last_known_tech": float, "suspicion": float}}
        self.known_civs: dict[int, dict] = {}

        # 打击历史（已发动的打击目标 id 集合，避免重复打击）
        self.strike_targets: set[int] = set()

        # 历史轨迹（坐标列表，用于可视化）
        self.trajectory: list[np.ndarray] = [position.copy()]

        # 统计
        self.strikes_launched: int = 0
        self.strikes_received: int = 0

    # ── 状态判断 ──────────────────────────────────────────────

    @property
    def is_alive(self) -> bool:
        return self.state not in (CivState.DESTROYED, CivState.DIMENSIONIZED)

    @property
    def is_active(self) -> bool:
        return self.state not in (CivState.DORMANT,
                                  CivState.DESTROYED,
                                  CivState.DIMENSIONIZED)

    # ── 每步更新 ──────────────────────────────────────────────

    def step(self, current_step: int, rng: np.random.Generator) -> list[str]:
        """
        执行单步更新，返回本步产生的日志消息列表（供 Universe 收集）。
        不直接产生事件，由 Universe 统一调度。
        """
        if not self.is_alive:
            return []

        log: list[str] = []

        # 1. 孕育 → 诞生
        if self.state == CivState.DORMANT:
            if current_step >= self.dormant_end_step:
                self.state = CivState.EMERGING
                log.append(f"文明{self.civ_id}（{self.personality.value}）在 {_fmt_pos(self.position)} 诞生")
            return log

        # 2. 技术成长
        self._grow_tech(rng, log)

        # 3. 状态转移
        self._update_state(rng, log)

        # 4. 更新活动半径与暴露度
        self._update_activity_radius()
        self._update_exposure(rng)

        # 5. 记录轨迹
        self.trajectory.append(self.position.copy())

        return log

    def _grow_tech(self, rng: np.random.Generator, log: list[str]) -> None:
        """技术爆炸：正常增长 + 随机跳跃"""
        if self.tech_penalty_steps > 0:
            self.tech_penalty_steps -= 1
        else:
            self.tech_growth_factor = 1.0

        normal_growth = self.tech * config.TECH_GROWTH_RATE * self.tech_growth_factor
        self.tech += normal_growth

        if rng.random() < config.TECH_JUMP_PROB:
            jump = self.tech * config.TECH_JUMP_MAGNITUDE * rng.uniform(0.5, 1.5)
            self.tech += jump
            log.append(f"文明{self.civ_id} 发生技术跳跃！技术值 → {self.tech:.1f}")

    def _update_state(self, rng: np.random.Generator, log: list[str]) -> None:
        """根据当前技术和性格更新状态"""
        if self.state == CivState.EMERGING:
            self.state = CivState.HIDING if self.personality == Personality.HIDER else CivState.EXPANDING
            return

        tendency = config.BROADCAST_TENDENCY[self.personality.value]

        if self.tech >= config.TECH_EXPAND_THRESHOLD:
            # 可以扩张
            if self.state == CivState.HIDING and rng.random() < 0.05:
                # 隐藏者偶尔切换状态评估
                pass
            if (self.state not in (CivState.HIDING, CivState.BROADCASTING)
                    and self.state != CivState.EXPANDING):
                self.state = CivState.EXPANDING

        if (self.tech >= config.TECH_BROADCAST_THRESHOLD
                and rng.random() < tendency):
            self.state = CivState.BROADCASTING
        elif self.state == CivState.BROADCASTING and rng.random() < 0.3:
            # 广播一段时间后可能回到扩张/隐藏状态
            self.state = (CivState.HIDING
                          if self.personality == Personality.HIDER
                          else CivState.EXPANDING)

    def _update_exposure(self, rng: np.random.Generator) -> None:
        """每步更新暴露度"""
        # 自然衰减
        self.exposure *= config.EXPOSURE_DECAY

        # 广播行为增加暴露
        if self.state == CivState.BROADCASTING:
            self.broadcast_intensity = config.BROADCAST_TENDENCY[self.personality.value]
            self.exposure += config.BROADCAST_EXPOSURE_GAIN * self.broadcast_intensity
        else:
            self.broadcast_intensity = 0.0

        # 工业活动背景暴露
        bg = physics.exposure_from_activity(self.activity_radius, 1.0)
        self.exposure += bg

        # 隐藏者主动压制暴露
        if self.personality == Personality.HIDER:
            self.exposure *= 0.5

        self.exposure = max(self.exposure, 0.0)

    def _update_activity_radius(self) -> None:
        """在技术上限约束下，以不超过光速的速度推进活动前沿。隐藏者不扩张。"""
        if self.activity_freeze_steps > 0:
            self.activity_freeze_steps -= 1
            return

        self.activity_cap_factor = min(
            1.0, self.activity_cap_factor + config.WAR_CAP_RECOVERY_RATE)
        
        # 隐藏者文明不进行活动范围扩张
        if self.personality == Personality.HIDER:
            return
        
        old_radius = self.activity_radius
        self.activity_radius = physics.expand_activity_radius(
            self.activity_radius, self.tech * self.activity_cap_factor)
        
        # 扩张时增加暴露度代价（方案C）
        if self.activity_radius > old_radius:
            expansion_delta = self.activity_radius - old_radius
            exposure_penalty = expansion_delta * config.ACTIVITY_EXPANSION_EXPOSURE_GAIN
            self.exposure += exposure_penalty

    def shrink_activity_radius(self, shrink_ratio: float) -> float:
        """战争或边境冲突会压缩活动范围，返回收缩后的半径。"""
        keep_ratio = float(np.clip(1.0 - shrink_ratio, 0.0, 1.0))
        shrunk = self.activity_radius * keep_ratio
        self.activity_radius = max(config.MIN_ACTIVITY_RADIUS, shrunk)
        self.activity_cap_factor = min(self.activity_cap_factor, keep_ratio)
        self.activity_freeze_steps = max(
            self.activity_freeze_steps, config.WAR_ACTIVITY_FREEZE_STEPS)
        return self.activity_radius

    def apply_war_victory_penalty(self, overlap_ratio: float,
                                  rng: np.random.Generator) -> tuple[float, float, int]:
        """战胜方也会遭受重创：活动范围减半以上，科技增速阶段性下降。"""
        high = min(
            config.WINNER_ACTIVITY_SHRINK_MAX,
            config.WINNER_ACTIVITY_SHRINK_MIN + 0.15 * overlap_ratio,
        )
        shrink_ratio = float(rng.uniform(config.WINNER_ACTIVITY_SHRINK_MIN, high))
        new_radius = self.shrink_activity_radius(shrink_ratio)

        growth_factor = float(rng.uniform(
            config.WINNER_TECH_GROWTH_FACTOR_MIN,
            config.WINNER_TECH_GROWTH_FACTOR_MAX,
        ))
        self.tech_growth_factor = min(self.tech_growth_factor, growth_factor)
        self.tech_penalty_steps = max(
            self.tech_penalty_steps, config.WINNER_TECH_PENALTY_STEPS)
        return new_radius, self.tech_growth_factor, self.tech_penalty_steps

    # ── 广播功率（供 physics 使用）──────────────────────────────

    @property
    def broadcast_power(self) -> float:
        """当前广播功率（决定信号强度）"""
        if self.state == CivState.BROADCASTING:
            return self.exposure * 10.0
        return self.exposure * 0.1   # 背景泄露

    # ── 决策：是否发动打击 ──────────────────────────────────────

    def should_strike(self, other_id: int, rng: np.random.Generator,
                      overlap_ratio: float = 0.0) -> bool:
        """
        猜疑链决策：是否对已知文明 other_id 发动打击。
        返回 True 表示决定打击。
        """
        if self.tech < config.TECH_STRIKE_THRESHOLD:
            return False
        if other_id in self.strike_targets:
            return False
        if other_id not in self.known_civs:
            return False

        info = self.known_civs[other_id]
        suspicion = info.get("suspicion", 0.0)
        overlap = max(overlap_ratio, info.get("overlap_ratio", 0.0))
        effective_suspicion = float(np.clip(
            suspicion + config.OVERLAP_SUSPICION_GAIN * overlap, 0.0, 1.0))
        coef = config.STRIKE_DECISION_COEF[self.personality.value]
        threshold = coef * config.SUSPICION_BASE

        if effective_suspicion >= threshold:
            prob = config.STRIKE_PROBABILITY_BASE + config.OVERLAP_STRIKE_BONUS * overlap
            if self.personality == Personality.CLEANSER:
                prob = min(prob * (1.5 + 0.5 * overlap), 1.0)
            elif self.personality == Personality.HIDER:
                prob = max(prob * (1.0 - 0.7 * overlap), 0.05)
            return rng.random() < prob
        return False

    # ── 接收探测信息 ──────────────────────────────────────────

    def receive_detection(self, other_id: int, other_tech: float,
                          signal: float, overlap_ratio: float = 0.0) -> None:
        """
        收到关于 other_id 的探测信息，更新猜疑度。
        """
        sus = physics.suspicion_level(self.tech, other_tech, signal)
        sus = float(np.clip(sus + config.OVERLAP_SUSPICION_GAIN * overlap_ratio,
                            0.0, 1.0))
        if other_id not in self.known_civs:
            self.known_civs[other_id] = {"last_known_tech": other_tech,
                                         "suspicion": sus,
                                         "overlap_ratio": overlap_ratio}
        else:
            # 更新：取最大猜疑度（猜疑链不可逆）
            old = self.known_civs[other_id]["suspicion"]
            self.known_civs[other_id]["suspicion"] = max(old, sus)
            self.known_civs[other_id]["last_known_tech"] = other_tech
            old_overlap = self.known_civs[other_id].get("overlap_ratio", 0.0)
            self.known_civs[other_id]["overlap_ratio"] = max(old_overlap, overlap_ratio)

    # ── 被摧毁 ────────────────────────────────────────────────

    def destroy(self, reason: str = "光粒") -> str:
        self.state = CivState.DESTROYED
        self.strikes_received += 1
        return f"文明{self.civ_id} 被{reason}摧毁"

    def dimensionize(self) -> str:
        self.state = CivState.DIMENSIONIZED
        return f"文明{self.civ_id} 被二向箔二维化（永久封印）"

    def __repr__(self) -> str:
        return (f"Civ(id={self.civ_id}, 性格={self.personality.value}, "
                f"状态={self.state.name}, 技术={self.tech:.1f}, "
                f"暴露={self.exposure:.2f})")


# ── 辅助函数 ──────────────────────────────────────────────────

def _sample_personality(rng: np.random.Generator) -> Personality:
    """根据 config 中的比例随机采样文明性格"""
    dist = config.PERSONALITY_DISTRIBUTION
    names = list(dist.keys())
    probs = list(dist.values())
    chosen = rng.choice(names, p=probs)
    return Personality(chosen)


def _fmt_pos(pos: np.ndarray) -> str:
    return f"({pos[0]:.0f}, {pos[1]:.0f}, {pos[2]:.0f})"
