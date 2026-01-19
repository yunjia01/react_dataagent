# -*- coding: utf-8 -*-
"""时间格式规范化工具

功能：
1. 自动识别多种时间格式
2. 统一规范化为标准格式：YYYY-MM-DD HH:MM:SS
3. 支持精确到日期的输入（自动补充00:00:00）
"""
import re
from typing import Optional, Tuple
from datetime import datetime


def normalize_datetime(time_str: str, default_time: str = "00:00:00") -> Tuple[Optional[str], Optional[str]]:
    """规范化时间格式
    
    Args:
        time_str: 用户输入的时间字符串
        default_time: 默认时间部分（当只有日期时）
        
    Returns:
        tuple[Optional[str], Optional[str]]: (规范化后的时间, 错误信息)
        - 成功：("2024-01-15 10:00:00", None)
        - 失败：(None, "错误描述")
    
    支持的格式：
    - 标准格式：2024-01-15 10:00:00 ✅
    - 日期+时间：2024-01-15 10:00 ✅
    - 只有日期：2024-01-15 ✅
    - 点分隔：2024.01.15 ✅
    - 点分隔不规范：2026..01.12 ✅
    - 紧凑格式：20240115 ✅
    - 中文日期：2024年1月15日 ✅
    - 斜杠分隔：2024/01/15 ✅
    """
    if not time_str or not isinstance(time_str, str):
        return None, "时间不能为空"
    
    time_str = time_str.strip()
    
    # 尝试各种格式
    patterns = [
        # 格式1: 标准格式 YYYY-MM-DD HH:MM:SS
        (r'^(\d{4})-(\d{1,2})-(\d{1,2})\s+(\d{1,2}):(\d{1,2}):(\d{1,2})$', 
         lambda m: f"{int(m[0]):04d}-{int(m[1]):02d}-{int(m[2]):02d} {int(m[3]):02d}:{int(m[4]):02d}:{int(m[5]):02d}"),
        
        # 格式2: YYYY-MM-DD HH:MM
        (r'^(\d{4})-(\d{1,2})-(\d{1,2})\s+(\d{1,2}):(\d{1,2})$', 
         lambda m: f"{int(m[0]):04d}-{int(m[1]):02d}-{int(m[2]):02d} {int(m[3]):02d}:{int(m[4]):02d}:00"),
        
        # 格式3: YYYY-MM-DD（只有日期）
        (r'^(\d{4})-(\d{1,2})-(\d{1,2})$', 
         lambda m: f"{int(m[0]):04d}-{int(m[1]):02d}-{int(m[2]):02d} {default_time}"),
        
        # 格式4: YYYY.MM.DD 或 YYYY..MM.DD（点分隔，支持多个点）
        (r'^(\d{4})\.+(\d{1,2})\.+(\d{1,2})$', 
         lambda m: f"{int(m[0]):04d}-{int(m[1]):02d}-{int(m[2]):02d} {default_time}"),
        
        # 格式5: YYYY.MM.DD HH:MM:SS
        (r'^(\d{4})\.+(\d{1,2})\.+(\d{1,2})\s+(\d{1,2}):(\d{1,2}):(\d{1,2})$', 
         lambda m: f"{int(m[0]):04d}-{int(m[1]):02d}-{int(m[2]):02d} {int(m[3]):02d}:{int(m[4]):02d}:{int(m[5]):02d}"),
        
        # 格式6: YYYY/MM/DD
        (r'^(\d{4})/(\d{1,2})/(\d{1,2})$', 
         lambda m: f"{int(m[0]):04d}-{int(m[1]):02d}-{int(m[2]):02d} {default_time}"),
        
        # 格式7: YYYY/MM/DD HH:MM:SS
        (r'^(\d{4})/(\d{1,2})/(\d{1,2})\s+(\d{1,2}):(\d{1,2}):(\d{1,2})$', 
         lambda m: f"{int(m[0]):04d}-{int(m[1]):02d}-{int(m[2]):02d} {int(m[3]):02d}:{int(m[4]):02d}:{int(m[5]):02d}"),
        
        # 格式8: YYYYMMDD（紧凑格式）
        (r'^(\d{4})(\d{2})(\d{2})$', 
         lambda m: f"{int(m[0]):04d}-{int(m[1]):02d}-{int(m[2]):02d} {default_time}"),
        
        # 格式9: YYYYMMDDHHMMSS（完整紧凑格式）
        (r'^(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})$', 
         lambda m: f"{int(m[0]):04d}-{int(m[1]):02d}-{int(m[2]):02d} {int(m[3]):02d}:{int(m[4]):02d}:{int(m[5]):02d}"),
        
        # 格式10: 中文日期 YYYY年MM月DD日
        (r'^(\d{4})年(\d{1,2})月(\d{1,2})日$', 
         lambda m: f"{int(m[0]):04d}-{int(m[1]):02d}-{int(m[2]):02d} {default_time}"),
    ]
    
    for pattern, formatter in patterns:
        match = re.match(pattern, time_str)
        if match:
            try:
                normalized = formatter(match.groups())
                
                # 验证日期有效性
                try:
                    datetime.strptime(normalized, "%Y-%m-%d %H:%M:%S")
                except ValueError as e:
                    return None, f"日期无效：{str(e)}"
                
                return normalized, None
            except Exception as e:
                return None, f"时间格式解析失败：{str(e)}"
    
    # 如果所有格式都不匹配
    return None, (
        f"无法识别的时间格式：{time_str}\n"
        f"支持的格式示例：\n"
        f"  - 2024-01-15 10:00:00（标准格式）\n"
        f"  - 2024-01-15（只有日期）\n"
        f"  - 2024.01.15（点分隔）\n"
        f"  - 2024/01/15（斜杠分隔）\n"
        f"  - 20240115（紧凑格式）\n"
        f"  - 2024年1月15日（中文）"
    )


