"""
综合打分与结论模块
六大维度：量价技术面(30%) + 盈亏比(30%) + 板块(15%) + 资金(15%) + 大盘(10%)
输出：总分 + 分级结论 + 信号理由列表
"""
from typing import Dict, List
import indicators as ind
import risk_reward as rr_mod
from data_source import get_sector
from config import WEIGHTS, MARKET_REGIME, RISK_REWARD


# ============================================================
# 大盘环境
# ============================================================
def compute_market_regime(hsi_klines: List[Dict]) -> Dict:
    """恒指 -> 大盘环境（bull/neutral/bear）"""
    if not hsi_klines or len(hsi_klines) < 30:
        return {"regime": "neutral", "rsi14": None, "price": None, "ma20": None,
                "desc": "恒指数据不足，按中性处理"}
    m = ind.calc_all(hsi_klines)
    rsi = m.get("rsi_14")
    price = m.get("price")
    ma20 = m.get("ma20")
    if rsi is not None and rsi > MARKET_REGIME["bull_rsi"] and price and ma20 and price > ma20:
        regime = "bull"
        desc = f"偏强：RSI {rsi}，价在MA20上方"
    elif rsi is not None and rsi < MARKET_REGIME["bear_rsi"]:
        regime = "bear"
        desc = f"偏弱：RSI {rsi} 超卖，宜防守"
    else:
        regime = "neutral"
        desc = f"中性：RSI {rsi}"
    return {"regime": regime, "rsi14": rsi, "price": price, "ma20": ma20, "desc": desc}


def _market_score(regime: str) -> int:
    return {"bull": 80, "neutral": 50, "bear": 20}.get(regime, 50)


# ============================================================
# 板块强弱
# ============================================================
def compute_sector_strength(snapshots: List[Dict]) -> Dict[str, Dict]:
    """全量快照 -> 板块平均涨跌幅"""
    agg: Dict[str, List[float]] = {}
    for s in snapshots:
        if s.get("change_pct") is None:
            continue
        sec = get_sector(s.get("name", ""))
        agg.setdefault(sec, []).append(s["change_pct"])
    out = {}
    for sec, vals in agg.items():
        if len(vals) >= 2:
            out[sec] = {"avg_change_pct": round(sum(vals) / len(vals), 2), "count": len(vals)}
    return out


def _sector_score(sector: str, sector_strength: Dict) -> int:
    """板块强弱 -> 0-100（按平均涨跌幅百分位）"""
    if not sector_strength or sector not in sector_strength:
        return 50
    avgs = sorted(v["avg_change_pct"] for v in sector_strength.values())
    cur = sector_strength[sector]["avg_change_pct"]
    if len(avgs) < 2:
        return 50
    # 百分位
    rank = sum(1 for a in avgs if a < cur) / (len(avgs) - 1)
    return int(rank * 100)


# ============================================================
# 单维度打分
# ============================================================
def _technical_score(m: Dict) -> int:
    score = 0
    if m.get("ma_bullish"):
        score += 25
    if m.get("volume_price_healthy"):
        score += 20
    vr5 = m.get("volume_ratio_5")
    if vr5 is not None:
        if 1.0 <= vr5 <= 2.5:
            score += 15
        elif vr5 > 3.0:
            score += 5
    rsi = m.get("rsi_14")
    if rsi is not None:
        if 45 <= rsi <= 70:
            score += 15
        elif rsi > 80:
            score -= 10
        elif rsi < 30:
            score += 5
    if m.get("macd_dif") is not None and m.get("macd_dea") is not None:
        if m["macd_dif"] > m["macd_dea"] and (m.get("macd_hist") or 0) > 0:
            score += 15
    if m.get("rsi_bearish_divergence"):
        score -= 20
    else:
        score += 10
    if m.get("volume_price_divergence"):
        score -= 15
    if m.get("ma20") and m.get("price") and m["price"] < m["ma20"]:
        score -= 15
    return max(0, min(100, score))


def _rr_score(rr: Dict) -> int:
    ratio = rr.get("rr_ratio")
    if rr.get("broken") or ratio is None or ratio < 1:
        return 0
    if ratio >= 5:
        return 100
    if ratio >= 3:
        return 80
    if ratio >= 2:
        return 60
    if ratio >= 1.5:
        return 40
    return 20


