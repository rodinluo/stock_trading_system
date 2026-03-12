#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
配置文件模块
负责系统配置的加载和管理
"""

import os
import yaml
import json
from typing import Dict, Any, Optional
from dataclasses import dataclass, field, asdict


@dataclass
class DataSourceConfig:
    """数据源配置"""
    name: str = "yahoo_finance"
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    rate_limit: int = 10  # 每秒请求限制
    cache_enabled: bool = True
    cache_duration: int = 3600  # 缓存时间（秒）


@dataclass
class DatabaseConfig:
    """数据库配置"""
    type: str = "sqlite"
    path: str = "data/stock_data.db"
    host: Optional[str] = None
    port: Optional[int] = None
    username: Optional[str] = None
    password: Optional[str] = None


@dataclass
class StrategyConfig:
    """策略配置"""
    name: str = "moving_average"
    enabled: bool = True
    parameters: Dict[str, Any] = field(default_factory=lambda: {
        "short_window": 20,
        "long_window": 50,
        "initial_capital": 100000.0,
        "commission": 0.001,  # 0.1%手续费
        "slippage": 0.001,    # 0.1%滑点
    })


@dataclass
class NotificationConfig:
    """通知配置"""
    enabled: bool = True
    channels: Dict[str, Dict[str, Any]] = field(default_factory=lambda: {
        "console": {"enabled": True},
        "email": {
            "enabled": False,
            "smtp_server": "smtp.gmail.com",
            "smtp_port": 587,
            "sender_email": "",
            "sender_password": "",
            "receiver_email": ""
        },
        "telegram": {
            "enabled": False,
            "bot_token": "",
            "chat_id": ""
        }
    })


@dataclass
class SystemConfig:
    """系统配置"""
    data_source: DataSourceConfig = field(default_factory=DataSourceConfig)
    database: DatabaseConfig = field(default_factory=DatabaseConfig)
    strategy: StrategyConfig = field(default_factory=StrategyConfig)
    notification: NotificationConfig = field(default_factory=NotificationConfig)
    logging_level: str = "INFO"
    data_dir: str = "data"
    cache_dir: str = "cache"
    max_workers: int = 4


class ConfigManager:
    """配置管理器"""
    
    def __init__(self, config_path: str = None):
        self.config_path = config_path or "config/config.yaml"
        self.config = None
        
    def load(self) -> SystemConfig:
        """加载配置文件"""
        if not os.path.exists(self.config_path):
            print(f"配置文件不存在: {self.config_path}，使用默认配置")
            return self._create_default_config()
        
        try:
            with open(self.config_path, 'r', encoding='utf-8') as f:
                config_data = yaml.safe_load(f)
            
            # 将字典转换为配置对象
            self.config = self._dict_to_config(config_data)
            print(f"配置文件加载成功: {self.config_path}")
            return self.config
            
        except Exception as e:
            print(f"配置文件加载失败: {e}，使用默认配置")
            return self._create_default_config()
    
    def save(self, config: SystemConfig = None, path: str = None):
        """保存配置文件"""
        save_path = path or self.config_path
        os.makedirs(os.path.dirname(save_path), exist_ok=True)
        
        config_to_save = config or self.config
        if config_to_save is None:
            raise ValueError("没有可保存的配置")
        
        try:
            config_dict = self._config_to_dict(config_to_save)
            with open(save_path, 'w', encoding='utf-8') as f:
                yaml.dump(config_dict, f, default_flow_style=False, allow_unicode=True)
            print(f"配置文件保存成功: {save_path}")
        except Exception as e:
            print(f"配置文件保存失败: {e}")
    
    def _create_default_config(self) -> SystemConfig:
        """创建默认配置"""
        self.config = SystemConfig()
        return self.config
    
    def _dict_to_config(self, data: Dict) -> SystemConfig:
        """将字典转换为配置对象"""
        return SystemConfig(
            data_source=DataSourceConfig(**data.get('data_source', {})),
            database=DatabaseConfig(**data.get('database', {})),
            strategy=StrategyConfig(**data.get('strategy', {})),
            notification=NotificationConfig(**data.get('notification', {})),
            logging_level=data.get('logging_level', 'INFO'),
            data_dir=data.get('data_dir', 'data'),
            cache_dir=data.get('cache_dir', 'cache'),
            max_workers=data.get('max_workers', 4)
        )
    
    def _config_to_dict(self, config: SystemConfig) -> Dict:
        """将配置对象转换为字典"""
        return asdict(config)
    
    def validate(self) -> bool:
        """验证配置"""
        if self.config is None:
            return False
        
        # 验证必要的配置项
        if not self.config.data_dir:
            print("错误: data_dir 不能为空")
            return False
        
        # 验证通知配置
        if self.config.notification.enabled:
            for channel_name, channel_config in self.config.notification.channels.items():
                if channel_config.get('enabled', False):
                    # 检查必要参数
                    if channel_name == 'email':
                        required = ['smtp_server', 'sender_email', 'receiver_email']
                        missing = [r for r in required if not channel_config.get(r)]
                        if missing:
                            print(f"错误: {channel_name} 通知缺少参数: {missing}")
                            return False
        
        print("配置验证通过")
        return True
    
    def get(self, key: str, default=None):
        """获取配置值"""
        if self.config is None:
            return default
        
        keys = key.split('.')
        obj = self.config
        
        for k in keys:
            if hasattr(obj, k):
                obj = getattr(obj, k)
            elif isinstance(obj, dict) and k in obj:
                obj = obj[k]
            else:
                return default
        
        return obj
    
    def update(self, key: str, value):
        """更新配置值"""
        if self.config is None:
            return
        
        keys = key.split('.')
        obj = self.config
        
        for k in keys[:-1]:
            if hasattr(obj, k):
                obj = getattr(obj, k)
            elif isinstance(obj, dict) and k in obj:
                obj = obj[k]
            else:
                return
        
        last_key = keys[-1]
        if hasattr(obj, last_key):
            setattr(obj, last_key, value)
        elif isinstance(obj, dict):
            obj[last_key] = value


# 创建默认配置文件
def create_default_config_file(path: str = "config/config.yaml"):
    """创建默认配置文件"""
    config_manager = ConfigManager(path)
    default_config = config_manager._create_default_config()
    config_manager.save(default_config, path)
    print(f"默认配置文件已创建: {path}")


if __name__ == "__main__":
    # 测试配置模块
    config_manager = ConfigManager()
    config = config_manager.load()
    
    print("当前配置:")
    print(json.dumps(config_manager._config_to_dict(config), indent=2, ensure_ascii=False))
    
    # 创建默认配置文件
    create_default_config_file()