#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据存储模块
负责股票数据的持久化存储和检索
"""

import sqlite3
import pandas as pd
import numpy as np
import json
import os
import logging
from typing import Dict, List, Optional, Union, Any
from datetime import datetime, timedelta
from pathlib import Path
import pickle

logger = logging.getLogger(__name__)


class DataStorage:
    """数据存储器"""
    
    def __init__(self, db_path: str = "data/stock_data.db"):
        """
        初始化数据存储器
        
        Args:
            db_path: 数据库文件路径
        """
        self.db_path = db_path
        self._init_database()
        logger.info(f"数据存储器初始化完成，数据库: {self.db_path}")
    
    def _init_database(self):
        """初始化数据库表结构"""
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # 创建股票基本信息表
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS stock_info (
            symbol TEXT PRIMARY KEY,
            name TEXT,
            exchange TEXT,
            sector TEXT,
            industry TEXT,
            country TEXT,
            market_cap REAL,
            pe_ratio REAL,
            dividend_yield REAL,
            last_updated TIMESTAMP,
            metadata TEXT
        )
        ''')
        
        # 创建股票日线数据表
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS stock_daily (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT,
            date DATE,
            open REAL,
            high REAL,
            low REAL,
            close REAL,
            volume INTEGER,
            adj_close REAL,
            dividend REAL,
            split REAL,
            UNIQUE(symbol, date)
        )
        ''')
        
        # 创建股票分钟数据表
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS stock_minute (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT,
            timestamp TIMESTAMP,
            open REAL,
            high REAL,
            low REAL,
            close REAL,
            volume INTEGER,
            interval TEXT,
            UNIQUE(symbol, timestamp, interval)
        )
        ''')
        
        # 创建技术指标表
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS technical_indicators (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT,
            date DATE,
            sma_20 REAL,
            sma_50 REAL,
            sma_200 REAL,
            ema_12 REAL,
            ema_26 REAL,
            macd REAL,
            macd_signal REAL,
            macd_hist REAL,
            rsi REAL,
            bb_upper REAL,
            bb_middle REAL,
            bb_lower REAL,
            volume_sma REAL,
            volume_ratio REAL,
            UNIQUE(symbol, date)
        )
        ''')
        
        # 创建数据源信息表
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS data_sources (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT,
            data_source TEXT,
            last_download TIMESTAMP,
            next_download TIMESTAMP,
            status TEXT,
            metadata TEXT
        )
        ''')
        
        # 创建索引以提高查询性能
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_stock_daily_symbol ON stock_daily(symbol)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_stock_daily_date ON stock_daily(date)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_stock_minute_symbol ON stock_minute(symbol)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_stock_minute_timestamp ON stock_minute(timestamp)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_tech_symbol_date ON technical_indicators(symbol, date)')
        
        conn.commit()
        conn.close()
        
        logger.info("数据库表结构初始化完成")
    
    def save_stock_data(self, stock_data, interval: str = '1d'):
        """
        保存股票数据到数据库
        
        Args:
            stock_data: StockData对象
            interval: 数据间隔 ('1d', '1h', '5m', '1m')
        """
        if not stock_data.has_data:
            logger.warning(f"股票 {stock_data.symbol} 没有数据，跳过保存")
            return False
        
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            symbol = stock_data.symbol
            data_df = stock_data.data
            metadata = stock_data.metadata or {}
            
            # 根据间隔选择表
            if interval in ['1d', '1wk', '1mo']:
                table_name = 'stock_daily'
                date_col = 'date'
            else:
                table_name = 'stock_minute'
                date_col = 'timestamp'
            
            # 批量插入数据
            for idx, row in data_df.iterrows():
                date_value = idx if isinstance(idx, (datetime, pd.Timestamp)) else idx
                
                if table_name == 'stock_daily':
                    cursor.execute(f'''
                    INSERT OR REPLACE INTO {table_name} 
                    (symbol, {date_col}, open, high, low, close, volume, adj_close, dividend, split)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (
                        symbol,
                        date_value,
                        row.get('Open', None),
                        row.get('High', None),
                        row.get('Low', None),
                        row.get('Close', None),
                        row.get('Volume', 0),
                        row.get('Adj Close', row.get('Close', None)),
                        row.get('Dividends', 0),
                        row.get('Stock Splits', 1)
                    ))
                else:
                    cursor.execute(f'''
                    INSERT OR REPLACE INTO {table_name} 
                    (symbol, {date_col}, open, high, low, close, volume, interval)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (
                        symbol,
                        date_value,
                        row.get('Open', None),
                        row.get('High', None),
                        row.get('Low', None),
                        row.get('Close', None),
                        row.get('Volume', 0),
                        interval
                    ))
            
            # 保存技术指标
            self._save_technical_indicators(symbol, data_df, cursor)
            
            # 更新数据源信息
            self._update_data_source_info(symbol, metadata.get('data_source', 'unknown'), cursor)
            
            conn.commit()
            logger.info(f"股票 {symbol} 数据保存成功，共 {len(data_df)} 行")
            
            return True
            
        except Exception as e:
            logger.error(f"保存股票 {symbol} 数据失败: {e}")
            return False
        
        finally:
            if 'conn' in locals():
                conn.close()
    
    def _save_technical_indicators(self, symbol: str, data_df: pd.DataFrame, cursor):
        """保存技术指标"""
        for idx, row in data_df.iterrows():
            date_value = idx if isinstance(idx, (datetime, pd.Timestamp)) else idx
            
            cursor.execute('''
            INSERT OR REPLACE INTO technical_indicators 
            (symbol, date, sma_20, sma_50, sma_200, ema_12, ema_26, macd, macd_signal, macd_hist, rsi, bb_upper, bb_middle, bb_lower, volume_sma, volume_ratio)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                symbol,
                date_value,
                row.get('SMA_20', None),
                row.get('SMA_50', None),
                row.get('SMA_200', None),
                row.get('EMA_12', None),
                row.get('EMA_26', None),
                row.get('MACD', None),
                row.get('MACD_signal', None),
                row.get('MACD_hist', None),
                row.get('RSI', None),
                row.get('BB_upper', None),
                row.get('BB_middle', None),
                row.get('BB_lower', None),
                row.get('Volume_SMA', None),
                row.get('Volume_Ratio', None)
            ))
    
    def _update_data_source_info(self, symbol: str, data_source: str, cursor):
        """更新数据源信息"""
        cursor.execute('''
        INSERT OR REPLACE INTO data_sources 
        (symbol, data_source, last_download, next_download, status)
        VALUES (?, ?, ?, ?, ?)
        ''', (
            symbol,
            data_source,
            datetime.now().isoformat(),
            (datetime.now() + timedelta(hours=1)).isoformat(),
            'success'
        ))
    
    def load_stock_data(
        self, 
        symbol: str, 
        start_date: Optional[Union[str, datetime]] = None,
        end_date: Optional[Union[str, datetime]] = None,
        interval: str = '1d',
        include_indicators: bool = True
    ) -> pd.DataFrame:
        """
        从数据库加载股票数据
        
        Args:
            symbol: 股票代码
            start_date: 开始日期
            end_date: 结束日期
            interval: 数据间隔
            include_indicators: 是否包含技术指标
            
        Returns:
            pd.DataFrame: 股票数据
        """
        try:
            conn = sqlite3.connect(self.db_path)
            
            # 根据间隔选择表
            if interval in ['1d', '1wk', '1mo']:
                table_name = 'stock_daily'
                date_col = 'date'
            else:
                table_name = 'stock_minute'
                date_col = 'timestamp'
            
            # 构建查询条件
            conditions = [f"symbol = '{symbol}'"]
            if start_date:
                conditions.append(f"{date_col} >= '{start_date}'")
            if end_date:
                conditions.append(f"{date_col} <= '{end_date}'")
            
            where_clause = " AND ".join(conditions)
            
            # 查询数据
            query = f"""
            SELECT {date_col}, open, high, low, close, volume, adj_close
            FROM {table_name}
            WHERE {where_clause}
            ORDER BY {date_col}
            """
            
            data_df = pd.read_sql_query(query, conn, parse_dates=[date_col])
            
            if data_df.empty:
                logger.warning(f"数据库中没有找到股票 {symbol} 的数据")
                return pd.DataFrame()
            
            # 设置日期为索引
            data_df.set_index(date_col, inplace=True)
            
            # 如果需要技术指标，加载并合并
            if include_indicators:
                indicators_df = self._load_technical_indicators(
                    symbol, start_date, end_date, conn
                )
                if not indicators_df.empty:
                    data_df = pd.concat([data_df, indicators_df], axis=1)
            
            logger.info(f"股票 {symbol} 数据加载成功，共 {len(data_df)} 行")
            return data_df
            
        except Exception as e:
            logger.error(f"加载股票 {symbol} 数据失败: {e}")
            return pd.DataFrame()
        
        finally:
            if 'conn' in locals():
                conn.close()
    
    def _load_technical_indicators(
        self, 
        symbol: str, 
        start_date: Optional[Union[str, datetime]],
        end_date: Optional[Union[str, datetime]],
        conn
    ) -> pd.DataFrame:
        """加载技术指标"""
        try:
            conditions = [f"symbol = '{symbol}'"]
            if start_date:
                conditions.append(f"date >= '{start_date}'")
            if end_date:
                conditions.append(f"date <= '{end_date}'")
            
            where_clause = " AND ".join(conditions)
            
            query = f"""
            SELECT date, sma_20, sma_50, sma_200, ema_12, ema_26, 
                   macd, macd_signal, macd_hist, rsi, 
                   bb_upper, bb_middle, bb_lower,
                   volume_sma, volume_ratio
            FROM technical_indicators
            WHERE {where_clause}
            ORDER BY date
            """
            
            indicators_df = pd.read_sql_query(query, conn, parse_dates=['date'])
            
            if not indicators_df.empty:
                indicators_df.set_index('date', inplace=True)
            
            return indicators_df
            
        except Exception as e:
            logger.warning(f"加载技术指标失败: {e}")
            return pd.DataFrame()
    
    def save_stock_info(self, symbol: str, info_dict: Dict[str, Any]):
        """
        保存股票基本信息
        
        Args:
            symbol: 股票代码
            info_dict: 股票信息字典
        """
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
            INSERT OR REPLACE INTO stock_info 
            (symbol, name, exchange, sector, industry, country, 
             market_cap, pe_ratio, dividend_yield, last_updated, metadata)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                symbol,
                info_dict.get('name', ''),
                info_dict.get('exchange', ''),
                info_dict.get('sector', ''),
                info_dict.get('industry', ''),
                info_dict.get('country', ''),
                info_dict.get('market_cap'),
                info_dict.get('pe_ratio'),
                info_dict.get('dividend_yield'),
                datetime.now().isoformat(),
                json.dumps(info_dict)
            ))
            
            conn.commit()
            logger.info(f"股票 {symbol} 基本信息保存成功")
            
        except Exception as e:
            logger.error(f"保存股票 {symbol} 基本信息失败: {e}")
        
        finally:
            if 'conn' in locals():
                conn.close()
    
    def load_stock_info(self, symbol: str) -> Optional[Dict[str, Any]]:
        """
        加载股票基本信息
        
        Args:
            symbol: 股票代码
            
        Returns:
            Optional[Dict]: 股票信息字典
        """
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
            SELECT * FROM stock_info WHERE symbol = ?
            ''', (symbol,))
            
            row = cursor.fetchone()
            
            if row:
                columns = [desc[0] for desc in cursor.description]
                info_dict = dict(zip(columns, row))
                
                # 解析metadata
                if info_dict.get('metadata'):
                    try:
                        metadata = json.loads(info_dict['metadata'])
                        info_dict.update(metadata)
                    except:
                        pass
                
                return info_dict
            
            return None
            
        except Exception as e:
            logger.error(f"加载股票 {symbol} 基本信息失败: {e}")
            return None
        
        finally:
            if 'conn' in locals():
                conn.close()
    
    def get_available_symbols(self) -> List[str]:
        """
        获取数据库中所有可用的股票代码
        
        Returns:
            List[str]: 股票代码列表
        """
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('SELECT DISTINCT symbol FROM stock_daily')
            symbols = [row[0] for row in cursor.fetchall()]
            
            logger.info(f"数据库中有 {len(symbols)} 只股票的数据")
            return symbols
            
        except Exception as e:
            logger.error(f"获取可用股票代码失败: {e}")
            return []
        
        finally:
            if 'conn' in locals():
                conn.close()
    
    def get_data_date_range(self, symbol: str) -> Optional[Dict[str, datetime]]:
        """
        获取股票数据的日期范围
        
        Args:
            symbol: 股票代码
            
        Returns:
            Optional[Dict]: 包含最早和最晚日期的字典
        """
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
            SELECT MIN(date), MAX(date) FROM stock_daily WHERE symbol = ?
            ''', (symbol,))
            
            row = cursor.fetchone()
            
            if row and row[0] and row[1]:
                return {
                    'min_date': datetime.strptime(row[0], '%Y-%m-%d'),
                    'max_date': datetime.strptime(row[1], '%Y-%m-%d')
                }
            
            return None
            
        except Exception as e:
            logger.error(f"获取股票 {symbol} 日期范围失败: {e}")
            return None
        
        finally:
            if 'conn' in locals():
                conn.close()
    
    def delete_stock_data(self, symbol: str):
        """
        删除指定股票的所有数据
        
        Args:
            symbol: 股票代码
        """
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # 删除所有相关表中的数据
            tables = ['stock_daily', 'stock_minute', 'technical_indicators', 
                     'stock_info', 'data_sources']
            
            for table in tables:
                cursor.execute(f'DELETE FROM {table} WHERE symbol = ?', (symbol,))
            
            conn.commit()
            logger.info(f"股票 {symbol} 的所有数据已删除")
            
        except Exception as e:
            logger.error(f"删除股票 {symbol} 数据失败: {e}")
        
        finally:
            if 'conn' in locals():
                conn.close()
    
    def optimize_database(self):
        """优化数据库性能"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # 执行VACUUM命令
            cursor.execute('VACUUM')
            
            # 重新分析统计信息
            cursor.execute('ANALYZE')
            
            conn.commit()
            logger.info("数据库优化完成")
            
        except Exception as e:
            logger.error(f"数据库优化失败: {e}")
        
        finally:
            if 'conn' in locals():
                conn.close()
    
    def get_database_stats(self) -> Dict[str, Any]:
        """
        获取数据库统计信息
        
        Returns:
            Dict: 数据库统计信息
        """
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            stats = {}
            
            # 获取表大小
            tables = ['stock_daily', 'stock_minute', 'technical_indicators', 'stock_info']
            for table in tables:
                cursor.execute(f'SELECT COUNT(*) FROM {table}')
                stats[f'{table}_count'] = cursor.fetchone()[0]
            
            # 获取文件大小
            if os.path.exists(self.db_path):
                stats['file_size_mb'] = os.path.getsize(self.db_path) / (1024 * 1024)
            
            return stats
            
        except Exception as e:
            logger.error(f"获取数据库统计信息失败: {e}")
            return {}
        
        finally:
            if 'conn' in locals():
                conn.close()


