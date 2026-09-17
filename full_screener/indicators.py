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


def calc_rsi_series(closes: List[float], period: int = 14) -> List[Optional[float]]:
    """
    RSI 全序列版本（简单平均法）：前 period 个值用 None 填充。
    用于顶背离等需要历史值的场景。
    """
    n = len(closes)
    rsi_full = [None] * n
    if n < period + 1:
        return rsi_full

    gains, losses = [], []
    for i in range(1, n):
        chg = closes[i] - closes[i - 1]
        gains.append(max(chg, 0))
        losses.append(max(-chg, 0))

    for i in range(period - 1, len(gains)):
        avg_gain = sum(gains[i - period + 1:i + 1]) / period
        avg_loss = sum(losses[i - period + 1:i + 1]) / period
        if avg_loss == 0:
            rsi_full[i + 1] = 100.0
        else:
            rs = avg_gain / avg_loss
            rsi_full[i + 1] = round(100 - 100 / (1 + rs), 2)

    return rsi_full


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


def calc_macd_series(closes: List[float], fast=12, slow=26, signal=9) -> Dict:
    """
    MACD 全序列版本：返回三个等长列表，前段用 None 填充。
    用于顶背离等需要历史值的场景。

    索引对齐说明：
        - dif  从 K 线索引 (slow-1) 开始有值
        - dea  从 dif_start + signal - 1 开始
        - hist 从 dea_start 起，长度 = len(dif) - d_offset
    """
    n = len(closes)
    dif_full = [None] * n
    dea_full = [None] * n
    hist_full = [None] * n

    if n < slow + signal:
        return {"dif": dif_full, "dea": dea_full, "hist": hist_full}

    ema_fast = _ema(closes, fast)
    ema_slow = _ema(closes, slow)
    offset = len(ema_fast) - len(ema_slow)
    dif = [ema_fast[i + offset] - ema_slow[i] for i in range(len(ema_slow))]
    dea = _ema(dif, signal)

    if not dea:
        return {"dif": dif_full, "dea": dea_full, "hist": hist_full}

    d_offset = len(dif) - len(dea)
    dif_start = slow - 1
    for i, val in enumerate(dif):
        dif_full[dif_start + i] = val
    dea_start = dif_start + signal - 1
    for i, val in enumerate(dea):
        dea_full[dea_start + i] = val
    for i in range(d_offset, len(dif)):
        hist_idx = dif_start + i
        hist_full[hist_idx] = (dif[i] - dea[i - d_offset]) * 2

    return {"dif": dif_full, "dea": dea_full, "hist": hist_full}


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


def _find_swing_highs(values: List[float], window: int = 5) -> List[int]:
    """
    找局部最高点（swing highs）。
    values[i] 比左右各 window 个点都严格更高才算。
    返回索引列表（按时间正序）。
    """
    swings = []
    n = len(values)
    for i in range(window, n - window):
        if all(values[j] < values[i] for j in range(i - window, i + window + 1) if j != i):
            swings.append(i)
    return swings


def _bearish_divergence(closes: List[float], highs: List[float]) -> Dict:
    """
    顶背离检测（标准实现）：
    在近 60 个交易日内找两个最近的 swing highs，
    若价格创新高（H2 > H1）但 MACD(DIF) / RSI(14) 未创新高，
    则判为对应指标的顶背离。

    依据：《投资原则》六-见顶信号 — 「多重背离共振是最强烈的顶部共振信号」。
    修复记录：v5.1 之前此函数 macd_div 硬编码为 False、rsi_div 用前后 RSI 直接
    相减（重叠样本导致几乎不触发），导致 rules.json 中「顶部背离共振」规则
    形同虚设。改为 swing-high 比对 + 全序列指标后修复。
    """
    result = {"macd_div": False, "rsi_div": False}
    if len(closes) < 60 or len(highs) < 60:
        return result

    lookback = 60
    window = 5
    offset = len(closes) - lookback
    recent_highs = highs[-lookback:]

    swing_idxs = _find_swing_highs(recent_highs, window)
    if len(swing_idxs) < 2:
        return result

    s1, s2 = swing_idxs[-2], swing_idxs[-1]
    p1, p2 = recent_highs[s1], recent_highs[s2]
    if p2 <= p1:
        return result  # 价格未创新高，不构成背离前提

    idx1, idx2 = s1 + offset, s2 + offset

    # MACD(DIF) 顶背离
    macd_series = calc_macd_series(closes)
    dif1, dif2 = macd_series["dif"][idx1], macd_series["dif"][idx2]
    if dif1 is not None and dif2 is not None and dif2 < dif1:
        result["macd_div"] = True

    # RSI(14) 顶背离
    rsi_series = calc_rsi_series(closes, 14)
    rsi1, rsi2 = rsi_series[idx1], rsi_series[idx2]
    if rsi1 is not None and rsi2 is not None and rsi2 < rsi1:
        result["rsi_div"] = True

    return result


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
    div = _bearish_divergence(closes, highs)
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
    print("=== 随机漫步自测 ===")
    for k in ["price", "ma5", "ma20", "ma60", "volume_ratio_5", "rsi_14",
              "ma_bullish", "volume_price_healthy", "macd_dif", "kdj_j",
              "rsi_bearish_divergence", "macd_bearish_divergence"]:
        print(f"  {k}: {res.get(k)}")
