# visualizer.py — 三维可视化：单 3D 视图 + 右侧状态面板
# 支持鼠标拖动旋转三维视角（动画帧保留当前视角不丢失）

# 后端必须在 pyplot 导入前设置
import matplotlib
matplotlib.use("TkAgg")  # 若报错可改 Qt5Agg

import numpy as np
import matplotlib.pyplot as plt
import matplotlib.font_manager as _fm
import matplotlib.patches as mpatches
import matplotlib.animation as animation
from mpl_toolkits.mplot3d import Axes3D   # noqa: F401
from mpl_toolkits.mplot3d import proj3d
import threading
import time
from typing import TYPE_CHECKING

import config
from civilization import CivState

if TYPE_CHECKING:
    from universe import Universe

# ── 中文字体 ─────────────────────────────────────────────────
_CJK = ["Microsoft YaHei", "SimHei", "SimSun", "STSong",
        "WenQuanYi Micro Hei", "Noto Sans CJK SC"]
_names = {f.name for f in _fm.fontManager.ttflist}
_cjk   = next((f for f in _CJK if f in _names), None)
if _cjk:
    plt.rcParams["font.family"]      = "sans-serif"
    plt.rcParams["font.sans-serif"]  = [_cjk, "DejaVu Sans"]
    plt.rcParams["font.monospace"]   = [_cjk, "Courier New", "DejaVu Sans Mono"]
    plt.rcParams["axes.unicode_minus"] = False


def _state_color(state):
    return config.STATE_COLORS.get(state.name, "#FFFFFF")


def _legend_patches():
    return [mpatches.Patch(color=v, label=k) for k, v in config.STATE_COLORS.items()]


def _draw_orbital_shell(ax, center, radius, color, alpha, linewidth,
            linestyle="-"):
    """用 XY / XZ / YZ 三个正交圆近似活动球壳，避免单平面圆造成误判。"""
    theta = np.linspace(0, 2 * np.pi, 48)
    cx, cy, cz = center

    # XY 大圆
    ax.plot(cx + radius * np.cos(theta),
        cy + radius * np.sin(theta),
        np.full(theta.shape, cz),
        color=color, alpha=alpha, linewidth=linewidth, linestyle=linestyle)
    # XZ 大圆
    ax.plot(cx + radius * np.cos(theta),
        np.full(theta.shape, cy),
        cz + radius * np.sin(theta),
        color=color, alpha=alpha, linewidth=linewidth, linestyle=linestyle)
    # YZ 大圆
    ax.plot(np.full(theta.shape, cx),
        cy + radius * np.cos(theta),
        cz + radius * np.sin(theta),
        color=color, alpha=alpha, linewidth=linewidth, linestyle=linestyle)


