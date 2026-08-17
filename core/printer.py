"""格式化输出模块"""
from typing import Dict, Any


def format_number(num: float, decimal: int = 2) -> str:
    """格式化数字"""
    if num is None:
        return "N/A"
    if abs(num) >= 1e8:
        return f"{num/1e8:.2f}亿"
    elif abs(num) >= 1e4:
        return f"{num/1e4:.2f}万"
    else:
        return f"{num:.{decimal}f}"


def format_price(price: float) -> str:
    """格式化价格"""
    if price is None:
        return "N/A"
    return f"{price:.2f}"


def print_report(data: Dict[str, Any]) -> None:
    """打印分析报告"""
    stock_code = data["stock_code"]
    name = data["name"]
    price = data["current_price"]
    change_pct = data["change_pct"]
    t_zone = data["t_zone"]

    # 头部
    print(f"\n{stock_code} {name}\n")

    # 持仓信息
    position = data.get('position')
    if position and position.get('buy_price'):
        pnl = position.get('pnl')
        pnl_pct = position.get('pnl_pct')
        pnl_str = f"{pnl:+.2f}" if pnl else "N/A"
        pnl_pct_str = f"{pnl_pct:+.2f}%" if pnl_pct else "N/A"
        print(f"│ 持仓 │ 买入价{position['buy_price']}，当前盈亏 {pnl_pct_str} ({pnl_str}) │")

    # 当前价和涨跌幅
    print(f"│ 当前价 │ {format_price(price)} ({change_pct:+.2f}%) │")

    # 真实获取的量比和成交量
    vol_ratio = data.get('volume_ratio_5')
    volume = data.get('volume')
    if vol_ratio:
        print(f"│ 量比 │ {vol_ratio:.2f}x │")
    if volume:
        print(f"│ 成交量 │ {volume:,.0f} │")

    # 均线 - 只显示真实获取的数据
    ma5 = data.get('ma5')
    ma10 = data.get('ma10')
    ma20 = data.get('ma20')
    ma60 = data.get('ma60')

    # 只显示非估算的均线（估算值是 current_price * 0.995 这种）
    if ma5 and ma5 != price * 0.995:
        print(f"│ 5日均 │ {format_price(ma5)} │")
    if ma10 and ma10 != price * 0.99:
        print(f"│ 10日均 │ {format_price(ma10)} │")
    if ma20 and ma20 != price * 0.98:
        print(f"│ 20日均 │ {format_price(ma20)} │")
    if ma60 and ma60 != price * 0.96:
        print(f"│ 60日均 │ {format_price(ma60)} │")

    # 当天均价 (取开盘和收盘的平均)
    open_price = data.get('open') or price
    avg_price = (price + open_price) / 2
    print(f"│ 当天均价 │ {format_price(avg_price)} │")

    # 做T建议
    print(f"│ 买入建议 │ {format_price(t_zone['buy_price'])} (-{t_zone['target_gain']}%) │")
    print(f"│ 卖出建议 │ {format_price(t_zone['sell_price'])} (+{t_zone['target_gain']}%) │")

    # 波动率
    volatility = data.get('volatility_20d')
    if volatility:
        print(f"│ 波动率 │ {volatility:.2f}% │")

    # ====== 技术指标 ======
    # RSI
    rsi_6 = data.get('rsi_6')
    rsi_14 = data.get('rsi_14')
    if rsi_6:
        rsi_status = "超买" if rsi_6 >= 80 else "超卖" if rsi_6 <= 20 else "正常"
        print(f"│ RSI(6) │ {rsi_6:.1f} ({rsi_status}) │")
    if rsi_14:
        rsi_status = "超买" if rsi_14 >= 80 else "超卖" if rsi_14 <= 20 else "正常"
        print(f"│ RSI(14) │ {rsi_14:.1f} ({rsi_status}) │")

    # MACD
    macd_dif = data.get('macd_dif')
    macd_dea = data.get('macd_dea')
    macd_hist = data.get('macd_histogram')
    if macd_dif is not None and macd_dea is not None:
        macd_signal = "金叉" if macd_dif > macd_dea else "死叉" if macd_dif < macd_dea else "纠缠"
        hist_str = f"{macd_hist:+.2f}" if macd_hist is not None else "N/A"
        print(f"│ MACD │ DIF:{macd_dif:.2f} DEA:{macd_dea:.2f} ({macd_signal}) 柱:{hist_str} │")

    # KDJ
    kdj_k = data.get('kdj_k')
    kdj_d = data.get('kdj_d')
    kdj_j = data.get('kdj_j')
    if kdj_k:
        kdj_signal = "超买" if kdj_k >= 80 else "超卖" if kdj_k <= 20 else "正常"
        print(f"│ KDJ │ K:{kdj_k:.1f} D:{kdj_d:.1f} J:{kdj_j:.1f} ({kdj_signal}) │")

    # 布林带
    boll_upper = data.get('boll_upper')
    boll_middle = data.get('boll_middle')
    boll_lower = data.get('boll_lower')
    if boll_upper:
        print(f"│ BOLL │ 上:{boll_upper:.2f} 中:{boll_middle:.2f} 下:{boll_lower:.2f} │")

    # AI警示 - 根据情况生成口语化提醒
    ai_warning = generate_warning(data, t_zone)
    print(f"│ AI警示 │ {ai_warning} │")

    # ==================== 量价分析（基于实时数据）====================
    # 只显示真实获取的数据，不显示历史估算数据
    vpa = data.get('volume_price_analysis')
    realtime_vol_ratio = data.get('volume_ratio_5')

    if realtime_vol_ratio:
        print("")
        print("=" * 50)
        print("  📊 量价分析（实时数据）")
        print("=" * 50)

        # 今日量比（来自实时API）
        print(f"\n【今日量比】")
        if realtime_vol_ratio >= 2.0:
            ratio_note = "⚡️ 明显放量"
        elif realtime_vol_ratio >= 1.5:
            ratio_note = "✅ 温和放量"
        elif realtime_vol_ratio >= 1.0:
            ratio_note = "➖ 正常"
        else:
            ratio_note = "⚠️ 缩量"
        print(f"    {realtime_vol_ratio:.2f}x ({ratio_note})")

        # 今日涨幅
        print(f"\n【今日涨幅】")
        print(f"    {change_pct:+.2f}%")

        # 成交量
        volume = data.get('volume')
        if volume:
            print(f"\n【成交量】")
            print(f"    {volume:,.0f} 股")

        # 前5日平均成交量（反推）
        if realtime_vol_ratio and volume and realtime_vol_ratio > 0:
            avg_vol_5 = volume / realtime_vol_ratio
            print(f"\n【前5日平均成交量（反推）】")
            print(f"    {avg_vol_5:,.0f} 股")

        print("")
        print("=" * 50)


