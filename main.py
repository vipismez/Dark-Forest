# main.py — 入口：参数解析、预设加载、启动模拟

import argparse
import sys


def apply_preset(preset_name: str) -> None:
    """将预设参数写入 config 模块（动态覆盖）"""
    import config
    preset = config.PRESETS.get(preset_name, {})
    if not preset:
        return
    for key, value in preset.items():
        if hasattr(config, key):
            setattr(config, key, value)
        else:
            print(f"警告：预设中的参数 '{key}' 在 config 中不存在，已跳过")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="黑暗森林法则 — 三维多文明演化模拟器",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
预设场景：
  quiet          寂静深海：文明极少广播，宇宙安静，清理者极少
  broadcast_war  全面广播战：广播频繁，连锁打击，二向箔多发
  balanced       平衡态（默认参数）

示例：
  python main.py --preset quiet
  python main.py --preset broadcast_war --seed 42
  python main.py --no-viz --steps 200
  python main.py --civs 50 --foil off
        """,
    )
    parser.add_argument(
        "--preset",
        choices=["quiet", "broadcast_war", "balanced"],
        default="balanced",
        help="选择预设场景（默认：balanced）",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="随机数种子（用于复现特定宇宙演化过程）",
    )
    parser.add_argument(
        "--steps",
        type=int,
        default=None,
        help="最大模拟步数（覆盖 config.TIME_STEPS）",
    )
    parser.add_argument(
        "--civs",
        type=int,
        default=None,
        help="初始文明数量（覆盖 config.N_CIVILIZATIONS）",
    )
    parser.add_argument(
        "--foil",
        choices=["on", "off"],
        default=None,
        help="是否启用二向箔（on/off，覆盖 config.DARK_FOIL_ENABLED）",
    )
    parser.add_argument(
        "--no-viz",
        action="store_true",
        help="无可视化模式，仅在终端输出统计（速度更快）",
    )
    parser.add_argument(
        "--save",
        type=str,
        default=None,
        metavar="FILE.png",
        help="无可视化模式下，将最终帧保存为 PNG 文件",
    )
    parser.add_argument(
        "--broadcast-prob",
        type=float,
        default=None,
        help="广播倾向全局乘数（0.0~2.0，>1 增大广播，<1 减小广播）",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    # 先应用预设（覆盖 config 模块级变量）
    apply_preset(args.preset)

    # 再应用命令行覆盖（优先级最高）
    import config
    if args.steps is not None:
        config.TIME_STEPS = args.steps
    if args.civs is not None:
        config.N_CIVILIZATIONS = args.civs
    if args.foil == "on":
        config.DARK_FOIL_ENABLED = True
    elif args.foil == "off":
        config.DARK_FOIL_ENABLED = False
    if args.broadcast_prob is not None:
        for k in config.BROADCAST_TENDENCY:
            config.BROADCAST_TENDENCY[k] = min(
                1.0, config.BROADCAST_TENDENCY[k] * args.broadcast_prob)

    # 打印当前配置摘要
    print("══════════════════════════════════════════════")
    print("   黑暗森林法则 — 三维多文明演化模拟器")
    print("══════════════════════════════════════════════")
    print(f"  预设场景    ：{args.preset}")
    print(f"  随机种子    ：{args.seed}")
    print(f"  宇宙大小    ：{config.UNIVERSE_SIZE} 光年")
    print(f"  初始文明数  ：{config.N_CIVILIZATIONS}")
    print(f"  最大步数    ：{config.TIME_STEPS}")
    print(f"  二向箔      ：{'启用' if config.DARK_FOIL_ENABLED else '禁用'}")
    print(f"  可视化      ：{'禁用' if args.no_viz else '启用'}")
    print("══════════════════════════════════════════════\n")

    # 构建宇宙
    from universe import Universe
    uni = Universe(rng_seed=args.seed)

    if args.no_viz:
        # 无可视化模式
        from visualizer import Visualizer
        viz = Visualizer(uni)
        viz.run_headless(save_path=args.save)
    else:
        # 交互可视化模式
        try:
            import matplotlib
            matplotlib.use("TkAgg")
        except Exception:
            try:
                import matplotlib
                matplotlib.use("Qt5Agg")
            except Exception:
                print("警告：TkAgg / Qt5Agg 均不可用，切换为 Agg 无窗口模式")
                from visualizer import Visualizer
                viz = Visualizer(uni)
                viz.run_headless(save_path=args.save or "dark_forest_final.png")
                return

        from visualizer import Visualizer
        viz = Visualizer(uni)
        try:
            viz.run()
        except KeyboardInterrupt:
            print("\n用户中断模拟。")
            print("最终统计：", uni.stats())


if __name__ == "__main__":
    main()
