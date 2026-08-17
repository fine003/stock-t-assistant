"""
技术指标计算模块
从MySQL读取历史数据，计算各种技术指标
"""
import statistics
from typing import Dict, List, Optional
from core.database import get_db


def calculate_all_indicators(code: str, days: int = 60) -> Dict:
    """
    计算股票的所有技术指标

    参数:
        code: 股票代码
        days: 需要的历史数据天数

    返回:
    {
        "ma5": float,
        "ma10": float,
        "ma20": float,
        "ma60": float,
        "avg_volume_5": float,
        "avg_volume_10": float,
        "avg_volume_20": float,
        "volume_ratio_5": float,
        "volume_ratio_10": float,
        "volume_ratio_20": float,
        "up_days": int,
        "deviation_ma20_pct": float,
        "volatility_20d": float,
        "rsi_6": float,
        "rsi_14": float,
        "macd_dif": float,
        "macd_dea": float,
        "macd_histogram": float,
        "kdj_k": float,
        "kdj_d": float,
        "kdj_j": float,
        "boll_upper": float,
        "boll_middle": float,
        "boll_lower": float,
        "boll_position": str,
        "data_sufficient": bool
    }
    """
    # 从数据库获取历史数据
    try:
        db = get_db()
        if not db.connect():
            print(f"❌ 数据库连接失败")
            return create_empty_indicators()

        # 获取足够的历史数据（需要60天计算各种指标）
        history = db.get_history(code, days + 20)  # 多获取一些以确保有足够数据
        db.close()

        if not history or len(history) < 20:
            print(f"⚠️ {code} 历史数据不足 {len(history) if history else 0} 天")
            return create_empty_indicators()

    except Exception as e:
        print(f"❌ 获取历史数据失败: {e}")
        return create_empty_indicators()

    # 按日期正序排列（最旧的在前，最新的在后）
    history = sorted(history, key=lambda x: x['date'])

    # 检查数据是否足够
    data_sufficient = len(history) >= 20

    # 提取各项数据（转换为float避免Decimal计算问题）
    closes = [float(h['close']) for h in history if h.get('close')]
    highs = [float(h['high']) for h in history if h.get('high')]
    lows = [float(h['low']) for h in history if h.get('low')]
    volumes = [int(h['volume']) for h in history if h.get('volume')]

    if not closes or len(closes) < 20:
        return create_empty_indicators()

    # 计算各项指标
    result = {
        "data_sufficient": data_sufficient
    }

    # ===== 均线计算 =====
    if len(closes) >= 5:
        result["ma5"] = round(sum(closes[-5:]) / 5, 2)
    else:
        result["ma5"] = None

    if len(closes) >= 10:
        result["ma10"] = round(sum(closes[-10:]) / 10, 2)
    else:
        result["ma10"] = None

    if len(closes) >= 20:
        result["ma20"] = round(sum(closes[-20:]) / 20, 2)
    else:
        result["ma20"] = None

    if len(closes) >= 60:
        result["ma60"] = round(sum(closes[-60:]) / 60, 2)
    else:
        result["ma60"] = None

    # ===== 均线偏离 =====
    if result["ma20"] and closes[-1]:
        result["deviation_ma20_pct"] = round((closes[-1] - result["ma20"]) / result["ma20"] * 100, 2)
    else:
        result["deviation_ma20_pct"] = None

    # ===== 成交量相关 =====
    # 前5日平均成交量（不包含今日）
    if len(volumes) >= 6:
        result["avg_volume_5"] = round(sum(volumes[-6:-1]) / 5, 0)
    else:
        result["avg_volume_5"] = None

    if len(volumes) >= 11:
        result["avg_volume_10"] = round(sum(volumes[-11:-1]) / 10, 0)
    else:
        result["avg_volume_10"] = None

    if len(volumes) >= 21:
        result["avg_volume_20"] = round(sum(volumes[-21:-1]) / 20, 0)
    else:
        result["avg_volume_20"] = None

    # ===== 今日量比 =====
    # 今日量比 = 今日成交量 / 前5日平均成交量（不包含今日）
    if len(volumes) >= 6 and result["avg_volume_5"] and result["avg_volume_5"] > 0:
        result["volume_ratio_5"] = round(volumes[-1] / result["avg_volume_5"], 2)
    else:
        result["volume_ratio_5"] = None

    if len(volumes) >= 11 and result["avg_volume_10"] and result["avg_volume_10"] > 0:
        result["volume_ratio_10"] = round(volumes[-1] / result["avg_volume_10"], 2)
    else:
        result["volume_ratio_10"] = None

    if len(volumes) >= 21 and result["avg_volume_20"] and result["avg_volume_20"] > 0:
        result["volume_ratio_20"] = round(volumes[-1] / result["avg_volume_20"], 2)
    else:
        result["volume_ratio_20"] = None

    # ===== 今日量比 vs 昨日 =====
    # 今日成交量 / 昨日成交量
    if len(volumes) >= 2 and volumes[-2] > 0:
        result["volume_ratio_vs_prev"] = round(volumes[-1] / volumes[-2], 2)
    else:
        result["volume_ratio_vs_prev"] = None

    # ===== 今日量比 vs 20日最高量 =====
    # 今日成交量 / 近20日最高成交量
    if len(volumes) >= 2 and volumes[-20:]:
        max_vol_20 = max(volumes[-20:])
        if max_vol_20 > 0:
            result["volume_ratio_vs_high20"] = round(volumes[-1] / max_vol_20, 2)
        else:
            result["volume_ratio_vs_high20"] = None
    else:
        result["volume_ratio_vs_high20"] = None

    # ===== 连续上涨天数 =====
    result["up_days"] = calculate_up_days(closes)

    # ===== 波动率 =====
    if len(closes) >= 20:
        returns = [(closes[i] - closes[i-1]) / closes[i-1] for i in range(1, min(21, len(closes))) if closes[i-1] != 0]
        if len(returns) > 1:
            result["volatility_20d"] = round(statistics.stdev(returns) * 100, 2)
        else:
            result["volatility_20d"] = None
    else:
        result["volatility_20d"] = None

    # ===== RSI =====
    if len(closes) >= 7:
        result["rsi_6"] = calculate_rsi(closes, 6)
    else:
        result["rsi_6"] = None

    if len(closes) >= 15:
        result["rsi_14"] = calculate_rsi(closes, 14)
    else:
        result["rsi_14"] = None

    # ===== MACD =====
    if len(closes) >= 34:
        macd = calculate_macd(closes)
        result["macd_dif"] = macd.get("dif")
        result["macd_dea"] = macd.get("dea")
        result["macd_histogram"] = macd.get("histogram")
    else:
        result["macd_dif"] = None
        result["macd_dea"] = None
        result["macd_histogram"] = None

    # ===== 顶背离检测 =====
    # 需要至少20天数据来检测背离
    if len(closes) >= 20:
        # 检测MACD顶背离：价格创新高，但DIF没有创新高
        macd_div = detect_bearish_divergence(closes, result.get("macd_dif"))
        result["macd_bearish_divergence"] = macd_div.get("detected", False)
        result["macd_divergence_info"] = macd_div  # 存储详细信息

        # 检测RSI顶背离：价格创新高，但RSI没有创新高
        rsi_div = detect_rsi_bearish_divergence(closes, result.get("rsi_14"))
        result["rsi_bearish_divergence"] = rsi_div.get("detected", False)
        result["rsi_divergence_info"] = rsi_div  # 存储详细信息
    else:
        result["macd_bearish_divergence"] = False
        result["rsi_bearish_divergence"] = False
        result["macd_divergence_info"] = {}
        result["rsi_divergence_info"] = {}

    # ===== KDJ =====
    if len(closes) >= 9 and len(highs) >= 9 and len(lows) >= 9:
        kdj = calculate_kdj(highs, lows, closes)
        result["kdj_k"] = kdj.get("k")
        result["kdj_d"] = kdj.get("d")
        result["kdj_j"] = kdj.get("j")
    else:
        result["kdj_k"] = None
        result["kdj_d"] = None
        result["kdj_j"] = None

    # ===== 布林带 =====
    if len(closes) >= 20:
        boll = calculate_boll(closes)
        result["boll_upper"] = boll.get("upper")
        result["boll_middle"] = boll.get("middle")
        result["boll_lower"] = boll.get("lower")
        result["boll_position"] = boll.get("position")
    else:
        result["boll_upper"] = None
        result["boll_middle"] = None
        result["boll_lower"] = None
        result["boll_position"] = None

    return result


