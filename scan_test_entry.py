"""
测试入场扫描器 - 美股+港股版
基于 测试入场_原则与判定标准.md 的 8 条件 + 3 过滤器

使用方法:
    python scan_test_entry.py us    # 扫描美股
    python scan_test_entry.py hk    # 扫描港股
    python scan_test_entry.py       # 默认扫描全部

功能:
    1. 扫描美股或港股清单
    2. 检测弹簧(Spring) + 测试(Test) 形态
    3. 用 8 条件 + 3 过滤器打分
    4. 输出排序结果
"""
import sys
import os
from datetime import datetime, timedelta

# 修复 Windows GBK 编码问题
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.history_fetcher import fetch_history_data
import statistics


# 默认扫描的美股清单
DEFAULT_US_STOCKS = [
    # 科技巨头
    "AAPL", "MSFT", "GOOGL", "NVDA", "META", "AMZN",
    # 高波动科技
    "TSLA", "AMD", "INTC", "PLTR", "SMCI", "ARM", "AVGO",
    # 中概股
    "NIO", "XPEV", "LI", "BABA", "JD", "PDD", "BIDU",
    # 加密相关
    "COIN", "MSTR", "MARA", "RIOT",
    # 网红股 / 高波动
    "GME", "AMC",
]


# 美股科技板块专用清单
TECH_US_STOCKS = [
    # 科技巨头(Big Tech)
    "AAPL",  # 苹果
    "MSFT",  # 微软
    "GOOGL", # 谷歌
    "NVDA",  # 英伟达
    "META",  # Meta
    "AMZN",  # 亚马逊
    # 半导体
    "AMD",   # AMD
    "INTC",  # 英特尔
    "ARM",   # ARM Holdings
    "AVGO",  # 博通
    "QCOM",  # 高通
    "MRVL",  # Marvell
    "MU",    # 美光
    "TSM",   # 台积电
    "ASML",  # 阿斯麦
    # AI / 软件
    "PLTR",  # Palantir
    "SMCI",  # 超微
    "CRWD",  # CrowdStrike
    "PANW",  # Palo Alto
    "ZS",    # Zscaler
    "SNOW",  # Snowflake
    "CRM",   # Salesforce
    "ORCL",  # 甲骨文
    "ADBE",  # Adobe
    "NOW",   # ServiceNow
    # 网络/通信
    "NFLX",  # Netflix
    "UBER",  # Uber
    "ABNB",  # Airbnb
]


# 默认扫描的港股清单
DEFAULT_HK_STOCKS = [
    # 互联网巨头
    "00700",  # 腾讯
    "09988",  # 阿里
    "03690",  # 美团
    "01810",  # 小米
    "01024",  # 快手
    "09999",  # 网易
    "09618",  # 京东
    "09888",  # 百度
    "09961",  # 携程
    "03888",  # 金山
    # 新能源车
    "01211",  # 比亚迪
    "09866",  # 蔚来
    "09868",  # 小鹏
    "02015",  # 理想
    "00175",  # 吉利
    "02333",  # 长城
    # 半导体 / 硬科技
    "00981",  # 中芯国际
    "01347",  # 华虹半导体
    "01478",  # 丘钛科技
    "02382",  # 舜宇光学
    # 生物医药
    "01877",  # 君实生物
    "09926",  # 药明康德
    "01093",  # 石药集团
    "06160",  # 百济神州
    # AI / 智能驾驶
    "00220",  # 统一企业(食品)
    "03896",  # 金山云
    # 中概股回港
    "09626",  # 哔哩哔哩
    "06618",  # 京东健康
    # 用户的自定义选股
    "02768",  # 国恩科技
    "01286",  # 鹰普精密
    "06166",  # 剑桥科技
    "07709",  # 南方 2 倍做多海力士
]


def calc_ma(data, idx, period):
    """计算移动平均线"""
    if idx < period - 1:
        return None
    closes = [data[i]['close'] for i in range(idx - period + 1, idx + 1)]
    return sum(closes) / period


