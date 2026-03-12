#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
风险管理器
负责交易风险控制、仓位管理和合规检查
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple, Union, Any
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from enum import Enum
import logging

logger = logging.getLogger(__name__)


class RiskLevel(Enum):
    """风险等级"""
    LOW = "low"              # 低风险
    MEDIUM = "medium"        # 中等风险
    HIGH = "high"            # 高风险
    CRITICAL = "critical"    # 临界风险


class RiskCheckResult:
    """风险检查结果"""
    
    def __init__(self, passed: bool, risk_level: RiskLevel = RiskLevel.LOW, 
                 reasons: List[str] = None, details: Dict = None):
        """
        初始化风险检查结果
        
        Args:
            passed: 是否通过检查
            risk_level: 风险等级
            reasons: 原因列表
            details: 详细信息
        """
        self.passed = passed
        self.risk_level = risk_level
        self.reasons = reasons or []
        self.details = details or {}
        self.timestamp = datetime.now()
    
    def add_reason(self, reason: str):
        """添加原因"""
        self.reasons.append(reason)
    
    def add_detail(self, key: str, value: Any):
        """添加详细信息"""
        self.details[key] = value
    
    def to_dict(self) -> Dict:
        """转换为字典"""
        return {
            'passed': self.passed,
            'risk_level': self.risk_level.value,
            'reasons': self.reasons,
            'details': self.details,
            'timestamp': self.timestamp.isoformat()
        }
    
    def __str__(self) -> str:
        """字符串表示"""
        status = "通过" if self.passed else "拒绝"
        return f"风险检查: {status} (风险等级: {self.risk_level.value})"


@dataclass
class PositionLimit:
    """仓位限制"""
    symbol: str
    max_position_value: float = 0.0        # 最大持仓价值
    max_position_percent: float = 0.0      # 最大持仓百分比
    max_order_value: float = 0.0          # 最大单笔订单价值
    max_order_percent: float = 0.0        # 最大单笔订单百分比
    max_daily_trades: int = 0             # 最大每日交易次数
    max_daily_volume: float = 0.0         # 最大每日交易量
    enabled: bool = True                  # 是否启用


@dataclass
class PortfolioLimit:
    """投资组合限制"""
    max_total_value: float = 0.0          # 最大总资产
    max_drawdown: float = 0.0             # 最大回撤限制
    max_consecutive_losses: int = 0       # 最大连续亏损次数
    max_daily_loss: float = 0.0           # 最大每日亏损
    max_position_concentration: float = 0.0  # 最大单只股票集中度
    min_diversification: int = 0          # 最小分散度（持仓股票数量）


