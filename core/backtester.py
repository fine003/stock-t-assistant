"""
历史回测模块
基于MySQL历史数据，回测买入信号有效性
"""
from typing import Dict, List
from datetime import datetime, timedelta
from core.database import get_db
from core.rules import RuleEngine
from core.indicators import calculate_all_indicators


class Backtester:
    """回测引擎"""

    def __init__(self):
        self.rule_engine = RuleEngine()

    def run(self, start_date: str = None, end_date: str = None, stock_codes: List[str] = None) -> Dict:
        """
        运行回测

        参数:
            start_date: 开始日期，格式 YYYY-MM-DD
            end_date: 结束日期，格式 YYYY-MM-DD
            stock_codes: 股票代码列表，为None则回测所有

        返回:
        {
            "底部倍量突破": {
                "触发次数": 100,
                "次日上涨概率": 53.2,
                "3日平均收益": 1.8,
                "5日平均收益": 2.5,
                "最大回撤": -8.2
            },
            ...
        }
        """
        if not start_date:
            # 默认回测最近60天
            end_date = datetime.now().strftime('%Y-%m-%d')
            start_date = (datetime.now() - timedelta(days=60)).strftime('%Y-%m-%d')

        print(f"回测区间: {start_date} ~ {end_date}")

        # 初始化统计
        stats = {
            "底部倍量突破": {"触发次数": 0, "收益列表": []},
            "均线多头排列": {"触发次数": 0, "收益列表": []},
            "健康回调": {"触发次数": 0, "收益列表": []},
            "蓝筹股稳健": {"触发次数": 0, "收益列表": []},
        }

        try:
            db = get_db()
            if not db.connect():
                print("❌ 数据库连接失败")
                return {}

            # 获取股票列表
            if not stock_codes:
                # 默认回测预设的股票池
                stock_codes = ["00700", "09988", "03690", "01810", "02319", "01929", "02269"]

            # 对每只股票进行回测
            for code in stock_codes:
                print(f"回测 {code} ...")

                # 获取历史数据
                history = db.get_history(code, 60)
                if len(history) < 20:
                    continue

                # 按日期正序排列
                history = sorted(history, key=lambda x: x['date'])

                # 对每个交易日运行规则引擎
                for i in range(20, len(history) - 5):
                    # 构建当日数据
                    day_data = self._build_day_data(history, i)

                    # 运行规则引擎
                    result = self.rule_engine.evaluate_all_rules(day_data)

                    # 检查触发的买入信号
                    for signal in result.get("buy_signals", []):
                        rule_name = signal["rule_name"]

                        if rule_name in stats:
                            stats[rule_name]["触发次数"] += 1

                            # 计算后续收益
                            future_data = history[i+1:i+6]  # 未来5天
                            if future_data:
                                entry_price = history[i]["close"]
                                收益列表 = []

                                for j, future_day in enumerate(future_data):
                                    future_price = future_day["close"]
                                    ret = (future_price - entry_price) / entry_price * 100
                                    收益列表.append(ret)

                                # 计算收益
                                if len(收益列表) >= 1:
                                    next_day_ret = 收益列表[0]
                                    avg_3d = sum(收益列表[:3]) / min(3, len(收益列表))
                                    avg_5d = sum(收益列表) / len(收益列表)
                                    max_drawdown = min(收益列表) if 收益列表 else 0

                                    stats[rule_name]["收益列表"].append({
                                        "next_day": next_day_ret,
                                        "avg_3d": avg_3d,
                                        "avg_5d": avg_5d,
                                        "max_drawdown": max_drawdown
                                    })

            db.close()

        except Exception as e:
            print(f"❌ 回测出错: {e}")

        # 汇总统计结果
        return self._summarize_stats(stats)

    def _build_day_data(self, history: List[Dict], index: int) -> Dict:
        """构建某一日的数据用于规则评估"""
        day = history[index]

        # 获取历史数据用于计算指标
        past_data = history[:index+1]

        # 简化的数据构建
        data = {
            "stock_code": day.get("code", ""),
            "name": "",
            "current_price": day.get("close", 0),
            "change_pct": day.get("change_pct", 0),
            "volume": day.get("volume", 0),
            "amount": day.get("amount", 0),
            "open": day.get("open", 0),
            "high": day.get("high", 0),
            "low": day.get("low", 0),
            "close_yesterday": history[index-1]["close"] if index > 0 else day.get("close", 0),
            "data_sufficient": len(past_data) >= 20,
        }

        # 计算指标
        closes = [h["close"] for h in past_data if h.get("close")]
        volumes = [h["volume"] for h in past_data if h.get("volume")]

        # 均线
        if len(closes) >= 5:
            data["ma5"] = sum(closes[-5:]) / 5
        if len(closes) >= 10:
            data["ma10"] = sum(closes[-10:]) / 10
        if len(closes) >= 20:
            data["ma20"] = sum(closes[-20:]) / 20
        if len(closes) >= 60:
            data["ma60"] = sum(closes[-60:]) / 60

        # 连续上涨天数
        up_days = 0
        for j in range(len(closes)-1, 0, -1):
            if closes[j] > closes[j-1]:
                up_days += 1
            else:
                break
        data["up_days"] = up_days

        # 量比
        if len(volumes) >= 6:
            avg_vol_5 = sum(volumes[-6:-1]) / 5
            if avg_vol_5 > 0:
                data["volume_ratio_5"] = volumes[-1] / avg_vol_5

        return data

    def _summarize_stats(self, stats: Dict) -> Dict:
        """汇总统计结果"""
        result = {}

        for rule_name, data in stats.items():
            if data["触发次数"] == 0:
                result[rule_name] = {
                    "触发次数": 0,
                    "次日上涨概率": 0,
                    "3日平均收益": 0,
                    "5日平均收益": 0,
                    "最大回撤": 0
                }
                continue

            收益列表 = data.get("收益列表", [])
            if not 收益列表:
                result[rule_name] = {
                    "触发次数": data["触发次数"],
                    "次日上涨概率": 0,
                    "3日平均收益": 0,
                    "5日平均收益": 0,
                    "最大回撤": 0
                }
                continue

            # 计算次日上涨概率
            up_count = sum(1 for r in 收益列表 if r["next_day"] > 0)
            next_day_prob = up_count / len(收益列表) * 100

            # 计算平均收益
            avg_3d = sum(r["avg_3d"] for r in 收益列表) / len(收益列表)
            avg_5d = sum(r["avg_5d"] for r in 收益列表) / len(收益列表)
            max_dd = min(r["max_drawdown"] for r in 收益列表)

            result[rule_name] = {
                "触发次数": data["触发次数"],
                "次日上涨概率": round(next_day_prob, 1),
                "3日平均收益": round(avg_3d, 2),
                "5日平均收益": round(avg_5d, 2),
                "最大回撤": round(max_dd, 2)
            }

        return result


if __name__ == "__main__":
    # 测试回测
    print("=== 测试回测 ===")

    backtester = Backtester()
    result = backtester.run()

    print("\n=== 回测结果 ===")
    for rule_name, stats in result.items():
        print(f"\n{rule_name}:")
        print(f"  触发次数: {stats['触发次数']}")
        print(f"  次日上涨概率: {stats['次日上涨概率']}%")
        print(f"  3日平均收益: {stats['3日平均收益']}%")
        print(f"  5日平均收益: {stats['5日平均收益']}%")
        print(f"  最大回撤: {stats['最大回撤']}%")