def validate_datetime_range(time_str: str, min_year: int = 2000, max_year: int = 2100) -> Tuple[bool, Optional[str]]:
    """验证时间是否在合理范围内
    
    Args:
        time_str: 规范化后的时间字符串（格式：YYYY-MM-DD HH:MM:SS）
        min_year: 最小年份
        max_year: 最大年份
        
    Returns:
        tuple[bool, Optional[str]]: (是否有效, 错误信息)
    """
    try:
        dt = datetime.strptime(time_str, "%Y-%m-%d %H:%M:%S")
        
        if dt.year < min_year or dt.year > max_year:
            return False, f"年份必须在 {min_year} 到 {max_year} 之间"
        
        return True, None
    except ValueError as e:
        return False, f"时间验证失败：{str(e)}"


# 测试函数
def test_normalize_datetime():
    """测试时间规范化函数"""
    test_cases = [
        ("2024-01-15 10:00:00", "2024-01-15 10:00:00"),  # 标准格式
        ("2024-01-15", "2024-01-15 00:00:00"),  # 只有日期
        ("2024.01.15", "2024-01-15 00:00:00"),  # 点分隔
        ("2026..01.12", "2026-01-12 00:00:00"),  # 不规范点分隔
        ("2024/01/15", "2024-01-15 00:00:00"),  # 斜杠分隔
        ("20240115", "2024-01-15 00:00:00"),  # 紧凑格式
        ("2024年1月15日", "2024-01-15 00:00:00"),  # 中文
        ("2024-1-5", "2024-01-05 00:00:00"),  # 单数月日
        ("2024-01-15 9:5", "2024-01-15 09:05:00"),  # 单数时分
    ]
    
    print("=" * 70)
    print("时间格式规范化测试")
    print("=" * 70)
    
    for input_str, expected in test_cases:
        result, error = normalize_datetime(input_str)
        status = "✅" if result == expected else "❌"
        print(f"{status} 输入: {input_str:25s} → 输出: {result or error}")
    
    print("=" * 70)


if __name__ == "__main__":
    test_normalize_datetime()
