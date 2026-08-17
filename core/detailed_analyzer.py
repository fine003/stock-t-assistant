"""
股票详细分析报告生成模块 - 增强版
输出深度详细分析报告
"""
from typing import Dict, Any, Optional, List
from datetime import datetime
from core.fetcher import fetch_stock_data
from core.rules import RuleEngine
from core.database import get_db
from core.indicators import calculate_rsi, calculate_macd

# 杠杆ETF列表（需要定期更新）
LEVERAGE_ETFS = ['南方2倍做多海力士', '南方2倍做空', '华夏2倍做多', '易方达2倍做多', 'FL二南方', 'FL二福五十']


def is_leverage_etf(name: str) -> bool:
    """判断是否为杠杆ETF"""
    if not name:
        return False
    for etf in LEVERAGE_ETFS:
        if etf in name:
            return True
    return False


def generate_detailed_report(stock_code: str) -> Dict[str, Any]:
    """生成完整的股票分析报告"""
    data = fetch_stock_data(stock_code)
    if not data:
        return {"error": "无法获取股票数据"}

    name = data.get("name", "")
    data["is_leverage_etf"] = is_leverage_etf(name)

    rule_engine = RuleEngine()
    rules_result = rule_engine.evaluate_all_rules(data)

    report = {
        "stock_code": stock_code,
        "name": name,
        "analysis_date": data.get("analysis_date", datetime.now().strftime("%Y-%m-%d")),
        "current_price": data.get("current_price"),
        "yesterday_close": data.get("close_yesterday"),
        "change_pct": data.get("change_pct"),
        "open": data.get("open"),
        "high": data.get("high"),
        "low": data.get("low"),
        "ma5": data.get("ma5"),
        "ma10": data.get("ma10"),
        "ma20": data.get("ma20"),
        "ma60": data.get("ma60"),
        "deviation_ma20_pct": data.get("deviation_ma20_pct"),
        "volume": data.get("volume"),
        "avg_volume_5": data.get("avg_volume_5"),
        "avg_volume_10": data.get("avg_volume_10"),
        "avg_volume_20": data.get("avg_volume_20"),
        "volume_ratio_5": data.get("volume_ratio_5"),
        "volume_ratio_vs_prev": data.get("volume_ratio_vs_prev"),
        "rsi_6": data.get("rsi_6"),
        "rsi_14": data.get("rsi_14"),
        "macd_dif": data.get("macd_dif"),
        "macd_dea": data.get("macd_dea"),
        "macd_histogram": data.get("macd_histogram"),
        "macd_bearish_divergence": data.get("macd_bearish_divergence", False),
        "macd_divergence_info": data.get("macd_divergence_info", {}),
        "rsi_bearish_divergence": data.get("rsi_bearish_divergence", False),
        "rsi_divergence_info": data.get("rsi_divergence_info", {}),
        "up_days": data.get("up_days", 0),
        "volatility_20d": data.get("volatility_20d"),
        "turnover": data.get("turnover"),
        "amount": data.get("amount"),
        "buy_signals": rules_result.get("buy_signals", []),
        "sell_signals": rules_result.get("sell_signals", []),
        "watch_signals": rules_result.get("watch_signals", []),
        "exclude_signals": rules_result.get("exclude_signals", []),
        "is_leverage_etf": data.get("is_leverage_etf", False),
    }
    return report


