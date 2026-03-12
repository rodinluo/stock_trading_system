#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据格式化器模块
负责股票数据的清洗、转换和格式化
"""

import pandas as pd
import numpy as np
import warnings
from typing import Dict, List, Optional, Union, Tuple
from datetime import datetime, timedelta
import logging

logger = logging.getLogger(__name__)


class DataFormatter:
    """数据格式化器"""
    
    def __init__(self):
        """初始化数据格式化器"""
        logger.info("数据格式化器初始化完成")
    
    def clean_stock_data(
        self, 
        data_df: pd.DataFrame,
        symbol: str = None,
        fill_method: str = 'ffill',
        drop_na_threshold: float = 0.3,
        remove_outliers: bool = True,
        outlier_threshold: float = 3.0
    ) -> pd.DataFrame:
        """
        清洗股票数据
        
        Args:
            data_df: 原始股票数据
            symbol: 股票代码（用于日志）
            fill_method: 填充方法 ('ffill', 'bfill', 'interpolate')
            drop_na_threshold: NA值比例阈值，超过此阈值则删除列
            remove_outliers: 是否移除异常值
            outlier_threshold: 异常值阈值（标准差倍数）
            
        Returns:
            pd.DataFrame: 清洗后的数据
        """
        if data_df.empty:
            logger.warning(f"股票 {symbol} 数据为空，无法清洗")
            return data_df
        
        df = data_df.copy()
        initial_shape = df.shape
        symbol_info = f"股票 {symbol}" if symbol else "数据"
        
        logger.info(f"开始清洗{symbol_info}数据，初始形状: {initial_shape}")
        
        # 1. 处理重复索引
        df = self._handle_duplicate_index(df)
        
        # 2. 处理缺失值
        df = self._handle_missing_values(df, fill_method, drop_na_threshold)
        
        # 3. 移除异常值
        if remove_outliers:
            df = self._remove_outliers(df, outlier_threshold)
        
        # 4. 验证数据一致性
        df = self._validate_data_consistency(df)
        
        # 5. 标准化列名和数据类型
        df = self._standardize_columns(df)
        
        final_shape = df.shape
        removed_rows = initial_shape[0] - final_shape[0]
        removed_cols = initial_shape[1] - final_shape[1]
        
        logger.info(f"{symbol_info}清洗完成，最终形状: {final_shape}")
        logger.info(f"移除了 {removed_rows} 行，{removed_cols} 列")
        
        return df
    
    def _handle_duplicate_index(self, df: pd.DataFrame) -> pd.DataFrame:
        """处理重复索引"""
        if df.index.duplicated().any():
            logger.warning(f"发现 {df.index.duplicated().sum()} 个重复索引，正在处理...")
            # 保留第一个出现的数据
            df = df[~df.index.duplicated(keep='first')]
        
        # 确保索引按时间排序
        df = df.sort_index()
        
        return df
    
    def _handle_missing_values(
        self, 
        df: pd.DataFrame, 
        fill_method: str, 
        drop_threshold: float
    ) -> pd.DataFrame:
        """处理缺失值"""
        # 计算每列的缺失值比例
        na_ratios = df.isna().sum() / len(df)
        
        # 删除缺失值比例超过阈值的列
        cols_to_drop = na_ratios[na_ratios > drop_threshold].index
        if len(cols_to_drop) > 0:
            logger.info(f"删除缺失值过多的列: {list(cols_to_drop)}")
            df = df.drop(columns=cols_to_drop)
        
        # 填充剩余缺失值
        if fill_method == 'ffill':
            df = df.ffill().bfill()  # 先向前填充，再向后填充
        elif fill_method == 'bfill':
            df = df.bfill().ffill()  # 先向后填充，再向前填充
        elif fill_method == 'interpolate':
            df = df.interpolate(method='linear').ffill().bfill()
        else:
            # 默认向前填充
            df = df.ffill().bfill()
        
        # 如果还有缺失值，删除包含缺失值的行
        if df.isna().any().any():
            initial_len = len(df)
            df = df.dropna()
            removed = initial_len - len(df)
            if removed > 0:
                logger.warning(f"删除包含缺失值的 {removed} 行")
        
        return df
    
    def _remove_outliers(self, df: pd.DataFrame, threshold: float) -> pd.DataFrame:
        """移除异常值"""
        numeric_cols = df.select_dtypes(include=[np.number]).columns
        
        for col in numeric_cols:
            if col in ['Volume', 'volume']:
                # 成交量可能为0，使用不同的处理方法
                continue
            
            # 计算Z-score
            z_scores = np.abs((df[col] - df[col].mean()) / df[col].std())
            
            # 标记异常值
            outliers = z_scores > threshold
            
            if outliers.any():
                outlier_count = outliers.sum()
                outlier_ratio = outlier_count / len(df)
                
                if outlier_ratio > 0.1:  # 如果异常值太多，可能不是真正的异常值
                    logger.debug(f"列 {col} 疑似异常值过多 ({outlier_ratio:.1%})，跳过处理")
                    continue
                
                # 用中位数填充异常值
                median_value = df[col].median()
                df.loc[outliers, col] = median_value
                
                logger.debug(f"列 {col}: 处理了 {outlier_count} 个异常值")
        
        return df
    
    def _validate_data_consistency(self, df: pd.DataFrame) -> pd.DataFrame:
        """验证数据一致性"""
        # 检查价格数据的合理性
        price_cols = ['Open', 'High', 'Low', 'Close', 'Adj Close']
        existing_price_cols = [col for col in price_cols if col in df.columns]
        
        for col in existing_price_cols:
            # 价格应为正数
            negative_prices = df[col] <= 0
            if negative_prices.any():
                logger.warning(f"列 {col} 有 {negative_prices.sum()} 个非正数值")
                # 用前一个有效值填充
                df.loc[negative_prices, col] = np.nan
                df[col] = df[col].ffill().bfill()
        
        # 检查高低价关系
        if 'High' in df.columns and 'Low' in df.columns:
            invalid_high_low = df['High'] < df['Low']
            if invalid_high_low.any():
                logger.warning(f"有 {invalid_high_low.sum()} 行 High < Low，正在修正...")
                # 交换高低价
                df.loc[invalid_high_low, ['High', 'Low']] = df.loc[invalid_high_low, ['Low', 'High']].values
        
        # 检查开盘收盘价在高低价范围内
        if all(col in df.columns for col in ['Open', 'High', 'Low', 'Close']):
            invalid_open = (df['Open'] < df['Low']) | (df['Open'] > df['High'])
            invalid_close = (df['Close'] < df['Low']) | (df['Close'] > df['High'])
            
            if invalid_open.any():
                logger.warning(f"有 {invalid_open.sum()} 行 Open 不在 High-Low 范围内")
                # 调整到范围内
                df.loc[invalid_open, 'Open'] = df.loc[invalid_open, ['High', 'Low']].mean(axis=1)
            
            if invalid_close.any():
                logger.warning(f"有 {invalid_close.sum()} 行 Close 不在 High-Low 范围内")
                # 调整到范围内
                df.loc[invalid_close, 'Close'] = df.loc[invalid_close, ['High', 'Low']].mean(axis=1)
        
        return df
    
    def _standardize_columns(self, df: pd.DataFrame) -> pd.DataFrame:
        """标准化列名和数据类型"""
        # 标准化列名
        column_mapping = {
            'open': 'Open',
            'high': 'High', 
            'low': 'Low',
            'close': 'Close',
            'volume': 'Volume',
            'adj_close': 'Adj Close',
            'adjclose': 'Adj Close',
            'adj_close': 'Adj Close',
        }
        
        df.columns = [column_mapping.get(col.lower(), col) for col in df.columns]
        
        # 确保数值列的类型
        numeric_cols = ['Open', 'High', 'Low', 'Close', 'Adj Close', 'Volume']
        for col in numeric_cols:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors='coerce')
        
        return df
    
    def resample_data(
        self, 
        data_df: pd.DataFrame, 
        freq: str,
        agg_method: str = 'ohlc'
    ) -> pd.DataFrame:
        """
        重采样数据到不同频率
        
        Args:
            data_df: 原始数据
            freq: 目标频率 ('D', 'W', 'M', 'H', '30min', '15min')
            agg_method: 聚合方法 ('ohlc', 'mean', 'last')
            
        Returns:
            pd.DataFrame: 重采样后的数据
        """
        if data_df.empty:
            return data_df
        
        df = data_df.copy()
        
        # 确保索引是DatetimeIndex
        if not isinstance(df.index, pd.DatetimeIndex):
            try:
                df.index = pd.to_datetime(df.index)
            except Exception as e:
                logger.error(f"无法转换索引为时间格式: {e}")
                return df
        
        logger.info(f"开始重采样数据，从 {df.index.freq} 到 {freq}")
        
        try:
            if agg_method == 'ohlc':
                # OHLC聚合（开盘、最高、最低、收盘）
                resampled = df.resample(freq).agg({
                    'Open': 'first',
                    'High': 'max',
                    'Low': 'min',
                    'Close': 'last',
                    'Volume': 'sum'
                })
                
                # 填充缺失的OHLC值
                if 'Open' in resampled.columns:
                    resampled['Open'] = resampled['Open'].ffill()
                if 'Close' in resampled.columns:
                    resampled['Close'] = resampled['Close'].ffill().bfill()
                if 'High' in resampled.columns:
                    resampled['High'] = resampled[['Open', 'Close', 'High']].max(axis=1)
                if 'Low' in resampled.columns:
                    resampled['Low'] = resampled[['Open', 'Close', 'Low']].min(axis=1)
            
            elif agg_method == 'mean':
                # 均值聚合
                resampled = df.resample(freq).mean()
            
            elif agg_method == 'last':
                # 最后值聚合
                resampled = df.resample(freq).last()
            
            else:
                logger.warning(f"不支持的聚合方法: {agg_method}，使用默认OHLC")
                resampled = df.resample(freq).agg({
                    'Open': 'first',
                    'High': 'max',
                    'Low': 'min',
                    'Close': 'last',
                    'Volume': 'sum'
                })
            
            # 删除全为NaN的行
            resampled = resampled.dropna(how='all')
            
            logger.info(f"重采样完成，原始数据 {len(df)} 行 -> 重采样后 {len(resampled)} 行")
            return resampled
            
        except Exception as e:
            logger.error(f"重采样失败: {e}")
            return df
    
    def calculate_returns(
        self, 
        data_df: pd.DataFrame, 
        price_col: str = 'Close',
        return_type: str = 'log',
        periods: int = 1
    ) -> pd.DataFrame:
        """
        计算收益率
        
        Args:
            data_df: 价格数据
            price_col: 价格列名
            return_type: 收益率类型 ('log', 'simple', 'percent')
            periods: 计算周期
            
        Returns:
            pd.DataFrame: 包含收益率的数据
        """
        if data_df.empty or price_col not in data_df.columns:
            return data_df
        
        df = data_df.copy()
        
        if return_type == 'log':
            # 对数收益率
            df[f'{price_col}_Return'] = np.log(df[price_col] / df[price_col].shift(periods))
        
        elif return_type == 'simple':
            # 简单收益率
            df[f'{price_col}_Return'] = df[price_col].pct_change(periods)
        
        elif return_type == 'percent':
            # 百分比变化
            df[f'{price_col}_Return'] = df[price_col].pct_change(periods) * 100
        
        else:
            logger.warning(f"不支持的收益率类型: {return_type}，使用对数收益率")
            df[f'{price_col}_Return'] = np.log(df[price_col] / df[price_col].shift(periods))
        
        # 计算累计收益率
        df[f'{price_col}_CumReturn'] = (1 + df[f'{price_col}_Return'].fillna(0)).cumprod() - 1
        
        return df
    
    def normalize_data(
        self, 
        data_df: pd.DataFrame, 
        method: str = 'minmax',
        columns: List[str] = None
    ) -> pd.DataFrame:
        """
        数据标准化
        
        Args:
            data_df: 原始数据
            method: 标准化方法 ('minmax', 'zscore', 'robust')
            columns: 需要标准化的列，None表示所有数值列
            
        Returns:
            pd.DataFrame: 标准化后的数据
        """
        if data_df.empty:
            return data_df
        
        df = data_df.copy()
        
        # 确定需要标准化的列
        if columns is None:
            numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
        else:
            numeric_cols = [col for col in columns if col in df.columns]
        
        if not numeric_cols:
            logger.warning("没有找到数值列进行标准化")
            return df
        
        logger.info(f"开始标准化 {len(numeric_cols)} 个数值列，方法: {method}")
        
        from sklearn.preprocessing import MinMaxScaler, StandardScaler, RobustScaler
        
        if method == 'minmax':
            scaler = MinMaxScaler()
        elif method == 'zscore':
            scaler = StandardScaler()
        elif method == 'robust':
            scaler = RobustScaler()
        else:
            logger.warning(f"不支持的标准化方法: {method}，使用minmax")
            scaler = MinMaxScaler()
        
        # 应用标准化
        df[numeric_cols] = scaler.fit_transform(df[numeric_cols])
        
        # 重命名列以表示已标准化
        df.columns = [f"{col}_norm" if col in numeric_cols else col for col in df.columns]
        
        return df
    
    def create_features(
        self, 
        data_df: pd.DataFrame,
        feature_types: List[str] = None
    ) -> pd.DataFrame:
        """
        创建特征工程
        
        Args:
            data_df: 原始数据
            feature_types: 特征类型列表
            
        Returns:
            pd.DataFrame: 包含新特征的数据
        """
        if data_df.empty:
            return data_df
        
        df = data_df.copy()
        
        # 默认特征类型
        if feature_types is None:
            feature_types = ['price_features', 'volume_features', 'technical_features', 'time_features']
        
        logger.info(f"开始创建特征，类型: {feature_types}")
        
        # 价格特征
        if 'price_features' in feature_types:
            df = self._create_price_features(df)
        
        # 成交量特征
        if 'volume_features' in feature_types:
            df = self._create_volume_features(df)
        
        # 技术指标特征
        if 'technical_features' in feature_types:
            df = self._create_technical_features(df)
        
        # 时间特征
        if 'time_features' in feature_types:
            df = self._create_time_features(df)
        
        # 滞后特征
        if 'lag_features' in feature_types:
            df = self._create_lag_features(df)
        
        logger.info(f"特征创建完成，新增 {len(df.columns) - len(data_df.columns)} 个特征列")
        return df
    
    def _create_price_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """创建价格相关特征"""
        price_cols = ['Open', 'High', 'Low', 'Close']
        existing_price_cols = [col for col in price_cols if col in df.columns]
        
        if not existing_price_cols:
            return df
        
        if 'Close' in df.columns:
            # 价格变化
            df['Price_Change'] = df['Close'].diff()
            df['Price_Pct_Change'] = df['Close'].pct_change()
            
            # 价格范围
            if 'High' in df.columns and 'Low' in df.columns:
                df['Price_Range'] = df['High'] - df['Low']
                df['Price_Range_Pct'] = df['Price_Range'] / df['Close']
            
            # 价格位置（在当日高低范围内的位置）
            if all(col in df.columns for col in ['Close', 'High', 'Low']):
                df['Price_Position'] = (df['Close'] - df['Low']) / (df['High'] - df['Low']).replace(0, np.nan)
        
        return df
    
    def _create_volume_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """创建成交量相关特征"""
        if 'Volume' not in df.columns:
            return df
        
        # 成交量变化
        df['Volume_Change'] = df['Volume'].diff()
        df['Volume_Pct_Change'] = df['Volume'].pct_change()
        
        # 成交量移动平均
        windows = [5, 10, 20, 50]
        for window in windows:
            df[f'Volume_MA_{window}'] = df['Volume'].rolling(window=window).mean()
            df[f'Volume_Ratio_{window}'] = df['Volume'] / df[f'Volume_MA_{window}']
        
        # 成交量异常
        df['Volume_ZScore'] = (df['Volume'] - df['Volume'].mean()) / df['Volume'].std()
        
        return df
    
    def _create_technical_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """创建技术指标特征"""
        if 'Close' not in df.columns:
            return df
        
        # 移动平均线
        windows = [5, 10, 20, 50, 100, 200]
        for window in windows:
            df[f'MA_{window}'] = df['Close'].rolling(window=window).mean()
            
            # 价格与均线的关系
            df[f'Price_vs_MA_{window}'] = df['Close'] / df[f'MA_{window}']
            df[f'Price_Above_MA_{window}'] = (df['Close'] > df[f'MA_{window}']).astype(int)
        
        # 移动平均线交叉
        if all(col in df.columns for col in ['MA_20', 'MA_50']):
            df['MA_20_Cross_MA_50'] = (df['MA_20'] > df['MA_50']).astype(int)
            df['MA_Crossover'] = df['MA_20_Cross_MA_50'].diff().fillna(0)
        
        # 波动率
        df['Daily_Return'] = df['Close'].pct_change()
        df['Volatility_20'] = df['Daily_Return'].rolling(window=20).std()
        df['Volatility_50'] = df['Daily_Return'].rolling(window=50).std()
        
        return df
    
    def _create_time_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """创建时间特征"""
        if not isinstance(df.index, pd.DatetimeIndex):
            return df
        
        # 日期特征
        df['Day_of_Week'] = df.index.dayofweek
        df['Day_of_Month'] = df.index.day
        df['Month'] = df.index.month
        df['Quarter'] = df.index.quarter
        df['Year'] = df.index.year
        
        # 是否为月初/月末
        df['Is_Month_Start'] = df.index.is_month_start.astype(int)
        df['Is_Month_End'] = df.index.is_month_end.astype(int)
        
        # 是否为季度初/季度末
        df['Is_Quarter_Start'] = df.index.is_quarter_start.astype(int)
        df['Is_Quarter_End'] = df.index.is_quarter_end.astype(int)
        
        # 是否为年初/年末
        df['Is_Year_Start'] = df.index.is_year_start.astype(int)
        df['Is_Year_End'] = df.index.is_year_end.astype(int)
        
        # 周内日期（one-hot编码）
        day_names = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
        for i, day in enumerate(day_names):
            df[f'Day_{day}'] = (df['Day_of_Week'] == i).astype(int)
        
        return df
    
    def _create_lag_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """创建滞后特征"""
        if 'Close' not in df.columns:
            return df
        
        # 价格滞后特征
        lags = [1, 2, 3, 5, 10, 20]
        for lag in lags:
            df[f'Close_Lag_{lag}'] = df['Close'].shift(lag)
            df[f'Return_Lag_{lag}'] = df['Close'].pct_change().shift(lag)
        
        # 成交量滞后特征
        if 'Volume' in df.columns:
            for lag in [1, 2, 3]:
                df[f'Volume_Lag_{lag}'] = df['Volume'].shift(lag)
        
        return df
    
    def format_for_display(
        self, 
        data_df: pd.DataFrame,
        format_type: str = 'markdown',
        max_rows: int = 10,
        max_cols: int = 10
    ) -> str:
        """
        格式化数据用于显示
        
        Args:
            data_df: 数据
            format_type: 格式类型 ('markdown', 'html', 'text')
            max_rows: 最大显示行数
            max_cols: 最大显示列数
            
        Returns:
            str: 格式化后的字符串
        """
        if data_df.empty:
            return "数据为空"
        
        df = data_df.copy()
        
        # 限制行数和列数
        if len(df) > max_rows:
            df_display = pd.concat([df.head(max_rows//2), df.tail(max_rows//2)])
            row_info = f"（显示前{max_rows//2}行和后{max_rows//2}行，共{len(data_df)}行）"
        else:
            df_display = df
            row_info = f"（共{len(df)}行）"
        
        if len(df.columns) > max_cols:
            df_display = df_display.iloc[:, :max_cols]
            col_info = f"（显示前{max_cols}列，共{len(data_df.columns)}列）"
        else:
            col_info = f"（共{len(df.columns)}列）"
        
        if format_type == 'markdown':
            # Markdown格式
            result = f"## 数据预览 {row_info} {col_info}\n\n"
            result += df_display.to_markdown()
            
        elif format_type == 'html':
            # HTML格式
            result = f"<h3>数据预览 {row_info} {col_info}</h3>"
            result += df_display.to_html()
            
        else:
            # 文本格式
            result = f"数据预览 {row_info} {col_info}\n"
            result += "=" * 50 + "\n"
            result += str(df_display)
        
        # 添加统计信息
        if format_type == 'markdown':
            result += "\n\n### 统计信息\n"
            result += f"- 数据形状: {data_df.shape[0]} 行 × {data_df.shape[1]} 列\n"
            result += f"- 日期范围: {data_df.index.min()} 到 {data_df.index.max()}\n"
            
            if 'Close' in data_df.columns:
                result += f"- 最新价格: {data_df['Close'].iloc[-1]:.2f}\n"
                returns = data_df['Close'].pct_change().dropna()
                if len(returns) > 0:
                    result += f"- 平均日收益率: {returns.mean():.4f}\n"
                    result += f"- 收益率波动率: {returns.std():.4f}\n"
        
        return result


# 使用示例
if __name__ == "__main__":
    import logging
    
    # 配置日志
    logging.basicConfig(level=logging.INFO)
    
    # 创建数据格式化器
    formatter = DataFormatter()
    
    # 创建测试数据
    dates = pd.date_range('2024-01-01', periods=100, freq='D')
    test_data = pd.DataFrame({
        'Open': np.random.normal(100, 5, 100).cumsum(),
        'High': np.random.normal(105, 5, 100).cumsum(),
        'Low': np.random.normal(95, 5, 100).cumsum(),
        'Close': np.random.normal(100, 5, 100).cumsum(),
        'Volume': np.random.randint(1000000, 5000000, 100),
    }, index=dates)
    
    # 故意添加一些问题数据
    test_data.iloc[10, 0] = np.nan  # 缺失值
    test_data.iloc[20, 1] = 10000   # 异常值
    test_data.iloc[30, 2] = -10     # 负价格
    
    print("原始数据:")
    print(test_data.head())
    print(f"\n数据形状: {test_data.shape}")
    
    # 清洗数据
    cleaned_data = formatter.clean_stock_data(test_data, symbol="TEST")
    
    print("\n清洗后数据:")
    print(cleaned_data.head())
    print(f"\n清洗后形状: {cleaned_data.shape}")
    
    # 计算收益率
    data_with_returns = formatter.calculate_returns(cleaned_data)
    
    print("\n包含收益率的数据:")
    print(data_with_returns[['Close', 'Close_Return', 'Close_CumReturn']].head())
    
    # 创建特征
    data_with_features = formatter.create_features(cleaned_data)
    
    print("\n包含特征的数据列:")
    print(data_with_features.columns.tolist())
    
    # 格式化显示
    display_text = formatter.format_for_display(cleaned_data, format_type='markdown', max_rows=5)
    print("\n格式化显示:")
    print(display_text)