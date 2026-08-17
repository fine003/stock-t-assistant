#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""股票做T助手 - 主入口"""
import sys
import os
import argparse
import time
from datetime import datetime
import schedule

# 设置控制台编码
if sys.platform == 'win32':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except:
        pass

# 确保可以导入 core 模块
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.fetcher import fetch_stock_data
from core.analyzer import analyze_stock
from core.printer import print_report
from core.screener import StockScreener
from core.reporter import ReportGenerator
from core.database import get_db
from core.history_fetcher import fetch_and_save
from core.console import (
    bold, green, yellow, red, cyan, gray,
    success, error, warning, info, section, separator
)
from core.logger import get_logger

# 初始化日志
logger = get_logger()


def main():
    parser = argparse.ArgumentParser(
        description="股票做T助手 - 港股量价分析工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
四种模式:
  python main.py --detail 00100     # 单股详细分析（终端打印）
  python main.py --scan             # 批量扫描（报告写入文件）
  python main.py --save             # 仅保存数据到MySQL
  python main.py --backtest         # 历史回测

其他选项:
  python main.py --detail 00100 --date 2026-08-13         # 指定日期分析
  python main.py --scan --limit 50                         # 扫描前50只
  python main.py --scan --auto                             # 扫描全部港股
  python main.py --scan --watchlist config/my_watchlist.json  # 扫描自定义 watchlist
        """
    )
    parser.add_argument("stock_code", nargs="?", help="股票代码")
    parser.add_argument("-c", "--config", help="配置文件路径")
    parser.add_argument("--interactive", "-i", action="store_true", help="交互模式")

    # 四种模式
    parser.add_argument("--detail", "-d", action="store_true", help="单股详细分析（终端打印完整报告）")
    parser.add_argument("--scan", "-s", action="store_true", help="批量扫描（报告写入reports/文件夹）")
    parser.add_argument("--save", action="store_true", help="仅获取数据并保存到MySQL")
    parser.add_argument("--backtest", action="store_true", help="运行历史回测")

    # 选项参数
    parser.add_argument("--limit", "-l", type=int, default=None, help="限制扫描股票数量")
    parser.add_argument("--category", "-cat", nargs="+", default=None, help="按行业分类扫描")
    parser.add_argument("--output", "-o", type=str, default=None, help="报告输出路径")
    parser.add_argument("--auto", "-a", action="store_true", default=True,
                        help="自动获取港股列表（默认开启，扫描全港股约 1000+ 只）")
    parser.add_argument("--date", type=str, default=None, help="分析日期 (格式: YYYY-MM-DD)")
    parser.add_argument("--watchlist", "-w", type=str, default=None,
                        help="自定义股票池路径，精确扫描指定列表（如 config/my_watchlist.json）")

    # 定时任务
    parser.add_argument("--schedule", action="store_true", help="定时运行扫描任务")
    parser.add_argument("--time", type=str, default="09:30", help="定时执行时间")
    parser.add_argument("--interval", type=int, default=0, help="间隔小时数")

    args = parser.parse_args()

    # 模式1: 详细分析（终端打印）
    if args.detail:
        run_detail(args)
        return

    # 模式2: 批量扫描（写入文件）
    if args.scan:
        run_scan(args)
        return

    # 模式3: 保存数据
    if args.save:
        run_save(args)
        return

    # 模式4: 回测
    if args.backtest:
        run_backtest(args)
        return

    # 定时任务
    if args.schedule:
        run_schedule(args)
        return

    # 交互模式
    if args.interactive:
        interactive_mode(args.config)
        return

    # 无参数显示帮助
    parser.print_help()


def run_scan(args):
    """执行批量扫描"""
    print()
    print(bold(cyan("═" * 50)))
    print(bold(cyan("  港股量价选股批量扫描")))
    print(bold(cyan("═" * 50)))
    print()

    # 初始化筛选器和报告生成器
    # 优先级: --watchlist > --auto（默认）
    if args.watchlist:
        print(f"  {gray('模式:')} 自定义 watchlist ({args.watchlist})")
        use_auto = False
    elif args.auto:
        print(f"  {gray('模式:')} 自动获取港股列表（扫描全部港股，带 24h 缓存）")
        use_auto = True
    else:
        print(f"  {gray('模式:')} 使用预设股票池 (config/hk_stocks.json)")
        use_auto = False

    screener = StockScreener(
        max_workers=3,
        delay_between_requests=1.5,
        auto_fetch_stocks=use_auto,
        stocks_path=args.watchlist
    )
    generator = ReportGenerator()

    # 执行扫描
    start_time = time.time()

    # 进度回调
    def progress_callback(current, total, code):
        if current % 20 == 0:
            print(f"  {gray('进度:')} {current}/{total} ...")

    result = screener.scan(
        categories=args.category,
        limit=args.limit,
        progress_callback=progress_callback
    )

    # 生成报告
    output_path = generator.generate(result, args.output)

    # 打印摘要
    duration = time.time() - start_time
    categorized = result["categorized"]

    print()
    print(bold(cyan("═" * 50)))
    print(bold(green("  扫描完成!")))
    print(bold(cyan("═" * 50)))
    print(f"  {gray('扫描股票:')} {result['stats']['total']} 只")
    print(f"  {gray('成功:')} {green(str(result['stats']['success']))} 只")
    print(f"  {gray('失败:')} {red(str(result['stats']['failed']))} 只")
    print(f"  {gray('耗时:')} {bold(f'{duration:.1f}')} 秒")
    separator()
    print(f"  {red('🔥')} 买入信号: {green(str(len(categorized['buy_signals'])))} 只")
    for stock in categorized['buy_signals'][:5]:
        print(f"      {bold(stock['stock_code'])} {stock['name']}")
    if len(categorized['buy_signals']) > 5:
        print(f"      {gray('... 还有')} {len(categorized['buy_signals']) - 5} 只")

    print(f"  {yellow('⚠')} 卖出信号: {yellow(str(len(categorized['sell_signals'])))} 只")
    print(f"  {gray('📌')} 观望: {len(categorized['watch'])} 只")
    print(f"  {gray('❌')} 排除: {gray(str(len(categorized['excluded'])))} 只")
    separator()
    print(f"  {gray('报告路径:')} {output_path}")
    print(bold(cyan("═" * 50)))


def run_detail(args):
    """详细分析报告（终端打印）"""
    if not args.stock_code:
        print("请指定股票代码，如: python main.py --detail 00100")
        return

    from core.detailed_analyzer import print_detailed_report

    if args.date:
        # 指定日期的分析
        print_detailed_report(args.stock_code, target_date=args.date)
    else:
        # 默认今天（使用数据库最新数据）
        print_detailed_report(args.stock_code)


def run_save(args):
    """仅获取数据并保存到MySQL"""
    print("=" * 60)
    print("  获取数据并保存到MySQL")
    print("=" * 60)

    # 初始化筛选器
    # 优先级: --watchlist > --auto（默认）
    if args.watchlist:
        print(f"  模式: 自定义 watchlist ({args.watchlist})")
        use_auto = False
    elif args.auto:
        print("  模式: 自动获取港股列表（带 24h 缓存）")
        use_auto = True
    else:
        print("  模式: 使用预设股票池 (config/hk_stocks.json)")
        use_auto = False

    screener = StockScreener(
        max_workers=3,
        delay_between_requests=1.5,
        auto_fetch_stocks=use_auto,
        stocks_path=args.watchlist
    )

    # 获取股票列表
    stocks = screener.get_stock_list()
    if args.limit:
        stocks = stocks[:args.limit]

    print(f"  准备获取 {len(stocks)} 只股票的历史数据...")

    # 获取每只股票的历史数据
    success_count = 0
    for i, stock in enumerate(stocks):
        code = stock["code"]
        print(f"  [{i+1}/{len(stocks)}] 正在获取 {code} ...")

        data = fetch_and_save(code, 60)
        if data:
            success_count += 1
            print(f"      ✅ 成功获取 {len(data)} 条数据")
        else:
            print(f"      ❌ 获取失败")

        time.sleep(1.5)  # 请求间隔

    print("-" * 60)
    print(f"  完成: 成功 {success_count}/{len(stocks)} 只")
    print("=" * 60)


def run_backtest(args):
    """运行历史回测"""
    print("=" * 60)
    print("  历史回测")
    print("=" * 60)

    try:
        from core.backtester import Backtester
        backtester = Backtester()
        result = backtester.run()

        print("\n=== 回测结果 ===")
        for rule_name, stats in result.items():
            print(f"\n{rule_name}:")
            print(f"  触发次数: {stats.get('触发次数', 0)}")
            print(f"  次日上涨概率: {stats.get('次日上涨概率', 0):.1f}%")
            print(f"  3日平均收益: {stats.get('3日平均收益', 0):.2f}%")
            print(f"  5日平均收益: {stats.get('5日平均收益', 0):.2f}%")
            print(f"  最大回撤: {stats.get('最大回撤', 0):.2f}%")

    except ImportError as e:
        print(f"  ❌ 回测模块未实现: {e}")
    except Exception as e:
        print(f"  ❌ 回测失败: {e}")

    print("=" * 60)


def run_schedule(args):
    """执行定时任务"""
    print("=" * 60)
    print("  港股量价选股 - 定时任务模式")
    print("=" * 60)
    print(f"  定时执行时间: 每天 {args.time}")
    print(f"  按 Ctrl+C 退出")
    print("=" * 60)

    # 定义扫描任务
    def scan_job():
        print(f"\n[{datetime.now().strftime('%H:%M:%S')}] 开始执行定时扫描...")
        try:
            screener = StockScreener(max_workers=3, delay_between_requests=1.5)
            generator = ReportGenerator()

            result = screener.scan()
            output_path = generator.generate(result)

            categorized = result["categorized"]
            print(f"[{datetime.now().strftime('%H:%M:%S')}] 买入信号: {len(categorized['buy_signals'])} 只")
            print(f"[{datetime.now().strftime('%H:%M:%S')}] 卖出信号: {len(categorized['sell_signals'])} 只")
            print(f"[{datetime.now().strftime('%H:%M:%S')}] 报告已生成: {output_path}")
            print(f"[{datetime.now().strftime('%H:%M:%S')}] 本次扫描完成，等待下次执行...")

        except Exception as e:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] 扫描出错: {e}")

    # 设置定时任务
    if args.interval > 0:
        # 间隔执行
        schedule.every(args.interval).hours.do(scan_job)
        print(f"\n将每 {args.interval} 小时执行一次扫描")
    else:
        # 每天固定时间执行
        schedule.every().day.at(args.time).do(scan_job)
        print(f"\n将每天 {args.time} 执行一次扫描")

    # 立即执行一次
    print("\n立即执行一次扫描...")
    scan_job()

    # 进入等待循环
    while True:
        schedule.run_pending()
        time.sleep(60)


def query_stock(stock_code: str, config_path: str = None):
    """查询股票并打印报告"""
    print(f"\n正在查询股票: {stock_code} ...")

    # 分析股票
    result = analyze_stock(stock_code, config_path)

    if result is None:
        print(f"未找到股票 {stock_code} 或获取数据失败")
        return

    # 打印报告
    print_report(result)


def interactive_mode(config_path: str = None):
    """交互模式"""
    print("=" * 50)
    print("  股票做T助手 - 交互模式")
    print("  输入股票代码查询，输入 q 退出")
    print("=" * 50)

    while True:
        try:
            stock_code = input("\n请输入股票代码: ").strip()

            if stock_code.lower() == 'q':
                print("再见！")
                break

            if not stock_code:
                continue

            query_stock(stock_code, config_path)

        except KeyboardInterrupt:
            print("\n\n再见！")
            break
        except Exception as e:
            print(f"错误: {e}")


if __name__ == "__main__":
    main()
