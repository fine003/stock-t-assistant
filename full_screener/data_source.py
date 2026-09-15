"""
数据源模块：全部 requests 直连，不依赖 MySQL / akshare
- 东财 ulist：全量港股快照（一级初筛）
- 腾讯 fqkline：个股历史 K 线（二级深筛）
- 腾讯 qt.gtimg：恒指快照
- 东财 kamt：南向资金流（尽力而为，失败不影响主流程）
"""
import time
import json
import random
import requests
import urllib3
from typing import List, Dict, Optional

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Referer": "https://quote.eastmoney.com/",
}
REQUEST_DELAY = 0.6  # 秒，深筛逐支拉 K 线的间隔


# ============================================================
# 一级：全量港股快照（东财）
# ============================================================
def fetch_all_hk_snapshot(batch_size: int = 100, max_code: int = 10000) -> List[Dict]:
    """
    获取全量港股当日快照（腾讯 qt.gtimg 批量，遍历代码区间 00001-09999）
    无效代码返回 v_pv_none_match，可过滤。

    腾讯字段索引：1=名称 2=代码 3=最新价 4=昨收 5=今开 32=涨跌幅%
                  33=最高 34=最低 37=成交额(元) 38=换手率 50=量比 45=总市值(亿)

    返回 [{code, name, price, prev_close, open, change_pct, high, low,
           amount, turnover, volume_ratio, market_cap}, ...]
    """
    import re
    stocks = []
    s = requests.Session()
    s.trust_env = False  # 直连
    try:
        for start in range(1, max_code, batch_size):
            codes = [f"hk{i:05d}" for i in range(start, min(start + batch_size, max_code))]
            url = "http://qt.gtimg.cn/q=" + ",".join(codes)
            resp = s.get(url, timeout=20, verify=False)
            for code, v in re.findall(r'v_hk(\d+)="([^"]*)"', resp.text):
                if not v or v == "" or v == " ":
                    continue
                parts = v.split("~")
                if len(parts) < 51:
                    continue
                stocks.append({
                    "code": code,
                    "name": parts[1],
                    "price": _f(parts[3]),
                    "prev_close": _f(parts[4]),
                    "open": _f(parts[5]),
                    "change_pct": _f(parts[32]),
                    "high": _f(parts[33]),
                    "low": _f(parts[34]),
                    "amount": _f(parts[37]),          # 成交额（元）
                    "turnover": _f(parts[38]),        # 换手率 %（港股可能缺失）
                    "volume_ratio": _f(parts[50]),    # 量比
                    "market_cap": _f(parts[45]),      # 总市值（亿）
                })
            time.sleep(0.05)
    except Exception as e:
        print(f"❌ 获取全量港股快照失败: {e}")
    return stocks


# ============================================================
# 二级：个股历史 K 线（腾讯）
# ============================================================
def fetch_kline(code: str, days: int = 120) -> List[Dict]:
    """
    腾讯历史 K 线（前复权）
    返回 [{date, open, close, high, low, volume, change_pct}, ...]（正序）
    """
    code = str(code).zfill(5)
    param = f"hk{code},day,,,{days},qfq"
    url = "http://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
    try:
        s = requests.Session()
        s.trust_env = False  # 直连，不走代理
        resp = s.get(url, params={"param": param}, timeout=15, verify=False)
        data = resp.json()
        if data.get("code") != 0:
            return []
        node = (data.get("data") or {})
        klines = node.get(f"hk{code}", {}).get("day") or node.get(f"hk{code}", {}).get("qfqday") or []
        if not klines:
            klines = node.get(f"HK{code}", {}).get("day") or []
        result = []
        for it in klines:
            if len(it) < 6:
                continue
            try:
                # 腾讯顺序：日期, 开, 收, 高, 低, 量
                result.append({
                    "date": str(it[0]),
                    "open": float(it[1]),
                    "close": float(it[2]),
                    "high": float(it[3]),
                    "low": float(it[4]),
                    "volume": float(it[5]),
                })
            except (ValueError, IndexError):
                continue
        # 计算涨跌幅
        for i in range(1, len(result)):
            prev = result[i - 1]["close"]
            result[i]["change_pct"] = round((result[i]["close"] - prev) / prev * 100, 2) if prev else 0
        return result
    except Exception as e:
        print(f"⚠️ 拉取 {code} K线失败: {e}")
        return []