class Visualizer:
    """单 3D 视图 + 右侧中文状态面板。鼠标拖动旋转，空格键暂停。"""

    def __init__(self, universe):
        self.universe = universe
        self._paused  = False
        self._anim    = None
        self._azim    = -60.0
        self._elev    = 25.0
        self._lock    = threading.RLock()
        self._running = False
        self._simulation_thread = None
        self._setup_figure()

    # ── 布局 ─────────────────────────────────────────────────

    def _setup_figure(self):
        dark = "#0a0a1a"
        self.fig = plt.figure(figsize=(15, 8), facecolor=dark)
        try:
            self.fig.canvas.manager.set_window_title("黑暗森林法则 — 三维文明演化模拟器")
        except Exception:
            pass
        gs = self.fig.add_gridspec(
            1, 2, left=0.02, right=0.98, top=0.96, bottom=0.04,
            wspace=0.04, width_ratios=[3, 1])
        self.ax3d    = self.fig.add_subplot(gs[0, 0], projection="3d")
        self.ax_info = self.fig.add_subplot(gs[0, 1])
        self.ax_compass = self.fig.add_axes([0.055, 0.07, 0.12, 0.16], facecolor="none")
        self._style_3d(self.ax3d)
        self.ax_info.set_facecolor(dark)
        self.ax_info.axis("off")
        self.ax_compass.set_xlim(0, 1)
        self.ax_compass.set_ylim(0, 1)
        self.ax_compass.axis("off")
        self.fig.patch.set_facecolor(dark)
        self.fig.canvas.mpl_connect("key_press_event", self._on_key)
        self.fig.canvas.mpl_connect("close_event", self._on_close)

    def _style_3d(self, ax):
        ax.set_facecolor("#0d0d26")
        ax.tick_params(colors="#666699", labelsize=5)
        for pane in (ax.xaxis.pane, ax.yaxis.pane, ax.zaxis.pane):
            pane.fill = False
            pane.set_edgecolor("#1a1a3a")

    def _on_key(self, event):
        if event.key == " ":
            self._paused = not self._paused

    def _on_close(self, _event):
        self._running = False

    def _simulation_loop(self):
        """后台推进模拟，避免阻塞 Tk 主线程的窗口交互。"""
        step_interval = max(config.VIZ_INTERVAL_MS / 1000.0, 0.03)
        while self._running:
            if self._paused:
                time.sleep(0.03)
                continue

            with self._lock:
                keep = self.universe.step()

            if not keep:
                self._running = False
                break
            time.sleep(step_interval)

    # ── 渲染 ─────────────────────────────────────────────────

    def _render_frame(self, _frame=None):
        with self._lock:
            uni  = self.universe
            civs = list(uni.civilizations)
            alive_count = len(uni.alive_civs)
            hotspots = uni.hotspots.copy()
            strike_trails = list(uni.strike_trails)
            foils = list(uni.weapons.all_foils())
            stats = uni.stats()
            recent_log = list(uni.recent_log)
            recent_border_wars = list(uni.recent_border_wars)
            active_war_ids = set(uni.active_border_war_ids())

        war_affected = [
            civ for civ in civs
            if getattr(civ, "activity_freeze_steps", 0) > 0
            or getattr(civ, "activity_cap_factor", 1.0) < 0.999
        ]

        S = config.UNIVERSE_SIZE

        # 保存鼠标拖动后的视角
        try:
            self._azim = self.ax3d.azim
            self._elev = self.ax3d.elev
        except Exception:
            pass

        ax = self.ax3d
        ax.cla()
        self._style_3d(ax)
        ax.set_xlim(0, S); ax.set_ylim(0, S); ax.set_zlim(0, S)
        ax.set_title(
            f"黑暗森林宇宙  第 {stats['步数']} 步  |  存活文明: {alive_count}",
            color="#aaaadd", fontsize=12, pad=6)
        ax.view_init(elev=self._elev, azim=self._azim)

        # 文明散点
        if civs:
            pos    = np.array([c.position for c in civs])
            colors = [_state_color(c.state) for c in civs]
            sizes  = [max(config.VIZ_POINT_SIZE,
                          config.VIZ_POINT_SIZE * c.tech / 10) for c in civs]
            ax.scatter(pos[:, 0], pos[:, 1], pos[:, 2],
                       c=colors, s=sizes, alpha=0.92, depthshade=True, zorder=5)

            # 近期交战文明做高亮描边，便于直接定位冲突双方
            war_indices = [idx for idx, civ in enumerate(civs) if civ.civ_id in active_war_ids]
            if war_indices:
                phase = 0.55 + 0.45 * np.sin(stats["步数"] * 0.6)
                highlight_sizes = [sizes[idx] * (1.8 + 0.35 * phase) for idx in war_indices]
                ax.scatter(pos[war_indices, 0], pos[war_indices, 1], pos[war_indices, 2],
                           s=highlight_sizes,
                           facecolors="none",
                           edgecolors="#ff5c5c",
                           linewidths=1.8 + 0.6 * phase,
                           alpha=0.95,
                           zorder=7)

            # 活动球轮廓圆
            if config.VIZ_SHOW_ACTIVITY:
                for civ in civs:
                    if not civ.is_active:
                        continue
                    r = civ.activity_radius
                    if r < 2:
                        continue
                    _draw_orbital_shell(
                        ax=ax,
                        center=civ.position,
                        radius=r,
                        color=_state_color(civ.state),
                        alpha=0.10,
                        linewidth=0.55,
                    )

                # 战争影响中的文明额外显示橙红色虚线圈，直接提示“范围被压缩/冻结”
                for civ in war_affected:
                    if not civ.is_active:
                        continue
                    r = civ.activity_radius
                    if r < 2:
                        continue
                    cx, cy, cz = civ.position
                    freeze = getattr(civ, "activity_freeze_steps", 0)
                    cap_factor = getattr(civ, "activity_cap_factor", 1.0)
                    alpha = 0.55 if freeze > 0 else 0.35
                    width = 1.4 if freeze > 0 else 1.0
                    # 主高亮圈
                    _draw_orbital_shell(
                        ax=ax,
                        center=civ.position,
                        radius=r,
                        color="#ff8c42",
                        alpha=alpha,
                        linewidth=width,
                        linestyle="--",
                    )
                    # 外层脉冲圈，强调“仍处于战争影响中”
                    pulse = 1.04 + 0.03 * np.sin(stats["步数"] * 0.4)
                    _draw_orbital_shell(
                        ax=ax,
                        center=civ.position,
                        radius=r * pulse,
                        color="#ff5c5c",
                        alpha=0.18 if freeze > 0 else 0.10,
                        linewidth=0.9,
                    )
                    # 屏幕空间文字提示，避免完全依赖右侧面板
                    label = f"#{civ.civ_id} 冻结{freeze}" if freeze > 0 else f"#{civ.civ_id} 恢复{cap_factor:.2f}"
                    cx, cy, cz = civ.position
                    ax.text(cx, cy, cz,
                            label,
                            color="#ffd2a6",
                            fontsize=6,
                            alpha=0.9)

        # 打击轨迹（40步内渐隐）
        if config.VIZ_SHOW_STRIKE:
            for trail in strike_trails:
                age = stats["步数"] - trail["step"]
                if age > 40:
                    continue
                alpha = max(0.05, 1.0 - age / 40)
                col   = "#FF6030" if trail["type"] == "光粒" else "#CC44FF"
                p0, p1 = trail["from"], trail["to"]
                ax.plot([p0[0], p1[0]], [p0[1], p1[1]], [p0[2], p1[2]],
                        color=col, alpha=float(alpha), linewidth=1.0)

        # 二向箔球面 + 赤道轮廓
        for foil in foils:
            r = foil.radius
            if r < 1:
                continue
            u = np.linspace(0, 2 * np.pi, 24)
            v = np.linspace(0, np.pi, 16)
            fx = foil.center[0] + r * np.outer(np.cos(u), np.sin(v))
            fy = foil.center[1] + r * np.outer(np.sin(u), np.sin(v))
            fz = foil.center[2] + r * np.outer(np.ones(24), np.cos(v))
            ax.plot_surface(fx, fy, fz, color="#9400D3",
                            alpha=0.06, linewidth=0, antialiased=False)
            t = np.linspace(0, 2 * np.pi, 60)
            ax.plot(foil.center[0] + r * np.cos(t),
                    foil.center[1] + r * np.sin(t),
                    np.full(60, foil.center[2]),
                    color="#CC88FF", alpha=0.4, linewidth=0.9)

        # 资源热点
        ax.scatter(hotspots[:, 0], hotspots[:, 1], hotspots[:, 2],
                   marker="*", s=130, c="#FFD700", alpha=0.55, zorder=3)

        ax.legend(handles=_legend_patches(), loc="upper left", fontsize=8,
                  framealpha=0.25, facecolor="#0a0a1a", labelcolor="white",
                  ncol=1, borderpad=0.5, labelspacing=0.3)

        self._draw_axis_compass()
        self._draw_info_panel(stats, recent_log, recent_border_wars, war_affected)

    def _draw_axis_compass(self):
        """在屏幕左下角绘制独立的 XYZ 方向罗盘，不参与 3D 深度排序。"""
        ax = self.ax_compass
        ax.cla()
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        ax.axis("off")

        # 背景小面板，和主图脱离，保证始终可见
        panel = mpatches.FancyBboxPatch(
            (0.02, 0.02), 0.96, 0.96,
            boxstyle="round,pad=0.02,rounding_size=0.04",
            linewidth=0.8, edgecolor="#2c2c48",
            facecolor=(0.04, 0.04, 0.10, 0.70),
            transform=ax.transAxes)
        ax.add_patch(panel)

        center = np.array([0.42, 0.38])
        axis_len = config.UNIVERSE_SIZE * 0.18
        proj = self.ax3d.get_proj()
        ox, oy, _ = proj3d.proj_transform(0.0, 0.0, 0.0, proj)

        axes = [
            ("X", "#ff7a7a", (axis_len, 0.0, 0.0)),
            ("Y", "#7affb0", (0.0, axis_len, 0.0)),
            ("Z", "#7ab6ff", (0.0, 0.0, axis_len)),
        ]

        for label, color, endpoint in axes:
            px, py, _ = proj3d.proj_transform(*endpoint, proj)
            vec = np.array([px - ox, py - oy])
            norm = np.linalg.norm(vec)
            if norm > 1e-9:
                vec = vec / norm
            end = center + vec * 0.26
            ax.plot([center[0], end[0]], [center[1], end[1]],
                    color=color, linewidth=2.2, solid_capstyle="round")
            ax.scatter([end[0]], [end[1]], s=12, color=color, zorder=3)
            text_pos = center + vec * 0.34
            ax.text(text_pos[0], text_pos[1], label,
                    color=color, fontsize=10, fontweight="bold",
                    ha="center", va="center")

        ax.text(0.76, 0.88, "方向", color="#bfc7ff", fontsize=8,
                ha="center", va="center")

    # ── 信息面板 ─────────────────────────────────────────────

    def _draw_info_panel(self, stats, recent_log, recent_border_wars, war_affected):
        ax = self.ax_info
        ax.cla()
        ax.set_facecolor("#0a0a1a")
        ax.axis("off")

        with self._lock:
            alive = list(self.universe.alive_civs)
        top_civs = sorted(alive, key=lambda c: c.tech, reverse=True)[:18]

        state_zh = {
            "DORMANT": "孕育", "EMERGING": "诞生", "EXPANDING": "扩张",
            "BROADCASTING": "广播", "HIDING": "隐藏",
            "DESTROYED": "摧毁", "DIMENSIONIZED": "二维化",
        }
        p_zh   = {"HIDER": "隐藏者", "EXPLORER": "探索者", "CLEANSER": "清理者"}
        p_abbr = {"HIDER": "隐", "EXPLORER": "探", "CLEANSER": "清"}
        sa_abbr = {
            "DORMANT": "眠", "EMERGING": "生", "EXPANDING": "扩",
            "BROADCASTING": "播", "HIDING": "隐",
            "DESTROYED": "毁", "DIMENSIONIZED": "维",
        }

        lines = [
            "═══ 宇宙状态 ═══",
            f"  步数    {stats['步数']:>4} / {config.TIME_STEPS}",
            f"  总文明  {stats['总文明数']:>4}",
            f"  存活    {stats['存活数']:>4}",
            f"  二向箔  {stats['二向箔数']:>4}",
            "",
            "─ 状态分布 ─",
        ]
        for sn, cnt in stats["状态分布"].items():
            lines.append(f"  {state_zh.get(sn, sn):<5} {cnt:>3}")
        lines += ["", "─ 性格（存活）─"]
        for pn, cnt in stats["性格分布"].items():
            lines.append(f"  {p_zh.get(pn, pn):<5} {cnt:>3}")
        lines += ["", "─ 技术排行 ─"]
        for civ in top_civs:
            pa = p_abbr.get(civ.personality.value, "?")
            sa = sa_abbr.get(civ.state.name, "?")
            lines.append(f"  #{civ.civ_id:<3} {pa}{sa} T={civ.tech:>7.1f}")
        if war_affected:
            lines += ["", "─ 战争影响 ─"]
            for civ in sorted(war_affected, key=lambda c: (c.activity_freeze_steps, -c.activity_cap_factor), reverse=True)[:5]:
                freeze = getattr(civ, "activity_freeze_steps", 0)
                cap_factor = getattr(civ, "activity_cap_factor", 1.0)
                if freeze > 0:
                    lines.append(
                        f"  #{civ.civ_id:<3} 范围冻结  剩余 {freeze:>2} 步  半径 {civ.activity_radius:>5.1f}")
                else:
                    lines.append(
                        f"  #{civ.civ_id:<3} 缓慢恢复  上限 {cap_factor:>4.2f}  半径 {civ.activity_radius:>5.1f}")
        if recent_border_wars:
            lines += ["", "─ 边境战争 ─"]
            for item in recent_border_wars[-4:]:
                pair = item["pair"]
                age = stats["步数"] - item["step"]
                lines.append(
                    f"  #{pair[0]} vs #{pair[1]}  重叠 {item['overlap_ratio']:.2f}  {age}步前")
        lines += ["", "─ 最新事件 ─"]
        for msg in recent_log[-config.VIZ_MAX_LOG_LINES:]:
            short = msg[:36] + "…" if len(msg) > 36 else msg
            lines.append(f"  {short}")

        ax.text(0.04, 0.98, "\n".join(lines),
                transform=ax.transAxes,
                verticalalignment="top",
                fontsize=9, color="#ccccee",
                family="sans-serif", linespacing=1.45)

        hint  = "[ 已暂停，空格继续 ]" if self._paused else "[ 空格 暂停/继续 ]  鼠标拖动旋转"
        color = "#FFD700" if self._paused else "#555577"
        ax.text(0.5, 0.01, hint, transform=ax.transAxes,
                ha="center", fontsize=8, color=color)

    # ── 动画驱动 ─────────────────────────────────────────────

    def _animation_frame(self, _frame):
        if not self._running and self._anim:
            self._anim.pause()
        self._render_frame()

    def run(self):
        self._render_frame()
        self._running = True
        self._simulation_thread = threading.Thread(
            target=self._simulation_loop,
            name="dark-forest-simulation",
            daemon=True,
        )
        self._simulation_thread.start()
        self._anim = animation.FuncAnimation(
            self.fig, self._animation_frame,
            interval=config.VIZ_INTERVAL_MS,
            cache_frame_data=False,
            save_count=config.TIME_STEPS)
        plt.show()
        self._running = False

    def run_headless(self, save_path=None):
        import sys
        while self.universe.current_step < config.TIME_STEPS:
            keep = self.universe.step()
            if self.universe.current_step % 50 == 0:
                s = self.universe.stats()
                print(f"步 {s['步数']:>4} | 存活 {s['存活数']:>3} | "
                      f"二向箔 {s['二向箔数']:>2} | {s['状态分布']}")
                sys.stdout.flush()
            if not keep:
                break
        if save_path:
            self._render_frame()
            self.fig.savefig(save_path, dpi=150,
                             facecolor=self.fig.get_facecolor())
            print(f"已保存至 {save_path}")
        print("模拟结束。", self.universe.stats())
