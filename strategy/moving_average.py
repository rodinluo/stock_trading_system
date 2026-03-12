#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
移动平均线策略
基于短期和长期移动平均线的交叉进行交易
"""

import pandas as pd
import numpy as np
from typing import List, Dict, Optional
from datetime import datetime
import logging

from .base_strategy import BaseStrategy, TradeSignal

logger = logging.getLogger(__name__)


class MovingAverageStrategy(BaseStrategy):
    """移动平均线交叉策略"""
    
    def __init__(self, config: Dict = None):
        """
        初始化移动平均线策略
        
        Args:
            config: 策略配置
        """
        default_config = {
            'name': 'MovingAverageStrategy',
            'enabled': True,
            'parameters': {
                'initial_capital': 100000.0,
                'commission': 0.001,
                'slippage': 0.001,
                'short_window': 20,   # 短期均线窗口
                'long_window': 50,    # 长期均线窗口
                'signal_threshold': 0.02,  # 信号阈值
                'position_size': 0.5,  # 每次交易使用资金的比例
                'stop_loss': 0.05,    # 止损比例
                'take_profit': 0.10   # 止盈比例
            }
        }
        
        # 合并配置
        if config:
            default_config.update(config)
        
        super().__init__(default_config['name'], default_config)
        
        # 策略特定参数
        self.short_window = self.parameters.get('short_window', 20)
        self.long_window = self.parameters.get('long_window', 50)
        self.signal_threshold = self.parameters.get('signal_threshold', 0.02)
        self.position_size = self.parameters.get('position_size', 0.5)
        self.stop_loss = self.parameters.get('stop_loss', 0.05)
        self.take_profit = self.parameters.get('take_profit', 0.10)
        
        # 状态变量
        self.last_signal = None
        self.entry_price = None
        self.max_price = None
        self.min_price = None
        
        logger.info(f"移动平均线策略初始化: 短期窗口={self.short_window}, 长期窗口={self.long_window}")
    
    def calculate_signals(self, data: pd.DataFrame) -> List[TradeSignal]:
        """
        计算移动平均线交叉信号
        
        Args:
            data: 股票数据
            
        Returns:
            List[TradeSignal]: 交易信号列表
        """
        if len(data) < self.long_window:
            logger.debug(f"数据不足，需要至少 {self.long_window} 个数据点，当前 {len(data)}")
            return []
        
        signals = []
        symbol = "UNKNOWN"  # 可以从数据中获取或通过参数传递
        
        try:
            # 计算移动平均线
            short_ma = data['Close'].rolling(window=self.short_window).mean()
            long_ma = data['Close'].rolling(window=self.long_window).mean()
            
            # 获取最新值
            current_price = data['Close'].iloc[-1]
            current_short_ma = short_ma.iloc[-1]
            current_long_ma = long_ma.iloc[-1]
            current_date = data.index[-1]
            
            # 计算价格相对于均线的位置
            price_vs_short = (current_price - current_short_ma) / current_short_ma
            price_vs_long = (current_price - current_long_ma) / current_long_ma
            ma_diff = (current_short_ma - current_long_ma) / current_long_ma
            
            # 初始化信号
            signal_type = 'hold'
            confidence = 0.0
            reason = ""
            quantity = None
            
            # 检查金叉（短期均线上穿长期均线）
            if (short_ma.iloc[-2] <= long_ma.iloc[-2] and 
                short_ma.iloc[-1] > long_ma.iloc[-1]):
                
                signal_type = 'buy'
                confidence = 0.7 + min(0.3, abs(ma_diff) * 10)  # 基于差异大小增加置信度
                reason = f"金叉: 短期MA({self.short_window})={current_short_ma:.2f} > 长期MA({self.long_window})={current_long_ma:.2f}, 差异={ma_diff:.2%}"
                
                # 计算买入数量
                if self.cash > 0:
                    max_quantity = (self.cash * self.position_size) / current_price
                    quantity = max_quantity
                
                logger.info(f"生成买入信号: {reason}")
            
            # 检查死叉（短期均线下穿长期均线）
            elif (short_ma.iloc[-2] >= long_ma.iloc[-2] and 
                  short_ma.iloc[-1] < long_ma.iloc[-1]):
                
                signal_type = 'sell'
                confidence = 0.7 + min(0.3, abs(ma_diff) * 10)
                reason = f"死叉: 短期MA({self.short_window})={current_short_ma:.2f} < 长期MA({self.long_window})={current_long_ma:.2f}, 差异={ma_diff:.2%}"
                
                logger.info(f"生成卖出信号: {reason}")
            
            # 趋势跟踪信号（无交叉但趋势明显）
            else:
                # 检查是否在明显的上升趋势中
                if (price_vs_short > self.signal_threshold and 
                    price_vs_long > self.signal_threshold and
                    ma_diff > 0):
                    
                    # 如果当前没有持仓，考虑买入
                    if not self.positions:
                        signal_type = 'buy'
                        confidence = 0.6
                        reason = f"上升趋势: 价格高于长短均线，MA差异={ma_diff:.2%}"
                        
                        if self.cash > 0:
                            max_quantity = (self.cash * self.position_size * 0.5) / current_price
                            quantity = max_quantity
                
                # 检查是否在明显的下降趋势中
                elif (price_vs_short < -self.signal_threshold and 
                      price_vs_long < -self.signal_threshold and
                      ma_diff < 0):
                    
                    # 如果当前有持仓，考虑卖出
                    if self.positions:
                        signal_type = 'sell'
                        confidence = 0.6
                        reason = f"下降趋势: 价格低于长短均线，MA差异={ma_diff:.2%}"
            
            # 止损检查
            if self.positions and self.entry_price is not None:
                position = list(self.positions.values())[0]  # 假设只有一只股票
                current_pnl_percent = (current_price - self.entry_price) / self.entry_price
                
                # 更新最高价和最低价
                if self.max_price is None or current_price > self.max_price:
                    self.max_price = current_price
                if self.min_price is None or current_price < self.min_price:
                    self.min_price = current_price
                
                # 跟踪止损（从最高点回落）
                if self.max_price is not None:
                    drawdown_from_high = (current_price - self.max_price) / self.max_price
                    if drawdown_from_high < -self.stop_loss:
                        signal_type = 'sell'
                        confidence = 0.8
                        reason = f"跟踪止损: 从最高点 {self.max_price:.2f} 回撤 {abs(drawdown_from_high):.2%}"
                
                # 固定止损
                if current_pnl_percent < -self.stop_loss:
                    signal_type = 'sell'
                    confidence = 0.9
                    reason = f"止损: 亏损达到 {abs(current_pnl_percent):.2%}"
                
                # 止盈
                if current_pnl_percent > self.take_profit:
                    signal_type = 'sell'
                    confidence = 0.8
                    reason = f"止盈: 盈利达到 {current_pnl_percent:.2%}"
            
            # 生成信号
            if signal_type != 'hold':
                signal = TradeSignal(
                    symbol=symbol,
                    timestamp=current_date,
                    signal_type=signal_type,
                    price=current_price,
                    quantity=quantity,
                    confidence=confidence,
                    reason=reason,
                    metadata={
                        'short_ma': current_short_ma,
                        'long_ma': current_long_ma,
                        'ma_diff': ma_diff,
                        'price_vs_short': price_vs_short,
                        'price_vs_long': price_vs_long
                    }
                )
                
                signals.append(signal)
                
                # 记录入场价格
                if signal_type == 'buy' and not self.positions:
                    self.entry_price = current_price
                    self.max_price = current_price
                    self.min_price = current_price
                elif signal_type == 'sell' and self.positions:
                    self.entry_price = None
                    self.max_price = None
                    self.min_price = None
                
                self.last_signal = signal_type
            
        except Exception as e:
            logger.error(f"计算移动平均线信号失败: {e}")
        
        return signals
    
    def get_indicators(self, data: pd.DataFrame) -> Dict:
        """
        获取技术指标
        
        Args:
            data: 股票数据
            
        Returns:
            Dict: 技术指标
        """
        if len(data) < self.long_window:
            return {}
        
        indicators = {}
        
        try:
            # 计算各种移动平均线
            indicators['SMA_20'] = data['Close'].rolling(window=20).mean().iloc[-1]
            indicators['SMA_50'] = data['Close'].rolling(window=50).mean().iloc[-1]
            indicators['SMA_200'] = data['Close'].rolling(window=200).mean().iloc[-1] if len(data) >= 200 else None
            
            indicators['EMA_12'] = data['Close'].ewm(span=12, adjust=False).mean().iloc[-1]
            indicators['EMA_26'] = data['Close'].ewm(span=26, adjust=False).mean().iloc[-1]
            
            # 计算策略使用的均线
            indicators['short_ma'] = data['Close'].rolling(window=self.short_window).mean().iloc[-1]
            indicators['long_ma'] = data['Close'].rolling(window=self.long_window).mean().iloc[-1]
            
            # 计算差异
            if indicators['long_ma'] > 0:
                indicators['ma_diff'] = (indicators['short_ma'] - indicators['long_ma']) / indicators['long_ma']
                indicators['ma_diff_abs'] = indicators['short_ma'] - indicators['long_ma']
            
            # 计算价格位置
            current_price = data['Close'].iloc[-1]
            indicators['price_vs_short'] = (current_price - indicators['short_ma']) / indicators['short_ma'] if indicators['short_ma'] > 0 else 0
            indicators['price_vs_long'] = (current_price - indicators['long_ma']) / indicators['long_ma'] if indicators['long_ma'] > 0 else 0
            
            # 计算趋势强度
            if len(data) >= self.long_window + 10:
                recent_short_ma = data['Close'].rolling(window=self.short_window).mean()
                recent_long_ma = data['Close'].rolling(window=self.long_window).mean()
                
                # 检查最近10个点的趋势
                recent_diff = (recent_short_ma.iloc[-10:] - recent_long_ma.iloc[-10:])
                indicators['trend_strength'] = recent_diff.mean() / recent_diff.std() if recent_diff.std() > 0 else 0
                indicators['trend_direction'] = 'up' if indicators['trend_strength'] > 0.5 else 'down' if indicators['trend_strength'] < -0.5 else 'neutral'
            
        except Exception as e:
            logger.error(f"计算技术指标失败: {e}")
        
        return indicators
    
    def get_strategy_status(self) -> Dict:
        """获取策略状态"""
        status = {
            'strategy_name': self.name,
            'enabled': self.enabled,
            'parameters': {
                'short_window': self.short_window,
                'long_window': self.long_window,
                'signal_threshold': self.signal_threshold,
                'position_size': self.position_size,
                'stop_loss': self.stop_loss,
                'take_profit': self.take_profit
            },
            'last_signal': self.last_signal,
            'entry_price': self.entry_price,
            'max_price': self.max_price,
            'min_price': self.min_price,
            'positions_count': len(self.positions)
        }
        
        # 添加持仓信息
        if self.positions:
            position = list(self.positions.values())[0]
            status['current_position'] = {
                'symbol': position.symbol,
                'quantity': position.quantity,
                'avg_price': position.avg_price,
                'current_price': position.current_price,
                'pnl': position.pnl,
                'pnl_percent': position.pnl_percent
            }
            
            if self.entry_price is not None:
                status['current_position']['entry_price'] = self.entry_price
                status['current_position']['current_return'] = (position.current_price - self.entry_price) / self.entry_price
        
        # 添加资金信息
        status['cash'] = self.cash
        status['total_equity'] = self.get_total_equity()
        status['total_return'] = (status['total_equity'] - self.initial_capital) / self.initial_capital
        
        return status


# 使用示例
if __name__ == "__main__":
    import logging
    
    # 配置日志
    logging.basicConfig(level=logging.INFO)
    
    # 创建测试数据
    np.random.seed(42)
    dates = pd.date_range('2024-01-01', periods=200, freq='D')
    
    # 创建一个有趋势的测试序列
    trend = np.linspace(0, 50, 200)
    noise = np.random.normal(0, 5, 200)
    prices = 100 + trend + noise
    
    test_data = pd.DataFrame({
        'Open': prices * 0.99,
        'High': prices * 1.01,
        'Low': prices * 0.99,
        'Close': prices,
        'Volume': np.random.randint(1000000, 5000000, 200),
    }, index=dates)
    
    print("测试数据创建完成，形状:", test_data.shape)
    print(f"价格范围: {test_data['Close'].min():.2f} - {test_data['Close'].max():.2f}")
    
    # 创建移动平均线策略
    strategy_config = {
        'parameters': {
            'short_window': 20,
            'long_window': 50,
            'position_size': 0.5,
            'stop_loss': 0.05,
            'take_profit': 0.10
        }
    }
    
    strategy = MovingAverageStrategy(strategy_config)
    
    # 回测
    result = strategy.backtest(test_data, "TEST", initial_capital=100000.0)
    
    print("\n" + "="*50)
    print("移动平均线策略回测结果")
    print("="*50)
    
    summary = result.summary()
    for key, value in summary.items():
        print(f"{key:20}: {value}")
    
    print("\n交易统计:")
    print(f"  总交易次数: {result.total_trades}")
    print(f"  盈利交易: {result.winning_trades}")
    print(f"  亏损交易: {result.losing_trades}")
    print(f"  胜率: {result.win_rate:.2%}")
    print(f"  盈利因子: {result.profit_factor:.2f}")
    
    print(f"\n资金变化:")
    print(f"  初始资金: ¥{result.initial_capital:,.2f}")
    print(f"  最终资金: ¥{result.final_capital:,.2f}")
    print(f"  总收益率: {result.total_return:.2%}")
    print(f"  年化收益率: {result.annual_return:.2%}")
    
    print(f"\n风险指标:")
    print(f"  夏普比率: {result.sharpe_ratio:.2f}")
    print(f"  最大回撤: {result.max_drawdown:.2%}")
    
    # 显示策略状态
    status = strategy.get_strategy_status()
    print(f"\n策略状态:")
    print(f"  最后信号: {status['last_signal']}")
    print(f"  持仓数量: {status['positions_count']}")
    print(f"  现金: ¥{status['cash']:,.2f}")
    print(f"  总资产: ¥{status['total_equity']:,.2f}")
    print(f"  总收益率: {status['total_return']:.2%}")