#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MACD策略
基于移动平均收敛发散指标(MACD)进行交易
"""

import pandas as pd
import numpy as np
from typing import List, Dict, Optional
from datetime import datetime
import logging

from .base_strategy import BaseStrategy, TradeSignal

logger = logging.getLogger(__name__)


class MACDStrategy(BaseStrategy):
    """MACD交叉和背离策略"""
    
    def __init__(self, config: Dict = None):
        """
        初始化MACD策略
        
        Args:
            config: 策略配置
        """
        default_config = {
            'name': 'MACDStrategy',
            'enabled': True,
            'parameters': {
                'initial_capital': 100000.0,
                'commission': 0.001,
                'slippage': 0.001,
                'fast_period': 12,     # 快速EMA周期
                'slow_period': 26,     # 慢速EMA周期
                'signal_period': 9,    # 信号线周期
                'position_size': 0.4,  # 每次交易使用资金的比例
                'stop_loss': 0.06,     # 止损比例
                'take_profit': 0.12,   # 止盈比例
                'use_histogram': True, # 是否使用MACD柱状图
                'use_divergence': True # 是否使用背离信号
            }
        }
        
        # 合并配置
        if config:
            default_config.update(config)
        
        super().__init__(default_config['name'], default_config)
        
        # MACD策略特定参数
        self.fast_period = self.parameters.get('fast_period', 12)
        self.slow_period = self.parameters.get('slow_period', 26)
        self.signal_period = self.parameters.get('signal_period', 9)
        self.position_size = self.parameters.get('position_size', 0.4)
        self.stop_loss = self.parameters.get('stop_loss', 0.06)
        self.take_profit = self.parameters.get('take_profit', 0.12)
        self.use_histogram = self.parameters.get('use_histogram', True)
        self.use_divergence = self.parameters.get('use_divergence', True)
        
        # 状态变量
        self.macd_history = []
        self.signal_history = []
        self.histogram_history = []
        self.price_history = []
        self.entry_macd = None
        self.entry_histogram = None
        
        logger.info(f"MACD策略初始化: 快速={self.fast_period}, 慢速={self.slow_period}, 信号={self.signal_period}")
    
    def calculate_macd(self, prices: pd.Series) -> Dict[str, pd.Series]:
        """
        计算MACD指标
        
        Args:
            prices: 价格序列
            
        Returns:
            Dict: 包含MACD线、信号线和柱状图的字典
        """
        if len(prices) < self.slow_period + self.signal_period:
            return {
                'macd': pd.Series([np.nan] * len(prices), index=prices.index),
                'signal': pd.Series([np.nan] * len(prices), index=prices.index),
                'histogram': pd.Series([np.nan] * len(prices), index=prices.index)
            }
        
        # 计算EMA
        fast_ema = prices.ewm(span=self.fast_period, adjust=False).mean()
        slow_ema = prices.ewm(span=self.slow_period, adjust=False).mean()
        
        # 计算MACD线
        macd_line = fast_ema - slow_ema
        
        # 计算信号线
        signal_line = macd_line.ewm(span=self.signal_period, adjust=False).mean()
        
        # 计算柱状图
        histogram = macd_line - signal_line
        
        return {
            'macd': macd_line,
            'signal': signal_line,
            'histogram': histogram
        }
    
    def calculate_signals(self, data: pd.DataFrame) -> List[TradeSignal]:
        """
        计算MACD交易信号
        
        Args:
            data: 股票数据
            
        Returns:
            List[TradeSignal]: 交易信号列表
        """
        min_data_points = max(self.slow_period + self.signal_period, 30)
        if len(data) < min_data_points:
            logger.debug(f"数据不足，需要至少 {min_data_points} 个数据点，当前 {len(data)}")
            return []
        
        signals = []
        symbol = "UNKNOWN"
        
        try:
            # 计算MACD
            macd_data = self.calculate_macd(data['Close'])
            macd_line = macd_data['macd']
            signal_line = macd_data['signal']
            histogram = macd_data['histogram']
            
            # 获取当前值
            current_macd = macd_line.iloc[-1]
            previous_macd = macd_line.iloc[-2] if len(macd_line) >= 2 else None
            current_signal = signal_line.iloc[-1]
            previous_signal = signal_line.iloc[-2] if len(signal_line) >= 2 else None
            current_histogram = histogram.iloc[-1]
            previous_histogram = histogram.iloc[-2] if len(histogram) >= 2 else None
            
            # 更新历史记录
            self.macd_history.append(current_macd)
            self.signal_history.append(current_signal)
            self.histogram_history.append(current_histogram)
            self.price_history.append(data['Close'].iloc[-1])
            
            # 限制历史记录长度
            max_history = 100
            if len(self.macd_history) > max_history:
                self.macd_history = self.macd_history[-max_history:]
                self.signal_history = self.signal_history[-max_history:]
                self.histogram_history = self.histogram_history[-max_history:]
                self.price_history = self.price_history[-max_history:]
            
            # 获取当前价格和日期
            current_price = data['Close'].iloc[-1]
            current_date = data.index[-1]
            
            # 初始化信号
            signal_type = 'hold'
            confidence = 0.0
            reason = ""
            quantity = None
            
            # 检查MACD金叉（买入信号）
            if (previous_macd is not None and previous_signal is not None and
                previous_macd <= previous_signal and current_macd > current_signal):
                
                signal_type = 'buy'
                confidence = 0.7
                reason = f"MACD金叉: MACD({current_macd:.4f}) > 信号线({current_signal:.4f})"
                
                # 柱状图确认
                if self.use_histogram:
                    if current_histogram > 0 and (previous_histogram is None or previous_histogram <= 0):
                        confidence += 0.1
                        reason += f", 柱状图转正({current_histogram:.4f})"
                
                # 零轴位置增强
                if current_macd > 0 and current_signal > 0:
                    confidence += 0.05
                    reason += f", 位于零轴上方"
                elif current_macd < 0 and current_signal < 0:
                    # 零轴下方的金叉通常较弱
                    confidence -= 0.1
                    reason += f", 位于零轴下方(信号较弱)"
                
                # 计算买入数量
                if self.cash > 0:
                    max_quantity = (self.cash * self.position_size) / current_price
                    quantity = max_quantity
                
                logger.info(f"生成买入信号: {reason}")
            
            # 检查MACD死叉（卖出信号）
            elif (previous_macd is not None and previous_signal is not None and
                  previous_macd >= previous_signal and current_macd < current_signal):
                
                signal_type = 'sell'
                confidence = 0.7
                reason = f"MACD死叉: MACD({current_macd:.4f}) < 信号线({current_signal:.4f})"
                
                # 柱状图确认
                if self.use_histogram:
                    if current_histogram < 0 and (previous_histogram is None or previous_histogram >= 0):
                        confidence += 0.1
                        reason += f", 柱状图转负({current_histogram:.4f})"
                
                # 零轴位置增强
                if current_macd < 0 and current_signal < 0:
                    confidence += 0.05
                    reason += f", 位于零轴下方"
                elif current_macd > 0 and current_signal > 0:
                    # 零轴上方的死叉可能只是回调
                    confidence -= 0.1
                    reason += f", 位于零轴上方(可能只是回调)"
                
                logger.info(f"生成卖出信号: {reason}")
            
            # 柱状图反转信号（不使用交叉）
            elif self.use_histogram and len(self.histogram_history) >= 5:
                # 检查柱状图从负转正（买入信号）
                if (current_histogram > 0 and 
                    all(h <= 0 for h in self.histogram_history[-5:-1]) and
                    not self.positions):  # 没有持仓时才考虑买入
                    
                    signal_type = 'buy'
                    confidence = 0.6
                    reason = f"柱状图反转: 从负转正({current_histogram:.4f})，连续{sum(1 for h in self.histogram_history[-5:-1] if h <= 0)}期负值"
                    
                    if self.cash > 0:
                        max_quantity = (self.cash * self.position_size * 0.7) / current_price
                        quantity = max_quantity
                
                # 检查柱状图从正转负（卖出信号）
                elif (current_histogram < 0 and 
                      all(h >= 0 for h in self.histogram_history[-5:-1]) and
                      self.positions):  # 有持仓时才考虑卖出
                    
                    signal_type = 'sell'
                    confidence = 0.6
                    reason = f"柱状图反转: 从正转负({current_histogram:.4f})，连续{sum(1 for h in self.histogram_history[-5:-1] if h >= 0)}期正值"
            
            # 背离检测
            if self.use_divergence and len(self.macd_history) >= 20:
                divergence = self._check_divergence()
                
                if divergence == 'bullish' and not self.positions:
                    # 看涨背离：价格创新低，MACD未创新低
                    signal_type = 'buy'
                    confidence = 0.65
                    reason = f"看涨背离: 价格创新低，MACD未创新低"
                    
                    if self.cash > 0:
                        max_quantity = (self.cash * self.position_size * 0.6) / current_price
                        quantity = max_quantity
                
                elif divergence == 'bearish' and self.positions:
                    # 看跌背离：价格创新高，MACD未创新高
                    signal_type = 'sell'
                    confidence = 0.65
                    reason = f"看跌背离: 价格创新高，MACD未创新高"
            
            # 止损检查
            if self.positions and self.entry_price is not None:
                position = list(self.positions.values())[0]
                current_pnl_percent = (current_price - self.entry_price) / self.entry_price
                
                # MACD反转止损
                if (self.entry_macd is not None and 
                    ((self.entry_macd > 0 and current_macd < -abs(self.entry_macd)*0.5) or
                     (self.entry_macd < 0 and current_macd > abs(self.entry_macd)*0.5))):
                    
                    signal_type = 'sell'
                    confidence = 0.75
                    reason = f"MACD反转止损: 从{self.entry_macd:.4f}到{current_macd:.4f}"
                
                # 固定止损
                elif current_pnl_percent < -self.stop_loss:
                    signal_type = 'sell'
                    confidence = 0.9
                    reason = f"止损: 亏损达到 {abs(current_pnl_percent):.2%}，当前MACD={current_macd:.4f}"
                
                # 止盈
                elif current_pnl_percent > self.take_profit:
                    signal_type = 'sell'
                    confidence = 0.8
                    reason = f"止盈: 盈利达到 {current_pnl_percent:.2%}，当前MACD={current_macd:.4f}"
                
                # 柱状图恶化止损
                elif (self.use_histogram and self.entry_histogram is not None and
                      ((self.entry_histogram > 0 and current_histogram < self.entry_histogram * 0.3) or
                       (self.entry_histogram < 0 and current_histogram > self.entry_histogram * 0.3))):
                    
                    signal_type = 'sell'
                    confidence = 0.7
                    reason = f"柱状图恶化: 从{self.entry_histogram:.4f}到{current_histogram:.4f}"
            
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
                        'macd': current_macd,
                        'signal': current_signal,
                        'histogram': current_histogram,
                        'macd_signal_diff': current_macd - current_signal,
                        'entry_macd': self.entry_macd,
                        'entry_histogram': self.entry_histogram
                    }
                )
                
                signals.append(signal)
                
                # 记录入场信息
                if signal_type == 'buy' and not self.positions:
                    self.entry_price = current_price
                    self.entry_macd = current_macd
                    self.entry_histogram = current_histogram
                elif signal_type == 'sell' and self.positions:
                    self.entry_price = None
                    self.entry_macd = None
                    self.entry_histogram = None
            
        except Exception as e:
            logger.error(f"计算MACD信号失败: {e}")
        
        return signals
    
    def _check_divergence(self, lookback: int = 20) -> str:
        """
        检查背离
        
        Args:
            lookback: 回顾周期
            
        Returns:
            str: 背离类型 ('bullish', 'bearish', 'none')
        """
        if len(self.macd_history) < lookback or len(self.price_history) < lookback:
            return 'none'
        
        # 获取最近的数据
        recent_macd = self.macd_history[-lookback:]
        recent_prices = self.price_history[-lookback:]
        
        # 寻找价格和MACD的极值点
        price_peaks = self._find_extremes(recent_prices, 'peak')
        price_troughs = self._find_extremes(recent_prices, 'trough')
        macd_peaks = self._find_extremes(recent_macd, 'peak')
        macd_troughs = self._find_extremes(recent_macd, 'trough')
        
        # 检查看跌背离（价格创新高，MACD未创新高）
        if len(price_peaks) >= 2 and len(macd_peaks) >= 2:
            latest_price_peak = price_peaks[-1]
            prev_price_peak = price_peaks[-2]
            latest_macd_peak = macd_peaks[-1]
            prev_macd_peak = macd_peaks[-2]
            
            if (latest_price_peak['value'] > prev_price_peak['value'] and
                latest_macd_peak['value'] < prev_macd_peak['value']):
                return 'bearish'
        
        # 检查看涨背离（价格创新低，MACD未创新低）
        if len(price_troughs) >= 2 and len(macd_troughs) >= 2:
            latest_price_trough = price_troughs[-1]
            prev_price_trough = price_troughs[-2]
            latest_macd_trough = macd_troughs[-1]
            prev_macd_trough = macd_troughs[-2]
            
            if (latest_price_trough['value'] < prev_price_trough['value'] and
                latest_macd_trough['value'] > prev_macd_trough['value']):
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
        min_data_points = max(self.slow_period + self.signal_period, 30)
        if len(data) < min_data_points:
            return {}
        
        indicators = {}
        
        try:
            # 计算MACD
            macd_data = self.calculate_macd(data['Close'])
            macd_line = macd_data['macd']
            signal_line = macd_data['signal']
            histogram = macd_data['histogram']
            
            # 获取当前值
            current_macd = macd_line.iloc[-1]
            current_signal = signal_line.iloc[-1]
            current_histogram = histogram.iloc[-1]
            
            indicators['MACD'] = current_macd
            indicators['MACD_signal'] = current_signal
            indicators['MACD_histogram'] = current_histogram
            indicators['MACD_diff'] = current_macd - current_signal
            
            # MACD状态
            if current_macd > current_signal:
                indicators['MACD_status'] = 'bullish'
            else:
                indicators['MACD_status'] = 'bearish'
            
            # 零轴关系
            if current_macd > 0:
                indicators['MACD_vs_zero'] = 'above'
            else:
                indicators['MACD_vs_zero'] = 'below'
            
            if current_signal > 0:
                indicators['signal_vs_zero'] = 'above'
            else:
                indicators['signal_vs_zero'] = 'below'
            
            # 动量指标
            if len(macd_line) >= 3:
                macd_change = current_macd - macd_line.iloc[-2]
                signal_change = current_signal - signal_line.iloc[-2]
                histogram_change = current_histogram - histogram.iloc[-2]
                
                indicators['MACD_change'] = macd_change
                indicators['signal_change'] = signal_change
                indicators['histogram_change'] = histogram_change
                
                # 动量方向
                indicators['MACD_momentum'] = 'rising' if macd_change > 0 else 'falling'
                indicators['histogram_momentum'] = 'expanding' if histogram_change > 0 else 'contracting'
            
            # 背离检测
            if self.use_divergence and len(self.macd_history) >= 20:
                divergence = self._check_divergence()
                indicators['divergence'] = divergence
            
            # 价格信息
            current_price = data['Close'].iloc[-1]
            indicators['price'] = current_price
            
            if self.entry_price is not None:
                indicators['entry_price'] = self.entry_price
                indicators['current_return'] = (current_price - self.entry_price) / self.entry_price
            
            if self.entry_macd is not None:
                indicators['entry_macd'] = self.entry_macd
                indicators['macd_change_since_entry'] = current_macd - self.entry_macd
            
            if self.entry_histogram is not None:
                indicators['entry_histogram'] = self.entry_histogram
                indicators['histogram_change_since_entry'] = current_histogram - self.entry_histogram
            
        except Exception as e:
            logger.error(f"获取MACD指标失败: {e}")
        
        return indicators
    
    def get_strategy_status(self) -> Dict:
        """获取策略状态"""
        status = {
            'strategy_name': self.name,
            'enabled': self.enabled,
            'parameters': {
                'fast_period': self.fast_period,
                'slow_period': self.slow_period,
                'signal_period': self.signal_period,
                'position_size': self.position_size,
                'stop_loss': self.stop_loss,
                'take_profit': self.take_profit,
                'use_histogram': self.use_histogram,
                'use_divergence': self.use_divergence
            },
            'entry_price': self.entry_price,
            'entry_macd': self.entry_macd,
            'entry_histogram': self.entry_histogram,
            'positions_count': len(self.positions),
            'macd_history_length': len(self.macd_history)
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
    
    # 创建测试数据（有趋势和波动的价格序列）
    np.random.seed(42)
    dates = pd.date_range('2024-01-01', periods=200, freq='D')
    
    # 创建一个有趋势和波动的测试序列
    base_trend = np.linspace(0, 40, 200)
    cycles = 15 * np.sin(np.linspace(0, 6*np.pi, 200))  # 添加更强的周期性波动
    noise = np.random.normal(0, 4, 200)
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
    
    # 计算并显示MACD
    strategy = MACDStrategy()
    macd_data = strategy.calculate_macd(test_data['Close'])
    
    print(f"\nMACD范围: {macd_data['macd'].min():.4f} - {macd_data['macd'].max():.4f}")
    print(f"信号线范围: {macd_data['signal'].min():.4f} - {macd_data['signal'].max():.4f}")
    print(f"柱状图范围: {macd_data['histogram'].min():.4f} - {macd_data['histogram'].max():.4f}")
    
    # 计算金叉/死叉次数
    macd_series = macd_data['macd']
    signal_series = macd_data['signal']
    
    bullish_crosses = ((macd_series.shift(1) <= signal_series.shift(1)) & (macd_series > signal_series)).sum()
    bearish_crosses = ((macd_series.shift(1) >= signal_series.shift(1)) & (macd_series < signal_series)).sum()
    
    print(f"\nMACD金叉次数: {bullish_crosses}")
    print(f"MACD死叉次数: {bearish_crosses}")
    
    # 回测
    result = strategy.backtest(test_data, "TEST", initial_capital=100000.0)
    
    print("\n" + "="*50)
    print("MACD策略回测结果")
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
    print(f"  入场价格: {status['entry_price']}")
    print(f"  入场MACD: {status['entry_macd']}")
    print(f"  入场柱状图: {status['entry_histogram']}")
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
                print(f"  {key:30}: {value:.6f}")
            else:
                print(f"  {key:30}: {value}")