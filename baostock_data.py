# coding: utf-8
"""
baostock 数据适配层
封装所有 baostock 调用，对外提供与 xtdata 兼容的接口。
"""

import logging
import pandas as pd
import numpy as np
from datetime import datetime
from typing import Dict, List, Optional

try:
    import baostock as bs
    BAOSTOCK_AVAILABLE = True
except ImportError:
    BAOSTOCK_AVAILABLE = False
    logging.warning("baostock未安装，请执行 pip install baostock")

# 模块级连接状态
_bs_logged_in = False

# ============================================================
# 代码格式转换
# ============================================================

def code_xt_to_bs(xt_code: str) -> str:
    """xtquant 代码转 baostock 代码: '000001.SZ' -> 'sz.000001'"""
    if '.' not in xt_code:
        return xt_code
    num, suffix = xt_code.split('.', 1)
    return f"{suffix.lower()}.{num}"

def code_bs_to_xt(bs_code: str) -> str:
    """baostock 代码转 xtquant 代码: 'sz.000001' -> '000001.SZ'"""
    if '.' not in bs_code:
        return bs_code
    prefix, num = bs_code.split('.', 1)
    return f"{num}.{prefix.upper()}"


# ============================================================
# 连接管理（幂等）
# ============================================================

def bs_login():
    """登录 baostock（幂等，重复调用安全）"""
    global _bs_logged_in
    if not BAOSTOCK_AVAILABLE:
        raise ImportError("baostock未安装，请执行 pip install baostock")
    if not _bs_logged_in:
        lg = bs.login()
        if lg.error_code != '0':
            logging.error(f"baostock登录失败: {lg.error_msg}")
            raise ConnectionError(f"baostock登录失败: {lg.error_msg}")
        _bs_logged_in = True
        logging.info("baostock登录成功")

def bs_logout():
    """退出 baostock"""
    global _bs_logged_in
    if _bs_logged_in and BAOSTOCK_AVAILABLE:
        bs.logout()
        _bs_logged_in = False
        logging.info("baostock已退出")

# ============================================================
# 内部工具函数
# ============================================================

# 周期映射: xtquant -> baostock
_PERIOD_MAP = {
    '1d': 'd', 'd': 'd',
    '1w': 'w', 'w': 'w',
    '1M': 'm',
    '5m': '5', '15m': '15', '30m': '30', '60m': '60',
}

# 复权映射: xtquant -> baostock
_DIVIDEND_MAP = {
    'front': '2',   # 前复权
    'back': '1',    # 后复权
    'none': '3',    # 不复权
}

# baostock 日线字段映射
_DAY_FIELDS = "date,open,high,low,close,volume,amount,turn,pctChg"
# baostock 分钟线字段映射
_MIN_FIELDS = "date,time,open,high,low,close,volume,amount"


def _bs_result_to_df(rs) -> pd.DataFrame:
    """将 baostock ResultData 转为 DataFrame"""
    data_list = []
    while (rs.error_code == '0') and rs.next():
        data_list.append(rs.get_row_data())
    if not data_list:
        return pd.DataFrame()
    df = pd.DataFrame(data_list, columns=rs.fields)
    return df


def _convert_date_to_ms(date_str: str) -> int:
    """将日期字符串转为毫秒时间戳（与 xtdata 格式一致）
    支持 '2025-01-15' 和 '20250115093000000' 格式
    """
    date_str = str(date_str).strip()
    try:
        if len(date_str) == 10 and '-' in date_str:
            # 日线格式: '2025-01-15'
            dt = datetime.strptime(date_str, '%Y-%m-%d')
        elif len(date_str) >= 14:
            # 分钟线格式: '20250115093000000'
            dt = datetime.strptime(date_str[:14], '%Y%m%d%H%M%S')
        else:
            dt = datetime.strptime(date_str, '%Y-%m-%d')
        return int(dt.timestamp() * 1000)
    except Exception:
        return 0


def _format_date(date_str: str) -> str:
    """将 xtquant 日期格式 'YYYYMMDD' 转为 baostock 格式 'YYYY-MM-DD'"""
    date_str = str(date_str).strip()
    if len(date_str) == 8 and date_str.isdigit():
        return f"{date_str[:4]}-{date_str[4:6]}-{date_str[6:8]}"
    return date_str


# ============================================================
# 核心数据获取
# ============================================================

