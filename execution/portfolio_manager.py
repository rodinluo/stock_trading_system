#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
投资组合管理器
负责投资组合的跟踪、分析和再平衡
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple, Union, Any
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from enum import Enum
import json
import logging

logger = logging.getLogger(__name__)


class RebalanceMethod(Enum):
    """再平衡方法"""
    NONE = "none"                    # 不进行再平衡
    TIME_BASED = "time_based"        # 基于时间的再平衡
    THRESHOLD_BASED = "threshold_based"  # 基于阈值的再平衡
    OPTIMIZATION = "optimization"    # 优化再平衡


@dataclass
class PortfolioHolding:
    """投资组合持仓"""
    symbol: str
    quantity: float
    avg_price: float
    current_price: float
    last_updated: datetime = field(default_factory=datetime.now)
    
    # 衍生属性
    @property
    def cost(self) -> float:
        """持仓成本"""
        return self.quantity * self.avg_price
    
    @property
    def market_value(self) -> float:
        """当前市值"""
        return self.quantity * self.current_price
    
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
    
    @property
    def weight(self) -> float:
        """权重（需要在投资组合上下文中计算）"""
        return 0.0
    
    def update_price(self, new_price: float):
        """更新价格"""
        self.current_price = new_price
        self.last_updated = datetime.now()
    
    def to_dict(self) -> Dict:
        """转换为字典"""
        return {
            'symbol': self.symbol,
            'quantity': self.quantity,
            'avg_price': self.avg_price,
            'current_price': self.current_price,
            'cost': self.cost,
            'market_value': self.market_value,
            'pnl': self.pnl,
            'pnl_percent': self.pnl_percent,
            'last_updated': self.last_updated.isoformat()
        }


@dataclass
class PortfolioTarget:
    """投资组合目标配置"""
    symbol: str
    target_weight: float           # 目标权重 (0-1)
    min_weight: float = 0.0        # 最小权重
    max_weight: float = 1.0        # 最大权重
    enabled: bool = True           # 是否启用