def get_history_data(stock_code: str, days: int = 250) -> Dict:
    """获取历史数据并计算所有指标"""
    db = get_db()
    db.connect()
    history = db.get_history(stock_code, days)
    db.close()

    if not history or len(history) < 20:
        return {"error": "数据不足"}

    history = sorted(history, key=lambda x: x['date'])
    closes = [float(h['close']) for h in history]
    highs = [float(h['high']) for h in history]
    lows = [float(h['low']) for h in history]
    volumes = [int(h['volume']) for h in history]
    amounts = [float(h.get('amount', 0)) for h in history]
    dates = [h['date'] for h in history]

    # 计算各项指标
    ma5 = sum(closes[-5:]) / 5 if len(closes) >= 5 else None
    ma10 = sum(closes[-10:]) / 10 if len(closes) >= 10 else None
    ma20 = sum(closes[-20:]) / 20 if len(closes) >= 20 else None
    ma60 = sum(closes[-60:]) / 60 if len(closes) >= 60 else None

    rsi_6 = calculate_rsi(closes, 6)
    rsi_14 = calculate_rsi(closes, 14)

    macd_result = calculate_macd(closes)

    # 计算波动率
    volatility = None
    if len(closes) >= 20:
        returns = [(closes[i] - closes[i-1]) / closes[i-1]
                   for i in range(1, min(21, len(closes))) if closes[i-1] != 0]
        if len(returns) > 1:
            import statistics
            volatility = round(statistics.stdev(returns) * 100, 2)

    # 计算量比
    avg_vol_5 = sum(volumes[-6:-1]) / 5 if len(volumes) >= 6 else None
    vol_ratio_5 = volumes[-1] / avg_vol_5 if avg_vol_5 and avg_vol_5 > 0 else None

    return {
        "closes": closes,
        "highs": highs,
        "lows": lows,
        "volumes": volumes,
        "amounts": amounts,
        "dates": dates,
        "ma5": ma5,
        "ma10": ma10,
        "ma20": ma20,
        "ma60": ma60,
        "rsi_6": rsi_6,
        "rsi_14": rsi_14,
        "macd": macd_result,
        "volatility": volatility,
        "avg_vol_5": avg_vol_5,
        "vol_ratio_5": vol_ratio_5,
        "current_price": closes[-1] if closes else None,
    }


def generate_core_conclusion(report: Dict, hist: Dict) -> str:
    """生成核心结论"""
    rsi_6 = report.get("rsi_6") or hist.get("rsi_6") or 0
    deviation = report.get("deviation_ma20_pct") or 0
    macd_hist = report.get("macd_histogram") or 0

    warnings = []
    if rsi_6 >= 95:
        warnings.append("RSI6=%.1f，极端超买" % rsi_6)
    elif rsi_6 >= 80:
        warnings.append("RSI6=%.1f，严重超买" % rsi_6)

    if deviation > 30:
        warnings.append("偏离MA20达%.1f%%，极度高估" % deviation)
    elif deviation > 15:
        warnings.append("偏离MA20达%.1f%%，明显高估" % deviation)

    if abs(macd_hist) > 30:
        warnings.append("MACD柱体异常巨大(%.1f)，动量透支" % macd_hist)

    if warnings:
        return "⚠️ " + "，".join(warnings) + " — 强烈建议观望，绝对不要追高！"
    else:
        return "当前状态正常，可继续观察"


