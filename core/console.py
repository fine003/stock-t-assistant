"""
控制台彩色输出和进度显示模块
"""
import sys
import time
from typing import Optional


# ANSI颜色代码
class Colors:
    """终端颜色"""
    RESET = '\033[0m'
    BOLD = '\033[1m'
    DIM = '\033[2m'

    # 前景色
    BLACK = '\033[30m'
    RED = '\033[31m'
    GREEN = '\033[32m'
    YELLOW = '\033[33m'
    BLUE = '\033[34m'
    MAGENTA = '\033[35m'
    CYAN = '\033[36m'
    WHITE = '\033[37m'

    # 背景色
    BG_BLACK = '\033[40m'
    BG_RED = '\033[41m'
    BG_GREEN = '\033[42m'
    BG_YELLOW = '\033[43m'
    BG_BLUE = '\033[44m'
    BG_MAGENTA = '\033[45m'
    BG_CYAN = '\033[46m'
    BG_WHITE = '\033[47m'


def colorize(text: str, color: str) -> str:
    """给文本添加颜色"""
    return f"{color}{text}{Colors.RESET}"


def bold(text: str) -> str:
    """加粗文本"""
    return f"{Colors.BOLD}{text}{Colors.RESET}"


# 常用颜色函数
def red(text: str) -> str:
    return colorize(text, Colors.RED)


def green(text: str) -> str:
    return colorize(text, Colors.GREEN)


def yellow(text: str) -> str:
    return colorize(text, Colors.YELLOW)


def blue(text: str) -> str:
    return colorize(text, Colors.BLUE)


def cyan(text: str) -> str:
    return colorize(text, Colors.CYAN)


def magenta(text: str) -> str:
    return colorize(text, Colors.MAGENTA)


def gray(text: str) -> str:
    return colorize(text, Colors.DIM)


# 状态相关
def success(text: str) -> str:
    return green(f"✓ {text}")


def error(text: str) -> str:
    return red(f"✗ {text}")


def warning(text: str) -> str:
    return yellow(f"⚠ {text}")


def info(text: str) -> str:
    return cyan(f"ℹ {text}")


# 进度条
class ProgressBar:
    """简单的进度条"""

    def __init__(self, total: int, width: int = 40, prefix: str = "进度"):
        self.total = total
        self.width = width
        self.prefix = prefix
        self.current = 0

    def update(self, current: int = None):
        """更新进度"""
        if current is not None:
            self.current = current
        else:
            self.current += 1

        percent = self.current / self.total if self.total > 0 else 0
        filled = int(self.width * percent)
        bar = "█" * filled + "░" * (self.width - filled)

        # 打印进度条（不换行）
        sys.stdout.write(f"\r{self.prefix}: |{bar}| {self.current}/{self.total} ({percent*100:.1f}%)")
        sys.stdout.flush()

        if self.current >= self.total:
            sys.stdout.write("\n")

    def finish(self):
        """完成进度条"""
        self.current = self.total
        self.update()
        sys.stdout.write("\n")


class Spinner:
    """旋转等待动画"""

    def __init__(self, message: str = "加载中"):
        self.message = message
        self.frames = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
        self.current = 0
        self.running = False

    def spin(self):
        """旋转一帧"""
        frame = self.frames[self.current % len(self.frames)]
        sys.stdout.write(f"\r{self.message}... {frame}")
        sys.stdout.flush()
        self.current += 1

    def start(self):
        """开始动画"""
        self.running = True
        while self.running:
            self.spin()
            time.sleep(0.1)

    def stop(self):
        """停止动画"""
        self.running = False
        sys.stdout.write(f"\r{self.message}... 完成!\n")


# 表格输出
def print_table(headers: list, rows: list, max_width: int = 60):
    """打印简单的表格"""
    if not rows:
        return

    # 计算每列宽度
    col_widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            col_widths[i] = max(col_widths[i], len(str(cell)))

    # 限制最大宽度
    col_widths = [min(w, max_width // len(headers)) for w in col_widths]

    # 打印表头
    header_line = " | ".join(h.ljust(col_widths[i]) for i, h in enumerate(headers))
    print(bold(header_line))
    print("-" * len(header_line))

    # 打印数据行
    for row in rows:
        line = " | ".join(str(cell).ljust(col_widths[i])[:col_widths[i]] for i, cell in enumerate(row))
        print(line)


# 分隔线
def separator(char: str = "─", length: int = 60):
    """打印分隔线"""
    print(gray(char * length))


def section(title: str):
    """打印章节标题"""
    print()
    print(bold(cyan(f"━━━ {title} ━━━")))
    print()


# 格式化输出
def format_price(price: float) -> str:
    """格式化价格"""
    return f"${price:.2f}" if price else "N/A"


def format_percent(value: float, include_sign: bool = True) -> str:
    """格式化百分比"""
    if value is None:
        return "N/A"
    sign = "+" if value > 0 and include_sign else ""
    return f"{sign}{value:.2f}%"


def format_number(num: int) -> str:
    """格式化大数字"""
    if num >= 1_000_000_000:
        return f"{num/1_000_000_000:.1f}B"
    elif num >= 1_000_000:
        return f"{num/1_000_000:.1f}M"
    elif num >= 1_000:
        return f"{num/1_000:.1f}K"
    return str(num)


# 打印带颜色的统计信息
def print_stats(stats: dict):
    """打印统计信息"""
    for key, value in stats.items():
        if isinstance(value, int):
            print(f"  {gray(key)}: {bold(str(value))}")
        elif isinstance(value, float):
            print(f"  {gray(key)}: {bold(f'{value:.2f}')}")
        else:
            print(f"  {gray(key)}: {bold(str(value))}")


if __name__ == "__main__":
    # 测试
    print()
    print(bold("测试彩色输出"))
    print()

    print(success("成功消息"))
    print(error("错误消息"))
    print(warning("警告消息"))
    print(info("信息消息"))

    print()
    print(red("红色"), green("绿色"), yellow("黄色"), blue("蓝色"), cyan("青色"), magenta("洋红"))

    print()
    print("进度条测试:")
    pb = ProgressBar(20, prefix="下载")
    for _ in range(20):
        pb.update()
        time.sleep(0.05)

    print()
    print_table(["股票代码", "名称", "评分"], [
        ["00700", "腾讯控股", "85"],
        ["09988", "阿里巴巴", "78"],
    ])
