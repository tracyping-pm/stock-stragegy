"""A股市场数据获取 - 基于 AKShare"""

import akshare as ak
import pandas as pd


def get_stock_fundamentals(stock_code: str) -> dict | None:
    """获取个股基本面数据：PE、PB、股息率、ROE、市值等"""
    try:
        # 获取个股指标
        df = ak.stock_individual_info_em(symbol=stock_code)
        info = {row["item"]: row["value"] for _, row in df.iterrows()}

        # 获取实时行情
        quote = ak.stock_bid_ask_em(symbol=stock_code)
        quote_dict = {row["item"]: row["value"] for _, row in quote.iterrows()}

        current_price = float(quote_dict.get("最新", 0))
        total_mv = float(info.get("总市值", 0))
        market_cap_yi = total_mv / 1e8  # 转换为亿元

        return {
            "stock_code": stock_code,
            "stock_name": info.get("股票简称", ""),
            "industry": info.get("行业", ""),
            "current_price": current_price,
            "pe_ttm": float(info.get("市盈率(动态)", 0)),
            "pb": float(info.get("市净率", 0)),
            "total_market_cap_yi": market_cap_yi,
        }
    except Exception as e:
        print(f"[market_data] 获取 {stock_code} 基本面数据失败: {e}")
        return None


def get_dividend_yield(stock_code: str) -> float:
    """获取最近一年的股息率"""
    try:
        df = ak.stock_history_dividend_detail(symbol=stock_code, indicator="分红")
        if df.empty:
            return 0.0
        # 取最近一年的分红
        latest = df.iloc[0]
        dividend_per_share = float(latest.get("派息(每10股)", 0)) / 10
        # 获取当前价格
        quote = ak.stock_bid_ask_em(symbol=stock_code)
        quote_dict = {row["item"]: row["value"] for _, row in quote.iterrows()}
        price = float(quote_dict.get("最新", 1))
        return (dividend_per_share / price) * 100 if price > 0 else 0.0
    except Exception:
        return 0.0


def get_roe(stock_code: str) -> float:
    """获取最新ROE"""
    try:
        df = ak.stock_financial_analysis_indicator(symbol=stock_code)
        if df.empty:
            return 0.0
        return float(df.iloc[0].get("净资产收益率(%)", 0))
    except Exception:
        return 0.0


def get_ma120(stock_code: str) -> float | None:
    """获取MA120均线值"""
    try:
        df = ak.stock_zh_a_hist(symbol=stock_code, period="daily", adjust="qfq")
        if len(df) < 120:
            return None
        return float(df["收盘"].tail(120).mean())
    except Exception:
        return None


def get_stock_price_history(stock_code: str, days: int = 250) -> pd.DataFrame | None:
    """获取历史行情数据"""
    try:
        df = ak.stock_zh_a_hist(symbol=stock_code, period="daily", adjust="qfq")
        return df.tail(days)
    except Exception:
        return None


def get_candidate_stocks() -> list[dict]:
    """获取候选股票池 - 从沪深300和中证500中筛选

    先做基本面粗筛：PE<20, 市值>50亿，减少后续API调用
    """
    candidates = []
    try:
        # 沪深300成分股
        hs300 = ak.index_stock_cons(symbol="000300")
        codes = hs300["品种代码"].tolist()

        # 中证500成分股
        zz500 = ak.index_stock_cons(symbol="000905")
        codes.extend(zz500["品种代码"].tolist())

        # 去重
        codes = list(set(codes))

        # 获取全市场实时行情做粗筛
        all_stocks = ak.stock_zh_a_spot_em()
        all_stocks = all_stocks[all_stocks["代码"].isin(codes)]

        for _, row in all_stocks.iterrows():
            pe = float(row.get("市盈率-动态", 0) or 0)
            total_mv = float(row.get("总市值", 0) or 0)
            market_cap_yi = total_mv / 1e8

            # 粗筛：PE 在 0-20 之间（排除亏损），市值 > 50亿
            if 0 < pe <= 20 and market_cap_yi >= 50:
                candidates.append({
                    "stock_code": row["代码"],
                    "stock_name": row["名称"],
                    "current_price": float(row.get("最新价", 0) or 0),
                    "pe_ttm": pe,
                    "pb": float(row.get("市净率", 0) or 0),
                    "total_market_cap_yi": market_cap_yi,
                    "change_pct": float(row.get("涨跌幅", 0) or 0),
                    "volume_ratio": float(row.get("量比", 0) or 0),
                })

        print(f"[market_data] 候选股票池: {len(candidates)} 只 (从 {len(codes)} 只中筛选)")
    except Exception as e:
        print(f"[market_data] 获取候选股票池失败: {e}")

    return candidates