# 使用示例
if __name__ == "__main__":
    import logging
    
    # 配置日志
    logging.basicConfig(level=logging.INFO)
    
    # 创建数据存储器
    storage = DataStorage("test_stock_data.db")
    
    # 创建测试数据
    test_data = pd.DataFrame({
        'Open': [150.0, 151.0, 152.0],
        'High': [151.0, 152.0, 153.0],
        'Low': [149.0, 150.0, 151.0],
        'Close': [150.5, 151.5, 152.5],
        'Volume': [1000000, 1200000, 1100000],
        'Adj Close': [150.5, 151.5, 152.5],
        'Dividends': [0.0, 0.0, 0.0],
        'Stock Splits': [1.0, 1.0, 1.0],
        'SMA_20': [149.5, 150.0, 150.5],
        'RSI': [55.0, 56.0, 57.0]
    }, index=pd.date_range('2024-01-01', periods=3))
    
    # 创建StockData对象
    class MockStockData:
        def __init__(self, symbol, data):
            self.symbol = symbol
            self.data = data
            self.metadata = {'data_source': 'test'}
        
        @property
        def has_data(self):
            return not self.data.empty
    
    test_stock = MockStockData("TEST", test_data)
    
    # 保存数据
    storage.save_stock_data(test_stock)
    
    # 加载数据
    loaded_data = storage.load_stock_data("TEST", include_indicators=True)
    
    if not loaded_data.empty:
        print(f"测试数据加载成功，共 {len(loaded_data)} 行")
        print(f"\n数据内容:")
        print(loaded_data)
    
    # 获取数据库统计
    stats = storage.get_database_stats()
    print(f"\n数据库统计:")
    for key, value in stats.items():
        print(f"  {key}: {value}")
    
    # 清理测试数据库
    os.remove("test_stock_data.db")