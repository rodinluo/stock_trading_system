#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
订单管理器
负责订单的创建、管理、状态跟踪和执行
"""

import uuid
import json
import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Union, Any
from datetime import datetime, timedelta
from dataclasses import dataclass, field, asdict
from enum import Enum
import logging

logger = logging.getLogger(__name__)


class OrderStatus(Enum):
    """订单状态"""
    PENDING = "pending"      # 等待中
    SUBMITTED = "submitted"  # 已提交
    PARTIAL_FILLED = "partial_filled"  # 部分成交
    FILLED = "filled"        # 全部成交
    CANCELLED = "cancelled"  # 已取消
    REJECTED = "rejected"    # 已拒绝
    EXPIRED = "expired"      # 已过期


class OrderType(Enum):
    """订单类型"""
    MARKET = "market"        # 市价单
    LIMIT = "limit"          # 限价单
    STOP = "stop"            # 止损单
    STOP_LIMIT = "stop_limit"  # 止损限价单
    TRAILING_STOP = "trailing_stop"  # 跟踪止损单


class OrderSide(Enum):
    """订单方向"""
    BUY = "buy"              # 买入
    SELL = "sell"            # 卖出


@dataclass
class Order:
    """订单类"""
    order_id: str
    symbol: str
    side: OrderSide
    order_type: OrderType
    quantity: float
    status: OrderStatus = OrderStatus.PENDING
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    
    # 价格相关字段
    limit_price: Optional[float] = None      # 限价单价格
    stop_price: Optional[float] = None       # 止损价格
    trailing_stop_percent: Optional[float] = None  # 跟踪止损百分比
    
    # 执行相关字段
    filled_quantity: float = 0.0             # 已成交数量
    avg_fill_price: Optional[float] = None   # 平均成交价格
    commission: float = 0.0                  # 手续费
    
    # 时间和条件
    time_in_force: str = "DAY"               # 有效时间 (DAY, GTC, IOC, FOK)
    expiry_date: Optional[datetime] = None   # 过期时间
    
    # 元数据
    strategy_id: Optional[str] = None        # 生成订单的策略ID
    parent_order_id: Optional[str] = None    # 父订单ID（用于关联订单）
    tags: Dict[str, Any] = field(default_factory=dict)  # 标签
    metadata: Dict[str, Any] = field(default_factory=dict)  # 元数据
    
    def __post_init__(self):
        # 验证订单数据
        if self.quantity <= 0:
            raise ValueError(f"订单数量必须大于0，当前为: {self.quantity}")
        
        if self.order_type == OrderType.LIMIT and self.limit_price is None:
            raise ValueError("限价单必须指定限价")
        
        if self.order_type == OrderType.STOP and self.stop_price is None:
            raise ValueError("止损单必须指定止损价")
        
        if self.order_type == OrderType.STOP_LIMIT and (self.stop_price is None or self.limit_price is None):
            raise ValueError("止损限价单必须指定止损价和限价")
        
        if self.order_type == OrderType.TRAILING_STOP and self.trailing_stop_percent is None:
            raise ValueError("跟踪止损单必须指定跟踪百分比")
    
    @property
    def remaining_quantity(self) -> float:
        """剩余数量"""
        return self.quantity - self.filled_quantity
    
    @property
    def is_completed(self) -> bool:
        """是否已完成（成交或取消/拒绝）"""
        return self.status in [OrderStatus.FILLED, OrderStatus.CANCELLED, OrderStatus.REJECTED, OrderStatus.EXPIRED]
    
    @property
    def is_active(self) -> bool:
        """是否活跃（未完成）"""
        return not self.is_completed
    
    @property
    def total_cost(self) -> Optional[float]:
        """总成本（仅适用于买入订单）"""
        if self.side == OrderSide.BUY and self.avg_fill_price is not None:
            return self.filled_quantity * self.avg_fill_price + self.commission
        return None
    
    @property
    def total_proceeds(self) -> Optional[float]:
        """总收入（仅适用于卖出订单）"""
        if self.side == OrderSide.SELL and self.avg_fill_price is not None:
            return self.filled_quantity * self.avg_fill_price - self.commission
        return None
    
    def to_dict(self) -> Dict:
        """转换为字典"""
        data = asdict(self)
        # 转换枚举值为字符串
        data['side'] = self.side.value
        data['order_type'] = self.order_type.value
        data['status'] = self.status.value
        # 转换日期为字符串
        data['created_at'] = self.created_at.isoformat()
        data['updated_at'] = self.updated_at.isoformat()
        if self.expiry_date:
            data['expiry_date'] = self.expiry_date.isoformat()
        return data
    
    @classmethod
    def from_dict(cls, data: Dict) -> 'Order':
        """从字典创建订单"""
        # 转换字符串回枚举值
        if 'side' in data:
            data['side'] = OrderSide(data['side'])
        if 'order_type' in data:
            data['order_type'] = OrderType(data['order_type'])
        if 'status' in data:
            data['status'] = OrderStatus(data['status'])
        # 转换字符串回日期
        if 'created_at' in data and isinstance(data['created_at'], str):
            data['created_at'] = datetime.fromisoformat(data['created_at'])
        if 'updated_at' in data and isinstance(data['updated_at'], str):
            data['updated_at'] = datetime.fromisoformat(data['updated_at'])
        if 'expiry_date' in data and isinstance(data['expiry_date'], str):
            data['expiry_date'] = datetime.fromisoformat(data['expiry_date'])
        
        return cls(**data)
    
    def update_status(self, new_status: OrderStatus, **kwargs):
        """更新订单状态"""
        self.status = new_status
        self.updated_at = datetime.now()
        
        # 更新其他字段
        for key, value in kwargs.items():
            if hasattr(self, key):
                setattr(self, key, value)
        
        logger.info(f"订单 {self.order_id} 状态更新为 {new_status.value}")
    
    def fill(self, fill_quantity: float, fill_price: float, commission: float = 0.0):
        """填充订单（部分或全部成交）"""
        if fill_quantity <= 0:
            raise ValueError(f"填充数量必须大于0，当前为: {fill_quantity}")
        
        if fill_quantity > self.remaining_quantity:
            raise ValueError(f"填充数量 {fill_quantity} 大于剩余数量 {self.remaining_quantity}")
        
        # 更新成交信息
        total_filled = self.filled_quantity + fill_quantity
        if self.avg_fill_price is None:
            self.avg_fill_price = fill_price
        else:
            # 计算加权平均价格
            self.avg_fill_price = (
                self.filled_quantity * self.avg_fill_price + fill_quantity * fill_price
            ) / total_filled
        
        self.filled_quantity = total_filled
        self.commission += commission
        
        # 更新状态
        if abs(self.remaining_quantity) < 1e-6:  # 浮点数精度处理
            self.update_status(OrderStatus.FILLED)
        else:
            self.update_status(OrderStatus.PARTIAL_FILLED)
        
        logger.info(f"订单 {self.order_id} 成交 {fill_quantity} 股 @ {fill_price:.2f}")


class OrderManager:
    """订单管理器"""
    
    def __init__(self, config: Dict = None):
        """
        初始化订单管理器
        
        Args:
            config: 配置字典
        """
        self.config = config or {}
        self.orders: Dict[str, Order] = {}  # 订单字典，key为order_id
        self.order_history: List[Order] = []  # 历史订单
        
        # 性能统计
        self.stats = {
            'total_orders': 0,
            'filled_orders': 0,
            'cancelled_orders': 0,
            'rejected_orders': 0,
            'total_commission': 0.0,
            'total_volume': 0.0
        }
        
        logger.info("订单管理器初始化完成")
    
    def create_order(
        self,
        symbol: str,
        side: Union[OrderSide, str],
        order_type: Union[OrderType, str],
        quantity: float,
        **kwargs
    ) -> Order:
        """
        创建新订单
        
        Args:
            symbol: 股票代码
            side: 订单方向 ('buy' 或 'sell')
            order_type: 订单类型 ('market', 'limit', 'stop', 'stop_limit', 'trailing_stop')
            quantity: 订单数量
            **kwargs: 其他订单参数
            
        Returns:
            Order: 创建的订单对象
        """
        try:
            # 转换字符串为枚举值
            if isinstance(side, str):
                side = OrderSide(side.lower())
            if isinstance(order_type, str):
                order_type = OrderType(order_type.lower())
            
            # 生成订单ID
            order_id = f"ORD_{uuid.uuid4().hex[:8].upper()}"
            
            # 创建订单对象
            order = Order(
                order_id=order_id,
                symbol=symbol,
                side=side,
                order_type=order_type,
                quantity=quantity,
                **kwargs
            )
            
            # 保存订单
            self.orders[order_id] = order
            self.stats['total_orders'] += 1
            
            logger.info(f"创建订单: {order_id}, {symbol}, {side.value}, {order_type.value}, 数量: {quantity}")
            
            return order
            
        except Exception as e:
            logger.error(f"创建订单失败: {e}")
            raise
    
    def get_order(self, order_id: str) -> Optional[Order]:
        """获取订单"""
        return self.orders.get(order_id)
    
    def get_orders_by_symbol(self, symbol: str, active_only: bool = True) -> List[Order]:
        """获取指定股票的所有订单"""
        orders = [order for order in self.orders.values() if order.symbol == symbol]
        
        if active_only:
            orders = [order for order in orders if order.is_active]
        
        return sorted(orders, key=lambda o: o.created_at, reverse=True)
    
    def get_orders_by_status(self, status: Union[OrderStatus, str]) -> List[Order]:
        """获取指定状态的所有订单"""
        if isinstance(status, str):
            status = OrderStatus(status.lower())
        
        return [order for order in self.orders.values() if order.status == status]
    
    def get_active_orders(self) -> List[Order]:
        """获取所有活跃订单"""
        return [order for order in self.orders.values() if order.is_active]
    
    def update_order(
        self,
        order_id: str,
        status: Optional[Union[OrderStatus, str]] = None,
        **kwargs
    ) -> bool:
        """
        更新订单
        
        Args:
            order_id: 订单ID
            status: 新状态
            **kwargs: 其他更新字段
            
        Returns:
            bool: 是否成功
        """
        order = self.get_order(order_id)
        if not order:
            logger.warning(f"订单不存在: {order_id}")
            return False
        
        try:
            if status:
                if isinstance(status, str):
                    status = OrderStatus(status.lower())
                order.update_status(status, **kwargs)
            elif kwargs:
                order.update_status(order.status, **kwargs)
            
            # 如果订单已完成，移动到历史记录
            if order.is_completed:
                self._move_to_history(order_id)
            
            return True
            
        except Exception as e:
            logger.error(f"更新订单失败 {order_id}: {e}")
            return False
    
    def fill_order(
        self,
        order_id: str,
        fill_quantity: float,
        fill_price: float,
        commission: float = 0.0
    ) -> bool:
        """
        填充订单（成交）
        
        Args:
            order_id: 订单ID
            fill_quantity: 成交数量
            fill_price: 成交价格
            commission: 手续费
            
        Returns:
            bool: 是否成功
        """
        order = self.get_order(order_id)
        if not order:
            logger.warning(f"订单不存在: {order_id}")
            return False
        
        try:
            order.fill(fill_quantity, fill_price, commission)
            
            # 更新统计信息
            self.stats['total_commission'] += commission
            self.stats['total_volume'] += fill_quantity * fill_price
            
            # 如果订单已完成，移动到历史记录
            if order.is_completed:
                self._move_to_history(order_id)
                self.stats['filled_orders'] += 1
            
            return True
            
        except Exception as e:
            logger.error(f"填充订单失败 {order_id}: {e}")
            return False
    
    def cancel_order(self, order_id: str, reason: str = "手动取消") -> bool:
        """
        取消订单
        
        Args:
            order_id: 订单ID
            reason: 取消原因
            
        Returns:
            bool: 是否成功
        """
        order = self.get_order(order_id)
        if not order:
            logger.warning(f"订单不存在: {order_id}")
            return False
        
        if order.is_completed:
            logger.warning(f"订单 {order_id} 已完成，无法取消")
            return False
        
        try:
            order.update_status(OrderStatus.CANCELLED, metadata={'cancellation_reason': reason})
            self._move_to_history(order_id)
            self.stats['cancelled_orders'] += 1
            
            logger.info(f"订单 {order_id} 已取消，原因: {reason}")
            return True
            
        except Exception as e:
            logger.error(f"取消订单失败 {order_id}: {e}")
            return False
    
    def reject_order(self, order_id: str, reason: str) -> bool:
        """
        拒绝订单
        
        Args:
            order_id: 订单ID
            reason: 拒绝原因
            
        Returns:
            bool: 是否成功
        """
        order = self.get_order(order_id)
        if not order:
            logger.warning(f"订单不存在: {order_id}")
            return False
        
        if order.is_completed:
            logger.warning(f"订单 {order_id} 已完成，无法拒绝")
            return False
        
        try:
            order.update_status(OrderStatus.REJECTED, metadata={'rejection_reason': reason})
            self._move_to_history(order_id)
            self.stats['rejected_orders'] += 1
            
            logger.info(f"订单 {order_id} 已拒绝，原因: {reason}")
            return True
            
        except Exception as e:
            logger.error(f"拒绝订单失败 {order_id}: {e}")
            return False
    
    def _move_to_history(self, order_id: str):
        """将订单移动到历史记录"""
        order = self.orders.pop(order_id, None)
        if order:
            self.order_history.append(order)
    
    def cleanup_expired_orders(self):
        """清理过期订单"""
        current_time = datetime.now()
        expired_orders = []
        
        for order_id, order in list(self.orders.items()):
            if order.expiry_date and order.expiry_date < current_time:
                order.update_status(OrderStatus.EXPIRED)
                self._move_to_history(order_id)
                expired_orders.append(order_id)
        
        if expired_orders:
            logger.info(f"清理了 {len(expired_orders)} 个过期订单: {expired_orders}")
    
    def get_order_statistics(self) -> Dict:
        """获取订单统计信息"""
        stats = self.stats.copy()
        
        # 计算成功率
        if stats['total_orders'] > 0:
            stats['fill_rate'] = stats['filled_orders'] / stats['total_orders']
            stats['cancellation_rate'] = stats['cancelled_orders'] / stats['total_orders']
            stats['rejection_rate'] = stats['rejected_orders'] / stats['total_orders']
        else:
            stats['fill_rate'] = 0.0
            stats['cancellation_rate'] = 0.0
            stats['rejection_rate'] = 0.0
        
        # 添加当前状态统计
        stats['active_orders'] = len(self.get_active_orders())
        stats['total_history_orders'] = len(self.order_history)
        
        return stats
    
    def save_orders(self, filepath: str):
        """保存订单到文件"""
        try:
            orders_data = {
                'active_orders': [order.to_dict() for order in self.orders.values()],
                'history_orders': [order.to_dict() for order in self.order_history],
                'stats': self.stats,
                'saved_at': datetime.now().isoformat()
            }
            
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(orders_data, f, indent=2, ensure_ascii=False, default=str)
            
            logger.info(f"订单已保存到: {filepath}")
            
        except Exception as e:
            logger.error(f"保存订单失败: {e}")
    
    def load_orders(self, filepath: str):
        """从文件加载订单"""
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                orders_data = json.load(f)
            
            # 清空当前订单
            self.orders.clear()
            self.order_history.clear()
            
            # 加载活跃订单
            for order_dict in orders_data.get('active_orders', []):
                order = Order.from_dict(order_dict)
                self.orders[order.order_id] = order
            
            # 加载历史订单
            for order_dict in orders_data.get('history_orders', []):
                order = Order.from_dict(order_dict)
                self.order_history.append(order)
            
            # 加载统计信息
            self.stats = orders_data.get('stats', self.stats)
            
            logger.info(f"从 {filepath} 加载了 {len(self.orders)} 个活跃订单和 {len(self.order_history)} 个历史订单")
            
        except Exception as e:
            logger.error(f"加载订单失败: {e}")
    
    def generate_report(self) -> Dict:
        """生成订单报告"""
        report = {
            'summary': self.get_order_statistics(),
            'active_orders': [
                {
                    'order_id': order.order_id,
                    'symbol': order.symbol,
                    'side': order.side.value,
                    'type': order.order_type.value,
                    'quantity': order.quantity,
                    'filled': order.filled_quantity,
                    'remaining': order.remaining_quantity,
                    'status': order.status.value,
                    'created_at': order.created_at.isoformat(),
                    'updated_at': order.updated_at.isoformat()
                }
                for order in self.get_active_orders()
            ],
            'recent_history': [
                {
                    'order_id': order.order_id,
                    'symbol': order.symbol,
                    'side': order.side.value,
                    'type': order.order_type.value,
                    'quantity': order.quantity,
                    'filled': order.filled_quantity,
                    'avg_price': order.avg_fill_price,
                    'commission': order.commission,
                    'status': order.status.value,
                    'created_at': order.created_at.isoformat(),
                    'completed_at': order.updated_at.isoformat()
                }
                for order in self.order_history[-20:]  # 最近20条历史记录
            ]
        }
        
        return report


# 使用示例
if __name__ == "__main__":
    import logging
    
    # 配置日志
    logging.basicConfig(level=logging.INFO)
    
    # 创建订单管理器
    order_manager = OrderManager()
    
    print("="*50)
    print("订单管理器测试")
    print("="*50)
    
    # 创建一些测试订单
    orders = []
    
    # 市价买入单
    market_buy = order_manager.create_order(
        symbol="AAPL",
        side="buy",
        order_type="market",
        quantity=100,
        strategy_id="MA_Strategy_001"
    )
    orders.append(market_buy)
    
    # 限价卖出单
    limit_sell = order_manager.create_order(
        symbol="GOOGL",
        side="sell",
        order_type="limit",
        quantity=50,
        limit_price=150.0,
        time_in_force="GTC",
        expiry_date=datetime.now() + timedelta(days=30)
    )
    orders.append(limit_sell)
    
    # 止损单
    stop_buy = order_manager.create_order(
        symbol="TSLA",
        side="buy",
        order_type="stop",
        quantity=25,
        stop_price=200.0,
        time_in_force="DAY"
    )
    orders.append(stop_buy)
    
    # 跟踪止损单
    trailing_sell = order_manager.create_order(
        symbol="MSFT",
        side="sell",
        order_type="trailing_stop",
        quantity=75,
        trailing_stop_percent=5.0,
        time_in_force="GTC"
    )
    orders.append(trailing_sell)
    
    print(f"\n创建了 {len(orders)} 个订单:")
    for order in orders:
        print(f"  {order.order_id}: {order.symbol.value} {order.order_type.value} {order.side.value} {order.quantity}股")
    
    # 获取活跃订单
    active_orders = order_manager.get_active_orders()
    print(f"\n活跃订单数量: {len(active_orders)}")
    
    # 模拟成交一个订单
    print("\n模拟订单成交...")
    if orders:
        success = order_manager.fill_order(orders[0].order_id, 50, 175.50, 8.78)
        if success:
            print(f"订单 {orders[0].order_id} 部分成交: 50股 @ 175.50")
        
        success = order_manager.fill_order(orders[0].order_id, 50, 176.00, 8.80)
        if success:
            print(f"订单 {orders[0].order_id} 完全成交")
    
    # 取消一个订单
    print("\n模拟订单取消...")
    if len(orders) > 1:
        success = order_manager.cancel_order(orders[1].order_id, "价格变化太大")
        if success:
            print(f"订单 {orders[1].order_id} 已取消")
    
    # 获取统计信息
    stats = order_manager.get_order_statistics()
    print("\n订单统计:")
    for key, value in stats.items():
        if isinstance(value, float):
            print(f"  {key:20}: {value:.4f}")
        else:
            print(f"  {key:20}: {value}")
    
    # 生成报告
    report = order_manager.generate_report()
    print(f"\n活跃订单报告 ({len(report['active_orders'])} 个):")
    for order in report['active_orders']:
        print(f"  {order['order_id']}: {order['symbol']} {order['side']} {order['type']} "
              f"{order['filled']}/{order['quantity']} {order['status']}")
    
    # 测试保存和加载
    print("\n测试订单保存和加载...")
    order_manager.save_orders("test_orders.json")
    
    # 创建新的管理器并加载
    new_manager = OrderManager()
    new_manager.load_orders("test_orders.json")
    
    new_stats = new_manager.get_order_statistics()
    print(f"加载后活跃订单: {new_stats['active_orders']}")
    print(f"加载后历史订单: {new_stats['total_history_orders']}")
    
    # 清理
    import os
    if os.path.exists("test_orders.json"):
        os.remove("test_orders.json")
        print("测试文件已清理")