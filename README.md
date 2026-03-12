# 股票交易辅助系统 (Stock Trading System)

![Python](https://img.shields.io/badge/python-3.8%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Version](https://img.shields.io/badge/version-1.0.0-orange)
![Status](https://img.shields.io/badge/status-beta-yellow)

一个完整的股票交易辅助系统，支持策略开发、回测、模拟交易和实时通知。

## 🌟 主要特性

### 📊 数据管理
- **多数据源支持**: Yahoo Finance, Alpha Vantage (需API密钥)
- **本地缓存**: 自动缓存下载的数据，提高加载速度
- **数据预处理**: 自动计算技术指标，数据清洗和格式化
- **批量下载**: 支持同时下载多只股票数据

### 🤖 交易策略
- **策略框架**: 基于类的策略设计，易于扩展
- **内置策略**: 
  - 移动平均交叉策略 (Moving Average Crossover)
  - RSI超买超卖策略 (RSI Overbought/Oversold)
  - MACD交叉策略 (MACD Crossover)
- **回测引擎**: 完整的回测系统，支持多种性能指标
- **信号生成**: 实时交易信号计算和验证

### 💰 交易执行
- **多种订单类型**: 市价单、限价单、止损单、止损限价单
- **模拟交易**: 逼真的市场模拟，包含滑点和手续费
- **风险管理**: 仓位管理、止损止盈、风险控制
- **投资组合跟踪**: 实时跟踪投资组合表现

### 🔔 通知系统
- **多渠道通知**: 控制台、电子邮件、Telegram
- **分级通知**: 调试、信息、警告、错误、严重
- **批量发送**: 支持批量通知和队列管理
- **自定义格式化**: 彩色输出、JSON格式、HTML消息

### ⚙️ 系统管理
- **配置文件**: YAML格式配置，易于管理和维护
- **模块化设计**: 高度解耦，各模块独立工作
- **任务调度**: 支持定时任务和自动化操作
- **日志系统**: 详细的日志记录，支持JSON格式

## 🚀 快速开始

### 安装依赖

```bash
# 创建虚拟环境
python -m venv venv
source venv/bin/activate  # Linux/Mac
# 或
venv\Scripts\activate  # Windows

# 安装依赖
pip install -r requirements.txt
```

### 基本使用

1. **下载数据**:
```bash
python main.py download AAPL --start 2024-01-01 --end 2024-12-31
```

2. **运行策略**:
```bash
python main.py run AAPL --strategy moving_average --start 2024-01-01 --end 2024-12-31
```

3. **批量运行**:
```bash
python main.py batch AAPL GOOGL TSLA --strategy rsi
```

4. **执行交易**:
```bash
python main.py trade AAPL buy 100 --type market
```

### 配置系统

编辑 `config/config.yaml` 文件:

```yaml
# 数据源配置
data_source:
  name: "yahoo_finance"
  cache_enabled: true
  cache_duration: 3600

# 策略配置
strategy:
  name: "moving_average"
  parameters:
    short_window: 20
    long_window: 50
    initial_capital: 100000.0
    commission: 0.001
    slippage: 0.001

# 通知配置
notification:
  enabled: true
  channels:
    console:
      enabled: true
    email:
      enabled: false
      smtp_server: "smtp.gmail.com"
      sender_email: "your-email@gmail.com"
      receiver_email: "receiver@example.com"
    telegram:
      enabled: false
      bot_token: "YOUR_BOT_TOKEN"
      chat_id: "YOUR_CHAT_ID"
```

## 📁 项目结构

```
stock_trading_system/
├── config/
│   ├── config.py           # 配置管理模块
│   └── config.yaml         # 配置文件
├── data/
│   ├── data_downloader.py  # 数据下载器
│   ├── data_formatter.py   # 数据格式化
│   ├── data_storage.py     # 数据存储
│   └── __init__.py
├── execution/
│   ├── trade_executor.py   # 交易执行器
│   ├── portfolio_manager.py # 投资组合管理
│   ├── order_manager.py    # 订单管理
│   ├── risk_manager.py     # 风险管理
│   └── __init__.py
├── strategy/
│   ├── base_strategy.py    # 策略基类
│   ├── moving_average.py   # 移动平均策略
│   ├── rsi_strategy.py     # RSI策略
│   ├── macd_strategy.py    # MACD策略
│   └── __init__.py
├── notification/
│   ├── notification_manager.py  # 通知管理器
│   ├── console_notifier.py      # 控制台通知
│   ├── email_notifier.py        # 邮件通知
│   ├── telegram_notifier.py     # Telegram通知
│   └── __init__.py
├── utils/
│   ├── logger.py           # 日志工具
│   ├── indicators.py       # 技术指标计算
│   └── __init__.py
├── main.py                 # 主程序入口
├── requirements.txt        # 依赖列表
├── setup.py               # 安装脚本
├── README.md              # 项目说明
├── LICENSE                # 许可证
└── .gitignore            # Git忽略文件
```

## 🔧 模块详解

### 策略模块 (strategy/)

- **BaseStrategy**: 所有策略的基类，定义了统一的接口
- **MovingAverageStrategy**: 移动平均交叉策略
- **RSIStrategy**: RSI超买超卖策略
- **MACDStrategy**: MACD交叉策略

每个策略都支持:
- 实时信号计算
- 完整的历史回测
- 性能指标评估
- 自定义参数配置

### 执行模块 (execution/)

- **TradeExecutor**: 模拟交易执行，支持多种订单类型
- **PortfolioManager**: 投资组合跟踪和报告
- **OrderManager**: 订单管理和状态跟踪
- **RiskManager**: 风险控制和仓位管理

### 数据模块 (data/)

- **DataDownloader**: 从多种数据源下载股票数据
- **DataFormatter**: 数据清洗和格式化
- **DataStorage**: 本地数据存储和管理

### 通知模块 (notification/)

- **NotificationManager**: 统一的通知分发和管理
- **ConsoleNotifier**: 彩色控制台输出
- **EmailNotifier**: 邮件通知支持
- **TelegramNotifier**: Telegram机器人通知

## 📈 策略示例

### 移动平均策略配置

```yaml
strategy:
  name: "moving_average"
  enabled: true
  parameters:
    short_window: 20    # 短期移动平均窗口
    long_window: 50     # 长期移动平均窗口
    initial_capital: 100000.0  # 初始资金
    commission: 0.001   # 手续费率 (0.1%)
    slippage: 0.001     # 滑点率 (0.1%)
```

### RSI策略配置

```yaml
strategy:
  name: "rsi"
  enabled: true
  parameters:
    rsi_period: 14      # RSI计算周期
    oversold_level: 30  # 超卖线
    overbought_level: 70 # 超买线
    position_size: 0.3  # 每次交易仓位比例
    stop_loss: 0.08     # 止损比例 (8%)
    take_profit: 0.15   # 止盈比例 (15%)
```

## 📊 性能指标

系统计算以下性能指标:

- **总收益率** (Total Return)
- **年化收益率** (Annualized Return)
- **夏普比率** (Sharpe Ratio)
- **最大回撤** (Maximum Drawdown)
- **胜率** (Win Rate)
- **盈利因子** (Profit Factor)
- **平均持有期** (Average Holding Period)

## 🛠️ 开发指南

### 添加新策略

1. 创建新的策略类，继承自 `BaseStrategy`:

```python
from strategy.base_strategy import BaseStrategy, TradeSignal

class NewStrategy(BaseStrategy):
    def calculate_signals(self, data: pd.DataFrame) -> List[TradeSignal]:
        # 实现信号计算逻辑
        pass
```

2. 在配置文件中添加策略配置:

```yaml
strategy:
  name: "new_strategy"
  parameters:
    # 自定义参数
```

### 添加新通知渠道

1. 创建新的通知器类，继承自 `BaseNotifier`:

```python
from notification.notifier import BaseNotifier

class NewNotifier(BaseNotifier):
    def send(self, notification: Notification) -> bool:
        # 实现发送逻辑
        pass
```

2. 在配置文件中启用新渠道:

```yaml
notification:
  channels:
    new_channel:
      enabled: true
      # 配置参数
```

## 📝 使用示例

### 示例1: 完整回测流程

```python
from main import TradingSystem

# 创建系统实例
system = TradingSystem("config/config.yaml")

# 下载数据
data = system.download_data("AAPL", "2024-01-01", "2024-12-31")

# 运行策略
result = system.run_strategy("AAPL", "moving_average", data=data)

# 显示结果
system.show_results(result, detailed=True)

# 导出结果
system.export_results(result, "results/AAPL_backtest.json")
```

### 示例2: 自动化交易

```python
from main import TradingSystem

# 创建系统实例
system = TradingSystem()

# 安排每日任务 (每天9:30执行)
system.schedule_daily_task(hour=9, minute=30)

# 任务将自动:
# 1. 下载最新数据
# 2. 为持仓股票运行策略
# 3. 执行交易信号
# 4. 发送通知
```

### 示例3: 批量分析

```python
from main import TradingSystem

# 创建系统实例
system = TradingSystem()

# 分析多个股票
symbols = ["AAPL", "GOOGL", "MSFT", "TSLA", "AMZN", "META"]

results = system.run_strategy_on_multiple_stocks(
    symbols=symbols,
    strategy_name="rsi",
    start_date="2024-01-01",
    end_date="2024-12-31"
)

# 分析结果
print(f"分析完成: {results['successful_stocks']}/{len(symbols)} 只股票成功")
print(f"平均收益率: {results['average_return']:.2%}")
```

## 🔒 安全性

- **配置安全**: 敏感信息(API密钥、密码)应从环境变量读取
- **数据加密**: 建议使用加密存储敏感数据
- **访问控制**: 实现适当的权限控制
- **审计日志**: 所有操作都有详细日志记录

## 📄 许可证

本项目采用 MIT 许可证。详见 [LICENSE](LICENSE) 文件。

## 🤝 贡献

欢迎提交问题报告和功能请求！

1. Fork 本仓库
2. 创建功能分支 (`git checkout -b feature/AmazingFeature`)
3. 提交更改 (`git commit -m 'Add some AmazingFeature'`)
4. 推送到分支 (`git push origin feature/AmazingFeature`)
5. 开启 Pull Request

## 📚 相关资源

- [Yahoo Finance API](https://pypi.org/project/yfinance/)
- [Pandas Technical Analysis](https://pypi.org/project/pandas-ta/)
- [TA-Lib](https://ta-lib.org/)
- [Telegram Bot API](https://core.telegram.org/bots/api)

## 📞 支持

如有问题，请:
1. 检查 [FAQ](#faq) 部分
2. 搜索 [Issues](https://github.com/yourusername/stock-trading-system/issues)
3. 创建新的 Issue

---

**免责声明**: 本系统仅供学习和研究使用。实际交易存在风险，请谨慎决策。作者不对任何投资损失负责。