def detect_spring_test(data, lookback_days=30):
    """
    检测弹簧 + 测试形态

    返回:
        list of dict: 每个包含 spring_idx, test_idx, scores
    """
    if len(data) < 30:
        return []

    patterns = []
    n = len(data)

    # 在最近 lookback_days 中寻找弹簧
    for spring_idx in range(max(0, n - lookback_days), n - 1):
        spring_day = data[spring_idx]
        spring_low = spring_day['low']
        spring_volume = spring_day['volume']

        # === 条件 1: 新低(20 日内最低) ===
        prior_lows = [data[i]['low'] for i in range(max(0, spring_idx - 20), spring_idx)]
        if not prior_lows:
            continue
        min_prior_low = min(prior_lows)
        if spring_low >= min_prior_low:
            continue

        # === 条件 2: 量缩或抛售高潮 ===
        prior_volumes = [data[i]['volume'] for i in range(max(0, spring_idx - 5), spring_idx)]
        avg_volume_5 = sum(prior_volumes) / len(prior_volumes) if prior_volumes else spring_volume

        prior_volumes_20 = [data[i]['volume'] for i in range(max(0, spring_idx - 20), spring_idx)]
        avg_volume_20 = sum(prior_volumes_20) / len(prior_volumes_20) if prior_volumes_20 else spring_volume

        is_low_volume = spring_volume < avg_volume_5 * 0.7
        is_selling_climax = spring_volume > avg_volume_5 * 1.5  # 抛售高潮

        if not (is_low_volume or is_selling_climax):
            continue

        # === 条件 3: 反弹(弹簧后 1-5 天) ===
        # 找弹簧后的反弹日
        rebound_idx = None
        for k in range(spring_idx + 1, min(spring_idx + 6, n)):
            day = data[k]
            change = (day['close'] - spring_day['close']) / spring_day['close'] * 100
            if change > 3:  # 至少 3% 反弹
                rebound_idx = k
                break

        if rebound_idx is None:
            continue

        # 反弹幅度判定
        rebound_change = (data[rebound_idx]['close'] - spring_day['close']) / spring_day['close'] * 100
        spring_change = (spring_day['close'] - data[spring_idx-1]['close']) / data[spring_idx-1]['close'] * 100 if spring_idx > 0 else -5

        # === 条件 4-6: 测试日 ===
        # 找弹簧后的测试日(2-5 天内, 收盘 > 弹簧低 + 量 < 弹簧量)
        test_candidates = []
        for k in range(spring_idx + 1, min(spring_idx + 6, n)):
            day = data[k]
            # 条件 4: 测试日最低 > 弹簧日最低
            if day['low'] <= spring_low:
                continue
            # 条件 5: 测试日量 < 弹簧日量
            if day['volume'] > spring_volume * 1.0:
                continue
            # 条件 6: K 线实体小
            body = abs(day['close'] - day['open'])
            total_range = day['high'] - day['low']
            if total_range > 0 and body / total_range > 0.7:
                continue  # 大实体,不是测试

            test_candidates.append(k)

        if not test_candidates:
            continue

        # 选最后一个测试日(最新)
        test_idx = test_candidates[-1]

        # 计算评分
        scores = score_pattern(data, spring_idx, rebound_idx, test_idx, spring_low, spring_volume, avg_volume_5, avg_volume_20, spring_change)

        patterns.append({
            'spring_idx': spring_idx,
            'rebound_idx': rebound_idx,
            'test_idx': test_idx,
            'scores': scores,
            'spring_low': spring_low,
            'spring_volume': spring_volume,
        })

    return patterns


