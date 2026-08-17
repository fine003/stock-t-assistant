"""
统一日志模块
支持分级输出到控制台和文件
"""
import logging
import os
from datetime import datetime
from typing import Optional


class Logger:
    """统一日志管理器"""

    _loggers = {}  # 缓存已创建的logger

    @classmethod
    def get_logger(
        cls,
        name: str = "stock_assistant",
        log_dir: str = None,
        level: int = logging.INFO,
        console: bool = True,
        file: bool = True
    ) -> logging.Logger:
        """
        获取logger实例

        Args:
            name: logger名称
            log_dir: 日志目录，默认为 logs/
            level: 日志级别
            console: 是否输出到控制台
            file: 是否输出到文件

        Returns:
            logging.Logger 实例
        """
        # 如果已存在，直接返回
        if name in cls._loggers:
            return cls._loggers[name]

        # 创建logger
        logger = logging.getLogger(name)
        logger.setLevel(level)
        logger.handlers = []  # 清除已有的handlers

        # 日志格式
        formatter = logging.Formatter(
            '%(asctime)s [%(levelname)s] %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )

        # 控制台输出
        if console:
            console_handler = logging.StreamHandler()
            console_handler.setLevel(level)
            console_handler.setFormatter(formatter)
            logger.addHandler(console_handler)

        # 文件输出
        if file:
            if log_dir is None:
                log_dir = os.path.join(
                    os.path.dirname(os.path.dirname(__file__)),
                    'logs'
                )

            os.makedirs(log_dir, exist_ok=True)

            # 每天一个日志文件
            log_file = os.path.join(
                log_dir,
                f"stock_{datetime.now().strftime('%Y%m%d')}.log"
            )

            file_handler = logging.FileHandler(log_file, encoding='utf-8')
            file_handler.setLevel(level)
            file_handler.setFormatter(formatter)
            logger.addHandler(file_handler)

        # 缓存
        cls._loggers[name] = logger
        return logger


# 便捷函数：获取默认logger
def get_logger(name: str = "stock_assistant") -> logging.Logger:
    """获取默认logger"""
    return Logger.get_logger(name)


# 预设的logger
def get_scan_logger() -> logging.Logger:
    """批量扫描专用logger"""
    return Logger.get_logger("scan", level=logging.INFO)


def get_data_logger() -> logging.Logger:
    """数据获取专用logger"""
    return Logger.get_logger("data", level=logging.DEBUG)


def get_trade_logger() -> logging.Logger:
    """交易专用logger（更详细）"""
    return Logger.get_logger("trade", level=logging.DEBUG)


if __name__ == "__main__":
    # 测试
    logger = get_logger()
    logger.debug("DEBUG 级别日志")
    logger.info("INFO 级别日志")
    logger.warning("WARNING 级别日志")
    logger.error("ERROR 级别日志")