def print_price_structure_analysis(report: Dict, hist: Dict):
    """打印价格与波动结构分析"""
    current = report.get("current_price") or hist.get("current_price") or 0
    ma5 = report.get("ma5") or hist.get("ma5") or 0
    ma10 = report.get("ma10") or hist.get("ma10") or 0
    ma20 = report.get("ma20") or hist.get("ma20") or 0
    ma60 = report.get("ma60") or hist.get("ma60") or 0
    change = report.get("change_pct") or 0

    print(f"【价格数据】")
    print(f"  ├─ 收盘价: {current:.2f}")
    print(f"  ├─ 当日涨跌幅: {change:+.2f}%")
    print(f"  ├─ MA5: {ma5:.2f} (乖离: {(current-ma5)/ma5*100:+.1f}%)")
    print(f"  ├─ MA10: {ma10:.2f} (乖离: {(current-ma10)/ma10*100:+.1f}%)")
    print(f"  ├─ MA20: {ma20:.2f} (乖离: {(current-ma20)/ma20*100:+.1f}%)")
    if ma60:
        print(f"  └─ MA60: {ma60:.2f} (乖离: {(current-ma60)/ma60*100:+.1f}%)")

    print()
    print("【价格区间判断】")
    if ma20:
        deviation = (current - ma20) / ma20 * 100
        if deviation > 30:
            print("  ⚠️ 当前价格处于【极端超买区】，远超MA20达%.1f%%" % deviation)
            print("     风险等级: 🔴🔴🔴🔴🔴 极度危险")
        elif deviation > 15:
            print("  ⚠️ 当前价格处于【明显超买区】，高于MA20达%.1f%%" % deviation)
            print("     风险等级: 🔴🔴🔴🔴 高风险")
        elif deviation > 5:
            print("  ✅ 当前价格处于【温和偏高区】，高于MA20 %.1f%%" % deviation)
            print("     风险等级: 🟡🟡 中等")
        elif deviation > -5:
            print("  ✅ 当前价格处于【合理区间】，接近MA20")
            print("     风险等级: 🟢 低风险")
        else:
            print("  ⚠️ 当前价格处于【超卖区】，低于MA20 %.1f%%" % abs(deviation))
            print("     风险等级: 🟢 机会区域")

    # 均线排列判断
    print()
    print("【均线排列】")
    if ma5 and ma10 and ma20:
        if ma5 > ma10 > ma20:
            print("  📈 多头排列: MA5 > MA10 > MA20，趋势向上")
            spread_5_10 = (ma5 - ma10) / ma10 * 100
            spread_10_20 = (ma10 - ma20) / ma20 * 100
            print(f"     MA5-MA10差距: {spread_5_10:.1f}%")
            print(f"     MA10-MA20差距: {spread_10_20:.1f}%")
            if spread_5_10 > 10:
                print("     ⚠️ 均线加速发散，可能是赶顶阶段")
        elif ma5 < ma10 < ma20:
            print("  📉 空头排列: MA5 < MA10 < MA20，趋势向下")
        else:
            print("  ➖ 均线纠缠，方向不明")


def print_rsi_deep_analysis(report: Dict, hist: Dict):
    """打印RSI深度分析"""
    rsi_6 = report.get("rsi_6") or hist.get("rsi_6") or 0
    rsi_14 = report.get("rsi_14") or hist.get("rsi_14") or 0

    print(f"【RSI指标】")
    print(f"  ├─ RSI(6): {rsi_6:.2f}")
    print(f"  └─ RSI(14): {rsi_14:.2f}")

    print()
    print("【RSI状态判断】")

    # RSI6状态
    if rsi_6 >= 95:
        print("  🔴 RSI6=%.2f → 【极端超买】" % rsi_6)
        print("     这是极其罕见的信号，历史上出现后1-3日内回调概率>70%")
        print("     建议: 坚决不追高，持仓考虑止盈")
    elif rsi_6 >= 80:
        print("  🔴 RSI6=%.2f → 【严重超买】" % rsi_6)
        print("     短期上涨动能过度消耗，回调风险很大")
        print("     建议: 不宜新开仓，持仓设好止盈")
    elif rsi_6 >= 70:
        print("  🟡 RSI6=%.2f → 【超买】" % rsi_6)
        print("     短期可能面临回调压力")
    elif rsi_6 <= 20:
        print("  🟢 RSI6=%.2f → 【严重超卖】" % rsi_6)
        print("     可能是阶段性底部，关注反弹机会")
    elif rsi_6 <= 30:
        print("  🟢 RSI6=%.2f → 【超卖】" % rsi_6)
    else:
        print(f"  ✅ RSI6={rsi_6:.2f} → 【正常区间】")

    # RSI14状态
    if rsi_14 >= 70:
        print(f"  ⚠️ RSI14={rsi_14:.2f} → 偏强（>70）")
    elif rsi_14 <= 30:
        print(f"  ⚠️ RSI14={rsi_14:.2f} → 偏弱（<30）")
    else:
        print(f"  ✅ RSI14={rsi_14:.2f} → 正常")

    # RSI背离
    rsi_div = report.get("rsi_bearish_divergence", False)
    div_info = report.get("rsi_divergence_info", {})
    if rsi_div:
        print()
        print("  ⚠️ 【RSI顶背离检测】")
        print(f"     价格: {div_info.get('price_high_prev', 'N/A')} → {div_info.get('price_high_now', 'N/A')}")
        print(f"     RSI: {div_info.get('rsi_prev', 'N/A')} → {div_info.get('rsi_now', 'N/A')}")
        print("     结论: 顶背离确认，强烈看空信号！")