class PortfolioManager:
    """投资组合管理器"""
    
    def __init__(self, config: Dict = None):
        """
        初始化投资组合管理器
        
        Args:
            config: 配置字典
        """
        self.config = config or {}
        
        # 投资组合状态
        self.cash: float = self.config.get('initial_cash', 100000.0)
        self.initial_capital: float = self.cash
        self.holdings: Dict[str, PortfolioHolding] = {}
        
        # 目标配置
        self.targets: Dict[str, PortfolioTarget] = {}
        self.default_target_weight = self.config.get('default_target_weight', 0.0)
        
        # 再平衡配置
        self.rebalance_method = RebalanceMethod(
            self.config.get('rebalance_method', 'threshold_based')
        )
        self.rebalance_threshold = self.config.get('rebalance_threshold', 0.05)  # 5%
        self.rebalance_frequency_days = self.config.get('rebalance_frequency_days', 30)
        self.last_rebalance_date: Optional[datetime] = None
        
        # 交易记录
        self.trade_history: List[Dict] = []
        self.performance_history: List[Dict] = []
        
        # 性能指标
        self.performance_metrics: Dict[str, Any] = {}
        
        logger.info(f"投资组合管理器初始化完成，初始资金: ¥{self.cash:,.2f}")
    
    @property
    def total_equity(self) -> float:
        """总资产（现金 + 持仓市值）"""
        positions_value = sum(h.market_value for h in self.holdings.values())
        return self.cash + positions_value
    
    @property
    def positions_value(self) -> float:
        """持仓总市值"""
        return sum(h.market_value for h in self.holdings.values())
    
    @property
    def total_return(self) -> float:
        """总收益率"""
        if self.initial_capital == 0:
            return 0.0
        return (self.total_equity - self.initial_capital) / self.initial_capital
    
    def add_holding(self, symbol: str, quantity: float, avg_price: float, current_price: float = None):
        """
        添加持仓
        
        Args:
            symbol: 股票代码
            quantity: 数量
            avg_price: 平均成本价
            current_price: 当前价格（默认为成本价）
        """
        if current_price is None:
            current_price = avg_price
        
        holding = PortfolioHolding(
            symbol=symbol,
            quantity=quantity,
            avg_price=avg_price,
            current_price=current_price
        )
        
        self.holdings[symbol] = holding
        logger.info(f"添加持仓: {symbol} {quantity}股 @ {avg_price:.2f}")
    
    def update_holding_price(self, symbol: str, new_price: float):
        """
        更新持仓价格
        
        Args:
            symbol: 股票代码
            new_price: 新价格
        """
        if symbol in self.holdings:
            self.holdings[symbol].update_price(new_price)
        else:
            logger.warning(f"持仓不存在: {symbol}")
    
    def update_prices(self, price_updates: Dict[str, float]):
        """
        批量更新价格
        
        Args:
            price_updates: 价格更新字典 {symbol: price}
        """
        for symbol, price in price_updates.items():
            self.update_holding_price(symbol, price)
    
    def buy(self, symbol: str, quantity: float, price: float, commission: float = 0.0) -> bool:
        """
        买入股票
        
        Args:
            symbol: 股票代码
            quantity: 数量
            price: 价格
            commission: 手续费
            
        Returns:
            bool: 是否成功
        """
        total_cost = quantity * price + commission
        
        # 检查资金是否足够
        if total_cost > self.cash:
            logger.warning(f"资金不足: 需要 ¥{total_cost:,.2f}, 可用 ¥{self.cash:,.2f}")
            return False
        
        try:
            # 更新现金
            self.cash -= total_cost
            
            # 更新或添加持仓
            if symbol in self.holdings:
                # 计算新的平均成本
                old_holding = self.holdings[symbol]
                total_quantity = old_holding.quantity + quantity
                total_cost_value = old_holding.cost + (quantity * price)
                new_avg_price = total_cost_value / total_quantity
                
                # 更新持仓
                self.holdings[symbol].quantity = total_quantity
                self.holdings[symbol].avg_price = new_avg_price
                self.holdings[symbol].current_price = price
            else:
                # 新建持仓
                self.add_holding(symbol, quantity, price, price)
            
            # 记录交易
            trade_record = {
                'timestamp': datetime.now().isoformat(),
                'action': 'buy',
                'symbol': symbol,
                'quantity': quantity,
                'price': price,
                'commission': commission,
                'total_cost': total_cost,
                'cash_after': self.cash,
                'equity_after': self.total_equity
            }
            self.trade_history.append(trade_record)
            
            logger.info(f"买入: {symbol} {quantity}股 @ {price:.2f}, 成本: ¥{total_cost:,.2f}")
            return True
            
        except Exception as e:
            logger.error(f"买入失败: {e}")
            # 回滚现金变化
            self.cash += total_cost
            return False
    
    def sell(self, symbol: str, quantity: float, price: float, commission: float = 0.0) -> bool:
        """
        卖出股票
        
        Args:
            symbol: 股票代码
            quantity: 数量
            price: 价格
            commission: 手续费
            
        Returns:
            bool: 是否成功
        """
        if symbol not in self.holdings:
            logger.warning(f"持仓不存在: {symbol}")
            return False
        
        holding = self.holdings[symbol]
        
        # 检查数量是否足够
        if quantity > holding.quantity:
            logger.warning(f"持仓不足: 需要 {quantity}股, 持有 {holding.quantity}股")
            return False
        
        try:
            # 计算收入和净收入
            revenue = quantity * price
            net_revenue = revenue - commission
            
            # 更新现金
            self.cash += net_revenue
            
            # 计算盈亏
            cost_of_sale = quantity * holding.avg_price
            pnl = revenue - cost_of_sale - commission
            
            # 更新持仓
            if abs(holding.quantity - quantity) < 1e-6:  # 全部卖出
                del self.holdings[symbol]
            else:
                holding.quantity -= quantity
            
            # 记录交易
            trade_record = {
                'timestamp': datetime.now().isoformat(),
                'action': 'sell',
                'symbol': symbol,
                'quantity': quantity,
                'price': price,
                'commission': commission,
                'revenue': revenue,
                'net_revenue': net_revenue,
                'pnl': pnl,
                'pnl_percent': (pnl / cost_of_sale) * 100 if cost_of_sale > 0 else 0,
                'cash_after': self.cash,
                'equity_after': self.total_equity
            }
            self.trade_history.append(trade_record)
            
            logger.info(f"卖出: {symbol} {quantity}股 @ {price:.2f}, 盈亏: ¥{pnl:,.2f}")
            return True
            
        except Exception as e:
            logger.error(f"卖出失败: {e}")
            return False
    
    def set_target(self, symbol: str, target_weight: float, min_weight: float = 0.0, max_weight: float = 1.0):
        """
        设置目标配置
        
        Args:
            symbol: 股票代码
            target_weight: 目标权重 (0-1)
            min_weight: 最小权重
            max_weight: 最大权重
        """
        target = PortfolioTarget(
            symbol=symbol,
            target_weight=target_weight,
            min_weight=min_weight,
            max_weight=max_weight
        )
        
        self.targets[symbol] = target
        logger.info(f"设置目标: {symbol} 目标权重: {target_weight:.1%}, 范围: [{min_weight:.1%}, {max_weight:.1%}]")
    
    def get_current_weights(self) -> Dict[str, float]:
        """
        获取当前权重
        
        Returns:
            Dict: 当前权重 {symbol: weight}
        """
        total_equity = self.total_equity
        if total_equity == 0:
            return {}
        
        weights = {}
        for symbol, holding in self.holdings.items():
            weight = holding.market_value / total_equity
            weights[symbol] = weight
        
        # 现金权重
        cash_weight = self.cash / total_equity
        weights['CASH'] = cash_weight
        
        return weights
    
    def get_target_weights(self) -> Dict[str, float]:
        """
        获取目标权重
        
        Returns:
            Dict: 目标权重 {symbol: weight}
        """
        target_weights = {}
        
        # 计算已分配的目标权重
        allocated_weight = sum(t.target_weight for t in self.targets.values() if t.enabled)
        
        if allocated_weight > 1.0:
            logger.warning(f"目标权重总和 {allocated_weight:.1%} 超过100%，将进行归一化")
            # 归一化
            for symbol, target in self.targets.items():
                if target.enabled:
                    target_weights[symbol] = target.target_weight / allocated_weight
        else:
            for symbol, target in self.targets.items():
                if target.enabled:
                    target_weights[symbol] = target.target_weight
        
        # 现金权重 = 1 - 股票权重总和
        stock_weight_sum = sum(target_weights.values())
        target_weights['CASH'] = max(0.0, 1.0 - stock_weight_sum)
        
        return target_weights
    
    def check_rebalance_needed(self) -> Tuple[bool, Dict[str, Dict]]:
        """
        检查是否需要再平衡
        
        Returns:
            Tuple: (是否需要再平衡, 调整详情)
        """
        current_weights = self.get_current_weights()
        target_weights = self.get_target_weights()
        
        adjustments = {}
        needs_rebalance = False
        
        # 检查所有标的的权重偏差
        for symbol in set(list(current_weights.keys()) + list(target_weights.keys())):
            current_weight = current_weights.get(symbol, 0.0)
            target_weight = target_weights.get(symbol, 0.0)
            
            weight_diff = current_weight - target_weight
            abs_diff = abs(weight_diff)
            
            # 检查是否超过阈值
            if abs_diff > self.rebalance_threshold:
                needs_rebalance = True
                
                adjustments[symbol] = {
                    'current_weight': current_weight,
                    'target_weight': target_weight,
                    'weight_diff': weight_diff,
                    'abs_diff': abs_diff,
                    'exceeds_threshold': True
                }
            else:
                adjustments[symbol] = {
                    'current_weight': current_weight,
                    'target_weight': target_weight,
                    'weight_diff': weight_diff,
                    'abs_diff': abs_diff,
                    'exceeds_threshold': False
                }
        
        # 检查时间再平衡
        if self.rebalance_method == RebalanceMethod.TIME_BASED:
            if self.last_rebalance_date is None:
                needs_rebalance = True
            else:
                days_since_rebalance = (datetime.now() - self.last_rebalance_date).days
                if days_since_rebalance >= self.rebalance_frequency_days:
                    needs_rebalance = True
                    adjustments['time_based'] = {
                        'days_since_rebalance': days_since_rebalance,
                        'rebalance_frequency': self.rebalance_frequency_days
                    }
        
        return needs_rebalance, adjustments
    
    def calculate_rebalance_trades(self) -> List[Dict]:
        """
        计算再平衡交易
        
        Returns:
            List[Dict]: 交易建议列表
        """
        current_weights = self.get_current_weights()
        target_weights = self.get_target_weights()
        total_equity = self.total_equity
        
        trades = []
        
        for symbol in set(list(current_weights.keys()) + list(target_weights.keys())):
            current_weight = current_weights.get(symbol, 0.0)
            target_weight = target_weights.get(symbol, 0.0)
            
            weight_diff = current_weight - target_weight
            value_diff = total_equity * weight_diff
            
            # 忽略小的调整
            if abs(value_diff) < 100:  # 小于100元忽略
                continue
            
            if symbol == 'CASH':
                # 现金调整：买入或卖出股票来调整现金比例
                # 在实际操作中，现金调整通过股票交易实现
                continue
            
            # 确定交易方向和数量
            if weight_diff > 0:  # 当前权重过高，需要卖出
                action = 'sell'
                # 使用当前价格计算数量
                if symbol in self.holdings:
                    current_price = self.holdings[symbol].current_price
                    if current_price > 0:
                        quantity = abs(value_diff) / current_price
                    else:
                        continue
                else:
                    continue
            else:  # 当前权重过低，需要买入
                action = 'buy'
                # 使用目标价格估算（这里使用当前价格）
                if symbol in self.holdings:
                    current_price = self.holdings[symbol].current_price
                else:
                    # 如果没有持仓，使用最近的市场价格估计
                    # 这里简化处理，使用100作为估计价格
                    current_price = 100.0
                
                if current_price > 0:
                    quantity = abs(value_diff) / current_price
                else:
                    continue
            
            trade = {
                'symbol': symbol,
                'action': action,
                'target_weight': target_weight,
                'current_weight': current_weight,
                'weight_diff': weight_diff,
                'value_diff': value_diff,
                'estimated_quantity': quantity,
                'estimated_price': current_price,
                'estimated_value': abs(value_diff)
            }
            
            trades.append(trade)
        
        # 按调整价值排序（从大到小）
        trades.sort(key=lambda x: abs(x['value_diff']), reverse=True)
        
        return trades
    
    def rebalance(self, max_trades: int = 10, dry_run: bool = True) -> Dict:
        """
        执行再平衡
        
        Args:
            max_trades: 最大交易数量
            dry_run: 模拟运行（不实际执行交易）
            
        Returns:
            Dict: 再平衡结果
        """
        logger.info(f"开始再平衡 (dry_run: {dry_run})")
        
        # 检查是否需要再平衡
        needs_rebalance, adjustments = self.check_rebalance_needed()
        
        if not needs_rebalance:
            return {
                'rebalanced': False,
                'reason': '不需要再平衡',
                'adjustments': adjustments
            }
        
        # 计算交易建议
        suggested_trades = self.calculate_rebalance_trades()
        
        # 限制交易数量
        if len(suggested_trades) > max_trades:
            suggested_trades = suggested_trades[:max_trades]
            logger.info(f"限制交易数量为 {max_trades}")
        
        # 执行或模拟交易
        executed_trades = []
        simulated_trades = []
        
        for trade in suggested_trades:
            if dry_run:
                simulated_trades.append(trade)
            else:
                # 实际执行交易
                # 注意：这里简化处理，实际应用中需要更复杂的执行逻辑
                success = True
                if trade['action'] == 'buy':
                    # 这里需要实际的市场价格和执行逻辑
                    pass
                elif trade['action'] == 'sell':
                    # 这里需要实际的市场价格和执行逻辑
                    pass
                
                if success:
                    executed_trades.append(trade)
        
        # 更新再平衡日期
        if not dry_run and executed_trades:
            self.last_rebalance_date = datetime.now()
        
        result = {
            'rebalanced': len(executed_trades) > 0 or len(simulated_trades) > 0,
            'dry_run': dry_run,
            'needs_rebalance': needs_rebalance,
            'adjustments': adjustments,
            'suggested_trades_count': len(suggested_trades),
            'executed_trades_count': len(executed_trades),
            'simulated_trades_count': len(simulated_trades),
            'executed_trades': executed_trades,
            'simulated_trades': simulated_trades,
            'portfolio_before': self.get_portfolio_summary(),
            'timestamp': datetime.now().isoformat()
        }
        
        if not dry_run:
            result['portfolio_after'] = self.get_portfolio_summary()
        
        logger.info(f"再平衡完成: {len(executed_trades) if not dry_run else len(simulated_trades)} 笔交易")
        return result
    
    def calculate_performance_metrics(self, benchmark_returns: List[float] = None) -> Dict:
        """
        计算性能指标
        
        Args:
            benchmark_returns: 基准收益率列表
            
        Returns:
            Dict: 性能指标
        """
        if not self.performance_history:
            return {}
        
        # 转换为DataFrame以便计算
        perf_df = pd.DataFrame(self.performance_history)
        perf_df['date'] = pd.to_datetime(perf_df['timestamp'])
        perf_df.set_index('date', inplace=True)
        
        # 计算日收益率
        perf_df['daily_return'] = perf_df['total_equity'].pct_change()
        
        # 基本指标
        initial_equity = perf_df['total_equity'].iloc[0]
        final_equity = perf_df['total_equity'].iloc[-1]
        total_return = (final_equity - initial_equity) / initial_equity
        
        # 年化收益率
        days = (perf_df.index[-1] - perf_df.index[0]).days
        years = days / 365.25
        annual_return = (1 + total_return) ** (1 / years) - 1 if years > 0 else 0
        
        # 波动率
        daily_returns = perf_df['daily_return'].dropna()
        volatility = daily_returns.std() * np.sqrt(252) if len(daily_returns) > 1 else 0
        
        # 夏普比率（假设无风险利率为0）
        sharpe_ratio = np.sqrt(252) * daily_returns.mean() / daily_returns.std() if daily_returns.std() > 0 else 0
        
        # 最大回撤
        cumulative_returns = (1 + daily_returns).cumprod()
        running_max = cumulative_returns.expanding().max()
        drawdown = (cumulative_returns - running_max) / running_max
        max_drawdown = drawdown.min()
        
        # 索提诺比率（只考虑下行风险）
        downside_returns = daily_returns[daily_returns < 0]
        downside_std = downside_returns.std() * np.sqrt(252) if len(downside_returns) > 1 else 0
        sortino_ratio = np.sqrt(252) * daily_returns.mean() / downside_std if downside_std > 0 else 0
        
        # Alpha和Beta（如果有基准）
        alpha = None
        beta = None
        if benchmark_returns and len(benchmark_returns) == len(daily_returns):
            try:
                benchmark_series = pd.Series(benchmark_returns, index=daily_returns.index)
                
                # 计算协方差和方差
                covariance = daily_returns.cov(benchmark_series)
                benchmark_variance = benchmark_series.var()
                
                beta = covariance / benchmark_variance if benchmark_variance > 0 else 0
                
                # 计算Alpha（简化版）
                benchmark_return = (1 + benchmark_series).prod() - 1
                alpha = total_return - (beta * benchmark_return)
                
            except Exception as e:
                logger.warning(f"计算Alpha/Beta失败: {e}")
        
        metrics = {
            'total_return': total_return,
            'annual_return': annual_return,
            'volatility': volatility,
            'sharpe_ratio': sharpe_ratio,
            'sortino_ratio': sortino_ratio,
            'max_drawdown': max_drawdown,
            'calmar_ratio': annual_return / abs(max_drawdown) if max_drawdown != 0 else 0,
            'win_rate': (daily_returns > 0).sum() / len(daily_returns) if len(daily_returns) > 0 else 0,
            'avg_win': daily_returns[daily_returns > 0].mean() if (daily_returns > 0).sum() > 0 else 0,
            'avg_loss': daily_returns[daily_returns < 0].mean() if (daily_returns < 0).sum() > 0 else 0,
            'profit_factor': abs(daily_returns[daily_returns > 0].sum() / daily_returns[daily_returns < 0].sum()) if daily_returns[daily_returns < 0].sum() != 0 else 0,
            'alpha': alpha,
            'beta': beta,
            'period_days': days,
            'initial_equity': initial_equity,
            'final_equity': final_equity
        }
        
        self.performance_metrics = metrics
        return metrics
    
    def record_performance_snapshot(self):
        """记录性能快照"""
        snapshot = {
            'timestamp': datetime.now().isoformat(),
            'cash': self.cash,
            'positions_value': self.positions_value,
            'total_equity': self.total_equity,
            'total_return': self.total_return,
            'holdings_count': len(self.holdings)
        }
        
        # 添加持仓详情
        holdings_detail = {}
        for symbol, holding in self.holdings.items():
            holdings_detail[symbol] = holding.to_dict()
        
        snapshot['holdings_detail'] = holdings_detail
        self.performance_history.append(snapshot)
        
        # 限制历史记录大小
        max_history = 1000
        if len(self.performance_history) > max_history:
            self.performance_history = self.performance_history[-max_history:]
    
    def get_portfolio_summary(self) -> Dict:
        """获取投资组合摘要"""
        weights = self.get_current_weights()
        
        summary = {
            'cash': self.cash,
            'positions_value': self.positions_value,
            'total_equity': self.total_equity,
            'total_return': self.total_return,
            'holdings_count': len(self.holdings),
            'weights': weights,
            'holdings': {},
            'performance_metrics': self.performance_metrics.copy()
        }
        
        # 添加持仓详情
        for symbol, holding in self.holdings.items():
            holding_dict = holding.to_dict()
            holding_dict['weight'] = weights.get(symbol, 0.0)
            summary['holdings'][symbol] = holding_dict
        
        return summary
    
    def save_portfolio(self, filepath: str):
        """保存投资组合状态"""
        try:
            portfolio_data = {
                'cash': self.cash,
                'initial_capital': self.initial_capital,
                'holdings': {symbol: holding.to_dict() for symbol, holding in self.holdings.items()},
                'targets': {symbol: target.__dict__ for symbol, target in self.targets.items()},
                'trade_history': self.trade_history[-1000:],  # 保存最近1000条交易记录
                'performance_history': self.performance_history[-500:],  # 保存最近500条性能记录
                'last_rebalance_date': self.last_rebalance_date.isoformat() if self.last_rebalance_date else None,
                'saved_at': datetime.now().isoformat(),
                'config': self.config
            }
            
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(portfolio_data, f, indent=2, ensure_ascii=False, default=str)
            
            logger.info(f"投资组合已保存到: {filepath}")
            
        except Exception as e:
            logger.error(f"保存投资组合失败: {e}")
    
    def load_portfolio(self, filepath: str):
        """加载投资组合状态"""
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                portfolio_data = json.load(f)
            
            # 清空当前状态
            self.holdings.clear()
            self.targets.clear()
            self.trade_history.clear()
            self.performance_history.clear()
            
            # 加载基本数据
            self.cash = portfolio_data.get('cash', 0.0)
            self.initial_capital = portfolio_data.get('initial_capital', self.cash)
            
            # 加载持仓
            holdings_data = portfolio_data.get('holdings', {})
            for symbol, holding_data in holdings_data.items():
                holding = PortfolioHolding(
                    symbol=symbol,
                    quantity=holding_data.get('quantity', 0),
                    avg_price=holding_data.get('avg_price', 0),
                    current_price=holding_data.get('current_price', 0),
                    last_updated=datetime.fromisoformat(holding_data.get('last_updated', datetime.now().isoformat()))
                )
                self.holdings[symbol] = holding
            
            # 加载目标配置
            targets_data = portfolio_data.get('targets', {})
            for symbol, target_data in targets_data.items():
                target = PortfolioTarget(
                    symbol=symbol,
                    target_weight=target_data.get('target_weight', 0.0),
                    min_weight=target_data.get('min_weight', 0.0),
                    max_weight=target_data.get('max_weight', 1.0),
                    enabled=target_data.get('enabled', True)
                )
                self.targets[symbol] = target
            
            # 加载历史记录
            self.trade_history = portfolio_data.get('trade_history', [])
            self.performance_history = portfolio_data.get('performance_history', [])
            
            # 加载再平衡日期
            last_rebalance_str = portfolio_data.get('last_rebalance_date')
            if last_rebalance_str:
                self.last_rebalance_date = datetime.fromisoformat(last_rebalance_str)
            
            logger.info(f"从 {filepath} 加载投资组合: {len(self.holdings)} 个持仓, ¥{self.total_equity:,.2f} 总资产")
            
        except Exception as e:
            logger.error(f"加载投资组合失败: {e}")


