#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
股票交易系统主程序
集成所有模块，提供统一入口
"""

import argparse
import sys
import os
import yaml
import pandas as pd
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any

# 添加项目路径
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from config.config import ConfigManager, SystemConfig
from data.data_downloader import DataDownloader
from strategy.base_strategy import BaseStrategy
from strategy.moving_average import MovingAverageStrategy
from strategy.rsi_strategy import RSIStrategy
from strategy.macd_strategy import MACDStrategy
from execution.trade_executor import TradeExecutor, ExecutionMode
from execution.portfolio_manager import PortfolioManager
from notification.notification_manager import NotificationManager
from utils.logger import setup_logger


class TradingSystem:
    """股票交易系统主类"""
    
    def __init__(self, config_path: str = "config/config.yaml"):
        """
        初始化交易系统
        
        Args:
            config_path: 配置文件路径
        """
        # 加载配置
        self.config_manager = ConfigManager(config_path)
        self.config = self.config_manager.load()
        
        if not self.config_manager.validate():
            raise ValueError("配置验证失败，请检查配置文件")
        
        # 设置日志
        self.logger = setup_logger(
            name="TradingSystem",
            level=self.config.logging_level
        )
        
        # 初始化组件
        self._init_components()
        
        self.logger.info(f"股票交易系统初始化完成，策略: {self.config.strategy.name}")
    
    def _init_components(self):
        """初始化所有组件"""
        # 数据下载器
        downloader_config = {
            'cache_dir': self.config.cache_dir,
            'max_workers': self.config.max_workers
        }
        self.data_downloader = DataDownloader(downloader_config)
        
        # 交易执行器
        executor_config = {
            'commission_rate': self.config.strategy.parameters.get('commission', 0.001),
            'slippage_rate': self.config.strategy.parameters.get('slippage', 0.001)
        }
        self.trade_executor = TradeExecutor(
            mode=ExecutionMode.SIMULATION,
            config=executor_config
        )
        
        # 投资组合管理器
        initial_capital = self.config.strategy.parameters.get('initial_capital', 100000.0)
        self.portfolio_manager = PortfolioManager(initial_capital)
        
        # 通知管理器
        self.notification_manager = NotificationManager(
            self.config.notification.channels
        )
        
        # 策略
        self.strategies = self._create_strategies()
        self.current_strategy = self.strategies.get(self.config.strategy.name)
        
        if not self.current_strategy:
            raise ValueError(f"未找到策略: {self.config.strategy.name}")
    
    def _create_strategies(self) -> Dict[str, BaseStrategy]:
        """创建策略实例"""
        strategies = {}
        
        # 移动平均策略
        if self.config.strategy.name == "moving_average":
            strategies["moving_average"] = MovingAverageStrategy(
                name="移动平均策略",
                config={
                    'enabled': True,
                    'parameters': self.config.strategy.parameters
                }
            )
        
        # RSI策略
        strategies["rsi"] = RSIStrategy(
            name="RSI策略",
            config={
                'enabled': True,
                'parameters': self.config.strategy.parameters
            }
        )
        
        # MACD策略
        strategies["macd"] = MACDStrategy(
            name="MACD策略",
            config={
                'enabled': True,
                'parameters': self.config.strategy.parameters
            }
        )
        
        return strategies
    
    def download_data(
        self, 
        symbol: str, 
        start_date: str, 
        end_date: str,
        interval: str = "1d",
        use_cache: bool = True
    ) -> pd.DataFrame:
        """
        下载股票数据
        
        Args:
            symbol: 股票代码
            start_date: 开始日期 (YYYY-MM-DD)
            end_date: 结束日期 (YYYY-MM-DD)
            interval: 数据间隔
            use_cache: 是否使用缓存
            
        Returns:
            pd.DataFrame: 股票数据
        """
        self.logger.info(f"下载数据: {symbol} ({start_date} 到 {end_date})")
        
        stock_data = self.data_downloader.download_stock_data(
            symbol=symbol,
            start_date=start_date,
            end_date=end_date,
            interval=interval,
            use_cache=use_cache
        )
        
        if stock_data.has_data:
            self.logger.info(f"数据下载成功，共 {len(stock_data.data)} 行")
            return stock_data.data
        else:
            self.logger.warning(f"数据下载失败: {symbol}")
            return pd.DataFrame()
    
    def run_strategy(
        self, 
        symbol: str, 
        strategy_name: Optional[str] = None,
        data: Optional[pd.DataFrame] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None
    ) -> Dict:
        """
        运行交易策略
        
        Args:
            symbol: 股票代码
            strategy_name: 策略名称（如为None则使用配置中的策略）
            data: 股票数据（如为None则自动下载）
            start_date: 开始日期
            end_date: 结束日期
            
        Returns:
            Dict: 运行结果
        """
        # 选择策略
        if strategy_name:
            strategy = self.strategies.get(strategy_name)
            if not strategy:
                raise ValueError(f"未找到策略: {strategy_name}")
        else:
            strategy = self.current_strategy
        
        # 获取数据
        if data is None:
            if not start_date or not end_date:
                # 使用默认日期范围
                end_date = datetime.now().strftime("%Y-%m-%d")
                start_date = (datetime.now() - timedelta(days=365)).strftime("%Y-%m-%d")
            
            data = self.download_data(symbol, start_date, end_date)
            
            if data.empty:
                return {"success": False, "error": "数据下载失败"}
        
        self.logger.info(f"运行策略: {strategy.name}，股票: {symbol}")
        
        try:
            # 运行策略回测
            backtest_result = strategy.backtest(data, symbol)
            
            # 发送通知
            if self.config.notification.enabled:
                message = (
                    f"策略运行完成: {strategy.name}\n"
                    f"股票: {symbol}\n"
                    f"总收益率: {backtest_result.total_return:.2%}\n"
                    f"年化收益率: {backtest_result.annual_return:.2%}\n"
                    f"夏普比率: {backtest_result.sharpe_ratio:.2f}\n"
                    f"最大回撤: {backtest_result.max_drawdown:.2%}\n"
                    f"胜率: {backtest_result.win_rate:.2%}\n"
                    f"交易次数: {backtest_result.total_trades}"
                )
                
                self.notification_manager.send_notification(
                    title="策略运行结果",
                    message=message,
                    level="info"
                )
            
            return {
                "success": True,
                "strategy_name": strategy.name,
                "symbol": symbol,
                "backtest_result": backtest_result.summary(),
                "total_return": backtest_result.total_return,
                "annual_return": backtest_result.annual_return,
                "sharpe_ratio": backtest_result.sharpe_ratio,
                "max_drawdown": backtest_result.max_drawdown,
                "win_rate": backtest_result.win_rate,
                "total_trades": backtest_result.total_trades
            }
            
        except Exception as e:
            self.logger.error(f"策略运行失败: {e}")
            
            # 发送错误通知
            if self.config.notification.enabled:
                self.notification_manager.send_notification(
                    title="策略运行错误",
                    message=f"策略 {strategy.name} 运行失败: {str(e)}",
                    level="error"
                )
            
            return {"success": False, "error": str(e)}
    
    def run_strategy_on_multiple_stocks(
        self,
        symbols: List[str],
        strategy_name: Optional[str] = None,
        start_date: str = None,
        end_date: str = None
    ) -> Dict[str, Dict]:
        """
        在多个股票上运行策略
        
        Args:
            symbols: 股票代码列表
            strategy_name: 策略名称
            start_date: 开始日期
            end_date: 结束日期
            
        Returns:
            Dict[str, Dict]: 每只股票的结果
        """
        self.logger.info(f"在 {len(symbols)} 只股票上运行策略")
        
        results = {}
        
        for symbol in symbols:
            self.logger.info(f"处理股票: {symbol}")
            
            try:
                result = self.run_strategy(
                    symbol=symbol,
                    strategy_name=strategy_name,
                    start_date=start_date,
                    end_date=end_date
                )
                
                results[symbol] = result
                
            except Exception as e:
                self.logger.error(f"股票 {symbol} 处理失败: {e}")
                results[symbol] = {"success": False, "error": str(e)}
        
        # 汇总结果
        successful = sum(1 for r in results.values() if r.get("success", False))
        total_return_avg = sum(r.get("total_return", 0) for r in results.values() if r.get("success", False))
        if successful > 0:
            total_return_avg /= successful
        
        summary = {
            "total_stocks": len(symbols),
            "successful_stocks": successful,
            "failed_stocks": len(symbols) - successful,
            "average_return": total_return_avg,
            "results": results
        }
        
        # 发送汇总通知
        if self.config.notification.enabled and successful > 0:
            message = (
                f"批量策略运行完成\n"
                f"股票数量: {len(symbols)}\n"
                f"成功: {successful}\n"
                f"失败: {len(symbols) - successful}\n"
                f"平均收益率: {total_return_avg:.2%}"
            )
            
            self.notification_manager.send_notification(
                title="批量策略运行结果",
                message=message,
                level="info"
            )
        
        return summary
    
    def get_portfolio_status(self) -> Dict:
        """获取投资组合状态"""
        return self.portfolio_manager.get_portfolio_summary()
    
    def execute_trade(
        self, 
        symbol: str, 
        quantity: float, 
        side: str, 
        order_type: str = "market",
        limit_price: float = None,
        stop_price: float = None
    ) -> Dict:
        """
        执行交易
        
        Args:
            symbol: 股票代码
            quantity: 数量
            side: 方向 ('buy' 或 'sell')
            order_type: 订单类型 ('market', 'limit', 'stop', 'stop_limit')
            limit_price: 限价（限价单需要）
            stop_price: 止损价（止损单需要）
            
        Returns:
            Dict: 交易结果
        """
        from execution.order_manager import Order, OrderType, OrderSide
        
        # 创建订单
        if side.lower() == "buy":
            order_side = OrderSide.BUY
        elif side.lower() == "sell":
            order_side = OrderSide.SELL
        else:
            return {"success": False, "error": f"无效的交易方向: {side}"}
        
        # 创建订单类型
        order_type_map = {
            "market": OrderType.MARKET,
            "limit": OrderType.LIMIT,
            "stop": OrderType.STOP,
            "stop_limit": OrderType.STOP_LIMIT,
            "trailing_stop": OrderType.TRAILING_STOP
        }
        
        if order_type not in order_type_map:
            return {"success": False, "error": f"无效的订单类型: {order_type}"}
        
        order = Order(
            symbol=symbol,
            side=order_side,
            order_type=order_type_map[order_type],
            quantity=quantity,
            limit_price=limit_price,
            stop_price=stop_price
        )
        
        # 执行订单
        execution_result = self.trade_executor.execute_order(order)
        
        # 更新投资组合
        if execution_result.status.value == "filled":
            self.portfolio_manager.update_from_execution(execution_result)
        
        # 发送交易通知
        if self.config.notification.enabled:
            status = execution_result.status.value
            if status == "filled":
                message = (
                    f"交易执行成功\n"
                    f"股票: {symbol}\n"
                    f"方向: {side}\n"
                    f"数量: {execution_result.filled_quantity}\n"
                    f"价格: {execution_result.avg_price:.2f}\n"
                    f"总金额: {execution_result.filled_quantity * execution_result.avg_price:.2f}"
                )
            else:
                message = f"交易执行失败: {execution_result.error_message or status}"
            
            self.notification_manager.send_notification(
                title=f"交易通知 ({status})",
                message=message,
                level="info" if status == "filled" else "warning"
            )
        
        return {
            "success": execution_result.status.value == "filled",
            "status": execution_result.status.value,
            "execution_result": {
                "filled_quantity": execution_result.filled_quantity,
                "avg_price": execution_result.avg_price,
                "commission": execution_result.commission,
                "slippage": execution_result.slippage,
                "total_amount": execution_result.filled_quantity * execution_result.avg_price if execution_result.avg_price else 0
            },
            "error_message": execution_result.error_message
        }
    
    def schedule_daily_task(self, hour: int = 9, minute: int = 30):
        """
        安排每日任务
        
        Args:
            hour: 小时 (0-23)
            minute: 分钟 (0-59)
        """
        import schedule
        import time
        
        def daily_task():
            self.logger.info("执行每日任务")
            
            # 下载最新数据
            end_date = datetime.now().strftime("%Y-%m-%d")
            start_date = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
            
            # 检查持仓股票
            portfolio = self.portfolio_manager.get_portfolio_summary()
            symbols_to_check = list(portfolio.get('positions', {}).keys())
            
            if symbols_to_check:
                # 为持仓股票运行策略
                for symbol in symbols_to_check:
                    try:
                        data = self.download_data(symbol, start_date, end_date)
                        if not data.empty:
                            # 生成交易信号
                            signal = self.current_strategy.generate_signal(symbol, data)
                            
                            if signal and signal.signal_type != 'hold':
                                # 执行交易
                                self.execute_trade(
                                    symbol=symbol,
                                    quantity=abs(signal.quantity or 100),
                                    side=signal.signal_type,
                                    order_type="market"
                                )
                    except Exception as e:
                        self.logger.error(f"每日任务处理 {symbol} 失败: {e}")
            
            self.logger.info("每日任务完成")
        
        # 安排任务
        schedule.every().day.at(f"{hour:02d}:{minute:02d}").do(daily_task)
        
        self.logger.info(f"每日任务已安排在 {hour:02d}:{minute:02d}")
        
        # 保持程序运行
        try:
            while True:
                schedule.run_pending()
                time.sleep(60)  # 每分钟检查一次
        except KeyboardInterrupt:
            self.logger.info("任务调度已停止")
    
    def show_results(self, result: Dict, detailed: bool = False):
        """
        显示结果
        
        Args:
            result: 运行结果
            detailed: 是否显示详细信息
        """
        if not result.get("success", False):
            print(f"运行失败: {result.get('error', '未知错误')}")
            return
        
        print("\n" + "="*60)
        print("策略运行结果")
        print("="*60)
        
        summary = result.get("backtest_result", {})
        
        for key, value in summary.items():
            print(f"{key.replace('_', ' ').title():20}: {value}")
        
        if detailed and "backtest_result" in result:
            print("\n详细结果:")
            for key, value in result.items():
                if key != "backtest_result":
                    print(f"  {key}: {value}")
        
        print("="*60)
    
    def export_results(self, result: Dict, filepath: str = "results.json"):
        """导出结果到文件"""
        import json
        
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(result, f, indent=2, ensure_ascii=False, default=str)
        
        self.logger.info(f"结果已导出到: {filepath}")
        return filepath


def main():
    """主函数"""
    parser = argparse.ArgumentParser(description="股票交易辅助系统")
    
    # 命令参数
    subparsers = parser.add_subparsers(dest="command", help="可用的命令")
    
    # 下载数据命令
    download_parser = subparsers.add_parser("download", help="下载股票数据")
    download_parser.add_argument("symbol", help="股票代码")
    download_parser.add_argument("--start", required=True, help="开始日期 (YYYY-MM-DD)")
    download_parser.add_argument("--end", required=True, help="结束日期 (YYYY-MM-DD)")
    download_parser.add_argument("--interval", default="1d", help="数据间隔 (1d, 1h, 5m)")
    download_parser.add_argument("--no-cache", action="store_true", help="不使用缓存")
    
    # 运行策略命令
    run_parser = subparsers.add_parser("run", help="运行交易策略")
    run_parser.add_argument("symbol", help="股票代码")
    run_parser.add_argument("--strategy", help="策略名称 (moving_average, rsi, macd)")
    run_parser.add_argument("--start", help="开始日期 (YYYY-MM-DD)")
    run_parser.add_argument("--end", help="结束日期 (YYYY-MM-DD)")
    run_parser.add_argument("--export", help="导出结果到文件")
    
    # 批量运行命令
    batch_parser = subparsers.add_parser("batch", help="批量运行策略")
    batch_parser.add_argument("symbols", nargs="+", help="股票代码列表")
    batch_parser.add_argument("--strategy", help="策略名称")
    batch_parser.add_argument("--start", help="开始日期")
    batch_parser.add_argument("--end", help="结束日期")
    
    # 交易命令
    trade_parser = subparsers.add_parser("trade", help="执行交易")
    trade_parser.add_argument("symbol", help="股票代码")
    trade_parser.add_argument("side", choices=["buy", "sell"], help="交易方向")
    trade_parser.add_argument("quantity", type=float, help="交易数量")
    trade_parser.add_argument("--type", default="market", choices=["market", "limit", "stop", "stop_limit"], 
                            help="订单类型")
    trade_parser.add_argument("--limit-price", type=float, help="限价 (限价单需要)")
    trade_parser.add_argument("--stop-price", type=float, help="止损价 (止损单需要)")
    
    # 配置命令
    config_parser = subparsers.add_parser("config", help="管理配置")
    config_parser.add_argument("action", choices=["show", "create", "validate"], help="配置操作")
    config_parser.add_argument("--path", default="config/config.yaml", help="配置文件路径")
    
    # 状态命令
    subparsers.add_parser("status", help="显示系统状态")
    
    # 计划任务命令
    schedule_parser = subparsers.add_parser("schedule", help="安排每日任务")
    schedule_parser.add_argument("--hour", type=int, default=9, help="执行小时 (0-23)")
    schedule_parser.add_argument("--minute", type=int, default=30, help="执行分钟 (0-59)")
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return
    
    try:
        # 创建交易系统实例
        system = TradingSystem()
        
        if args.command == "download":
            # 下载数据
            data = system.download_data(
                symbol=args.symbol,
                start_date=args.start,
                end_date=args.end,
                interval=args.interval,
                use_cache=not args.no_cache
            )
            
            if not data.empty:
                print(f"数据下载成功，共 {len(data)} 行")
                print(f"\n数据预览:")
                print(data.tail())
            else:
                print("数据下载失败")
        
        elif args.command == "run":
            # 运行策略
            result = system.run_strategy(
                symbol=args.symbol,
                strategy_name=args.strategy,
                start_date=args.start,
                end_date=args.end
            )
            
            system.show_results(result, detailed=True)
            
            if args.export:
                system.export_results(result, args.export)
        
        elif args.command == "batch":
            # 批量运行
            results = system.run_strategy_on_multiple_stocks(
                symbols=args.symbols,
                strategy_name=args.strategy,
                start_date=args.start,
                end_date=args.end
            )
            
            print(f"\n批量运行完成")
            print(f"股票数量: {results['total_stocks']}")
            print(f"成功: {results['successful_stocks']}")
            print(f"失败: {results['failed_stocks']}")
            print(f"平均收益率: {results['average_return']:.2%}")
            
            if results['failed_stocks'] > 0:
                print(f"\n失败的股票:")
                for symbol, result in results['results'].items():
                    if not result.get('success', False):
                        print(f"  {symbol}: {result.get('error', '未知错误')}")
        
        elif args.command == "trade":
            # 执行交易
            result = system.execute_trade(
                symbol=args.symbol,
                quantity=args.quantity,
                side=args.side,
                order_type=args.type,
                limit_price=args.limit_price,
                stop_price=args.stop_price
            )
            
            if result['success']:
                print(f"交易执行成功")
                print(f"成交数量: {result['execution_result']['filled_quantity']}")
                print(f"成交均价: {result['execution_result']['avg_price']:.2f}")
                print(f"手续费: {result['execution_result']['commission']:.2f}")
                print(f"总金额: {result['execution_result']['total_amount']:.2f}")
            else:
                print(f"交易执行失败: {result['error_message']}")
        
        elif args.command == "config":
            # 配置管理
            if args.action == "show":
                # 显示配置
                config_data = system.config_manager._config_to_dict(system.config)
                print(yaml.dump(config_data, default_flow_style=False, allow_unicode=True))
            
            elif args.action == "create":
                # 创建默认配置
                from config.config import create_default_config_file
                create_default_config_file(args.path)
                print(f"默认配置文件已创建: {args.path}")
            
            elif args.action == "validate":
                # 验证配置
                if system.config_manager.validate():
                    print("配置验证通过")
                else:
                    print("配置验证失败")
        
        elif args.command == "status":
            # 显示状态
            portfolio_status = system.get_portfolio_status()
            execution_stats = system.trade_executor.get_execution_statistics()
            
            print(f"\n系统状态:")
            print(f"当前策略: {system.config.strategy.name}")
            print(f"初始资金: {portfolio_status.get('initial_capital', 0):.2f}")
            print(f"当前资金: {portfolio_status.get('cash', 0):.2f}")
            print(f"总资产: {portfolio_status.get('total_equity', 0):.2f}")
            print(f"收益率: {portfolio_status.get('total_return', 0):.2f}%")
            print(f"持仓数量: {portfolio_status.get('position_count', 0)}")
            
            print(f"\n执行统计:")
            print(f"总执行次数: {execution_stats.get('total_executions', 0)}")
            print(f"成功率: {execution_stats.get('success_rate', 0):.2%}")
            print(f"平均执行时间: {execution_stats.get('avg_execution_time_ms', 0):.2f}ms")
        
        elif args.command == "schedule":
            # 安排每日任务
            print(f"安排每日任务在 {args.hour:02d}:{args.minute:02d}")
            print("按 Ctrl+C 停止")
            system.schedule_daily_task(args.hour, args.minute)
    
    except Exception as e:
        print(f"错误: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()