def print_macd_deep_analysis(report: Dict, hist: Dict):
    """打印MACD深度分析"""
    macd_dif = report.get("macd_dif")
    macd_dea = report.get("macd_dea")
    macd_hist = report.get("macd_histogram")

    print(f"【MACD指标】")
    print(f"  ├─ DIF: {macd_dif:.4f}" if macd_dif else "  ├─ DIF: N/A")
    print(f"  ├─ DEA: {macd_dea:.4f}" if macd_dea else "  ├─ DEA: N/A")
    print(f"  └─ MACD柱: {macd_hist:.4f}" if macd_hist else "  └─ MACD柱: N/A")

    if macd_dif and macd_dea:
        print()
        print("【MACD状态判断】")

        # 金叉死叉判断
        if macd_dif > macd_dea:
            print("  ✅ 多头信号: DIF > DEA（金叉状态）")
            # 检查柱体是否异常
            if macd_hist and abs(macd_hist) > 30:
                print(f"  ⚠️ MACD柱体={macd_hist:.2f}，异常巨大！")
                print("     正常范围通常在-5~+5之间")
                print("     柱体异常巨大说明价格在极短时间内急速拉升")
                print("     这种动量通常是不可持续的")
            elif macd_hist and abs(macd_hist) > 15:
                print(f"  ⚠️ MACD柱体={macd_hist:.2f}，偏大")
                print("     动量较强，但需警惕动量衰竭")
            else:
                print(f"  ✅ MACD柱体={macd_hist:.2f}，正常范围")
        else:
            print("  ⚠️ 空头信号: DIF < DEA（死叉状态）")

    # MACD顶背离
    macd_div = report.get("macd_bearish_divergence", False)
    div_info = report.get("macd_divergence_info", {})
    if macd_div:
        print()
        print("  ⚠️ 【MACD顶背离检测】")
        print(f"     价格: {div_info.get('price_prev', 'N/A')} → {div_info.get('price_now', 'N/A')}")
        print(f"     DIF: {div_info.get('dif_prev', 'N/A')} → {div_info.get('dif_now', 'N/A')}")
        print("     结论: 顶背离确认，价格创新高但DIF未创新高")
        print("     这是强烈看空信号！")


def print_volume_analysis(report: Dict, hist: Dict):
    """打印量能分析"""
    volume = report.get("volume")
    vol_ratio = report.get("volume_ratio_5") or hist.get("vol_ratio_5")
    avg_vol_5 = report.get("avg_volume_5") or hist.get("avg_vol_5")
    change = report.get("change_pct") or 0

    print(f"【量能数据】")
    print(f"  ├─ 今日成交量: {volume:,.0f}" if volume else "  ├─ 今日成交量: N/A")
    print(f"  ├─ 5日均量: {avg_vol_5:,.0f}" if avg_vol_5 else "  ├─ 5日均量: N/A")
    print(f"  └─ 今日量比: {vol_ratio:.2f}x" if vol_ratio else "  └─ 今日量比: N/A")

    print()
    print("【量价关系判断】")

    if vol_ratio and change:
        if change > 0:
            if vol_ratio >= 2.0:
                print("  ✅ 放量上涨 (量比%.2fx)" % vol_ratio)
                print("     量价配合良好，上涨动能充足")
                print("     但需警惕放量过大的出货嫌疑")
            elif vol_ratio >= 1.5:
                print("  ✅ 温和放量上涨 (量比%.2fx)" % vol_ratio)
                print("     量价配合健康，趋势有望延续")
            elif vol_ratio >= 1.0:
                print("  ✅ 正常量上涨 (量比%.2fx)" % vol_ratio)
                print("     量能正常，趋势维持")
            else:
                print("  ⚠️ 缩量上涨 (量比%.2fx)" % vol_ratio)
                print("     价涨量缩，上涨动力不足")
                print("     可能面临回调")
        elif change < 0:
            if vol_ratio >= 2.0:
                print("  🔴 放量下跌 (量比%.2fx)" % vol_ratio)
                print("     下跌动能强劲，风险较大")
                print("     可能继续下跌")
            elif vol_ratio >= 1.5:
                print("  ⚠️ 放量下跌 (量比%.2fx)" % vol_ratio)
                print("     下跌有量，注意风险")
            elif vol_ratio >= 1.0:
                print("  ➖ 正常量下跌 (量比%.2fx)" % vol_ratio)
                print("     下跌幅度正常")
            else:
                print("  🟢 缩量下跌 (量比%.2fx)" % vol_ratio)
                print("     缩量下跌，卖压减轻")
                print("     可能见底企稳")


