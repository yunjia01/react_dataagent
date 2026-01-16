# -*- coding: utf-8 -*-
"""保护层工具函数 - Token还原和输出过滤

这个文件是Tool.py的保护层包装，负责：
1. 调用工具前：Token → 真实SMILES
2. 调用工具后：过滤输出中的SMILES字段（通过Tool.py的字段过滤实现）

架构：
LLM → protected_tools (Token还原) → Tool.py (真实SMILES) → protected_tools (字段过滤) → LLM
"""
from typing import Dict, Any, Optional
from agentscope.tool import ToolResponse
import Tool

# 全局保护器实例
_protector = None


def set_protector(protector):
    """设置全局保护器实例
    
    Args:
        protector: SMILESProtector实例
    """
    global _protector
    _protector = protector


def insert_record(table: str, data: Dict[str, Any]) -> ToolResponse:
    """插入记录（保护版本）
    
    Args:
        table: 表名
        data: 字段-值字典（可能包含Token）
        
    Returns:
        ToolResponse: 操作结果（SMILES字段已被过滤）
    """
    # Token还原
    if _protector:
        data = _protector.unmask_for_tools(data)
    
    # 调用原始工具
    result = Tool.insert_record(table, data)
    
    # 输出过滤（Tool.py内部已经过滤了SMILES字段，这里无需额外处理）
    return result


def query_records(
    table: str,
    conditions: Optional[Dict[str, Any]] = None,
    limit: int = 10,
    offset: int = 0
) -> ToolResponse:
    """查询记录（保护版本）
    
    Args:
        table: 表名
        conditions: 查询条件（可能包含Token）
        limit: 返回数量限制
        offset: 偏移量
        
    Returns:
        ToolResponse: 查询结果（SMILES字段已被过滤）
    """
    # Token还原
    if _protector and conditions:
        conditions = _protector.unmask_for_tools(conditions)
    
    # 调用原始工具
    result = Tool.query_records(table, conditions, limit, offset)
    
    # 输出过滤（Tool.py内部已经过滤了SMILES字段）
    return result


def update_record(
    table: str,
    record_id: int,
    updates: Dict[str, Any],
    confirm: bool
) -> ToolResponse:
    """更新记录（保护版本）
    
    Args:
        table: 表名
        record_id: 记录ID
        updates: 更新内容（可能包含Token）
        confirm: 是否确认
        
    Returns:
        ToolResponse: 操作结果（SMILES字段已被过滤）
    """
    # Token还原
    if _protector:
        updates = _protector.unmask_for_tools(updates)
    
    # 调用原始工具
    result = Tool.update_record(table, record_id, updates, confirm)
    
    # 输出过滤（Tool.py内部已经过滤了SMILES字段）
    return result


def delete_records(
    table: str,
    conditions: Dict[str, Any],
    confirm: bool = False
) -> ToolResponse:
    """删除记录（保护版本）
    
    Args:
        table: 表名
        conditions: 删除条件（可能包含Token）
        confirm: 是否确认
        
    Returns:
        ToolResponse: 操作结果（SMILES字段已被过滤）
    """
    # Token还原
    if _protector:
        conditions = _protector.unmask_for_tools(conditions)
    
    # 调用原始工具
    result = Tool.delete_records(table, conditions, confirm)
    
    # 输出过滤（Tool.py内部已经过滤了SMILES字段）
    return result


def insert_from_excel(table: str, file_path: str) -> ToolResponse:
    """从Excel批量插入（保护版本）
    
    注意：Excel中的SMILES是原始数据，不需要Token还原
    
    Args:
        table: 表名
        file_path: Excel文件路径
        
    Returns:
        ToolResponse: 操作结果
    """
    # Excel导入不涉及Token，直接调用
    result = Tool.insert_from_excel(table, file_path)
    
    return result


def get_table_schema(table: str) -> ToolResponse:
    """获取表结构（保护版本）
    
    Args:
        table: 表名
        
    Returns:
        ToolResponse: 表结构信息
    """
    # 表结构查询不涉及Token，直接调用
    result = Tool.get_table_schema(table)
    
    return result
