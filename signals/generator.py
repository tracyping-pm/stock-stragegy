"""交易信号生成器 - 融合三个策略的评分，生成买卖信号"""

import json

from config.settings import settings
from data.db import get_connection
from data.market_data import (
    get_candidate_stocks,
    get_dividend_yield,
    get_ma120,
    get_roe,
    get_stock_price_history,
)
from scoring.analyzer import get_ai_recommended_stocks
from strategies import crocodile, mr_dang, ot_father


def generate_signals() -> list[dict]:
    """主信号生成流程

    1. 获取候选股票池（基本面粗筛）
    2. 加入AI从博主文章中提取的推荐标的
    3. 对每只股票分别用三个策略打分
    4. 融合评分，生成交易信号
    """
    signals = []

    # Step 1: 获取候选股票
    print("[signal] 正在获取候选股票池...")
    candidates = get_candidate_stocks()

    # Step 2: 加入AI推荐的标的（确保不遗漏博主明确提到的股票）
    ai_picks = get_ai_recommended_stocks()
    candidate_codes = {c["stock_code"] for c in candidates}
    for pick in ai_picks:
        if pick["stock_code"] not in candidate_codes:
            candidates.append({
                "stock_code": pick["stock_code"],
                "stock_name": "",
                "current_price": 0,
                "pe_ttm": 0,
                "pb": 0,
                "total_market_cap_yi": 0,
                "ai_reason": pick["reason"],
                "ai_confidence": pick["confidence"],
            })
            candidate_codes.add(pick["stock_code"])

    print(f"[signal] 候选股票总数: {len(candidates)} (含AI推荐 {len(ai_picks)} 只)")

    # Step 3 & 4: 逐只评分并生成信号
    for stock in candidates:
        code = stock["stock_code"]

        try:
            # 获取补充数据
            dividend_yield = get_dividend_yield(code)
            roe = get_roe(code)
            ma120 = get_ma120(code)

            # === 三策略打分 ===

            # MR Dang 策略打分
            dang_result = mr_dang.score_stock(stock, dividend_yield, roe)
            dang_score = dang_result["score"]

            # 奥特之父 策略打分
            ot_result = ot_father.score_stock(stock, dividend_yield, roe)
            ot_score = ot_result["score"]

            # 寒武纪的鳄鱼 策略打分
            croc_result = crocodile.score_stock(stock, dividend_yield, roe)
            croc_score = croc_result["score"]

            # 融合评分（三策略加权平均）
            weights = {a["name"]: a["weight"] for a in settings.zhihu_authors}
            combined_score = (
                dang_score * weights.get("MR Dang", 0.35)
                + ot_score * weights.get("奥特之父", 0.35)
                + croc_score * weights.get("寒武纪的鳄鱼", 0.30)
            )

            # AI推荐加分
            ai_reason = stock.get("ai_reason", "")
            if ai_reason:
                ai_bonus = stock.get("ai_confidence", 0.5) * 10
                combined_score += ai_bonus

            # === 技术面信号 ===

            current_price = stock.get("current_price", 0)

            # 奥特之父 MA120 信号
            ma_signal = ot_father.check_ma120_signal(code, current_price, ma120)

            # 寒武纪的鳄鱼 周期位置信号
            croc_signal = None
            price_hist = get_stock_price_history(code, days=500)
            if price_hist is not None and len(price_hist) >= 250 and current_price > 0:
                high_2y = float(price_hist["最高"].max())
                low_2y = float(price_hist["最低"].min())
                croc_signal = crocodile.check_cycle_position(code, high_2y, low_2y, current_price)

            # 生成交易信号
            signal = _determine_signal(
                stock=stock,
                combined_score=combined_score,
                dang_score=dang_score,
                ot_score=ot_score,
                croc_score=croc_score,
                dang_result=dang_result,
                ot_result=ot_result,
                croc_result=croc_result,
                ma_signal=ma_signal,
                croc_signal=croc_signal,
                ai_reason=ai_reason,
            )

            if signal:
                signals.append(signal)

            # 保存评分到数据库
            _save_scores(
                code, stock.get("stock_name", ""),
                dang_score, ot_score, croc_score,
                dang_result, ot_result, croc_result,
            )

        except Exception as e:
            print(f"[signal] 处理 {code} 时出错: {e}")
            continue

    # 保存信号到数据库
    _save_signals(signals)

    print(f"[signal] 生成交易信号: {len(signals)} 条")
    return signals