def print_risk_assessment(report: Dict, hist: Dict):
    """打印综合风险评估"""
    rsi_6 = report.get("rsi_6") or hist.get("rsi_6") or 0
    deviation = report.get("deviation_ma20_pct") or 0
    macd_hist = report.get("macd_histogram") or 0
    macd_div = report.get("macd_bearish_divergence", False)
    rsi_div = report.get("rsi_bearish_divergence", False)

    print("【风险评估矩阵】")
    print()
    print("  ┌──────────────┬─────────────┬──────────────────────┐")
    print("  │ 风险维度     │ 等级        │ 说明                 │")
    print("  ├──────────────┼─────────────┼──────────────────────┤")

    # 估值风险
    if deviation > 30:
        print("  │ 估值风险     │ 🔴🔴🔴🔴🔴 │ 偏离MA20 %.1f%%     │" % deviation)
    elif deviation > 15:
        print("  │ 估值风险     │ 🔴🔴🔴🔴   │ 偏离MA20 %.1f%%     │" % deviation)
    elif deviation > 5:
        print("  │ 估值风险     │ 🟡🟡      │ 偏离MA20 %.1f%%     │" % deviation)
    else:
        print("  │ 估值风险     │ 🟢        │ 偏离MA20 %.1f%%     │" % deviation)

    # 动量风险
    if rsi_6 >= 90:
        print("  │ 动量风险     │ 🔴🔴🔴🔴🔴 │ RSI6=%.1f          │" % rsi_6)
    elif rsi_6 >= 80:
        print("  │ 动量风险     │ 🔴🔴🔴🔴   │ RSI6=%.1f          │" % rsi_6)
    elif rsi_6 >= 70:
        print("  │ 动量风险     │ 🟡🟡      │ RSI6=%.1f          │" % rsi_6)
    else:
        print("  │ 动量风险     │ 🟢        │ RSI6=%.1f          │" % rsi_6)

    # MACD风险
    if macd_hist and abs(macd_hist) > 30:
        print("  │ MACD风险     │ 🔴🔴🔴🔴   │ 柱体异常(%.1f)     │" % macd_hist)
    elif macd_hist and abs(macd_hist) > 15:
        print("  │ MACD风险     │ 🟡🟡      │ 柱体偏大(%.1f)     │" % macd_hist)
    else:
        print("  │ MACD风险     │ 🟢        │ 柱体正常           │")

    # 顶背离
    if macd_div or rsi_div:
        div_type = []
        if macd_div: div_type.append("MACD")
        if rsi_div: div_type.append("RSI")
        print("  │ 顶背离风险   │ 🔴🔴🔴     │ %s顶背离          │" % "/".join(div_type))
    else:
        print("  │ 顶背离风险   │ 🟢        │ 无顶背离           │")

    print("  └──────────────┴─────────────┴──────────────────────┘")

    # 综合评分
    print()
    print("【综合风险评分】")
    score = 0
    if deviation > 30: score += 3
    elif deviation > 15: score += 2
    elif deviation > 5: score += 1

    if rsi_6 >= 90: score += 3
    elif rsi_6 >= 80: score += 2
    elif rsi_6 >= 70: score += 1

    if macd_hist and abs(macd_hist) > 30: score += 2
    elif macd_hist and abs(macd_hist) > 15: score += 1

    if macd_div or rsi_div: score += 2

    if score >= 8:
        print(f"  综合风险评分: {score}/10 → 🔴🔴🔴🔴🔴 极高风险")
        print("  建议: 坚决不追高，持仓应考虑减仓")
    elif score >= 6:
        print(f"  综合风险评分: {score}/10 → 🔴🔴🔴🔴 高风险")
        print("  建议: 谨慎操作，不宜重仓")
    elif score >= 4:
        print(f"  综合风险评分: {score}/10 → 🟡🟡 中等风险")
        print("  建议: 可适当参与，注意控制仓位")
    else:
        print(f"  综合风险评分: {score}/10 → 🟢 低风险")
        print("  建议: 可积极关注")


