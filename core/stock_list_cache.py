"""港股列表本地缓存"""
import json
import os
import time
from typing import List, Dict

CACHE_DIR = os.path.join(os.path.dirname(__file__), "..", "cache")
CACHE_FILE = os.path.join(CACHE_DIR, "hk_stock_list.json")
CACHE_TTL = 86400  # 24 小时


def _ensure_cache_dir():
    if not os.path.exists(CACHE_DIR):
        os.makedirs(CACHE_DIR)


def _is_cache_fresh():
    if not os.path.exists(CACHE_FILE):
        return False
    mtime = os.path.getmtime(CACHE_FILE)
    return (time.time() - mtime) < CACHE_TTL


def _load_from_cache() -> List[Dict]:
    with open(CACHE_FILE, encoding="utf-8") as f:
        return json.load(f)


def _save_to_cache(stocks: List[Dict]):
    _ensure_cache_dir()
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(stocks, f, ensure_ascii=False, indent=2)


def get_hk_stock_list(force_refresh: bool = False) -> List[Dict]:
    """
    获取港股列表（带 24 小时本地缓存）

    Args:
        force_refresh: 强制刷新缓存（每 24h 自动过期）

    Returns:
        港股列表 [{"code": "00700", "name": "腾讯控股"}, ...]
    """
    if not force_refresh and _is_cache_fresh():
        print(f"[缓存命中] 港股列表直接读磁盘 (cache/hk_stock_list.json)")
        return _load_from_cache()

    print("[刷新缓存] 正在从网络拉取港股列表...")
    from core.hk_stock_list import HKStockListFetcher
    fetcher = HKStockListFetcher()
    stocks = fetcher.fetch_all_hk_stocks()

    if stocks:
        _save_to_cache(stocks)
        print(f"[已缓存] 写入 {CACHE_FILE}")
    return stocks
