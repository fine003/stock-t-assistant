"""批量股票筛选器"""
import json
import os
import time
import concurrent.futures
import threading
from typing import Dict, List, Any, Optional
from datetime import datetime

from core.fetcher import fetch_stock_data
from core.rules import RuleEngine


class RateLimiter:
    """速率限制器 - 控制请求频率"""
    def __init__(self, max_calls: int, period: float):
        self.max_calls = max_calls
        self.period = period
        self.calls = []
        self.lock = threading.Lock()

    def acquire(self):
        """获取许可，等待必要时"""
        with self.lock:
            now = time.time()
            # 清理过期的调用记录
            self.calls = [t for t in self.calls if now - t < self.period]

            if len(self.calls) >= self.max_calls:
                # 需要等待
                sleep_time = self.period - (now - self.calls[0])
                if sleep_time > 0:
                    time.sleep(sleep_time)
                    now = time.time()
                    self.calls = [t for t in self.calls if now - t < self.period]

            self.calls.append(now)


class StockScreener:
    """股票批量筛选器"""

    def __init__(
        self,
        stocks_path: str = None,
        rules_path: str = None,
        max_workers: int = 3,
        delay_between_requests: float = 1.5,
        auto_fetch_stocks: bool = True
    ):
        """
        初始化筛选器

        Args:
            stocks_path: 股票池配置文件路径（仅当 auto_fetch_stocks=False 时使用）
            rules_path: 规则配置文件路径
            max_workers: 最大并发数
            delay_between_requests: 请求间隔（秒）
            auto_fetch_stocks: 是否自动获取港股列表（默认 True，全港股扫描）
        """
        if rules_path is None:
            rules_path = os.path.join(os.path.dirname(__file__), "..", "config", "rules.json")

        self.stocks_path = stocks_path
        self.max_workers = max_workers
        self.delay_between_requests = delay_between_requests
        self.auto_fetch_stocks = auto_fetch_stocks

        # 初始化速率限制器：每个worker每秒最多1次请求
        self.rate_limiter = RateLimiter(max_calls=max_workers, period=delay_between_requests)

        # 加载配置
        if auto_fetch_stocks:
            # 默认走全港股扫描（带 24h 本地缓存）
            self.stocks_config = {"stocks": []}  # 占位，实际从缓存/网络获取
        else:
            if stocks_path is None:
                raise ValueError(
                    "auto_fetch_stocks=False 时必须指定 stocks_path，"
                    "例如：--watchlist config/my_watchlist.json"
                )
            self.stocks_config = self._load_stocks_config()

        self.rule_engine = RuleEngine(rules_path)

        # 统计信息
        self.stats = {
            "total": 0,
            "success": 0,
            "failed": 0,
            "start_time": None,
            "end_time": None
        }

    def _load_stocks_config(self) -> Dict:
        """加载股票池配置"""
        if os.path.exists(self.stocks_path):
            with open(self.stocks_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {"stocks": []}

    def get_stock_list(self, category: str = None) -> List[Dict]:
        """
        获取股票列表

        Args:
            category: 可选，按行业分类筛选（仅在非自动获取模式有效）

        Returns: 股票列表
        """
        # 如果是自动获取模式，从缓存/网络获取港股列表
        if self.auto_fetch_stocks:
            from core.stock_list_cache import get_hk_stock_list
            stocks = get_hk_stock_list()
            self.stocks_config["stocks"] = stocks
            return stocks

        stocks = self.stocks_config.get("stocks", [])

        if category:
            categories = self.stocks_config.get("categories", {})
            category_codes = categories.get(category, [])
            stocks = [s for s in stocks if s["code"] in category_codes]

        return stocks

    def fetch_and_analyze(self, stock_code: str) -> Optional[Dict]:
        """
        获取并分析单只股票

        Args:
            stock_code: 股票代码

        Returns: 分析结果
        """
        # 速率限制：控制请求频率
        self.rate_limiter.acquire()

        try:
            # 获取数据
            data = fetch_stock_data(stock_code)
            if not data:
                return None

            # 添加股票代码
            data["stock_code"] = stock_code

            # 规则评估
            result = self.rule_engine.evaluate_all_rules(data)

            return result

        except Exception as e:
            print(f"分析股票 {stock_code} 失败: {e}")
            return None

    def scan(
        self,
        categories: List[str] = None,
        limit: int = None,
        progress_callback=None
    ) -> Dict:
        """
        执行批量扫描

        Args:
            categories: 要扫描的行业分类，为None则扫描全部
            limit: 限制扫描数量
            progress_callback: 进度回调函数 callback(current, total, stock_code)

        Returns: 扫描结果
        """
        # 获取股票列表
        if categories:
            stocks = []
            for cat in categories:
                stocks.extend(self.get_stock_list(cat))
        else:
            stocks = self.get_stock_list()

        # 去重
        seen = set()
        unique_stocks = []
        for s in stocks:
            if s["code"] not in seen:
                seen.add(s["code"])
                unique_stocks.append(s)

        # 限制数量
        if limit:
            unique_stocks = unique_stocks[:limit]

        total = len(unique_stocks)
        self.stats = {
            "total": total,
            "success": 0,
            "failed": 0,
            "start_time": datetime.now(),
            "end_time": None
        }

        print(f"开始扫描 {total} 只股票...")

        # 并发获取数据
        results = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            # 提交所有任务
            future_to_stock = {
                executor.submit(self.fetch_and_analyze, s["code"]): s
                for s in unique_stocks
            }

            # 收集结果
            for i, future in enumerate(concurrent.futures.as_completed(future_to_stock)):
                stock = future_to_stock[future]
                try:
                    result = future.result()
                    if result:
                        results.append(result)
                        self.stats["success"] += 1
                    else:
                        self.stats["failed"] += 1
                except Exception as e:
                    print(f"处理 {stock['code']} 时出错: {e}")
                    self.stats["failed"] += 1

                # 进度回调
                if progress_callback:
                    progress_callback(i + 1, total, stock["code"])

                # 打印进度
                if (i + 1) % 10 == 0 or (i + 1) == total:
                    print(f"进度: {i+1}/{total} (成功: {self.stats['success']}, 失败: {self.stats['failed']})")

        self.stats["end_time"] = datetime.now()

        # 分类整理结果
        categorized = self._categorize_results(results)

        return {
            "scan_time": self.stats["start_time"].strftime("%Y-%m-%d %H:%M:%S"),
            "stats": self.stats,
            "results": results,
            "categorized": categorized
        }

    def _categorize_results(self, results: List[Dict]) -> Dict:
        """
        分类整理结果

        Args:
            results: 所有股票分析结果

        Returns: 分类结果
        """
        categorized = {
            "buy_signals": [],      # 符合买入信号
            "sell_signals": [],    # 符合卖出信号
            "watch": [],           # 观望
            "excluded": [],        # 被硬排除
            "all_analyzed": []     # 所有已分析
        }

        for result in results:
            # 获取预处理数据中的量比信息
            prepared_data = result.get("prepared_data", {})
            stock_info = {
                "stock_code": result.get("stock_code"),
                "name": result.get("name"),
                "current_price": result.get("current_price"),
                "change_pct": result.get("change_pct"),
                "ma5": result.get("ma5"),
                "ma10": result.get("ma10"),
                "ma20": result.get("ma20"),
                "up_days": result.get("up_days"),
                "volatility_20d": result.get("volatility_20d"),
                "buy_signals": result.get("buy_signals", []),
                "sell_signals": result.get("sell_signals", []),
                "watch_signals": result.get("watch_signals", []),
                "total_score": result.get("total_score", 0),
                # 成交量和成交额
                "volume": result.get("volume", 0),
                "amount": result.get("amount", 0),
                # 量能数据
                "volume_ratio_5": prepared_data.get("volume_ratio_5"),
                "volume_ratio_10": prepared_data.get("volume_ratio_10"),
                "avg_volume_20": prepared_data.get("avg_volume_20"),
                "volume_surge": prepared_data.get("volume_surge"),
                # 换手率
                "turnover": result.get("turnover") or prepared_data.get("turnover"),
                # 成交额
                "daily_amount": result.get("daily_amount"),
            }

            categorized["all_analyzed"].append(stock_info)

            # 获取所有规则结果
            buy_signals_list = result.get("buy_signals", [])
            sell_signals_list = result.get("sell_signals", [])
            watch_signals_list = result.get("watch_signals", [])
            exclude_signals_list = result.get("exclude_signals", [])

            # 判断是否有排除规则（最高优先级）
            has_exclude = result.get("has_exclude") or len(exclude_signals_list) > 0

            # 分类优先级：排除 > 卖出 > 观望 > 买入
            if has_exclude:
                # 排除规则：最高优先级，进入排除列表
                stock_info["exclude_signals"] = exclude_signals_list
                categorized["excluded"].append(stock_info)
            elif sell_signals_list:
                # 卖出信号优先
                categorized["sell_signals"].append(stock_info)
            elif result.get("has_buy_signal"):
                # 有买入信号就进入买入池，同时保留警示信息
                categorized["buy_signals"].append(stock_info)
            else:
                # 没有买入信号才归入观望
                categorized["watch"].append(stock_info)

        # 按评分排序
        categorized["buy_signals"].sort(key=lambda x: x["total_score"], reverse=True)

        return categorized

    def get_summary(self, scan_result: Dict) -> str:
        """
        获取扫描摘要

        Args:
            scan_result: scan() 返回的结果

        Returns: 摘要文本
        """
        stats = scan_result["stats"]
        categorized = scan_result["categorized"]

        duration = None
        if stats["start_time"] and stats["end_time"]:
            duration = (stats["end_time"] - stats["start_time"]).total_seconds()

        summary = f"""
扫描完成！
- 扫描股票: {stats['total']} 只
- 成功: {stats['success']} 只
- 失败: {stats['failed']} 只
- 耗时: {duration:.1f} 秒 (如果显示)

买入信号: {len(categorized['buy_signals'])} 只
卖出信号: {len(categorized['sell_signals'])} 只
观望: {len(categorized['watch'])} 只
        """

        return summary


def test_screener():
    """测试筛选器"""
    screener = StockScreener(max_workers=5)

    # 扫描少量股票测试
    result = screener.scan(limit=5)

    print(f"\n买入信号股票: {[s['stock_code'] for s in result['categorized']['buy_signals']]}")
    print(f"卖出信号股票: {[s['stock_code'] for s in result['categorized']['sell_signals']]}")


if __name__ == "__main__":
    test_screener()