def print_operation_advice(report: Dict, hist: Dict):
    """打印操作建议"""
    current = report.get("current_price") or hist.get("current_price") or 0
    ma5 = report.get("ma5") or hist.get("ma5") or 0
    ma20 = report.get("ma20") or hist.get("ma20") or 0
    rsi_6 = report.get("rsi_6") or hist.get("rsi_6") or 0
    deviation = (current - ma20) / ma20 * 100 if ma20 else 0

    print("【根据持仓状态的操作建议】")
    print()

    # 空仓者
    print("  📌 空仓者")
    if rsi_6 >= 80 or deviation > 30:
        print("     ⚠️ 坚决不买入！")
        print("     理由:")
        if rsi_6 >= 80:
            print(f"       - RSI6={rsi_6:.1f}，严重超买")
        if deviation > 30:
            print(f"       - 偏离MA20达{deviation:.1f}%，追高盈亏比极差")
        print("     建议: 加入自选股观察，等待回调")
    else:
        print("     可考虑轻仓参与，设好止损")

    print()

    # 持仓盈利者
    print("  📌 持仓盈利者")
    if rsi_6 >= 80 or deviation > 20:
        print("     ✅ 建议分批止盈！")
        print("     操作:")
        print("       - 立即卖出 30-50% 仓位，锁定利润")
        print(f"       - 剩余仓位设移动止盈，跌破MA5({ma5:.2f})清仓")
        if ma5:
            print(f"       - 或跌破 {ma5*0.98:.2f} 全部离场")
    else:
        print("     可继续持有，设好止盈位")

    print()

    # 持仓亏损者
    print("  📌 持仓亏损者")
    if rsi_6 >= 80 or deviation > 30:
        print("     ⚠️ 谨慎观察，设好止损！")
        print(f"     止损位: {current * 0.95:.2f} (下跌5%)")
        print("     注意: 在超买区域补仓是常见的亏损陷阱")
        print("     不建议补仓！")
    else:
        print("     可持有等待反弹，设好止损")

    # 操作优先级
    print()
    print("【操作优先级排序】")
    print("  1. 卖出/减仓 > 2. 持有观望 > 3. 买入")
    if rsi_6 >= 80:
        print("  → 当前处于卖出优先阶段")


def print_key_levels(report: Dict, hist: Dict):
    """打印关键支撑阻力位"""
    current = report.get("current_price") or hist.get("current_price") or 0
    ma5 = report.get("ma5") or hist.get("ma5") or 0
    ma10 = report.get("ma10") or hist.get("ma10") or 0
    ma20 = report.get("ma20") or hist.get("ma20") or 0

    print("【阻力位（上方卖压区）】")
    if ma5:
        print(f"  ├─ 第一阻力: {ma5 * 1.05:.2f} (MA5+5%)")
    print(f"  ├─ 第二阻力: {current * 1.1:.2f} (10%涨幅)")
    print(f"  └─ 第三阻力: {current * 1.15:.2f} (15%涨幅)")

    print()
    print("【支撑位（下方买盘区）】")
    if ma5:
        print(f"  ├─ 第一支撑: {ma5:.2f} (MA5) ← 短期生命线")
    if ma10:
        print(f"  ├─ 第二支撑: {ma10:.2f} (MA10)")
    if ma20:
        print(f"  ├─ 第三支撑: {ma20:.2f} (MA20)")
    print(f"  └─ 强支撑:   {current * 0.8:.2f} (20%回调位)")

    print()
    print("【当前价格位置】")
    if ma20:
        deviation = (current - ma20) / ma20 * 100
        if deviation > 30:
            print(f"  🔴 价格在MA20上方 {deviation:.1f}%，处于极端超买区")
        elif deviation > 15:
            print(f"  ⚠️ 价格在MA20上方 {deviation:.1f}%，处于明显超买区")
        elif deviation > 5:
            print(f"  🟡 价格在MA20上方 {deviation:.1f}%，处于温和偏高区")
        else:
            print(f"  🟢 价格在MA20附近，处于合理区间")


