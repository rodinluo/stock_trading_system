#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据下载器模块
负责从不同数据源下载股票行情数据
"""

import yfinance as yf
import pandas as pd
import numpy as np
import requests
import time
import os
from typing import Dict, List, Optional, Tuple, Union
from datetime import datetime, timedelta
import logging
from dataclasses import dataclass
from concurrent.futures import ThreadPoolExecutor, as_completed

logger = logging.getLogger(__name__)


@dataclass
class StockData:
    """股票数据结构"""
    symbol: str
    data: pd.DataFrame
    metadata: Dict[str, any] = None
    
    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}
    
    @property
    def has_data(self) -> bool:
        """检查是否有数据"""
        return not self.data.empty
    
    def get_last_price(self) -> Optional[float]:
        """获取最新价格"""
        if self.has_data:
            return self.data['Close'].iloc[-1]
        return None
    
    def get_date_range(self) -> Optional[Tuple[datetime, datetime]]:
        """获取数据日期范围"""
        if self.has_data:
            return (self.data.index[0].to_pydatetime(), 
                    self.data.index[-1].to_pydatetime())
        return None


class DataDownloader:
    """数据下载器"""
    
    def __init__(self, config: Dict = None, cache_dir: str = "cache"):
        """
        初始化数据下载器
        
        Args:
            config: 配置字典
            cache_dir: 缓存目录
        """
        self.config = config or {}
        self.cache_dir = cache_dir
        self.max_workers = self.config.get('max_workers', 4)
        self.rate_limit = self.config.get('rate_limit', 10)
        
        # 确保缓存目录存在
        os.makedirs(self.cache_dir, exist_ok=True)
        
        # 初始化数据源
        self.data_sources = {
            'yahoo_finance': self._download_from_yahoo,
            'alpha_vantage': self._download_from_alpha_vantage,
        }
        
        logger.info(f"数据下载器初始化完成，缓存目录: {self.cache_dir}")
    
    def download_stock_data(
        self, 
        symbol: str, 
        start_date: Union[str, datetime], 
        end_date: Union[str, datetime],
        interval: str = '1d',
        data_source: str = 'yahoo_finance',
        use_cache: bool = True
    ) -> StockData:
        """
        下载股票数据
        
        Args:
            symbol: 股票代码
            start_date: 开始日期
            end_date: 结束日期
            interval: 数据间隔 ('1d', '1h', '5m', '1m')
            data_source: 数据源
            use_cache: 是否使用缓存
            
        Returns:
            StockData: 股票数据对象
        """
        logger.info(f"开始下载股票数据: {symbol} ({start_date} 到 {end_date})")
        
        # 检查缓存
        cache_key = f"{symbol}_{interval}_{start_date}_{end_date}"
        if use_cache:
            cached_data = self._load_from_cache(cache_key)
            if cached_data is not None:
                logger.info(f"从缓存加载数据: {symbol}")
                return cached_data
        
        # 根据数据源选择下载方法
        download_func = self.data_sources.get(data_source)
        if not download_func:
            raise ValueError(f"不支持的数据源: {data_source}")
        
        try:
            # 遵守速率限制
            time.sleep(1 / self.rate_limit)
            
            # 下载数据
            data_df = download_func(symbol, start_date, end_date, interval)
            
            if data_df.empty:
                logger.warning(f"股票 {symbol} 没有数据")
                return StockData(symbol=symbol, data=data_df)
            
            # 创建股票数据对象
            metadata = {
                'symbol': symbol,
                'interval': interval,
                'data_source': data_source,
                'download_time': datetime.now().isoformat(),
                'start_date': start_date,
                'end_date': end_date,
                'row_count': len(data_df),
                'columns': list(data_df.columns)
            }
            
            stock_data = StockData(symbol=symbol, data=data_df, metadata=metadata)
            
            # 保存到缓存
            if use_cache:
                self._save_to_cache(cache_key, stock_data)
            
            logger.info(f"股票 {symbol} 数据下载完成，共 {len(data_df)} 行")
            return stock_data
            
        except Exception as e:
            logger.error(f"下载股票 {symbol} 数据失败: {e}")
            return StockData(symbol=symbol, data=pd.DataFrame())
    
    def download_multiple_stocks(
        self,
        symbols: List[str],
        start_date: Union[str, datetime],
        end_date: Union[str, datetime],
        interval: str = '1d',
        data_source: str = 'yahoo_finance',
        use_cache: bool = True,
        max_concurrent: int = 5
    ) -> Dict[str, StockData]:
        """
        批量下载多只股票数据
        
        Args:
            symbols: 股票代码列表
            start_date: 开始日期
            end_date: 结束日期
            interval: 数据间隔
            data_source: 数据源
            use_cache: 是否使用缓存
            max_concurrent: 最大并发数
            
        Returns:
            Dict[str, StockData]: 股票数据字典
        """
        logger.info(f"开始批量下载 {len(symbols)} 只股票数据")
        
        results = {}
        with ThreadPoolExecutor(max_workers=min(max_concurrent, self.max_workers)) as executor:
            # 创建下载任务
            future_to_symbol = {
                executor.submit(
                    self.download_stock_data,
                    symbol, start_date, end_date, interval, data_source, use_cache
                ): symbol for symbol in symbols
            }
            
            # 处理完成的任务
            for future in as_completed(future_to_symbol):
                symbol = future_to_symbol[future]
                try:
                    stock_data = future.result()
                    results[symbol] = stock_data
                    logger.info(f"股票 {symbol} 下载完成")
                except Exception as e:
                    logger.error(f"股票 {symbol} 下载失败: {e}")
                    results[symbol] = StockData(symbol=symbol, data=pd.DataFrame())
        
        logger.info(f"批量下载完成，成功: {sum(1 for d in results.values() if d.has_data)}，失败: {sum(1 for d in results.values() if not d.has_data)}")
        return results
    
    def download_index_data(
        self,
        index_symbol: str,
        start_date: Union[str, datetime],
        end_date: Union[str, datetime],
        interval: str = '1d'
    ) -> StockData:
        """
        下载指数数据
        
        Args:
            index_symbol: 指数代码 (如: ^GSPC, ^IXIC)
            start_date: 开始日期
            end_date: 结束日期
            interval: 数据间隔
            
        Returns:
            StockData: 指数数据
        """
        return self.download_stock_data(
            index_symbol, start_date, end_date, interval, 'yahoo_finance'
        )
    
    def _download_from_yahoo(
        self, 
        symbol: str, 
        start_date: Union[str, datetime], 
        end_date: Union[str, datetime],
        interval: str
    ) -> pd.DataFrame:
        """
        从Yahoo Finance下载数据
        
        Args:
            symbol: 股票代码
            start_date: 开始日期
            end_date: 结束日期
            interval: 数据间隔
            
        Returns:
            pd.DataFrame: 股票数据
        """
        try:
            ticker = yf.Ticker(symbol)
            
            # 下载数据
            data = ticker.history(
                start=start_date,
                end=end_date,
                interval=interval,
                actions=True  # 包含分红和拆股信息
            )
            
            if data.empty:
                return pd.DataFrame()
            
            # 重命名列以保持一致性
            data.columns = [col.capitalize() for col in data.columns]
            
            # 添加技术指标
            data = self._add_technical_indicators(data)
            
            return data
            
        except Exception as e:
            logger.error(f"Yahoo Finance下载失败: {e}")
            return pd.DataFrame()
    
    def _download_from_alpha_vantage(
        self, 
        symbol: str, 
        start_date: Union[str, datetime], 
        end_date: Union[str, datetime],
        interval: str
    ) -> pd.DataFrame:
        """
        从Alpha Vantage下载数据
        注意: 需要API密钥
        """
        api_key = self.config.get('alpha_vantage_api_key')
        if not api_key:
            logger.error("Alpha Vantage API密钥未配置")
            return pd.DataFrame()
        
        # 这里可以实现Alpha Vantage的API调用
        # 由于需要API密钥，这里只提供框架
        logger.warning("Alpha Vantage下载功能需要API密钥，请先配置")
        return pd.DataFrame()
    
    def _add_technical_indicators(self, data: pd.DataFrame) -> pd.DataFrame:
        """
        添加技术指标到数据
        
        Args:
            data: 原始数据
            
        Returns:
            pd.DataFrame: 包含技术指标的数据
        """
        if data.empty:
            return data
        
        df = data.copy()
        
        # 简单移动平均
        df['SMA_20'] = df['Close'].rolling(window=20).mean()
        df['SMA_50'] = df['Close'].rolling(window=50).mean()
        df['SMA_200'] = df['Close'].rolling(window=200).mean()
        
        # 指数移动平均
        df['EMA_12'] = df['Close'].ewm(span=12, adjust=False).mean()
        df['EMA_26'] = df['Close'].ewm(span=26, adjust=False).mean()
        
        # MACD
        df['MACD'] = df['EMA_12'] - df['EMA_26']
        df['MACD_signal'] = df['MACD'].ewm(span=9, adjust=False).mean()
        df['MACD_hist'] = df['MACD'] - df['MACD_signal']
        
        # RSI
        delta = df['Close'].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / loss
        df['RSI'] = 100 - (100 / (1 + rs))
        
        # 布林带
        df['BB_middle'] = df['Close'].rolling(window=20).mean()
        bb_std = df['Close'].rolling(window=20).std()
        df['BB_upper'] = df['BB_middle'] + (bb_std * 2)
        df['BB_lower'] = df['BB_middle'] - (bb_std * 2)
        
        # 成交量指标
        df['Volume_SMA'] = df['Volume'].rolling(window=20).mean()
        df['Volume_Ratio'] = df['Volume'] / df['Volume_SMA']
        
        return df
    
    def _load_from_cache(self, cache_key: str) -> Optional[StockData]:
        """
        从缓存加载数据
        
        Args:
            cache_key: 缓存键
            
        Returns:
            Optional[StockData]: 缓存的股票数据，如果没有则返回None
        """
        cache_file = os.path.join(self.cache_dir, f"{cache_key}.pkl")
        
        if os.path.exists(cache_file):
            try:
                # 检查缓存是否过期
                mtime = os.path.getmtime(cache_file)
                cache_age = time.time() - mtime
                cache_duration = self.config.get('cache_duration', 3600)
                
                if cache_age > cache_duration:
                    logger.debug(f"缓存已过期: {cache_key} ({cache_age:.0f}秒)")
                    return None
                
                # 加载缓存数据
                import pickle
                with open(cache_file, 'rb') as f:
                    stock_data = pickle.load(f)
                
                logger.debug(f"从缓存加载: {cache_key}")
                return stock_data
                
            except Exception as e:
                logger.warning(f"加载缓存失败: {e}")
        
        return None
    
    def _save_to_cache(self, cache_key: str, stock_data: StockData):
        """
        保存数据到缓存
        
        Args:
            cache_key: 缓存键
            stock_data: 股票数据
        """
        try:
            cache_file = os.path.join(self.cache_dir, f"{cache_key}.pkl")
            
            import pickle
            with open(cache_file, 'wb') as f:
                pickle.dump(stock_data, f)
            
            logger.debug(f"数据保存到缓存: {cache_key}")
            
        except Exception as e:
            logger.warning(f"保存缓存失败: {e}")
    
    def clear_cache(self, older_than_days: int = 7):
        """
        清理过期缓存
        
        Args:
            older_than_days: 清理多少天前的缓存
        """
        import glob
        import os
        
        cache_files = glob.glob(os.path.join(self.cache_dir, "*.pkl"))
        cutoff_time = time.time() - (older_than_days * 24 * 3600)
        
        deleted_count = 0
        for cache_file in cache_files:
            try:
                if os.path.getmtime(cache_file) < cutoff_time:
                    os.remove(cache_file)
                    deleted_count += 1
            except Exception as e:
                logger.warning(f"清理缓存文件失败 {cache_file}: {e}")
        
        logger.info(f"缓存清理完成，删除了 {deleted_count} 个文件")


# 使用示例
if __name__ == "__main__":
    import logging
    
    # 配置日志
    logging.basicConfig(level=logging.INFO)
    
    # 创建数据下载器
    downloader = DataDownloader()
    
    # 下载单只股票数据
    stock_data = downloader.download_stock_data(
        symbol="AAPL",
        start_date="2024-01-01",
        end_date="2024-12-31",
        interval="1d"
    )
    
    if stock_data.has_data:
        print(f"AAPL数据下载成功，共 {len(stock_data.data)} 行")
        print(f"最新价格: {stock_data.get_last_price():.2f}")
        print(f"数据列: {stock_data.data.columns.tolist()}")
        print(f"\n前5行数据:")
        print(stock_data.data.head())
    else:
        print("AAPL数据下载失败")