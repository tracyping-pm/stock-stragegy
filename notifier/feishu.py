"""飞书应用机器人推送模块

通过 Webhook URL 向飞书推送交易信号卡片消息。
支持通过 Copar 等工具生成的 Webhook URL。
"""

import json
from datetime import datetime

import httpx

from config.settings import settings
from data.db import get_connection

SIGNAL_EMOJI = {"buy": "🟢", "sell": "🔴", "watch": "🟡", "hold": "🔵"}
SIGNAL_LABEL = {"buy": "买入", "sell": "卖出", "watch": "关注", "hold": "持有"}


def send_signals(signals: list[dict]) -> int:
    """推送交易信号到飞书，返回成功推送数量"""
    if not settings.feishu_webhook_url:
        print("[feishu] 未配置飞书 Webhook URL，跳过推送")
        return 0

    if not signals:
        print("[feishu] 没有需要推送的信号")
        return 0

    # 按信号类型分组：先推 buy，再推 sell，最后 watch
    priority = {"buy": 0, "sell": 1, "watch": 2, "hold": 3}
    signals_sorted = sorted(signals, key=lambda s: priority.get(s["signal_type"], 9))

    success_count = 0
    for signal in signals_sorted:
        card = _build_card_message(signal)
        if _send_to_feishu(card):
            _mark_notified(signal)
            success_count += 1

    print(f"[feishu] 推送完成: {success_count}/{len(signals)} 条")
    return success_count


def _build_card_message(signal: dict) -> dict:
    """构建飞书卡片消息"""
    emoji = SIGNAL_EMOJI.get(signal["signal_type"], "⚪")
    label = SIGNAL_LABEL.get(signal["signal_type"], signal["signal_type"])
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    # 构建富文本卡片
    return {
        "msg_type": "interactive",
        "card": {
            "header": {
                "title": {
                    "tag": "plain_text",
                    "content": f"{emoji} {label}信号 | {signal['stock_name']}({signal['stock_code']})",
                },
                "template": _get_header_color(signal["signal_type"]),
            },
            "elements": [
                {
                    "tag": "div",
                    "fields": [
                        {"is_short": True, "text": {"tag": "lark_md", "content": f"**信号类型:** {emoji} {label}"}},
                        {
                            "is_short": True,
                            "text": {
                                "tag": "lark_md",
                                "content": f"**当前价格:** ¥{signal.get('price_at_signal', 0):.2f}",
                            },
                        },
                        {
                            "is_short": True,
                            "text": {
                                "tag": "lark_md",
                                "content": f"**综合评分:** {signal['combined_score']:.0f}分",
                            },
                        },
                        {
                            "is_short": True,
                            "text": {
                                "tag": "lark_md",
                                "content": f"**MR Dang:** {signal.get('mr_dang_score', 0):.0f}分 | **奥特之父:** {signal.get('ot_father_score', 0):.0f}分 | **鳄鱼:** {signal.get('crocodile_score', 0):.0f}分",
                            },
                        },
                    ],
                },
                {"tag": "hr"},
                {
                    "tag": "div",
                    "text": {"tag": "lark_md", "content": f"**分析理由:**\n{signal.get('reason', '无')}"},
                },
                {"tag": "hr"},
                {
                    "tag": "note",
                    "elements": [
                        {
                            "tag": "plain_text",
                            "content": f"⏰ {now} | 策略融合系统自动生成，仅供参考，不构成投资建议",
                        }
                    ],
                },
            ],
        },
    }


def _get_header_color(signal_type: str) -> str:
    colors = {"buy": "green", "sell": "red", "watch": "yellow", "hold": "blue"}
    return colors.get(signal_type, "grey")


def _send_to_feishu(message: dict) -> bool:
    """发送消息到飞书 Webhook"""
    try:
        resp = httpx.post(
            settings.feishu_webhook_url,
            json=message,
            headers={"Content-Type": "application/json"},
            timeout=10,
        )
        if resp.status_code == 200:
            result = resp.json()
            if result.get("code") == 0 or result.get("StatusCode") == 0:
                return True
            print(f"[feishu] 推送返回错误: {result}")
        else:
            print(f"[feishu] 推送失败 HTTP {resp.status_code}")
    except Exception as e:
        print(f"[feishu] 推送异常: {e}")
    return False


def _mark_notified(signal: dict):
    """标记信号已推送"""
    conn = get_connection()
    conn.execute(
        "UPDATE trade_signals SET notified = 1 WHERE stock_code = ? AND created_at = (SELECT MAX(created_at) FROM trade_signals WHERE stock_code = ?)",
        (signal["stock_code"], signal["stock_code"]),
    )
    conn.commit()
    conn.close()


def send_daily_summary(signals: list[dict]):
    """发送每日信号汇总"""
    if not settings.feishu_webhook_url or not signals:
        return

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    buy_count = sum(1 for s in signals if s["signal_type"] == "buy")
    sell_count = sum(1 for s in signals if s["signal_type"] == "sell")
    watch_count = sum(1 for s in signals if s["signal_type"] == "watch")

    lines = [f"📊 **每日策略信号汇总** ({now})\n"]
    lines.append(f"🟢 买入: {buy_count} | 🔴 卖出: {sell_count} | 🟡 关注: {watch_count}\n")

    for s in sorted(signals, key=lambda x: -x["combined_score"]):
        emoji = SIGNAL_EMOJI.get(s["signal_type"], "⚪")
        lines.append(f"{emoji} **{s['stock_name']}**({s['stock_code']}) {s['combined_score']:.0f}分 ¥{s.get('price_at_signal', 0):.2f}")

    message = {
        "msg_type": "interactive",
        "card": {
            "header": {
                "title": {"tag": "plain_text", "content": f"📊 每日策略信号汇总 | {now}"},
                "template": "blue",
            },
            "elements": [
                {"tag": "div", "text": {"tag": "lark_md", "content": "\n".join(lines)}},
                {
                    "tag": "note",
                    "elements": [{"tag": "plain_text", "content": "仅供参考，不构成投资建议"}],
                },
            ],
        },
    }

    _send_to_feishu(message)
