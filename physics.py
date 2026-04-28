# physics.py — 物理规则（纯函数，无副作用）
# 处理三维空间中的距离、光速延迟、信号强度等计算

import numpy as np
import config


def distance_3d(pos_a: np.ndarray, pos_b: np.ndarray) -> float:
    """计算三维空间中两点之间的欧氏距离（光年）"""
    return float(np.linalg.norm(pos_a - pos_b))


def light_travel_steps(dist: float) -> int:
    """根据距离计算光速传播所需模拟步数（向上取整，最少 1 步）"""
    steps = int(np.ceil(dist / config.LIGHT_SPEED))
    return max(steps, 1)


def photon_travel_steps(dist: float) -> int:
    """光粒飞行所需步数（光粒速度 = PHOTON_SPEED）"""
    steps = int(np.ceil(dist / config.PHOTON_SPEED))
    return max(steps, 1)


def foil_travel_steps(dist: float) -> int:
    """二向箔飞行到目标所需步数（速度可低于光速）"""
    steps = int(np.ceil(dist / config.DARK_FOIL_SPEED))
    return max(steps, 1)


def signal_strength(dist: float, broadcast_power: float) -> float:
    """
    计算距离 dist 处接收到的信号强度（平方反比律）。
    broadcast_power：发射功率（与暴露度挂钩）
    返回值越大越容易被探测到。
    """
    if dist < 1e-6:
        return broadcast_power
    return broadcast_power / (dist ** 2)


def detection_probability(signal: float, tech_level: float) -> float:
    """
    接收方根据信号强度和自身技术水平判断探测成功概率。
    使用 sigmoid 函数归一化到 (0, 1)。
    """
    # 技术水平越高，探测灵敏度越高
    sensitivity = tech_level * 0.01
    x = signal * sensitivity
    prob = 1.0 / (1.0 + np.exp(-x + 3.0))   # 偏移 3 使低信号概率接近 0
    return float(np.clip(prob, 0.0, 1.0))


def activity_radius(tech_level: float) -> float:
    """根据技术水平计算文明活动半径上限（光年）"""
    return config.ACTIVITY_RADIUS_COEF * tech_level


def expand_activity_radius(current_radius: float, tech_level: float) -> float:
    """
    在技术上限约束下推进活动前沿。
    每步最多扩张 ACTIVITY_EXPANSION_SPEED，且绝不超过光速。
    """
    target_radius = activity_radius(tech_level)
    max_delta = min(config.ACTIVITY_EXPANSION_SPEED, config.LIGHT_SPEED)
    if current_radius >= target_radius:
        return target_radius
    return min(target_radius, current_radius + max_delta)


def overlap_ratio(distance: float, radius_a: float, radius_b: float) -> float:
    """
    计算两个文明活动范围的重叠率，范围 [0, 1]。
    定义：overlap = (r_a + r_b - d) / (r_a + r_b)
    当 d >= r_a + r_b 时为 0，深度重叠时趋近 1。
    """
    total_radius = radius_a + radius_b
    if total_radius <= 1e-9:
        return 0.0
    value = (total_radius - distance) / total_radius
    return float(np.clip(value, 0.0, 1.0))


def exposure_from_activity(radius: float, broadcast_intensity: float) -> float:
    """
    计算文明工业/活动导致的背景暴露度。
    = 工业系数 × 活动球表面积 × 广播强度
    """
    surface_area = 4.0 * np.pi * (radius ** 2)
    return config.INDUSTRY_EXPOSURE_COEF * surface_area * broadcast_intensity


def suspicion_level(tech_self: float, tech_other: float,
                    exposure_other: float) -> float:
    """
    猜疑链：自身文明对发现的陌生文明产生的猜疑度 [0, 1]。
    技术差距越大（对方更强）、暴露度越高，猜疑度越高。
    """
    tech_gap = max(tech_other - tech_self, 0.0)  # 只关心对方比自己强的情况
    sus = (config.SUSPICION_BASE
           + config.SUSPICION_TECH_COEF * tech_gap
           + 0.01 * exposure_other)
    return float(np.clip(sus, 0.0, 1.0))


def foil_covers_point(foil_center: np.ndarray, foil_radius: float,
                      point: np.ndarray) -> bool:
    """判断二向箔扩散球是否已覆盖某坐标点"""
    return distance_3d(foil_center, point) <= foil_radius


def random_position_in_universe(rng: np.random.Generator) -> np.ndarray:
    """在宇宙立方体内均匀随机生成一个三维坐标"""
    return rng.uniform(0.0, config.UNIVERSE_SIZE, size=3)


def random_position_near_hotspot(rng: np.random.Generator,
                                 hotspot: np.ndarray,
                                 sigma: float) -> np.ndarray:
    """在资源热点附近（高斯分布）生成坐标，并裁剪到宇宙边界内"""
    pos = rng.normal(loc=hotspot, scale=sigma)
    pos = np.clip(pos, 0.0, config.UNIVERSE_SIZE)
    return pos
