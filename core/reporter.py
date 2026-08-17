"""报告生成模块"""
import os
import json
from typing import Dict, List
from datetime import datetime
# from core.fetcher import analyze_volume_price


class ReportGenerator:
    """Markdown报告生成器"""

    def __init__(self, output_dir: str = None):
        """
        初始化报告生成器

        Args:
            output_dir: 报告输出目录
        """
        if output_dir is None:
            output_dir = os.path.join(os.path.dirname(__file__), "..", "reports")

        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)

        # 加载每手股数配置
        self.lot_sizes = self._load_lot_sizes()

    def _load_lot_sizes(self) -> Dict:
        """加载每手股数配置"""
        lot_sizes_path = os.path.join(os.path.dirname(__file__), "..", "config", "lot_sizes.json")
        if os.path.exists(lot_sizes_path):
            with open(lot_sizes_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
                return config.get("lot_sizes", {})
        return {}

    def get_lot_size(self, stock_code: str) -> int:
        """获取每手股数"""
        return self.lot_sizes.get(stock_code, 500)  # 默认500股

    def generate(self, scan_result: Dict, output_path: str = None) -> str:
        """
        生成报告

        Args:
            scan_result: 扫描结果
            output_path: 输出文件路径，为None则自动生成

        Returns: 报告文件路径
        """
        if output_path is None:
            # 自动生成文件名
            date_str = datetime.now().strftime("%Y-%m-%d")
            output_path = os.path.join(self.output_dir, f"港股量价选股报告_{date_str}.md")

        # 生成完整报告
        content = self._build_content(scan_result)
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(content)

        print(f"报告已生成: {output_path}")

        # 生成推荐分析报告
        self._generate_recommendation_report(scan_result)

        return output_path

    def _generate_recommendation_report(self, scan_result: Dict):
        """生成推荐股票详细分析报告"""
        date_str = datetime.now().strftime("%Y-%m-%d")
        output_path = os.path.join(self.output_dir, f"港股量价推荐分析报告_{date_str}.md")

        lines = []
        lines.append("# 港股量价推荐分析报告")
        lines.append("")
        lines.append(f"> 生成时间：{scan_result.get('scan_time', '')}")
        lines.append("> 依据：投资原则 - 量价关系实战指南")
        lines.append("")
        lines.append("---")
        lines.append("")

        # 获取推荐股票
        categorized = scan_result.get("categorized", {})
        recommended_stocks = []

        # 新推荐过滤条件：
        # - 未被硬排除
        # - 今日量比 >= 1.0
        # - 收盘价 > MA20
        # - 偏离MA20 <= 10%
        # - 20日日均成交额 >= 500万港币
        for stock in categorized.get("buy_signals", []):
            # 已经被硬排除的不会在buy_signals里

            # 检查量比
            volume_ratio = stock.get("volume_ratio_5", 0)
            if not volume_ratio or volume_ratio < 1.0:
                continue

            # 检查收盘价 > MA20
            current_price = stock.get("current_price", 0)
            ma20 = stock.get("ma20")
            if not ma20 or current_price <= ma20:
                continue

            # 检查偏离MA20 <= 10%
            deviation_ma20 = (current_price - ma20) / ma20 * 100
            if deviation_ma20 > 10:
                continue

            # 检查20日日均成交额 >= 500万
            avg_volume_20 = stock.get("avg_volume_20", 0)
            if avg_volume_20 and current_price:
                daily_avg_amount = avg_volume_20 * current_price
                if daily_avg_amount < 5000000:
                    continue

            recommended_stocks.append(stock)

        # 添加排除清单
        excluded_stocks = categorized.get("excluded", [])
        if excluded_stocks:
            lines.append("## ❌ 排除股票清单")
            lines.append("")
            lines.append("| 代码 | 名称 | 排除原因 |")
            lines.append("|------|------|----------|")

            for stock in excluded_stocks[:20]:  # 只显示前20只
                reasons = stock.get("exclude_signals", [])
                reason_str = ", ".join(reasons) if reasons else "未知"
                lines.append(f"| {stock['stock_code']} | {stock['name']} | {reason_str} |")

            lines.append("")
            lines.append("---")
            lines.append("")

        if not recommended_stocks:
            lines.append("*暂无推荐股票*")
        else:
            # 汇总表格 - 新增列：前5日均量、偏离MA20、风险等级
            lines.append("## 📊 今日推荐股票汇总")
            lines.append("")
            lines.append("| 代码 | 名称 | 涨幅 | 量比 | 前5日均量 | 偏离MA20 | 风险 |")
            lines.append("|------|------|------|------|----------|----------|-----|")

            for stock in recommended_stocks[:10]:  # 只取前10只
                volume_ratio = stock.get("volume_ratio_5", 0)
                vol_str = f"{volume_ratio:.1f}x" if volume_ratio else "-"

                change_pct = stock.get("change_pct", 0)

                # 前5日均量
                avg_vol_5 = stock.get("avg_volume_5", 0)
                if avg_vol_5:
                    if avg_vol_5 >= 1000000:
                        avg_vol_str = f"{avg_vol_5/1000000:.1f}M"
                    else:
                        avg_vol_str = f"{avg_vol_5/1000:.0f}K"
                else:
                    avg_vol_str = "-"

                # 偏离MA20
                ma20 = stock.get("ma20")
                current_price = stock.get("current_price", 0)
                if ma20 and current_price:
                    deviation = (current_price - ma20) / ma20 * 100
                    dev_str = f"{deviation:+.1f}%"
                else:
                    dev_str = "-"

                # 风险等级
                risk = "🟢低"

                if volume_ratio and volume_ratio >= 1.5:
                    status = "✅ 放量"
                elif volume_ratio and volume_ratio >= 1.0:
                    status = "✓ 正常"
                else:
                    status = "⚠️ 缩量"

                if change_pct > 0 and volume_ratio and volume_ratio >= 1.0:
                    status = "✅ 放量上涨"

                lines.append(f"| {stock['stock_code']} | {stock['name']} | {change_pct:+.2f}% | {vol_str} | {avg_vol_str} | {dev_str} | {risk} |")
            lines.append("")
            lines.append("| 代码 | 名称 | 涨幅 | 量比 | 状态 |")
            lines.append("|------|------|------|------|------|")

            for stock in recommended_stocks[:10]:  # 只取前10只
                volume_ratio = stock.get("volume_ratio_5", 0)
                vol_str = f"{volume_ratio:.1f}x" if volume_ratio else "-"

                change_pct = stock.get("change_pct", 0)
                if volume_ratio and volume_ratio >= 1.5:
                    status = "✅ 放量"
                elif volume_ratio and volume_ratio >= 1.0:
                    status = "✓ 正常"
                else:
                    status = "⚠️ 缩量"

                if change_pct > 0 and volume_ratio and volume_ratio >= 1.0:
                    status = "✅ 放量上涨"

                lines.append(f"| {stock['stock_code']} | {stock['name']} | {change_pct:+.2f}% | {vol_str} | {status} |")

            lines.append("")
            lines.append("---")
            lines.append("")

            # 详细分析
            lines.append("## 📊 推荐股票详细量价分析")
            lines.append("")

            for stock in recommended_stocks[:10]:  # 只分析前10只
                stock_code = stock.get("stock_code", "")
                name = stock.get("name", "")
                current_price = stock.get("current_price", 0)
                change_pct = stock.get("change_pct", 0)
                ma5 = stock.get("ma5", 0)
                ma10 = stock.get("ma10", 0)
                ma20 = stock.get("ma20", 0)
                volume_ratio = stock.get("volume_ratio_5", 0)
                turnover = stock.get("turnover", 0)

                lines.append(f"### {stock_code} {name}")
                lines.append("")

                # 实时数据
                lines.append("**实时数据:**")
                lines.append(f"- 当前价: {current_price:.2f}")
                lines.append(f"- 涨跌幅: {change_pct:+.2f}%")
                lines.append(f"- 今日量比: {volume_ratio:.2f}x" if volume_ratio else "- 今日量比: N/A")
                lines.append(f"- 换手率: {turnover:.2f}%" if turnover else "- 换手率: N/A")
                lines.append("")

                # 均线数据
                lines.append("**均线位置:**")
                lines.append(f"- MA5: {ma5:.2f}" if ma5 else "- MA5: N/A")
                lines.append(f"- MA10: {ma10:.2f}" if ma10 else "- MA10: N/A")
                lines.append(f"- MA20: {ma20:.2f}" if ma20 else "- MA20: N/A")

                if ma20 and current_price:
                    dev_ma20 = (current_price - ma20) / ma20 * 100
                    lines.append(f"- 偏离MA20: {dev_ma20:+.2f}%")

                # 基于实时数据的量价分析
                volume = stock.get("volume", 0)
                amount = stock.get("amount", 0)

                lines.append("")
                lines.append("**量价分析:**")
                lines.append(f"- 成交量: {volume:,.0f} 股")

                # 根据量比反推前5日平均成交量
                if volume_ratio and volume_ratio > 0:
                    avg_vol_5 = volume / volume_ratio
                    lines.append(f"- 前5日平均成交量: {avg_vol_5:,.0f} 股")
                    lines.append(f"- 今日量比: {volume_ratio:.2f}x")

                if amount:
                    if amount >= 100000000:
                        lines.append(f"- 成交额: ¥{amount/100000000:.1f}亿")
                    else:
                        lines.append(f"- 成交额: ¥{amount/10000:.0f}万")

                # 基于量比判断量价关系
                if volume_ratio:
                    if volume_ratio >= 2.0:
                        vol_status = "⚡️ 明显放量"
                    elif volume_ratio >= 1.5:
                        vol_status = "✅ 温和放量"
                    elif volume_ratio >= 1.0:
                        vol_status = "➖ 成交量正常"
                    else:
                        vol_status = "⚠️ 缩量"
                    lines.append(f"- 放量状态: {vol_status}")

                # 均线位置分析
                if ma5 and ma10 and ma20:
                    lines.append("")
                    lines.append("**趋势判断:**")
                    if ma5 > ma10 > ma20:
                        lines.append("✅ 均线多头排列，趋势向上")
                    elif ma5 < ma10 < ma20:
                        lines.append("⚠️ 均线空头排列，趋势向下")
                    else:
                        lines.append("➖ 均线横盘整理")

                    # 价格与均线关系
                    if current_price > ma5:
                        lines.append("✅ 股价在5日线上方，短期强势")
                    elif current_price > ma20:
                        lines.append("➖ 股价在20日线上方，中期趋势向好")
                    else:
                        lines.append("⚠️ 股价在20日线下方，注意风险")

                lines.append("")
                lines.append("---")
                lines.append("")

        content = "\n".join(lines)
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(content)

        print(f"推荐分析报告已生成: {output_path}")
        return output_path

    def _build_content(self, scan_result: Dict) -> str:
        """构建报告内容"""
        stats = scan_result["stats"]
        categorized = scan_result["categorized"]
        scan_time = scan_result.get("scan_time", "")

        lines = []

        # 标题
        lines.append("# 港股量价选股报告")
        lines.append("")
        lines.append(f"> 生成时间：{scan_time}")
        lines.append(f"> 依据：投资原则 - 量价关系实战指南")
        lines.append("")

        # 统计信息
        lines.append("## 📊 扫描统计")
        lines.append("")
        lines.append(f"| 指标 | 数值 |")
        lines.append(f"|------|------|")
        lines.append(f"| 扫描股票 | {stats['total']} 只 |")
        lines.append(f"| 成功 | {stats['success']} 只 |")
        lines.append(f"| 失败 | {stats['failed']} 只 |")

        duration = None
        if stats["start_time"] and stats["end_time"]:
            duration = (stats["end_time"] - stats["start_time"]).total_seconds()
        if duration:
            lines.append(f"| 耗时 | {duration:.1f} 秒 |")
        lines.append("")

        # 先输出推荐板块
        recommended_stocks = []
        for stock in categorized.get("buy_signals", []):
            current_price = stock.get("current_price", 0)
            ma20 = stock.get("ma20", 0)
            change_pct = stock.get("change_pct", 0)
            up_days = stock.get("up_days", 0)

            # 放宽条件：只要有买入信号且在20日均线上方都推荐
            if ma20 and current_price > 0:
                price_vs_ma20 = (current_price - ma20) / ma20 * 100
                if -10 <= price_vs_ma20 <= 20 and change_pct > -10:
                    recommended_stocks.append(stock)

        # ✅ 今日推荐板块
        if recommended_stocks:
            lines.append("## ✅ 今日推荐（重点关注）")
            lines.append("")
            lines.append("| 代码 | 名称 | 涨幅 | 每手 | 一手 | 信号 | 风险 | 量比 | 换手率 |")
            lines.append("|------|------|------|------|----------|------|-----|-----|-----|")

            for stock in recommended_stocks:
                signals = ", ".join([s["rule_name"] for s in stock["buy_signals"]])
                lot_size = self.get_lot_size(stock["stock_code"])
                current_price = stock.get("current_price", 0)
                change_pct = stock.get("change_pct", 0)
                amount = lot_size * current_price

                # 获取量比数据
                volume_ratio = stock.get("volume_ratio_5", 0)
                if volume_ratio:
                    vol_str = f"{volume_ratio:.1f}x"
                else:
                    vol_str = "-"

                # 获取换手率
                turnover = stock.get("turnover", 0)
                if turnover:
                    turnover_str = f"{turnover:.2f}%"
                else:
                    turnover_str = "-"

                # 判断风险等级
                watch_signals = stock.get("watch_signals", [])
                has_leverage = any("杠杆" in str(s) for s in watch_signals)
                has_small = any("小盘" in str(s) or "仙股" in str(s) for s in watch_signals)
                has_real_estate = any("内房" in str(s) for s in watch_signals)

                if has_leverage:
                    risk = "🔴高"
                elif has_small or has_real_estate:
                    risk = "🟡中"
                else:
                    risk = "🟢低"

                # 添加换手率到行
                lines.append(
                    f"| {stock['stock_code']} | {stock['name']} | "
                    f"{change_pct:+.2f}% | {lot_size}股 | ¥{amount:.0f} | {signals} | {risk} | {vol_str} | {turnover_str} |"
                )
            lines.append("")

        # 买入信号
        lines.append("## 🔥 买入信号（扫描结果）")
        lines.append("")
        if categorized["buy_signals"]:
            lines.append("| 代码 | 名称 | 涨幅 | 每手 | 一手金额 | 信号 | 风险 | 量比 | 换手率 | 成交额 |")
            lines.append("|------|------|------|------|----------|------|-----|-----|-----|------|")

            for stock in categorized["buy_signals"]:
                signals = ", ".join([s["rule_name"] for s in stock["buy_signals"]])
                lot_size = self.get_lot_size(stock["stock_code"])
                current_price = stock.get("current_price", 0)
                change_pct = stock.get("change_pct", 0)
                ma20 = stock.get("ma20")

                # 获取量比数据
                volume_ratio = stock.get("volume_ratio_5", 0)
                if volume_ratio:
                    vol_str = f"{volume_ratio:.1f}x"
                else:
                    vol_str = "-"

                # 判断是否有均线数据
                if ma20 is None:
                    signal_note = "⚠️ 扫描失败"
                else:
                    signal_note = signals

                if current_price > 0:
                    amount = lot_size * current_price
                    amount_str = f"¥{amount:.0f}"
                else:
                    amount_str = "⚠️ 扫描失败"

                # 判断风险等级
                watch_signals = stock.get("watch_signals", [])
                exclude_signals = stock.get("exclude_signals", [])

                risk_level = "🟢低"
                risk_note = ""

                # 检查风险类型
                has_leverage = any("杠杆" in str(s) for s in watch_signals)
                has_small = any("小盘" in str(s) or "仙股" in str(s) for s in watch_signals)
                has_real_estate = any("内房" in str(s) for s in watch_signals)
                has_gem = any("创业板" in str(s) for s in watch_signals)

                if has_leverage:
                    risk_level = "🔴高"
                    risk_note = "仅超短线"
                elif has_small or has_real_estate or has_gem:
                    risk_level = "🟡中"
                else:
                    # 检查蓝筹
                    has_blue_chip = any("蓝筹" in str(s) for s in stock["buy_signals"])
                    if has_blue_chip:
                        risk_level = "🟢低"

                # 获取换手率
                turnover = stock.get("turnover", 0)
                if turnover:
                    turnover_str = f"{turnover:.2f}%"
                else:
                    turnover_str = "-"

                # 获取成交额
                daily_amount = stock.get("daily_amount", 0)
                if daily_amount and daily_amount > 0:
                    if daily_amount >= 1e9:
                        amount_str_col = f"¥{daily_amount/1e9:.1f}亿"
                    elif daily_amount >= 1e6:
                        amount_str_col = f"¥{daily_amount/1e6:.1f}百万"
                    else:
                        amount_str_col = f"¥{daily_amount/1e4:.0f}万"
                else:
                    amount_str_col = "-"

                lines.append(
                    f"| {stock['stock_code']} | {stock['name']} | "
                    f"{change_pct:+.2f}% | {lot_size}股 | {amount_str} | {signal_note} | {risk_level} | {vol_str} | {turnover_str} | {amount_str_col} |"
                )
        else:
            lines.append("*暂无符合条件的股票*")
        lines.append("")

        # 买入信号详情
        if categorized["buy_signals"]:
            lines.append("### 买入信号详情")
            lines.append("")
            for stock in categorized["buy_signals"]:
                lines.append(f"#### {stock['stock_code']} {stock['name']}")
                lines.append("")
                lines.append(f"- 当前价: {stock['current_price']:.2f}")
                lines.append(f"- 涨跌幅: {stock['change_pct']:+.2f}%")
                lines.append(f"- 5日均线: {stock['ma5']:.2f}" if stock.get("ma5") else "- 5日均线: N/A")
                lines.append(f"- 10日均线: {stock['ma10']:.2f}" if stock.get("ma10") else "- 10日均线: N/A")
                lines.append(f"- 20日均线: {stock['ma20']:.2f}" if stock.get("ma20") else "- 20日均线: N/A")
                lines.append(f"- 连续上涨: {stock['up_days']} 天")
                lines.append(f"- 波动率: {stock['volatility_20d']:.2f}%" if stock.get("volatility_20d") else "- 波动率: N/A")
                lines.append("")

                # 信号详情
                for signal in stock["buy_signals"]:
                    lines.append(f"**{signal['rule_name']}**: {signal.get('description', '')}")
                    if signal.get("messages"):
                        for msg in signal["messages"]:
                            lines.append(f"- {msg}")
                    lines.append("")

                lines.append("---")
                lines.append("")

        # 卖出信号
        lines.append("## ⚠️ 卖出信号（注意风险）")
        lines.append("")
        if categorized["sell_signals"]:
            lines.append("| 代码 | 名称 | 当前价 | 涨跌幅 | 每手 | 一手金额 | 信号 |")
            lines.append("|------|------|--------|--------|------|----------|------|")

            for stock in categorized["sell_signals"]:
                signals = ", ".join([s["rule_name"] for s in stock["sell_signals"]])
                lot_size = self.get_lot_size(stock["stock_code"])
                current_price = stock.get("current_price", 0)
                if current_price > 0:
                    amount = lot_size * current_price
                    amount_str = f"¥{amount:.0f}"
                else:
                    amount_str = "-"
                lines.append(
                    f"| {stock['stock_code']} | {stock['name']} | "
                    f"{current_price:.2f} | {stock['change_pct']:+.2f}% | {lot_size}股 | {amount_str} | {signals} |"
                )
        else:
            lines.append("*暂无风险信号*")
        lines.append("")

        # 卖出信号详情
        if categorized["sell_signals"]:
            lines.append("### 卖出信号详情")
            lines.append("")
            for stock in categorized["sell_signals"]:
                lines.append(f"#### {stock['stock_code']} {stock['name']}")
                lines.append("")
                lines.append(f"- 当前价: {stock['current_price']:.2f}")
                lines.append(f"- 涨跌幅: {stock['change_pct']:+.2f}%")
                lines.append(f"- 连续上涨: {stock['up_days']} 天")
                lines.append("")

                for signal in stock["sell_signals"]:
                    lines.append(f"**{signal['rule_name']}**: {signal.get('description', '')}")
                    if signal.get("messages"):
                        for msg in signal["messages"]:
                            lines.append(f"- {msg}")
                    lines.append("")

                lines.append("---")
                lines.append("")

        # 观望股票（包含高风险品种）
        lines.append("## 📌 观望/高风险股票")
        lines.append("")
        if categorized["watch"]:
            lines.append("| 代码 | 名称 | 当前价 | 涨跌幅 | 风险类型 |")
            lines.append("|------|------|--------|--------|----------|")

            for stock in categorized["watch"][:30]:  # 最多显示30只
                # 获取风险类型（排除规则 > 观望规则）
                exclude_signals = stock.get("exclude_signals", [])
                watch_signals = stock.get("watch_signals", [])
                risk_type = ""

                if exclude_signals:
                    # 排除规则优先显示
                    risk_names = [r.get("rule_name", "") for r in exclude_signals]
                    risk_type = "❌ " + ", ".join(risk_names[:2])
                elif watch_signals:
                    risk_names = [r.get("rule_name", "") for r in watch_signals]
                    risk_type = "⚠️ " + ", ".join(risk_names[:2])
                else:
                    risk_type = "待观察"

                lines.append(
                    f"| {stock['stock_code']} | {stock['name']} | "
                    f"{stock['current_price']:.2f} | {stock['change_pct']:+.2f}% | {risk_type} |"
                )

            if len(categorized["watch"]) > 30:
                lines.append(f"\n*还有其他 {len(categorized['watch']) - 30} 只股票...*")
        else:
            lines.append("*无观望股票*")
        lines.append("")

        # 投资原则提醒
        lines.append("## 💡 投资原则提醒")
        lines.append("")
        lines.append("> **成交量是汽油，价格是车速。车速飞快但油表往下掉（价涨量缩），就该随时准备刹车。**")
        lines.append("")
        lines.append("### 核心要点")
        lines.append("")
        lines.append("1. **量在价先** — 成交量的异常变化，往往提前预警趋势转折")
        lines.append("2. **量价同步** — 量价同步是趋势的延续，量价背离是趋势的衰竭")
        lines.append("3. **突破需量** — 任何突破若没有成交量配合，都是值得怀疑的")
        lines.append("")

        lines.append("### 主升浪筛选标准")
        lines.append("")
        lines.append("| 信号 | 含义 |")
        lines.append("|------|------|")
        lines.append("| 连续上涨 | 至少3天以上连续收阳 |")
        lines.append("| 均线多头 | 5日 > 10日 > 20日均线向上发散 |")
        lines.append("| 上涨放量 | 量价同步，价涨量增 |")
        lines.append("| 突破压力 | 刚突破前期平台或压力位 |")
        lines.append("")

        lines.append("---")
        lines.append("")
        lines.append("*注：本报告仅供参考，投资需谨慎，盈亏自负。*")

        return "\n".join(lines)


def test_reporter():
    """测试报告生成"""
    # 模拟数据
    test_result = {
        "scan_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "stats": {
            "total": 10,
            "success": 8,
            "failed": 2,
            "start_time": datetime.now(),
            "end_time": datetime.now()
        },
        "categorized": {
            "buy_signals": [
                {
                    "stock_code": "09971",
                    "name": "基本半导体",
                    "current_price": 57.15,
                    "change_pct": 0.26,
                    "ma5": 55.07,
                    "ma10": 50.98,
                    "ma20": 48.44,
                    "up_days": 7,
                    "volatility_20d": 7.53,
                    "total_score": 8.5,
                    "buy_signals": [
                        {
                            "rule_name": "主升浪启动",
                            "description": "连续上涨、均线发散",
                            "messages": ["连续上涨7天以上", "5日均线在10日均线上方"]
                        }
                    ]
                }
            ],
            "sell_signals": [],
            "watch": [
                {
                    "stock_code": "00001",
                    "name": "腾讯控股",
                    "current_price": 350.0,
                    "change_pct": -1.5
                }
            ]
        }
    }

    generator = ReportGenerator()
    path = generator.generate(test_result)
    print(f"测试报告生成: {path}")


if __name__ == "__main__":
    test_reporter()