def _determine_signal(
    stock: dict,
    combined_score: float,
    dang_score: float,
    ot_score: float,
    croc_score: float,
    dang_result: dict,
    ot_result: dict,
    croc_result: dict,
    ma_signal: dict | None,
    croc_signal: dict | None,
    ai_reason: str,
) -> dict | None:
    """根据综合评分和技术面信号判断交易动作"""
    code = stock["stock_code"]
    name = stock.get("stock_name", code)
    price = stock.get("current_price", 0)

    reasons = []

    # 计算有多少个技术面买入信号
    tech_buy_signals = sum(1 for s in [ma_signal, croc_signal] if s and s["signal"] == "buy")
    tech_sell_signals = sum(1 for s in [ma_signal, croc_signal] if s and s["signal"] == "sell")

    # 强买入：三策略高分 + 至少一个技术面买入
    if combined_score >= settings.signal_buy_threshold and tech_buy_signals > 0:
        reasons.append(f"三策略融合高分({combined_score:.0f}分) + {tech_buy_signals}个技术面买入信号")
        if ma_signal and ma_signal["signal"] == "buy":
            reasons.append(ma_signal["reason"])
        if croc_signal and croc_signal["signal"] == "buy":
            reasons.append(croc_signal["reason"])
        if ai_reason:
            reasons.append(f"博主推荐: {ai_reason}")
        return _build_signal(code, name, "buy", combined_score, dang_score, ot_score, croc_score, reasons, price)

    # 强买入：基本面极高分（三策略共识）
    if combined_score >= 85:
        reasons.append(f"三策略极高分({combined_score:.0f}分)，基本面优秀")
        reasons.extend(dang_result["signals"])
        reasons.extend(ot_result["signals"])
        reasons.extend(croc_result["signals"])
        if ai_reason:
            reasons.append(f"博主推荐: {ai_reason}")
        return _build_signal(code, name, "buy", combined_score, dang_score, ot_score, croc_score, reasons, price)

    # 买入：鳄鱼策略高分 + 周期低位（鳄鱼策略的独特买入逻辑）
    if croc_score >= 70 and croc_signal and croc_signal["signal"] == "buy":
        reasons.append(f"鳄鱼策略高分({croc_score:.0f}分) + 周期底部买入信号")
        reasons.append(croc_signal["reason"])
        reasons.extend(croc_result["signals"])
        return _build_signal(code, name, "buy", combined_score, dang_score, ot_score, croc_score, reasons, price)

    # 关注：有技术面买入信号但基本面一般
    if tech_buy_signals > 0 and combined_score >= 50:
        reasons.append(f"技术面买入信号，基本面评分中等({combined_score:.0f}分)")
        if ma_signal and ma_signal["signal"] == "buy":
            reasons.append(ma_signal["reason"])
        if croc_signal and croc_signal["signal"] == "buy":
            reasons.append(croc_signal["reason"])
        return _build_signal(code, name, "watch", combined_score, dang_score, ot_score, croc_score, reasons, price)

    # 卖出：技术面卖出信号
    if tech_sell_signals > 0:
        if ma_signal and ma_signal["signal"] == "sell":
            reasons.append(ma_signal["reason"])
        if croc_signal and croc_signal["signal"] == "sell":
            reasons.append(croc_signal["reason"])
        return _build_signal(code, name, "sell", combined_score, dang_score, ot_score, croc_score, reasons, price)

    # 高分观察
    if combined_score >= settings.signal_buy_threshold:
        reasons.append(f"基本面评分较高({combined_score:.0f}分)，等待技术面买点")
        return _build_signal(code, name, "watch", combined_score, dang_score, ot_score, croc_score, reasons, price)

    return None


def _build_signal(
    code: str,
    name: str,
    signal_type: str,
    combined: float,
    dang: float,
    ot: float,
    croc: float,
    reasons: list,
    price: float,
) -> dict:
    return {
        "stock_code": code,
        "stock_name": name,
        "signal_type": signal_type,
        "combined_score": round(combined, 1),
        "mr_dang_score": round(dang, 1),
        "ot_father_score": round(ot, 1),
        "crocodile_score": round(croc, 1),
        "reason": " | ".join(reasons),
        "price_at_signal": price,
    }


def _save_scores(
    code: str, name: str,
    dang_score: float, ot_score: float, croc_score: float,
    dang_result: dict, ot_result: dict, croc_result: dict,
):
    conn = get_connection()
    for strategy, score, result in [
        ("mr_dang", dang_score, dang_result),
        ("ot_father", ot_score, ot_result),
        ("crocodile", croc_score, croc_result),
    ]:
        conn.execute(
            """INSERT INTO stock_scores (stock_code, stock_name, strategy_name, score, details)
               VALUES (?, ?, ?, ?, ?)""",
            (code, name, strategy, score, json.dumps(result["details"], ensure_ascii=False)),
        )
    conn.commit()
    conn.close()


def _save_signals(signals: list[dict]):
    if not signals:
        return
    conn = get_connection()
    for s in signals:
        conn.execute(
            """INSERT INTO trade_signals
               (stock_code, stock_name, signal_type, combined_score, mr_dang_score, ot_father_score, reason, price_at_signal)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                s["stock_code"],
                s["stock_name"],
                s["signal_type"],
                s["combined_score"],
                s["mr_dang_score"],
                s["ot_father_score"],
                s["reason"],
                s["price_at_signal"],
            ),
        )
    conn.commit()
    conn.close()