# ============================================================
# 恒生指数
# ============================================================
def fetch_hsi_kline(days: int = 120) -> List[Dict]:
    """恒生指数 K 线（腾讯，代码 hkHSI）"""
    url = "http://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
    try:
        s = requests.Session()
        s.trust_env = False
        resp = s.get(url, params={"param": f"hkHSI,day,,,{days},qfq"}, timeout=15, verify=False)
        data = resp.json()
        if data.get("code") != 0:
            return []
        node = (data.get("data") or {}).get("hkHSI") or (data.get("data") or {}).get("hkhsi") or {}
        klines = node.get("day") or []
        result = []
        for it in klines:
            if len(it) < 6:
                continue
            try:
                result.append({
                    "date": str(it[0]), "open": float(it[1]), "close": float(it[2]),
                    "high": float(it[3]), "low": float(it[4]), "volume": float(it[5]),
                })
            except (ValueError, IndexError):
                continue
        return result
    except Exception as e:
        print(f"⚠️ 拉取恒指K线失败: {e}")
        return []


def fetch_hsi_snapshot() -> Dict:
    """恒指实时快照"""
    try:
        s = requests.Session()
        s.trust_env = False
        resp = s.get("http://qt.gtimg.cn/q=hkHSI", timeout=10)
        text = resp.text
        import re
        m = re.search(r'="(.+?)"', text)
        if m:
            parts = m.group(1).split("~")
            if len(parts) > 32:
                return {"name": parts[1], "price": _f(parts[3]),
                        "change_pct": _f(parts[32])}
    except Exception:
        pass
    return {}


# ============================================================
# 南向资金（港股通）—— 尽力而为
# ============================================================
def fetch_southbound_flow() -> Dict:
    """
    南向资金（港股通）净流入，东财接口，失败返回空 dict
    返回 {"net_inflow": float, "status": str}
    """
    url = "https://push2.eastmoney.com/api/qt/kamt.rtmin/get"
    params = {
        "fields1": "f1,f2,f3,f4",
        "fields2": "f51,f52,f53,f54,f55,f56",
        "ut": "b2884a393a59ad64002292a3e90d46a5",
        "_": int(time.time() * 1000),
    }
    try:
        resp = requests.get(url, params=params, headers=HEADERS, timeout=15, verify=False)
        data = resp.json()
        # 南向资金在 s2n 字段（沪港通+深港通）
        d = (data.get("data") or {}).get("s2n") or []
        if not d:
            return {}
        last = d[-1].split(",")  # 时间, 当日净流入, ...
        net = _f(last[1]) if len(last) > 1 else 0
        return {"net_inflow": net, "status": "ok"}
    except Exception:
        return {}


# ============================================================
# 板块映射
# ============================================================
def get_sector(name: str) -> str:
    """按名称关键词映射到板块"""
    from config import SECTOR_KEYWORDS
    if not name:
        return "其他"
    for sector, keywords in SECTOR_KEYWORDS.items():
        for kw in keywords:
            if kw in name:
                return sector
    return "其他"


def _f(v) -> Optional[float]:
    """安全转 float，非法值返回 None"""
    if v in (None, "-", "", "--"):
        return None
    try:
        return float(v)
    except (ValueError, TypeError):
        return None


if __name__ == "__main__":
    print("=== 自测：全量港股快照 ===")
    snap = fetch_all_hk_snapshot()
    print(f"全量港股数量: {len(snap)}")
    if snap:
        for s in snap[:5]:
            print(f"  {s['code']} {s['name']} 价{s['price']} 涨跌{s['change_pct']}% 额{s['amount']}")
    print("\n=== 自测：腾讯 K 线 ===")
    kl = fetch_kline("00700", 60)
    print(f"腾讯 K线条数: {len(kl)}，最后一条: {kl[-1] if kl else '无'}")
    print("\n=== 自测：恒指 ===")
    print(fetch_hsi_snapshot())
    print("\n=== 自测：板块映射 ===")
    for n in ["腾讯控股", "药明生物", "小米集团-W", "比亚迪股份", "中国海洋石油"]:
        print(f"  {n} -> {get_sector(n)}")
