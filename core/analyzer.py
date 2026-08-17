"""股票数据分析模块"""
import json
import os
from typing import Dict, Any, Optional
from core.fetcher import fetch_stock_data


def load_config(config_path: str = None) -> Dict[str, Any]:
    """加载配置文件"""
    if config_path is None:
        config_path = os.path.join(os.path.dirname(__file__), "..", "config", "stocks.json")

    if os.path.exists(config_path):
        with open(config_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {"default": {"ma_short": 5, "ma_long": 20, "target_gain": 7, "max_loss": 8}, "stocks": {}}


def analyze_stock(stock_code: str, config_path: str = None) -> Optional[Dict[str, Any]]:
    """
    分析股票并返回做T建议

    Args:
        stock_code: 股票代码
        config_path: 配置文件路径

    Returns:
        分析结果字典
    """
    # 加载配置
    config = load_config(config_path)

    # 获取股票配置，未配置则使用默认
    default_cfg = config.get("default", {})
    stock_cfg = config.get("stocks", {}).get(stock_code, {})

    ma_short = stock_cfg.get("ma_short", default_cfg.get("ma_short", 5))
    ma_long = stock_cfg.get("ma_long", default_cfg.get("ma_long", 20))
    target_gain = stock_cfg.get("target_gain", default_cfg.get("target_gain", 7))
    max_loss = stock_cfg.get("max_loss", default_cfg.get("max_loss", 8))
    buy_price_position = stock_cfg.get("buy_price")  # 持仓买入价

    # 获取数据
    data = fetch_stock_data(stock_code)
    if not data:
        return None

    current_price = data["current_price"]

    # 计算持仓盈亏
    position_pnl = None
    position_pnl_pct = None
    if buy_price_position and buy_price_position > 0:
        position_pnl = current_price - buy_price_position
        position_pnl_pct = (position_pnl / buy_price_position) * 100

    # 计算做T区间
    buy_price = round(current_price * (1 - target_gain / 100), 2)
    sell_price = round(current_price * (1 + target_gain / 100), 2)
    stop_loss = round(current_price * (1 - max_loss / 100), 2)

    # 均线位置判断
    ma_key = f"ma{ma_long}"
    ma_value = data.get(ma_key)

    if ma_value:
        if current_price > ma_value * 1.02:
            ma_position = "above"
            ma_tip = "价格高于均线，做T参考：高位出货，低位接回"
        elif current_price < ma_value * 0.98:
            ma_position = "below"
            ma_tip = "价格低于均线，做T参考：等待反弹再卖出"
        else:
            ma_position = "near"
            ma_tip = "价格位于均线附近，观望为主"
    else:
        ma_position = "unknown"
        ma_tip = "均线数据不足，无法判断"

    # 心理提醒生成
    psychology_tip = generate_psychology_tip(data, ma_position, target_gain)

    # 构建分析结果
    result = {
        "stock_code": stock_code,
        "name": data["name"],
        "current_price": current_price,
        "change_pct": data["change_pct"],
        "open": data["open"],
        "high": data["high"],
        "low": data["low"],
        "close_yesterday": data.get("close_yesterday"),
        "volume": data["volume"],
        "volume_ma5": data.get("volume_ma5"),
        "volume_ratio_5": data.get("volume_ratio_5"),
        "amount": data.get("amount"),
        "amplitude": data.get("amplitude"),
        "turnover": data.get("turnover"),
        "pe": data.get("pe"),
        "market_cap": data.get("market_cap"),
        "ma5": data.get("ma5"),
        "ma10": data.get("ma10"),
        "ma20": data.get("ma20"),
        "ma60": data.get("ma60"),
        "ma_position": ma_position,
        "ma_tip": ma_tip,
        "volatility_20d": data.get("volatility_20d"),
        "up_days": data.get("up_days", 0),

        # 技术指标
        "rsi_6": data.get("rsi_6"),
        "rsi_14": data.get("rsi_14"),
        "macd_dif": data.get("macd_dif"),
        "macd_dea": data.get("macd_dea"),
        "macd_histogram": data.get("macd_histogram"),
        "kdj_k": data.get("kdj_k"),
        "kdj_d": data.get("kdj_d"),
        "kdj_j": data.get("kdj_j"),
        "boll_upper": data.get("boll_upper"),
        "boll_middle": data.get("boll_middle"),
        "boll_lower": data.get("boll_lower"),
        "boll_position": data.get("boll_position"),

        "t_zone": {
            "ma_short": ma_short,
            "ma_long": ma_long,
            "target_gain": target_gain,
            "max_loss": max_loss,
            "buy_price": buy_price,
            "sell_price": sell_price,
            "stop_loss": stop_loss,
        },
        "psychology_tip": psychology_tip,
        "position": {
            "buy_price": buy_price_position,
            "pnl": position_pnl,
            "pnl_pct": position_pnl_pct,
        } if buy_price_position else None,
    }

    return result


def generate_psychology_tip(data: Dict, ma_position: str, target_gain: float) -> str:
    """生成心理提醒"""
    tips = []
    current_price = data["current_price"]

    # 检查波动率
    volatility = data.get("volatility_20d", 0)
    if volatility and volatility < target_gain * 0.5:
        tips.append(f"波动率过低({volatility}%)，不适合做T，学会空仓")

    # 检查均线位置
    if ma_position == "above":
        tips.append("当前价格在均线上方，注意追高风险")
    elif ma_position == "below":
        tips.append("当前价格在均线下方，耐心等待机会")

    # 检查连续上涨
    up_days = data.get("up_days", 0)
    if up_days >= 3:
        tips.append(f"已连涨{up_days}天，注意回调风险")

    # 基础提醒
    base_tips = [
        "宁可错过不要做错！",
        "小量资金，学会空仓要比亏钱好",
        "不要情绪化交易，严格执行计划"
    ]

    # 组合提醒
    if not tips:
        return base_tips[2]
    else:
        return " | ".join(tips) + " | " + base_tips[0]


if __name__ == "__main__":
    # 测试
    result = analyze_stock("600519")
    if result:
        print(f"分析结果: {result['name']}")
        print(f"当前价: {result['current_price']}")
        print(f"做T区间: 买入 {result['t_zone']['buy_price']}, 卖出 {result['t_zone']['sell_price']}")
        print(f"止损: {result['t_zone']['stop_loss']}")
    else:
        print("分析失败")
