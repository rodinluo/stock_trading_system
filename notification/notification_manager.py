#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
通知管理器
统一管理各种通知渠道和消息分发
"""

import json
import time
import threading
from typing import Dict, List, Optional, Union, Any
from datetime import datetime
from dataclasses import dataclass, field
from enum import Enum
import logging

logger = logging.getLogger(__name__)


class NotificationPriority(Enum):
    """通知优先级"""
    LOW = "low"          # 低优先级（日常通知）
    MEDIUM = "medium"    # 中优先级（重要通知）
    HIGH = "high"        # 高优先级（警告）
    CRITICAL = "critical"  # 关键优先级（紧急报警）


class NotificationType(Enum):
    """通知类型"""
    TRADE = "trade"                # 交易通知
    SIGNAL = "signal"              # 信号通知
    RISK = "risk"                  # 风险通知
    PERFORMANCE = "performance"    # 性能通知
    SYSTEM = "system"              # 系统通知
    ERROR = "error"                # 错误通知


@dataclass
class Notification:
    """通知消息"""
    notification_id: str
    type: NotificationType
    priority: NotificationPriority
    title: str
    message: str
    created_at: datetime = field(default_factory=datetime.now)
    sent_at: Optional[datetime] = None
    
    # 元数据
    source: str = "system"          # 来源
    category: str = "general"       # 类别
    tags: List[str] = field(default_factory=list)  # 标签
    metadata: Dict[str, Any] = field(default_factory=dict)  # 额外数据
    
    # 状态
    sent: bool = False              # 是否已发送
    retry_count: int = 0            # 重试次数
    error_message: Optional[str] = None  # 错误信息
    
    def to_dict(self) -> Dict:
        """转换为字典"""
        return {
            'notification_id': self.notification_id,
            'type': self.type.value,
            'priority': self.priority.value,
            'title': self.title,
            'message': self.message,
            'created_at': self.created_at.isoformat(),
            'sent_at': self.sent_at.isoformat() if self.sent_at else None,
            'source': self.source,
            'category': self.category,
            'tags': self.tags,
            'metadata': self.metadata,
            'sent': self.sent,
            'retry_count': self.retry_count,
            'error_message': self.error_message
        }
    
    def mark_sent(self):
        """标记为已发送"""
        self.sent = True
        self.sent_at = datetime.now()
    
    def mark_failed(self, error_message: str):
        """标记为失败"""
        self.sent = False
        self.error_message = error_message
        self.retry_count += 1


class NotificationChannel:
    """通知渠道基类"""
    
    def __init__(self, name: str, config: Dict = None):
        """
        初始化通知渠道
        
        Args:
            name: 渠道名称
            config: 配置字典
        """
        self.name = name
        self.config = config or {}
        self.enabled = self.config.get('enabled', True)
        self.priority_filter = self.config.get('priority_filter', [p.value for p in NotificationPriority])
        
        logger.info(f"通知渠道 '{self.name}' 初始化完成")
    
    def send(self, notification: Notification) -> bool:
        """
        发送通知（子类必须实现）
        
        Args:
            notification: 通知消息
            
        Returns:
            bool: 是否发送成功
        """
        raise NotImplementedError("子类必须实现 send 方法")
    
    def can_send(self, notification: Notification) -> bool:
        """
        检查是否可以发送通知
        
        Args:
            notification: 通知消息
            
        Returns:
            bool: 是否可以发送
        """
        if not self.enabled:
            return False
        
        if notification.priority.value not in self.priority_filter:
            return False
        
        return True


class NotificationManager:
    """通知管理器"""
    
    def __init__(self, config: Dict = None):
        """
        初始化通知管理器
        
        Args:
            config: 配置字典
        """
        self.config = config or {}
        
        # 通知渠道
        self.channels: Dict[str, NotificationChannel] = {}
        
        # 通知队列
        self.notification_queue: List[Notification] = []
        self.sent_notifications: List[Notification] = []
        
        # 配置参数
        self.max_queue_size = self.config.get('max_queue_size', 1000)
        self.max_retries = self.config.get('max_retries', 3)
        self.retry_delay_seconds = self.config.get('retry_delay_seconds', 60)
        
        # 发送线程
        self.send_thread: Optional[threading.Thread] = None
        self.running = False
        
        # 统计信息
        self.stats = {
            'total_notifications': 0,
            'sent_notifications': 0,
            'failed_notifications': 0,
            'queued_notifications': 0,
            'total_retries': 0
        }
        
        logger.info("通知管理器初始化完成")
    
    def register_channel(self, name: str, channel: NotificationChannel):
        """
        注册通知渠道
        
        Args:
            name: 渠道名称
            channel: 通知渠道实例
        """
        self.channels[name] = channel
        logger.info(f"注册通知渠道: {name}")
    
    def create_notification(
        self,
        type: Union[NotificationType, str],
        priority: Union[NotificationPriority, str],
        title: str,
        message: str,
        **kwargs
    ) -> Notification:
        """
        创建通知
        
        Args:
            type: 通知类型
            priority: 优先级
            title: 标题
            message: 消息内容
            **kwargs: 其他参数
            
        Returns:
            Notification: 通知对象
        """
        # 转换字符串为枚举值
        if isinstance(type, str):
            type = NotificationType(type.lower())
        if isinstance(priority, str):
            priority = NotificationPriority(priority.lower())
        
        # 生成通知ID
        import uuid
        notification_id = f"NOTIF_{uuid.uuid4().hex[:8].upper()}"
        
        # 创建通知
        notification = Notification(
            notification_id=notification_id,
            type=type,
            priority=priority,
            title=title,
            message=message,
            **kwargs
        )
        
        self.stats['total_notifications'] += 1
        
        logger.debug(f"创建通知: {notification_id}, 类型: {type.value}, 优先级: {priority.value}")
        
        return notification
    
    def send_notification(
        self,
        type: Union[NotificationType, str],
        priority: Union[NotificationPriority, str],
        title: str,
        message: str,
        immediate: bool = True,
        **kwargs
    ) -> Dict[str, Any]:
        """
        发送通知
        
        Args:
            type: 通知类型
            priority: 优先级
            title: 标题
            message: 消息内容
            immediate: 是否立即发送
            **kwargs: 其他参数
            
        Returns:
            Dict: 发送结果
        """
        notification = self.create_notification(type, priority, title, message, **kwargs)
        
        if immediate:
            # 立即发送
            result = self._send_now(notification)
        else:
            # 加入队列
            result = self._enqueue(notification)
        
        return result
    
    def _send_now(self, notification: Notification) -> Dict[str, Any]:
        """
        立即发送通知
        
        Args:
            notification: 通知消息
            
        Returns:
            Dict: 发送结果
        """
        results = {
            'notification_id': notification.notification_id,
            'sent': False,
            'channels': {},
            'errors': []
        }
        
        sent_count = 0
        error_count = 0
        
        for channel_name, channel in self.channels.items():
            if channel.can_send(notification):
                try:
                    success = channel.send(notification)
                    
                    if success:
                        sent_count += 1
                        results['channels'][channel_name] = 'success'
                        logger.info(f"通过渠道 '{channel_name}' 发送通知成功: {notification.notification_id}")
                    else:
                        error_count += 1
                        results['channels'][channel_name] = 'failed'
                        results['errors'].append(f"渠道 '{channel_name}' 发送失败")
                        logger.warning(f"通过渠道 '{channel_name}' 发送通知失败: {notification.notification_id}")
                        
                except Exception as e:
                    error_count += 1
                    results['channels'][channel_name] = 'error'
                    results['errors'].append(f"渠道 '{channel_name}' 错误: {str(e)}")
                    logger.error(f"通过渠道 '{channel_name}' 发送通知错误: {e}")
            else:
                results['channels'][channel_name] = 'skipped'
                logger.debug(f"跳过渠道 '{channel_name}' (不满足发送条件)")
        
        # 更新通知状态
        if sent_count > 0:
            notification.mark_sent()
            results['sent'] = True
            self.stats['sent_notifications'] += 1
            self.sent_notifications.append(notification)
        else:
            notification.mark_failed("所有渠道发送失败")
            self.stats['failed_notifications'] += 1
        
        # 限制历史记录大小
        max_history = 1000
        if len(self.sent_notifications) > max_history:
            self.sent_notifications = self.sent_notifications[-max_history:]
        
        results['sent_count'] = sent_count
        results['error_count'] = error_count
        
        return results
    
    def _enqueue(self, notification: Notification) -> Dict[str, Any]:
        """
        将通知加入队列
        
        Args:
            notification: 通知消息
            
        Returns:
            Dict: 入队结果
        """
        if len(self.notification_queue) >= self.max_queue_size:
            return {
                'notification_id': notification.notification_id,
                'queued': False,
                'reason': '队列已满',
                'queue_size': len(self.notification_queue),
                'max_queue_size': self.max_queue_size
            }
        
        self.notification_queue.append(notification)
        self.stats['queued_notifications'] += 1
        
        logger.debug(f"通知已加入队列: {notification.notification_id}, 队列大小: {len(self.notification_queue)}")
        
        return {
            'notification_id': notification.notification_id,
            'queued': True,
            'queue_position': len(self.notification_queue),
            'estimated_wait_time': len(self.notification_queue) * 0.5  # 估计等待时间（秒）
        }
    
    def start_sender(self):
        """启动发送线程"""
        if self.running:
            logger.warning("发送线程已在运行")
            return
        
        self.running = True
        self.send_thread = threading.Thread(target=self._sender_loop, daemon=True)
        self.send_thread.start()
        
        logger.info("通知发送线程已启动")
    
    def stop_sender(self, timeout: float = 5.0):
        """停止发送线程"""
        if not self.running:
            return
        
        self.running = False
        
        if self.send_thread:
            self.send_thread.join(timeout=timeout)
            if self.send_thread.is_alive():
                logger.warning("发送线程未能正常停止")
        
        logger.info("通知发送线程已停止")
    
    def _sender_loop(self):
        """发送线程循环"""
        logger.info("发送线程循环开始")
        
        while self.running:
            try:
                self._process_queue()
                time.sleep(1)  # 每秒检查一次队列
                
            except Exception as e:
                logger.error(f"发送线程错误: {e}")
                time.sleep(5)  # 错误后等待5秒
        
        logger.info("发送线程循环结束")
    
    def _process_queue(self):
        """处理队列中的通知"""
        if not self.notification_queue:
            return
        
        # 处理队列中的通知（从队列头部开始）
        notifications_to_process = []
        
        for _ in range(min(10, len(self.notification_queue))):  # 每次最多处理10个
            if self.notification_queue:
                notifications_to_process.append(self.notification_queue.pop(0))
        
        for notification in notifications_to_process:
            # 检查重试次数
            if notification.retry_count >= self.max_retries:
                logger.warning(f"通知 {notification.notification_id} 已达到最大重试次数，丢弃")
                self.stats['failed_notifications'] += 1
                continue
            
            # 发送通知
            result = self._send_now(notification)
            
            # 如果发送失败且未达到重试次数，重新加入队列
            if not result['sent'] and notification.retry_count < self.max_retries:
                # 添加延迟
                notification.metadata['next_retry_at'] = (
                    datetime.now().timestamp() + self.retry_delay_seconds
                )
                
                # 重新加入队列尾部
                self.notification_queue.append(notification)
                self.stats['total_retries'] += 1
                
                logger.debug(f"通知 {notification.notification_id} 将重试 (第{notification.retry_count}次)")
    
    def send_trade_notification(
        self,
        symbol: str,
        action: str,
        quantity: float,
        price: float,
        pnl: float = None,
        pnl_percent: float = None,
        priority: Union[NotificationPriority, str] = NotificationPriority.MEDIUM
    ) -> Dict[str, Any]:
        """
        发送交易通知
        
        Args:
            symbol: 股票代码
            action: 操作 (buy/sell)
            quantity: 数量
            price: 价格
            pnl: 盈亏
            pnl_percent: 盈亏百分比
            priority: 优先级
            
        Returns:
            Dict: 发送结果
        """
        # 构建标题和消息
        action_str = "买入" if action.lower() == 'buy' else "卖出"
        title = f"{action_str} {symbol}"
        
        message = f"{action_str} {symbol} {quantity:.0f}股 @ {price:.2f}"
        
        if pnl is not None:
            pnl_sign = "+" if pnl >= 0 else ""
            message += f"\n盈亏: {pnl_sign}{pnl:.2f}"
        
        if pnl_percent is not None:
            pnl_percent_sign = "+" if pnl_percent >= 0 else ""
            message += f" ({pnl_percent_sign}{pnl_percent:.2f}%)"
        
        # 添加额外信息
        metadata = {
            'symbol': symbol,
            'action': action,
            'quantity': quantity,
            'price': price,
            'pnl': pnl,
            'pnl_percent': pnl_percent,
            'total_value': quantity * price
        }
        
        return self.send_notification(
            type=NotificationType.TRADE,
            priority=priority,
            title=title,
            message=message,
            source="trading_system",
            category="trade_execution",
            tags=[symbol, action],
            metadata=metadata
        )
    
    def send_signal_notification(
        self,
        symbol: str,
        signal_type: str,
        price: float,
        confidence: float = None,
        reason: str = None,
        priority: Union[NotificationPriority, str] = NotificationPriority.MEDIUM
    ) -> Dict[str, Any]:
        """
        发送信号通知
        
        Args:
            symbol: 股票代码
            signal_type: 信号类型 (buy/sell/hold)
            price: 价格
            confidence: 置信度
            reason: 信号原因
            priority: 优先级
            
        Returns:
            Dict: 发送结果
        """
        signal_str = {"buy": "买入", "sell": "卖出", "hold": "持有"}.get(signal_type.lower(), signal_type)
        title = f"{signal_str}信号 - {symbol}"
        
        message = f"{symbol} 出现{signal_str}信号 @ {price:.2f}"
        
        if confidence is not None:
            message += f"\n置信度: {confidence:.1%}"
        
        if reason:
            message += f"\n原因: {reason}"
        
        metadata = {
            'symbol': symbol,
            'signal_type': signal_type,
            'price': price,
            'confidence': confidence,
            'reason': reason
        }
        
        return self.send_notification(
            type=NotificationType.SIGNAL,
            priority=priority,
            title=title,
            message=message,
            source="strategy",
            category="trading_signal",
            tags=[symbol, signal_type],
            metadata=metadata
        )
    
    def send_risk_notification(
        self,
        risk_level: str,
        message: str,
        details: Dict = None,
        priority: Union[NotificationPriority, str] = NotificationPriority.HIGH
    ) -> Dict[str, Any]:
        """
        发送风险通知
        
        Args:
            risk_level: 风险等级
            message: 风险消息
            details: 详细信息
            priority: 优先级
            
        Returns:
            Dict: 发送结果
        """
        title = f"风险警告 - {risk_level}"
        
        full_message = f"风险等级: {risk_level}\n{message}"
        
        if details:
            details_str = "\n".join([f"{k}: {v}" for k, v in details.items()])
            full_message += f"\n\n详细信息:\n{details_str}"
        
        metadata = {
            'risk_level': risk_level,
            'details': details or {}
        }
        
        return self.send_notification(
            type=NotificationType.RISK,
            priority=priority,
            title=title,
            message=full_message,
            source="risk_manager",
            category="risk_alert",
            tags=['risk', risk_level],
            metadata=metadata
        )
    
    def send_performance_notification(
        self,
        period: str,
        metrics: Dict,
        priority: Union[NotificationPriority, str] = NotificationPriority.LOW
    ) -> Dict[str, Any]:
        """
        发送性能通知
        
        Args:
            period: 期间 (daily/weekly/monthly)
            metrics: 性能指标
            priority: 优先级
            
        Returns:
            Dict: 发送结果
        """
        period_str = {"daily": "日", "weekly": "周", "monthly": "月"}.get(period.lower(), period)
        title = f"{period_str}度性能报告"
        
        # 构建消息
        message_lines = [f"{period_str}度性能摘要:"]
        
        for key, value in metrics.items():
            if isinstance(value, float):
                if 'return' in key or 'ratio' in key or 'rate' in key:
                    message_lines.append(f"{key}: {value:+.2%}")
                else:
                    message_lines.append(f"{key}: {value:,.2f}")
            else:
                message_lines.append(f"{key}: {value}")
        
        message = "\n".join(message_lines)
        
        metadata = {
            'period': period,
            'metrics': metrics
        }
        
        return self.send_notification(
            type=NotificationType.PERFORMANCE,
            priority=priority,
            title=title,
            message=message,
            source="portfolio_manager",
            category="performance_report",
            tags=['performance', period],
            metadata=metadata
        )
    
    def get_statistics(self) -> Dict:
        """获取统计信息"""
        stats = self.stats.copy()
        
        # 计算成功率
        if stats['total_notifications'] > 0:
            stats['success_rate'] = stats['sent_notifications'] / stats['total_notifications']
            stats['failure_rate'] = stats['failed_notifications'] / stats['total_notifications']
            stats['queue_rate'] = stats['queued_notifications'] / stats['total_notifications']
        else:
            stats['success_rate'] = 0.0
            stats['failure_rate'] = 0.0
            stats['queue_rate'] = 0.0
        
        # 添加当前状态
        stats['queue_size'] = len(self.notification_queue)
        stats['sent_history_size'] = len(self.sent_notifications)
        stats['channels_count'] = len(self.channels)
        stats['enabled_channels'] = sum(1 for c in self.channels.values() if c.enabled)
        stats['sender_running'] = self.running
        
        return stats
    
    def clear_queue(self):
        """清空队列"""
        count = len(self.notification_queue)
        self.notification_queue.clear()
        logger.info(f"已清空通知队列，移除了 {count} 个待发送通知")
    
    def get_recent_notifications(self, limit: int = 20, sent_only: bool = True) -> List[Notification]:
        """获取最近的通知"""
        if sent_only:
            source = self.sent_notifications
        else:
            source = self.sent_notifications + self.notification_queue
        
        # 按创建时间排序（最新的在前）
        sorted_notifications = sorted(source, key=lambda n: n.created_at, reverse=True)
        
        return sorted_notifications[:limit]


# 模拟通知渠道（用于测试）
class MockChannel(NotificationChannel):
    """模拟通知渠道"""
    
    def __init__(self, name: str, config: Dict = None):
        super().__init__(name, config)
        self.sent_count = 0
        self.failed_count = 0
    
    def send(self, notification: Notification) -> bool:
        """模拟发送通知"""
        if not self.can_send(notification):
            return False
        
        try:
            # 模拟发送延迟
            import time
            time.sleep(0.1)
            
            # 模拟随机失败（10%的概率）
            import random
            if random.random() < 0.1:
                raise Exception("模拟发送失败")
            
            self.sent_count += 1
            logger.debug(f"模拟渠道 '{self.name}' 发送成功: {notification.notification_id}")
            return True
            
        except Exception as e:
            self.failed_count += 1
            logger.debug(f"模拟渠道 '{self.name}' 发送失败: {e}")
            return False


# 使用示例
if __name__ == "__main__":
    import logging
    
    # 配置日志
    logging.basicConfig(level=logging.INFO)
    
    print("="*50)
    print("通知管理器测试")
    print("="*50)
    
    # 创建通知管理器
    manager = NotificationManager({
        'max_queue_size': 100,
        'max_retries': 2,
        'retry_delay_seconds': 2
    })
    
    # 注册模拟渠道
    mock_email = MockChannel("email", {'enabled': True, 'priority_filter': ['low', 'medium', 'high', 'critical']})
    mock_slack = MockChannel("slack", {'enabled': True, 'priority_filter': ['medium', 'high', 'critical']})
    mock_telegram = MockChannel("telegram", {'enabled': True, 'priority_filter': ['high', 'critical']})
    
    manager.register_channel("email", mock_email)
    manager.register_channel("slack", mock_slack)
    manager.register_channel("telegram", mock_telegram)
    
    # 启动发送线程
    manager.start_sender()
    
    print(f"\n注册了 {len(manager.channels)} 个通知渠道")
    
    # 发送各种类型的通知
    print("\n发送测试通知...")
    
    # 交易通知
    trade_result = manager.send_trade_notification(
        symbol="AAPL",
        action="buy",
        quantity=100,
        price=175.50,
        pnl=150.0,
        pnl_percent=0.85
    )
    print(f"交易通知: {'成功' if trade_result['sent'] else '失败'}")
    
    # 信号通知
    signal_result = manager.send_signal_notification(
        symbol="GOOGL",
        signal_type="buy",
        price=150.25,
        confidence=0.75,
        reason="RSI超卖，出现金叉信号"
    )
    print(f"信号通知: {'成功' if signal_result['sent'] else '失败'}")
    
    # 风险通知
    risk_result = manager.send_risk_notification(
        risk_level="HIGH",
        message="持仓集中度过高，建议分散投资",
        details={
            'current_concentration': '35%',
            'recommended_max': '25%',
            'affected_symbols': 'AAPL, GOOGL'
        }
    )
    print(f"风险通知: {'成功' if risk_result['sent'] else '失败'}")
    
    # 性能通知
    performance_result = manager.send_performance_notification(
        period="daily",
        metrics={
            'total_return': 0.015,
            'sharpe_ratio': 1.25,
            'max_drawdown': -0.028,
            'win_rate': 0.65,
            'total_trades': 8
        }
    )
    print(f"性能通知: {'成功' if performance_result['sent'] else '失败'}")
    
    # 批量发送队列通知
    print("\n批量发送队列通知...")
    for i in range(5):
        result = manager.send_notification(
            type="system",
            priority="low",
            title=f"系统通知 #{i+1}",
            message=f"这是第 {i+1} 个系统测试通知",
            immediate=False  # 加入队列
        )
        if result.get('queued'):
            print(f"通知 #{i+1} 已加入队列，位置: {result['queue_position']}")
    
    # 等待队列处理
    print("\n等待队列处理...")
    import time
    time.sleep(3)
    
    # 获取统计信息
    stats = manager.get_statistics()
    print("\n通知统计:")
    for key, value in stats.items():
        if isinstance(value, float):
            print(f"  {key:25}: {value:.4f}")
        else:
            print(f"  {key:25}: {value}")
    
    # 获取最近通知
    recent_notifications = manager.get_recent_notifications(limit=5)
    print(f"\n最近 {len(recent_notifications)} 条通知:")
    for notification in recent_notifications:
        status = "已发送" if notification.sent else "待发送"
        print(f"  {notification.notification_id}: [{notification.type.value}] {notification.title} ({status})")
    
    # 停止发送线程
    manager.stop_sender()
    
    print("\n渠道统计:")
    for channel_name, channel in manager.channels.items():
        if isinstance(channel, MockChannel):
            print(f"  {channel_name:10}: 发送 {channel.sent_count} 条，失败 {channel.failed_count} 条")
    
    print("\n测试完成")