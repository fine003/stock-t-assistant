"""
股票数据获取模块 - 重构版
保留实时行情获取，删除假均线，改用MySQL历史数据计算指标
"""
import requests
from typing import Dict, Any, Optional
from datetime import datetime

from core.database import get_db
from core.history_fetcher import fetch_and_save
from core.indicators import calculate_all_indicators


def fetch_stock_data(stock_code: str, retries: int = 3) -> Optional[Dict[str, Any]]:
    """
    获取股票实时和历史数据

    流程：
    1. 获取实时行情
    2. 从MySQL读取历史数据
    3. 如果历史数据不足，调用history_fetcher补数据
    4. 将今日实时数据写入MySQL
    5. 调用indicators.py计算指标
    6. 返回完整数据

    Args:
        stock_code: 股票代码，如 "00700"（港股）

    Returns:
        包含股票数据的字典
    """
    last_error = None

    for attempt in range(retries):
        try:
            return _fetch_data(stock_code)
        except Exception as e:
            last_error = e
            if attempt < retries - 1:
                import time
                time.sleep(1)
                continue
            else:
                print(f"获取数据失败 (尝试{retries}次): {last_error}")
                return None

    return None


def _fetch_data(stock_code: str) -> Dict[str, Any]:
    """
    获取数据的主流程
    支持港股 (5位数字) 和美股 (字母代码)
    """
    # 判断市场类型
    stock_code_clean = stock_code.upper()
    is_hk = len(stock_code_clean) == 5 and stock_code_clean.isdigit()
    is_us = stock_code_clean.isalpha() and 1 <= len(stock_code_clean) <= 5

    if not is_hk and not is_us:
        print(f"暂不支持该代码格式: {stock_code}")
        return None

    # 1. 获取实时行情
    realtime_data = _fetch_realtime(stock_code)
    if not realtime_data:
        return None

    # 2. 从MySQL获取历史数据并计算指标
    indicators = _get_indicators_from_db(stock_code)

    # 3. 构建返回数据
    result = {
        "stock_code": stock_code,
        "name": realtime_data["name"],
        "current_price": realtime_data["current_price"],
        "change_pct": realtime_data["change_pct"],
        "open": realtime_data["open"],
        "high": realtime_data["high"],
        "low": realtime_data["low"],
        "volume": realtime_data["volume"],
        "amount": realtime_data["amount"],
        "turnover": realtime_data.get("turnover"),
        "close_yesterday": realtime_data["prev_close"],
        "daily_amount": realtime_data["amount"],

        # 技术指标（来自MySQL计算）
        "ma5": indicators.get("ma5"),
        "ma10": indicators.get("ma10"),
        "ma20": indicators.get("ma20"),
        "ma60": indicators.get("ma60"),
        "up_days": indicators.get("up_days", 0),
        "volatility_20d": indicators.get("volatility_20d"),
        "deviation_ma20_pct": indicators.get("deviation_ma20_pct"),

        # 量能指标
        "avg_volume_5": indicators.get("avg_volume_5"),
        "avg_volume_10": indicators.get("avg_volume_10"),
        "avg_volume_20": indicators.get("avg_volume_20"),
        "volume_ratio_5": indicators.get("volume_ratio_5"),
        "volume_ratio_10": indicators.get("volume_ratio_10"),
        "volume_ratio_20": indicators.get("volume_ratio_20"),
        "volume_ratio_vs_prev": indicators.get("volume_ratio_vs_prev"),
        "volume_ratio_vs_high20": indicators.get("volume_ratio_vs_high20"),

        # 背离指标
        "macd_bearish_divergence": indicators.get("macd_bearish_divergence", False),
        "macd_divergence_info": indicators.get("macd_divergence_info", {}),
        "rsi_bearish_divergence": indicators.get("rsi_bearish_divergence", False),
        "rsi_divergence_info": indicators.get("rsi_divergence_info", {}),

        # 其他技术指标
        "rsi_6": indicators.get("rsi_6"),
        "rsi_14": indicators.get("rsi_14"),
        "macd_dif": indicators.get("macd_dif"),
        "macd_dea": indicators.get("macd_dea"),
        "macd_histogram": indicators.get("macd_histogram"),
        "kdj_k": indicators.get("kdj_k"),
        "kdj_d": indicators.get("kdj_d"),
        "kdj_j": indicators.get("kdj_j"),
        "boll_upper": indicators.get("boll_upper"),
        "boll_middle": indicators.get("boll_middle"),
        "boll_lower": indicators.get("boll_lower"),
        "boll_position": indicators.get("boll_position"),

        # 数据状态
        "data_sufficient": indicators.get("data_sufficient", False),
    }

    # 4. 将今日实时数据写入MySQL
    _save_today_data(stock_code, realtime_data, indicators)

    return result


