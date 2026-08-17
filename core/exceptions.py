"""
统一异常处理模块
定义项目专用异常类
"""
from typing import Optional, Any
from core.logger import get_logger

# 获取logger
logger = get_logger("exceptions")


class StockAssistantError(Exception):
    """股票助手基础异常类"""

    def __init__(self, message: str, code: Optional[str] = None, details: Optional[Any] = None):
        self.message = message
        self.code = code
        self.details = details
        super().__init__(self.message)

    def __str__(self):
        if self.code:
            return f"[{self.code}] {self.message}"
        return self.message


class DataFetchError(StockAssistantError):
    """数据获取异常"""
    pass


class DataNotFoundError(StockAssistantError):
    """数据不存在异常"""
    pass


class DatabaseError(StockAssistantError):
    """数据库操作异常"""
    pass


class RuleEvaluationError(StockAssistantError):
    """规则评估异常"""
    pass


class ConfigurationError(StockAssistantError):
    """配置错误异常"""
    pass


class NetworkError(StockAssistantError):
    """网络请求异常"""
    pass


class ValidationError(StockAssistantError):
    """数据验证异常"""
    pass


def handle_exception(
    e: Exception,
    context: str = "",
    reraise: bool = False,
    default_return: Any = None
) -> Any:
    """
    统一异常处理函数

    Args:
        e: 捕获的异常
        context: 上下文信息
        reraise: 是否重新抛出异常
        default_return: 默认返回值

    Returns:
        default_return 或抛出异常
    """
    # 已经是项目定义的异常
    if isinstance(e, StockAssistantError):
        logger.error(f"{context}: {e.message}" if context else e.message)
        if e.details:
            logger.debug(f"异常详情: {e.details}")
    else:
        # 其他异常
        error_msg = f"{context}: {str(e)}" if context else str(e)
        logger.error(error_msg)

    if reraise:
        raise e

    return default_return


def safe_call(func, *args, default_return=None, context: str = "", **kwargs):
    """
    安全调用函数，捕获异常

    Args:
        func: 要调用的函数
        *args: 位置参数
        default_return: 默认返回值
        context: 上下文信息
        **kwargs: 关键字参数

    Returns:
        函数返回值或 default_return
    """
    try:
        return func(*args, **kwargs)
    except Exception as e:
        handle_exception(e, context=context, default_return=default_return)
        return default_return


# 装饰器：自动捕获异常并记录
def catch_errors(default_return=None, context: str = ""):
    """
    装饰器：自动捕获函数异常

    Args:
        default_return: 默认返回值
        context: 上下文信息

    示例:
        @catch_errors(default_return={}, context="获取股票数据")
        def fetch_stock(code):
            ...
    """
    def decorator(func):
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except Exception as e:
                ctx = context or func.__name__
                return handle_exception(e, context=ctx, default_return=default_return)
        return wrapper
    return decorator


if __name__ == "__main__":
    # 测试异常
    try:
        raise DataFetchError("无法获取股票数据", code="E001", details={"code": "00700"})
    except StockAssistantError as e:
        handle_exception(e, context="测试")

    # 测试安全调用
    def test_func(x):
        return 1 / x

    result = safe_call(test_func, 0, default_return=999, context="除法运算")
    print(f"安全调用结果: {result}")
