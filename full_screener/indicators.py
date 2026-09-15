"""
技术指标计算模块（纯函数版）
输入：K 线列表 [{open, high, low, close, volume, ...}, ...]（按日期正序）
输出：完整指标 dict + 量价关系信号
不依赖 MySQL / akshare，可独立运行
"""
import statistics
from typing import List, Dict, Optional


def _ema(values: List[float], period: int) -> List[float]:
    """指数移动平均"""
    if len(values) < period:
        return []
    k = 2 / (period + 1)
    out = [sum(values[:period]) / period]
    for v in values[period:]:
        out.append(v * k + out[-1] * (1 - k))
    return out


def calc_ma(closes: List[float], period: int) -> Optional[float]:
    """简单移动平均"""
    if len(closes) < period:
        return None
    return round(sum(closes[-period:]) / period, 3)


def calc_rsi(closes: List[float], period: int = 14) -> Optional[float]:
    """RSI（简单平均法）"""
    if len(closes) < period + 1:
        return None
    gains, losses = [], []
    for i in range(1, len(closes)):
        chg = closes[i] - closes[i - 1]
        gains.append(max(chg, 0))
        losses.append(max(-chg, 0))
    avg_gain = sum(gains[-period:]) / period
    avg_loss = sum(losses[-period:]) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return round(100 - 100 / (1 + rs), 2)


def calc_macd(closes: List[float], fast=12, slow=26, signal=9) -> Dict:
    """MACD：返回 dif/dea/hist（柱=2*(dif-dea)）"""
    if len(closes) < slow + signal:
        return {"dif": None, "dea": None, "hist": None}
    ema_fast = _ema(closes, fast)
    ema_slow = _ema(closes, slow)
    # 对齐：ema_fast 比 ema_slow 长 (slow-fast) 个元素
    offset = len(ema_fast) - len(ema_slow)
    dif = [ema_fast[i + offset] - ema_slow[i] for i in range(len(ema_slow))]
    dea = _ema(dif, signal)
    if not dea:
        return {"dif": None, "dea": None, "hist": None}
    d_offset = len(dif) - len(dea)
    hist = [(dif[i] - dea[i - d_offset]) * 2 for i in range(d_offset, len(dif))]
    return {
        "dif": round(dif[-1], 4),
        "dea": round(dea[-1], 4),
        "hist": round(hist[-1], 4),
    }


def calc_kdj(highs: List[float], lows: List[float], closes: List[float], period=9) -> Dict:
    """KDJ"""
    if len(closes) < period:
        return {"k": None, "d": None, "j": None}
    k, d = 50.0, 50.0
    for i in range(period - 1, len(closes)):
        hn = max(highs[i - period + 1:i + 1])
        ln = min(lows[i - period + 1:i + 1])
        rsv = 50.0 if hn == ln else (closes[i] - ln) / (hn - ln) * 100
        k = 2 / 3 * k + 1 / 3 * rsv
        d = 2 / 3 * d + 1 / 3 * k
    j = 3 * k - 2 * d
    return {"k": round(k, 2), "d": round(d, 2), "j": round(j, 2)}


def calc_boll(closes: List[float], period=20, k=2) -> Dict:
    """布林带"""
    if len(closes) < period:
        return {"upper": None, "middle": None, "lower": None, "position": None}
    middle = sum(closes[-period:]) / period
    std = statistics.stdev(closes[-period:])
    upper = middle + k * std
    lower = middle - k * std
    price = closes[-1]
    if price > upper:
        position = "above"
    elif price < lower:
        position = "below"
    elif price >= middle:
        position = "upper_half"
    else:
        position = "lower_half"
    return {
        "upper": round(upper, 3), "middle": round(middle, 3),
        "lower": round(lower, 3), "position": position,
    }


def _up_days(closes: List[float]) -> int:
    """连续上涨天数"""
    n = 0
    for i in range(len(closes) - 1, 0, -1):
        if closes[i] > closes[i - 1]:
            n += 1
        else:
            break
    return n


def _bearish_divergence(closes: List[float]) -> Dict:
    """
    顶背离检测（简化版）：
    近 20 日价格创出新高，但近 5 日 RSI 均值 < 前 15 日 RSI 高点的 0.95 倍
    """
    if len(closes) < 25:
        return {"macd_div": False, "rsi_div": False}
    recent = closes[-20:]
    high_idx = recent.index(max(recent))
    if high_idx < 15:  # 最高价不在最近5天
        return {"macd_div": False, "rsi_div": False}
    # 近5日 RSI 均值 vs 前15日 RSI 高点
    rsi_now = calc_rsi(closes, 14)
    rsi_recent = calc_rsi(closes[:-5], 14)
    rsi_prev_high = rsi_recent  # 简化：用前移5天的 RSI 代表前期
    return {
        "macd_div": False,  # MACD 顶背离需更长序列，这里用 RSI 近似
        "rsi_div": bool(rsi_now and rsi_prev_high and rsi_now < rsi_prev_high * 0.95),
    }