def create_empty_indicators() -> Dict:
    """创建空的指标字典"""
    return {
        "ma5": None,
        "ma10": None,
        "ma20": None,
        "ma60": None,
        "avg_volume_5": None,
        "avg_volume_10": None,
        "avg_volume_20": None,
        "volume_ratio_5": None,
        "volume_ratio_10": None,
        "volume_ratio_20": None,
        "volume_ratio_vs_prev": None,
        "volume_ratio_vs_high20": None,
        "up_days": 0,
        "deviation_ma20_pct": None,
        "volatility_20d": None,
        "rsi_6": None,
        "rsi_14": None,
        "macd_dif": None,
        "macd_dea": None,
        "macd_histogram": None,
        "macd_bearish_divergence": False,
        "macd_divergence_info": {},
        "rsi_bearish_divergence": False,
        "rsi_divergence_info": {},
        "kdj_k": None,
        "kdj_d": None,
        "kdj_j": None,
        "boll_upper": None,
        "boll_middle": None,
        "boll_lower": None,
        "boll_position": None,
        "data_sufficient": False
    }


def calculate_up_days(closes: List[float]) -> int:
    """计算连续上涨天数"""
    if not closes or len(closes) < 2:
        return 0

    up_days = 0
    for i in range(len(closes) - 1, 0, -1):
        if closes[i] > closes[i - 1]:
            up_days += 1
        else:
            break

    return up_days