def score_pattern(data, spring_idx, rebound_idx, test_idx, spring_low, spring_volume, avg_volume_5, avg_volume_20, spring_change):
    """
    对检测到的弹簧+测试形态打分

    应用 8 个核心条件 + 3 个过滤器
    """
    scores = {
        'conditions': {},
        'filters': {},
        'total': 0,
        'rating': '',
        'action': '',
    }

    spring_day = data[spring_idx]
    test_day = data[test_idx]
    rebound_day = data[rebound_idx]

    rebound_change = (rebound_day['close'] - spring_day['close']) / spring_day['close'] * 100
    days_between = test_idx - spring_idx

    # === 条件 1: 新低 ===
    scores['conditions']['1_新低'] = 1

    # === 条件 2: 量缩 ===
    if spring_volume < avg_volume_5 * 0.7:
        scores['conditions']['2_量缩'] = 1
    elif spring_volume > avg_volume_5 * 1.5:
        scores['conditions']['2_量缩'] = 0.5  # 抛售高潮,部分满足
        scores['is_selling_climax'] = True
    else:
        scores['conditions']['2_量缩'] = 0

    # === 条件 3: 反弹 ===
    if 3 <= rebound_change <= 15:
        scores['conditions']['3_反弹'] = 1
    elif rebound_change > 15:
        scores['conditions']['3_反弹'] = 0.5  # 略高
    else:
        scores['conditions']['3_反弹'] = 0

    # === 条件 4: 测试日位置 ===
    if test_day['low'] > spring_low:
        scores['conditions']['4_测试位置'] = 1
    else:
        scores['conditions']['4_测试位置'] = 0

    # === 条件 5: 测试日量 ===
    if test_day['volume'] < spring_volume:
        scores['conditions']['5_测试量'] = 1
    elif test_day['volume'] < spring_volume * 1.3:
        scores['conditions']['5_测试量'] = 0.5
    else:
        scores['conditions']['5_测试量'] = 0

    # === 条件 6: 测试 K 线 ===
    body = abs(test_day['close'] - test_day['open'])
    total_range = test_day['high'] - test_day['low']
    if total_range > 0:
        body_ratio = body / total_range
        if body_ratio < 0.5:
            scores['conditions']['6_测试K线'] = 1
        else:
            scores['conditions']['6_测试K线'] = 0
    else:
        scores['conditions']['6_测试K线'] = 1  # 十字星

    # === 条件 7: 均线 ===
    ma10 = calc_ma(data, test_idx, 10)
    ma20 = calc_ma(data, test_idx, 20)
    if ma10 and ma20 and test_day['close'] > ma10 and test_day['close'] > ma20:
        scores['conditions']['7_均线'] = 1
    elif ma10 and test_day['close'] > ma10:
        scores['conditions']['7_均线'] = 0.5
    else:
        scores['conditions']['7_均线'] = 0

    # === 条件 8: 时间窗口 ===
    if 2 <= days_between <= 5:
        scores['conditions']['8_时间窗口'] = 1
    elif days_between == 1 or days_between > 5:
        scores['conditions']['8_时间窗口'] = 0
    else:
        scores['conditions']['8_时间窗口'] = 0.5

    # === 过滤器 1: 反弹幅度 ===
    if spring_change != 0:
        rebound_ratio = rebound_change / abs(spring_change)
        if rebound_ratio < 0.3:
            scores['filters']['1_反弹幅度'] = 1
        else:
            scores['filters']['1_反弹幅度'] = -2
    else:
        scores['filters']['1_反弹幅度'] = 0

    # === 过滤器 2: 整体下跌 ===
    # 计算弹簧前 30 天的最高点
    lookback_start = max(0, spring_idx - 30)
    high_prior = max(data[i]['high'] for i in range(lookback_start, spring_idx))
    overall_drop = (high_prior - spring_low) / high_prior * 100
    if overall_drop > 30:
        scores['filters']['2_整体下跌'] = 1
    elif overall_drop > 20:
        scores['filters']['2_整体下跌'] = 0.5
    else:
        scores['filters']['2_整体下跌'] = -2

    # === 过滤器 3: 横盘期 ===
    # 弹簧前 5-20 天是否有缩量整理
    if spring_idx >= 10:
        pre_volumes = [data[i]['volume'] for i in range(spring_idx - 10, spring_idx)]
        if pre_volumes:
            vol_trend = pre_volumes[-1] / pre_volumes[0] if pre_volumes[0] > 0 else 1
            if vol_trend < 0.8:  # 缩量 20%+
                scores['filters']['3_横盘期'] = 1
            else:
                scores['filters']['3_横盘期'] = 0
        else:
            scores['filters']['3_横盘期'] = 0
    else:
        scores['filters']['3_横盘期'] = 0

    # === 计算总分 ===
    condition_total = sum(scores['conditions'].values())
    filter_total = sum(scores['filters'].values())
    total = condition_total + filter_total

    scores['total'] = round(total, 1)
    scores['rebound_change'] = round(rebound_change, 2)
    scores['overall_drop'] = round(overall_drop, 1)
    scores['days_between'] = days_between

    # 评级
    if total >= 8:
        scores['rating'] = '⭐⭐⭐⭐⭐ 完美'
        scores['action'] = '主仓位入场(60-70%)'
    elif total >= 7:
        scores['rating'] = '⭐⭐⭐⭐ 优秀'
        scores['action'] = '入场 50-60%'
    elif total >= 6:
        scores['rating'] = '⭐⭐⭐ 合格'
        scores['action'] = '试探仓位(30-40%)'
    elif total >= 5:
        scores['rating'] = '⭐⭐ 勉强'
        scores['action'] = '轻仓试探(20%)'
    else:
        scores['rating'] = '❌ 不入场'
        scores['action'] = '观望'

    return scores


