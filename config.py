"""
项目配置文件 - 存储 API Key 等敏感信息
"""
import os

# Twelve Data API Key (免费申请: https://twelvedata.com/pricing)
# 每天 800 次请求,8 个 symbol 限制
TWELVE_DATA_API_KEY = os.environ.get('TWELVE_DATA_API_KEY', '84ac6382f168443e99c4bdb56cacbe3f')

# 是否启用 Twelve Data 数据源
USE_TWELVE_DATA = TWELVE_DATA_API_KEY != 'YOUR_API_KEY_HERE'