def calculate_rsi(closes: List[float], period: int = 6) -> Optional[float]:
    """计算RSI指标"""
    if len(closes) < period + 1:
        return None

    gains = []
    losses = []

    for i in range(1, len(closes)):
        change = closes[i] - closes[i - 1]
        if change > 0:
            gains.append(change)
            losses.append(0)
        else:
            gains.append(0)
            losses.append(abs(change))

    # 使用指定周期的数据
    recent_gains = gains[-period:]
    recent_losses = losses[-period:]

    avg_gain = sum(recent_gains) / period
    avg_loss = sum(recent_losses) / period

    if avg_loss == 0:
        return 100.0

    rs = avg_gain / avg_loss
    rsi = 100 - (100 / (1 + rs))

    return round(rsi, 2)


def calculate_macd(closes: List[float], fast: int = 12, slow: int = 26, signal: int = 9) -> Dict:
    """计算MACD指标"""
    if len(closes) < slow + signal:
        return {"dif": None, "dea": None, "histogram": None}

    # 计算EMA
    def calc_ema(data: List[float], period: int) -> List[float]:
        if len(data) < period:
            return []

        multiplier = 2 / (period + 1)
        ema = [sum(data[:period]) / period]

        for i in range(period, len(data)):
            ema.append((data[i] - ema[-1]) * multiplier + ema[-1])

        return ema

    ema_fast = calc_ema(closes, fast)
    ema_slow = calc_ema(closes, slow)

    if not ema_fast or not ema_slow:
        return {"dif": None, "dea": None, "histogram": None}

    # DIF = EMA12 - EMA26
    diff = len(ema_fast) - len(ema_slow)
    dif = []
    for i in range(len(ema_slow)):
        idx = i + diff
        if idx < len(ema_fast):
            dif.append(ema_fast[idx] - ema_slow[i])

    if not dif:
        return {"dif": None, "dea": None, "histogram": None}

    # DEA = DIF的9日EMA
    dea = calc_ema(dif, signal)

    if not dea:
        return {"dif": None, "dea": None, "histogram": None}

    # 柱状图 = (DIF - DEA) * 2
    diff_dea = len(dea) - len(dif)
    histogram = []
    for i in range(len(dif)):
        idx = i + diff_dea
        if idx < len(dea):
            histogram.append((dif[i] - dea[idx]) * 2)

    return {
        "dif": round(dif[-1], 4) if dif else None,
        "dea": round(dea[-1], 4) if dea else None,
        "histogram": round(histogram[-1], 4) if histogram else None
    }


