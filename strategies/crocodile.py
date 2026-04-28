"""寒武纪的鳄鱼策略 - 周期价值投资

核心理念：
- "我不是炒股的，我是来股票市场囤积商品的"
- 只买央企/省国资委控股国企，绝不买民企
- 专注商品强周期股（资源/能源/材料）
- 选择业绩即将爆发（3年5-10倍）的低位央企
- 重仓持有2-3年完整周期，目标3-4倍
- 最多持仓3只，主仓位>70%
- 极度纪律：不买ST、亏损股、业绩连降股
"""

from config.settings import settings


# 周期行业关键词
CYCLE_INDUSTRIES = {
    "有色金属": 20, "煤炭": 18, "石油石化": 18, "钢铁": 15,
    "基础化工": 15, "建筑材料": 12, "电力": 10, "农林牧渔": 8,
}

# 央企/国企关键词（用于辅助判断，实际需要查股东数据）
SOE_KEYWORDS = ["中国", "中铝", "中石", "中海", "中煤", "中钢", "国电", "华能", "华电", "大唐",
                "国投", "中粮", "中化", "五矿", "中核", "中航", "中船", "兵器", "宝武",
                "鞍钢", "紫金", "西部矿业", "云铝", "铜陵有色", "江西铜业", "洛阳钼业"]


def score_stock(stock: dict, dividend_yield: float, roe: float) -> dict:
    """对个股按寒武纪的鳄鱼策略打分 (0-100)

    Args:
        stock: 包含 pe_ttm, pb, total_market_cap_yi, current_price, industry, stock_name 等
        dividend_yield: 股息率 (%)
        roe: 净资产收益率 (%)

    Returns:
        {"score": float, "details": dict, "signals": list[str]}
    """
    score = 0.0
    details = {}
    signals = []
    disqualified = False

    name = stock.get("stock_name", "")
    industry = stock.get("industry", "")
    pe = stock.get("pe_ttm", 0)
    pb = stock.get("pb", 0)
    market_cap = stock.get("total_market_cap_yi", 0)

    # ==================== 硬性排除条件 ====================

    # 排除：PE为负（亏损）
    if pe <= 0:
        signals.append("鳄鱼策略硬性排除：亏损股(PE<=0)")
        disqualified = True

    # 排除：PB为负（资不抵债）
    if pb <= 0:
        signals.append("鳄鱼策略硬性排除：资不抵债(PB<=0)")
        disqualified = True

    if disqualified:
        return {"score": 0, "details": details, "signals": signals}

    # ==================== 评分维度 ====================

    # 1. 央企/国企属性判断 (0-25分) - 最重要的维度
    is_soe = any(kw in name for kw in SOE_KEYWORDS)
    if is_soe:
        soe_score = 25
        signals.append("疑似央企/国企标的")
    else:
        soe_score = 5  # 无法确认，给基础分（实际需查股东数据）
        signals.append("未识别为央企/国企（需人工确认股东结构）")
    details["soe"] = {"value": name, "is_soe": is_soe, "score": soe_score, "max": 25}
    score += soe_score

    # 2. 周期行业匹配 (0-20分)
    industry_score = 0
    for key, bonus in CYCLE_INDUSTRIES.items():
        if key in industry:
            industry_score = bonus
            break
    details["industry"] = {"value": industry, "score": industry_score, "max": 20}
    score += industry_score

    # 3. 市值评分 (0-20分) - 偏好小市值 < 200亿
    if 0 < market_cap <= 100:
        cap_score = 20
    elif market_cap <= 200:
        cap_score = 16
    elif market_cap <= 500:
        cap_score = 10
    elif market_cap <= 1000:
        cap_score = 5
    else:
        cap_score = 2  # 超大盘央企也不完全排除
    details["market_cap"] = {"value": market_cap, "score": cap_score, "max": 20}
    score += cap_score

    # 4. 估值评分 (0-20分) - 低PE + 低PB = 低位
    # PE评分
    if 0 < pe <= 8:
        pe_sub = 10
    elif pe <= 12:
        pe_sub = 8
    elif pe <= 15:
        pe_sub = 5
    elif pe <= 20:
        pe_sub = 3
    else:
        pe_sub = 0

    # PB评分 - 鳄鱼特别关注是否接近净资产八折
    if 0 < pb <= 0.8:
        pb_sub = 10
        signals.append(f"PB={pb:.2f}，低于净资产八折，鳄鱼策略核心买点")
    elif pb <= 1.0:
        pb_sub = 8
    elif pb <= 1.5:
        pb_sub = 5
    else:
        pb_sub = 2

    val_score = pe_sub + pb_sub
    details["valuation"] = {"pe": pe, "pb": pb, "pe_sub": pe_sub, "pb_sub": pb_sub, "score": val_score, "max": 20}
    score += val_score

    # 5. 股息率加分 (0-15分) - 鳄鱼不以股息为核心，但高股息是安全垫
    if dividend_yield >= 5:
        div_score = 15
    elif dividend_yield >= 3:
        div_score = 10
    elif dividend_yield >= 1:
        div_score = 5
    else:
        div_score = 0
    details["dividend_yield"] = {"value": dividend_yield, "score": div_score, "max": 15}
    score += div_score

    # ==================== 综合评价 ====================
    if score >= 80:
        signals.append("鳄鱼策略：高度符合选股标准，低位央企周期股")
    elif score >= 60:
        signals.append("鳄鱼策略：基本符合，可纳入跟踪")
    elif score >= 40:
        signals.append("鳄鱼策略：部分符合，需进一步分析周期位置")
    else:
        signals.append("鳄鱼策略：不符合选股标准")

    return {"score": round(score, 1), "details": details, "signals": signals}


def check_cycle_position(stock_code: str, price_history_2y_high: float, price_history_2y_low: float,
                          current_price: float) -> dict | None:
    """判断周期位置 - 是否处于低位盘整区间

    鳄鱼策略要求：低价低位盘整两年以上
    用当前价格在2年高低点区间的位置来近似判断
    """
    if price_history_2y_high <= 0 or price_history_2y_low <= 0:
        return None

    price_range = price_history_2y_high - price_history_2y_low
    if price_range <= 0:
        return None

    # 当前价格在2年区间中的位置 (0% = 最低点, 100% = 最高点)
    position_pct = (current_price - price_history_2y_low) / price_range * 100

    if position_pct <= 20:
        return {
            "stock_code": stock_code,
            "signal": "buy",
            "reason": f"鳄鱼策略买入区间: 股价处于2年区间底部{position_pct:.0f}%位置 "
                      f"(2年低点{price_history_2y_low:.2f}, 高点{price_history_2y_high:.2f}, 当前{current_price:.2f})",
            "position_pct": position_pct,
        }
    elif position_pct >= 80:
        return {
            "stock_code": stock_code,
            "signal": "sell",
            "reason": f"鳄鱼策略卖出区间: 股价处于2年区间顶部{position_pct:.0f}%位置，周期可能见顶",
            "position_pct": position_pct,
        }

    return None
