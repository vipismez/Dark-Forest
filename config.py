# config.py — 全局可调参数
# 修改此文件即可切换宇宙形态，无需改动核心逻辑

# ── 宇宙基础参数 ──────────────────────────────────────────────
UNIVERSE_SIZE   = 1000      # 宇宙边长（光年）
TIME_STEPS      = 500       # 最大模拟步数（每步 = 1 模拟年）
LIGHT_SPEED     = 1.0       # 光速（光年/步），保持 1 以简化延迟计算

# ── 文明生成 ──────────────────────────────────────────────────
N_CIVILIZATIONS         = 30        # 初始文明数量（包含休眠期）
BIRTH_RATE              = 0.05      # 每步新文明诞生概率（泊松参数λ/步）
RESOURCE_HOTSPOT_COUNT  = 6         # 资源富集热点数量
RESOURCE_HOTSPOT_SIGMA  = 150.0     # 热点高斯分布标准差（光年）

# ── 技术成长 ──────────────────────────────────────────────────
TECH_INIT_MU        = 2.0   # 初始技术值对数正态均值
TECH_INIT_SIGMA     = 0.6   # 初始技术值对数正态标准差
TECH_GROWTH_RATE    = 0.02  # 每步正常增长率（相对值）
TECH_JUMP_PROB      = 0.03  # 每步发生技术跳跃的概率
TECH_JUMP_MAGNITUDE = 0.5   # 技术跳跃幅度（相对值，在此基础上乘以当前技术值）

# 技术阈值
TECH_EXPAND_THRESHOLD       = 8.0   # 达到此值开始对外扩张
TECH_BROADCAST_THRESHOLD    = 5.0   # 达到此值才能主动广播
TECH_STRIKE_THRESHOLD       = 12.0  # 达到此值才能发动打击

# ── 文明活动与暴露 ────────────────────────────────────────────
ACTIVITY_RADIUS_COEF    = 0.35  # 技术允许的活动半径上限 = ACTIVITY_RADIUS_COEF × T（平衡值）
ACTIVITY_EXPANSION_SPEED= 0.15  # 活动前沿最大扩张速度（光年/步），不得超过光速（平衡值）
ACTIVITY_EXPANSION_EXPOSURE_GAIN = 0.05  # 扩张时增加的暴露度系数（方案C）
EXPOSURE_DECAY          = 0.98  # 每步暴露度自然衰减系数
BROADCAST_EXPOSURE_GAIN = 5.0   # 主动广播带来的暴露度增量
INDUSTRY_EXPOSURE_COEF  = 0.001 # 工业活动暴露系数（与活动面积相乘）

# ── 文明性格分布（三者之和应为 1.0）──────────────────────────
# HIDER：隐藏者，EXPLORER：探索者，CLEANSER：清理者
PERSONALITY_DISTRIBUTION = {
    "HIDER":    0.40,
    "EXPLORER": 0.35,
    "CLEANSER": 0.25,
}

# 各性格的广播倾向系数（0~1，越高越爱广播）
BROADCAST_TENDENCY = {
    "HIDER":    0.05,
    "EXPLORER": 0.40,
    "CLEANSER": 0.15,
}

# 各性格的打击决策阈值倍数（越小越容易发动打击）
STRIKE_DECISION_COEF = {
    "HIDER":    9999.0,  # 隐藏者几乎不主动打击
    "EXPLORER": 2.0,
    "CLEANSER": 0.5,
}

# ── 猜疑链参数 ────────────────────────────────────────────────
SUSPICION_BASE          = 0.3   # 基础猜疑度（发现陌生文明时的初始猜疑值）
SUSPICION_TECH_COEF     = 0.1   # 技术差距越大，猜疑度增量系数
STRIKE_PROBABILITY_BASE = 0.6   # 猜疑度满足阈值后，实际发动打击的基础概率
OVERLAP_SUSPICION_GAIN  = 0.45  # 活动范围重叠引发的额外猜疑增量系数
OVERLAP_STRIKE_BONUS    = 0.35  # 活动范围重叠时，开火概率增益系数
OVERLAP_BORDER_INCIDENT_PROB = 0.25  # 重叠导致边境摩擦事件的基础概率
# 边境战争触发与消耗战参数
BORDER_WAR_COOLDOWN     = 6     # 同一对文明的边境战争最短冷却步数（防止每步重复结算）
WAR_SHRINK_BASE         = 0.08  # 消耗战：活动范围收缩的基础比例
WAR_SHRINK_OVERLAP_COEF = 0.22  # 消耗战：重叠率越高，额外收缩比例越大
MIN_ACTIVITY_RADIUS     = 0.5   # 任何战争后活动范围的绝对最小值（光年）
WAR_ACTIVITY_FREEZE_STEPS = 10  # 战争后活动范围扩张被冻结的步数
WAR_CAP_RECOVERY_RATE     = 0.015  # 冻结结束后，活动范围上限每步恢复的比例
BORDER_WAR_HIGHLIGHT_STEPS = 18  # 可视化中高亮边境战争的持续步数