def calculate_kdj(highs: List[float], lows: List[float], closes: List[float], period: int = 9) -> Dict:
    """计算KDJ指标"""
    if len(closes) < period or len(highs) < period or len(lows) < period:
        return {"k": None, "d": None, "j": None}

    # 计算RSV
    rsv = []
    for i in range(period - 1, len(closes)):
        high_n = max(highs[i - period + 1:i + 1])
        low_n = min(lows[i - period + 1:i + 1])

        if high_n == low_n:
            rsv.append(50)
        else:
            rsv.append((closes[i] - low_n) / (high_n - low_n) * 100)

    if not rsv:
        return {"k": None, "d": None, "j": None}

    # 计算K、D值
    k_values = [50]
    d_values = [50]

    for i in range(1, len(rsv)):
        k = 2/3 * k_values[-1] + 1/3 * rsv[i]
        d = 2/3 * d_values[-1] + 1/3 * k
        k_values.append(k)
        d_values.append(k)

    j_values = [3 * k - 2 * d for k, d in zip(k_values, d_values)]

    return {
        "k": round(k_values[-1], 2),
        "d": round(d_values[-1], 2),
        "j": round(j_values[-1], 2)
    }


def calculate_boll(closes: List[float], period: int = 20, std_dev: int = 2) -> Dict:
    """计算布林带指标"""
    if len(closes) < period:
        return {"upper": None, "middle": None, "lower": None, "position": None}

    # 中轨
    middle = sum(closes[-period:]) / period

    # 标准差
    std = statistics.stdev(closes[-period:])

    # 上轨和下轨
    upper = middle + std_dev * std
    lower = middle - std_dev * std

    # 当前位置
    current_price = closes[-1]
    if current_price > upper:
        position = "above"
    elif current_price < lower:
        position = "below"
    elif current_price > middle:
        position = "upper_half"
    else:
        position = "lower_half"

    return {
        "upper": round(upper, 2),
        "middle": round(middle, 2),
        "lower": round(lower, 2),
        "position": position
    }


def detect_bearish_divergence(closes: List[float], macd_dif: Optional[float]) -> dict:
    """
    检测MACD顶背离
    条件：价格创20日新高，但MACD DIF没有创新高
    返回: {"detected": bool, "price_high_now": float, "price_high_prev": float, "dif_now": float, "dif_prev": float}
    """
    result = {
        "detected": False,
        "price_high_now": None,
        "price_high_prev": None,
        "dif_now": None,
        "dif_prev": None
    }

    if not macd_dif or len(closes) < 20:
        return result

    # 最近20天
    recent_closes = closes[-20:]

    # 找最高价位置
    max_price = max(recent_closes)
    max_price_idx = recent_closes.index(max_price)

    # 最近5天是否包含最高价（接近最高点）
    if max_price_idx < 15:  # 最高价在15天前以上，不算创新高
        return result

    # 价格创新高（最近5天有最高价）
    # 计算前期高点（20日前的最高价）
    prev_closes = closes[-25:-5] if len(closes) >= 25 else closes[:-5]
    price_high_prev = max(prev_closes) if prev_closes else None

    result["price_high_now"] = round(max_price, 2)
    if price_high_prev:
        result["price_high_prev"] = round(price_high_prev, 2)

    # 计算DIF对比
    # 重新计算近期DIF
    recent_dif_values = []
    for i in range(max(0, len(closes)-25), len(closes)-10):
        if i >= 12:
            ema12 = sum(closes[i-12:i]) / 12
            ema26 = sum(closes[i-26:i]) / 26 if i >= 26 else closes[i]
            dif = ema12 - ema26
            recent_dif_values.append(dif)

    if recent_dif_values:
        # 最近DIF
        avg_recent_dif = sum(recent_dif_values[-5:]) / 5 if len(recent_dif_values) >= 5 else recent_dif_values[-1]
        # 前期DIF高点
        max_dif = max(recent_dif_values[:-5]) if len(recent_dif_values) > 5 else max(recent_dif_values)

        result["dif_now"] = round(avg_recent_dif, 4)
        result["dif_prev"] = round(max_dif, 4)

        if max_price_idx >= 15 and avg_recent_dif < max_dif * 0.9:  # 低于前期高点的90%
            result["detected"] = True

    return result


