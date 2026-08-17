"""
统一配置加载模块
从 config.yaml 加载所有配置
"""
import os
import yaml
from typing import Any, Dict, Optional


class Config:
    """统一配置管理器"""

    _instance = None
    _config = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if self._config is None:
            self._load_config()

    def _load_config(self):
        """加载配置文件"""
        # 查找配置文件
        config_paths = [
            os.path.join(os.path.dirname(__file__), "..", "config.yaml"),
            os.path.join(os.path.dirname(__file__), "..", "..", "config.yaml"),
            os.path.join(os.path.dirname(__file__), "config.yaml"),
        ]

        config_path = None
        for path in config_paths:
            if os.path.exists(path):
                config_path = path
                break

        if config_path is None:
            # 使用默认配置
            self._config = self._default_config()
            return

        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                self._config = yaml.safe_load(f)
        except Exception as e:
            print(f"加载配置文件失败: {e}，使用默认配置")
            self._config = self._default_config()

    def _default_config(self) -> Dict:
        """默认配置"""
        return {
            "app": {
                "name": "股票做T助手",
                "version": "1.0.0",
                "debug": False
            },
            "database": {
                "host": "127.0.0.1",
                "port": 3306,
                "user": "stock_user",
                "password": "",
                "database": "stock_db",
                "charset": "utf8mb4"
            },
            "scanner": {
                "max_workers": 3,
                "delay_between_requests": 1.5,
                "auto_fetch_stocks": True,
                "batch_size": 50
            },
            "logging": {
                "level": "INFO",
                "console": True,
                "file": True,
                "log_dir": "logs"
            }
        }

    def get(self, key: str, default: Any = None) -> Any:
        """
        获取配置项，支持点号分隔的路径

        示例:
            config.get("database.host")
            config.get("scanner.max_workers", 5)
        """
        keys = key.split(".")
        value = self._config

        for k in keys:
            if isinstance(value, dict):
                value = value.get(k)
            else:
                return default

            if value is None:
                return default

        return value

    def get_section(self, section: str) -> Dict:
        """获取整个配置节"""
        return self._config.get(section, {})

    @property
    def database(self) -> Dict:
        """数据库配置"""
        return self.get_section("database")

    @property
    def scanner(self) -> Dict:
        """扫描器配置"""
        return self.get_section("scanner")

    @property
    def logging(self) -> Dict:
        """日志配置"""
        return self.get_section("logging")

    @property
    def rules(self) -> Dict:
        """规则配置"""
        return self.get_section("rules")

    @property
    def indicators(self) -> Dict:
        """指标配置"""
        return self.get_section("indicators")


# 全局配置实例
config = Config()


def get_config() -> Config:
    """获取配置实例"""
    return config


# 便捷函数
def get_db_config() -> Dict:
    """获取数据库配置"""
    return config.database


def get_scanner_config() -> Dict:
    """获取扫描器配置"""
    return config.scanner


def get_logging_config() -> Dict:
    """获取日志配置"""
    return config.logging


if __name__ == "__main__":
    # 测试
    cfg = get_config()
    print(f"应用名称: {cfg.get('app.name')}")
    print(f"数据库主机: {cfg.get('database.host')}")
    print(f"扫描并发数: {cfg.get('scanner.max_workers')}")
    print(f"日志级别: {cfg.get('logging.level')}")