# 灭亡判定参数（大概率单方灭亡，胜者付出代价）
WAR_ANNIHILATION_PROB_BASE   = 0.72  # 触发"单方灭亡"结算的基础概率
WAR_ANNIHILATION_OVERLAP_BONUS = 0.20  # 重叠率越深，灭亡概率额外增加量
# 胜者代价：活动范围强制收缩
WINNER_ACTIVITY_SHRINK_MIN   = 0.50  # 胜者活动范围至少收缩的比例（下限）
WINNER_ACTIVITY_SHRINK_MAX   = 0.75  # 胜者活动范围最多收缩的比例（上限）
# 胜者代价：科技增速阶段性惩罚
WINNER_TECH_GROWTH_FACTOR_MIN = 0.35  # 胜者战后科技增速倍数的下限
WINNER_TECH_GROWTH_FACTOR_MAX = 0.65  # 胜者战后科技增速倍数的上限
WINNER_TECH_PENALTY_STEPS     = 35   # 科技增速惩罚持续的步数

# ── 武器系统 ──────────────────────────────────────────────────
# 光粒（点目标打击）
PHOTON_SPEED            = 1.0   # 光粒速度（光年/步），与光速相同
PHOTON_STRIKE_ENABLED   = True

# 二向箔（区域降维）
DARK_FOIL_ENABLED       = True
DARK_FOIL_SPEED         = 0.3   # 二向箔扩散速度（光年/步）
DARK_FOIL_MAX_RADIUS    = 80.0  # 二向箔最大扩散半径（光年），之后停止扩散

# ── 可视化参数 ────────────────────────────────────────────────
VIZ_INTERVAL_MS     = 100   # 动画帧间隔（毫秒）
VIZ_POINT_SIZE      = 30    # 散点基础大小
VIZ_SHOW_ACTIVITY   = True  # 是否显示活动球（透明圆圈）
VIZ_SHOW_STRIKE     = True  # 是否显示打击轨迹
VIZ_MAX_LOG_LINES   = 12    # 事件日志最大显示行数

# 文明状态颜色映射
STATE_COLORS = {
    "DORMANT":       "#888888",   # 灰色：孕育中
    "EMERGING":      "#00BFFF",   # 天蓝：刚诞生
    "EXPANDING":     "#00FF88",   # 绿色：扩张期
    "BROADCASTING":  "#FFD700",   # 金色：广播暴露
    "HIDING":        "#4169E1",   # 蓝色：隐藏中
    "DESTROYED":     "#FF4500",   # 红色：被光粒摧毁
    "DIMENSIONIZED": "#9400D3",   # 紫色：被二向箔二维化
}

# ── 预设场景 ──────────────────────────────────────────────────
PRESETS = {
    "quiet": {
        # 寂静深海：文明极少暴露，极少打击
        "BROADCAST_TENDENCY":       {"HIDER": 0.01, "EXPLORER": 0.05, "CLEANSER": 0.03},
        "PERSONALITY_DISTRIBUTION": {"HIDER": 0.70, "EXPLORER": 0.20, "CLEANSER": 0.10},
        "TECH_JUMP_PROB":           0.01,
        "DARK_FOIL_ENABLED":        False,
        "STRIKE_PROBABILITY_BASE":  0.2,
        "N_CIVILIZATIONS":          25,
    },
    "broadcast_war": {
        # 全面广播战：文明频繁暴露，打击连锁触发
        "BROADCAST_TENDENCY":       {"HIDER": 0.30, "EXPLORER": 0.90, "CLEANSER": 0.60},
        "PERSONALITY_DISTRIBUTION": {"HIDER": 0.10, "EXPLORER": 0.40, "CLEANSER": 0.50},
        "TECH_JUMP_PROB":           0.08,
        "DARK_FOIL_ENABLED":        True,
        "STRIKE_PROBABILITY_BASE":  0.9,
        "N_CIVILIZATIONS":          40,
        "TECH_STRIKE_THRESHOLD":    8.0,
    },
    "balanced": {
        # 平衡态：默认参数，不覆盖任何值
    },
}