def _fetch_realtime(stock_code: str) -> Optional[Dict]:
    """
    获取实时行情数据
    支持港股 (5位数字) 和美股 (字母代码)
    """
    stock_code_upper = stock_code.upper()
    if stock_code_upper.isalpha():
        # 美股
        symbol = f"us{stock_code_upper}"
    else:
        # 港股
        symbol = f"hk{stock_code}"

    url = f"https://qt.gtimg.cn/q={symbol}"

    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
    }

    response = requests.get(url, headers=headers, timeout=10)
    response.raise_for_status()

    data = response.text
    if not data or data == 'null':
        print(f"未找到股票: {stock_code}")
        return None

    # 解析返回数据
    quote = data.split('~')
    if len(quote) < 10:
        print(f"数据解析失败: {stock_code}")
        return None

    # 港股格式解析
    # 1: 名称, 2: 代码, 3: 当前价, 4: 昨收, 5: 开盘, 6: 成交量, 9: 最高, 10: 最低
    # 37: 成交额, 39: 换手率, 43: 量比
    name = quote[1] if quote[1] else stock_code
    current_price = _safe_float(quote[3])
    prev_close = _safe_float(quote[4])
    open_price = _safe_float(quote[5])
    volume = _safe_float(quote[6])
    high = _safe_float(quote[9])
    low = _safe_float(quote[10])
    amount = _safe_float(quote[37]) if len(quote) > 37 else 0
    turnover = _safe_float(quote[39]) if len(quote) > 39 else None

    # 如果低/高价为空，使用开盘价/当前价
    if not low:
        low = open_price or current_price
    if not high:
        high = current_price

    # 涨跌幅
    change_pct = ((current_price - prev_close) / prev_close) * 100 if prev_close else 0

    return {
        "name": name,
        "current_price": current_price,
        "prev_close": prev_close,
        "open": open_price,
        "high": high,
        "low": low,
        "volume": volume,
        "amount": amount,
        "turnover": turnover,
        "change_pct": round(change_pct, 2)
    }


def _get_indicators_from_db(stock_code: str) -> Dict:
    """
    从MySQL获取历史数据并计算指标
    如果数据不足，尝试补数据
    """
    try:
        db = get_db()
        if not db.connect():
            return _empty_indicators()

        # 检查有多少历史数据
        data_count = db.get_data_count(stock_code)

        if data_count < 20:
            # 历史数据不足，尝试获取
            print(f"   {stock_code} 历史数据不足({data_count}条)，正在补数据...")
            db.close()

            # 尝试获取60天历史数据
            data = fetch_and_save(stock_code, 60)
            if not data:
                return _empty_indicators()

            # 重新连接获取
            db = get_db()
            if not db.connect():
                return _empty_indicators()

        # 计算指标
        indicators = calculate_all_indicators(stock_code, 60)

        db.close()
        return indicators

    except Exception as e:
        print(f"   获取历史数据失败: {e}")
        return _empty_indicators()


def _empty_indicators() -> Dict:
    """返回空的指标字典"""
    return {
        "ma5": None,
        "ma10": None,
        "ma20": None,
        "ma60": None,
        "up_days": 0,
        "volatility_20d": None,
        "avg_volume_5": None,
        "avg_volume_10": None,
        "avg_volume_20": None,
        "volume_ratio_5": None,
        "volume_ratio_10": None,
        "volume_ratio_20": None,
        "rsi_6": None,
        "rsi_14": None,
        "macd_dif": None,
        "macd_dea": None,
        "macd_histogram": None,
        "kdj_k": None,
        "kdj_d": None,
        "kdj_j": None,
        "boll_upper": None,
        "boll_middle": None,
        "boll_lower": None,
        "boll_position": None,
        "data_sufficient": False
    }


def _save_today_data(stock_code: str, realtime_data: Dict, indicators: Dict):
    """
    将今日实时数据保存到MySQL
    """
    try:
        db = get_db()
        if not db.connect():
            return

        db.create_database_if_not_exists()
        db.create_table_if_not_exists()

        # 获取今日日期
        today = datetime.now().strftime('%Y-%m-%d')

        # 检查是否已有今日数据
        if db.has_data(stock_code, today):
            db.close()
            return

        # 插入今日数据
        change_pct = realtime_data.get("change_pct", 0)

        db.insert_daily_data(
            code=stock_code,
            trade_date=today,
            open_price=realtime_data.get("open", 0),
            high=realtime_data.get("high", 0),
            low=realtime_data.get("low", 0),
            close=realtime_data.get("current_price", 0),
            volume=int(realtime_data.get("volume", 0)),
            amount=realtime_data.get("amount", 0),
            change_pct=change_pct,
            name=realtime_data.get("name", "")
        )

        db.close()

    except Exception as e:
        print(f"   保存今日数据失败: {e}")


def _safe_float(s) -> float:
    """安全转换为浮点数"""
    try:
        return float(s) if s and s.strip() else 0
    except:
        return 0


if __name__ == "__main__":
    # 测试
    print("=== 测试重构后的fetcher ===")

    data = fetch_stock_data("00700")
    if data:
        print(f"\n股票: {data['name']}")
        print(f"当前价: {data['current_price']}")
        print(f"涨跌幅: {data['change_pct']}%")
        print(f"\n均线:")
        print(f"  MA5: {data.get('ma5')}")
        print(f"  MA10: {data.get('ma10')}")
        print(f"  MA20: {data.get('ma20')}")
        print(f"\n量比:")
        print(f"  今日量比: {data.get('volume_ratio_5')}")
        print(f"  前5日均量: {data.get('avg_volume_5')}")
        print(f"\n数据充足: {data.get('data_sufficient')}")
