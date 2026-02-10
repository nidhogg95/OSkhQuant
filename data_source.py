# coding: utf-8
"""
数据源切换管理器
根据全局设置分发数据调用到 baostock 或 xtquant。
"""

import logging
from typing import Dict, List, Optional
import pandas as pd

# ============================================================
# 全局数据源设置
# ============================================================

_DATA_SOURCE = "baostock"  # 默认值，可选 "baostock" | "xtquant"


def get_data_source() -> str:
    """获取当前数据源"""
    return _DATA_SOURCE


def set_data_source(source: str):
    """设置数据源"""
    global _DATA_SOURCE
    if source not in ("baostock", "xtquant"):
        raise ValueError(f"不支持的数据源: {source}，可选: baostock, xtquant")
    _DATA_SOURCE = source
    logging.info(f"数据源已切换为: {source}")


def is_xtquant_available() -> bool:
    """检测 xtquant 是否可用"""
    try:
        from xtquant import xtdata
        return True
    except ImportError:
        return False


def is_baostock_available() -> bool:
    """检测 baostock 是否可用"""
    try:
        import baostock
        return True
    except ImportError:
        return False


# ============================================================
# 统一数据接口
# ============================================================

def get_market_data(field_list: list, stock_list: list, period: str,
                    start_time: str, end_time: str,
                    dividend_type: str = 'front', fill_data: bool = True,
                    count: int = -1) -> Dict[str, pd.DataFrame]:
    """
    统一获取市场数据接口。
    返回: {xt_code: DataFrame}
    """
    source = get_data_source()

    if source == "baostock":
        from baostock_data import bs_get_market_data
        return bs_get_market_data(
            field_list=field_list, stock_list=stock_list,
            period=period, start_time=start_time, end_time=end_time,
            dividend_type=dividend_type, fill_data=fill_data, count=count
        )
    else:
        from xtquant import xtdata
        # xtdata 需要先下载再获取
        for stock in stock_list:
            try:
                xtdata.download_history_data(
                    stock_code=stock, period=period,
                    start_time=start_time, end_time=end_time
                )
            except Exception as e:
                logging.warning(f"xtdata下载 {stock} 数据失败: {e}")
        data = xtdata.get_market_data_ex(
            field_list=field_list, stock_list=stock_list,
            period=period, start_time=start_time, end_time=end_time,
            dividend_type=dividend_type, fill_data=fill_data
        )
        if count > 0 and data:
            for code in data:
                if len(data[code]) > count:
                    data[code] = data[code].tail(count).reset_index(drop=True)
        return data


def get_market_data_simple(field_list: list, stock_list: list, period: str,
                           start_time: str, end_time: str,
                           dividend_type: str = 'none') -> Dict:
    """
    简单版获取市场数据（对应 xtdata.get_market_data）。
    baostock 模式下内部转换为 get_market_data 调用。
    """
    source = get_data_source()

    if source == "baostock":
        from baostock_data import bs_get_market_data
        return bs_get_market_data(
            field_list=field_list, stock_list=stock_list,
            period=period, start_time=start_time, end_time=end_time,
            dividend_type=dividend_type
        )
    else:
        from xtquant import xtdata
        return xtdata.get_market_data(
            field_list=field_list, stock_list=stock_list,
            period=period, start_time=start_time, end_time=end_time,
            dividend_type=dividend_type
        )


def download_history_data(stock_code: str = '', period: str = '1d',
                          start_time: str = '', end_time: str = '',
                          incrementally: bool = False, **kwargs):
    """统一下载历史数据接口。baostock 模式下为空操作。"""
    source = get_data_source()
    if source == "baostock":
        pass  # baostock 无需预下载
    else:
        from xtquant import xtdata
        xtdata.download_history_data(
            stock_code=stock_code, period=period,
            start_time=start_time, end_time=end_time,
            incrementally=incrementally
        )


def download_history_data2(stock_list: list = None, period: str = '1d',
                           start_time: str = '', end_time: str = '',
                           incrementally: bool = False, callback=None, **kwargs):
    """统一批量下载历史数据接口。baostock 模式下为空操作（调用callback模拟完成）。"""
    source = get_data_source()
    if source == "baostock":
        from baostock_data import bs_download_history_data2
        bs_download_history_data2(
            stock_list=stock_list, period=period,
            start_time=start_time, end_time=end_time,
            incrementally=incrementally, callback=callback
        )
    else:
        from xtquant import xtdata
        xtdata.download_history_data2(
            stock_list, period=period,
            start_time=start_time, end_time=end_time,
            incrementally=incrementally, callback=callback
        )


def download_sector_data():
    """统一下载板块数据接口。baostock 模式下为空操作。"""
    source = get_data_source()
    if source == "baostock":
        pass
    else:
        from xtquant import xtdata
        xtdata.download_sector_data()


def get_local_data(field_list: list, stock_list: list, period: str,
                   start_time: str = '', end_time: str = '',
                   dividend_type: str = 'none', fill_data: bool = True,
                   **kwargs) -> Dict[str, pd.DataFrame]:
    """统一获取本地数据接口。baostock 模式下转为在线查询。"""
    source = get_data_source()
    if source == "baostock":
        from baostock_data import bs_get_market_data
        return bs_get_market_data(
            field_list=field_list, stock_list=stock_list,
            period=period, start_time=start_time, end_time=end_time,
            dividend_type=dividend_type, fill_data=fill_data
        )
    else:
        from xtquant import xtdata
        return xtdata.get_local_data(
            field_list=field_list, stock_list=stock_list,
            period=period, start_time=start_time, end_time=end_time,
            dividend_type=dividend_type, fill_data=fill_data,
            **kwargs
        )


def get_stock_list_in_sector(sector_name: str, date: str = None) -> List[str]:
    """统一获取板块成分股列表接口。返回 xtquant 格式代码列表。"""
    source = get_data_source()
    if source == "baostock":
        from baostock_data import bs_get_stock_list_in_sector
        return bs_get_stock_list_in_sector(sector_name, date)
    else:
        from xtquant import xtdata
        return xtdata.get_stock_list_in_sector(sector_name)


def get_sector_list() -> List[str]:
    """统一获取板块列表接口。baostock 模式下返回支持的三大指数。"""
    source = get_data_source()
    if source == "baostock":
        return ['沪深300', '中证500', '上证50']
    else:
        from xtquant import xtdata
        return xtdata.get_sector_list()


def get_instrument_detail(code: str) -> Dict:
    """统一获取证券基本信息接口。"""
    source = get_data_source()
    if source == "baostock":
        from baostock_data import bs_get_instrument_detail
        return bs_get_instrument_detail(code)
    else:
        from xtquant import xtdata
        return xtdata.get_instrument_detail(code)


def cleanup():
    """清理数据源连接。"""
    source = get_data_source()
    if source == "baostock":
        from baostock_data import bs_logout
        bs_logout()