class RiskManager:
    """风险管理器"""
    
    def __init__(self, config: Dict = None):
        """
        初始化风险管理器
        
        Args:
            config: 配置字典
        """
        self.config = config or {}
        
        # 风险参数
        self.default_limits = {
            'max_position_value': self.config.get('max_position_value', 100000.0),
            'max_position_percent': self.config.get('max_position_percent', 0.1),  # 10%
            'max_order_value': self.config.get('max_order_value', 50000.0),
            'max_order_percent': self.config.get('max_order_percent', 0.05),      # 5%
            'max_daily_trades': self.config.get('max_daily_trades', 20),
            'max_daily_volume': self.config.get('max_daily_volume', 500000.0),
            'max_total_value': self.config.get('max_total_value', 1000000.0),
            'max_drawdown': self.config.get('max_drawdown', 0.2),                 # 20%
            'max_consecutive_losses': self.config.get('max_consecutive_losses', 5),
            'max_daily_loss': self.config.get('max_daily_loss', 0.05),           # 5%
            'max_position_concentration': self.config.get('max_position_concentration', 0.3),  # 30%
            'min_diversification': self.config.get('min_diversification', 3),
            'stop_loss_percent': self.config.get('stop_loss_percent', 0.08),     # 8%
            'take_profit_percent': self.config.get('take_profit_percent', 0.15),  # 15%
            'var_confidence_level': self.config.get('var_confidence_level', 0.95),  # VaR置信水平
            'var_time_horizon': self.config.get('var_time_horizon', 1),          # VaR时间窗口（天）
        }
        
        # 特定股票的限制
        self.position_limits: Dict[str, PositionLimit] = {}
        
        # 投资组合限制
        self.portfolio_limit = PortfolioLimit(
            max_total_value=self.default_limits['max_total_value'],
            max_drawdown=self.default_limits['max_drawdown'],
            max_consecutive_losses=self.default_limits['max_consecutive_losses'],
            max_daily_loss=self.default_limits['max_daily_loss'],
            max_position_concentration=self.default_limits['max_position_concentration'],
            min_diversification=self.default_limits['min_diversification']
        )
        
        # 风险历史记录
        self.risk_history: List[Dict] = []
        self.trade_history: List[Dict] = []
        
        # 风险指标
        self.risk_metrics: Dict[str, Any] = {}
        
        # 统计信息
        self.stats = {
            'total_checks': 0,
            'passed_checks': 0,
            'failed_checks': 0,
            'high_risk_checks': 0,
            'critical_risk_checks': 0
        }
        
        logger.info("风险管理器初始化完成")
    
    def set_position_limit(self, symbol: str, limit: PositionLimit):
        """
        设置特定股票的仓位限制
        
        Args:
            symbol: 股票代码
            limit: 仓位限制
        """
        self.position_limits[symbol] = limit
        logger.info(f"设置 {symbol} 的仓位限制")
    
    def get_position_limit(self, symbol: str) -> PositionLimit:
        """
        获取特定股票的仓位限制
        
        Args:
            symbol: 股票代码
            
        Returns:
            PositionLimit: 仓位限制
        """
        if symbol in self.position_limits:
            return self.position_limits[symbol]
        
        # 返回默认限制
        return PositionLimit(
            symbol=symbol,
            max_position_value=self.default_limits['max_position_value'],
            max_position_percent=self.default_limits['max_position_percent'],
            max_order_value=self.default_limits['max_order_value'],
            max_order_percent=self.default_limits['max_order_percent'],
            max_daily_trades=self.default_limits['max_daily_trades'],
            max_daily_volume=self.default_limits['max_daily_volume']
        )
    
    def check_order(
        self,
        symbol: str,
        order_type: str,
        side: str,
        quantity: float,
        price: float,
        portfolio_value: float,
        current_positions: Dict[str, Dict],
        daily_stats: Dict[str, Any]
    ) -> RiskCheckResult:
        """
        检查订单风险
        
        Args:
            symbol: 股票代码
            order_type: 订单类型
            side: 订单方向 ('buy' 或 'sell')
            quantity: 订单数量
            price: 订单价格
            portfolio_value: 投资组合总价值
            current_positions: 当前持仓 {symbol: {'quantity': q, 'avg_price': p, 'current_price': cp}}
            daily_stats: 每日统计 {'trades_count': n, 'volume': v, 'pnl': pnl}
            
        Returns:
            RiskCheckResult: 风险检查结果
        """
        self.stats['total_checks'] += 1
        
        result = RiskCheckResult(passed=True, risk_level=RiskLevel.LOW)
        order_value = quantity * price
        
        # 记录检查详情
        result.add_detail('symbol', symbol)
        result.add_detail('order_type', order_type)
        result.add_detail('side', side)
        result.add_detail('quantity', quantity)
        result.add_detail('price', price)
        result.add_detail('order_value', order_value)
        result.add_detail('portfolio_value', portfolio_value)
        
        logger.info(f"风险检查: {symbol} {side} {quantity}股 @ {price:.2f} (价值: {order_value:.2f})")
        
        try:
            # 1. 检查订单价值限制
            limit = self.get_position_limit(symbol)
            
            # 最大单笔订单价值
            if limit.max_order_value > 0 and order_value > limit.max_order_value:
                result.passed = False
                result.risk_level = RiskLevel.HIGH
                result.add_reason(f"订单价值 {order_value:.2f} 超过最大单笔限制 {limit.max_order_value:.2f}")
            
            # 最大单笔订单百分比
            if limit.max_order_percent > 0 and portfolio_value > 0:
                max_order_by_percent = portfolio_value * limit.max_order_percent
                if order_value > max_order_by_percent:
                    result.passed = False
                    result.risk_level = max(result.risk_level, RiskLevel.MEDIUM)
                    result.add_reason(
                        f"订单价值 {order_value:.2f} 超过投资组合 {limit.max_order_percent:.1%} 限制 ({max_order_by_percent:.2f})"
                    )
            
            # 2. 检查持仓限制（仅对买入订单）
            if side == 'buy':
                current_position = current_positions.get(symbol, {'quantity': 0, 'current_price': price})
                current_position_value = current_position.get('quantity', 0) * current_position.get('current_price', price)
                new_position_value = current_position_value + order_value
                
                # 最大持仓价值
                if limit.max_position_value > 0 and new_position_value > limit.max_position_value:
                    result.passed = False
                    result.risk_level = RiskLevel.HIGH
                    result.add_reason(
                        f"新持仓价值 {new_position_value:.2f} 超过最大持仓限制 {limit.max_position_value:.2f}"
                    )
                
                # 最大持仓百分比
                if limit.max_position_percent > 0 and portfolio_value > 0:
                    max_position_by_percent = portfolio_value * limit.max_position_percent
                    if new_position_value > max_position_by_percent:
                        result.passed = False
                        result.risk_level = max(result.risk_level, RiskLevel.MEDIUM)
                        result.add_reason(
                            f"新持仓价值 {new_position_value:.2f} 超过投资组合 {limit.max_position_percent:.1%} 限制 ({max_position_by_percent:.2f})"
                        )
            
            # 3. 检查每日交易限制
            daily_trades = daily_stats.get('trades_count', 0)
            if limit.max_daily_trades > 0 and daily_trades >= limit.max_daily_trades:
                result.passed = False
                result.risk_level = RiskLevel.MEDIUM
                result.add_reason(f"每日交易次数 {daily_trades} 达到上限 {limit.max_daily_trades}")
            
            # 4. 检查每日交易量限制
            daily_volume = daily_stats.get('volume', 0.0)
            if limit.max_daily_volume > 0 and (daily_volume + order_value) > limit.max_daily_volume:
                result.passed = False
                result.risk_level = RiskLevel.MEDIUM
                result.add_reason(
                    f"每日交易量 {daily_volume + order_value:.2f} 超过上限 {limit.max_daily_volume:.2f}"
                )
            
            # 5. 检查投资组合集中度
            if side == 'buy' and self.portfolio_limit.max_position_concentration > 0:
                # 计算新持仓的集中度
                new_position_value = (current_positions.get(symbol, {}).get('quantity', 0) + quantity) * price
                concentration = new_position_value / (portfolio_value + order_value) if (portfolio_value + order_value) > 0 else 0
                
                if concentration > self.portfolio_limit.max_position_concentration:
                    result.passed = False
                    result.risk_level = RiskLevel.HIGH
                    result.add_reason(
                        f"持仓集中度 {concentration:.1%} 超过限制 {self.portfolio_limit.max_position_concentration:.1%}"
                    )
            
            # 6. 检查总资产限制
            if self.portfolio_limit.max_total_value > 0:
                new_portfolio_value = portfolio_value + (order_value if side == 'buy' else -order_value)
                if new_portfolio_value > self.portfolio_limit.max_total_value:
                    result.passed = False
                    result.risk_level = RiskLevel.HIGH
                    result.add_reason(
                        f"投资组合总价值 {new_portfolio_value:.2f} 超过上限 {self.portfolio_limit.max_total_value:.2f}"
                    )
            
            # 7. 检查每日亏损限制
            daily_pnl = daily_stats.get('pnl', 0.0)
            if self.portfolio_limit.max_daily_loss > 0 and portfolio_value > 0:
                daily_loss_percent = abs(min(daily_pnl, 0)) / portfolio_value
                if daily_loss_percent > self.portfolio_limit.max_daily_loss:
                    result.passed = False
                    result.risk_level = RiskLevel.CRITICAL
                    result.add_reason(
                        f"当日亏损 {daily_loss_percent:.1%} 超过限制 {self.portfolio_limit.max_daily_loss:.1%}"
                    )
            
            # 8. 检查分散度（仅对买入订单）
            if side == 'buy' and self.portfolio_limit.min_diversification > 0:
                current_symbols = set(current_positions.keys())
                if symbol not in current_symbols:
                    current_symbols.add(symbol)
                
                if len(current_symbols) < self.portfolio_limit.min_diversification:
                    result.passed = False
                    result.risk_level = RiskLevel.MEDIUM
                    result.add_reason(
                        f"持仓股票数量 {len(current_symbols)} 低于最小分散度要求 {self.portfolio_limit.min_diversification}"
                    )
            
            # 9. 检查价格合理性（防止错误订单）
            if price <= 0:
                result.passed = False
                result.risk_level = RiskLevel.CRITICAL
                result.add_reason(f"价格 {price} 无效（必须大于0）")
            
            if quantity <= 0:
                result.passed = False
                result.risk_level = RiskLevel.CRITICAL
                result.add_reason(f"数量 {quantity} 无效（必须大于0）")
            
            # 更新统计
            if result.passed:
                self.stats['passed_checks'] += 1
            else:
                self.stats['failed_checks'] += 1
            
            if result.risk_level == RiskLevel.HIGH:
                self.stats['high_risk_checks'] += 1
            elif result.risk_level == RiskLevel.CRITICAL:
                self.stats['critical_risk_checks'] += 1
            
            # 记录风险历史
            self._record_risk_check(result, symbol, order_type, side)
            
            return result
            
        except Exception as e:
            logger.error(f"风险检查失败: {e}")
            result.passed = False
            result.risk_level = RiskLevel.CRITICAL
            result.add_reason(f"风险检查过程错误: {str(e)}")
            return result
    
    def check_portfolio_risk(
        self,
        portfolio_value: float,
        positions: Dict[str, Dict],
        historical_returns: List[float],
        current_drawdown: float
    ) -> RiskCheckResult:
        """
        检查投资组合风险
        
        Args:
            portfolio_value: 投资组合总价值
            positions: 持仓信息
            historical_returns: 历史收益率列表
            current_drawdown: 当前回撤
            
        Returns:
            RiskCheckResult: 风险检查结果
        """
        result = RiskCheckResult(passed=True, risk_level=RiskLevel.LOW)
        
        try:
            # 1. 检查最大回撤
            if current_drawdown > self.portfolio_limit.max_drawdown:
                result.passed = False
                result.risk_level = RiskLevel.HIGH
                result.add_reason(
                    f"当前回撤 {current_drawdown:.1%} 超过限制 {self.portfolio_limit.max_drawdown:.1%}"
                )
            
            # 2. 计算在险价值 (VaR)
            if historical_returns and len(historical_returns) >= 20:
                var = self._calculate_var(historical_returns)
                result.add_detail('var', var)
                
                # 如果VaR超过阈值，发出警告
                var_threshold = portfolio_value * 0.05  # 5%的投资组合价值
                if var > var_threshold:
                    result.risk_level = max(result.risk_level, RiskLevel.MEDIUM)
                    result.add_reason(
                        f"在险价值 {var:.2f} 较高（超过 {var_threshold:.2f}）"
                    )
            
            # 3. 检查持仓集中度
            if positions:
                position_values = []
                for pos in positions.values():
                    pos_value = pos.get('quantity', 0) * pos.get('current_price', 0)
                    position_values.append(pos_value)
                
                total_position_value = sum(position_values)
                if total_position_value > 0:
                    # 计算赫芬达尔指数 (HHI)
                    hhi = sum((v / total_position_value) ** 2 for v in position_values)
                    result.add_detail('hhi_index', hhi)
                    
                    if hhi > 0.25:  # HHI > 0.25 表示高度集中
                        result.risk_level = max(result.risk_level, RiskLevel.MEDIUM)
                        result.add_reason(
                            f"持仓集中度较高 (HHI: {hhi:.3f})"
                        )
            
            # 4. 检查流动性风险
            liquid_positions = sum(1 for pos in positions.values() if pos.get('quantity', 0) > 0)
            if liquid_positions < self.portfolio_limit.min_diversification:
                result.risk_level = max(result.risk_level, RiskLevel.MEDIUM)
                result.add_reason(
                    f"流动性持仓数量 {liquid_positions} 低于最小要求 {self.portfolio_limit.min_diversification}"
                )
            
            # 5. 检查杠杆风险
            # 这里可以添加杠杆检查逻辑
            
            return result
            
        except Exception as e:
            logger.error(f"投资组合风险检查失败: {e}")
            result.passed = False
            result.risk_level = RiskLevel.CRITICAL
            result.add_reason(f"投资组合风险检查错误: {str(e)}")
            return result
    
    def _calculate_var(self, returns: List[float], confidence_level: float = None) -> float:
        """
        计算在险价值 (Value at Risk)
        
        Args:
            returns: 收益率列表
            confidence_level: 置信水平
            
        Returns:
            float: VaR值
        """
        if confidence_level is None:
            confidence_level = self.default_limits['var_confidence_level']
        
        if not returns:
            return 0.0
        
        # 使用历史模拟法计算VaR
        sorted_returns = sorted(returns)
        index = int((1 - confidence_level) * len(sorted_returns))
        var = -sorted_returns[index] if index < len(sorted_returns) else 0.0
        
        return var
    
    def calculate_position_sizing(
        self,
        symbol: str,
        strategy_confidence: float,
        volatility: float,
        portfolio_value: float,
        current_positions: Dict[str, Dict]
    ) -> Dict[str, Any]:
        """
        计算建议的仓位大小
        
        Args:
            symbol: 股票代码
            strategy_confidence: 策略置信度 (0-1)
            volatility: 波动率
            portfolio_value: 投资组合总价值
            current_positions: 当前持仓
            
        Returns:
            Dict: 仓位大小建议
        """
        try:
            # 获取仓位限制
            limit = self.get_position_limit(symbol)
            
            # 基于凯利公式的仓位计算
            # 简化版：position = (edge / odds) * capital
            # 这里使用策略置信度作为edge的代理
            edge = max(0.01, strategy_confidence - 0.5)  # 确保正期望
            odds = volatility if volatility > 0 else 0.2  # 使用波动率作为odds的代理
            
            # 凯利比例
            kelly_fraction = edge / odds if odds > 0 else 0.1
            
            # 限制凯利比例（通常使用半凯利或更保守）
            conservative_fraction = kelly_fraction * 0.5  # 半凯利
            
            # 计算建议仓位价值
            suggested_position_value = portfolio_value * conservative_fraction
            
            # 应用限制
            max_by_value = limit.max_position_value
            max_by_percent = portfolio_value * limit.max_position_percent
            max_position_value = min(max_by_value, max_by_percent, suggested_position_value)
            
            # 考虑现有仓位
            current_position = current_positions.get(symbol, {'quantity': 0, 'current_price': 0})
            current_position_value = current_position.get('quantity', 0) * current_position.get('current_price', 0)
            
            # 建议新增仓位
            suggested_additional_value = max(0, max_position_value - current_position_value)
            
            # 限制单笔订单
            max_order_by_value = limit.max_order_value
            max_order_by_percent = portfolio_value * limit.max_order_percent
            max_order_value = min(max_order_by_value, max_order_by_percent)
            
            final_suggestion = min(suggested_additional_value, max_order_value)
            
            result = {
                'suggested_position_value': suggested_position_value,
                'max_position_value': max_position_value,
                'current_position_value': current_position_value,
                'suggested_additional_value': suggested_additional_value,
                'max_order_value': max_order_value,
                'final_suggestion': final_suggestion,
                'kelly_fraction': kelly_fraction,
                'conservative_fraction': conservative_fraction,
                'edge': edge,
                'odds': odds
            }
            
            return result
            
        except Exception as e:
            logger.error(f"仓位大小计算失败: {e}")
            return {
                'suggested_position_value': 0,
                'max_position_value': 0,
                'current_position_value': 0,
                'suggested_additional_value': 0,
                'max_order_value': 0,
                'final_suggestion': 0,
                'error': str(e)
            }
    
    def _record_risk_check(self, result: RiskCheckResult, symbol: str, order_type: str, side: str):
        """记录风险检查"""
        record = {
            'timestamp': datetime.now().isoformat(),
            'symbol': symbol,
            'order_type': order_type,
            'side': side,
            'result': result.to_dict()
        }
        
        self.risk_history.append(record)
        
        # 限制历史记录大小
        max_history = 1000
        if len(self.risk_history) > max_history:
            self.risk_history = self.risk_history[-max_history:]
    
    def record_trade(self, trade_data: Dict):
        """记录交易"""
        trade_data['timestamp'] = datetime.now().isoformat()
        self.trade_history.append(trade_data)
        
        # 限制历史记录大小
        max_history = 5000
        if len(self.trade_history) > max_history:
            self.trade_history = self.trade_history[-max_history:]
    
    def get_risk_statistics(self) -> Dict:
        """获取风险统计信息"""
        stats = self.stats.copy()
        
        # 计算通过率
        if stats['total_checks'] > 0:
            stats['pass_rate'] = stats['passed_checks'] / stats['total_checks']
            stats['fail_rate'] = stats['failed_checks'] / stats['total_checks']
            stats['high_risk_rate'] = stats['high_risk_checks'] / stats['total_checks']
            stats['critical_risk_rate'] = stats['critical_risk_checks'] / stats['total_checks']
        else:
            stats['pass_rate'] = 0.0
            stats['fail_rate'] = 0.0
            stats['high_risk_rate'] = 0.0
            stats['critical_risk_rate'] = 0.0
        
        # 添加历史记录信息
        stats['risk_history_count'] = len(self.risk_history)
        stats['trade_history_count'] = len(self.trade_history)
        
        return stats
    
    def generate_risk_report(self, days: int = 30) -> Dict:
        """生成风险报告"""
        # 筛选指定天数内的记录
        cutoff_date = datetime.now() - timedelta(days=days)
        
        recent_risk_checks = [
            record for record in self.risk_history
            if datetime.fromisoformat(record['timestamp']) >= cutoff_date
        ]
        
        recent_trades = [
            record for record in self.trade_history
            if datetime.fromisoformat(record['timestamp']) >= cutoff_date
        ]
        
        # 分析风险等级分布
        risk_levels = {'low': 0, 'medium': 0, 'high': 0, 'critical': 0}
        for record in recent_risk_checks:
            risk_level = record['result']['risk_level']
            risk_levels[risk_level] = risk_levels.get(risk_level, 0) + 1
        
        # 分析失败原因
        failed_reasons = {}
        for record in recent_risk_checks:
            if not record['result']['passed']:
                for reason in record['result']['reasons']:
                    failed_reasons[reason] = failed_reasons.get(reason, 0) + 1
        
        # 交易统计
        trade_stats = {
            'total_trades': len(recent_trades),
            'buy_trades': sum(1 for t in recent_trades if t.get('side') == 'buy'),
            'sell_trades': sum(1 for t in recent_trades if t.get('side') == 'sell'),
            'total_volume': sum(t.get('value', 0) for t in recent_trades),
            'avg_trade_value': np.mean([t.get('value', 0) for t in recent_trades]) if recent_trades else 0
        }
        
        report = {
            'period_days': days,
            'summary': {
                'risk_checks': len(recent_risk_checks),
                'trades': len(recent_trades),
                'risk_level_distribution': risk_levels,
                'top_failed_reasons': dict(sorted(failed_reasons.items(), key=lambda x: x[1], reverse=True)[:10])
            },
            'trade_statistics': trade_stats,
            'current_limits': {
                'default_limits': self.default_limits,
                'position_limits_count': len(self.position_limits),
                'portfolio_limits': self.portfolio_limit.__dict__
            },
            'risk_statistics': self.get_risk_statistics()
        }
        
        return report
    
    def reset_statistics(self):
        """重置统计信息"""
        self.stats = {
            'total_checks': 0,
            'passed_checks': 0,
            'failed_checks': 0,
            'high_risk_checks': 0,
            'critical_risk_checks': 0
        }
        logger.info("风险统计已重置")


