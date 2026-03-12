#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
股票交易系统测试脚本
测试主要功能模块是否正常工作
"""

import sys
import os
import time
import json
from datetime import datetime, timedelta

# 添加项目路径
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import pandas as pd
import numpy as np


def test_data_downloader():
    """测试数据下载器"""
    print("="*60)
    print("测试数据下载器")
    print("="*60)
    
    try:
        from data.data_downloader import DataDownloader
        
        # 创建下载器
        downloader = DataDownloader(cache_dir="test_cache")
        
        # 测试下载数据
        print("下载AAPL测试数据...")
        stock_data = downloader.download_stock_data(
            symbol="AAPL",
            start_date="2024-01-01",
            end_date="2024-01-10",
            interval="1d",
            use_cache=False
        )
        
        if stock_data.has_data:
            print(f"✓ 数据下载成功，共 {len(stock_data.data)} 行")
            print(f"  数据列: {stock_data.data.columns.tolist()}")
            print(f"  最新价格: {stock_data.get_last_price():.2f}")
            
            # 显示前几行
            print("\n数据预览:")
            print(stock_data.data.head(3))
            
            return True
        else:
            print("✗ 数据下载失败")
            return False
            
    except Exception as e:
        print(f"✗ 数据下载器测试失败: {e}")
        return False


def test_config_manager():
    """测试配置管理器"""
    print("\n" + "="*60)
    print("测试配置管理器")
    print("="*60)
    
    try:
        from config.config import ConfigManager, create_default_config_file
        
        # 创建测试配置文件
        test_config_path = "test_config.yaml"
        
        print("创建默认配置文件...")
        create_default_config_file(test_config_path)
        
        # 加载配置
        print("加载配置文件...")
        config_manager = ConfigManager(test_config_path)
        config = config_manager.load()
        
        # 验证配置
        print("验证配置...")
        if config_manager.validate():
            print("✓ 配置验证通过")
            
            # 显示配置信息
            config_dict = config_manager._config_to_dict(config)
            print(f"  策略名称: {config.strategy.name}")
            print(f"  初始资金: {config.strategy.parameters.get('initial_capital', 0):.2f}")
            print(f"  数据目录: {config.data_dir}")
            
            # 清理测试文件
            if os.path.exists(test_config_path):
                os.remove(test_config_path)
            
            return True
        else:
            print("✗ 配置验证失败")
            return False
            
    except Exception as e:
        print(f"✗ 配置管理器测试失败: {e}")
        # 清理测试文件
        if 'test_config_path' in locals() and os.path.exists(test_config_path):
            os.remove(test_config_path)
        return False


def test_strategy_base():
    """测试策略基类"""
    print("\n" + "="*60)
    print("测试策略基类")
    print("="*60)
    
    try:
        from strategy.base_strategy import BaseStrategy, TradeSignal, BacktestResult
        
        # 创建测试数据
        dates = pd.date_range('2024-01-01', periods=50, freq='D')
        test_data = pd.DataFrame({
            'Open': np.random.normal(100, 5, 50).cumsum(),
            'High': np.random.normal(105, 5, 50).cumsum(),
            'Low': np.random.normal(95, 5, 50).cumsum(),
            'Close': np.random.normal(100, 5, 50).cumsum(),
            'Volume': np.random.randint(1000000, 5000000, 50),
        }, index=dates)
        
        # 创建测试策略
        class TestStrategy(BaseStrategy):
            def calculate_signals(self, data: pd.DataFrame):
                # 简单策略：价格变化大于2%时交易
                signals = []
                current_price = data['Close'].iloc[-1]
                prev_price = data['Close'].iloc[-2] if len(data) > 1 else current_price
                
                change_pct = (current_price - prev_price) / prev_price
                
                if change_pct > 0.02:  # 上涨2%
                    signal = TradeSignal(
                        symbol="TEST",
                        timestamp=data.index[-1],
                        signal_type='buy',
                        price=current_price,
                        confidence=0.6,
                        reason=f"价格上涨 {change_pct:.2%}"
                    )
                    signals.append(signal)
                elif change_pct < -0.02:  # 下跌2%
                    signal = TradeSignal(
                        symbol="TEST",
                        timestamp=data.index[-1],
                        signal_type='sell',
                        price=current_price,
                        confidence=0.6,
                        reason=f"价格下跌 {change_pct:.2%}"
                    )
                    signals.append(signal)
                
                return signals
        
        # 创建策略实例
        strategy = TestStrategy(
            name="测试策略",
            config={
                'enabled': True,
                'parameters': {
                    'initial_capital': 100000.0,
                    'commission': 0.001,
                    'slippage': 0.001
                }
            }
        )
        
        print("测试信号生成...")
        signals = strategy.calculate_signals(test_data)
        print(f"✓ 生成 {len(signals)} 个交易信号")
        
        if signals:
            for signal in signals:
                print(f"  信号: {signal.signal_type} @ {signal.price:.2f} ({signal.reason})")
        
        print("\n测试回测...")
        result = strategy.backtest(test_data, "TEST")
        
        if isinstance(result, BacktestResult):
            print("✓ 回测执行成功")
            summary = result.summary()
            print(f"  总收益率: {summary.get('total_return', 'N/A')}")
            print(f"  交易次数: {summary.get('total_trades', 0)}")
        else:
            print("✗ 回测返回类型错误")
            return False
        
        return True
        
    except Exception as e:
        print(f"✗ 策略基类测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_trade_executor():
    """测试交易执行器"""
    print("\n" + "="*60)
    print("测试交易执行器")
    print("="*60)
    
    try:
        from execution.trade_executor import TradeExecutor, ExecutionMode
        from execution.order_manager import Order, OrderType, OrderSide
        
        # 创建交易执行器
        executor = TradeExecutor(
            mode=ExecutionMode.SIMULATION,
            config={
                'commission_rate': 0.001,
                'slippage_rate': 0.001,
                'execution_delay_ms': 10
            }
        )
        
        # 创建测试订单
        orders = [
            Order(
                order_id="TEST_MARKET_BUY",
                symbol="AAPL",
                side=OrderSide.BUY,
                order_type=OrderType.MARKET,
                quantity=100
            ),
            Order(
                order_id="TEST_LIMIT_SELL",
                symbol="GOOGL",
                side=OrderSide.SELL,
                order_type=OrderType.LIMIT,
                quantity=50,
                limit_price=145.0
            )
        ]
        
        print(f"测试 {len(orders)} 个订单执行...")
        
        for order in orders:
            print(f"\n执行订单: {order.order_id}")
            result = executor.execute_order(order)
            
            print(f"  状态: {result.status.value}")
            
            if result.status.value == "filled":
                print(f"  成交数量: {result.filled_quantity}")
                print(f"  平均价格: {result.avg_price:.2f}")
                print(f"  手续费: {result.commission:.2f}")
                print(f"  滑点: {result.slippage:.4f}")
                print("  ✓ 订单执行成功")
            elif result.status.value == "pending":
                print(f"  原因: {result.metadata.get('reason', '等待执行')}")
                print("  ⏳ 订单等待执行")
            else:
                print(f"  错误: {result.error_message}")
                print("  ✗ 订单执行失败")
        
        # 获取统计信息
        stats = executor.get_execution_statistics()
        print(f"\n执行统计:")
        print(f"  总执行次数: {stats.get('total_executions', 0)}")
        print(f"  成功: {stats.get('successful_executions', 0)}")
        print(f"  失败: {stats.get('failed_executions', 0)}")
        
        if stats.get('total_executions', 0) > 0:
            print("✓ 交易执行器测试通过")
            return True
        else:
            print("✗ 没有订单被执行")
            return False
        
    except Exception as e:
        print(f"✗ 交易执行器测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_notification_system():
    """测试通知系统"""
    print("\n" + "="*60)
    print("测试通知系统")
    print("="*60)
    
    try:
        from notification.notification_manager import (
            NotificationManager, Notification, 
            NotificationType, NotificationPriority
        )
        from notification.console_notifier import ConsoleNotifier
        
        # 创建通知管理器
        config = {
            'console': {
                'enabled': True,
                'style': 'color',
                'show_timestamp': True
            }
        }
        
        notification_manager = NotificationManager(config)
        
        # 测试不同级别的通知
        test_notifications = [
            Notification(
                notification_id="TEST_INFO_001",
                type=NotificationType.SYSTEM,
                priority=NotificationPriority.LOW,
                title="系统测试通知",
                message="这是一条测试信息通知",
                source="TestSystem",
                category="test"
            ),
            Notification(
                notification_id="TEST_WARNING_001",
                type=NotificationType.RISK,
                priority=NotificationPriority.HIGH,
                title="风险警告测试",
                message="检测到异常波动，请注意风险",
                source="RiskMonitor",
                category="warning",
                metadata={'volatility': 0.15, 'threshold': 0.10}
            ),
            Notification(
                notification_id="TEST_TRADE_001",
                type=NotificationType.TRADE,
                priority=NotificationPriority.MEDIUM,
                title="交易执行测试",
                message="买入AAPL 100股 @ $175.50",
                source="TradeExecutor",
                category="trade",
                metadata={
                    'symbol': 'AAPL',
                    'quantity': 100,
                    'price': 175.50,
                    'total': 17550.00
                }
            )
        ]
        
        print(f"发送 {len(test_notifications)} 个测试通知...")
        
        success_count = 0
        for notification in test_notifications:
            print(f"\n通知: {notification.title}")
            print(f"  类型: {notification.type.value}")
            print(f"  优先级: {notification.priority.value}")
            
            # 发送通知
            sent = notification_manager.send_notification(notification)
            
            if sent:
                print("  ✓ 通知发送成功")
                success_count += 1
            else:
                print("  ✗ 通知发送失败")
        
        # 获取统计信息
        stats = notification_manager.get_statistics()
        print(f"\n通知统计:")
        print(f"  总通知数: {stats.get('total_notifications', 0)}")
        print(f"  成功: {stats.get('successful_notifications', 0)}")
        print(f"  失败: {stats.get('failed_notifications', 0)}")
        
        if success_count == len(test_notifications):
            print("✓ 通知系统测试通过")
            return True
        else:
            print(f"✗ 通知发送成功率: {success_count}/{len(test_notifications)}")
            return False
        
    except Exception as e:
        print(f"✗ 通知系统测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_indicators():
    """测试技术指标计算"""
    print("\n" + "="*60)
    print("测试技术指标计算")
    print("="*60)
    
    try:
        from utils.indicators import add_all_indicators
        
        # 创建测试数据
        dates = pd.date_range('2024-01-01', periods=100, freq='D')
        test_data = pd.DataFrame({
            'Open': 100 + np.cumsum(np.random.randn(100)) * 0.5,
            'High': 105 + np.cumsum(np.random.randn(100)) * 0.5,
            'Low': 95 + np.cumsum(np.random.randn(100)) * 0.5,
            'Close': 100 + np.cumsum(np.random.randn(100)),
            'Volume': np.random.randint(1000000, 5000000, 100)
        }, index=dates)
        
        print("原始数据形状:", test_data.shape)
        print("原始数据列:", test_data.columns.tolist())
        
        # 添加技术指标
        enhanced_data = add_all_indicators(test_data)
        
        print("\n增强数据形状:", enhanced_data.shape)
        print(f"新增指标数量: {len(enhanced_data.columns) - len(test_data.columns)}")
        
        # 检查关键指标是否存在
        required_indicators = [
            'SMA_20', 'SMA_50', 'EMA_12', 'EMA_26',
            'MACD', 'MACD_signal', 'MACD_hist',
            'RSI', 'BB_upper', 'BB_middle', 'BB_lower',
            'ATR', 'ADX', 'Stoch_K', 'Stoch_D'
        ]
        
        missing_indicators = []
        for indicator in required_indicators:
            if indicator in enhanced_data.columns:
                print(f"  ✓ {indicator}: {enhanced_data[indicator].iloc[-1]:.4f}")
            else:
                missing_indicators.append(indicator)
                print(f"  ✗ {indicator}: 不存在")
        
        if not missing_indicators:
            print("\n✓ 所有技术指标计算成功")
            return True
        else:
            print(f"\n✗ 缺少 {len(missing_indicators)} 个指标")
            return False
        
    except Exception as e:
        print(f"✗ 技术指标测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_main_system():
    """测试主系统集成"""
    print("\n" + "="*60)
    print("测试主系统集成")
    print("="*60)
    
    try:
        from main import TradingSystem
        
        # 检查配置文件是否存在
        config_path = "config/config.yaml"
        if not os.path.exists(config_path):
            print("✗ 配置文件不存在，请先创建")
            return False
        
        print("加载配置文件...")
        
        try:
            # 创建系统实例
            system = TradingSystem(config_path)
            print("✓ 系统初始化成功")
            
            # 测试系统状态
            print("\n获取系统状态...")
            portfolio_status = system.get_portfolio_status()
            
            print(f"  初始资金: {portfolio_status.get('initial_capital', 0):.2f}")
            print(f"  当前资金: {portfolio_status.get('cash', 0):.2f}")
            print(f"  总资产: {portfolio_status.get('total_equity', 0):.2f}")
            print(f"  持仓数量: {portfolio_status.get('position_count', 0)}")
            
            # 测试执行统计
            execution_stats = system.trade_executor.get_execution_statistics()
            print(f"  执行次数: {execution_stats.get('total_executions', 0)}")
            
            print("\n✓ 主系统集成测试通过")
            return True
            
        except Exception as e:
            print(f"✗ 系统初始化失败: {e}")
            import traceback
            traceback.print_exc()
            return False
        
    except Exception as e:
        print(f"✗ 主系统测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def run_all_tests():
    """运行所有测试"""
    print("开始股票交易系统测试")
    print("="*60)
    
    test_results = []
    
    # 运行各个测试
    tests = [
        ("数据下载器", test_data_downloader),
        ("配置管理器", test_config_manager),
        ("策略基类", test_strategy_base),
        ("交易执行器", test_trade_executor),
        ("通知系统", test_notification_system),
        ("技术指标", test_indicators),
        ("主系统集成", test_main_system)
    ]
    
    total_tests = len(tests)
    passed_tests = 0
    
    for test_name, test_func in tests:
        print(f"\n运行测试: {test_name}")
        print("-" * 40)
        
        start_time = time.time()
        
        try:
            result = test_func()
            elapsed = time.time() - start_time
            
            if result:
                print(f"✓ {test_name} 测试通过 (耗时: {elapsed:.2f}s)")
                passed_tests += 1
                test_results.append((test_name, True, elapsed))
            else:
                print(f"✗ {test_name} 测试失败 (耗时: {elapsed:.2f}s)")
                test_results.append((test_name, False, elapsed))
                
        except Exception as e:
            elapsed = time.time() - start_time
            print(f"✗ {test_name} 测试异常: {e} (耗时: {elapsed:.2f}s)")
            test_results.append((test_name, False, elapsed))
    
    # 输出总结
    print("\n" + "="*60)
    print("测试总结")
    print("="*60)
    
    print(f"总测试数: {total_tests}")
    print(f"通过: {passed_tests}")
    print(f"失败: {total_tests - passed_tests}")
    print(f"通过率: {(passed_tests/total_tests)*100:.1f}%")
    
    print("\n详细结果:")
    for test_name, passed, elapsed in test_results:
        status = "✓ 通过" if passed else "✗ 失败"
        print(f"  {test_name:20} {status:10} {elapsed:6.2f}s")
    
    print("\n" + "="*60)
    
    if passed_tests == total_tests:
        print("🎉 所有测试通过！系统准备就绪。")
        return True
    else:
        print("⚠️  部分测试失败，请检查相关模块。")
        return False


def cleanup():
    """清理测试文件"""
    print("\n清理测试文件...")
    
    files_to_clean = [
        "test_config.yaml",
        "test_cache",
        "test_results.json"
    ]
    
    for file_path in files_to_clean:
        if os.path.exists(file_path):
            if os.path.isdir(file_path):
                import shutil
                shutil.rmtree(file_path)
                print(f"  删除目录: {file_path}")
            else:
                os.remove(file_path)
                print(f"  删除文件: {file_path}")


if __name__ == "__main__":
    try:
        # 创建必要的目录
        os.makedirs("logs", exist_ok=True)
        os.makedirs("data", exist_ok=True)
        os.makedirs("cache", exist_ok=True)
        
        # 运行测试
        success = run_all_tests()
        
        # 清理
        cleanup()
        
        if success:
            print("\n系统测试完成！可以使用以下命令开始:")
            print("  python main.py download AAPL --start 2024-01-01 --end 2024-12-31")
            print("  python main.py run AAPL --strategy moving_average")
            print("  python main.py status")
            
            sys.exit(0)
        else:
            print("\n系统测试失败，请检查错误信息。")
            sys.exit(1)
            
    except KeyboardInterrupt:
        print("\n测试被用户中断")
        cleanup()
        sys.exit(1)
    except Exception as e:
        print(f"\n测试过程发生错误: {e}")
        import traceback
        traceback.print_exc()
        cleanup()
        sys.exit(1)