def print_detailed_report(stock_code: str, target_date: str = None):
    """打印深度详细分析报告"""
    # 获取报告数据
    report = generate_detailed_report(stock_code)
    if "error" in report:
        print(f"❌ {report['error']}")
        return

    # 获取历史数据
    hist = get_history_data(stock_code)
    if "error" in hist:
        print(f"❌ {hist['error']}")
        return

    # 如果指定了日期，需要截取历史数据到该日期
    if target_date:
        hist = get_history_data(stock_code)
        if "error" not in hist and hist.get("dates"):
            dates = hist["dates"]
            for i, d in enumerate(dates):
                if d == target_date:
                    # 截取到该日期为止的数据
                    hist["closes"] = hist["closes"][:i+1]
                    hist["highs"] = hist["highs"][:i+1]
                    hist["lows"] = hist["lows"][:i+1]
                    hist["volumes"] = hist["volumes"][:i+1]
                    hist["dates"] = hist["dates"][:i+1]
                    # 重新计算指标
                    closes = hist["closes"]
                    if len(closes) >= 20:
                        hist["ma5"] = sum(closes[-5:]) / 5
                        hist["ma10"] = sum(closes[-10:]) / 10
                        hist["ma20"] = sum(closes[-20:]) / 20
                        hist["rsi_6"] = calculate_rsi(closes, 6)
                        hist["rsi_14"] = calculate_rsi(closes, 14)
                        hist["macd"] = calculate_macd(closes)
                        hist["current_price"] = closes[-1]
                        if len(closes) >= 60:
                            hist["ma60"] = sum(closes[-60:]) / 60
                    break

    # 合并数据（报告中的指标优先）
    for key in ['ma5', 'ma10', 'ma20', 'ma60', 'rsi_6', 'rsi_14',
                'volume_ratio_5', 'volatility_20d']:
        if report.get(key) is None and hist.get(key) is not None:
            report[key] = hist[key]

    # 输出报告
    print()
    print("=" * 70)
    print(f"  {stock_code} {report.get('name', '')} 深度详细分析报告")
    print(f"  分析日期: {target_date or report.get('analysis_date', datetime.now().strftime('%Y-%m-%d'))}")
    print("=" * 70)
    print()

    # 核心结论
    print("【核心结论】")
    print(f"  {generate_core_conclusion(report, hist)}")
    print()
    print("-" * 70)

    # 各章节
    print()
    print_price_structure_analysis(report, hist)
    print()
    print("-" * 70)

    print()
    print_rsi_deep_analysis(report, hist)
    print()
    print("-" * 70)

    print()
    print_macd_deep_analysis(report, hist)
    print()
    print("-" * 70)

    print()
    print_volume_analysis(report, hist)
    print()
    print("-" * 70)

    print()
    print_risk_assessment(report, hist)
    print()
    print("-" * 70)

    print()
    print_operation_advice(report, hist)
    print()
    print("-" * 70)

    print()
    print_key_levels(report, hist)
    print()

    print("=" * 70)
    print()
    print("📌 免责声明：本报告基于技术分析，仅供参考，不构成投资建议。")
    print("   投资有风险，入市需谨慎。请结合自身风险承受能力独立做出投资决策。")
    print()


if __name__ == "__main__":
    import sys
    code = sys.argv[1] if len(sys.argv) > 1 else "00100"
    date = sys.argv[2] if len(sys.argv) > 2 else None
    print_detailed_report(code, date)