def scan_stock(stock_code):
    """扫描单只股票"""
    print(f"\n📊 扫描 {stock_code}...")

    data = fetch_history_data(stock_code, days=60)
    if not data or len(data) < 30:
        print(f"   ❌ 数据不足({len(data) if data else 0} 条)")
        return []

    patterns = detect_spring_test(data)

    if not patterns:
        print(f"   ⚠️ 未发现测试入场形态")
        return []

    current_idx = len(data) - 1
    results = []
    for p in patterns:
        spring_day = data[p['spring_idx']]
        test_day = data[p['test_idx']]
        rebound_day = data[p['rebound_idx']]
        current_day = data[current_idx]

        # 🆕 判断形态是否仍可入场
        valid, status = is_pattern_valid(data, p['test_idx'], current_idx)

        print(f"   {'✅' if valid else '⚠️'} 发现形态 [{status}]:")
        print(f"      弹簧日: {spring_day['date']} 低 {spring_day['low']:.2f} 量 {spring_day['volume']:,}")
        print(f"      反弹日: {rebound_day['date']} 涨 {p['scores']['rebound_change']:.2f}%")
        print(f"      测试日: {test_day['date']} 低 {test_day['low']:.2f} 量 {test_day['volume']:,}")
        print(f"      当前: {current_day['date']} 收 {current_day['close']:.2f}")
        print(f"      评分: {p['scores']['total']}/9 {p['scores']['rating']}")
        print(f"      状态: {status}")

        results.append({
            'stock': stock_code,
            'spring_date': spring_day['date'],
            'spring_low': spring_day['low'],
            'spring_volume': spring_day['volume'],
            'rebound_date': rebound_day['date'],
            'rebound_change': p['scores']['rebound_change'],
            'test_date': test_day['date'],
            'test_low': test_day['low'],
            'test_volume': test_day['volume'],
            'current_price': current_day['close'],
            'current_date': current_day['date'],
            'current_low': current_day['low'],
            'scores': p['scores'],
            'is_valid': valid,
            'validity_status': status,
        })

    return results


