"""股票策略交易系统 - 主入口

融合知乎博主 MR Dang 和奥特之父的价值投资策略，
通过 Claude API 分析文章提炼策略，
结合 AKShare 市场数据生成交易信号，
并通过飞书应用机器人推送。

用法:
    python main.py run          # 立即执行一次完整流程
    python main.py schedule     # 启动定时调度（每个交易日运行）
    python main.py fetch        # 仅抓取知乎文章
    python main.py analyze      # 仅分析文章
    python main.py signal       # 仅生成信号
    python main.py notify       # 推送未发送的信号
"""

import sys
from datetime import datetime

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from config.settings import settings
from data.db import get_connection, init_db
from data.zhihu_fetcher import fetch_author_articles, save_articles
from notifier.feishu import send_daily_summary, send_signals
from scoring.analyzer import analyze_and_save
from signals.generator import generate_signals


def step_fetch():
    """Step 1: 抓取知乎博主文章"""
    print("=" * 50)
    print("[Step 1] 抓取知乎博主文章")
    print("=" * 50)
    total_new = 0
    for author in settings.zhihu_authors:
        articles = fetch_author_articles(author["id"], author["name"])
        new_count = save_articles(articles)
        total_new += new_count
        print(f"  {author['name']}: 获取 {len(articles)} 篇, 新增 {new_count} 篇")
    return total_new


def step_analyze():
    """Step 2: 用 Claude API 分析文章"""
    print("=" * 50)
    print("[Step 2] Claude API 分析文章")
    print("=" * 50)
    analyze_and_save()


def step_signal():
    """Step 3: 生成交易信号"""
    print("=" * 50)
    print("[Step 3] 生成交易信号")
    print("=" * 50)
    signals = generate_signals()
    for s in signals:
        emoji = {"buy": "🟢", "sell": "🔴", "watch": "🟡"}.get(s["signal_type"], "⚪")
        print(f"  {emoji} {s['stock_name']}({s['stock_code']}) {s['signal_type']} {s['combined_score']:.0f}分")
    return signals


def step_notify(signals: list[dict] | None = None):
    """Step 4: 推送信号到飞书"""
    print("=" * 50)
    print("[Step 4] 推送信号到飞书")
    print("=" * 50)

    if signals is None:
        # 从数据库获取未推送的信号
        conn = get_connection()
        rows = conn.execute(
            "SELECT * FROM trade_signals WHERE notified = 0 ORDER BY combined_score DESC"
        ).fetchall()
        conn.close()
        signals = [dict(r) for r in rows]

    if not signals:
        print("  没有需要推送的信号")
        return

    # 逐条推送高优先级信号（buy/sell）
    high_priority = [s for s in signals if s["signal_type"] in ("buy", "sell")]
    if high_priority:
        sent = send_signals(high_priority)
        print(f"  高优先级信号推送: {sent}/{len(high_priority)} 条")

    # 汇总推送所有信号
    send_daily_summary(signals)
    print(f"  汇总消息已推送 ({len(signals)} 条信号)")


def run_full_pipeline():
    """执行完整流程"""
    start = datetime.now()
    print(f"\n{'#' * 60}")
    print(f"# 股票策略系统 - 开始执行 {start.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'#' * 60}\n")

    init_db()
    step_fetch()
    step_analyze()
    signals = step_signal()
    step_notify(signals)

    elapsed = (datetime.now() - start).total_seconds()
    print(f"\n{'#' * 60}")
    print(f"# 执行完成，耗时 {elapsed:.1f} 秒")
    print(f"{'#' * 60}\n")


def start_scheduler():
    """启动定时调度

    调度规则：
    - 每个交易日（周一到周五）
    - 09:15 抓取文章 + 分析（开盘前）
    - 11:45 生成信号 + 推送（午间）
    - 15:15 生成信号 + 推送（收盘后）
    """
    init_db()
    scheduler = BlockingScheduler()

    # 开盘前：抓取 + 分析
    scheduler.add_job(
        lambda: (step_fetch(), step_analyze()),
        CronTrigger(day_of_week="mon-fri", hour=9, minute=15),
        id="morning_fetch",
        name="开盘前抓取分析",
    )

    # 午间：生成信号 + 推送
    scheduler.add_job(
        lambda: step_notify(step_signal()),
        CronTrigger(day_of_week="mon-fri", hour=11, minute=45),
        id="midday_signal",
        name="午间信号推送",
    )

    # 收盘后：生成信号 + 推送
    scheduler.add_job(
        lambda: step_notify(step_signal()),
        CronTrigger(day_of_week="mon-fri", hour=15, minute=15),
        id="afternoon_signal",
        name="收盘后信号推送",
    )

    print("📅 定时调度已启动:")
    print("  - 每个交易日 09:15 抓取文章 + AI分析")
    print("  - 每个交易日 11:45 午间信号推送")
    print("  - 每个交易日 15:15 收盘后信号推送")
    print("\n按 Ctrl+C 停止\n")

    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        print("\n调度已停止")


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "run"

    match cmd:
        case "run":
            run_full_pipeline()
        case "schedule":
            start_scheduler()
        case "fetch":
            init_db()
            step_fetch()
        case "analyze":
            init_db()
            step_analyze()
        case "signal":
            init_db()
            step_signal()
        case "notify":
            init_db()
            step_notify()
        case _:
            print(__doc__)


if __name__ == "__main__":
    main()