def detect_rsi_bearish_divergence(closes: List[float], rsi: Optional[float]) -> dict:
    """
    检测RSI顶背离
    条件：价格创20日新高，但RSI没有创新高
    返回: {"detected": bool, "price_high_now": float, "price_high_prev": float, "rsi_now": float, "rsi_prev": float}
    """
    result = {
        "detected": False,
        "price_high_now": None,
        "price_high_prev": None,
        "rsi_now": None,
        "rsi_prev": None
    }

    if not rsi or len(closes) < 20:
        return result

    # 最近20天
    recent_closes = closes[-20:]

    # 找最高价位置
    max_price = max(recent_closes)
    max_price_idx = recent_closes.index(max_price)

    # 最近5天是否包含最高价
    if max_price_idx < 15:
        return result

    # 前期高点
    prev_closes = closes[-25:-5] if len(closes) >= 25 else closes[:-5]
    price_high_prev = max(prev_closes) if prev_closes else None

    result["price_high_now"] = round(max_price, 2)
    if price_high_prev:
        result["price_high_prev"] = round(price_high_prev, 2)

    # 计算前期RSI
    rsi_values = []
    for i in range(max(0, len(closes)-25), len(closes)-10):
        if i >= 14:
            gains = []
            losses = []
            for j in range(i-14, i):
                change = closes[j+1] - closes[j]
                if change > 0:
                    gains.append(change)
                    losses.append(0)
                else:
                    gains.append(0)
                    losses.append(abs(change))
            avg_gain = sum(gains) / 14
            avg_loss = sum(losses) / 14
            if avg_loss == 0:
                rsi_values.append(100)
            else:
                rs = avg_gain / avg_loss
                rsi_values.append(100 - (100 / (1 + rs)))

    if rsi_values:
        result["rsi_now"] = round(rsi, 2)
        max_rsi = max(rsi_values[:-5]) if len(rsi_values) > 5 else max(rsi_values)
        result["rsi_prev"] = round(max_rsi, 2)

        if max_price_idx >= 15 and rsi < max_rsi * 0.95:  # RSI低于前期高点的95%
            result["detected"] = True

    return result


if __name__ == "__main__":
    # 测试指标计算
    print("=== 测试技术指标计算 ===")

    # 先确保有数据
    from core.history_fetcher import fetch_and_save
    fetch_and_save("00700", 60)

    # 计算指标
    indicators = calculate_all_indicators("00700", 60)

    print(f"\ndata_sufficient: {indicators.get('data_sufficient')}")
    print(f"\n均线:")
    print(f"  MA5: {indicators.get('ma5')}")
    print(f"  MA10: {indicators.get('ma10')}")
    print(f"  MA20: {indicators.get('ma20')}")
    print(f"  MA60: {indicators.get('ma60')}")

    print(f"\n成交量:")
    print(f"  前5日均量: {indicators.get('avg_volume_5')}")
    print(f"  今日量比: {indicators.get('volume_ratio_5')}")

    print(f"\n其他:")
    print(f"  连续上涨: {indicators.get('up_days')} 天")
    print(f"  偏离MA20: {indicators.get('deviation_ma20_pct')}%")
    print(f"  波动率: {indicators.get('volatility_20d')}%")
    print(f"  RSI(6): {indicators.get('rsi_6')}")
    print(f"  RSI(14): {indicators.get('rsi_14')}")