def is_pattern_valid(data, test_idx, current_idx, max_days=5, gain_threshold=15.0):
    """
    判断检测到的形态是否仍然有效(可以入场)

    判断标准:
    1. 形态出现后不超过 max_days 天(过期)
    2. 当前价格 > 测试入场价 × 0.97(没跌破)
    3. 当前价格 < 测试入场价 × (1 + gain_threshold/100)(没涨太多)
    4. 弹簧后到当前没有出现新的更低点(没破位)

    返回:
        (bool, str): (是否有效, 状态说明)
    """
    test_day = data[test_idx]
    current_day = data[current_idx]
    days_since = current_idx - test_idx

    # 标准 1: 过期(超过 max_days 天)
    if days_since > max_days:
        return False, f"已过期({days_since}天前)"

    # 标准 2: 已跌破测试入场价
    if current_day['low'] <= test_day['low'] * 0.97:
        return False, "已跌破(止损)"

    # 标准 3: 已涨太多
    gain = (current_day['close'] - test_day['close']) / test_day['close'] * 100
    if gain > gain_threshold:
        return False, f"已涨太多({gain:+.1f}%)"

    # 标准 4: 出现新的更低点(破位)
    after_test_low = min(data[i]['low'] for i in range(test_idx, current_idx + 1))
    if after_test_low < test_day['low'] * 0.98:
        return False, "已破位(更低点)"

    # 计算浮盈
    gain_pct = (current_day['close'] - test_day['close']) / test_day['close'] * 100
    return True, f"仍有效({days_since}天前,浮盈{gain_pct:+.1f}%)"


