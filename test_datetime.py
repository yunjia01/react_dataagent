# -*- coding: utf-8 -*-
"""快速测试时间格式规范化"""
from datetime_utils import normalize_datetime

test_cases = [
    "2026.01.12",
    "2026..01.12",
    "2024-01-15",
    "2024-01-15 10:30:00",
    "2024/01/15",
    "20240115",
    "2024年1月15日",
]

print("=" * 60)
print("时间格式规范化测试")
print("=" * 60)

for test_input in test_cases:
    result, error = normalize_datetime(test_input)
    if result:
        print(f"OK  {test_input:25s} -> {result}")
    else:
        print(f"ERR {test_input:25s} -> {error}")

print("=" * 60)