def calc_all(klines: List[Dict]) -> Dict:
    """
    主入口：输入 K 线列表，输出完整指标 + 量价关系信号

    返回字段（部分）：
        ma5/ma10/ma20/ma60, price, prev_close, change_pct
        volume_ratio_5, volume_ratio_vs_prev, volume_ratio_vs_high20
        rsi_6, rsi_14, macd_dif/dea/hist, kdj_k/d/j, boll_*
        up_days, deviation_ma20_pct
        ma_bullish（均线多头排列）, volume_price_healthy（涨放量跌缩量）
        volume_price_divergence（价涨量缩背离）, rsi_bearish_divergence
    """
    if not klines or len(klines) < 20:
        return {"data_sufficient": False}

    closes = [float(k["close"]) for k in klines]
    highs = [float(k["high"]) for k in klines]
    lows = [float(k["low"]) for k in klines]
    volumes = [float(k.get("volume") or 0) for k in klines]

    r = {"data_sufficient": True}
    r["price"] = closes[-1]
    r["prev_close"] = closes[-2] if len(closes) >= 2 else None

    # 均线
    for p in [5, 10, 20, 60]:
        r[f"ma{p}"] = calc_ma(closes, p)

    # 均线偏离
    ma20 = r["ma20"]
    r["deviation_ma20_pct"] = round((closes[-1] - ma20) / ma20 * 100, 2) if ma20 else None

    # 均线多头排列
    r["ma_bullish"] = bool(
        r["ma5"] and r["ma10"] and r["ma20"] and
        r["ma5"] >= r["ma10"] >= r["ma20"]
    )

    # 成交量（量比 / 倍量 / 地量）
    if len(volumes) >= 6:
        avg5 = sum(volumes[-6:-1]) / 5
        r["volume_ratio_5"] = round(volumes[-1] / avg5, 2) if avg5 > 0 else None
    else:
        r["volume_ratio_5"] = None
    if len(volumes) >= 2 and volumes[-2] > 0:
        r["volume_ratio_vs_prev"] = round(volumes[-1] / volumes[-2], 2)
    else:
        r["volume_ratio_vs_prev"] = None
    if len(volumes) >= 20:
        max20 = max(volumes[-20:])
        r["volume_ratio_vs_high20"] = round(volumes[-1] / max20, 2) if max20 > 0 else None
    else:
        r["volume_ratio_vs_high20"] = None

    # 量价关系
    # 涨放量跌缩量（健康）：近5日上涨日平均量 > 下跌日平均量
    up_vols = [volumes[i] for i in range(1, len(closes)) if closes[i] > closes[i - 1]][-5:]
    down_vols = [volumes[i] for i in range(1, len(closes)) if closes[i] < closes[i - 1]][-5:]
    r["volume_price_healthy"] = bool(
        up_vols and down_vols and sum(up_vols) / len(up_vols) > sum(down_vols) / len(down_vols)
    )
    # 价涨量缩背离：今日收涨但量 < 昨日量 且 < 5日均量
    r["volume_price_divergence"] = bool(
        closes[-1] > closes[-2] and r["volume_ratio_vs_prev"] and
        r["volume_ratio_vs_prev"] < 1.0 and r["volume_ratio_5"] and r["volume_ratio_5"] < 1.0
    )

    # RSI
    r["rsi_6"] = calc_rsi(closes, 6)
    r["rsi_14"] = calc_rsi(closes, 14)

    # MACD
    macd = calc_macd(closes)
    r["macd_dif"], r["macd_dea"], r["macd_hist"] = macd["dif"], macd["dea"], macd["hist"]

    # KDJ / BOLL
    kdj = calc_kdj(highs, lows, closes)
    r.update({"kdj_k": kdj["k"], "kdj_d": kdj["d"], "kdj_j": kdj["j"]})
    boll = calc_boll(closes)
    r.update({f"boll_{k}": v for k, v in boll.items()})

    # 连涨天数 / 顶背离
    r["up_days"] = _up_days(closes)
    div = _bearish_divergence(closes)
    r["rsi_bearish_divergence"] = div["rsi_div"]
    r["macd_bearish_divergence"] = div["macd_div"]

    return r


if __name__ == "__main__":
    # 用一段假数据自测
    import random
    fake = []
    price = 30.0
    for i in range(120):
        price *= (1 + random.uniform(-0.02, 0.025))
        fake.append({
            "date": f"2026-{i//28+1:02d}", "open": price, "high": price * 1.02,
            "low": price * 0.98, "close": price, "volume": random.randint(1_000_000, 5_000_000),
        })
    res = calc_all(fake)
    for k in ["price", "ma5", "ma20", "ma60", "volume_ratio_5", "rsi_14",
              "ma_bullish", "volume_price_healthy", "macd_dif", "kdj_j"]:
        print(f"  {k}: {res.get(k)}")