# 使用示例
if __name__ == "__main__":
    import logging
    
    # 配置日志
    logging.basicConfig(level=logging.INFO)
    
    print("="*50)
    print("风险管理器测试")
    print("="*50)
    
    # 创建风险管理器
    risk_manager = RiskManager({
        'max_position_value': 50000.0,
        'max_position_percent': 0.15,  # 15%
        'max_order_value': 25000.0,
        'max_order_percent': 0.08,     # 8%
        'max_daily_trades': 10,
        'max_daily_volume': 200000.0,
        'max_total_value': 500000.0,
        'max_drawdown': 0.15,          # 15%
        'max_daily_loss': 0.03,        # 3%
        'max_position_concentration': 0.25,  # 25%
        'min_diversification': 2
    })
    
    # 设置特定股票限制
    aapl_limit = PositionLimit(
        symbol="AAPL",
        max_position_value=30000.0,
        max_position_percent=0.1,      # 10%
        max_order_value=15000.0,
        max_order_percent=0.05,        # 5%
        max_daily_trades=5,
        max_daily_volume=100000.0
    )
    risk_manager.set_position_limit("AAPL", aapl_limit)
    
    # 测试数据
    portfolio_value = 250000.0
    current_positions = {
        "AAPL": {
            'quantity': 50,
            'avg_price': 170.0,
            'current_price': 175.0
        },
        "GOOGL": {
            'quantity': 20,
            'avg_price': 140.0,
            'current_price': 145.0
        }
    }
    
    daily_stats = {
        'trades_count': 3,
        'volume': 75000.0,
        'pnl': -1200.0  # 当日亏损1200
    }
    
    print(f"\n投资组合价值: ¥{portfolio_value:,.2f}")
    print(f"持仓: {len(current_positions)} 只股票")
    print(f"当日交易: {daily_stats['trades_count']} 笔，成交量: ¥{daily_stats['volume']:,.2f}")
    
    # 测试1: 正常买入订单
    print("\n测试1: 正常买入订单")
    result1 = risk_manager.check_order(
        symbol="MSFT",
        order_type="market",
        side="buy",
        quantity=100,
        price=350.0,
        portfolio_value=portfolio_value,
        current_positions=current_positions,
        daily_stats=daily_stats
    )
    
    print(f"结果: {result1}")
    if not result1.passed:
        print("失败原因:")
        for reason in result1.reasons:
            print(f"  - {reason}")
    
    # 测试2: 超过限制的买入订单
    print("\n测试2: 超过限制的买入订单")
    result2 = risk_manager.check_order(
        symbol="AAPL",
        order_type="limit",
        side="buy",
        quantity=500,  # 大额订单
        price=175.0,
        portfolio_value=portfolio_value,
        current_positions=current_positions,
        daily_stats=daily_stats
    )
    
    print(f"结果: {result2}")
    if not result2.passed:
        print("失败原因:")
        for reason in result2.reasons:
            print(f"  - {reason}")
    
    # 测试3: 卖出订单
    print("\n测试3: 卖出订单")
    result3 = risk_manager.check_order(
        symbol="AAPL",
        order_type="market",
        side="sell",
        quantity=30,
        price=175.0,
        portfolio_value=portfolio_value,
        current_positions=current_positions,
        daily_stats=daily_stats
    )
    
    print(f"结果: {result3}")
    
    # 测试仓位大小计算
    print("\n测试仓位大小计算:")
    sizing_result = risk_manager.calculate_position_sizing(
        symbol="TSLA",
        strategy_confidence=0.65,
        volatility=0.35,
        portfolio_value=portfolio_value,
        current_positions=current_positions
    )
    
    for key, value in sizing_result.items():
        if isinstance(value, float):
            print(f"  {key:30}: {value:,.2f}")
        else:
            print(f"  {key:30}: {value}")
    
    # 测试投资组合风险检查
    print("\n测试投资组合风险检查:")
    historical_returns = [0.01, -0.02, 0.015, -0.01, 0.02, -0.005, 0.01, -0.015, 0.005, -0.01]
    portfolio_result = risk_manager.check_portfolio_risk(
        portfolio_value=portfolio_value,
        positions=current_positions,
        historical_returns=historical_returns,
        current_drawdown=0.08
    )
    
    print(f"结果: {portfolio_result}")
    
    # 获取统计信息
    stats = risk_manager.get_risk_statistics()
    print("\n风险统计:")
    for key, value in stats.items():
        if isinstance(value, float):
            print(f"  {key:25}: {value:.4f}")
        else:
            print(f"  {key:25}: {value}")
    
    # 生成风险报告
    report = risk_manager.generate_risk_report(days=7)
    print(f"\n风险报告摘要:")
    print(f"  风险检查次数: {report['summary']['risk_checks']}")
    print(f"  交易次数: {report['summary']['trades']}")
    print(f"  风险等级分布: {report['summary']['risk_level_distribution']}")
    
    print("\n交易统计:")
    for key, value in report['trade_statistics'].items():
        if isinstance(value, float):
            print(f"  {key:20}: {value:,.2f}")
        else:
            print(f"  {key:20}: {value}")