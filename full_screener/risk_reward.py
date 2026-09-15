"""
盈亏比模块（核心：小钱套大钱）
位置决定赔率：贴近支撑买、远离阻力买 = 高盈亏比

计算逻辑：
  support    = max(近20日最低价, MA20)   # 上升趋势用 MA20 托底
               若现价已跌破，则退到近60日最低价
  resistance = 近60日最高价
  stop_loss  = support * (1 - buffer)     # 支撑下方留缓冲
  target     = resistance                 # 若现价已超阻力（追高），按 3 倍盈亏比反推
  rr_ratio   = (target - price) / (price - stop_loss)
"""
from typing import List, Dict, Optional
from config import RISK_REWARD


def calc_risk_reward(klines: List[Dict], rr_cfg: Optional[Dict] = None) -> Dict:
    cfg = rr_cfg or RISK_REWARD
    support_lb = cfg.get("support_lookback", 20)
    resistance_lb = cfg.get("resistance_lookback", 60)
    buffer = cfg.get("stop_loss_buffer", 0.03)
    min_ratio = cfg.get("min_ratio", 3.0)

    empty = {
        "current_price": None, "support": None, "resistance": None,
        "stop_loss": None, "target": None, "rr_ratio": None,
        "risk_pct": None, "reward_pct": None, "broken": False,
    }
    # 过滤异常 K 线（价格非正）
    valid = [k for k in klines
             if (k.get("close") or 0) > 0 and (k.get("high") or 0) > 0 and (k.get("low") or 0) > 0]
    if len(valid) < support_lb:
        return empty

    closes = [float(k["close"]) for k in valid]
    highs = [float(k["high"]) for k in valid]
    lows = [float(k["low"]) for k in valid]
    price = closes[-1]

    ma20 = sum(closes[-20:]) / 20 if len(closes) >= 20 else price
    support_20low = min(lows[-support_lb:])

    # 支撑位：上升趋势（价在 MA20 上）用生命线 MA20；回调中用近20日最低
    if price >= ma20:
        support = ma20
    else:
        support = support_20low

    # 破位判断：跌破近20日最低 = 趋势结构破坏
    broken = price < support_20low
    if broken:
        # 破位后支撑退到更长周期前低
        support = min(lows[-resistance_lb:]) if len(lows) >= resistance_lb else min(lows)

    # 阻力位：近60日最高
    resistance = max(highs[-resistance_lb:]) if len(highs) >= resistance_lb else max(highs)

    # 止损 / 目标
    stop_loss = support * (1 - buffer)
    target = resistance
    if target <= price:  # 现价已高于阻力（追高），目标按 min_ratio 倍盈亏比反推
        target = price + (price - stop_loss) * min_ratio

    risk = price - stop_loss
    reward = target - price
    rr = reward / risk if risk > 0 else None
    # 封顶保护：盈亏比 > 10 基本是次新股/暴涨异常，支撑阻力不可信，标记为无效
    if rr is not None and rr > 10:
        rr = None

    return {
        "current_price": round(price, 3),
        "support": round(support, 3),
        "resistance": round(resistance, 3),
        "stop_loss": round(stop_loss, 3),
        "target": round(target, 3),
        "rr_ratio": round(rr, 2) if rr is not None else None,
        "risk_pct": round(risk / price * 100, 2) if risk > 0 else None,
        "reward_pct": round(reward / price * 100, 2),
        "broken": broken,
    }


if __name__ == "__main__":
    from data_source import fetch_kline
    for code in ["01810", "02269", "00700"]:
        kl = fetch_kline(code, 120)
        rr = calc_risk_reward(kl)
        print(f"{code}: 现价{rr['current_price']} 支撑{rr['support']} 阻力{rr['resistance']} "
              f"止损{rr['stop_loss']} 目标{rr['target']} 盈亏比{rr['rr_ratio']} 破位{rr['broken']}")
