"""MR Dang 策略 - "两低一高"价值投资

核心理念：
- 买"生产资料"型资产（持续创造现金流）
- 两低一高：低PE、低PB、高股息率
- 选股打分表：60分以下谨慎，股息率<2%大幅扣分
- 仓位管理：大盘2700-3000点满仓，5000点以上降至20%
- 30%止盈不犹豫
- 偏好行业：银行、有色（铜）、能源
"""

import json

from config.settings import settings


def score_stock(stock: dict, dividend_yield: float, roe: float) -> dict:
    """对个股按MR Dang策略打分 (0-100)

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
    pb = stock.get("pb", 0)

    # 1. PE 评分 (0-25分)
    if 0 < pe <= 8:
        pe_score = 25
    elif pe <= 12:
        pe_score = 20
    elif pe <= 15:
        pe_score = 15
    elif pe <= settings.mr_dang_pe_max:
        pe_score = 10
    else:
        pe_score = 0
    details["pe"] = {"value": pe, "score": pe_score, "max": 25}
    score += pe_score

    # 2. PB 评分 (0-20分)
    if 0 < pb <= 0.8:
        pb_score = 20
    elif pb <= 1.0:
        pb_score = 16
    elif pb <= settings.mr_dang_pb_max:
        pb_score = 12
    elif pb <= 2.0:
        pb_score = 6
    else:
        pb_score = 0
    details["pb"] = {"value": pb, "score": pb_score, "max": 20}
    score += pb_score

    # 3. 股息率 评分 (0-25分) - MR Dang特别看重
    if dividend_yield >= 5:
        div_score = 25
    elif dividend_yield >= 4:
        div_score = 20
    elif dividend_yield >= 3:
        div_score = 16
    elif dividend_yield >= settings.mr_dang_dividend_yield_min:
        div_score = 10
    else:
        div_score = 0  # 股息率 < 2% 大幅扣分
        signals.append("股息率不足2%，MR Dang策略大幅扣分")
    details["dividend_yield"] = {"value": dividend_yield, "score": div_score, "max": 25}
    score += div_score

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

    # 5. 行业偏好加分 (0-15分)
    industry = stock.get("industry", "")
    preferred = {"银行": 15, "有色金属": 15, "煤炭": 12, "石油石化": 12, "电力": 10, "钢铁": 8}
    industry_score = 0
    for key, bonus in preferred.items():
        if key in industry:
            industry_score = bonus
            break
    details["industry"] = {"value": industry, "score": industry_score, "max": 15}
    score += industry_score

    # 综合信号
    if score >= 80:
        signals.append("MR Dang策略：强烈推荐，核心持仓候选")
    elif score >= 60:
        signals.append("MR Dang策略：可关注，纳入观察池")
    else:
        signals.append("MR Dang策略：评分不足，暂不推荐")

    return {"score": round(score, 1), "details": details, "signals": signals}


def check_take_profit(stock_code: str, buy_price: float, current_price: float) -> dict | None:
    """检查是否触发30%止盈"""
    if buy_price <= 0:
        return None
    profit_pct = (current_price - buy_price) / buy_price * 100
    if profit_pct >= settings.mr_dang_take_profit_pct:
        return {
            "stock_code": stock_code,
            "signal": "sell",
            "reason": f"触发MR Dang 30%止盈线 (当前盈利 {profit_pct:.1f}%)",
            "profit_pct": profit_pct,
        }
    return None
