from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # DeepSeek API
    deepseek_api_key: str = ""
    deepseek_model: str = "deepseek-chat"  # deepseek-chat 或 deepseek-reasoner

    # 飞书应用机器人
    feishu_webhook_url: str = ""

    # 数据库
    db_path: str = "data/stock_strategy.db"

    # 知乎博主配置
    zhihu_authors: list[dict] = [
        {"id": "mr-dang-77", "name": "MR Dang", "weight": 0.35},
        {"id": "xu-ze-qiu", "name": "奥特之父", "weight": 0.35},
        {"id": "chen-ze-xin-49-22", "name": "寒武纪的鳄鱼", "weight": 0.30},
    ]

    # 策略参数 - MR Dang "两低一高"
    mr_dang_pe_max: float = 20.0
    mr_dang_pb_max: float = 1.5
    mr_dang_dividend_yield_min: float = 2.0  # %
    mr_dang_score_buy_threshold: float = 60.0
    mr_dang_take_profit_pct: float = 30.0  # 30%止盈

    # 策略参数 - 奥特之父 "点金术"
    ot_pe_max: float = 20.0
    ot_dividend_yield_min: float = 3.0  # %
    ot_market_cap_min: float = 50.0  # 亿元
    ot_ma_period: int = 120  # MA120
    ot_buy_discount: float = 0.88  # 股价 < MA120 * 0.88
    ot_sell_premium: float = 1.12  # 股价 > MA120 * 1.12

    # 策略参数 - 寒武纪的鳄鱼 "周期价值"
    croc_market_cap_max: float = 200.0  # 偏好市值 < 200亿
    croc_only_soe: bool = True  # 只买央企/国企
    croc_target_return: float = 300.0  # 目标收益率 300%（3-4倍）
    croc_max_positions: int = 3  # 最多持仓3只
    croc_main_position_min: float = 70.0  # 主仓位不低于70%

    # 综合信号阈值
    signal_buy_threshold: float = 70.0
    signal_sell_threshold: float = 70.0

    model_config = {"env_file": ".env", "env_prefix": "STOCK_"}


settings = Settings()
