"""
港股历史K线数据获取模块
数据源优先级：Twelve Data -> 东方财富网 -> 新浪财经 -> 雪球 -> 雅虎财经
"""
import requests
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
import json
import time
import random
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from core.database import get_db


# 请求头
HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept': 'application/json, text/javascript, */*; q=0.01',
    'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
    'Referer': 'https://quote.eastmoney.com/'
}

# 创建session，启用代理
session = requests.Session()
session.trust_env = True  # 使用环境变量中的代理

# 代理配置
import os
_proxy = os.environ.get('HTTPS_PROXY') or os.environ.get('https_proxy') or os.environ.get('HTTP_PROXY')
PROXIES = {'http': _proxy, 'https': _proxy} if _proxy else None

# 请求间隔
REQUEST_DELAY = 1.5  # 秒
MAX_RETRIES = 3


def fetch_history_data(stock_code: str, days: int = 60) -> List[Dict]:
    """
    获取港股/美股历史K线数据

    参数:
        stock_code: 股票代码，港股如 "00700"，美股如 "LUMN"
        days: 获取天数

    返回格式:
    [
        {
            "code": "00700",
            "date": "2026-08-13",
            "open": 100.0,
            "high": 105.0,
            "low": 99.0,
            "close": 103.0,
            "volume": 1234567,
            "amount": 123456789,
            "change_pct": 3.0
        },
        ...
    ]
    """
    # 验证股票代码
    if not is_valid_stock_code(stock_code):
        print(f"❌ 无效的股票代码: {stock_code}")
        return []

    # 数据源列表（按优先级）
    # 已剔除: fetch_from_eastmoney, fetch_from_sina, fetch_from_xueqiu, fetch_from_yahoo（对港美股拉不到数据）
    fetchers = [
        fetch_from_tencent,         # 主力: 港美股都稳定
        fetch_from_twelve_data,     # 备用: 美股历史数据更全
    ]

    for fetcher in fetchers:
        try:
            print(f"   尝试数据源: {fetcher.__name__}")
            data = fetcher(stock_code, days)
            if data and len(data) >= 5:  # 至少需要5天数据才有意义
                print(f"   ✅ {fetcher.__name__} 成功获取 {len(data)} 条数据")
                return data
            else:
                print(f"   ⚠️ {fetcher.__name__} 数据不足，继续尝试下一个...")
        except Exception as e:
            print(f"   ❌ {fetcher.__name__} 失败: {e}")

        # 请求间隔
        time.sleep(REQUEST_DELAY)

    print(f"❌ 所有数据源均失败，无法获取 {stock_code} 的历史数据")
    return []


def is_valid_hk_code(code: str) -> bool:
    """验证港股代码格式"""
    return len(code) == 5 and code.isdigit()


def is_valid_us_code(code: str) -> bool:
    """验证美股代码格式"""
    code_upper = code.upper()
    return code_upper.isalpha() and 1 <= len(code_upper) <= 5


def is_valid_stock_code(code: str) -> bool:
    """验证股票代码格式（港股或美股）"""
    return is_valid_hk_code(code) or is_valid_us_code(code)


def get_market_prefix(code: str) -> str:
    """获取市场前缀"""
    if is_valid_us_code(code):
        return "us"
    return "hk"


def fetch_from_tencent(stock_code: str, days: int) -> List[Dict]:
    """
    腾讯财经港股/美股历史K线数据获取
    """
    # 不使用代理，直接连接国内
    session_no_proxy = requests.Session()
    session_no_proxy.trust_env = False

    # 使用腾讯历史K线API
    url = f"http://web.ifzq.gtimg.cn/appstock/app/fqkline/get"

    market_prefix = get_market_prefix(stock_code)
    code_param = f"{market_prefix}{stock_code.upper()}"

    params = {
        'param': f'{code_param},day,,,{days},qfq'  # qfq=前复权
    }

    try:
        response = session_no_proxy.get(url, params=params, timeout=15, verify=False)

        if response.status_code != 200:
            return []

        data = response.json()

        if data.get('code') != 0:
            return []

        # 解析数据
        all_data = data.get('data', {})
        # 根据 market_prefix 动态查找 key
        klines = all_data.get(code_param.lower(), {}).get('day', [])
        if not klines:
            # 尝试另一种大小写
            klines = all_data.get(code_param, {}).get('day', [])

        if not klines:
            return []

        # 解析K线数据
        result = []
        for item in klines:
            # 格式: ["日期", "开盘", "收盘", "最高", "最低", "成交量"]
            if len(item) >= 6:
                try:
                    trade_date = item[0]
                    open_price = float(item[1])
                    close_price = float(item[2])
                    high = float(item[3])
                    low = float(item[4])
                    volume = int(float(item[5]))

                    result.append({
                        'code': stock_code,
                        'date': trade_date,
                        'open': open_price,
                        'high': high,
                        'low': low,
                        'close': close_price,
                        'volume': volume,
                        'amount': 0,
                        'change_pct': 0  # 稍后计算
                    })
                except (ValueError, IndexError):
                    continue

        # 计算涨跌幅
        for i in range(1, len(result)):
            prev_close = result[i-1]['close']
            if prev_close > 0:
                result[i]['change_pct'] = round((result[i]['close'] - prev_close) / prev_close * 100, 2)

        return result

    except Exception as e:
        print(f"   Tencent 请求异常: {e}")
        return []


def fetch_from_twelve_data(stock_code: str, days: int) -> List[Dict]:
    """
    Twelve Data 免费API获取港股/美股数据
    需要申请免费API key: https://twelvedata.com
    免费版: 每天 800 次, 8 symbols, 5年历史
    """
    # 从配置文件读取 API key
    try:
        from config import TWELVE_DATA_API_KEY
        API_KEY = TWELVE_DATA_API_KEY
    except ImportError:
        API_KEY = "4c0676a4971b4376a9a78e02b2bf7f7c"

    try:
        # 根据市场类型构造 symbol
        if is_valid_us_code(stock_code):
            # 美股: 直接用代码(如 LUMN, AAPL)
            symbol = stock_code.upper()
        else:
            # 港股: HK/00700 格式
            symbol = f"HK/{stock_code}"

        url = "https://api.twelvedata.com/time_series"

        params = {
            "symbol": symbol,
            "interval": "1day",
            "outputsize": min(days, 5000),  # 免费版每天800次但单次最多5000条
            "apikey": API_KEY,
            "format": "JSON"
        }

        response = session.get(url, params=params, proxies=PROXIES, timeout=15, verify=False)

        if response.status_code != 200:
            return []

        data = response.json()

        if data.get("code") == 400 or data.get("status") == "error":
            print(f"   Twelve Data错误: {data.get('message', '未知错误')}")
            return []

        if not data.get("values"):
            return []

        # 解析数据
        result = []
        for item in data["values"]:
            result.append({
                'code': stock_code,
                'datetime': item['datetime'],
                'open': float(item['open']),
                'high': float(item['high']),
                'low': float(item['low']),
                'close': float(item['close']),
                'volume': int(float(item['volume'])),
            })

        # 按日期正序排列
        result.sort(key=lambda x: x['datetime'])

        # 转换格式并计算涨跌幅
        formatted = []
        for i, item in enumerate(result):
            change_pct = 0
            if i > 0:
                prev_close = result[i-1]['close']
                if prev_close > 0:
                    change_pct = (item['close'] - prev_close) / prev_close * 100

            formatted.append({
                'code': stock_code,
                'date': item['datetime'],
                'open': item['open'],
                'high': item['high'],
                'low': item['low'],
                'close': item['close'],
                'volume': item['volume'],
                'amount': 0,  # 免费版没有成交额
                'change_pct': round(change_pct, 2)
            })

        return formatted

    except Exception as e:
        print(f"   Twelve Data 请求异常: {e}")
        return []


def fetch_and_save(stock_code: str, days: int = 60) -> List[Dict]:
    """
    获取历史数据并保存到数据库

    参数:
        stock_code: 股票代码
        days: 获取天数

    返回:
        历史数据列表
    """
    print(f"正在获取 {stock_code} 历史数据...")

    # 先获取股票名称
    name = get_stock_name(stock_code)

    # 获取数据
    data = fetch_history_data(stock_code, days)

    if not data:
        return []

    # 给每条数据添加股票名称
    for item in data:
        item['name'] = name

    # 保存到数据库
    try:
        db = get_db()
        if db.connect():
            saved = db.batch_insert_daily_data(data)
            print(f"   已保存 {saved} 条数据到数据库")
            db.close()
            return data
    except Exception as e:
        print(f"   保存数据库失败: {e}")

    return data


def get_stock_name(stock_code: str) -> str:
    """获取股票名称"""
    try:
        import requests

        session = requests.Session()
        session.trust_env = False

        url = f"http://qt.gtimg.cn/q=hk{stock_code}"
        resp = session.get(url, timeout=10)

        import re
        match = re.search(r'v_hk\d+="(.+?)"', resp.text)
        if match:
            data_str = match.group(1)
            parts = data_str.split('~')
            if len(parts) >= 2:
                return parts[1]  # 股票名称
    except:
        pass
    return ''


if __name__ == "__main__":
    # 测试
    print("测试获取港股历史数据...")
    data = fetch_history_data("00700", 30)
    print(f"获取到 {len(data)} 条数据")
    if data:
        print(data[:3])