def main():
    # 解析命令行参数
    market = "all"  # 默认全部
    use_tech = False
    if len(sys.argv) > 1:
        arg = sys.argv[1].lower()
        if arg in ["us", "hk"]:
            market = arg
        elif arg in ["all", "both"]:
            market = "all"
        elif arg in ["tech"]:
            market = "us"
            use_tech = True
        elif arg in ["help", "-h", "--help"]:
            print("使用方法:")
            print("  python scan_test_entry.py us      # 只扫描美股")
            print("  python scan_test_entry.py hk      # 只扫描港股")
            print("  python scan_test_entry.py tech    # 只扫描美股科技板块")
            print("  python scan_test_entry.py         # 扫描全部")
            return

    print("=" * 70)
    market_label = '美股科技板块' if use_tech else ('港股版' if market == 'hk' else '美股+港股版' if market == 'all' else '美股版')
    print(f"🎯 测试入场扫描器 - {market_label}")
    print("=" * 70)
    print(f"扫描时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"评分标准: 测试入场_原则与判定标准.md (8 条件 + 3 过滤器)")

    # 选择股票列表
    if use_tech:
        us_list = TECH_US_STOCKS
    else:
        us_list = DEFAULT_US_STOCKS

    if use_tech:
        print(f"扫描股票数: {len(us_list)} (科技板块)")
    elif market == "us":
        print(f"扫描股票数: {len(us_list)}")
    elif market == "hk":
        print(f"扫描股票数: {len(DEFAULT_HK_STOCKS)}")
    else:
        print(f"扫描股票数: 美股 {len(us_list)} + 港股 {len(DEFAULT_HK_STOCKS)}")
    print("=" * 70)

    all_results = []

    # 确定扫描列表
    if market in ["us", "all"]:
        print(f"\n🇺🇸 扫描美股 ({len(us_list)} 只)...")
        for stock in us_list:
            try:
                results = scan_stock(stock)
                all_results.extend(results)
            except Exception as e:
                print(f"   ❌ 扫描 {stock} 失败: {e}")

    if market in ["hk", "all"]:
        print(f"\n🇭🇰 扫描港股 ({len(DEFAULT_HK_STOCKS)} 只)...")
        for stock in DEFAULT_HK_STOCKS:
            try:
                results = scan_stock(stock)
                all_results.extend(results)
            except Exception as e:
                print(f"   ❌ 扫描 {stock} 失败: {e}")

    # 按"是否仍有效"分组
    valid_results = [r for r in all_results if r['is_valid']]
    invalid_results = [r for r in all_results if not r['is_valid']]

    # 各自按总分排序
    valid_results.sort(key=lambda x: x['scores']['total'], reverse=True)
    invalid_results.sort(key=lambda x: x['scores']['total'], reverse=True)

    # 输出汇总
    print("\n" + "=" * 70)
    print(f"📊 扫描结果汇总")
    print("=" * 70)

    if not all_results:
        print("\n❌ 未发现任何符合测试入场形态的股票")
        print("   建议:")
        print("   1. 扩大扫描范围")
        print("   2. 调整扫描参数")
        print("   3. 等待更好的市场环境")
        return

    # ====== 第一部分:仍可入场的形态 ======
    print(f"\n{'=' * 70}")
    print(f"✅ 仍可入场的形态({len(valid_results)} 个)")
    print(f"{'=' * 70}")

    if not valid_results:
        print("\n⚠️ 当前没有仍可入场的形态!")
        print("   💡 建议:等待回调,或观察历史形态是否再次出现")
    else:
        for r in valid_results:
            s = r['scores']
            print(f"\n{'─' * 70}")
            print(f"📈 {r['stock']} | 评分 {s['total']}/9 | {s['rating']}")
            print(f"   状态: {r['validity_status']}")
            print(f"   建议: {s['action']}")
            print(f"   弹簧日: {r['spring_date']} 低 ${r['spring_low']:.2f} 量 {r['spring_volume']:,}")
            print(f"   反弹日: {r['rebound_date']} +{r['rebound_change']:.2f}%")
            print(f"   测试日: {r['test_date']} 低 ${r['test_low']:.2f} 量 {r['test_volume']:,}")
            print(f"   当前: ${r['current_price']:.2f} ({r['current_date']})")
            print(f"   整体跌幅: {s['overall_drop']:.1f}%")
            print(f"   浮盈: {((r['current_price'] - r['test_low']) / r['test_low'] * 100):+.2f}%")

            # 显示得分明细
            print(f"   条件得分:")
            for k, v in s['conditions'].items():
                emoji = '✅' if v == 1 else ('⚠️' if v == 0.5 else '❌')
                print(f"      {emoji} {k}: {v}")

    # ====== 第二部分:已失效的形态(供参考) ======
    print(f"\n{'=' * 70}")
    print(f"⚠️  已失效的形态({len(invalid_results)} 个,仅供参考)")
    print(f"{'=' * 70}")

    for r in invalid_results:
        s = r['scores']
        print(f"\n   📉 {r['stock']} | {r['validity_status']} | 评分 {s['total']}/9")
        print(f"      测试日: {r['test_date']} 低 ${r['test_low']:.2f}")
        print(f"      当前: ${r['current_price']:.2f}")
        print(f"      浮盈: {((r['current_price'] - r['test_low']) / r['test_low'] * 100):+.2f}%")

    # ====== 最佳入场标的(仅有效) ======
    print("\n" + "=" * 70)
    print("🎯 最佳入场标的(仍有效 + 得分 ≥ 6)")
    print("=" * 70)

    best = [r for r in valid_results if r['scores']['total'] >= 6]

    if not best:
        print("\n⚠️ 当前没有高分入场标的,建议观望")
        print("   (要么没有符合的形态,要么都已失效)")
    else:
        for r in best:
            s = r['scores']
            print(f"\n⭐ {r['stock']} (得分 {s['total']}/9)")
            print(f"   测试入场价: ${r['test_low']:.2f}")
            print(f"   止损位: ${r['spring_low'] * 0.97:.2f}(弹簧低 × 0.97)")
            print(f"   当前价: ${r['current_price']:.2f}")
            print(f"   浮盈: {((r['current_price'] - r['test_low']) / r['test_low'] * 100):+.2f}%")
            print(f"   状态: {r['validity_status']}")

    print("\n" + "=" * 70)
    print(f"扫描完成,共发现 {len(all_results)} 个形态")
    print(f"  ✅ 仍可入场: {len(valid_results)}")
    print(f"  ⚠️  已失效: {len(invalid_results)}")
    print()
    print(f"按评分:")
    print(f"  ⭐⭐⭐⭐⭐ 完美(8-9 分): {len([r for r in all_results if r['scores']['total'] >= 8])}")
    print(f"  ⭐⭐⭐⭐ 优秀(7-8 分): {len([r for r in all_results if 7 <= r['scores']['total'] < 8])}")
    print(f"  ⭐⭐⭐ 合格(6-7 分): {len([r for r in all_results if 6 <= r['scores']['total'] < 7])}")
    print(f"  ⭐⭐ 勉强(5-6 分): {len([r for r in all_results if 5 <= r['scores']['total'] < 6])}")
    print("=" * 70)


if __name__ == "__main__":
    main()