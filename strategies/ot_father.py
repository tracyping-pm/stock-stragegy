"""奥特之父策略 - "点金术"选股法

核心理念：
- 基本面筛选：PE<20, 股息率>3%, 市值>50亿
- 技术面确认：股价 < MA120 × 0.88 时买入，股价 > MA120 × 1.12 时卖出
- 梯级建仓（网格交易）
- 极度风险厌恶，目标年化约20%
- 低频量化策略
"""

from config.settings import settings


def score_stock(stock: dict, dividend_yield: float, roe: float) -> dict:
    """对个股按奥特之父策略打分 (0-100)

    Args:
        stock: 包含 pe_ttm, pb, total_market_cap_yi, current_price 等
        dividend_yield: 股息率 (%)
        roe: 净资产收益率 (%)

    Returns:
        {"score": float, "details": dict, "signals": list[str]}
    """
    score = 0.0
    details = {}
    signals = []

    pe = stock.get("pe_ttm", 0)
    market_cap = stock.get("total_market_cap_yi", 0)

    # 1. PE 评分 (0-25分) - 硬性要求 PE < 20
    if pe <= 0:
        pe_score = 0
        signals.append("PE为负或零，不符合点金术要求")
    elif pe <= 8:
        pe_score = 25
    elif pe <= 12:
        pe_score = 20
    elif pe <= 15:
        pe_score = 15
    elif pe <= settings.ot_pe_max:
        pe_score = 10
    else:
        pe_score = 0
        signals.append("PE超过20，不符合点金术硬性要求")
    details["pe"] = {"value": pe, "score": pe_score, "max": 25}
    score += pe_score

    # 2. 股息率 评分 (0-30分) - 硬性要求 > 3%
    if dividend_yield >= 6:
        div_score = 30
    elif dividend_yield >= 5:
        div_score = 25
    elif dividend_yield >= 4:
        div_score = 20
    elif dividend_yield >= settings.ot_dividend_yield_min:
        div_score = 15
    else:
        div_score = 0
        signals.append("股息率不足3%，不符合点金术硬性要求")
    details["dividend_yield"] = {"value": dividend_yield, "score": div_score, "max": 30}
    score += div_score

    # 3. 市值 评分 (0-15分) - 硬性要求 > 50亿
    if market_cap >= 500:
        cap_score = 15
    elif market_cap >= 200:
        cap_score = 12
    elif market_cap >= 100:
        cap_score = 10
    elif market_cap >= settings.ot_market_cap_min:
        cap_score = 6
    else:
        cap_score = 0
        signals.append("市值不足50亿，不符合点金术硬性要求")
    details["market_cap"] = {"value": market_cap, "score": cap_score, "max": 15}
    score += cap_score

    # 4. ROE 评分 (0-15分)
    if roe >= 20:
        roe_score = 15
    elif roe >= 15:
        roe_score = 12
    elif roe >= 10:
        roe_score = 8
    elif roe >= 5:
        roe_score = 4
    else:
        roe_score = 0
    details["roe"] = {"value": roe, "score": roe_score, "max": 15}
    score += roe_score

    # 5. PB 评分 (0-15分)
    pb = stock.get("pb", 0)
    if 0 < pb <= 0.8:
        pb_score = 15
    elif pb <= 1.0:
        pb_score = 12
    elif pb <= 1.5:
        pb_score = 8
    elif pb <= 2.0:
        pb_score = 4
    else:
        pb_score = 0
    details["pb"] = {"value": pb, "score": pb_score, "max": 15}
    score += pb_score

    # 综合评价
    if score >= 80:
        signals.append("点金术策略：优质标的，等待技术面买点")
    elif score >= 60:
        signals.append("点金术策略：基本面合格，可跟踪")

    return {"score": round(score, 1), "details": details, "signals": signals}


def check_ma120_signal(stock_code: str, current_price: float, ma120: float | None) -> dict | None:
    """检查MA120技术面信号

    买入: 股价 < MA120 × 0.88
    卖出: 股价 > MA120 × 1.12
    """
    if ma120 is None or ma120 <= 0 or current_price <= 0:
        return None

    buy_line = ma120 * settings.ot_buy_discount
    sell_line = ma120 * settings.ot_sell_premium
    position_pct = (current_price - ma120) / ma120 * 100

    if current_price <= buy_line:
        return {
            "stock_code": stock_code,
            "signal": "buy",
            "reason": f"点金术买入信号: 股价({current_price:.2f}) < MA120×0.88({buy_line:.2f})，偏离MA120 {position_pct:.1f}%",
            "ma120": ma120,
            "buy_line": buy_line,
            "sell_line": sell_line,
        }
    elif current_price >= sell_line:
        return {
            "stock_code": stock_code,
            "signal": "sell",
            "reason": f"点金术卖出信号: 股价({current_price:.2f}) > MA120×1.12({sell_line:.2f})，偏离MA120 +{position_pct:.1f}%",
            "ma120": ma120,
            "buy_line": buy_line,
            "sell_line": sell_line,
        }

    return None


def calc_grid_levels(base_price: float, levels: int = 5, step_pct: float = 5.0) -> list[dict]:
    """计算梯级建仓价格（网格交易）

    以 base_price 为起点，每下跌 step_pct% 加一档
    """
    grid = []
    for i in range(levels):
        price = base_price * (1 - step_pct / 100 * i)
        position_pct = (i + 1) / levels * 100  # 累计仓位比例
        grid.append({
            "level": i + 1,
            "price": round(price, 2),
            "position_pct": round(position_pct, 1),
            "note": f"第{i+1}档: 价格{price:.2f}, 累计仓位{position_pct:.0f}%",
        })
    return grid
