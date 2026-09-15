#!/usr/bin/env python3
"""
港股全量选股器 - 主入口
流程：全量快照初筛 -> 候选深筛(拉K线算指标/盈亏比) -> 六维打分 -> 分级结论

用法：
  python main.py                 # 全量筛选（默认深筛 200 支，约 5-8 分钟）
  python main.py --limit 20      # 只深筛 20 支（快速测试）
  python main.py --watchlist     # 只看白名单重点票
"""
import os
import sys
import time
import argparse
from datetime import datetime
from typing import List, Dict

import pandas as pd

from config import (WEIGHTS, INITIAL_FILTER, TOP_CANDIDATES, WATCHLIST, OUTPUT,
                    EXCLUDE_KEYWORDS)
from data_source import (fetch_all_hk_snapshot, fetch_kline, fetch_hsi_kline,
                         fetch_hsi_snapshot, fetch_southbound_flow)
from scoring import (compute_market_regime, compute_sector_strength, score_stock)


# ============================================================
# 一级初筛：全量快照 -> 候选池
# ============================================================
def initial_filter(snapshots: List[Dict]) -> List[Dict]:
    f = INITIAL_FILTER
    out = []
    for s in snapshots:
        price = s.get("price")
        amount = s.get("amount")
        name = s.get("name") or ""
        if any(kw in name for kw in EXCLUDE_KEYWORDS):
            continue  # 排除 ETF / 基金 / 衍生品
        if price is None or price <= 0:
            continue
        if price < f["min_price"]:
            continue
        if amount is None or amount < f["min_amount"]:
            continue
        out.append(s)
    return out


def rank_candidates(cands: List[Dict]) -> List[Dict]:
    """按（量比 × 正向涨幅 × 成交额开方）排序，优先选活跃异动股"""
    def key(s):
        vr = s.get("volume_ratio") or 1.0
        chg = max(s.get("change_pct") or 0, -10)
        amt = s.get("amount") or 0
        return vr * (1 + max(chg, 0) / 100) * (amt ** 0.5)
    return sorted(cands, key=key, reverse=True)


# ============================================================
# 报告输出
# ============================================================
def print_report(results: List[Dict], regime: Dict, sector_strength: Dict,
                 sb: Dict, watch_results: List[Dict], elapsed: float):
    print("\n" + "=" * 70)
    print("                港股全量选股报告")
    print("=" * 70)
    print(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}   耗时: {elapsed:.1f}s")
    print(f"\n【大盘环境】{regime.get('desc', '')}  (regime={regime.get('regime')})")
    if sb:
        print(f"【南向资金】净流入 {sb.get('net_inflow', 0)} 亿元")

    if sector_strength:
        top = sorted(sector_strength.items(), key=lambda x: -x[1]["avg_change_pct"])[:5]
        print(f"【强势板块】" + ", ".join(f"{k}({v['avg_change_pct']:+.2f}%)" for k, v in top))

    # 白名单对照
    if watch_results:
        print("\n" + "-" * 70)
        print("【白名单重点票对照】")
        for r in watch_results:
            print(f"  {r['code']} {r['name']:<8} 总分{r['total_score']:>5} "
                  f"盈亏比{r['rr_ratio']}  结论:{r['conclusion']}")

    # 主结果
    df = pd.DataFrame(results)
    print("\n" + "-" * 70)
    print(f"【筛选结果】共 {len(results)} 支（按总分排序）")
    if not df.empty:
        cols = ["code", "name", "sector", "price", "change_pct", "rr_ratio",
                "total_score", "conclusion"]
        show = df[cols].head(OUTPUT["max_report_rows"])
        print(show.to_string(index=False))

        # 结论统计
        print("\n【结论分布】")
        for c in ["⭐重点买入", "买入观察", "观望", "回避"]:
            n = (df["conclusion"] == c).sum()
            print(f"  {c}: {n} 支")

    # 保存
    os.makedirs(OUTPUT["report_dir"], exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    if not df.empty:
        csv_path = os.path.join(OUTPUT["report_dir"], f"hk_screen_{stamp}.csv")
        df.to_csv(csv_path, index=False, encoding="utf-8-sig")
        print(f"\n✅ 完整结果已保存: {csv_path}")


# ============================================================
# 主流程
# ============================================================
def run(limit: int = None, watchlist_only: bool = False):
    t0 = time.time()

    # 1. 全量快照
    print("① 拉取全量港股快照...")
    snapshots = fetch_all_hk_snapshot()
    if not snapshots:
        print("❌ 未获取到港股数据，请检查网络")
        return
    print(f"   全量 {len(snapshots)} 支")

    # 2. 大盘 / 板块 / 资金（一次算好，全局共用）
    print("② 计算大盘环境 / 板块强弱 / 南向资金...")
    regime = compute_market_regime(fetch_hsi_kline())
    sector_strength = compute_sector_strength(snapshots)
    sb = fetch_southbound_flow()
    southbound_net = sb.get("net_inflow", 0) or 0

    # 3. 白名单重点票
    watch_results = []
    if WATCHLIST:
        print("③ 分析白名单重点票...")
        for w in WATCHLIST:
            snap = next((x for x in snapshots if x["code"] == w["code"]), {})
            kl = fetch_kline(w["code"], 120)
            r = score_stock(w["code"], w["name"], snap, kl, regime, sector_strength, southbound_net)
            r["note"] = w["note"]
            watch_results.append(r)
            time.sleep(0.3)

    if watchlist_only:
        print_report([], regime, sector_strength, sb, watch_results, time.time() - t0)
        return

    # 4. 初筛 + 候选排序
    print("④ 一级初筛（排除仙股/停牌/低成交额）...")
    cands = initial_filter(snapshots)
    cands = rank_candidates(cands)
    n = min(limit or TOP_CANDIDATES, len(cands))
    cands = cands[:n]
    print(f"   初筛后 {len(cands)} 支进入深度分析")

    # 5. 深筛打分
    print(f"⑤ 深度分析 {len(cands)} 支（拉K线+指标+盈亏比+打分）...")
    results = []
    for i, s in enumerate(cands, 1):
        kl = fetch_kline(s["code"], 120)
        if not kl:
            continue
        r = score_stock(s["code"], s["name"], s, kl, regime, sector_strength, southbound_net)
        results.append(r)
        if i % 20 == 0 or i == len(cands):
            print(f"   进度 {i}/{len(cands)}")
        time.sleep(0.4)

    # 6. 排序输出
    results.sort(key=lambda x: -x["total_score"])
    print_report(results, regime, sector_strength, sb, watch_results, time.time() - t0)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="港股全量选股器")
    ap.add_argument("--limit", type=int, default=None, help="深筛数量上限（默认 200）")
    ap.add_argument("--watchlist", action="store_true", help="只看白名单重点票")
    args = ap.parse_args()
    run(limit=args.limit, watchlist_only=args.watchlist)
