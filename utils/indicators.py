#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
技术指标计算模块
提供常用的技术指标计算函数
"""

import pandas as pd
import numpy as np
from typing import List, Tuple, Dict, Optional, Union
import warnings
warnings.filterwarnings('ignore')


# ============================================================================
# 移动平均指标
# ============================================================================

def calculate_sma(series: pd.Series, window: int) -> pd.Series:
    """
    计算简单移动平均线 (SMA)
    
    Args:
        series: 价格序列 (如收盘价)
        window: 移动窗口大小
        
    Returns:
        pd.Series: SMA序列
    """
    return series.rolling(window=window).mean()


def calculate_ema(series: pd.Series, span: int, adjust: bool = False) -> pd.Series:
    """
    计算指数移动平均线 (EMA)
    
    Args:
        series: 价格序列
        span: 跨度 (相当于窗口)
        adjust: 是否调整
        
    Returns:
        pd.Series: EMA序列
    """
    return series.ewm(span=span, adjust=adjust).mean()


def calculate_wma(series: pd.Series, window: int) -> pd.Series:
    """
    计算加权移动平均线 (WMA)
    
    Args:
        series: 价格序列
        window: 窗口大小
        
    Returns:
        pd.Series: WMA序列
    """
    weights = np.arange(1, window + 1)
    return series.rolling(window).apply(lambda x: np.dot(x, weights) / weights.sum(), raw=True)


def calculate_hma(series: pd.Series, window: int) -> pd.Series:
    """
    计算赫尔移动平均线 (HMA)
    
    Args:
        series: 价格序列
        window: 窗口大小
        
    Returns:
        pd.Series: HMA序列
    """
    # 计算WMA
    wma1 = calculate_wma(series, window // 2)
    wma2 = calculate_wma(series, window)
    
    # 计算差值
    diff = 2 * wma1 - wma2
    
    # 计算最终的HMA
    hma = calculate_wma(diff, int(np.sqrt(window)))
    
    return hma


# ============================================================================
# 震荡指标
# ============================================================================

def calculate_rsi(series: pd.Series, period: int = 14) -> pd.Series:
    """
    计算相对强弱指数 (RSI)
    
    Args:
        series: 价格序列
        period: 计算周期
        
    Returns:
        pd.Series: RSI序列
    """
    delta = series.diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    
    rs = gain / loss
    rsi = 100 - (100 / (1 + rs))
    
    return rsi


def calculate_stochastic(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    k_period: int = 14,
    d_period: int = 3,
    smooth_k: int = 3
) -> Tuple[pd.Series, pd.Series]:
    """
    计算随机震荡指标 (Stochastic Oscillator)
    
    Args:
        high: 最高价序列
        low: 最低价序列
        close: 收盘价序列
        k_period: K线周期
        d_period: D线周期
        smooth_k: K线平滑周期
        
    Returns:
        Tuple[pd.Series, pd.Series]: %K线, %D线
    """
    # 计算%K
    lowest_low = low.rolling(window=k_period).min()
    highest_high = high.rolling(window=k_period).max()
    
    k_raw = 100 * (close - lowest_low) / (highest_high - lowest_low)
    k = k_raw.rolling(window=smooth_k).mean()  # 平滑K线
    
    # 计算%D
    d = k.rolling(window=d_period).mean()
    
    return k, d


def calculate_williams_r(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    period: int = 14
) -> pd.Series:
    """
    计算威廉指标 (Williams %R)
    
    Args:
        high: 最高价序列
        low: 最低价序列
        close: 收盘价序列
        period: 计算周期
        
    Returns:
        pd.Series: Williams %R序列
    """
    highest_high = high.rolling(window=period).max()
    lowest_low = low.rolling(window=period).min()
    
    williams_r = -100 * (highest_high - close) / (highest_high - lowest_low)
    
    return williams_r


def calculate_cci(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    period: int = 20
) -> pd.Series:
    """
    计算商品通道指数 (CCI)
    
    Args:
        high: 最高价序列
        low: 最低价序列
        close: 收盘价序列
        period: 计算周期
        
    Returns:
        pd.Series: CCI序列
    """
    # 计算典型价格
    typical_price = (high + low + close) / 3
    
    # 计算简单移动平均
    sma = calculate_sma(typical_price, period)
    
    # 计算平均偏差
    mean_deviation = typical_price.rolling(window=period).apply(
        lambda x: np.mean(np.abs(x - x.mean())), raw=True
    )
    
    # 计算CCI
    cci = (typical_price - sma) / (0.015 * mean_deviation)
    
    return cci


# ============================================================================
# 趋势指标
# ============================================================================

def calculate_macd(
    series: pd.Series,
    fast_period: int = 12,
    slow_period: int = 26,
    signal_period: int = 9
) -> Tuple[pd.Series, pd.Series, pd.Series]:
    """
    计算MACD指标
    
    Args:
        series: 价格序列
        fast_period: 快速EMA周期
        slow_period: 慢速EMA周期
        signal_period: 信号线周期
        
    Returns:
        Tuple[pd.Series, pd.Series, pd.Series]: MACD线, 信号线, 柱状图
    """
    # 计算EMA
    ema_fast = calculate_ema(series, fast_period)
    ema_slow = calculate_ema(series, slow_period)
    
    # 计算MACD线
    macd_line = ema_fast - ema_slow
    
    # 计算信号线
    signal_line = calculate_ema(macd_line, signal_period)
    
    # 计算柱状图
    histogram = macd_line - signal_line
    
    return macd_line, signal_line, histogram


def calculate_adx(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    period: int = 14
) -> Tuple[pd.Series, pd.Series, pd.Series]:
    """
    计算平均趋向指数 (ADX)
    
    Args:
        high: 最高价序列
        low: 最低价序列
        close: 收盘价序列
        period: 计算周期
        
    Returns:
        Tuple[pd.Series, pd.Series, pd.Series]: +DI, -DI, ADX
    """
    # 计算真实波幅
    tr1 = high - low
    tr2 = abs(high - close.shift())
    tr3 = abs(low - close.shift())
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    
    # 计算+DM和-DM
    up_move = high - high.shift()
    down_move = low.shift() - low
    
    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0)
    
    # 平滑TR、+DM、-DM
    tr_smooth = tr.rolling(window=period).sum()
    plus_dm_smooth = pd.Series(plus_dm, index=tr.index).rolling(window=period).sum()
    minus_dm_smooth = pd.Series(minus_dm, index=tr.index).rolling(window=period).sum()
    
    # 计算+DI和-DI
    plus_di = 100 * plus_dm_smooth / tr_smooth
    minus_di = 100 * minus_dm_smooth / tr_smooth
    
    # 计算DX
    dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di)
    
    # 计算ADX
    adx = calculate_ema(dx, period)
    
    return plus_di, minus_di, adx


def calculate_aroon(
    high: pd.Series,
    low: pd.Series,
    period: int = 25
) -> Tuple[pd.Series, pd.Series]:
    """
    计算Aroon指标
    
    Args:
        high: 最高价序列
        low: 最低价序列
        period: 计算周期
        
    Returns:
        Tuple[pd.Series, pd.Series]: Aroon Up, Aroon Down
    """
    # 计算Aroon Up
    high_idx = high.rolling(window=period).apply(lambda x: x.argmax(), raw=True)
    aroon_up = 100 * (period - high_idx) / period
    
    # 计算Aroon Down
    low_idx = low.rolling(window=period).apply(lambda x: x.argmin(), raw=True)
    aroon_down = 100 * (period - low_idx) / period
    
    return aroon_up, aroon_down


# ============================================================================
# 波动率指标
# ============================================================================

def calculate_bollinger_bands(
    series: pd.Series,
    window: int = 20,
    num_std: float = 2.0
) -> Tuple[pd.Series, pd.Series, pd.Series]:
    """
    计算布林带
    
    Args:
        series: 价格序列
        window: 移动窗口大小
        num_std: 标准差倍数
        
    Returns:
        Tuple[pd.Series, pd.Series, pd.Series]: 上轨, 中轨, 下轨
    """
    # 计算中轨 (SMA)
    middle_band = calculate_sma(series, window)
    
    # 计算标准差
    rolling_std = series.rolling(window=window).std()
    
    # 计算上下轨
    upper_band = middle_band + (rolling_std * num_std)
    lower_band = middle_band - (rolling_std * num_std)
    
    return upper_band, middle_band, lower_band


def calculate_atr(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    period: int = 14
) -> pd.Series:
    """
    计算平均真实波幅 (ATR)
    
    Args:
        high: 最高价序列
        low: 最低价序列
        close: 收盘价序列
        period: 计算周期
        
    Returns:
        pd.Series: ATR序列
    """
    # 计算真实波幅
    tr1 = high - low
    tr2 = abs(high - close.shift())
    tr3 = abs(low - close.shift())
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    
    # 计算ATR (使用SMA)
    atr = calculate_sma(tr, period)
    
    return atr


def calculate_keltner_channels(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    ema_period: int = 20,
    atr_period: int = 10,
    multiplier: float = 2.0
) -> Tuple[pd.Series, pd.Series, pd.Series]:
    """
    计算肯特纳通道
    
    Args:
        high: 最高价序列
        low: 最低价序列
        close: 收盘价序列
        ema_period: EMA周期
        atr_period: ATR周期
        multiplier: ATR倍数
        
    Returns:
        Tuple[pd.Series, pd.Series, pd.Series]: 上轨, 中轨, 下轨
    """
    # 计算中轨 (EMA)
    middle_line = calculate_ema(close, ema_period)
    
    # 计算ATR
    atr = calculate_atr(high, low, close, atr_period)
    
    # 计算上下轨
    upper_line = middle_line + (multiplier * atr)
    lower_line = middle_line - (multiplier * atr)
    
    return upper_line, middle_line, lower_line


# ============================================================================
# 成交量指标
# ============================================================================

def calculate_obv(close: pd.Series, volume: pd.Series) -> pd.Series:
    """
    计算能量潮指标 (OBV)
    
    Args:
        close: 收盘价序列
        volume: 成交量序列
        
    Returns:
        pd.Series: OBV序列
    """
    # 计算价格变化
    price_change = close.diff()
    
    # 计算OBV
    obv = pd.Series(0, index=close.index)
    obv.iloc[0] = volume.iloc[0]
    
    for i in range(1, len(close)):
        if price_change.iloc[i] > 0:
            obv.iloc[i] = obv.iloc[i-1] + volume.iloc[i]
        elif price_change.iloc[i] < 0:
            obv.iloc[i] = obv.iloc[i-1] - volume.iloc[i]
        else:
            obv.iloc[i] = obv.iloc[i-1]
    
    return obv


def calculate_vwap(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    volume: pd.Series
) -> pd.Series:
    """
    计算成交量加权平均价 (VWAP)
    
    Args:
        high: 最高价序列
        low: 最低价序列
        close: 收盘价序列
        volume: 成交量序列
        
    Returns:
        pd.Series: VWAP序列
    """
    # 计算典型价格
    typical_price = (high + low + close) / 3
    
    # 计算VWAP
    cumulative_tp_volume = (typical_price * volume).cumsum()
    cumulative_volume = volume.cumsum()
    vwap = cumulative_tp_volume / cumulative_volume
    
    return vwap


def calculate_mfi(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    volume: pd.Series,
    period: int = 14
) -> pd.Series:
    """
    计算资金流量指标 (MFI)
    
    Args:
        high: 最高价序列
        low: 最低价序列
        close: 收盘价序列
        volume: 成交量序列
        period: 计算周期
        
    Returns:
        pd.Series: MFI序列
    """
    # 计算典型价格
    typical_price = (high + low + close) / 3
    
    # 计算资金流
    money_flow = typical_price * volume
    
    # 判断正向和负向资金流
    price_change = typical_price.diff()
    
    positive_flow = np.where(price_change > 0, money_flow, 0)
    negative_flow = np.where(price_change < 0, money_flow, 0)
    
    # 计算资金比率
    positive_sum = pd.Series(positive_flow, index=close.index).rolling(window=period).sum()
    negative_sum = pd.Series(negative_flow, index=close.index).rolling(window=period).sum()
    
    money_ratio = positive_sum / negative_sum
    
    # 计算MFI
    mfi = 100 - (100 / (1 + money_ratio))
    
    return mfi


# ============================================================================
# 综合指标计算
# ============================================================================

def add_all_indicators(
    df: pd.DataFrame,
    include_volume_indicators: bool = True
) -> pd.DataFrame:
    """
    添加所有常用技术指标到数据框
    
    Args:
        df: 股票数据框，需要包含以下列:
            - Open, High, Low, Close, Volume
        include_volume_indicators: 是否包含成交量指标
        
    Returns:
        pd.DataFrame: 包含技术指标的数据框
    """
    result_df = df.copy()
    
    # 移动平均指标
    result_df['SMA_20'] = calculate_sma(result_df['Close'], 20)
    result_df['SMA_50'] = calculate_sma(result_df['Close'], 50)
    result_df['SMA_200'] = calculate_sma(result_df['Close'], 200)
    
    result_df['EMA_12'] = calculate_ema(result_df['Close'], 12)
    result_df['EMA_26'] = calculate_ema(result_df['Close'], 26)
    
    # MACD
    macd_line, signal_line, histogram = calculate_macd(result_df['Close'])
    result_df['MACD'] = macd_line
    result_df['MACD_signal'] = signal_line
    result_df['MACD_hist'] = histogram
    
    # RSI
    result_df['RSI'] = calculate_rsi(result_df['Close'], 14)
    
    # 布林带
    bb_upper, bb_middle, bb_lower = calculate_bollinger_bands(result_df['Close'])
    result_df['BB_upper'] = bb_upper
    result_df['BB_middle'] = bb_middle
    result_df['BB_lower'] = bb_lower
    
    # 随机指标
    k, d = calculate_stochastic(result_df['High'], result_df['Low'], result_df['Close'])
    result_df['Stoch_K'] = k
    result_df['Stoch_D'] = d
    
    # ATR
    result_df['ATR'] = calculate_atr(result_df['High'], result_df['Low'], result_df['Close'])
    
    # ADX
    plus_di, minus_di, adx = calculate_adx(result_df['High'], result_df['Low'], result_df['Close'])
    result_df['ADX'] = adx
    result_df['DI_plus'] = plus_di
    result_df['DI_minus'] = minus_di
    
    # 威廉指标
    result_df['Williams_R'] = calculate_williams_r(result_df['High'], result_df['Low'], result_df['Close'])
    
    # CCI
    result_df['CCI'] = calculate_cci(result_df['High'], result_df['Low'], result_df['Close'])
    
    # 肯特纳通道
    kc_upper, kc_middle, kc_lower = calculate_keltner_channels(
        result_df['High'], result_df['Low'], result_df['Close']
    )
    result_df['KC_upper'] = kc_upper
    result_df['KC_middle'] = kc_middle
    result_df['KC_lower'] = kc_lower
    
    if include_volume_indicators and 'Volume' in result_df.columns:
        # OBV
        result_df['OBV'] = calculate_obv(result_df['Close'], result_df['Volume'])
        
        # VWAP
        result_df['VWAP'] = calculate_vwap(
            result_df['High'], result_df['Low'], result_df['Close'], result_df['Volume']
        )
        
        # MFI
        result_df['MFI'] = calculate_mfi(
            result_df['High'], result_df['Low'], result_df['Close'], result_df['Volume']
        )
        
        # 成交量均线
        result_df['Volume_SMA_20'] = calculate_sma(result_df['Volume'], 20)
        result_df['Volume_ratio'] = result_df['Volume'] / result_df['Volume_SMA_20']
    
    return result_df


# ============================================================================
# 信号生成函数
# ============================================================================

def generate_crossover_signals(
    fast_series: pd.Series,
    slow_series: pd.Series,
    threshold: float = 0.0
) -> pd.Series:
    """
    生成交叉信号
    
    Args:
        fast_series: 快速线序列
        slow_series: 慢速线序列
        threshold: 阈值（避免微小波动的误判）
        
    Returns:
        pd.Series: 信号序列 (1: 金叉买入, -1: 死叉卖出, 0: 无信号)
    """
    # 计算差值
    diff = fast_series - slow_series
    
    # 生成信号
    signals = pd.Series(0, index=fast_series.index)
    
    # 金叉：快速线上穿慢速线
    golden_cross = (diff > threshold) & (diff.shift(1) <= threshold)
    signals[golden_cross] = 1
    
    # 死叉：快速线下穿慢速线
    death_cross = (diff < -threshold) & (diff.shift(1) >= -threshold)
    signals[death_cross] = -1
    
    return signals


def generate_overbought_oversold_signals(
    indicator: pd.Series,
    overbought_level: float = 70.0,
    oversold_level: float = 30.0
) -> pd.Series:
    """
    生成超买超卖信号
    
    Args:
        indicator: 震荡指标序列 (如RSI)
        overbought_level: 超买线
        oversold_level: 超卖线
        
    Returns:
        pd.Series: 信号序列 (1: 超卖买入, -1: 超买卖出, 0: 无信号)
    """
    signals = pd.Series(0, index=indicator.index)
    
    # 超卖买入信号
    oversold_entry = (indicator < oversold_level) & (indicator.shift(1) >= oversold_level)
    signals[oversold_entry] = 1
    
    # 超买卖出信号
    overbought_exit = (indicator > overbought_level) & (indicator.shift(1) <= overbought_level)
    signals[overbought_exit] = -1
    
    return signals


def generate_divergence_signals(
    price: pd.Series,
    indicator: pd.Series,
    lookback: int = 10
) -> pd.Series:
    """
    生成背离信号（简化版）
    
    Args:
        price: 价格序列
        indicator: 指标序列
        lookback: 回溯周期
        
    Returns:
        pd.Series: 信号序列 (1: 底背离买入, -1: 顶背离卖出, 0: 无信号)
    """
    signals = pd.Series(0, index=price.index)
    
    # 寻找局部极值点
    price_peaks = (price.shift(1) < price) & (price.shift(-1) < price)
    price_troughs = (price.shift(1) > price) & (price.shift(-1) > price)
    
    indicator_peaks = (indicator.shift(1) < indicator) & (indicator.shift(-1) < indicator)
    indicator_troughs = (indicator.shift(1) > indicator) & (indicator.shift(-1) > indicator)
    
    # 顶背离：价格创新高，指标不创新高
    for i in range(lookback, len(price)):
        if price_peaks.iloc[i]:
            # 检查最近的价格高点
            recent_price_high = price.iloc[i-lookback:i].max()
            recent_indicator_high = indicator.iloc[i-lookback:i].max()
            
            if price.iloc[i] > recent_price_high and indicator.iloc[i] < recent_indicator_high:
                signals.iloc[i] = -1  # 顶背离卖出
        
        # 底背离：价格创新低，指标不创新低
        elif price_troughs.iloc[i]:
            recent_price_low = price.iloc[i-lookback:i].min()
            recent_indicator_low = indicator.iloc[i-lookback:i].min()
            
            if price.iloc[i] < recent_price_low and indicator.iloc[i] > recent_indicator_low:
                signals.iloc[i] = 1  # 底背离买入
    
    return signals


# ============================================================================
# 性能评估函数
# ============================================================================

def calculate_returns(prices: pd.Series) -> pd.Series:
    """计算收益率序列"""
    return prices.pct_change()


def calculate_sharpe_ratio(returns: pd.Series, risk_free_rate: float = 0.0) -> float:
    """
    计算夏普比率
    
    Args:
        returns: 收益率序列
        risk_free_rate: 无风险利率
        
    Returns:
        float: 夏普比率
    """
    if len(returns) < 2:
        return 0.0
    
    excess_returns = returns - risk_free_rate / 252  # 日化无风险利率
    sharpe = np.sqrt(252) * excess_returns.mean() / excess_returns.std()
    
    return sharpe if not np.isnan(sharpe) else 0.0


def calculate_max_drawdown(prices: pd.Series) -> float:
    """
    计算最大回撤
    
    Args:
        prices: 价格序列
        
    Returns:
        float: 最大回撤（百分比）
    """
    cumulative_returns = (1 + prices.pct_change()).cumprod()
    running_max = cumulative_returns.expanding().max()
    drawdown = (cumulative_returns - running_max) / running_max
    
    return drawdown.min()


def calculate_sortino_ratio(
    returns: pd.Series,
    risk_free_rate: float = 0.0,
    target_return: float = 0.0
) -> float:
    """
    计算索提诺比率
    
    Args:
        returns: 收益率序列
        risk_free_rate: 无风险利率
        target_return: 目标收益率
        
    Returns:
        float: 索提诺比率
    """
    if len(returns) < 2:
        return 0.0
    
    excess_returns = returns - risk_free_rate / 252
    downside_returns = excess_returns[excess_returns < target_return]
    
    if len(downside_returns) == 0:
        return np.inf
    
    sortino = np.sqrt(252) * excess_returns.mean() / downside_returns.std()
    
    return sortino if not np.isnan(sortino) else 0.0


# ============================================================================
# 使用示例
# ============================================================================

if __name__ == "__main__":
    print("技术指标计算模块测试")
    print("="*60)
    
    # 创建测试数据
    np.random.seed(42)
    dates = pd.date_range('2024-01-01', periods=100, freq='D')
    test_data = pd.DataFrame({
        'Open': 100 + np.cumsum(np.random.randn(100)) * 0.5,
        'High': 105 + np.cumsum(np.random.randn(100)) * 0.5,
        'Low': 95 + np.cumsum(np.random.randn(100)) * 0.5,
        'Close': 100 + np.cumsum(np.random.randn(100)),
        'Volume': np.random.randint(1000000, 5000000, 100)
    }, index=dates)
    
    print(f"测试数据形状: {test_data.shape}")
    print(f"数据列: {test_data.columns.tolist()}")
    
    # 测试移动平均
    print("\n1. 移动平均指标:")
    sma_20 = calculate_sma(test_data['Close'], 20)
    ema_12 = calculate_ema(test_data['Close'], 12)
    
    print(f"  SMA(20) 最新值: {sma_20.iloc[-1]:.2f}")
    print(f"  EMA(12) 最新值: {ema_12.iloc[-1]:.2f}")
    
    # 测试MACD
    print("\n2. MACD指标:")
    macd_line, signal_line, histogram = calculate_macd(test_data['Close'])
    print(f"  MACD线最新值: {macd_line.iloc[-1]:.4f}")
    print(f"  信号线最新值: {signal_line.iloc[-1]:.4f}")
    print(f"  柱状图最新值: {histogram.iloc[-1]:.4f}")
    
    # 测试RSI
    print("\n3. RSI指标:")
    rsi = calculate_rsi(test_data['Close'])
    print(f"  RSI(14) 最新值: {rsi.iloc[-1]:.2f}")
    
    # 测试布林带
    print("\n4. 布林带:")
    bb_upper, bb_middle, bb_lower = calculate_bollinger_bands(test_data['Close'])
    print(f"  上轨最新值: {bb_upper.iloc[-1]:.2f}")
    print(f"  中轨最新值: {bb_middle.iloc[-1]:.2f}")
    print(f"  下轨最新值: {bb_lower.iloc[-1]:.2f}")
    
    # 测试综合指标添加
    print("\n5. 添加所有指标:")
    enhanced_data = add_all_indicators(test_data)
    print(f"  处理后数据形状: {enhanced_data.shape}")
    print(f"  新增指标数量: {len(enhanced_data.columns) - len(test_data.columns)}")
    print(f"  新增指标示例: {list(enhanced_data.columns[-5:])}")
    
    # 测试信号生成
    print("\n6. 信号生成:")
    crossover_signals = generate_crossover_signals(
        enhanced_data['SMA_20'], enhanced_data['SMA_50']
    )
    oversold_signals = generate_overbought_oversold_signals(enhanced_data['RSI'])
    
    print(f"  金叉/死叉信号数量: {(crossover_signals != 0).sum()}")
    print(f"  超买/超卖信号数量: {(oversold_signals != 0).sum()}")
    
    # 测试性能评估
    print("\n7. 性能评估:")
    returns = calculate_returns(test_data['Close'])
    sharpe = calculate_sharpe_ratio(returns)
    max_dd = calculate_max_drawdown(test_data['Close'])
    
    print(f"  夏普比率: {sharpe:.4f}")
    print(f"  最大回撤: {max_dd:.2%}")
    
    print("\n技术指标模块测试完成!")