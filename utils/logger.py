#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
日志工具模块
提供统一的日志配置和管理
"""

import os
import sys
import logging
import logging.handlers
from datetime import datetime
from typing import Optional, Dict, Any
import json


class JSONFormatter(logging.Formatter):
    """JSON格式的日志格式化器"""
    
    def format(self, record: logging.LogRecord) -> str:
        """格式化日志记录为JSON"""
        log_data = {
            'timestamp': datetime.utcnow().isoformat() + 'Z',
            'level': record.levelname,
            'logger': record.name,
            'message': record.getMessage(),
            'module': record.module,
            'function': record.funcName,
            'line': record.lineno,
        }
        
        # 添加额外字段
        if hasattr(record, 'extra') and record.extra:
            log_data.update(record.extra)
        
        # 添加异常信息
        if record.exc_info:
            log_data['exception'] = self.formatException(record.exc_info)
        
        return json.dumps(log_data, ensure_ascii=False)


class ColoredFormatter(logging.Formatter):
    """彩色控制台日志格式化器"""
    
    COLORS = {
        'DEBUG': '\033[0;36m',    # 青色
        'INFO': '\033[0;32m',     # 绿色
        'WARNING': '\033[0;33m',  # 黄色
        'ERROR': '\033[0;31m',    # 红色
        'CRITICAL': '\033[0;35m', # 紫色
        'RESET': '\033[0m'        # 重置颜色
    }
    
    def format(self, record: logging.LogRecord) -> str:
        """格式化日志记录"""
        levelname = record.levelname
        if levelname in self.COLORS:
            color = self.COLORS[levelname]
            reset = self.COLORS['RESET']
            record.levelname = f"{color}{levelname}{reset}"
            record.msg = f"{color}{record.getMessage()}{reset}"
        
        return super().format(record)


def setup_logger(
    name: str = "TradingSystem",
    level: str = "INFO",
    log_file: Optional[str] = None,
    max_bytes: int = 10 * 1024 * 1024,  # 10MB
    backup_count: int = 5,
    json_format: bool = False
) -> logging.Logger:
    """
    设置日志记录器
    
    Args:
        name: 日志记录器名称
        level: 日志级别 (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_file: 日志文件路径 (如为None则不记录到文件)
        max_bytes: 日志文件最大大小 (字节)
        backup_count: 保留的备份文件数量
        json_format: 是否使用JSON格式
        
    Returns:
        logging.Logger: 配置好的日志记录器
    """
    # 创建日志记录器
    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, level.upper()))
    
    # 移除现有的处理器（避免重复）
    logger.handlers.clear()
    
    # 控制台处理器
    console_handler = logging.StreamHandler(sys.stdout)
    if json_format:
        console_formatter = JSONFormatter()
    else:
        console_formatter = ColoredFormatter(
            fmt='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
    console_handler.setFormatter(console_formatter)
    logger.addHandler(console_handler)
    
    # 文件处理器（如果指定了日志文件）
    if log_file:
        # 确保日志目录存在
        log_dir = os.path.dirname(log_file)
        if log_dir:
            os.makedirs(log_dir, exist_ok=True)
        
        # 使用RotatingFileHandler自动轮转日志
        file_handler = logging.handlers.RotatingFileHandler(
            filename=log_file,
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding='utf-8'
        )
        
        if json_format:
            file_formatter = JSONFormatter()
        else:
            file_formatter = logging.Formatter(
                fmt='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
                datefmt='%Y-%m-%d %H:%M:%S'
            )
        
        file_handler.setFormatter(file_formatter)
        logger.addHandler(file_handler)
    
    return logger


def get_logger(name: str = None) -> logging.Logger:
    """
    获取日志记录器（简单接口）
    
    Args:
        name: 日志记录器名称
        
    Returns:
        logging.Logger: 日志记录器
    """
    return logging.getLogger(name or __name__)


class LogContext:
    """日志上下文管理器"""
    
    def __init__(self, logger: logging.Logger, message: str, **kwargs):
        """
        初始化日志上下文
        
        Args:
            logger: 日志记录器
            message: 日志消息
            **kwargs: 额外字段
        """
        self.logger = logger
        self.message = message
        self.extra = kwargs
        self.start_time = None
    
    def __enter__(self):
        """进入上下文"""
        self.start_time = datetime.now()
        self.logger.info(f"开始: {self.message}", extra=self.extra)
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """退出上下文"""
        elapsed = (datetime.now() - self.start_time).total_seconds()
        
        if exc_type is None:
            # 正常完成
            self.logger.info(
                f"完成: {self.message} (耗时: {elapsed:.2f}s)",
                extra={'elapsed_seconds': elapsed, **self.extra}
            )
        else:
            # 发生异常
            self.logger.error(
                f"失败: {self.message} (耗时: {elapsed:.2f}s): {exc_val}",
                extra={'elapsed_seconds': elapsed, 'exception': str(exc_val), **self.extra}
            )
        
        return False  # 不捕获异常，继续向上传播


def log_function_call(logger: Optional[logging.Logger] = None):
    """
    装饰器：记录函数调用
    
    Args:
        logger: 日志记录器（如为None则自动获取）
    """
    def decorator(func):
        def wrapper(*args, **kwargs):
            # 获取日志记录器
            _logger = logger or logging.getLogger(func.__module__)
            
            # 记录函数调用
            func_name = func.__name__
            module_name = func.__module__
            
            with LogContext(_logger, f"调用函数 {module_name}.{func_name}"):
                try:
                    result = func(*args, **kwargs)
                    return result
                except Exception as e:
                    _logger.error(f"函数 {func_name} 调用失败: {e}")
                    raise
        
        return wrapper
    return decorator


def log_performance(logger: Optional[logging.Logger] = None):
    """
    装饰器：记录函数性能
    
    Args:
        logger: 日志记录器（如为None则自动获取）
    """
    def decorator(func):
        def wrapper(*args, **kwargs):
            # 获取日志记录器
            _logger = logger or logging.getLogger(func.__module__)
            
            start_time = datetime.now()
            func_name = func.__name__
            
            try:
                result = func(*args, **kwargs)
                elapsed = (datetime.now() - start_time).total_seconds()
                
                _logger.debug(
                    f"函数 {func_name} 执行耗时: {elapsed:.4f}s",
                    extra={'function': func_name, 'elapsed_seconds': elapsed}
                )
                
                return result
            except Exception as e:
                elapsed = (datetime.now() - start_time).total_seconds()
                _logger.error(
                    f"函数 {func_name} 执行失败，耗时: {elapsed:.4f}s: {e}",
                    extra={'function': func_name, 'elapsed_seconds': elapsed}
                )
                raise
        
        return wrapper
    return decorator


class LogCollector:
    """日志收集器（用于批量处理和导出日志）"""
    
    def __init__(self, capacity: int = 1000):
        """
        初始化日志收集器
        
        Args:
            capacity: 最大容量（条数）
        """
        self.capacity = capacity
        self.logs: list = []
        self.handler = None
    
    def setup_handler(self, logger: logging.Logger, level: int = logging.INFO):
        """设置日志处理器"""
        self.handler = self._create_handler(level)
        logger.addHandler(self.handler)
    
    def _create_handler(self, level: int) -> logging.Handler:
        """创建处理器"""
        class CollectingHandler(logging.Handler):
            def __init__(self, collector):
                super().__init__(level=level)
                self.collector = collector
            
            def emit(self, record):
                try:
                    # 格式化记录
                    msg = self.format(record)
                    log_entry = {
                        'timestamp': datetime.utcnow().isoformat() + 'Z',
                        'level': record.levelname,
                        'message': msg,
                        'module': record.module,
                        'function': record.funcName,
                        'line': record.lineno,
                    }
                    
                    # 添加到收集器
                    self.collector.add_log(log_entry)
                    
                except Exception:
                    self.handleError(record)
        
        return CollectingHandler(self)
    
    def add_log(self, log_entry: Dict[str, Any]):
        """添加日志条目"""
        self.logs.append(log_entry)
        
        # 限制容量
        if len(self.logs) > self.capacity:
            self.logs.pop(0)
    
    def get_logs(self, level: Optional[str] = None) -> list:
        """获取日志"""
        if level:
            return [log for log in self.logs if log['level'] == level.upper()]
        return self.logs.copy()
    
    def clear_logs(self):
        """清空日志"""
        self.logs.clear()
    
    def export_logs(self, filepath: str, format: str = 'json'):
        """导出日志到文件"""
        logs = self.get_logs()
        
        if format.lower() == 'json':
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(logs, f, indent=2, ensure_ascii=False)
        
        elif format.lower() == 'txt':
            with open(filepath, 'w', encoding='utf-8') as f:
                for log in logs:
                    f.write(f"[{log['timestamp']}] [{log['level']}] {log['message']}\n")
        
        else:
            raise ValueError(f"不支持的格式: {format}")
        
        return len(logs)


# 使用示例
if __name__ == "__main__":
    # 测试日志配置
    print("测试日志系统...")
    
    # 创建日志记录器
    logger = setup_logger(
        name="TestLogger",
        level="DEBUG",
        log_file="logs/test.log"
    )
    
    # 测试不同级别的日志
    logger.debug("这是一条调试消息")
    logger.info("这是一条信息消息")
    logger.warning("这是一条警告消息")
    logger.error("这是一条错误消息")
    logger.critical("这是一条严重消息")
    
    # 测试日志上下文
    with LogContext(logger, "测试任务", task_id="123", user="test_user"):
        logger.info("任务执行中...")
        # 模拟一些工作
        import time
        time.sleep(0.1)
    
    # 测试装饰器
    @log_function_call(logger)
    @log_performance(logger)
    def test_function(x, y):
        """测试函数"""
        time.sleep(0.05)
        return x + y
    
    result = test_function(10, 20)
    logger.info(f"测试函数结果: {result}")
    
    # 测试日志收集器
    collector = LogCollector(capacity=100)
    collector.setup_handler(logger)
    
    logger.info("这条消息会被收集器捕获")
    
    logs = collector.get_logs()
    print(f"\n收集到 {len(logs)} 条日志:")
    for log in logs[-3:]:  # 显示最后3条
        print(f"  [{log['level']}] {log['message']}")
    
    print("\n日志测试完成")