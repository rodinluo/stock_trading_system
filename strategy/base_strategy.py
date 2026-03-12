#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
策略基类模块
定义交易策略的通用接口和基础功能
"""

import pandas as pd
import numpy as np
from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Tuple, Union
from dataclasses import dataclass, field
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


@dataclass
class TradeSignal:
    """交易信号"""
    symbol: str
    timestamp: datetime
    signal_type: str  # 'buy', 'sell', 'hold'
    price: float
    quantity: Optional[float] = None
    confidence: float = 0.0  # 信号置信度 (0-1)
    reason: str = ""  # 信号原因
    metadata: Dict = field(default_factory=dict)  # 额外信息
    
    def __post_init__(self):
        # 验证信号类型
        valid_types = ['buy', 'sell', 'hold']
        if self.signal_type not in valid_types:
            raise ValueError(f"无效的信号类型: {self.signal_type}，必须是 {valid_types} 之一")
        
        # 验证置信度
        if not 0 <= self.confidence <= 1:
            raise ValueError(f"置信度必须在 0 和 1 之间，当前为 {self.confidence}")


@dataclass
class Position:
    """持仓信息"""
    symbol: str
    quantity: float
    avg_price: float
    current_price: float
    timestamp: datetime
    
    @property
    def market_value(self) -> float:
        """当前市值"""
        return self.quantity * self.current_price
    
    @property
    def cost(self) -> float:
        """持仓成本"""
        return self.quantity * self.avg_price
    
    @property
    def pnl(self) -> float:
        """盈亏"""
        return self.market_value - self.cost
    
    @property
    def pnl_percent(self) -> float:
        """盈亏百分比"""
        if self.cost == 0:
            return 0.0
        return (self.pnl / self.cost) * 100


@dataclass
class BacktestResult:
    """回测结果"""
    strategy_name: str
    symbol: str
    start_date: datetime
    end_date: datetime
    
    # 性能指标
    initial_capital: float = 0.0
    final_capital: float = 0.0
    total_return: float = 0.0  # 总收益率
    annual_return: float = 0.0  # 年化收益率
    sharpe_ratio: float = 0.0  # 夏普比率
    max_drawdown: float = 0.0  # 最大回撤
    win_rate: float = 0.0  # 胜率
    
    # 交易统计
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    avg_win: float = 0.0  # 平均盈利
    avg_loss: float = 0.0  # 平均亏损
    profit_factor: float = 0.0  # 盈利因子
    
    # 持仓统计
    avg_holding_period: float = 0.0  # 平均持有天数
    max_consecutive_wins: int = 0  # 最大连续盈利
    max_consecutive_losses: int = 0  # 最大连续亏损
    
    # 数据
    equity_curve: pd.DataFrame = None  # 资产曲线
    trades: List[Dict] = field(default_factory=list)  # 交易记录
    signals: List[TradeSignal] = field(default_factory=list)  # 信号记录
    
    def summary(self) -> Dict:
        """生成性能摘要"""
        return {
            'strategy_name': self.strategy_name,
            'symbol': self.symbol,
            'period': f"{self.start_date.date()} 到 {self.end_date.date()}",
            'total_return': f"{self.total_return:.2%}",
            'annual_return': f"{self.annual_return:.2%}",
            'sharpe_ratio': f"{self.sharpe_ratio:.2f}",
            'max_drawdown': f"{self.max_drawdown:.2%}",
            'win_rate': f"{self.win_rate:.2%}",
            'total_trades': self.total_trades,
            'profit_factor': f"{self.profit_factor:.2f}",
        }


class BaseStrategy(ABC):
    """交易策略基类"""
    
    def __init__(self, name: str, config: Dict = None):
        """
        初始化策略
        
        Args:
            name: 策略名称
            config: 策略配置
        """
        self.name = name
        self.config = config or {}
        self.parameters = self.config.get('parameters', {})
        self.enabled = self.config.get('enabled', True)
        
        # 状态变量
        self.positions: Dict[str, Position] = {}
        self.cash = self.parameters.get('initial_capital', 100000.0)
        self.initial_capital = self.cash
        self.commission_rate = self.parameters.get('commission', 0.001)  # 默认0.1%
        self.slippage_rate = self.parameters.get('slippage', 0.001)  # 默认0.1%
        
        # 交易记录
        self.trade_history: List[Dict] = []
        self.signal_history: List[TradeSignal] = []
        
        # 性能指标
        self.equity_curve = []
        
        logger.info(f"策略 '{self.name}' 初始化完成")
    
    @abstractmethod
    def calculate_signals(self, data: pd.DataFrame) -> List[TradeSignal]:
        """
        计算交易信号
        
        Args:
            data: 股票数据
            
        Returns:
            List[TradeSignal]: 交易信号列表
        """
        pass
    
    def generate_signal(
        self, 
        symbol: str, 
        data: pd.DataFrame
    ) -> Optional[TradeSignal]:
        """
        生成单个交易信号（简化接口）
        
        Args:
            symbol: 股票代码
            data: 股票数据
            
        Returns:
            Optional[TradeSignal]: 交易信号
        """
        try:
            signals = self.calculate_signals(data)
            if signals:
                # 返回最新的信号
                return signals[-1]
        except Exception as e:
            logger.error(f"生成信号失败 {symbol}: {e}")
        
        return None
    
    def should_buy(self, symbol: str, data: pd.DataFrame) -> bool:
        """
        判断是否应该买入
        
        Args:
            symbol: 股票代码
            data: 股票数据
            
        Returns:
            bool: 是否应该买入
        """
        signal = self.generate_signal(symbol, data)
        return signal is not None and signal.signal_type == 'buy'
    
    def should_sell(self, symbol: str, data: pd.DataFrame) -> bool:
        """
        判断是否应该卖出
        
        Args:
            symbol: 股票代码
            data: 股票数据
            
        Returns:
            bool: 是否应该卖出
        """
        signal = self.generate_signal(symbol, data)
        return signal is not None and signal.signal_type == 'sell'
    
    def execute_trade(
        self, 
        signal: TradeSignal, 
        position: Optional[Position] = None
    ) -> Dict:
        """
        执行交易
        
        Args:
            signal: 交易信号
            position: 当前持仓（如果有）
            
        Returns:
            Dict: 交易结果
        """
        if not self.enabled:
            logger.warning(f"策略 '{self.name}' 已禁用，跳过交易")
            return {}
        
        trade_result = {
            'symbol': signal.signal_type,
            'timestamp': signal.timestamp,
            'signal_type': signal.signal_type,
            'signal_price': signal.price,
            'executed_price': 0.0,
            'quantity': 0,
            'commission': 0.0,
            'slippage': 0.0,
            'total_cost': 0.0,
            'success': False
        }
        
        try:
            # 计算实际执行价格（考虑滑点）
            if signal.signal_type == 'buy':
                executed_price = signal.price * (1 + self.slippage_rate)
            else:  # sell
                executed_price = signal.price * (1 - self.slippage_rate)
            
            # 确定交易数量
            if signal.signal_type == 'buy':
                if signal.quantity is None:
                    # 默认使用可用现金的50%
                    max_quantity = (self.cash * 0.5) / executed_price
                    quantity = max_quantity
                else:
                    quantity = signal.quantity
                
                # 检查资金是否足够
                cost = quantity * executed_price
                commission = cost * self.commission_rate
                total_cost = cost + commission
                
                if total_cost > self.cash:
                    logger.warning(f"资金不足，需要 {total_cost:.2f}，可用 {self.cash:.2f}")
                    return trade_result
                
                # 执行买入
                self.cash -= total_cost
                
                # 更新持仓
                if signal.symbol in self.positions:
                    # 加仓
                    old_pos = self.positions[signal.symbol]
                    total_quantity = old_pos.quantity + quantity
                    total_cost = old_pos.cost + cost
                    avg_price = total_cost / total_quantity
                    
                    self.positions[signal.symbol] = Position(
                        symbol=signal.symbol,
                        quantity=total_quantity,
                        avg_price=avg_price,
                        current_price=executed_price,
                        timestamp=signal.timestamp
                    )
                else:
                    # 新建持仓
                    self.positions[signal.symbol] = Position(
                        symbol=signal.symbol,
                        quantity=quantity,
                        avg_price=executed_price,
                        current_price=executed_price,
                        timestamp=signal.timestamp
                    )
                
                trade_result.update({
                    'executed_price': executed_price,
                    'quantity': quantity,
                    'commission': commission,
                    'slippage': executed_price - signal.price,
                    'total_cost': total_cost,
                    'success': True
                })
                
                logger.info(f"买入 {signal.symbol}: {quantity:.2f} 股 @ {executed_price:.2f}")
            
            elif signal.signal_type == 'sell':
                if signal.symbol not in self.positions:
                    logger.warning(f"没有 {signal.symbol} 的持仓，无法卖出")
                    return trade_result
                
                position = self.positions[signal.symbol]
                
                # 确定卖出数量
                if signal.quantity is None:
                    # 默认卖出全部
                    quantity = position.quantity
                else:
                    quantity = min(signal.quantity, position.quantity)
                
                # 执行卖出
                revenue = quantity * executed_price
                commission = revenue * self.commission_rate
                net_revenue = revenue - commission
                
                self.cash += net_revenue
                
                # 更新持仓
                if quantity == position.quantity:
                    # 清仓
                    del self.positions[signal.symbol]
                else:
                    # 减仓
                    self.positions[signal.symbol] = Position(
                        symbol=signal.symbol,
                        quantity=position.quantity - quantity,
                        avg_price=position.avg_price,  # 平均成本不变
                        current_price=executed_price,
                        timestamp=signal.timestamp
                    )
                
                # 计算盈亏
                cost = quantity * position.avg_price
                pnl = revenue - cost - commission
                
                trade_result.update({
                    'executed_price': executed_price,
                    'quantity': quantity,
                    'commission': commission,
                    'slippage': signal.price - executed_price,
                    'revenue': revenue,
                    'pnl': pnl,
                    'pnl_percent': (pnl / cost) * 100 if cost > 0 else 0,
                    'success': True
                })
                
                logger.info(f"卖出 {signal.symbol}: {quantity:.2f} 股 @ {executed_price:.2f}，盈亏: {pnl:.2f}")
            
            # 记录交易
            self.trade_history.append(trade_result)
            
            # 更新资产曲线
            self._update_equity_curve(signal.timestamp)
            
        except Exception as e:
            logger.error(f"执行交易失败: {e}")
        
        return trade_result
    
    def _update_equity_curve(self, timestamp: datetime):
        """更新资产曲线"""
        # 计算总资产
        total_equity = self.cash
        
        for position in self.positions.values():
            total_equity += position.market_value
        
        self.equity_curve.append({
            'timestamp': timestamp,
            'cash': self.cash,
            'positions_value': total_equity - self.cash,
            'total_equity': total_equity
        })
    
    def get_position(self, symbol: str) -> Optional[Position]:
        """获取持仓信息"""
        return self.positions.get(symbol)
    
    def get_all_positions(self) -> Dict[str, Position]:
        """获取所有持仓"""
        return self.positions.copy()
    
    def get_total_equity(self) -> float:
        """获取总资产"""
        total = self.cash
        for position in self.positions.values():
            total += position.market_value
        return total
    
    def get_portfolio_summary(self) -> Dict:
        """获取投资组合摘要"""
        total_equity = self.get_total_equity()
        
        summary = {
            'cash': self.cash,
            'cash_percent': (self.cash / total_equity) * 100 if total_equity > 0 else 0,
            'positions_value': total_equity - self.cash,
            'total_equity': total_equity,
            'total_return': ((total_equity - self.initial_capital) / self.initial_capital) * 100,
            'position_count': len(self.positions),
            'positions': {}
        }
        
        for symbol, position in self.positions.items():
            summary['positions'][symbol] = {
                'quantity': position.quantity,
                'avg_price': position.avg_price,
                'current_price': position.current_price,
                'market_value': position.market_value,
                'weight': (position.market_value / total_equity) * 100 if total_equity > 0 else 0,
                'pnl': position.pnl,
                'pnl_percent': position.pnl_percent
            }
        
        return summary
    
    def backtest(
        self, 
        data: pd.DataFrame,
        symbol: str,
        initial_capital: float = None
    ) -> BacktestResult:
        """
        策略回测
        
        Args:
            data: 历史数据
            symbol: 股票代码
            initial_capital: 初始资金
            
        Returns:
            BacktestResult: 回测结果
        """
        if initial_capital is not None:
            self.initial_capital = initial_capital
            self.cash = initial_capital
        
        # 重置状态
        self.positions.clear()
        self.trade_history.clear()
        self.signal_history.clear()
        self.equity_curve.clear()
        
        logger.info(f"开始回测策略 '{self.name}'，股票: {symbol}，初始资金: {self.initial_capital:.2f}")
        
        # 按时间顺序处理数据
        for i in range(len(data)):
            if i < 50:  # 跳过前50个数据点用于计算技术指标
                continue
            
            current_data = data.iloc[:i+1]
            current_date = current_data.index[-1]
            
            # 更新持仓的当前价格
            for position in self.positions.values():
                position.current_price = current_data['Close'].iloc[-1]
            
            # 计算信号
            signals = self.calculate_signals(current_data)
            
            if signals:
                latest_signal = signals[-1]
                latest_signal.timestamp = current_date
                self.signal_history.append(latest_signal)
                
                # 执行交易
                position = self.positions.get(symbol)
                self.execute_trade(latest_signal, position)
            
            # 每日更新资产曲线
            self._update_equity_curve(current_date)
        
        # 计算回测结果
        result = self._calculate_backtest_metrics(data, symbol)
        
        logger.info(f"回测完成，总收益率: {result.total_return:.2%}")
        return result
    
    def _calculate_backtest_metrics(
        self, 
        data: pd.DataFrame, 
        symbol: str
    ) -> BacktestResult:
        """计算回测指标"""
        if not self.equity_curve:
            return BacktestResult(
                strategy_name=self.name,
                symbol=symbol,
                start_date=data.index[0],
                end_date=data.index[-1]
            )
        
        # 创建资产曲线DataFrame
        equity_df = pd.DataFrame(self.equity_curve)
        equity_df.set_index('timestamp', inplace=True)
        
        # 计算收益率
        equity_series = equity_df['total_equity']
        returns = equity_series.pct_change().dropna()
        
        # 基本指标
        initial_capital = self.initial_capital
        final_capital = equity_series.iloc[-1]
        total_return = (final_capital - initial_capital) / initial_capital
        
        # 年化收益率
        days = (equity_df.index[-1] - equity_df.index[0]).days
        years = days / 365.25
        annual_return = (1 + total_return) ** (1 / years) - 1 if years > 0 else 0
        
        # 夏普比率（假设无风险利率为0）
        sharpe_ratio = np.sqrt(252) * returns.mean() / returns.std() if returns.std() > 0 else 0
        
        # 最大回撤
        cumulative_returns = (1 + returns).cumprod()
        running_max = cumulative_returns.expanding().max()
        drawdown = (cumulative_returns - running_max) / running_max
        max_drawdown = drawdown.min()
        
        # 交易统计
        winning_trades = [t for t in self.trade_history if t.get('pnl', 0) > 0]
        losing_trades = [t for t in self.trade_history if t.get('pnl', 0) <= 0]
        
        win_rate = len(winning_trades) / len(self.trade_history) if self.trade_history else 0
        avg_win = np.mean([t.get('pnl', 0) for t in winning_trades]) if winning_trades else 0
        avg_loss = np.mean([t.get('pnl', 0) for t in losing_trades]) if losing_trades else 0
        
        # 盈利因子
        total_profit = sum(t.get('pnl', 0) for t in winning_trades if t.get('pnl', 0) > 0)
        total_loss = abs(sum(t.get('pnl', 0) for t in losing_trades if t.get('pnl', 0) < 0))
        profit_factor = total_profit / total_loss if total_loss > 0 else 0
        
        # 创建回测结果
        result = BacktestResult(
            strategy_name=self.name,
            symbol=symbol,
            start_date=data.index[0],
            end_date=data.index[-1],
            initial_capital=initial_capital,
            final_capital=final_capital,
            total_return=total_return,
            annual_return=annual_return,
            sharpe_ratio=sharpe_ratio,
            max_drawdown=max_drawdown,
            win_rate=win_rate,
            total_trades=len(self.trade_history),
            winning_trades=len(winning_trades),
            losing_trades=len(losing_trades),
            avg_win=avg_win,
            avg_loss=avg_loss,
            profit_factor=profit_factor,
            equity_curve=equity_df,
            trades=self.trade_history,
            signals=self.signal_history
        )
        
        return result
    
    def save_state(self, filepath: str):
        """保存策略状态"""
        import pickle
        
        state = {
            'name': self.name,
            'config': self.config,
            'positions': self.positions,
            'cash': self.cash,
            'trade_history': self.trade_history,
            'signal_history': self.signal_history,
            'equity_curve': self.equity_curve
        }
        
        with open(filepath, 'wb') as f:
            pickle.dump(state, f)
        
        logger.info(f"策略状态已保存到: {filepath}")
    
    def load_state(self, filepath: str):
        """加载策略状态"""
        import pickle
        
        with open(filepath, 'rb') as f:
            state = pickle.load(f)
        
        self.name = state['name']
        self.config = state['config']
        self.positions = state['positions']
        self.cash = state['cash']
        self.trade_history = state['trade_history']
        self.signal_history = state['signal_history']
        self.equity_curve = state['equity_curve']
        
        logger.info(f"策略状态已从 {filepath} 加载")


# 使用示例
if __name__ == "__main__":
    import logging
    
    # 配置日志
    logging.basicConfig(level=logging.INFO)
    
    # 创建测试策略
    class TestStrategy(BaseStrategy):
        def calculate_signals(self, data: pd.DataFrame) -> List[TradeSignal]:
            """简单的测试策略：价格高于20日均线时买入，低于时卖出"""
            if len(data) < 20:
                return []
            
            current_price = data['Close'].iloc[-1]
            ma_20 = data['Close'].rolling(window=20).mean().iloc[-1]
            
            signal_type = 'hold'
            confidence = 0.5
            
            if current_price > ma_20 * 1.02:  # 价格高于均线2%
                signal_type = 'buy'
                confidence = 0.7
            elif current_price < ma_20 * 0.98:  # 价格低于均线2%
                signal_type = 'sell'
                confidence = 0.7
            
            if signal_type != 'hold':
                signal = TradeSignal(
                    symbol="TEST",
                    timestamp=data.index[-1],
                    signal_type=signal_type,
                    price=current_price,
                    confidence=confidence,
                    reason=f"价格 {current_price:.2f} vs 20日均线 {ma_20:.2f}"
                )
                return [signal]
            
            return []
    
    # 创建测试数据
    dates = pd.date_range('2024-01-01', periods=100, freq='D')
    test_data = pd.DataFrame({
        'Open': np.random.normal(100, 5, 100).cumsum(),
        'High': np.random.normal(105, 5, 100).cumsum(),
        'Low': np.random.normal(95, 5, 100).cumsum(),
        'Close': np.random.normal(100, 5, 100).cumsum(),
        'Volume': np.random.randint(1000000, 5000000, 100),
    }, index=dates)
    
    # 创建并测试策略
    strategy = TestStrategy(
        name="均线测试策略",
        config={
            'enabled': True,
            'parameters': {
                'initial_capital': 100000.0,
                'commission': 0.001,
                'slippage': 0.001
            }
        }
    )
    
    # 回测
    result = strategy.backtest(test_data, "TEST")
    
    print("\n回测结果:")
    for key, value in result.summary().items():
        print(f"{key}: {value}")
    
    print(f"\n交易记录 ({len(result.trades)} 笔):")
    for trade in result.trades[-5:]:  # 显示最后5笔交易
        print(f"  {trade['timestamp']}: {trade['signal_type']} {trade['quantity']:.2f} 股 @ {trade['executed_price']:.2f}")