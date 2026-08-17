"""
MySQL数据库连接模块 - 支持连接池
"""
import pymysql
import json
import os
from typing import List, Dict, Optional, Any
from datetime import datetime, date
from dbutils.pooled_db import PooledDB


class Database:
    """MySQL数据库操作类 - 使用连接池"""

    # 类级别的连接池（所有实例共享）
    _pool = None
    _pool_config = None

    def __init__(self, config_path: str = None):
        """初始化数据库连接"""
        if config_path is None:
            config_path = os.path.join(
                os.path.dirname(__file__),
                "..",
                "config",
                "database.json"
            )

        # 加载配置
        with open(config_path, 'r', encoding='utf-8') as f:
            self.config = json.load(f)

        self.connection = None
        self.cursor = None

        # 初始化连接池（如果尚未初始化或配置变更）
        self._init_pool()

    @classmethod
    def _init_pool(cls):
        """初始化连接池"""
        if cls._pool is None:
            # 读取配置
            config_path = os.path.join(
                os.path.dirname(__file__),
                "..",
                "config",
                "database.json"
            )

            if not os.path.exists(config_path):
                # 默认配置
                cls._pool_config = {
                    'host': '127.0.0.1',
                    'port': 3306,
                    'user': 'stock_user',
                    'password': '',
                    'database': 'stock_db',
                    'charset': 'utf8mb4'
                }
            else:
                with open(config_path, 'r', encoding='utf-8') as f:
                    cls._pool_config = json.load(f)

            # 创建连接池
            cls._pool = PooledDB(
                creator=pymysql,
                maxconnections=10,  # 最大连接数
                mincached=2,        # 最小空闲连接数
                maxcached=5,       # 最大空闲连接数
                maxshared=0,       # 最大共享连接数（0表示不共享）
                blocking=True,      # 连接耗尽时是否等待
                maxusage=None,      # 连接最大使用次数
                setsession=[],      # 开始会话前执行的命令
                ping=1,             # 检查连接是否有效
                host=cls._pool_config.get('host', '127.0.0.1'),
                port=cls._pool_config.get('port', 3306),
                user=cls._pool_config.get('user', 'stock_user'),
                password=cls._pool_config.get('password', ''),
                database=cls._pool_config.get('database', 'stock_db'),
                charset=cls._pool_config.get('charset', 'utf8mb4'),
                cursorclass=pymysql.cursors.DictCursor
            )
            print(f"✅ 数据库连接池已初始化: {cls._pool_config['host']}:{cls._pool_config['port']}")

    def connect(self) -> bool:
        """从连接池获取连接"""
        try:
            self.connection = self._pool.connection()
            self.cursor = self.connection.cursor()
            return True
        except pymysql.Error as e:
            print(f"❌ 从连接池获取连接失败: {e}")
            return False

    def close(self):
        """归还连接到连接池"""
        if self.cursor:
            self.cursor.close()
        if self.connection:
            self.connection.close()  # 归还到连接池，不是真正关闭

    def create_database_if_not_exists(self):
        """创建数据库（如果不存在）"""
        try:
            # 使用临时连接创建数据库
            conn = pymysql.connect(
                host=self._pool_config.get('host', '127.0.0.1'),
                port=self._pool_config.get('port', 3306),
                user=self._pool_config.get('user', 'stock_user'),
                password=self._pool_config.get('password', ''),
                charset=self._pool_config.get('charset', 'utf8mb4')
            )
            cursor = conn.cursor()

            db_name = self._pool_config.get('database', 'stock_db')
            cursor.execute(f"CREATE DATABASE IF NOT EXISTS {db_name} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
            print(f"✅ 数据库 {db_name} 已创建或已存在")

            cursor.close()
            conn.close()
        except pymysql.Error as e:
            print(f"❌ 创建数据库失败: {e}")
            raise

    def create_table_if_not_exists(self):
        """创建日线行情表（如果不存在）"""
        sql = """
        CREATE TABLE IF NOT EXISTS daily_price (
            code VARCHAR(10) NOT NULL,
            trade_date DATE NOT NULL,
            open DECIMAL(12,3),
            high DECIMAL(12,3),
            low DECIMAL(12,3),
            close DECIMAL(12,3),
            volume BIGINT,
            amount DECIMAL(20,2),
            change_pct DECIMAL(8,2),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (code, trade_date),
            INDEX idx_code (code),
            INDEX idx_trade_date (trade_date)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
        """
        try:
            self.cursor.execute(sql)
            self.connection.commit()
            print("✅ daily_price 表已创建或已存在")
        except pymysql.Error as e:
            print(f"❌ 创建表失败: {e}")
            raise

    def insert_daily_data(self, code: str, trade_date: str, open_price: float,
                         high: float, low: float, close: float,
                         volume: int, amount: float, change_pct: float, name: str = '') -> bool:
        """
        插入单条日线数据
        使用 INSERT ... ON DUPLICATE KEY UPDATE 避免主键冲突
        """
        sql = """
        INSERT INTO daily_price (code, name, trade_date, open, high, low, close, volume, amount, change_pct)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            name = VALUES(name),
            open = VALUES(open),
            high = VALUES(high),
            low = VALUES(low),
            close = VALUES(close),
            volume = VALUES(volume),
            amount = VALUES(amount),
            change_pct = VALUES(change_pct)
        """
        try:
            self.cursor.execute(sql, (code, name, trade_date, open_price, high, low, close, volume, amount, change_pct))
            self.connection.commit()
            return True
        except pymysql.Error as e:
            print(f"❌ 插入数据失败 ({code}, {trade_date}): {e}")
            self.connection.rollback()
            return False

    def batch_insert_daily_data(self, rows: List[Dict]) -> int:
        """
        批量插入日线数据
        返回成功插入的数量
        """
        if not rows:
            return 0

        sql = """
        INSERT INTO daily_price (code, name, trade_date, open, high, low, close, volume, amount, change_pct)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            name = VALUES(name),
            open = VALUES(open),
            high = VALUES(high),
            low = VALUES(low),
            close = VALUES(close),
            volume = VALUES(volume),
            amount = VALUES(amount),
            change_pct = VALUES(change_pct)
        """

        try:
            values = []
            for row in rows:
                values.append((
                    row.get('code'),
                    row.get('name', ''),
                    row.get('date'),
                    row.get('open'),
                    row.get('high'),
                    row.get('low'),
                    row.get('close'),
                    row.get('volume'),
                    row.get('amount'),
                    row.get('change_pct')
                ))

            self.cursor.executemany(sql, values)
            self.connection.commit()
            return len(rows)
        except pymysql.Error as e:
            print(f"❌ 批量插入数据失败: {e}")
            self.connection.rollback()
            return 0

    def get_history(self, code: str, days: int = 60) -> List[Dict]:
        """
        获取历史K线数据
        返回格式：[{date, open, high, low, close, volume, amount, change_pct}, ...]
        """
        sql = """
        SELECT trade_date as date, open, high, low, close, volume, amount, change_pct
        FROM daily_price
        WHERE code = %s
        ORDER BY trade_date DESC
        LIMIT %s
        """

        try:
            self.cursor.execute(sql, (code, days))
            results = self.cursor.fetchall()

            # 转换日期格式和数值类型
            for row in results:
                # 转换日期
                if isinstance(row.get('date'), (datetime, date)):
                    row['date'] = row['date'].strftime('%Y-%m-%d')
                # 转换Decimal为float
                for key, value in row.items():
                    if key != 'date' and value is not None:
                        row[key] = float(value)

            return results
        except pymysql.Error as e:
            print(f"❌ 查询历史数据失败: {e}")
            return []

    def get_latest_trade_date(self, code: str) -> Optional[str]:
        """获取最新的交易日期"""
        sql = """
        SELECT MAX(trade_date) as latest_date
        FROM daily_price
        WHERE code = %s
        """

        try:
            self.cursor.execute(sql, (code,))
            result = self.cursor.fetchone()
            if result and result.get('latest_date'):
                if isinstance(result['latest_date'], (datetime, date)):
                    return result['latest_date'].strftime('%Y-%m-%d')
                return str(result['latest_date'])
            return None
        except pymysql.Error as e:
            print(f"❌ 查询最新日期失败: {e}")
            return None

    def has_data(self, code: str, trade_date: str) -> bool:
        """检查指定日期的数据是否存在"""
        sql = """
        SELECT COUNT(*) as cnt
        FROM daily_price
        WHERE code = %s AND trade_date = %s
        """

        try:
            self.cursor.execute(sql, (code, trade_date))
            result = self.cursor.fetchone()
            return result.get('cnt', 0) > 0
        except pymysql.Error as e:
            print(f"❌ 检查数据存在性失败: {e}")
            return False

    def delete_data(self, code: str, trade_date: str) -> bool:
        """删除指定日期的数据"""
        sql = """
        DELETE FROM daily_price
        WHERE code = %s AND trade_date = %s
        """

        try:
            self.cursor.execute(sql, (code, trade_date))
            self.connection.commit()
            return True
        except pymysql.Error as e:
            print(f"❌ 删除数据失败: {e}")
            self.connection.rollback()
            return False

    def get_data_count(self, code: str) -> int:
        """获取指定股票的数据条数"""
        sql = "SELECT COUNT(*) as cnt FROM daily_price WHERE code = %s"

        try:
            self.cursor.execute(sql, (code,))
            result = self.cursor.fetchone()
            return result.get('cnt', 0) if result else 0
        except pymysql.Error as e:
            print(f"❌ 查询数据条数失败: {e}")
            return 0


# 便捷函数
def get_db() -> Database:
    """获取数据库实例"""
    return Database()


def close_pool():
    """关闭连接池（程序结束时调用）"""
    if Database._pool:
        Database._pool.close()
        print("✅ 数据库连接池已关闭")


if __name__ == "__main__":
    # 测试数据库连接
    db = Database()
    if db.connect():
        db.create_database_if_not_exists()
        db.create_table_if_not_exists()

        # 测试查询
        print("\n=== 测试查询 ===")
        history = db.get_history("00700", 5)
        print(f"00700 最近5天数据: {len(history)} 条")

        db.close()

        # 关闭连接池
        close_pool()