def _capital_score(snapshot: Dict, southbound_net: float) -> int:
    score = 0
    vr = snapshot.get("volume_ratio")
    chg = snapshot.get("change_pct") or 0
    if vr is not None:
        if vr > 1.5 and chg > 0:
            score += 40
        elif vr > 1.5:
            score += 10
        elif vr < 0.5:
            score -= 20
    to = snapshot.get("turnover")
    if to is not None and 1 <= to <= 8:
        score += 20
    if chg > 3:
        score += 20
    if southbound_net > 0:
        score += 20
    return max(0, min(100, score))


# ============================================================
# 主打分
# ============================================================
def score_stock(code: str, name: str, snapshot: Dict, klines: List[Dict],
                market_regime: Dict, sector_strength: Dict, southbound_net: float) -> Dict:
    """单支股票综合打分"""
    m = ind.calc_all(klines)
    rr = rr_mod.calc_risk_reward(klines)
    sector = get_sector(name)

    if not m.get("data_sufficient"):
        return {"code": code, "name": name, "total_score": 0, "conclusion": "数据不足",
                "rr_ratio": None, "signals": ["历史数据不足"]}

    t_score = _technical_score(m)
    rr_score = _rr_score(rr)
    sec_score = _sector_score(sector, sector_strength)
    cap_score = _capital_score(snapshot, southbound_net)
    mkt_score = _market_score(market_regime.get("regime", "neutral"))

    w = WEIGHTS
    total = (t_score * w["technical"] + rr_score * w["risk_reward"] +
             sec_score * w["sector"] + cap_score * w["capital"] + mkt_score * w["market"])

    signals = _build_signals(m, rr, sector, snapshot, market_regime)
    conclusion = _classify(total, rr.get("rr_ratio"))

    return {
        "code": code, "name": name, "sector": sector,
        "price": m.get("price"), "change_pct": snapshot.get("change_pct"),
        "total_score": round(total, 1),
        "t_score": t_score, "rr_score": rr_score, "sec_score": sec_score,
        "cap_score": cap_score, "mkt_score": mkt_score,
        "rr_ratio": rr.get("rr_ratio"),
        "support": rr.get("support"), "resistance": rr.get("resistance"),
        "stop_loss": rr.get("stop_loss"), "target": rr.get("target"),
        "conclusion": conclusion, "signals": signals,
    }


def _build_signals(m: Dict, rr: Dict, sector: str, snap: Dict, regime: Dict) -> List[str]:
    s = []
    if m.get("ma_bullish"):
        s.append("均线多头排列")
    if m.get("volume_price_healthy"):
        s.append("涨放量跌缩量")
    if m.get("volume_price_divergence"):
        s.append("价涨量缩背离(警示)")
    if m.get("rsi_bearish_divergence"):
        s.append("RSI顶背离(警示)")
    vr5 = m.get("volume_ratio_5")
    if vr5 is not None and vr5 >= 2:
        s.append(f"放量(量比{vr5})")
    if rr.get("rr_ratio") is not None and rr["rr_ratio"] >= RISK_REWARD["min_ratio"]:
        s.append(f"盈亏比{rr['rr_ratio']}:1 好牌")
    if rr.get("broken"):
        s.append("已破位")
    if snap.get("volume_ratio") is not None and snap["volume_ratio"] > 1.5:
        s.append(f"盘中量比{snap['volume_ratio']}")
    if regime.get("regime") == "bear":
        s.append("大盘偏弱")
    return s


def _classify(total: float, rr: float) -> str:
    if total >= 70 and rr is not None and rr >= RISK_REWARD["min_ratio"]:
        return "⭐重点买入"
    if total >= 60:
        return "买入观察"
    if total >= 45:
        return "观望"
    return "回避"


if __name__ == "__main__":
    from data_source import fetch_all_hk_snapshot, fetch_kline, fetch_hsi_kline, fetch_southbound_flow
    snaps = fetch_all_hk_snapshot()
    sec_strength = compute_sector_strength(snaps)
    regime = compute_market_regime(fetch_hsi_kline())
    sb = fetch_southbound_flow()
    print("大盘:", regime)
    print("板块强弱 top5:", sorted(sec_strength.items(), key=lambda x: -x[1]['avg_change_pct'])[:5])
    for c in ["01810", "02269", "00700"]:
        snap = next((x for x in snaps if x["code"] == c), {})
        kl = fetch_kline(c, 120)
        r = score_stock(c, snap.get("name", c), snap, kl, regime, sec_strength, sb.get("net_inflow", 0))
        print(f"\n{r['code']} {r['name']} 总分{r['total_score']} 盈亏比{r['rr_ratio']} 结论{r['conclusion']}")
        print("  信号:", r["signals"])
