# CLAUDE.md

本文件为 Claude Code (claude.ai/code) 在本仓库中工作时提供指导。

## 重要规则

- **永远使用中文回复用户。** 所有对话、解释、注释、提交信息等一律使用中文。

## 项目概述

OSkhQuant（看海量化回测平台）—— 免费开源的中国A股量化交易回测平台。技术栈：Python 3 / PyQt5 / MiniQMT。仅支持 Windows。许可证：CC BY-NC 4.0。

## 常用命令

```bash
# 运行主程序
python GUIkhQuant.py

# 安装依赖（xtquant 需从 MiniQMT 客户端单独安装）
pip install -r requirements.txt

# 单独运行子模块
python GUI.py              # 数据下载界面
python GUIDataViewer.py    # 本地数据查看器
python GUIScheduler.py     # 定时数据补充
```

本仓库没有测试、没有代码检查工具、没有格式化工具，也没有正式的构建系统。PyInstaller 打包配置和 Inno Setup 安装包配置存在于本地但已被 gitignore。

## 架构

**分层概览：**

```
GUI 层 (PyQt5)
  GUIkhQuant.py            主窗口，总调度器 —— 启动所有子模块
  GUI.py                   数据下载，使用多进程
  GUIDataViewer.py         本地 CSV 数据浏览器
  GUIScheduler.py          定时数据补充
  GUIplotLoadData.py       Matplotlib 图表可视化
  backtest_result_window.py  回测结果与报告生成
  SettingsDialog.py        设置对话框
  update_manager.py        从 khsci.com 自动更新

框架层
  khFrame.py               回测引擎 —— KhQuantFramework 类
                           触发器系统：TickTrigger、KLineTrigger、CustomTimeTrigger
                           通过 importlib 加载策略，遍历日期范围，调用回调函数

交易层
  khTrade.py               KhTradeManager —— 订单执行、滑点、佣金、T+0/T+1
  khRisk.py                KhRiskManager —— 持仓/委托/亏损限制

数据与工具层
  khQTTools.py             工具函数：generate_signal()、khHistory()、khMA()
  khQuantImport.py         策略统一导入："from khQuantImport import *"
                           同时定义：khGet()、khPrice()、khHas()、StrategyContext
  MyTT.py                  技术指标：MA、EMA、RSI、MACD、KDJ、BOLL 等
  khConfig.py              JSON 配置加载器（KhConfig 类）

外部依赖
  xtquant                  MiniQMT SDK —— 行情数据 (xtdata) 和交易接口 (XtQuantTrader)
                           不在 PyPI 上；随 MiniQMT 客户端安装
```

**数据流：** GUIkhQuant 根据界面输入构建 `.kh` JSON 配置 → 将 config_path + strategy_file 传给 `KhQuantFramework` → 框架通过 `importlib` 加载策略，遍历日期范围 → 每个触发点调用 `khHandlebar(data)` → 策略返回的信号由 `KhTradeManager` 执行 → 结果在 `backtest_result_window.py` 中展示。

## 策略开发

策略存放在 `strategies/` 目录下，成对出现：`策略名.py`（代码）+ `策略名.kh`（JSON 配置）。

### 必需的回调函数

```python
from khQuantImport import *  # 始终使用此统一导入

def init(stocks=None, data=None):
    """回测开始前调用一次，可选的初始化设置。"""
    pass

def khHandlebar(data: Dict) -> List[Dict]:
    """每个触发点调用（tick/K线/定时）。返回信号字典列表。"""
    signals = []
    # ... 策略逻辑 ...
    return signals

# 可选钩子：
def khPreMarket(data):   # 每日开盘前调用
def khPostMarket(data):  # 每日收盘后调用
```

### khQuantImport 提供的关键函数

- `khGet(data, key)` —— 读取上下文：`"date_num"`、`"stocks"`、`"first_stock"`、`"cash"`、`"total_asset"`、`"positions"`、`"date_str"`、`"time_str"`
- `khPrice(data, code, field)` —— 获取价格；tick 数据时自动将 `"close"` 映射为 `"lastPrice"`
- `khHas(data, code)` —— 检查是否持有某只股票
- `khHistory(code, fields, count, freq, end_time)` —— 获取历史 OHLCV 数据
- `khMA(code, period)` —— 移动平均线（内部自动获取数据）
- `generate_signal(data, code, price, ratio, action, reason)` —— 创建买卖信号；ratio <= 1.0 表示资金/持仓比例，> 1 表示股数
- `RSI()`、`MA()`、`MACD()`、`KDJ()`、`BOLL()` 等 —— MyTT 技术指标
- `StrategyContext` / `parse_context(data)` —— 面向对象替代方案，提供 `.time`、`.stocks`、`.positions`、`.pool` 访问器

### .kh 配置文件结构（JSON）

```json
{
  "run_mode": "backtest",
  "account": { "account_id": "88888888", "account_type": "STOCK" },
  "backtest": {
    "start_time": "20250101", "end_time": "20250601",
    "init_capital": 1000000.0,
    "trade_cost": { "commission_rate": 0.0001, "stamp_tax_rate": 0.0005, "slippage": { "type": "ratio", "ratio": 0.01 } },
    "trigger": { "type": "1d" }
  },
  "data": { "kline_period": "1d", "stock_list": ["000001.SZ"] }
}
```

股票代码使用 `XXXXXX.SZ` / `XXXXXX.SH` 后缀格式（MiniQMT 约定）。

## 开发规范

- **语言：** 提交信息、界面文字、注释以及许多变量/文件名均使用中文。
- **提交风格：** 中文描述加版本号，例如 `软件更新至V2.1.4版本。 1.修复... 2.优化...`
- **版本管理：** 在 `version.py` 中通过 `VERSION_INFO` 字典管理。发版时更新 `version` 和 `build_date` 字段。
- **冻结模式：** 通过 `sys.frozen` 判断是 PyInstaller 打包运行还是源码运行。开发时使用 `os.path.dirname(__file__)` 获取基础路径。
- **日志：** `logs/app.log`，DEBUG 级别，filemode='w'（每次运行覆盖）。日志信息为中文。
- **数据文件：** CSV 格式，存放在 `data/` 目录。股票列表 CSV 使用中文名称。
- **编码：** 源文件使用 `# coding: utf-8` 头部声明。
