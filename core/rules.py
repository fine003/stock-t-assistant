"""
股票规则引擎 - 配置驱动版
支持从 rules.json 动态加载规则
执行顺序：硬排除 -> 卖出/观望 -> 买入
"""
import json
import os
from typing import Dict, List, Any


class RuleEngine:
    """规则引擎"""

    def __init__(self, config_path: str = None):
        """初始化规则引擎"""
        if config_path is None:
            config_path = os.path.join(
                os.path.dirname(__file__),
                "..",
                "config",
                "rules.json"
            )

        # 加载配置
        if os.path.exists(config_path):
            with open(config_path, 'r', encoding='utf-8') as f:
                self.rules_config = json.load(f)
        else:
            self.rules_config = self._default_config()

        self.rules = self.rules_config.get("rules", {})
        self.categories = self.rules_config.get("categories", {})

        # 加载蓝筹股清单
        self.blue_chip_codes = self._load_blue_chip_codes()

    def _default_config(self) -> Dict:
        """默认配置"""
        return {
            "categories": {
                "buy": {"name": "买入信号", "priority": 3},
                "sell": {"name": "卖出信号", "priority": 2},
                "watch": {"name": "观望", "priority": 1},
                "exclude": {"name": "硬排除", "priority": 0}
            },
            "rules": {}
        }

    def _load_blue_chip_codes(self) -> set:
        """加载蓝筹股清单"""
        blue_chip_path = os.path.join(
            os.path.dirname(__file__),
            "..",
            "config",
            "blue_chip.json"
        )

        try:
            with open(blue_chip_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
                if "blue_chip_stocks" in config:
                    return set(config.get("blue_chip_stocks", {}).keys())
                return set(config.get("blue_chip_codes", []))
        except:
            return set()

    def prepare_stock_data(self, data: Dict) -> Dict:
        """
        预处理股票数据，计算规则所需的衍生字段
        """
        current_price = data.get("current_price", 0)
        ma5 = data.get("ma5")
        ma10 = data.get("ma10")
        ma20 = data.get("ma20")
        ma60 = data.get("ma60")
        up_days = data.get("up_days", 0)
        change_pct = data.get("change_pct", 0)
        volatility = data.get("volatility_20d", 0)
        volume = data.get("volume", 0)
        avg_volume_5 = data.get("avg_volume_5")
        avg_volume_20 = data.get("avg_volume_20")
        amount = data.get("amount", 0)

        # 复制原始数据
        prepared = data.copy()

        # ===== 均线关系 =====
        if ma5 and ma10:
            prepared["ma5_above_ma10"] = ma5 > ma10
        else:
            prepared["ma5_above_ma10"] = False

        if ma10 and ma20:
            prepared["ma10_above_ma20"] = ma10 > ma20
        else:
            prepared["ma10_above_ma20"] = False

        if ma5 and ma20:
            prepared["ma5_above_ma20"] = ma5 > ma20
        else:
            prepared["ma5_above_ma20"] = False

        # ===== 均线空头排列 =====
        if ma5 and ma10:
            prepared["ma5_below_ma10"] = ma5 < ma10
        else:
            prepared["ma5_below_ma10"] = False

        if ma10 and ma20:
            prepared["ma10_below_ma20"] = ma10 < ma20
        else:
            prepared["ma10_below_ma20"] = False

        # ===== 股价与均线关系 =====
        if ma20:
            prepared["price_above_ma20"] = current_price > ma20
            prepared["price_below_ma20"] = current_price < ma20
            prepared["price_vs_ma20_pct"] = round((current_price - ma20) / ma20 * 100, 2)
        else:
            prepared["price_above_ma20"] = False
            prepared["price_below_ma20"] = False
            prepared["price_vs_ma20_pct"] = 0

        if ma60:
            prepared["price_above_ma60"] = current_price > ma60
        else:
            prepared["price_above_ma60"] = False

        # ===== 偏离20日均线 =====
        if ma20 and ma20 > 0:
            prepared["near_ma20"] = abs(current_price - ma20) / ma20 <= 0.05
            prepared["far_above_ma20"] = prepared["price_vs_ma20_pct"] >= 15
        else:
            prepared["near_ma20"] = False
            prepared["far_above_ma20"] = False

        # ===== 连续上涨 =====
        prepared["is_uptrend"] = up_days >= 3

        # ===== 波动率 =====
        prepared["low_volatility"] = volatility and volatility < 3

        # ===== 放量判断 =====
        volume_ratio_5 = data.get("volume_ratio_5")
        if volume_ratio_5:
            prepared["volume_surge"] = volume_ratio_5 >= 1.5
            prepared["volume_normal"] = 1.0 <= volume_ratio_5 < 1.5
            prepared["volume_shrink"] = volume_ratio_5 < 1.0
        else:
            prepared["volume_surge"] = False
            prepared["volume_normal"] = False
            prepared["volume_shrink"] = False

        # ===== 蓝筹股 =====
        stock_code = data.get("stock_code", "")
        prepared["is_blue_chip"] = stock_code in self.blue_chip_codes

        # ===== 涨停判断 =====
        prepared["is_limit_up"] = change_pct >= 9.5
        prepared["is_limit_down"] = change_pct <= -9.5

        # ===== 低流动性判断 =====
        # 20日日均成交额 < 500万港币
        if avg_volume_20 and current_price:
            daily_avg_amount = avg_volume_20 * current_price
            prepared["low_liquidity"] = daily_avg_amount < 5000000
        else:
            prepared["low_liquidity"] = False

        # ===== 换手率 =====
        turnover = data.get("turnover", 0)
        if turnover:
            prepared["high_turnover"] = turnover >= 15
            prepared["normal_turnover"] = 3 <= turnover < 15
        else:
            prepared["high_turnover"] = False
            prepared["normal_turnover"] = False

        # ===== 额外特殊标记 =====
        stock_code = data.get("stock_code", "")
        name = data.get("name", "")

        # 仙股：股价 < 0.1 港元
        prepared["is_penny_stock"] = current_price > 0 and current_price < 0.1

        # 小盘股：股价 < 1 港元
        prepared["is_small_cap"] = current_price > 0 and current_price < 1

        # 内房高风险股
        prepared["is_real_estate_risk"] = self._is_real_estate_risk(name, current_price)

        # 创业板（港股创业板代码通常以8开头且小于1000）
        try:
            code_num = int(stock_code)
            prepared["is_gem"] = stock_code.startswith("8") and code_num < 1000
        except:
            prepared["is_gem"] = False

        # 杠杆ETF
        prepared["is_leverage_etf"] = self._is_leverage_etf(name)

        # 停牌
        prepared["is_suspended"] = data.get("is_suspended", False)

        return prepared

    def _is_leverage_etf(self, name: str) -> bool:
        """识别杠杆ETF"""
        if not name:
            return False

        name_upper = name.upper()
        leverage_keywords = ["倍", "杠杆", "看涨", "看跌", "反向", "2X", "3X"]

        if "ETF" in name_upper and not any(kw in name_upper for kw in leverage_keywords):
            return False

        return any(kw in name_upper for kw in leverage_keywords)

    def _is_real_estate_risk(self, name: str, price: float) -> bool:
        """识别内房高风险股"""
        if not name or not price:
            return False

        if price >= 1:
            return False

        re_keywords = ["地产", "置业", "房产", "恒大", "融创", "碧桂园", "禹洲", "富力", "雅居乐"]

        return any(kw in name for kw in re_keywords)

    def evaluate_all_rules(self, data: Dict) -> Dict:
        """
        评估所有规则

        执行顺序：
        1. 硬排除 (exclude)
        2. 卖出/观望 (sell/watch)
        3. 买入 (buy)
        """
        # 预处理数据
        prepared = self.prepare_stock_data(data)

        # 评估各类规则
        buy_signals = self._evaluate_category(prepared, "buy")
        sell_signals = self._evaluate_category(prepared, "sell")
        watch_signals = self._evaluate_category(prepared, "watch")
        exclude_signals = self._evaluate_category(prepared, "exclude")

        # 判断是否有各类型信号
        has_buy = len(buy_signals) > 0
        has_sell = len(sell_signals) > 0
        has_watch = len(watch_signals) > 0
        has_exclude = len(exclude_signals) > 0

        # 计算总分（买入信号的priority总和）
        total_score = sum(s.get("priority", 0) for s in buy_signals)

        return {
            "stock_code": data.get("stock_code", ""),
            "name": data.get("name", ""),
            "current_price": data.get("current_price", 0),
            "change_pct": data.get("change_pct", 0),
            "ma5": data.get("ma5"),
            "ma10": data.get("ma10"),
            "ma20": data.get("ma20"),
            "up_days": data.get("up_days", 0),
            "volatility_20d": data.get("volatility_20d", 0),
            "buy_signals": buy_signals,
            "sell_signals": sell_signals,
            "watch_signals": watch_signals,
            "exclude_signals": exclude_signals,
            "has_buy_signal": has_buy,
            "has_sell_signal": has_sell,
            "has_watch_signal": has_watch,
            "has_exclude": has_exclude,
            "total_score": total_score,
            "prepared_data": prepared,
            "turnover": data.get("turnover"),
            "volume_ratio_5": data.get("volume_ratio_5"),
            "daily_amount": data.get("amount"),
            "volume": data.get("volume", 0),
            "amount": data.get("amount", 0),
        }

    def _evaluate_category(self, prepared: Dict, category: str) -> List[Dict]:
        """
        评估指定类别的所有规则

        Args:
            prepared: 预处理后的股票数据
            category: 类别 (buy/sell/watch/exclude)

        Returns:
            符合规则的信号列表
        """
        signals = []

        # 遍历所有规则，找到属于该类别的
        for rule_name, rule_config in self.rules.items():
            # 检查规则类别
            if rule_config.get("category") != category:
                continue

            # 检查规则条件
            if self._check_rule(prepared, rule_config):
                signals.append({
                    "rule_name": rule_name,
                    "description": rule_config.get("description", ""),
                    "priority": rule_config.get("priority", 0),
                    "category": category
                })

        # 按priority排序（从高到低）
        signals.sort(key=lambda x: x.get("priority", 0), reverse=True)

        return signals

    def _check_rule(self, prepared: Dict, rule_config: Dict) -> bool:
        """
        检查单条规则是否满足所有条件

        Args:
            prepared: 预处理后的股票数据
            rule_config: 规则配置

        Returns:
            是否满足规则
        """
        conditions = rule_config.get("conditions", [])

        if not conditions:
            return False

        # 所有条件都必须满足（AND关系）
        for cond in conditions:
            if not self._check_condition(prepared, cond):
                return False

        return True

    def _check_condition(self, prepared: Dict, condition: Dict) -> bool:
        """
        检查单个条件是否满足

        Args:
            prepared: 预处理后的股票数据
            condition: 条件配置

        Returns:
            是否满足条件
        """
        field = condition.get("field")
        operator = condition.get("operator")
        expected_value = condition.get("value")

        # 获取实际值
        actual_value = prepared.get(field)

        # 处理None的情况
        if actual_value is None:
            return False

        # 根据操作符进行判断
        if operator == "==":
            return actual_value == expected_value
        elif operator == "!=":
            return actual_value != expected_value
        elif operator == ">":
            return actual_value > expected_value
        elif operator == ">=":
            return actual_value >= expected_value
        elif operator == "<":
            return actual_value < expected_value
        elif operator == "<=":
            return actual_value <= expected_value
        else:
            # 未知操作符
            return False

    def get_category_name(self, category: str) -> str:
        """获取分类名称"""
        return self.categories.get(category, {}).get("name", category)


def test_rule_engine():
    """测试规则引擎"""
    engine = RuleEngine()

    # 测试数据
    test_data = {
        "stock_code": "00700",
        "name": "腾讯控股",
        "current_price": 440.0,
        "change_pct": 3.5,
        "ma5": 435.0,
        "ma10": 430.0,
        "ma20": 425.0,
        "up_days": 3,
        "volatility_20d": 2.5,
        "volume": 50000000,
        "volume_ratio_5": 1.8,
        "turnover": 5.0,
        "data_sufficient": True,
    }

    result = engine.evaluate_all_rules(test_data)

    print("=== 规则引擎测试 ===")
    print(f"股票: {result['name']}")
    print(f"排除: {result['has_exclude']}")
    print(f"买入信号: {[s['rule_name'] for s in result['buy_signals']]}")
    print(f"卖出信号: {[s['rule_name'] for s in result['sell_signals']]}")
    print(f"观望信号: {[s['rule_name'] for s in result['watch_signals']]}")
    print(f"总分: {result['total_score']}")


if __name__ == "__main__":
    test_rule_engine()