# 使用示例
if __name__ == "__main__":
    import logging
    
    # 配置日志
    logging.basicConfig(level=logging.INFO)
    
    print("="*50)
    print("投资组合管理器测试")
    print("="*50)
    
    # 创建投资组合管理器
    portfolio = PortfolioManager({
        'initial_cash': 200000.0,
        'rebalance_method': 'threshold_based',
        'rebalance_threshold': 0.05,  # 5%
        'rebalance_frequency_days': 30
    })
    
    # 添加初始持仓
    portfolio.add_holding("AAPL", 100, 170.0, 175.0)
    portfolio.add_holding("GOOGL", 50, 140.0, 145.0)
    portfolio.add_holding("MSFT", 80, 330.0, 340.0)
    
    print(f"初始投资组合:")
    print(f"  现金: ¥{portfolio.cash:,.2f}")
    print(f"  持仓价值: ¥{portfolio.positions_value:,.2f}")
    print(f"  总资产: ¥{portfolio.total_equity:,.2f}")
    print(f"  总收益率: {portfolio.total_return:.2%}")
    
    # 设置目标配置
    portfolio.set_target("AAPL", 0.3, min_weight=0.2, max_weight=0.4)
    portfolio.set_target("GOOGL", 0.25, min_weight=0.15, max_weight=0.35)
    portfolio.set_target("MSFT", 0.25, min_weight=0.15, max_weight=0.35)
    # 现金将自动设置为 1 - 0.3 - 0.25 - 0.25 = 0.2 (20%)
    
    # 获取当前权重
    current_weights = portfolio.get_current_weights()
    print("\n当前权重:")
    for symbol, weight in current_weights.items():
        print(f"  {symbol:10}: {weight:.2%}")
    
    # 获取目标权重
    target_weights = portfolio.get_target_weights()
    print("\n目标权重:")
    for symbol, weight in target_weights.items():
        print(f"  {symbol:10}: {weight:.2%}")
    
    # 检查是否需要再平衡
    needs_rebalance, adjustments = portfolio.check_rebalance_needed()
    print(f"\n需要再平衡: {needs_rebalance}")
    
    if needs_rebalance:
        print("权重调整详情:")
        for symbol, adj in adjustments.items():
            if adj.get('exceeds_threshold', False):
                print(f"  {symbol:10}: {adj['current_weight']:.2%} → {adj['target_weight']:.2%} "
                      f"(偏差: {adj['weight_diff']:+.2%})")
    
    # 计算再平衡交易
    rebalance_trades = portfolio.calculate_rebalance_trades()
    print(f"\n再平衡交易建议 ({len(rebalance_trades)} 笔):")
    for trade in rebalance_trades[:5]:  # 显示前5笔
        print(f"  {trade['symbol']:10}: {trade['action']:4} {trade['estimated_quantity']:.0f}股 "
              f"(价值: ¥{trade['estimated_value']:,.2f})")
    
    # 模拟再平衡
    print("\n模拟再平衡...")
    rebalance_result = portfolio.rebalance(max_trades=5, dry_run=True)
    
    print(f"再平衡结果:")
    print(f"  执行再平衡: {rebalance_result['rebalanced']}")
    print(f"  建议交易数: {rebalance_result['suggested_trades_count']}")
    print(f"  模拟交易数: {rebalance_result['simulated_trades_count']}")
    
    # 记录性能快照
    portfolio.record_performance_snapshot()
    
    # 模拟价格变化
    print("\n模拟价格变化...")
    portfolio.update_prices({
        "AAPL": 180.0,
        "GOOGL": 150.0,
        "MSFT": 350.0
    })
    
    portfolio.record_performance_snapshot()
    
    # 计算性能指标
    metrics = portfolio.calculate_performance_metrics()
    print("\n性能指标:")
    for key, value in metrics.items():
        if isinstance(value, float):
            if 'return' in key or 'ratio' in key or 'rate' in key:
                print(f"  {key:20}: {value:.4f}")
            else:
                print(f"  {key:20}: {value:,.2f}")
        else:
            print(f"  {key:20}: {value}")
    
    # 获取投资组合摘要
    summary = portfolio.get_portfolio_summary()
    print(f"\n投资组合摘要:")
    print(f"  现金: ¥{summary['cash']:,.2f}")
    print(f"  持仓价值: ¥{summary['positions_value']:,.2f}")
    print(f"  总资产: ¥{summary['total_equity']:,.2f}")
    print(f"  持仓数量: {summary['holdings_count']}")
    
    print("\n持仓详情:")
    for symbol, holding in summary['holdings'].items():
        print(f"  {symbol:10}: {holding['quantity']:.0f}股, "
              f"成本: ¥{holding['cost']:,.2f}, "
              f"市值: ¥{holding['market_value']:,.2f}, "
              f"盈亏: ¥{holding['pnl']:,.2f} ({holding['pnl_percent']:.1f}%)")
    
    # 测试买入和卖出
    print("\n测试交易操作...")
    
    # 买入
    success = portfolio.buy("TSLA", 10, 200.0, commission=20.0)
    print(f"买入TSLA: {'成功' if success else '失败'}")
    
    # 卖出
    success = portfolio.sell("AAPL", 20, 180.0, commission=18.0)
    print(f"卖出AAPL: {'成功' if success else '失败'}")
    
    print(f"\n交易后现金: ¥{portfolio.cash:,.2f}")
    print(f"交易后总资产: ¥{portfolio.total_equity:,.2f}")
    
    # 测试保存和加载
    print("\n测试保存和加载...")
    portfolio.save_portfolio("test_portfolio.json")
    
    # 创建新的投资组合管理器并加载
    new_portfolio = PortfolioManager()
    new_portfolio.load_portfolio("test_portfolio.json")
    
    new_summary = new_portfolio.get_portfolio_summary()
    print(f"加载后总资产: ¥{new_summary['total_equity']:,.2f}")
    print(f"加载后持仓数量: {new_summary['holdings_count']}")
    
    # 清理
    import os
    if os.path.exists("test_portfolio.json"):
        os.remove("test_portfolio.json")
        print("测试文件已清理")