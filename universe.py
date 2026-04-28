# universe.py — 宇宙容器：资源场、时间步进与主模拟逻辑

import numpy as np
from typing import Optional

import config
import physics
from civilization import Civilization, CivState, Personality
from events import (EventQueue, Event,
                    EVT_BROADCAST, EVT_DETECTION, EVT_PHOTON_HIT,
                    EVT_FOIL_ARRIVE, EVT_COLONY,
                    make_broadcast_event, make_detection_event,
                    make_colony_event)
from weapons import WeaponSystem


class Universe:
    """
    宇宙容器，驱动整个模拟：
    - 维护文明列表
    - 生成资源热点并在热点附近孕育新文明
    - 每步推进：文明内部更新 → 事件处理 → 文明间互动 → 武器扩散
    """

    def __init__(self, rng_seed: Optional[int] = None):
        self.rng = np.random.default_rng(rng_seed)
        self.current_step: int = 0
        self.event_log: list[str] = []          # 全局文字日志
        self.recent_log: list[str] = []         # 最近 N 条（供实时显示）

        # 事件队列与武器系统
        self.event_queue = EventQueue()
        self.weapons = WeaponSystem(self.event_queue)

        # 文明列表（含已销毁）
        self.civilizations: list[Civilization] = []

        # 资源热点坐标（三维）
        self.hotspots: np.ndarray = self._generate_hotspots()

        # 打击轨迹列表（供可视化）：每条 = {"from": pos, "to": pos, "type": str, "step": int}
        self.strike_trails: list[dict] = []
        self.border_war_memory: dict[tuple[int, int], int] = {}
        self.recent_border_wars: list[dict] = []

        # 初始孕育文明
        self._seed_civilizations()

    # ── 初始化 ────────────────────────────────────────────────

    def _generate_hotspots(self) -> np.ndarray:
        """在宇宙内随机生成资源富集热点"""
        return self.rng.uniform(
            50.0, config.UNIVERSE_SIZE - 50.0,
            size=(config.RESOURCE_HOTSPOT_COUNT, 3)
        )

    def _seed_civilizations(self) -> None:
        """初始孕育指定数量的文明（分散在各热点附近）"""
        for i in range(config.N_CIVILIZATIONS):
            hotspot = self.hotspots[i % len(self.hotspots)]
            pos = physics.random_position_near_hotspot(
                self.rng, hotspot, config.RESOURCE_HOTSPOT_SIGMA)
            # 随机错开诞生步（0~20），模拟不同时期的孕育
            offset = int(self.rng.integers(0, 20))
            civ = Civilization(pos, self.rng, birth_step=offset)
            civ.dormant_end_step = offset + int(self.rng.integers(5, 20))
            self.civilizations.append(civ)

    # ── 访问接口 ──────────────────────────────────────────────

    @property
    def alive_civs(self) -> list[Civilization]:
        return [c for c in self.civilizations if c.is_alive]

    @property
    def active_civs(self) -> list[Civilization]:
        return [c for c in self.civilizations if c.is_active]

    def get_civ(self, civ_id: int) -> Optional[Civilization]:
        for c in self.civilizations:
            if c.civ_id == civ_id:
                return c
        return None

    # ── 主步进 ────────────────────────────────────────────────

    def step(self) -> bool:
        """
        推进一个模拟步。
        返回 True 表示模拟继续，False 表示应结束。
        """
        self.current_step += 1
        step_log: list[str] = []

        # 1. 所有文明内部更新（技术成长、状态机、暴露度）
        for civ in self.civilizations:
            msgs = civ.step(self.current_step, self.rng)
            step_log.extend(msgs)

        # 2. 处理本步到期的事件
        due_events = self.event_queue.pop_until(self.current_step)
        for evt in due_events:
            msgs = self._handle_event(evt)
            step_log.extend(msgs)

        # 3. 文明间互动（广播探测、触发打击）
        msgs = self._run_interactions()
        step_log.extend(msgs)

        # 4. 武器系统步进（二向箔扩散 + 覆盖检测）
        self.weapons.step(self.current_step)
        msgs = self._check_foil_victims()
        step_log.extend(msgs)

        # 5. 泊松过程生成新文明
        if self.rng.random() < config.BIRTH_RATE:
            msgs = self._spawn_new_civilization()
            step_log.extend(msgs)

        # 6. 收集日志
        self._append_log(step_log)

        alive = len(self.alive_civs)
        return alive > 0 and self.current_step < config.TIME_STEPS

    # ── 事件处理 ──────────────────────────────────────────────

    def _handle_event(self, evt: Event) -> list[str]:
        log: list[str] = []

        if evt.event_type == EVT_BROADCAST:
            # 广播信号向外扩散触发探测（在互动阶段处理，此处仅记录）
            log.append(f"步{self.current_step}: {evt.describe()}")

        elif evt.event_type == EVT_DETECTION:
            detector = self.get_civ(evt.source_id)
            detected = self.get_civ(evt.target_id)
            if detector and detected and detector.is_alive and detected.is_alive:
                sig = evt.payload.get("signal", 0.0) if evt.payload else 0.0
                detector.receive_detection(detected.civ_id, detected.tech, sig)
                log.append(f"步{self.current_step}: 文明{detector.civ_id} 探测到文明{detected.civ_id}"
                            f"（信号强度 {sig:.3f}，猜疑度 "
                            f"{detector.known_civs[detected.civ_id]['suspicion']:.2f}）")
                # 决策：是否打击
                msgs = self._consider_strike(detector, detected)
                log.extend(msgs)

        elif evt.event_type == EVT_PHOTON_HIT:
            target = self.get_civ(evt.target_id)
            if target and target.is_alive:
                msg = target.destroy("光粒")
                log.append(f"步{self.current_step}: {msg}（攻击方：文明{evt.source_id}）")
                attacker = self.get_civ(evt.source_id)
                if attacker:
                    attacker.strikes_launched += 1

        elif evt.event_type == EVT_FOIL_ARRIVE:
            foil = self.weapons.on_foil_arrive(
                evt.source_id, evt.target_id,
                evt.position, self.current_step
            )
            log.append(f"步{self.current_step}: 二向箔在 {evt.position.round(0)} 展开！"
                       f"攻击方：文明{evt.source_id}")
            # 立即检查当前在扩散中心附近的文明
            msgs = self._check_foil_victims()
            log.extend(msgs)

        elif evt.event_type == EVT_COLONY:
            civ = self.get_civ(evt.source_id)
            if civ and civ.is_alive:
                # 殖民完成会提高工业/技术上限，但活动前沿仍只能按光速约束逐步扩张
                civ.tech *= 1.03
                log.append(f"步{self.current_step}: 文明{civ.civ_id} 完成殖民扩张，"
                            f"活动上限提高，当前活动半径仍受光速限制（现为 {civ.activity_radius:.1f} 光年）")

        return log

    # ── 文明间互动 ────────────────────────────────────────────

    def _run_interactions(self) -> list[str]:
        """
        向量化计算所有活跃文明对之间的距离与信号，
        产生探测事件（考虑光速延迟）。
        """
        log: list[str] = []
        active = self.active_civs
        if len(active) < 2:
            return log

        # 构建坐标矩阵
        positions = np.array([c.position for c in active])  # (N, 3)
        n = len(active)

        for i in range(n):
            civ_a = active[i]
            for j in range(i + 1, n):
                civ_b = active[j]
                dist = physics.distance_3d(civ_a.position, civ_b.position)

                # a 探测 b
                sig_ab = physics.signal_strength(dist, civ_b.broadcast_power)
                prob_ab = physics.detection_probability(sig_ab, civ_a.tech)
                if self.rng.random() < prob_ab:
                    delay = physics.light_travel_steps(dist)
                    evt = make_detection_event(
                        self.current_step + delay,
                        civ_a.civ_id, civ_b.civ_id,
                        civ_b.position, sig_ab)
                    self.event_queue.push(evt)

                # b 探测 a
                sig_ba = physics.signal_strength(dist, civ_a.broadcast_power)
                prob_ba = physics.detection_probability(sig_ba, civ_b.tech)
                if self.rng.random() < prob_ba:
                    delay = physics.light_travel_steps(dist)
                    evt = make_detection_event(
                        self.current_step + delay,
                        civ_b.civ_id, civ_a.civ_id,
                        civ_a.position, sig_ba)
                    self.event_queue.push(evt)

                # 活动范围重叠：边境接触会迅速抬升猜疑并显著提高开战概率
                overlap = physics.overlap_ratio(dist, civ_a.activity_radius, civ_b.activity_radius)
                if overlap > 0.0:
                    log.extend(self._apply_overlap_war(civ_a, civ_b, overlap))
                    civ_a.receive_detection(
                        civ_b.civ_id, civ_b.tech,
                        max(sig_ab, civ_b.exposure), overlap_ratio=overlap)
                    civ_b.receive_detection(
                        civ_a.civ_id, civ_a.tech,
                        max(sig_ba, civ_a.exposure), overlap_ratio=overlap)

                    if self.rng.random() < config.OVERLAP_BORDER_INCIDENT_PROB * overlap:
                        log.append(
                            f"步{self.current_step}: 文明{civ_a.civ_id} 与文明{civ_b.civ_id}"
                            f" 活动范围重叠（重叠率 {overlap:.2f}），边境摩擦升级")

                    log.extend(self._consider_strike(civ_a, civ_b, overlap_ratio=overlap))
                    log.extend(self._consider_strike(civ_b, civ_a, overlap_ratio=overlap))

                # 殖民扩张事件（探索者高概率）
                if (civ_a.state == CivState.EXPANDING
                        and civ_a.personality == Personality.EXPLORER
                        and self.rng.random() < 0.01):
                    delay = int(dist / (civ_a.tech * 0.1)) + 1
                    evt = make_colony_event(
                        self.current_step + delay, civ_a.civ_id, civ_b.position)
                    self.event_queue.push(evt)

        # 隐藏者被包围检测：若隐藏者活动范围被其他文明完全包围，则消灭隐藏者
        for hider in [c for c in active if c.personality == Personality.HIDER and c.is_alive]:
            for other in active:
                if other.civ_id == hider.civ_id:
                    continue
                dist = physics.distance_3d(hider.position, other.position)
                # 隐藏者被完全包围：hider的半径 + hider到other中心的距离 < other的半径
                if hider.activity_radius + dist < other.activity_radius:
                    msg = hider.destroy("被包围")
                    log.append(f"步{self.current_step}: {msg}（被文明{other.civ_id}的活动范围完全包围）")
                    break

        return log

    def _apply_overlap_war(self, civ_a: Civilization,
                           civ_b: Civilization,
                           overlap_ratio: float) -> list[str]:
        """活动范围重叠会触发边境战争：大概率单方灭亡，胜者也会付出重创代价。"""
        key = tuple(sorted((civ_a.civ_id, civ_b.civ_id)))
        last_step = self.border_war_memory.get(key)
        if (last_step is not None
                and self.current_step - last_step < config.BORDER_WAR_COOLDOWN):
            return []

        self.border_war_memory[key] = self.current_step
        self.recent_border_wars.append({
            "pair": key,
            "step": self.current_step,
            "overlap_ratio": overlap_ratio,
        })
        self.recent_border_wars = [
            item for item in self.recent_border_wars
            if self.current_step - item["step"] <= config.BORDER_WAR_HIGHLIGHT_STEPS
        ]
        log = [
            f"步{self.current_step}: 文明{civ_a.civ_id} 与文明{civ_b.civ_id} 因活动范围重叠爆发边境战争"
            f"（重叠率 {overlap_ratio:.2f}）"
        ]

        annihilation_prob = min(
            config.WAR_ANNIHILATION_PROB_BASE
            + config.WAR_ANNIHILATION_OVERLAP_BONUS * overlap_ratio,
            0.97,
        )

        if self.rng.random() < annihilation_prob:
            tech_bias_exp = 1.35
            score_a = max(civ_a.tech, 1e-6) ** tech_bias_exp
            score_b = max(civ_b.tech, 1e-6) ** tech_bias_exp
            if civ_a.personality == Personality.CLEANSER:
                score_a *= 1.08
            if civ_b.personality == Personality.CLEANSER:
                score_b *= 1.08

            win_prob_a = score_a / (score_a + score_b)
            winner, loser = (civ_a, civ_b) if self.rng.random() < win_prob_a else (civ_b, civ_a)
            loser_msg = loser.destroy("边境战争")
            win_radius, growth_factor, penalty_steps = winner.apply_war_victory_penalty(
                overlap_ratio, self.rng)
            log.append(
                f"步{self.current_step}: 战争结果：文明{winner.civ_id} 胜出，{loser_msg}"
            )
            log.append(
                f"步{self.current_step}: 科技胜率判定：文明{civ_a.civ_id}胜率 {win_prob_a:.2f}，"
                f"文明{civ_b.civ_id}胜率 {1.0 - win_prob_a:.2f}"
            )
            log.append(
                f"步{self.current_step}: 胜者文明{winner.civ_id} 付出代价，活动范围收缩至 {win_radius:.1f} 光年，"
                f"科技增速降为 {growth_factor:.2f} 倍（持续 {penalty_steps} 步）"
            )
            return log

        # 少数情况下进入消耗战：双方范围都被压缩
        shrink_ratio = min(
            config.WAR_SHRINK_BASE + config.WAR_SHRINK_OVERLAP_COEF * overlap_ratio,
            0.75,
        )
        radius_a = civ_a.shrink_activity_radius(shrink_ratio)
        radius_b = civ_b.shrink_activity_radius(shrink_ratio)
        log.append(
            f"步{self.current_step}: 战争进入消耗战，活动范围被压缩，文明{civ_a.civ_id} → {radius_a:.1f} 光年，"
            f"文明{civ_b.civ_id} → {radius_b:.1f} 光年"
        )
        return log

    def active_border_war_ids(self) -> set[int]:
        """返回仍处于高亮窗口内的边境战争文明 ID 集合。"""
        ids: set[int] = set()
        for item in self.recent_border_wars:
            if self.current_step - item["step"] <= config.BORDER_WAR_HIGHLIGHT_STEPS:
                ids.update(item["pair"])
        return ids

    def _consider_strike(self, attacker: Civilization,
                         target: Civilization,
                         overlap_ratio: float = 0.0) -> list[str]:
        """文明 attacker 决策是否对 target 发动打击"""
        log: list[str] = []
        if not attacker.is_alive or not target.is_alive:
            return log

        # 优先选择二向箔（若启用），否则光粒
        foil_prob = min(0.3 + 0.4 * overlap_ratio, 0.85)
        use_foil = (config.DARK_FOIL_ENABLED
                    and attacker.tech >= config.TECH_STRIKE_THRESHOLD * 1.5
                    and self.rng.random() < foil_prob)

        if attacker.should_strike(target.civ_id, self.rng, overlap_ratio=overlap_ratio):
            attacker.strike_targets.add(target.civ_id)
            if use_foil:
                msg = self.weapons.launch_foil(
                    self.current_step, attacker.civ_id, target.civ_id,
                    target.position, attacker.position)
            else:
                msg = self.weapons.launch_photon(
                    self.current_step, attacker.civ_id, target.civ_id,
                    target.position, attacker.position)
            if msg:
                log.append(msg)
                # 记录打击轨迹（供可视化）
                weapon_type = "二向箔" if use_foil else "光粒"
                self.strike_trails.append({
                    "from":  attacker.position.copy(),
                    "to":    target.position.copy(),
                    "type":  weapon_type,
                    "step":  self.current_step,
                })
        return log

    # ── 二向箔受害者检测 ──────────────────────────────────────

    def _check_foil_victims(self) -> list[str]:
        """检查所有存活文明是否在任何二向箔覆盖范围内"""
        log: list[str] = []
        for civ in self.alive_civs:
            if self.weapons.check_foil_coverage(civ.position):
                msg = civ.dimensionize()
                log.append(f"步{self.current_step}: {msg}")
        return log

    # ── 新文明诞生 ────────────────────────────────────────────

    def _spawn_new_civilization(self) -> list[str]:
        """泊松过程：在热点附近随机孕育一个新文明"""
        hotspot = self.hotspots[self.rng.integers(len(self.hotspots))]
        pos = physics.random_position_near_hotspot(
            self.rng, hotspot, config.RESOURCE_HOTSPOT_SIGMA)
        # 检查该位置是否已被二向箔覆盖
        if self.weapons.check_foil_coverage(pos):
            return ["新文明诞生位置被二向箔覆盖，直接二维化，文明夭折"]
        civ = Civilization(pos, self.rng, birth_step=self.current_step)
        self.civilizations.append(civ)
        return [f"步{self.current_step}: 新文明{civ.civ_id}（{civ.personality.value}）在热点附近孕育"]

    # ── 日志管理 ──────────────────────────────────────────────

    def _append_log(self, msgs: list[str]) -> None:
        self.event_log.extend(msgs)
        self.recent_log.extend(msgs)
        # 保持 recent_log 不超过限制
        max_lines = config.VIZ_MAX_LOG_LINES * 3
        if len(self.recent_log) > max_lines:
            self.recent_log = self.recent_log[-max_lines:]

    # ── 统计信息 ──────────────────────────────────────────────

    def stats(self) -> dict:
        civs = self.civilizations
        alive = self.alive_civs
        by_state: dict[str, int] = {}
        for c in civs:
            k = c.state.name
            by_state[k] = by_state.get(k, 0) + 1
        by_personality: dict[str, int] = {}
        for c in alive:
            k = c.personality.value
            by_personality[k] = by_personality.get(k, 0) + 1
        return {
            "步数":       self.current_step,
            "总文明数":   len(civs),
            "存活数":     len(alive),
            "二向箔数":   len(self.weapons.all_foils()),
            "状态分布":   by_state,
            "性格分布":   by_personality,
        }
