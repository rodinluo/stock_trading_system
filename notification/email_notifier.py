#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
邮件通知器
通过电子邮件发送通知
"""

import smtplib
import ssl
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Dict, List, Optional
import logging

from .notification_manager import NotificationChannel, Notification

logger = logging.getLogger(__name__)


class EmailNotifier(NotificationChannel):
    """邮件通知器"""
    
    def __init__(self, config: Dict = None):
        """
        初始化邮件通知器
        
        Args:
            config: 配置字典，包含SMTP服务器信息和邮件设置
        """
        default_config = {
            'enabled': True,
            'priority_filter': ['medium', 'high', 'critical'],
            
            # SMTP配置
            'smtp_server': 'smtp.gmail.com',
            'smtp_port': 587,
            'use_tls': True,
            'use_ssl': False,
            
            # 认证信息
            'username': '',
            'password': '',
            
            # 邮件设置
            'from_address': '',
            'to_addresses': [],  # 收件人列表
            'cc_addresses': [],  # 抄送列表
            'bcc_addresses': [],  # 密送列表
            
            # 邮件模板
            'subject_prefix': '[交易系统] ',
            'html_template': '''
            <!DOCTYPE html>
            <html>
            <head>
                <meta charset="utf-8">
                <style>
                    body {{ font-family: Arial, sans-serif; line-height: 1.6; color: #333; }}
                    .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
                    .header {{ background-color: {color}; color: white; padding: 10px 20px; border-radius: 5px 5px 0 0; }}
                    .content {{ background-color: #f9f9f9; padding: 20px; border-radius: 0 0 5px 5px; }}
                    .priority {{ display: inline-block; padding: 2px 8px; border-radius: 3px; font-size: 0.8em; font-weight: bold; }}
                    .details {{ background-color: #fff; border-left: 4px solid #ddd; padding: 10px 15px; margin: 10px 0; }}
                    .footer {{ margin-top: 20px; font-size: 0.9em; color: #777; text-align: center; }}
                </style>
            </head>
            <body>
                <div class="container">
                    <div class="header">
                        <h2>{title}</h2>
                        <span class="priority" style="background-color: {priority_color};">{priority}</span>
                    </div>
                    <div class="content">
                        <p>{message}</p>
                        {details}
                    </div>
                    <div class="footer">
                        <p>此邮件由交易系统自动发送，请勿回复。</p>
                        <p>发送时间: {timestamp}</p>
                    </div>
                </div>
            </body>
            </html>
            '''
        }
        
        # 合并配置
        if config:
            default_config.update(config)
        
        super().__init__('email', default_config)
        
        # 验证配置
        self._validate_config()
        
        # 优先级颜色映射
        self.priority_colors = {
            'low': '#6c757d',      # 灰色
            'medium': '#17a2b8',   # 青色
            'high': '#ffc107',     # 黄色
            'critical': '#dc3545'  # 红色
        }
        
        # 标题颜色映射
        self.title_colors = {
            'low': '#6c757d',      # 灰色
            'medium': '#28a745',   # 绿色
            'high': '#fd7e14',     # 橙色
            'critical': '#dc3545'  # 红色
        }
        
        logger.info("邮件通知器初始化完成")
    
    def _validate_config(self):
        """验证配置"""
        required_fields = ['smtp_server', 'from_address', 'to_addresses']
        
        for field in required_fields:
            if not self.config.get(field):
                logger.warning(f"邮件配置缺少必要字段: {field}")
                self.enabled = False
        
        if not self.config.get('username') or not self.config.get('password'):
            logger.warning("邮件配置缺少认证信息，将尝试无认证发送")
    
    def send(self, notification: Notification) -> bool:
        """
        发送邮件通知
        
        Args:
            notification: 通知消息
            
        Returns:
            bool: 是否发送成功
        """
        if not self.can_send(notification):
            return False
        
        try:
            # 构建邮件
            msg = self._build_email(notification)
            
            # 发送邮件
            success = self._send_email(msg)
            
            if success:
                logger.info(f"邮件发送成功: {notification.notification_id}")
            else:
                logger.warning(f"邮件发送失败: {notification.notification_id}")
            
            return success
            
        except Exception as e:
            logger.error(f"发送邮件失败 {notification.notification_id}: {e}")
            return False
    
    def _build_email(self, notification: Notification) -> MIMEMultipart:
        """构建邮件"""
        # 创建邮件对象
        msg = MIMEMultipart('alternative')
        
        # 设置邮件头
        subject = f"{self.config.get('subject_prefix', '')}{notification.title}"
        msg['Subject'] = subject
        msg['From'] = self.config['from_address']
        msg['To'] = ', '.join(self.config['to_addresses'])
        
        if self.config.get('cc_addresses'):
            msg['Cc'] = ', '.join(self.config['cc_addresses'])
        
        # 构建纯文本内容
        text_content = self._build_text_content(notification)
        
        # 构建HTML内容
        html_content = self._build_html_content(notification)
        
        # 添加内容到邮件
        msg.attach(MIMEText(text_content, 'plain', 'utf-8'))
        msg.attach(MIMEText(html_content, 'html', 'utf-8'))
        
        return msg
    
    def _build_text_content(self, notification: Notification) -> str:
        """构建纯文本内容"""
        lines = [
            f"标题: {notification.title}",
            f"类型: {notification.type.value}",
            f"优先级: {notification.priority.value}",
            f"时间: {notification.created_at.strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            f"消息内容:",
            notification.message,
            ""
        ]
        
        # 添加元数据
        if notification.metadata:
            lines.append("详细信息:")
            for key, value in notification.metadata.items():
                if isinstance(value, (str, int, float, bool)):
                    lines.append(f"  {key}: {value}")
        
        lines.append("")
        lines.append("---")
        lines.append("此邮件由交易系统自动发送，请勿回复。")
        
        return "\n".join(lines)
    
    def _build_html_content(self, notification: Notification) -> str:
        """构建HTML内容"""
        priority = notification.priority.value
        priority_color = self.priority_colors.get(priority, '#6c757d')
        title_color = self.title_colors.get(priority, '#6c757d')
        
        # 构建详细信息HTML
        details_html = ""
        if notification.metadata:
            details_lines = []
            for key, value in notification.metadata.items():
                if isinstance(value, (str, int, float, bool)):
                    details_lines.append(f"<tr><td style='padding: 5px; border-bottom: 1px solid #eee;'><strong>{key}:</strong></td><td style='padding: 5px; border-bottom: 1px solid #eee;'>{value}</td></tr>")
            
            if details_lines:
                details_html = f"""
                <div class="details">
                    <h3>详细信息</h3>
                    <table style="width: 100%; border-collapse: collapse;">
                        {''.join(details_lines)}
                    </table>
                </div>
                """
        
        # 获取HTML模板
        template = self.config.get('html_template', '')
        
        # 替换模板变量
        html_content = template.format(
            color=title_color,
            priority_color=priority_color,
            title=notification.title,
            priority=priority.upper(),
            message=notification.message.replace('\n', '<br>'),
            details=details_html,
            timestamp=notification.created_at.strftime('%Y-%m-%d %H:%M:%S'),
            notification_id=notification.notification_id,
            type=notification.type.value
        )
        
        return html_content
    
    def _send_email(self, msg: MIMEMultipart) -> bool:
        """发送邮件"""
        try:
            # 确定收件人
            to_addresses = self.config['to_addresses'].copy()
            if self.config.get('cc_addresses'):
                to_addresses.extend(self.config['cc_addresses'])
            if self.config.get('bcc_addresses'):
                to_addresses.extend(self.config['bcc_addresses'])
            
            # 连接SMTP服务器
            use_ssl = self.config.get('use_ssl', False)
            use_tls = self.config.get('use_tls', True)
            
            if use_ssl:
                # 使用SSL
                context = ssl.create_default_context()
                server = smtplib.SMTP_SSL(
                    self.config['smtp_server'],
                    self.config.get('smtp_port', 465),
                    context=context
                )
            else:
                # 不使用SSL
                server = smtplib.SMTP(
                    self.config['smtp_server'],
                    self.config.get('smtp_port', 587)
                )
                
                # 启用TLS
                if use_tls:
                    server.starttls()
            
            # 登录（如果有认证信息）
            username = self.config.get('username')
            password = self.config.get('password')
            
            if username and password:
                server.login(username, password)
            
            # 发送邮件
            server.send_message(msg)
            
            # 断开连接
            server.quit()
            
            return True
            
        except Exception as e:
            logger.error(f"发送邮件失败: {e}")
            return False
    
    def test_connection(self) -> Dict[str, Any]:
        """
        测试SMTP连接
        
        Returns:
            Dict: 测试结果
        """
        result = {
            'success': False,
            'server': self.config.get('smtp_server'),
            'port': self.config.get('smtp_port'),
            'errors': []
        }
        
        try:
            # 尝试连接SMTP服务器
            use_ssl = self.config.get('use_ssl', False)
            
            if use_ssl:
                context = ssl.create_default_context()
                server = smtplib.SMTP_SSL(
                    self.config['smtp_server'],
                    self.config.get('smtp_port', 465),
                    context=context,
                    timeout=10
                )
            else:
                server = smtplib.SMTP(
                    self.config['smtp_server'],
                    self.config.get('smtp_port', 587),
                    timeout=10
                )
            
            # 尝试EHLO
            server.ehlo()
            
            # 尝试TLS（如果启用）
            if self.config.get('use_tls', True) and not use_ssl:
                server.starttls()
                server.ehlo()
            
            # 尝试登录（如果有认证信息）
            username = self.config.get('username')
            password = self.config.get('password')
            
            if username and password:
                server.login(username, password)
            
            # 断开连接
            server.quit()
            
            result['success'] = True
            result['message'] = "SMTP连接测试成功"
            
            logger.info("SMTP连接测试成功")
            
        except smtplib.SMTPAuthenticationError as e:
            result['errors'].append(f"认证失败: {e}")
            logger.error(f"SMTP认证失败: {e}")
        except smtplib.SMTPConnectError as e:
            result['errors'].append(f"连接失败: {e}")
            logger.error(f"SMTP连接失败: {e}")
        except smtplib.SMTPException as e:
            result['errors'].append(f"SMTP错误: {e}")
            logger.error(f"SMTP错误: {e}")
        except Exception as e:
            result['errors'].append(f"未知错误: {e}")
            logger.error(f"SMTP测试未知错误: {e}")
        
        return result


# 使用示例
if __name__ == "__main__":
    import logging
    
    # 配置日志
    logging.basicConfig(level=logging.INFO)
    
    print("="*50)
    print("邮件通知器测试")
    print("="*50)
    
    # 创建邮件通知器配置
    # 注意：实际使用时需要填写真实的SMTP信息
    email_config = {
        'enabled': True,
        'priority_filter': ['medium', 'high', 'critical'],
        
        # SMTP配置（示例，需要替换为真实信息）
        'smtp_server': 'smtp.gmail.com',
        'smtp_port': 587,
        'use_tls': True,
        'use_ssl': False,
        
        # 认证信息（示例，需要替换为真实信息）
        'username': 'your_email@gmail.com',
        'password': 'your_password',
        
        # 邮件设置
        'from_address': 'trading_system@example.com',
        'to_addresses': ['recipient1@example.com', 'recipient2@example.com'],
        'cc_addresses': ['manager@example.com'],
        
        # 邮件模板
        'subject_prefix': '[交易系统] '
    }
    
    # 创建邮件通知器
    try:
        email_notifier = EmailNotifier(email_config)
        
        # 测试连接（实际使用时需要取消注释并填写真实信息）
        # print("\n测试SMTP连接...")
        # test_result = email_notifier.test_connection()
        # print(f"连接测试: {'成功' if test_result['success'] else '失败'}")
        # if test_result['errors']:
        #     for error in test_result['errors']:
        #         print(f"  错误: {error}")
        
        # 创建测试通知
        from notification_manager import Notification, NotificationType, NotificationPriority
        
        test_notification = Notification(
            notification_id="TEST_001",
            type=NotificationType.TRADE,
            priority=NotificationPriority.MEDIUM,
            title="测试交易通知",
            message="买入 AAPL 100股 @ 175.50\n盈亏: +150.00 (0.85%)",
            source="test",
            metadata={
                'symbol': 'AAPL',
                'action': 'buy',
                'quantity': 100,
                'price': 175.50,
                'pnl': 150.00,
                'pnl_percent': 0.85,
                'total_value': 17550.00
            }
        )
        
        # 测试发送（实际使用时需要取消注释）
        # print("\n测试发送邮件...")
        # success = email_notifier.send(test_notification)
        # print(f"邮件发送: {'成功' if success else '失败'}")
        
        # 演示构建邮件内容
        print("\n演示邮件内容构建...")
        
        # 构建纯文本内容
        text_content = email_notifier._build_text_content(test_notification)
        print("纯文本内容预览 (前10行):")
        for i, line in enumerate(text_content.split('\n')[:10]):
            print(f"  {line}")
        
        # 构建HTML内容
        html_content = email_notifier._build_html_content(test_notification)
        print("\nHTML内容预览 (前500字符):")
        print(f"  {html_content[:500]}...")
        
        print("\n邮件通知器测试完成")
        print("注意: 实际发送需要填写真实的SMTP配置信息")
        
    except Exception as e:
        print(f"邮件通知器测试失败: {e}")