def generate_warning(data: Dict, t_zone: Dict) -> str:
    """生成智能的AI警示 - 基于股票具体情况给出个性化建议"""
    warnings = []

    stock_code = data.get('stock_code', '')
    name = data.get('name', '')
    current_price = data.get('current_price', 0)
    change_pct = data.get('change_pct', 0)
    ma20 = data.get('ma20', 0)
    ma5 = data.get('ma5', 0)
    volatility = data.get('volatility_20d', 0)
    up_days = data.get('up_days', 0)
    position = data.get('position')

    # ========== 1. 识别股票类型 ==========
    is_leverage_etf = stock_code.startswith('0') and '倍' in name  # 杠杆ETF: 0开头+倍
    is_etf = 'ETF' in name or '基金' in name or '倍' in name
    is_blue_chip = current_price > 50 and volatility and volatility < 5  # 高价+低波动=蓝筹

    # ========== 2. 基于持仓盈亏情况 ==========
    if position and position.get('pnl_pct') is not None:
        pnl_pct = position['pnl_pct']
        pnl = position.get('pnl', 0)
        buy_price = position.get('buy_price', 0)

        if pnl_pct < -50:
            # 大幅亏损
            if is_leverage_etf:
                warnings.append(f"杠杆ETF已经亏了{pnl_pct:.1f}%，时间是你的敌人，建议装死别看")
            elif buy_price > 0 and current_price < buy_price * 0.5:
                warnings.append(f"已经脚踝斩了，要么躺平要么等反弹，别再加了")
            else:
                warnings.append(f"亏了{pnl_pct:.1f}%，别慌，现在割肉就是真亏了")
        elif pnl_pct < -20:
            warnings.append(f"亏了{pnl_pct:.1f}%，可以考虑等反弹减仓")
        elif pnl_pct < -5:
            warnings.append(f"小亏{pnl_pct:.1f}%，再等等看，别急着割")
        elif pnl_pct > 20:
            warnings.append(f"赚了{pnl_pct:.1f}%，可以考虑分批落袋为安了")
        elif pnl_pct > 10:
            warnings.append(f"盈利{pnl_pct:.1f}%，可以考虑设个止盈了")

    # ========== 3. 基于涨跌情况 ==========
    if change_pct > 10:
        # 大涨
        if is_leverage_etf:
            warnings.append(f"涨了{change_pct:.1f}%，杠杆ETF悠着点，明天可能还涨")
        else:
            warnings.append(f"今天涨了{change_pct:.1f}%，别追了，等回调")
    elif change_pct > 5:
        warnings.append(f"涨了{change_pct:.1f}%，可以关注但别冲动")
    elif change_pct < -10:
        # 大跌
        if is_leverage_etf:
            warnings.append(f"跌了{abs(change_pct):.1f}%，做空ETF正常现象")
        else:
            warnings.append(f"跌了{abs(change_pct):.1f}%，如果看好可以小仓位补一点")
    elif change_pct < -5:
        warnings.append(f"跌了{abs(change_pct):.1f}%，看看支撑位能不能稳住")

    # ========== 4. 基于均线位置 ==========
    if ma20 and current_price:
        diff_pct = (current_price - ma20) / ma20 * 100
        if diff_pct > 15:
            warnings.append(f"价格比20日线高{diff_pct:.1f}%，小心高位风险")
        elif diff_pct < -10:
            if is_blue_chip:
                warnings.append(f"偏离20日线{diff_pct:.1f}%，蓝筹股有点超卖了")
            else:
                warnings.append(f"跌破20日线{diff_pct:.1f}%，弱势明显")

    # ========== 5. 基于连续上涨/下跌 ==========
    if up_days >= 5:
        warnings.append(f"连涨{up_days}天 了，随时可能回调，注意风险")
    elif up_days >= 3:
        warnings.append(f"连涨{up_days}天了，留意盘中和后期的回调")
    elif up_days <= -3:
        warnings.append(f"连跌{abs(up_days)}天了，如果基本面没问题可能是机会")

    # ========== 6. 基于波动率 ==========
    if volatility:
        if volatility > 15:
            if is_leverage_etf:
                warnings.append(f"波动率{volatility:.1f}%很正常，杠杆ETF就这样")
            else:
                warnings.append(f"波动率{volatility:.1f}%挺大的，谨慎操作")
        elif volatility < 2:
            if not is_blue_chip:
                warnings.append(f"波动率只有{volatility:.1f}%，确实太小了")
        elif 3 <= volatility <= 8:
            warnings.append(f"波动率{volatility:.1f}%适中，适合做T")

    # ========== 7. 综合建议 ==========
    # 如果没有给出任何建议，给一个基础建议
    if not warnings:
        if is_leverage_etf:
            warnings.append("杠杆ETF风险大，了解清楚再玩")
        elif is_blue_chip:
            warnings.append("蓝筹股，拿住别慌")
        else:
            warnings.append("宁可错过不要做错")

    # 限制最多显示3条
    return " │ ".join(warnings[:3])


if __name__ == "__main__":
    # 测试
    mock_data = {
        "stock_code": "07709",
        "name": "XL二南方海力士",
        "current_price": 149.00,
        "change_pct": 1.50,
        "open": 142.40,
        "high": 149.00,
        "low": 142.40,
        "close_yesterday": 146.80,
        "volume": 65974790,
        "ma5": 157.84,
        "ma10": 155.49,
        "ma20": 136.20,
        "ma60": 89.90,
        "ma_position": "above",
        "volatility_20d": 10.90,
        "up_days": 3,
        "t_zone": {
            "target_gain": 7,
            "max_loss": 8,
            "buy_price": 138.57,
            "sell_price": 159.43,
        },
        "position": {
            "buy_price": 157,
            "pnl": -8.00,
            "pnl_pct": -5.10,
        },
    }
    print_report(mock_data)
