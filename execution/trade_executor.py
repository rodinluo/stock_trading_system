#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
交易执行器
负责实际执行交易订单，与交易所或模拟环境交互
"""

import uuid
import time
import random
import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple, Union, Any
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from enum import Enum
import logging

from .order_manager import Order, OrderStatus, OrderType, OrderSide

logger = logging.getLogger(__name__)


class ExecutionMode(Enum):
    """执行模式"""
    SIMULATION = "simulation"      # 模拟执行
    PAPER_TRADING = "paper"        # 模拟交易（使用真实市场数据）
    LIVE_TRADING = "live"          # 实盘交易


class ExecutionStatus(Enum):
    """执行状态"""
    PENDING = "pending"            # 等待执行
    EXECUTING = "executing"        # 执行中
    PARTIAL_FILLED = "partial_filled"  # 部分成交
    FILLED = "filled"              # 全部成交
    CANCELLED = "cancelled"        # 已取消
    REJECTED = "rejected"          # 已拒绝
    FAILED = "failed"              # 执行失败


@dataclass
class ExecutionResult:
    """执行结果"""
    execution_id: str
    order_id: str
    symbol: str
    side: OrderSide
    status: ExecutionStatus
    executed_at: datetime = field(default_factory=datetime.now)
    
    # 成交详情
    filled_quantity: float = 0.0
    avg_price: Optional[float] = None
    commission: float = 0.0
    slippage: float = 0.0  # 滑点
    
    # 错误信息
    error_message: Optional[str] = None
    error_code: Optional[str] = None
    
    # 元数据
    execution_mode: ExecutionMode = ExecutionMode.SIMULATION
    market_data_timestamp: Optional[datetime] = None
    latency_ms: Optional[float] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class MarketData:
    """市场数据"""
    symbol: str
    timestamp: datetime
    bid_price: float          # 买一价
    ask_price: float          # 卖一价
    last_price: float         # 最新成交价
    bid_size: float           # 买一量
    ask_size: float           # 卖一量
    volume: float             # 成交量
    high: Optional[float] = None      # 当日最高
    low: Optional[float] = None       # 当日最低
    open: Optional[float] = None      # 当日开盘
    prev_close: Optional[float] = None  # 前收盘


class TradeExecutor:
    """交易执行器"""
    
    def __init__(
        self,
        mode: Union[ExecutionMode, str] = ExecutionMode.SIMULATION,
        config: Dict = None
    ):
        """
        初始化交易执行器
        
        Args:
            mode: 执行模式 ('simulation', 'paper', 'live')
            config: 配置字典
        """
        if isinstance(mode, str):
            mode = ExecutionMode(mode.lower())
        
        self.mode = mode
        self.config = config or {}
        
        # 执行参数
        self.default_commission_rate = self.config.get('commission_rate', 0.001)  # 默认0.1%
        self.default_slippage_rate = self.config.get('slippage_rate', 0.001)      # 默认0.1%
        self.max_slippage = self.config.get('max_slippage', 0.01)                 # 最大滑点1%
        self.execution_delay_ms = self.config.get('execution_delay_ms', 100)      # 执行延迟
        
        # 市场模拟参数
        self.spread_percent = self.config.get('spread_percent', 0.002)            # 买卖价差0.2%
        self.volatility_factor = self.config.get('volatility_factor', 0.02)       # 波动因子2%
        
        # 状态跟踪
        self.execution_history: List[ExecutionResult] = []
        self.market_data_cache: Dict[str, MarketData] = {}
        
        # 性能统计
        self.stats = {
            'total_executions': 0,
            'successful_executions': 0,
            'failed_executions': 0,
            'total_commission': 0.0,
            'total_slippage': 0.0,
            'total_volume': 0.0,
            'avg_execution_time_ms': 0.0
        }
        
        logger.info(f"交易执行器初始化完成，模式: {self.mode.value}")
    
    def execute_order(self, order: Order, market_data: Optional[MarketData] = None) -> ExecutionResult:
        """
        执行订单
        
        Args:
            order: 订单对象
            market_data: 市场数据（可选）
            
        Returns:
            ExecutionResult: 执行结果
        """
        execution_id = f"EXEC_{uuid.uuid4().hex[:8].upper()}"
        start_time = time.time()
        
        logger.info(f"开始执行订单: {order.order_id}, 类型: {order.order_type.value}, 方向: {order.side.value}")
        
        try:
            # 验证订单
            if not self._validate_order(order):
                return self._create_failed_result(
                    execution_id, order, "订单验证失败", "VALIDATION_ERROR"
                )
            
            # 获取市场数据
            if market_data is None:
                market_data = self._get_market_data(order.symbol)
                if market_data is None:
                    return self._create_failed_result(
                        execution_id, order, "无法获取市场数据", "MARKET_DATA_UNAVAILABLE"
                    )
            
            # 根据订单类型执行
            if order.order_type == OrderType.MARKET:
                result = self._execute_market_order(order, market_data)
            elif order.order_type == OrderType.LIMIT:
                result = self._execute_limit_order(order, market_data)
            elif order.order_type == OrderType.STOP:
                result = self._execute_stop_order(order, market_data)
            elif order.order_type == OrderType.STOP_LIMIT:
                result = self._execute_stop_limit_order(order, market_data)
            elif order.order_type == OrderType.TRAILING_STOP:
                result = self._execute_trailing_stop_order(order, market_data)
            else:
                return self._create_failed_result(
                    execution_id, order, f"不支持的订单类型: {order.order_type}", "UNSUPPORTED_ORDER_TYPE"
                )
            
            # 设置执行ID和模式
            result.execution_id = execution_id
            result.execution_mode = self.mode
            
            # 计算执行延迟
            execution_time_ms = (time.time() - start_time) * 1000
            result.latency_ms = execution_time_ms
            
            # 记录执行历史
            self.execution_history.append(result)
            
            # 更新统计信息
            self._update_stats(result, execution_time_ms)
            
            logger.info(f"订单执行完成: {order.order_id}, 状态: {result.status.value}, "
                       f"成交: {result.filled_quantity}/{order.quantity}")
            
            return result
            
        except Exception as e:
            logger.error(f"执行订单失败 {order.order_id}: {e}")
            return self._create_failed_result(
                execution_id, order, str(e), "EXECUTION_ERROR"
            )
    
    def _validate_order(self, order: Order) -> bool:
        """验证订单"""
        if order.is_completed:
            logger.warning(f"订单 {order.order_id} 已完成，无法执行")
            return False
        
        if order.quantity <= 0:
            logger.warning(f"订单 {order.order_id} 数量无效: {order.quantity}")
            return False
        
        # 检查限价单价格
        if order.order_type == OrderType.LIMIT and order.limit_price is None:
            logger.warning(f"限价单 {order.order_id} 未指定限价")
            return False
        
        # 检查止损单价格
        if order.order_type == OrderType.STOP and order.stop_price is None:
            logger.warning(f"止损单 {order.order_id} 未指定止损价")
            return False
        
        # 检查止损限价单价格
        if order.order_type == OrderType.STOP_LIMIT and (order.stop_price is None or order.limit_price is None):
            logger.warning(f"止损限价单 {order.order_id} 未指定止损价或限价")
            return False
        
        # 检查跟踪止损单
        if order.order_type == OrderType.TRAILING_STOP and order.trailing_stop_percent is None:
            logger.warning(f"跟踪止损单 {order.order_id} 未指定跟踪百分比")
            return False
        
        return True
    
    def _get_market_data(self, symbol: str) -> Optional[MarketData]:
        """获取市场数据（模拟）"""
        # 检查缓存
        if symbol in self.market_data_cache:
            cached_data = self.market_data_cache[symbol]
            # 检查缓存是否过期（5秒）
            if (datetime.now() - cached_data.timestamp).total_seconds() < 5:
                return cached_data
        
        try:
            # 模拟市场数据
            base_price = 100.0  # 基础价格
            
            # 添加一些随机性
            if symbol == "AAPL":
                base_price = 175.0 + random.uniform(-5, 5)
            elif symbol == "GOOGL":
                base_price = 150.0 + random.uniform(-3, 3)
            elif symbol == "TSLA":
                base_price = 200.0 + random.uniform(-10, 10)
            elif symbol == "MSFT":
                base_price = 350.0 + random.uniform(-8, 8)
            else:
                # 随机股票
                base_price = 50.0 + random.uniform(0, 200)
            
            # 计算买卖价差
            spread = base_price * self.spread_percent
            bid_price = base_price - spread / 2
            ask_price = base_price + spread / 2
            
            # 添加波动
            volatility = base_price * self.volatility_factor * random.uniform(-1, 1)
            last_price = base_price + volatility
            
            # 确保价格合理
            last_price = max(0.01, last_price)
            bid_price = max(0.01, bid_price)
            ask_price = max(0.01, ask_price)
            
            # 创建市场数据
            market_data = MarketData(
                symbol=symbol,
                timestamp=datetime.now(),
                bid_price=bid_price,
                ask_price=ask_price,
                last_price=last_price,
                bid_size=random.uniform(1000, 10000),
                ask_size=random.uniform(1000, 10000),
                volume=random.uniform(1000000, 5000000),
                high=last_price * (1 + random.uniform(0, 0.05)),
                low=last_price * (1 - random.uniform(0, 0.05)),
                open=last_price * (1 + random.uniform(-0.02, 0.02)),
                prev_close=last_price * (1 + random.uniform(-0.03, 0.03))
            )
            
            # 更新缓存
            self.market_data_cache[symbol] = market_data
            
            return market_data
            
        except Exception as e:
            logger.error(f"获取市场数据失败 {symbol}: {e}")
            return None
    
    def _execute_market_order(self, order: Order, market_data: MarketData) -> ExecutionResult:
        """执行市价单"""
        # 模拟执行延迟
        time.sleep(self.execution_delay_ms / 1000)
        
        # 确定执行价格
        if order.side == OrderSide.BUY:
            # 买入：以卖一价执行
            execution_price = market_data.ask_price
            price_source = "ask"
        else:  # SELL
            # 卖出：以买一价执行
            execution_price = market_data.bid_price
            price_source = "bid"
        
        # 计算滑点
        slippage = self._calculate_slippage(order, execution_price, market_data)
        final_price = execution_price + slippage
        
        # 计算手续费
        commission = order.quantity * final_price * self.default_commission_rate
        
        # 创建执行结果
        result = ExecutionResult(
            execution_id="",  # 将在上层设置
            order_id=order.order_id,
            symbol=order.symbol,
            side=order.side,
            status=ExecutionStatus.FILLED,
            filled_quantity=order.quantity,
            avg_price=final_price,
            commission=commission,
            slippage=slippage,
            market_data_timestamp=market_data.timestamp,
            metadata={
                'price_source': price_source,
                'original_price': execution_price,
                'bid_price': market_data.bid_price,
                'ask_price': market_data.ask_price,
                'last_price': market_data.last_price
            }
        )
        
        return result
    
    def _execute_limit_order(self, order: Order, market_data: MarketData) -> ExecutionResult:
        """执行限价单"""
        # 模拟执行延迟
        time.sleep(self.execution_delay_ms / 1000)
        
        # 检查限价是否可执行
        if order.side == OrderSide.BUY:
            # 买入限价单：限价 >= 卖一价时可执行
            if order.limit_price >= market_data.ask_price:
                execution_price = min(order.limit_price, market_data.ask_price)
                status = ExecutionStatus.FILLED
            else:
                # 限价太低，无法执行
                return ExecutionResult(
                    execution_id="",
                    order_id=order.order_id,
                    symbol=order.symbol,
                    side=order.side,
                    status=ExecutionStatus.PENDING,
                    filled_quantity=0,
                    metadata={
                        'reason': f"限价 {order.limit_price} 低于卖一价 {market_data.ask_price}",
                        'bid_price': market_data.bid_price,
                        'ask_price': market_data.ask_price
                    }
                )
        else:  # SELL
            # 卖出限价单：限价 <= 买一价时可执行
            if order.limit_price <= market_data.bid_price:
                execution_price = max(order.limit_price, market_data.bid_price)
                status = ExecutionStatus.FILLED
            else:
                # 限价太高，无法执行
                return ExecutionResult(
                    execution_id="",
                    order_id=order.order_id,
                    symbol=order.symbol,
                    side=order.side,
                    status=ExecutionStatus.PENDING,
                    filled_quantity=0,
                    metadata={
                        'reason': f"限价 {order.limit_price} 高于买一价 {market_data.bid_price}",
                        'bid_price': market_data.bid_price,
                        'ask_price': market_data.ask_price
                    }
                )
        
        # 计算滑点和手续费
        slippage = self._calculate_slippage(order, execution_price, market_data)
        final_price = execution_price + slippage
        commission = order.quantity * final_price * self.default_commission_rate
        
        # 创建执行结果
        result = ExecutionResult(
            execution_id="",
            order_id=order.order_id,
            symbol=order.symbol,
            side=order.side,
            status=status,
            filled_quantity=order.quantity if status == ExecutionStatus.FILLED else 0,
            avg_price=final_price if status == ExecutionStatus.FILLED else None,
            commission=commission if status == ExecutionStatus.FILLED else 0,
            slippage=slippage if status == ExecutionStatus.FILLED else 0,
            market_data_timestamp=market_data.timestamp,
            metadata={
                'limit_price': order.limit_price,
                'bid_price': market_data.bid_price,
                'ask_price': market_data.ask_price,
                'last_price': market_data.last_price
            }
        )
        
        return result
    
    def _execute_stop_order(self, order: Order, market_data: MarketData) -> ExecutionResult:
        """执行止损单"""
        # 检查是否触发止损
        if order.side == OrderSide.BUY:
            # 买入止损单：当价格 >= 止损价时触发，转为市价单
            if market_data.last_price >= order.stop_price:
                # 触发止损，转为市价单执行
                return self._execute_market_order(order, market_data)
        else:  # SELL
            # 卖出止损单：当价格 <= 止损价时触发，转为市价单
            if market_data.last_price <= order.stop_price:
                return self._execute_market_order(order, market_data)
        
        # 未触发止损
        return ExecutionResult(
            execution_id="",
            order_id=order.order_id,
            symbol=order.symbol,
            side=order.side,
            status=ExecutionStatus.PENDING,
            filled_quantity=0,
            market_data_timestamp=market_data.timestamp,
            metadata={
                'stop_price': order.stop_price,
                'last_price': market_data.last_price,
                'triggered': False,
                'condition': f"{'BUY' if order.side == OrderSide.BUY else 'SELL'} stop: "
                           f"last_price {'>=' if order.side == OrderSide.BUY else '<='} stop_price"
            }
        )
    
    def _execute_stop_limit_order(self, order: Order, market_data: MarketData) -> ExecutionResult:
        """执行止损限价单"""
        # 检查是否触发止损
        triggered = False
        if order.side == OrderSide.BUY:
            # 买入止损限价单：当价格 >= 止损价时触发，转为限价单
            triggered = market_data.last_price >= order.stop_price
        else:  # SELL
            # 卖出止损限价单：当价格 <= 止损价时触发，转为限价单
            triggered = market_data.last_price <= order.stop_price
        
        if triggered:
            # 触发止损，转为限价单执行
            # 创建一个临时的限价单
            limit_order = Order(
                order_id=order.order_id,
                symbol=order.symbol,
                side=order.side,
                order_type=OrderType.LIMIT,
                quantity=order.quantity,
                limit_price=order.limit_price,
                status=OrderStatus.PENDING
            )
            
            result = self._execute_limit_order(limit_order, market_data)
            result.metadata['stop_triggered'] = True
            result.metadata['stop_price'] = order.stop_price
            return result
        
        # 未触发止损
        return ExecutionResult(
            execution_id="",
            order_id=order.order_id,
            symbol=order.symbol,
            side=order.side,
            status=ExecutionStatus.PENDING,
            filled_quantity=0,
            market_data_timestamp=market_data.timestamp,
            metadata={
                'stop_price': order.stop_price,
                'limit_price': order.limit_price,
                'last_price': market_data.last_price,
                'triggered': False,
                'condition': f"{'BUY' if order.side == OrderSide.BUY else 'SELL'} stop-limit: "
                           f"last_price {'>=' if order.side == OrderSide.BUY else '<='} stop_price"
            }
        )
    
    def _execute_trailing_stop_order(self, order: Order, market_data: MarketData) -> ExecutionResult:
        """执行跟踪止损单"""
        # 这里简化实现：使用固定百分比计算止损价
        # 实际应用中需要跟踪最高价/最低价
        
        trailing_percent = order.trailing_stop_percent or 5.0
        
        if order.side == OrderSide.BUY:
            # 买入跟踪止损：价格从最高点回落指定百分比时卖出
            # 简化：使用当前价格计算
            stop_price = market_data.last_price * (1 - trailing_percent / 100)
            
            if market_data.last_price <= stop_price:
                # 触发跟踪止损，转为市价单卖出
                sell_order = Order(
                    order_id=order.order_id,
                    symbol=order.symbol,
                    side=OrderSide.SELL,
                    order_type=OrderType.MARKET,
                    quantity=order.quantity,
                    status=OrderStatus.PENDING
                )
                
                result = self._execute_market_order(sell_order, market_data)
                result.metadata['trailing_stop_triggered'] = True
                result.metadata['trailing_percent'] = trailing_percent
                result.metadata['calculated_stop_price'] = stop_price
                return result
        
        else:  # SELL
            # 卖出跟踪止损：价格从最低点上涨指定百分比时买入
            # 简化：使用当前价格计算
            stop_price = market_data.last_price * (1 + trailing_percent / 100)
            
            if market_data.last_price >= stop_price:
                # 触发跟踪止损，转为市价单买入
                buy_order = Order(
                    order_id=order.order_id,
                    symbol=order.symbol,
                    side=OrderSide.BUY,
                    order_type=OrderType.MARKET,
                    quantity=order.quantity,
                    status=OrderStatus.PENDING
                )
                
                result = self._execute_market_order(buy_order, market_data)
                result.metadata['trailing_stop_triggered'] = True
                result.metadata['trailing_percent'] = trailing_percent
                result.metadata['calculated_stop_price'] = stop_price
                return result
        
        # 未触发跟踪止损
        return ExecutionResult(
            execution_id="",
            order_id=order.order_id,
            symbol=order.symbol,
            side=order.side,
            status=ExecutionStatus.PENDING,
            filled_quantity=0,
            market_data_timestamp=market_data.timestamp,
            metadata={
                'trailing_percent': trailing_percent,
                'last_price': market_data.last_price,
                'triggered': False
            }
        )
    
    def _calculate_slippage(self, order: Order, base_price: float, market_data: MarketData) -> float:
        """计算滑点"""
        # 基础滑点（基于订单大小和市场深度）
        order_size = order.quantity * base_price
        market_depth = market_data.bid_size if order.side == OrderSide.SELL else market_data.ask_size
        
        # 市场冲击：订单越大，滑点越大
        size_ratio = min(order.quantity / market_depth, 1.0) if market_depth > 0 else 1.0
        size_slippage = self.default_slippage_rate * size_ratio
        
        # 随机滑点
        random_slippage = random.uniform(-self.default_slippage_rate, self.default_slippage_rate)
        
        # 总滑点
        total_slippage = size_slippage + random_slippage
        
        # 限制最大滑点
        total_slippage = max(-self.max_slippage, min(self.max_slippage, total_slippage))
        
        # 转换为价格
        slippage_price = base_price * total_slippage
        
        # 确保滑点方向正确
        if order.side == OrderSide.BUY:
            # 买入滑点通常是正的（实际价格更高）
            slippage_price = abs(slippage_price)
        else:  # SELL
            # 卖出滑点通常是负的（实际价格更低）
            slippage_price = -abs(slippage_price)
        
        return slippage_price
    
    def _create_failed_result(
        self,
        execution_id: str,
        order: Order,
        error_message: str,
        error_code: str
    ) -> ExecutionResult:
        """创建失败结果"""
        return ExecutionResult(
            execution_id=execution_id,
            order_id=order.order_id,
            symbol=order.symbol,
            side=order.side,
            status=ExecutionStatus.FAILED,
            error_message=error_message,
            error_code=error_code,
            execution_mode=self.mode
        )
    
    def _update_stats(self, result: ExecutionResult, execution_time_ms: float):
        """更新统计信息"""
        self.stats['total_executions'] += 1
        
        if result.status == ExecutionStatus.FILLED:
            self.stats['successful_executions'] += 1
            self.stats['total_commission'] += result.commission
            self.stats['total_slippage'] += result.slippage
            if result.avg_price:
                self.stats['total_volume'] += result.filled_quantity * result.avg_price
        elif result.status == ExecutionStatus.FAILED:
            self.stats['failed_executions'] += 1
        
        # 更新平均执行时间
        if self.stats['total_executions'] > 0:
            current_avg = self.stats['avg_execution_time_ms']
            new_avg = current_avg + (execution_time_ms - current_avg) / self.stats['total_executions']
            self.stats['avg_execution_time_ms'] = new_avg
    
    def get_execution_statistics(self) -> Dict:
        """获取执行统计信息"""
        stats = self.stats.copy()
        
        # 计算成功率
        if stats['total_executions'] > 0:
            stats['success_rate'] = stats['successful_executions'] / stats['total_executions']
            stats['failure_rate'] = stats['failed_executions'] / stats['total_executions']
        else:
            stats['success_rate'] = 0.0
            stats['failure_rate'] = 0.0
        
        # 添加其他统计
        stats['total_history_executions'] = len(self.execution_history)
        stats['market_data_cache_size'] = len(self.market_data_cache)
        
        return stats
    
    def get_recent_executions(self, limit: int = 20) -> List[ExecutionResult]:
        """获取最近的执行记录"""
        return self.execution_history[-limit:] if self.execution_history else []
    
    def clear_cache(self):
        """清空缓存"""
        self.market_data_cache.clear()
        logger.info("市场数据缓存已清空")
    
    def reset_stats(self):
        """重置统计信息"""
        self.stats = {
            'total_executions': 0,
            'successful_executions': 0,
            'failed_executions': 0,
            'total_commission': 0.0,
            'total_slippage': 0.0,
            'total_volume': 0.0,
            'avg_execution_time_ms': 0.0
        }
        logger.info("执行统计已重置")


# 使用示例
if __name__ == "__main__":
    import logging
    
    # 配置日志
    logging.basicConfig(level=logging.INFO)
    
    print("="*50)
    print("交易执行器测试")
    print("="*50)
    
    # 创建交易执行器
    executor = TradeExecutor(
        mode="simulation",
        config={
            'commission_rate': 0.001,
            'slippage_rate': 0.001,
            'execution_delay_ms': 50
        }
    )
    
    # 创建测试订单
    from .order_manager import Order, OrderType, OrderSide
    
    orders = []
    
    # 市价买入单
    market_buy = Order(
        order_id="TEST_MARKET_BUY",
        symbol="AAPL",
        side=OrderSide.BUY,
        order_type=OrderType.MARKET,
        quantity=100
    )
    orders.append(market_buy)
    
    # 限价卖出单
    limit_sell = Order(
        order_id="TEST_LIMIT_SELL",
        symbol="GOOGL",
        side=OrderSide.SELL,
        order_type=OrderType.LIMIT,
        quantity=50,
        limit_price=145.0
    )
    orders.append(limit_sell)
    
    # 止损买入单
    stop_buy = Order(
        order_id="TEST_STOP_BUY",
        symbol="TSLA",
        side=OrderSide.BUY,
        order_type=OrderType.STOP,
        quantity=25,
        stop_price=210.0
    )
    orders.append(stop_buy)
    
    print(f"\n创建了 {len(orders)} 个测试订单")
    
    # 执行订单
    results = []
    for order in orders:
        print(f"\n执行订单: {order.order_id} ({order.order_type.value} {order.side.value})")
        result = executor.execute_order(order)
        results.append(result)
        
        print(f"  状态: {result.status.value}")
        if result.status == ExecutionStatus.FILLED:
            print(f"  成交数量: {result.filled_quantity}")
            print(f"  平均价格: {result.avg_price:.2f}")
            print(f"  手续费: {result.commission:.2f}")
            print(f"  滑点: {result.slippage:.4f}")
        elif result.status == ExecutionStatus.PENDING:
            print(f"  原因: {result.metadata.get('reason', 'N/A')}")
        elif result.status == ExecutionStatus.FAILED:
            print(f"  错误: {result.error_message}")
    
    # 获取统计信息
    stats = executor.get_execution_statistics()
    print("\n执行统计:")
    for key, value in stats.items():
        if isinstance(value, float):
            print(f"  {key:25}: {value:.4f}")
        else:
            print(f"  {key:25}: {value}")
    
    # 获取最近的执行记录
    recent_executions = executor.get_recent_executions(5)
    print(f"\n最近 {len(recent_executions)} 次执行:")
    for exec_result in recent_executions:
        status_str = exec_result.status.value
        if exec_result.status == ExecutionStatus.FILLED:
            status_str += f" ({exec_result.filled_quantity} @ {exec_result.avg_price:.2f})"
        print(f"  {exec_result.execution_id}: {exec_result.symbol} {exec_result.side.value} - {status_str}")
    
    # 测试不同模式
    print("\n" + "="*50)
    print("不同执行模式测试")
    print("="*50)
    
    modes = ["simulation", "paper", "live"]
    for mode in modes:
        try:
            test_executor = TradeExecutor(mode=mode)
            print(f"模式 '{mode}' 初始化成功")
            
            # 测试一个简单订单
            test_order = Order(
                order_id=f"TEST_{mode.upper()}",
                symbol="MSFT",
                side=OrderSide.BUY,
                order_type=OrderType.MARKET,
                quantity=10
            )
            
            result = test_executor.execute_order(test_order)
            print(f"  订单执行结果: {result.status.value}")
            
        except Exception as e:
            print(f"模式 '{mode}' 测试失败: {e}")