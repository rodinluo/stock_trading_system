#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
股票交易系统安装脚本
"""

from setuptools import setup, find_packages
import os

# 读取README文件
with open("README.md", "r", encoding="utf-8") as fh:
    long_description = fh.read()

# 读取requirements.txt
with open("requirements.txt", "r", encoding="utf-8") as fh:
    requirements = [line.strip() for line in fh if line.strip() and not line.startswith("#")]

# 获取版本信息
with open("version.txt", "r", encoding="utf-8") as fh:
    version = fh.read().strip()

setup(
    name="stock-trading-system",
    version=version,
    author="Stock Trading System Team",
    author_email="contact@example.com",
    description="一个完整的股票交易辅助系统，支持策略开发、回测和模拟交易",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/yourusername/stock-trading-system",
    packages=find_packages(include=['stock_trading_system', 'stock_trading_system.*']),
    package_dir={'': '.'},
    include_package_data=True,
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Financial and Insurance Industry",
        "Intended Audience :: Science/Research",
        "Topic :: Office/Business :: Financial :: Investment",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Operating System :: OS Independent",
    ],
    python_requires=">=3.8",
    install_requires=requirements,
    extras_require={
        "dev": [
            "pytest>=7.0.0",
            "pytest-cov>=4.0.0",
            "black>=23.0.0",
            "flake8>=6.0.0",
            "mypy>=1.0.0",
            "pre-commit>=3.0.0",
        ],
        "plot": [
            "matplotlib>=3.7.0",
            "seaborn>=0.12.0",
            "plotly>=5.14.0",
        ],
        "full": [
            "ta-lib>=0.4.0",
            "pandas-ta>=0.3.0",
            "yfinance>=0.2.0",
            "sqlalchemy>=2.0.0",
            "python-telegram-bot>=20.0",
            "schedule>=1.2.0",
            "loguru>=0.7.0",
        ]
    },
    entry_points={
        "console_scripts": [
            "stock-trading=main:main",
            "sts=main:main",
        ],
    },
    keywords=[
        "stock", "trading", "algorithmic", "quantitative", "finance", 
        "backtesting", "strategy", "investment", "trading-bot"
    ],
    project_urls={
        "Bug Reports": "https://github.com/yourusername/stock-trading-system/issues",
        "Source": "https://github.com/yourusername/stock-trading-system",
        "Documentation": "https://stock-trading-system.readthedocs.io",
    },
)