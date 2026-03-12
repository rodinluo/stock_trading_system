#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
控制台通知器
将通知信息输出到控制台
"""

import sys
import datetime
from typing import Dict, Any, Optional
from dataclasses import dataclass
from enum import Enum

from .notifier import BaseNotifier, NotificationLevel, Notification


class ConsoleStyle(Enum):
    """控制台样式"""
    DEFAULT = "default"
    COLOR = "color"
    JSON = "json"


@dataclass
class ConsoleConfig:
    """控制台配置"""
    style: ConsoleStyle = ConsoleStyle.COLOR
    show_timestamp: bool = True
    show_level: bool = True
    show_source: bool = True
    width: int = 80
    color_enabled: bool = True


class ConsoleNotifier(BaseNotifier):
    """控制台通知器"""
    
    # 颜色代码
    COLORS = {
        'DEBUG': '\033[0;36m',    # 青色
        'INFO': '\033[0;32m',     # 绿色
        'WARNING': '\033[0;33m',  # 黄色
        'ERROR': '\033[0;31m',    # 红色
        'CRITICAL': '\033[0;35m', # 紫色
        'RESET': '\033[0m'        # 重置
    }
    
    # 级别图标
    LEVEL_ICONS = {
        'DEBUG': '🔍',
        'INFO': 'ℹ️',
        'WARNING': '⚠️',
        'ERROR': '❌',
        'CRITICAL': '🚨'
    }
    
    def __init__(self, config: Dict = None):
        """
        初始化控制台通知器
        
        Args:
            config: 配置字典
        """
        super().__init__(config)
        
        # 解析配置
        self.console_config = self._parse_config(config)
        
        # 通知统计
        self.stats = {
            'total_notifications': 0,
            'by_level': {level.value: 0 for level in NotificationLevel},
            'last_notification_time': None
        }
    
    def _parse_config(self, config: Dict) -> ConsoleConfig:
        """解析配置"""
        if not config:
            return ConsoleConfig()
        
        # 获取样式
        style_str = config.get('style', 'color').lower()
        style_map = {
            'default': ConsoleStyle.DEFAULT,
            'color': ConsoleStyle.COLOR,
            'json': ConsoleStyle.JSON
        }
        style = style_map.get(style_str, ConsoleStyle.COLOR)
        
        return ConsoleConfig(
            style=style,
            show_timestamp=config.get('show_timestamp', True),
            show_level=config.get('show_level', True),
            show_source=config.get('show_source', True),
            width=config.get('width', 80),
            color_enabled=config.get('color_enabled', True)
        )
    
    def send(self, notification: Notification) -> bool:
        """
        发送通知到控制台
        
        Args:
            notification: 通知对象
            
        Returns:
            bool: 是否发送成功
        """
        try:
            # 更新统计
            self.stats['total_notifications'] += 1
            self.stats['by_level'][notification.level.value] += 1
            self.stats['last_notification_time'] = datetime.datetime.now()
            
            # 根据样式格式化输出
            if self.console_config.style == ConsoleStyle.JSON:
                output = self._format_json(notification)
            elif self.console_config.style == ConsoleStyle.COLOR:
                output = self._format_color(notification)
            else:
                output = self._format_default(notification)
            
            # 输出到控制台
            print(output)
            
            # 额外信息
            if notification.details:
                print(self._format_details(notification.details))
            
            return True
            
        except Exception as e:
            self.logger.error(f"控制台通知发送失败: {e}")
            return False
    
    def _format_json(self, notification: Notification) -> str:
        """格式化为JSON"""
        import json
        
        output_data = {
            'timestamp': notification.timestamp.isoformat(),
            'level': notification.level.value,
            'title': notification.title,
            'message': notification.message,
            'source': notification.source
        }
        
        if notification.details:
            output_data['details'] = notification.details
        
        return json.dumps(output_data, ensure_ascii=False, indent=2)
    
    def _format_color(self, notification: Notification) -> str:
        """格式化为彩色文本"""
        lines = []
        
        # 头部装饰
        level_color = self.COLORS.get(notification.level.value.upper(), self.COLORS['INFO'])
        reset_color = self.COLORS['RESET']
        icon = self.LEVEL_ICONS.get(notification.level.value.upper(), '')
        
        # 标题行
        title_line = ""
        if self.console_config.show_timestamp:
            timestamp = notification.timestamp.strftime("%Y-%m-%d %H:%M:%S")
            title_line += f"[{timestamp}] "
        
        if self.console_config.show_level:
            level_str = notification.level.value.upper()
            title_line += f"[{level_color}{level_str}{reset_color}] "
        
        if self.console_config.show_source and notification.source:
            title_line += f"[{notification.source}] "
        
        title_line += f"{icon} {notification.title}"
        lines.append(title_line)
        
        # 分隔线
        if self.console_config.color_enabled:
            separator = f"{level_color}{'─' * self.console_config.width}{reset_color}"
        else:
            separator = "─" * self.console_config.width
        lines.append(separator)
        
        # 消息内容
        message_lines = notification.message.split('\n')
        for msg_line in message_lines:
            if self.console_config.color_enabled:
                lines.append(f"{level_color}{msg_line}{reset_color}")
            else:
                lines.append(msg_line)
        
        return "\n".join(lines)
    
    def _format_default(self, notification: Notification) -> str:
        """格式化为默认文本"""
        lines = []
        
        # 标题行
        title_parts = []
        
        if self.console_config.show_timestamp:
            timestamp = notification.timestamp.strftime("%Y-%m-%d %H:%M:%S")
            title_parts.append(f"[{timestamp}]")
        
        if self.console_config.show_level:
            title_parts.append(f"[{notification.level.value.upper()}]")
        
        if self.console_config.show_source and notification.source:
            title_parts.append(f"[{notification.source}]")
        
        title_parts.append(notification.title)
        lines.append(" ".join(title_parts))
        
        # 分隔线
        lines.append("=" * self.console_config.width)
        
        # 消息内容
        message_lines = notification.message.split('\n')
        lines.extend(message_lines)
        
        return "\n".join(lines)
    
    def _format_details(self, details: Dict[str, Any]) -> str:
        """格式化额外信息"""
        if self.console_config.style == ConsoleStyle.JSON:
            return ""  # JSON模式下已经包含在主体中
        
        lines = []
        
        if self.console_config.style == ConsoleStyle.COLOR:
            detail_color = '\033[0;90m'  # 灰色
            reset_color = '\033[0m'
            lines.append(f"\n{detail_color}详细信息:{reset_color}")
            
            for key, value in details.items():
                if isinstance(value, dict):
                    value_str = "\n    " + "\n    ".join([f"{k}: {v}" for k, v in value.items()])
                elif isinstance(value, list):
                    value_str = "\n    " + "\n    ".join([str(item) for item in value])
                else:
                    value_str = str(value)
                
                lines.append(f"  {detail_color}{key}:{reset_color} {value_str}")
        
        else:
            lines.append("\n详细信息:")
            for key, value in details.items():
                if isinstance(value, dict):
                    value_str = "\n    " + "\n    ".join([f"{k}: {v}" for k, v in value.items()])
                elif isinstance(value, list):
                    value_str = "\n    " + "\n    ".join([str(item) for item in value])
                else:
                    value_str = str(value)
                
                lines.append(f"  {key}: {value_str}")
        
        return "\n".join(lines)
    
    def get_statistics(self) -> Dict[str, Any]:
        """获取统计信息"""
        stats = self.stats.copy()
        
        # 计算频率
        if stats['total_notifications'] > 0:
            for level in NotificationLevel:
                count = stats['by_level'][level.value]
                stats[f'{level.value}_percentage'] = (count / stats['total_notifications']) * 100
        
        # 添加配置信息
        stats['config'] = {
            'style': self.console_config.style.value,
            'show_timestamp': self.console_config.show_timestamp,
            'show_level': self.console_config.show_level,
            'show_source': self.console_config.show_source,
            'width': self.console_config.width
        }
        
        return stats
    
    def clear_screen(self):
        """清空控制台"""
        import os
        
        if sys.platform == 'win32':
            os.system('cls')
        else:
            os.system('clear')
    
    def print_banner(self, title: str = "股票交易系统", version: str = "1.0.0"):
        """打印横幅"""
        banner = f"""
{'=' * 60}
{title.center(60)}
{'Version: ' + version.center(50)}
{'=' * 60}
"""
        print(banner)
    
    def print_table(self, data: list, headers: list = None, title: str = None):
        """打印表格"""
        if not data:
            print("没有数据")
            return
        
        # 确定列宽
        if headers:
            all_rows = [headers] + data
        else:
            all_rows = data
        
        # 计算每列的最大宽度
        col_count = len(all_rows[0])
        col_widths = [0] * col_count
        
        for row in all_rows:
            for i, cell in enumerate(row):
                col_widths[i] = max(col_widths[i], len(str(cell)))
        
        # 添加标题
        if title:
            total_width = sum(col_widths) + (3 * (col_count - 1))
            print(f"\n{title.center(total_width)}")
        
        # 打印表头
        if headers:
            header_row = []
            for i, header in enumerate(headers):
                header_row.append(str(header).ljust(col_widths[i]))
            print(" | ".join(header_row))
            
            # 打印分隔线
            separator = []
            for width in col_widths:
                separator.append("-" * width)
            print("-+-".join(separator))
        
        # 打印数据行
        for row in data:
            row_str = []
            for i, cell in enumerate(row):
                row_str.append(str(cell).ljust(col_widths[i]))
            print(" | ".join(row_str))
    
    def wait_for_enter(self, prompt: str = "按 Enter 键继续..."):
        """等待用户按下回车键"""
        input(prompt)
    
    def print_progress_bar(self, iteration: int, total: int, prefix: str = '', suffix: str = '', length: int = 50):
        """打印进度条"""
        percent = ("{0:.1f}").format(100 * (iteration / float(total)))
        filled_length = int(length * iteration // total)
        bar = '█' * filled_length + '░' * (length - filled_length)
        
        # 使用颜色
        if self.console_config.color_enabled:
            color = self.COLORS['INFO']
            reset = self.COLORS['RESET']
            print(f'\r{prefix} |{color}{bar}{reset}| {percent}% {suffix}', end='', flush=True)
        else:
            print(f'\r{prefix} |{bar}| {percent}% {suffix}', end='', flush=True)
        
        # 完成时换行
        if iteration == total:
            print()


# 使用示例
if __name__ == "__main__":
    # 创建通知器
    notifier = ConsoleNotifier({
        'style': 'color',
        'show_timestamp': True,
        'show_level': True,
        'show_source': True,
        'width': 60
    })
    
    print("控制台通知器测试")
    print("="*60)
    
    # 测试不同级别的通知
    test_notifications = [
        Notification(
            title="系统启动",
            message="股票交易系统已成功启动",
            level=NotificationLevel.INFO,
            source="TradingSystem"
        ),
        Notification(
            title="数据下载",
            message="AAPL股票数据下载完成，共1000行",
            level=NotificationLevel.DEBUG,
            source="DataDownloader",
            details={
                'symbol': 'AAPL',
                'rows': 1000,
                'period': '2024-01-01 to 2024-12-31'
            }
        ),
        Notification(
            title="策略运行",
            message="移动平均策略回测完成，收益率15.3%",
            level=NotificationLevel.INFO,
            source="StrategyRunner",
            details={
                'strategy': 'MovingAverage',
                'return': 0.153,
                'sharpe_ratio': 1.23,
                'max_drawdown': -0.082
            }
        ),
        Notification(
            title="交易执行",
            message="买入AAPL 100股，价格175.50",
            level=NotificationLevel.WARNING,
            source="TradeExecutor"
        ),
        Notification(
            title="数据连接失败",
            message="无法连接到数据源，请检查网络",
            level=NotificationLevel.ERROR,
            source="DataDownloader",
            details={
                'error': 'Connection timeout',
                'attempts': 3,
                'last_success': '2024-01-10 09:30:00'
            }
        ),
        Notification(
            title="系统错误",
            message="内存不足，系统可能不稳定",
            level=NotificationLevel.CRITICAL,
            source="SystemMonitor"
        )
    ]
    
    # 发送测试通知
    for i, notification in enumerate(test_notifications):
        print(f"\n测试通知 {i+1}/{len(test_notifications)}:")
        print("-" * 40)
        notifier.send(notification)
    
    # 测试表格打印
    print("\n" + "="*60)
    print("表格打印测试")
    print("="*60)
    
    portfolio_data = [
        ['AAPL', 100, 175.50, 17560.00, 150.00, 2550.00],
        ['GOOGL', 50, 148.20, 7410.00, 140.00, 410.00],
        ['TSLA', 25, 210.75, 5268.75, 200.00, 1068.75],
        ['MSFT', 75, 352.40, 26430.00, 340.00, 2430.00]
    ]
    
    headers = ['股票', '数量', '现价', '市值', '成本价', '盈亏']
    
    notifier.print_table(portfolio_data, headers, "投资组合概况")
    
    # 测试进度条
    print("\n" + "="*60)
    print("进度条测试")
    print("="*60)
    
    import time
    
    print("数据下载进度:")
    for i in range(101):
        time.sleep(0.05)
        notifier.print_progress_bar(i, 100, prefix='进度:', suffix='完成', length=30)
    
    print("\n" + "="*60)
    
    # 显示统计信息
    stats = notifier.get_statistics()
    print(f"通知统计:")
    print(f"  总通知数: {stats['total_notifications']}")
    print(f"  信息通知: {stats['by_level']['info']} ({stats.get('info_percentage', 0):.1f}%)")
    print(f"  警告通知: {stats['by_level']['warning']} ({stats.get('warning_percentage', 0):.1f}%)")
    print(f"  错误通知: {stats['by_level']['error']} ({stats.get('error_percentage', 0):.1f}%)")
    
    print("\n控制台通知器测试完成!")