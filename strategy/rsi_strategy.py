#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
RSI策略
基于相对强弱指数(RSI)进行超买超卖交易
"""

import pandas as pd
import numpy as np
from typing import List, Dict, Optional
from datetime import datetime
import logging

from .base_strategy import BaseStrategy, TradeSignal

logger = logging.getLogger(__name__)


class RSIStrategy(BaseStrategy):
    """RSI超买超卖策略"""
    
    def __init__(self, config: Dict = None):
        """
        初始化RSI策略
        
        Args:
            config: 策略配置
        """
        default_config = {
            'name': 'RSIStrategy',
            'enabled': True,
            'parameters': {
                'initial_capital': 100000.0,
                'commission': 0.001,
                'slippage': 0.001,
                'rsi_period': 14,      # RSI计算周期
                'oversold_level': 30,   # 超卖水平
                'overbought_level': 70, # 超买水平
                'exit_level': 50,       # 退出水平
                'position_size': 0.3,   # 每次交易使用资金的比例
                'stop_loss': 0.08,      # 止损比例
                'take_profit': 0.15,    # 止盈比例
                'use_divergence': True, # 是否使用背离信号
                'use_momentum': True    # 是否使用动量确认
            }
        }
        
        # 合并配置
        if config:
            default_config.update(config)
        
        super().__init__(default_config['name'], default_config)
        
        # RSI策略特定参数
        self.rsi_period = self.parameters.get('rsi_period', 14)
        self.oversold_level = self.parameters.get('oversold_level', 30)
        self.overbought_level = self.parameters.get('overbought_level', 70)
        self.exit_level = self.parameters.get('exit_level', 50)
        self.position_size = self.parameters.get('position_size', 0.3)
        self.stop_loss = self.parameters.get('stop_loss', 0.08)
        self.take_profit = self.parameters.get('take_profit', 0.15)
        self.use_divergence = self.parameters.get('use_divergence', True)
        self.use_momentum = self.parameters.get('use_momentum', True)
        
        # 状态变量
        self.last_rsi = None
        self.rsi_history = []
        self.price_history = []
        self.entry_price = None
        self.entry_rsi = None
        
        logger.info(f"RSI策略初始化: 周期={self.rsi_period}, 超卖={self.oversold_level}, 超买={self.overbought_level}")
    
    def calculate_rsi(self, prices: pd.Series, period: int = None) -> pd.Series:
        """
        计算RSI指标
        
        Args:
            prices: 价格序列
            period: RSI计算周期
            
        Returns:
            pd.Series: RSI值
        """
        if period is None:
            period = self.rsi_period
        
        if len(prices) < period + 1:
            return pd.Series([np.nan] * len(prices), index=prices.index)
        
        # 计算价格变化
        delta = prices.diff()
        
        # 分离上涨和下跌
        gain = delta.where(delta > 0, 0)
        loss = -delta.where(delta < 0, 0)
        
        # 计算平均收益和平均损失
        avg_gain = gain.rolling(window=period).mean()
        avg_loss = loss.rolling(window=period).mean()
        
        # 计算RS
        rs = avg_gain / avg_loss
        
        # 计算RSI
        rsi = 100 - (100 / (1 + rs))
        
        return rsi
    
    def calculate_signals(self, data: pd.DataFrame) -> List[TradeSignal]:
        """
        计算RSI交易信号
        
        Args:
            data: 股票数据
            
        Returns:
            List[TradeSignal]: 交易信号列表
        """
        if len(data) < self.rsi_period + 10:  # 需要足够的数据计算RSI和确认信号
            logger.debug(f"数据不足，需要至少 {self.rsi_period + 10} 个数据点，当前 {len(data)}")
            return []
        
        signals = []
        symbol = "UNKNOWN"
        
        try:
            # 计算RSI
            rsi_series = self.calculate_rsi(data['Close'], self.rsi_period)
            current_rsi = rsi_series.iloc[-1]
            previous_rsi = rsi_series.iloc[-2] if len(rsi_series) >= 2 else None
            
            # 更新历史记录
            self.rsi_history.append(current_rsi)
            self.price_history.append(data['Close'].iloc[-1])
            
            # 限制历史记录长度
            max_history = 100
            if len(self.rsi_history) > max_history:
                self.rsi_history = self.rsi_history[-max_history:]
                self.price_history = self.price_history[-max_history:]
            
            # 获取当前价格和日期
            current_price = data['Close'].iloc[-1]
            current_date = data.index[-1]
            
            # 初始化信号
            signal_type = 'hold'
            confidence = 0.0
            reason = ""
            quantity = None
            
            # 检查超卖信号（买入机会）
            if (current_rsi < self.oversold_level and 
                (previous_rsi is None or previous_rsi >= self.oversold_level)):
                
                # 确认信号：价格可能已经触底
                price_trend = self._check_price_trend(data)
                momentum = self._check_momentum(data)
                
                signal_type = 'buy'
                confidence = 0.6
                reason = f"超卖信号: RSI={current_rsi:.1f} < {self.oversold_level}"
                
                # 增加确认信号的置信度
                if price_trend == 'bottoming':
                    confidence += 0.1
                    reason += f", 价格可能触底"
                
                if momentum == 'turning_up':
                    confidence += 0.1
                    reason += f", 动量转强"
                
                # 背离检测
                if self.use_divergence and len(self.rsi_history) >= 20:
                    divergence = self._check_divergence()
                    if divergence == 'bullish':
                        confidence += 0.15
                        reason += f", 看涨背离"
                
                # 计算买入数量
                if self.cash > 0:
                    max_quantity = (self.cash * self.position_size) / current_price
                    quantity = max_quantity
                
                logger.info(f"生成买入信号: {reason}")
            
            # 检查超买信号（卖出机会）
            elif (current_rsi > self.overbought_level and 
                  (previous_rsi is None or previous_rsi <= self.overbought_level)):
                
                # 确认信号：价格可能已经见顶
                price_trend = self._check_price_trend(data)
                momentum = self._check_momentum(data)
                
                signal_type = 'sell'
                confidence = 0.6
                reason = f"超买信号: RSI={current_rsi:.1f} > {self.overbought_level}"
                
                # 增加确认信号的置信度
                if price_trend == 'topping':
                    confidence += 0.1
                    reason += f", 价格可能见顶"
                
                if momentum == 'turning_down':
                    confidence += 0.1
                    reason += f", 动量转弱"
                
                # 背离检测
                if self.use_divergence and len(self.rsi_history) >= 20:
                    divergence = self._check_divergence()
                    if divergence == 'bearish':
                        confidence += 0.15
                        reason += f", 看跌背离"
                
                logger.info(f"生成卖出信号: {reason}")
            
            # 退出信号（当RSI回到中性区域）
            elif (self.positions and 
                  self.entry_rsi is not None and
                  ((self.entry_rsi < self.oversold_level and current_rsi > self.exit_level) or
                   (self.entry_rsi > self.overbought_level and current_rsi < self.exit_level))):
                
                signal_type = 'sell' if self.positions else 'hold'
                confidence = 0.7
                reason = f"退出信号: RSI从{self.entry_rsi:.1f}回到{current_rsi:.1f}（中性区域）"
                
                logger.info(f"生成退出信号: {reason}")
            
            # 止损检查
            if self.positions and self.entry_price is not None:
                position = list(self.positions.values())[0]
                current_pnl_percent = (current_price - self.entry_price) / self.entry_price
                
                # 固定止损
                if current_pnl_percent < -self.stop_loss:
                    signal_type = 'sell'
                    confidence = 0.9
                    reason = f"止损: 亏损达到 {abs(current_pnl_percent):.2%}，当前RSI={current_rsi:.1f}"
                
                # 止盈
                elif current_pnl_percent > self.take_profit:
                    signal_type = 'sell'
                    confidence = 0.8
                    reason = f"止盈: 盈利达到 {current_pnl_percent:.2%}，当前RSI={current_rsi:.1f}"
                
                # RSI反转止损（如果RSI快速反转）
                elif (self.entry_rsi is not None and
                      abs(current_rsi - self.entry_rsi) > 30):  # RSI变化超过30点
                    
                    if ((self.entry_rsi < self.oversold_level and current_rsi > self.overbought_level) or
                        (self.entry_rsi > self.overbought_level and current_rsi < self.oversold_level)):
                        
                        signal_type = 'sell'
                        confidence = 0.75
                        reason = f"RSI反转: 从{self.entry_rsi:.1f}到{current_rsi:.1f}，变化过大"
            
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
                        'rsi': current_rsi,
                        'previous_rsi': previous_rsi,
                        'oversold_level': self.oversold_level,
                        'overbought_level': self.overbought_level,
                        'entry_rsi': self.entry_rsi,
                        'entry_price': self.entry_price
                    }
                )
                
                signals.append(signal)
                
                # 记录入场信息
                if signal_type == 'buy' and not self.positions:
                    self.entry_price = current_price
                    self.entry_rsi = current_rsi
                elif signal_type == 'sell' and self.positions:
                    self.entry_price = None
                    self.entry_rsi = None
            
        except Exception as e:
            logger.error(f"计算RSI信号失败: {e}")
        
        return signals
    
    def _check_price_trend(self, data: pd.DataFrame, lookback: int = 10) -> str:
        """
        检查价格趋势
        
        Args:
            data: 股票数据
            lookback: 回顾周期
            
        Returns:
            str: 趋势类型 ('bottoming', 'topping', 'neutral')
        """
        if len(data) < lookback + 5:
            return 'neutral'
        
        # 获取最近的价格
        recent_prices = data['Close'].iloc[-lookback:]
        
        # 计算简单趋势指标
        price_change = (recent_prices.iloc[-1] - recent_prices.iloc[0]) / recent_prices.iloc[0]
        
        # 检查是否在底部区域（最近下跌但开始企稳）
        if price_change < -0.05:  # 近期下跌超过5%
            # 检查最近3个点是否开始企稳或反弹
            last_3 = recent_prices.iloc[-3:]
            last_3_change = (last_3.iloc[-1] - last_3.iloc[0]) / last_3.iloc[0]
            
            if last_3_change > 0:  # 最近开始上涨
                return 'bottoming'
        
        # 检查是否在顶部区域（近期上涨但开始回落）
        elif price_change > 0.05:  # 近期上涨超过5%
            # 检查最近3个点是否开始回落
            last_3 = recent_prices.iloc[-3:]
            last_3_change = (last_3.iloc[-1] - last_3.iloc[0]) / last_3.iloc[0]
            
            if last_3_change < 0:  # 最近开始下跌
                return 'topping'
        
        return 'neutral'
    
    def _check_momentum(self, data: pd.DataFrame, period: int = 5) -> str:
        """
        检查动量
        
        Args:
            data: 股票数据
            period: 动量计算周期
            
        Returns:
            str: 动量类型 ('turning_up', 'turning_down', 'neutral')
        """
        if len(data) < period + 5:
            return 'neutral'
        
        # 计算简单动量（价格变化率）
        recent_prices = data['Close'].iloc[-period:]
        momentum = (recent_prices.iloc[-1] - recent_prices.iloc[0]) / recent_prices.iloc[0]
        
        # 计算更短期的动量用于确认转向
        short_momentum = (recent_prices.iloc[-1] - recent_prices.iloc[-3]) / recent_prices.iloc[-3]
        
        if momentum > 0.02 and short_momentum > 0.01:  # 明显的上涨动量
            return 'turning_up'
        elif momentum < -0.02 and short_momentum < -0.01:  # 明显的下跌动量
            return 'turning_down'
        
        return 'neutral'
    
    def _check_divergence(self, lookback: int = 20) -> str:
        """
        检查背离
        
        Args:
            lookback: 回顾周期
            
        Returns:
            str: 背离类型 ('bullish', 'bearish', 'none')
        """
        if len(self.rsi_history) < lookback or len(self.price_history) < lookback:
            return 'none'
        
        # 获取最近的数据
        recent_rsi = self.rsi_history[-lookback:]
        recent_prices = self.price_history[-lookback:]
        
        # 寻找价格和RSI的极值点
        price_peaks = self._find_extremes(recent_prices, 'peak')
        price_troughs = self._find_extremes(recent_prices, 'trough')
        rsi_peaks = self._find_extremes(recent_rsi, 'peak')
        rsi_troughs = self._find_extremes(recent_rsi, 'trough')
        
        # 检查看跌背离（价格创新高，RSI未创新高）
        if len(price_peaks) >= 2 and len(rsi_peaks) >= 2:
            latest_price_peak = price_peaks[-1]
            prev_price_peak = price_peaks[-2]
            latest_rsi_peak = rsi_peaks[-1]
            prev_rsi_peak = rsi_peaks[-2]
            
            if (latest_price_peak['value'] > prev_price_peak['value'] and
                latest_rsi_peak['value'] < prev_rsi_peak['value']):
                return 'bearish'
        
        # 检查看涨背离（价格创新低，RSI未创新低）
        if len(price_troughs) >= 2 and len(rsi_troughs) >= 2:
            latest_price_trough = price_troughs[-1]
            prev_price_trough = price_troughs[-2]
            latest_rsi_trough = rsi_troughs[-1]
            prev_rsi_trough = rsi_troughs[-2]
            
            if (latest_price_trough['value'] < prev_price_trough['value'] and
                latest_rsi_trough['value'] > prev_rsi_trough['value']):
                return 'bullish'
        
        return 'none'
    
    def _find_extremes(self, series: List[float], extreme_type: str) -> List[Dict]:
        """
        寻找极值点
        
        Args:
            series: 数据序列
            extreme_type: 极值类型 ('peak' 或 'trough')
            
        Returns:
            List[Dict]: 极值点列表，每个元素包含位置和值
        """
        if len(series) < 5:
            return []
        
        extremes = []
        
        for i in range(2, len(series) - 2):
            if extreme_type == 'peak':
                # 寻找峰值（中间点比两边都高）
                if (series[i] > series[i-1] and series[i] > series[i-2] and
                    series[i] > series[i+1] and series[i] > series[i+2]):
                    extremes.append({'index': i, 'value': series[i]})
            else:  # 'trough'
                # 寻找谷值（中间点比两边都低）
                if (series[i] < series[i-1] and series[i] < series[i-2] and
                    series[i] < series[i+1] and series[i] < series[i+2]):
                    extremes.append({'index': i, 'value': series[i]})
        
        return extremes
    
    def get_indicators(self, data: pd.DataFrame) -> Dict:
        """
        获取技术指标
        
        Args:
            data: 股票数据
            
        Returns:
            Dict: 技术指标
        """
        if len(data) < self.rsi_period:
            return {}
        
        indicators = {}
        
        try:
            # 计算RSI
            rsi_series = self.calculate_rsi(data['Close'], self.rsi_period)
            current_rsi = rsi_series.iloc[-1]
            
            indicators['RSI'] = current_rsi
            indicators['RSI_period'] = self.rsi_period
            
            # RSI状态
            if current_rsi < self.oversold_level:
                indicators['RSI_status'] = 'oversold'
            elif current_rsi > self.overbought_level:
                indicators['RSI_status'] = 'overbought'
            else:
                indicators['RSI_status'] = 'neutral'
            
            # RSI动量
            if len(rsi_series) >= 3:
                rsi_change = current_rsi - rsi_series.iloc[-2]
                indicators['RSI_change'] = rsi_change
                indicators['RSI_momentum'] = 'rising' if rsi_change > 0 else 'falling'
            
            # 价格和RSI关系
            current_price = data['Close'].iloc[-1]
            indicators['price'] = current_price
            
            if self.entry_price is not None:
                indicators['entry_price'] = self.entry_price
                indicators['current_return'] = (current_price - self.entry_price) / self.entry_price
            
            if self.entry_rsi is not None:
                indicators['entry_rsi'] = self.entry_rsi
                indicators['rsi_change_since_entry'] = current_rsi - self.entry_rsi
            
            # 背离检测
            if self.use_divergence and len(self.rsi_history) >= 20:
                divergence = self._check_divergence()
                indicators['divergence'] = divergence
            
            # 趋势和动量
            if len(data) >= 20:
                indicators['price_trend'] = self._check_price_trend(data)
                indicators['momentum'] = self._check_momentum(data)
            
        except Exception as e:
            logger.error(f"获取RSI指标失败: {e}")
        
        return indicators
    
    def get_strategy_status(self) -> Dict:
        """获取策略状态"""
        status = {
            'strategy_name': self.name,
            'enabled': self.enabled,
            'parameters': {
                'rsi_period': self.rsi_period,
                'oversold_level': self.oversold_level,
                'overbought_level': self.overbought_level,
                'exit_level': self.exit_level,
                'position_size': self.position_size,
                'stop_loss': self.stop_loss,
                'take_profit': self.take_profit,
                'use_divergence': self.use_divergence,
                'use_momentum': self.use_momentum
            },
            'entry_price': self.entry_price,
            'entry_rsi': self.entry_rsi,
            'last_rsi': self.last_rsi,
            'positions_count': len(self.positions),
            'rsi_history_length': len(self.rsi_history)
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
    
    # 创建测试数据（有波动的价格序列）
    np.random.seed(42)
    dates = pd.date_range('2024-01-01', periods=200, freq='D')
    
    # 创建一个有波动的测试序列
    base_trend = np.linspace(0, 30, 200)
    cycles = 10 * np.sin(np.linspace(0, 4*np.pi, 200))  # 添加周期性波动
    noise = np.random.normal(0, 3, 200)
    prices = 100 + base_trend + cycles + noise
    
    test_data = pd.DataFrame({
        'Open': prices * 0.99,
        'High': prices * 1.01,
        'Low': prices * 0.99,
        'Close': prices,
        'Volume': np.random.randint(1000000, 5000000, 200),
    }, index=dates)
    
    print("测试数据创建完成，形状:", test_data.shape)
    print(f"价格范围: {test_data['Close'].min():.2f} - {test_data['Close'].max():.2f}")
    
    # 计算并显示RSI
    strategy = RSIStrategy()
    rsi_series = strategy.calculate_rsi(test_data['Close'])
    
    print(f"\nRSI范围: {rsi_series.min():.1f} - {rsi_series.max():.1f}")
    print(f"RSI超卖(<30)天数: {(rsi_series < 30).sum()}")
    print(f"RSI超买(>70)天数: {(rsi_series > 70).sum()}")
    
    # 回测
    result = strategy.backtest(test_data, "TEST", initial_capital=100000.0)
    
    print("\n" + "="*50)
    print("RSI策略回测结果")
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
    print(f"  最后RSI: {status['last_rsi']}")
    print(f"  入场价格: {status['entry_price']}")
    print(f"  入场RSI: {status['entry_rsi']}")
    print(f"  持仓数量: {status['positions_count']}")
    print(f"  现金: ¥{status['cash']:,.2f}")
    print(f"  总资产: ¥{status['total_equity']:,.2f}")
    print(f"  总收益率: {status['total_return']:.2%}")
    
    # 显示指标示例
    if len(test_data) >= 50:
        indicators = strategy.get_indicators(test_data.iloc[:50])
        print(f"\n技术指标示例:")
        for key, value in indicators.items():
            if isinstance(value, float):
                print(f"  {key:25}: {value:.4f}")
            else:
                print(f"  {key:25}: {value}")