def bs_get_market_data(field_list: List[str], stock_list: List[str],
                       period: str, start_time: str, end_time: str,
                       dividend_type: str = 'front', fill_data: bool = True,
                       count: int = -1) -> Dict[str, pd.DataFrame]:
    """
    获取市场数据，返回格式与 xtdata.get_market_data_ex() 一致。

    返回: {xt_code: DataFrame}，DataFrame 包含 time, open, high, low, close, volume, amount 列
    """
    bs_login()

    # 转换周期
    bs_period = _PERIOD_MAP.get(period)
    if bs_period is None:
        raise ValueError(
            f"baostock不支持 '{period}' 周期。"
            f"支持的周期: {list(_PERIOD_MAP.keys())}。"
            f"tick和1m数据请切换到xtquant数据源。"
        )

    # 转换复权方式
    bs_adj = _DIVIDEND_MAP.get(dividend_type, '3')

    # 转换日期格式
    bs_start = _format_date(start_time) if start_time else ''
    bs_end = _format_date(end_time) if end_time else ''

    is_minute = bs_period in ('5', '15', '30', '60')

    result = {}
    for xt_code in stock_list:
        bs_code = code_xt_to_bs(xt_code)

        if is_minute:
            rs = bs.query_history_k_data_plus(
                bs_code, _MIN_FIELDS,
                start_date=bs_start, end_date=bs_end,
                frequency=bs_period, adjustflag=bs_adj
            )
        else:
            rs = bs.query_history_k_data_plus(
                bs_code, _DAY_FIELDS,
                start_date=bs_start, end_date=bs_end,
                frequency=bs_period, adjustflag=bs_adj
            )

        df = _bs_result_to_df(rs)
        if df.empty:
            result[xt_code] = pd.DataFrame()
            continue

        # 构建 time 列（毫秒时间戳）
        if is_minute and 'time' in df.columns:
            df['time'] = df['time'].apply(_convert_date_to_ms)
        elif 'date' in df.columns:
            df['time'] = df['date'].apply(_convert_date_to_ms)

        # 转换数值列
        numeric_cols = ['open', 'high', 'low', 'close', 'volume', 'amount']
        for col in numeric_cols:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors='coerce')

        # 只保留需要的列
        keep_cols = ['time'] + [c for c in numeric_cols if c in df.columns]
        if 'turn' in df.columns:
            df['turn'] = pd.to_numeric(df['turn'], errors='coerce')
            keep_cols.append('turn')
        if 'pctChg' in df.columns:
            df['pctChg'] = pd.to_numeric(df['pctChg'], errors='coerce')
            keep_cols.append('pctChg')

        df = df[keep_cols].copy()
        df = df.dropna(subset=['time'])
        df = df.reset_index(drop=True)

        # 如果指定了 count，只取最后 count 条
        if count > 0 and len(df) > count:
            df = df.tail(count).reset_index(drop=True)

        result[xt_code] = df

    return result


# ============================================================
# 成分股查询
# ============================================================

# 板块名称到 baostock 指数代码的映射
_SECTOR_INDEX_MAP = {
    '沪深300': 'sh.000300',
    '中证500': 'sh.000905',
    '上证50': 'sh.000016',
    'hs300': 'sh.000300',
    'zz500': 'sh.000905',
    'sz50': 'sh.000016',
}

def bs_get_stock_list_in_sector(sector_name: str, date: str = None) -> List[str]:
    """
    获取板块成分股列表，返回 xtquant 格式代码列表。
    仅支持沪深300、中证500、上证50三大指数。
    """
    bs_login()

    bs_index = _SECTOR_INDEX_MAP.get(sector_name)
    if bs_index is None:
        logging.warning(f"baostock不支持板块 '{sector_name}'，请使用本地CSV或切换到xtquant")
        return []

    if date:
        bs_date = _format_date(date)
    else:
        bs_date = datetime.now().strftime('%Y-%m-%d')

    rs = bs.query_hs300_stocks(date=bs_date) if bs_index == 'sh.000300' else None
    if bs_index == 'sh.000300':
        rs = bs.query_hs300_stocks(date=bs_date)
    elif bs_index == 'sh.000905':
        rs = bs.query_zz500_stocks(date=bs_date)
    elif bs_index == 'sh.000016':
        rs = bs.query_sz50_stocks(date=bs_date)

    if rs is None:
        return []

    df = _bs_result_to_df(rs)
    if df.empty:
        return []

    # 转换为 xtquant 格式
    if 'code' in df.columns:
        return [code_bs_to_xt(c) for c in df['code'].tolist()]
    return []


# ============================================================
# 证券基本信息
# ============================================================

def bs_get_instrument_detail(xt_code: str) -> Dict:
    """
    获取证券基本信息，返回与 xtdata.get_instrument_detail() 兼容的字典。
    """
    bs_login()
    bs_code = code_xt_to_bs(xt_code)

    rs = bs.query_stock_basic(code=bs_code)
    df = _bs_result_to_df(rs)

    if df.empty:
        return {'InstrumentID': xt_code, 'InstrumentName': '', 'ExchangeID': ''}

    row = df.iloc[0]
    return {
        'InstrumentID': xt_code,
        'InstrumentName': row.get('code_name', ''),
        'ExchangeID': 'SZ' if bs_code.startswith('sz') else 'SH',
    }


# ============================================================
# 空操作（兼容 xtdata 的下载接口）
# ============================================================

def bs_download_history_data(stock_code: str = '', period: str = '1d',
                             start_time: str = '', end_time: str = '',
                             incrementally: bool = False, **kwargs):
    """baostock 模式下无需预下载，此函数为空操作。"""
    pass

def bs_download_history_data2(stock_list: list = None, period: str = '1d',
                              start_time: str = '', end_time: str = '',
                              incrementally: bool = False, callback=None, **kwargs):
    """baostock 模式下无需预下载，此函数为空操作。调用 callback 模拟完成。"""
    if callback:
        try:
            callback({'finished': True, 'total': len(stock_list or []),
                      'finished_count': len(stock_list or [])})
        except Exception:
            pass

def bs_download_sector_data():
    """baostock 模式下无需下载板块数据，此函数为空操作。"""
    pass