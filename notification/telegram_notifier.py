#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Telegram通知器
通过Telegram Bot发送通知
"""

import asyncio
import aiohttp
from typing import Dict, Any, Optional, List
from dataclasses import dataclass
from datetime import datetime
import json
import logging

from .notifier import BaseNotifier, NotificationLevel, Notification


@dataclass
class TelegramConfig:
    """Telegram配置"""
    bot_token: str
    chat_id: str
    api_url: str = "https://api.telegram.org"
    parse_mode: str = "HTML"  # 或 "Markdown", "MarkdownV2"
    disable_notification: bool = False
    disable_web_page_preview: bool = True
    timeout: int = 10
    retry_count: int = 3
    retry_delay: int = 5


class TelegramNotifier(BaseNotifier):
    """Telegram通知器"""
    
    def __init__(self, config: Dict = None):
        """
        初始化Telegram通知器
        
        Args:
            config: 配置字典，必须包含 bot_token 和 chat_id
        """
        super().__init__(config)
        
        # 解析配置
        self.config = self._parse_config(config)
        
        # 验证必要配置
        if not self.config.bot_token or not self.config.chat_id:
            raise ValueError("Telegram通知器需要bot_token和chat_id配置")
        
        # 初始化会话
        self.session: Optional[aiohttp.ClientSession] = None
        
        # 通知统计
        self.stats = {
            'total_notifications': 0,
            'successful_notifications': 0,
            'failed_notifications': 0,
            'by_level': {level.value: 0 for level in NotificationLevel},
            'last_success_time': None,
            'last_failure_time': None
        }
        
        # 待发送队列（用于批量发送）
        self.queue: List[Notification] = []
        self.queue_limit = 100
        
        self.logger.info(f"Telegram通知器初始化完成，Chat ID: {self.config.chat_id}")
    
    def _parse_config(self, config: Dict) -> TelegramConfig:
        """解析配置"""
        if not config:
            raise ValueError("Telegram通知器需要配置")
        
        return TelegramConfig(
            bot_token=config.get('bot_token', ''),
            chat_id=config.get('chat_id', ''),
            api_url=config.get('api_url', 'https://api.telegram.org'),
            parse_mode=config.get('parse_mode', 'HTML'),
            disable_notification=config.get('disable_notification', False),
            disable_web_page_preview=config.get('disable_web_page_preview', True),
            timeout=config.get('timeout', 10),
            retry_count=config.get('retry_count', 3),
            retry_delay=config.get('retry_delay', 5)
        )
    
    async def _init_session(self):
        """初始化HTTP会话"""
        if self.session is None or self.session.closed:
            timeout = aiohttp.ClientTimeout(total=self.config.timeout)
            self.session = aiohttp.ClientSession(timeout=timeout)
    
    async def _close_session(self):
        """关闭HTTP会话"""
        if self.session and not self.session.closed:
            await self.session.close()
    
    def send(self, notification: Notification) -> bool:
        """
        发送通知到Telegram（同步接口）
        
        Args:
            notification: 通知对象
            
        Returns:
            bool: 是否发送成功
        """
        # 在事件循环中运行异步函数
        try:
            loop = asyncio.get_event_loop()
        except RuntimeError:
            # 如果没有事件循环，创建新的
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
        
        return loop.run_until_complete(self.send_async(notification))
    
    async def send_async(self, notification: Notification) -> bool:
        """
        异步发送通知到Telegram
        
        Args:
            notification: 通知对象
            
        Returns:
            bool: 是否发送成功
        """
        # 更新统计
        self.stats['total_notifications'] += 1
        self.stats['by_level'][notification.level.value] += 1
        
        try:
            # 格式化消息
            message = self._format_message(notification)
            
            # 发送消息
            success = await self._send_message(message)
            
            if success:
                self.stats['successful_notifications'] += 1
                self.stats['last_success_time'] = datetime.now()
                self.logger.debug(f"Telegram通知发送成功: {notification.title}")
            else:
                self.stats['failed_notifications'] += 1
                self.stats['last_failure_time'] = datetime.now()
                self.logger.warning(f"Telegram通知发送失败: {notification.title}")
            
            return success
            
        except Exception as e:
            self.stats['failed_notifications'] += 1
            self.stats['last_failure_time'] = datetime.now()
            self.logger.error(f"Telegram通知发送异常: {e}")
            return False
    
    def _format_message(self, notification: Notification) -> str:
        """格式化Telegram消息"""
        # 选择图标
        icons = {
            NotificationLevel.DEBUG: "🔍",
            NotificationLevel.INFO: "ℹ️",
            NotificationLevel.WARNING: "⚠️",
            NotificationLevel.ERROR: "❌",
            NotificationLevel.CRITICAL: "🚨"
        }
        icon = icons.get(notification.level, "📢")
        
        # 格式化标题
        title = f"<b>{icon} {notification.title}</b>"
        
        # 格式化元数据
        metadata_lines = []
        
        if notification.source:
            metadata_lines.append(f"<b>来源:</b> {notification.source}")
        
        metadata_lines.append(f"<b>时间:</b> {notification.timestamp.strftime('%Y-%m-%d %H:%M:%S')}")
        metadata_lines.append(f"<b>级别:</b> {notification.level.value.upper()}")
        
        metadata = "\n".join(metadata_lines)
        
        # 格式化消息内容
        message_lines = notification.message.split('\n')
        formatted_message = "\n".join(message_lines)
        
        # 组合完整消息
        if self.config.parse_mode == "HTML":
            full_message = f"{title}\n{metadata}\n\n{formatted_message}"
        else:
            # Markdown格式
            full_message = f"*{icon} {notification.title}*\n\n{metadata}\n\n{formatted_message}"
        
        # 添加详细信息
        if notification.details:
            details_str = self._format_details(notification.details)
            full_message += f"\n\n<b>详细信息:</b>\n{details_str}"
        
        return full_message
    
    def _format_details(self, details: Dict[str, Any]) -> str:
        """格式化详细信息"""
        if not details:
            return ""
        
        lines = []
        
        if self.config.parse_mode == "HTML":
            for key, value in details.items():
                if isinstance(value, (dict, list)):
                    value_str = json.dumps(value, ensure_ascii=False, indent=2)
                    lines.append(f"<b>{key}:</b>\n<pre>{value_str}</pre>")
                else:
                    lines.append(f"<b>{key}:</b> {value}")
        else:
            for key, value in details.items():
                if isinstance(value, (dict, list)):
                    value_str = json.dumps(value, ensure_ascii=False)
                    lines.append(f"*{key}:* `{value_str}`")
                else:
                    lines.append(f"*{key}:* {value}")
        
        return "\n".join(lines)
    
    async def _send_message(self, text: str, retry_count: int = None) -> bool:
        """发送消息到Telegram"""
        if retry_count is None:
            retry_count = self.config.retry_count
        
        await self._init_session()
        
        url = f"{self.config.api_url}/bot{self.config.bot_token}/sendMessage"
        
        payload = {
            'chat_id': self.config.chat_id,
            'text': text,
            'parse_mode': self.config.parse_mode,
            'disable_notification': self.config.disable_notification,
            'disable_web_page_preview': self.config.disable_web_page_preview
        }
        
        for attempt in range(retry_count):
            try:
                async with self.session.post(url, json=payload) as response:
                    if response.status == 200:
                        response_data = await response.json()
                        
                        if response_data.get('ok'):
                            return True
                        else:
                            error = response_data.get('description', '未知错误')
                            self.logger.warning(f"Telegram API返回错误: {error}")
                            
                            # 如果是某些特定错误，不再重试
                            error_code = response_data.get('error_code')
                            if error_code in [400, 403, 404]:
                                return False
                    else:
                        self.logger.warning(f"HTTP错误: {response.status}")
                
            except asyncio.TimeoutError:
                self.logger.warning(f"请求超时 (尝试 {attempt + 1}/{retry_count})")
            except aiohttp.ClientError as e:
                self.logger.warning(f"网络错误 (尝试 {attempt + 1}/{retry_count}): {e}")
            except Exception as e:
                self.logger.warning(f"未知错误 (尝试 {attempt + 1}/{retry_count}): {e}")
            
            # 重试前等待
            if attempt < retry_count - 1:
                await asyncio.sleep(self.config.retry_delay)
        
        return False
    
    def enqueue(self, notification: Notification):
        """
        将通知加入队列
        
        Args:
            notification: 通知对象
        """
        self.queue.append(notification)
        
        # 如果队列超过限制，移除旧的通知
        if len(self.queue) > self.queue_limit:
            self.queue.pop(0)
    
    async def flush_queue(self, batch_size: int = 10):
        """
        批量发送队列中的通知
        
        Args:
            batch_size: 每批次发送的数量
        """
        if not self.queue:
            return
        
        self.logger.info(f"开始批量发送 {len(self.queue)} 个通知")
        
        # 分批发送
        for i in range(0, len(self.queue), batch_size):
            batch = self.queue[i:i + batch_size]
            
            # 组合批次消息
            combined_message = self._combine_batch_messages(batch)
            
            # 发送批次消息
            success = await self._send_message(combined_message)
            
            if success:
                self.logger.debug(f"批次 {i//batch_size + 1} 发送成功")
            else:
                self.logger.warning(f"批次 {i//batch_size + 1} 发送失败")
            
            # 批次间延迟，避免速率限制
            await asyncio.sleep(1)
        
        # 清空队列
        sent_count = len(self.queue)
        self.queue.clear()
        
        self.logger.info(f"批量发送完成，共发送 {sent_count} 个通知")
    
    def _combine_batch_messages(self, notifications: List[Notification]) -> str:
        """组合批次消息"""
        if not notifications:
            return ""
        
        if len(notifications) == 1:
            return self._format_message(notifications[0])
        
        # 多个通知组合
        title = f"<b>📨 批量通知 ({len(notifications)} 条)</b>"
        lines = [title, ""]
        
        for i, notification in enumerate(notifications, 1):
            icon = "🔍" if notification.level == NotificationLevel.DEBUG else \
                   "ℹ️" if notification.level == NotificationLevel.INFO else \
                   "⚠️" if notification.level == NotificationLevel.WARNING else \
                   "❌" if notification.level == NotificationLevel.ERROR else "🚨"
            
            time_str = notification.timestamp.strftime("%H:%M:%S")
            line = f"{i}. {icon} <b>{notification.title}</b> ({time_str})"
            
            # 如果是错误或严重级别，添加更多信息
            if notification.level in [NotificationLevel.ERROR, NotificationLevel.CRITICAL]:
                # 截取消息开头
                preview = notification.message.split('\n')[0]
                if len(preview) > 50:
                    preview = preview[:47] + "..."
                line += f": {preview}"
            
            lines.append(line)
        
        return "\n".join(lines)
    
    async def test_connection(self) -> bool:
        """
        测试Telegram连接
        
        Returns:
            bool: 连接是否成功
        """
        await self._init_session()
        
        url = f"{self.config.api_url}/bot{self.config.bot_token}/getMe"
        
        try:
            async with self.session.get(url) as response:
                if response.status == 200:
                    data = await response.json()
                    if data.get('ok'):
                        user_info = data.get('result', {})
                        self.logger.info(f"Telegram连接测试成功: @{user_info.get('username')}")
                        return True
                    else:
                        self.logger.error(f"Telegram API错误: {data.get('description')}")
                        return False
                else:
                    self.logger.error(f"HTTP错误: {response.status}")
                    return False
        except Exception as e:
            self.logger.error(f"连接测试失败: {e}")
            return False
    
    async def get_chat_info(self) -> Optional[Dict]:
        """获取聊天信息"""
        await self._init_session()
        
        url = f"{self.config.api_url}/bot{self.config.bot_token}/getChat"
        
        payload = {
            'chat_id': self.config.chat_id
        }
        
        try:
            async with self.session.post(url, json=payload) as response:
                if response.status == 200:
                    data = await response.json()
                    if data.get('ok'):
                        return data.get('result')
                    else:
                        self.logger.warning(f"获取聊天信息失败: {data.get('description')}")
                        return None
                else:
                    return None
        except Exception as e:
            self.logger.error(f"获取聊天信息异常: {e}")
            return None
    
    def get_statistics(self) -> Dict[str, Any]:
        """获取统计信息"""
        stats = self.stats.copy()
        
        # 计算成功率
        if stats['total_notifications'] > 0:
            stats['success_rate'] = (stats['successful_notifications'] / stats['total_notifications']) * 100
            stats['failure_rate'] = (stats['failed_notifications'] / stats['total_notifications']) * 100
        
        # 添加队列信息
        stats['queue_size'] = len(self.queue)
        stats['queue_limit'] = self.queue_limit
        
        # 添加配置信息（隐藏敏感信息）
        config_summary = {
            'api_url': self.config.api_url,
            'parse_mode': self.config.parse_mode,
            'chat_id': self.config.chat_id[:4] + "..." if self.config.chat_id else None,
            'timeout': self.config.timeout,
            'retry_count': self.config.retry_count
        }
        stats['config'] = config_summary
        
        return stats
    
    def __del__(self):
        """析构函数，确保会话关闭"""
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                # 如果事件循环正在运行，安排异步关闭
                loop.create_task(self._close_session())
            else:
                # 否则同步关闭
                loop.run_until_complete(self._close_session())
        except:
            pass


# 使用示例
if __name__ == "__main__":
    import asyncio
    
    async def main():
        print("Telegram通知器测试")
        print("="*60)
        
        # 从环境变量或配置文件读取token（这里使用示例值）
        # 实际使用时应该从配置文件读取
        test_config = {
            'bot_token': 'YOUR_BOT_TOKEN_HERE',  # 需要替换为实际的Bot Token
            'chat_id': 'YOUR_CHAT_ID_HERE',      # 需要替换为实际的Chat ID
            'parse_mode': 'HTML',
            'timeout': 10,
            'retry_count': 3
        }
        
        # 检查是否有有效的配置
        if test_config['bot_token'] == 'YOUR_BOT_TOKEN_HERE':
            print("请先配置Telegram Bot Token和Chat ID")
            print("1. 通过 @BotFather 创建Bot获取Token")
            print("2. 获取Chat ID（可以是个人ID或群组ID）")
            print("3. 更新配置文件中的 bot_token 和 chat_id")
            return
        
        try:
            # 创建通知器
            notifier = TelegramNotifier(test_config)
            
            # 测试连接
            print("测试Telegram连接...")
            connected = await notifier.test_connection()
            
            if not connected:
                print("连接测试失败，请检查配置")
                return
            
            print("连接测试成功!")
            
            # 测试不同级别的通知
            test_notifications = [
                Notification(
                    title="系统启动测试",
                    message="Telegram通知器测试成功！\n系统已准备好接收通知。",
                    level=NotificationLevel.INFO,
                    source="TestSystem"
                ),
                Notification(
                    title="数据更新",
                    message="股票数据已更新\nAAPL: +1.5%\nGOOGL: -0.8%\nTSLA: +3.2%",
                    level=NotificationLevel.INFO,
                    source="DataUpdater",
                    details={
                        'updated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                        'stocks_count': 3,
                        'time_taken': '2.3s'
                    }
                ),
                Notification(
                    title="策略信号",
                    message="移动平均策略生成买入信号\n股票: AAPL\n价格: $175.50\n置信度: 78%",
                    level=NotificationLevel.WARNING,
                    source="StrategyEngine"
                ),
                Notification(
                    title="交易执行",
                    message="成功执行交易\n买入 AAPL 100股 @ $175.50\n总金额: $17,550.00",
                    level=NotificationLevel.INFO,
                    source="TradeExecutor",
                    details={
                        'order_id': 'ORD-20240115-001',
                        'commission': '$17.55',
                        'status': 'filled'
                    }
                ),
                Notification(
                    title="错误报告",
                    message="数据下载失败\n无法连接到Yahoo Finance API\n请检查网络连接",
                    level=NotificationLevel.ERROR,
                    source="DataDownloader",
                    details={
                        'error': 'Connection timeout',
                        'symbol': 'AAPL',
                        'attempt': 3,
                        'last_success': '2024-01-14 16:30:00'
                    }
                )
            ]
            
            # 发送测试通知
            print(f"\n发送 {len(test_notifications)} 个测试通知...")
            
            for i, notification in enumerate(test_notifications):
                print(f"发送通知 {i+1}/{len(test_notifications)}: {notification.title}")
                
                success = await notifier.send_async(notification)
                
                if success:
                    print(f"  ✓ 发送成功")
                else:
                    print(f"  ✗ 发送失败")
                
                # 通知间延迟，避免速率限制
                await asyncio.sleep(1)
            
            # 显示统计信息
            print("\n" + "="*60)
            print("通知统计:")
            
            stats = notifier.get_statistics()
            print(f"  总通知数: {stats['total_notifications']}")
            print(f"  成功: {stats['successful_notifications']}")
            print(f"  失败: {stats['failed_notifications']}")
            
            if stats['total_notifications'] > 0:
                print(f"  成功率: {stats.get('success_rate', 0):.1f}%")
                print(f"  失败率: {stats.get('failure_rate', 0):.1f}%")
            
            print(f"  队列大小: {stats['queue_size']}")
            
            # 测试队列功能
            print("\n" + "="*60)
            print("测试队列功能...")
            
            # 添加多个通知到队列
            for i in range(5):
                queue_notification = Notification(
                    title=f"队列测试通知 {i+1}",
                    message=f"这是队列测试的第 {i+1} 个通知",
                    level=NotificationLevel.INFO,
                    source="QueueTest"
                )
                notifier.enqueue(queue_notification)
            
            print(f"已添加 {len(notifier.queue)} 个通知到队列")
            
            # 批量发送队列
            print("批量发送队列中的通知...")
            await notifier.flush_queue(batch_size=3)
            
            print("\n测试完成!")
            
        except Exception as e:
            print(f"测试过程中发生错误: {e}")
        
        finally:
            # 清理
            if 'notifier' in locals():
                await notifier._close_session()
    
    # 运行测试
    asyncio.run(main())