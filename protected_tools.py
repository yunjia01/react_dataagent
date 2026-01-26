# -*- coding: utf-8 -*-
"""保护层工具函数 - Token还原和双通道输出

这个文件是Tool.py的保护层包装，负责：
1. 调用工具前：Token → 真实SMILES
2. 调用工具后：分流输出
   - 用户通道：完整数据（包含SMILES）
   - LLM通道：脱敏数据（移除SMILES字段）

架构：
LLM → protected_tools (Token还原) → Tool.py (完整数据) → 
      → ResultInterceptor (分流) → [用户看完整 + LLM看脱敏]
"""
from typing import Dict, Any, Optional
from agentscope.tool import ToolResponse
import Tool

# 全局保护器和拦截器实例
_protector = None
_interceptor = None


def set_protector(protector):
    """设置全局保护器实例
    
    Args:
        protector: SMILESProtector实例
    """
    global _protector
    _protector = protector


def set_interceptor(interceptor):
    """设置全局拦截器实例
    
    Args:
        interceptor: ResultInterceptor实例
    """
    global _interceptor
    _interceptor = interceptor


def _process_result(result: ToolResponse, tool_name: str) -> ToolResponse:
    """处理工具结果 - 双通道输出
    
    Args:
        result: 工具返回的完整结果
        tool_name: 工具名称
        
    Returns:
        ToolResponse: 处理后的结果（供LLM使用）
    """
    if _interceptor:
        # 拦截并分流
        user_content, llm_result = _interceptor.intercept(result, tool_name)
        
        # 向用户展示完整数据
        _interceptor.display_to_user(user_content, tool_name)
        
        # 返回脱敏结果给LLM
        return llm_result
    
    # 如果没有拦截器，直接返回原结果
    return result


def insert_record(table: str, data: Dict[str, Any], confirm_duplicate: bool = False) -> ToolResponse:
    """插入记录（保护版本）
    
    Args:
        table: 表名
        data: 字段-值字典（可能包含Token）
        confirm_duplicate: 是否确认插入重复SMILES
        
    Returns:
        ToolResponse: 操作结果（用户看完整，LLM看脱敏）
    """
    # Token还原
    if _protector:
        data = _protector.unmask_for_tools(data)
    
    # 调用原始工具（返回完整数据）
    result = Tool.insert_record(table, data, confirm_duplicate)
    
    # 双通道处理
    return _process_result(result, "插入记录")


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
        ToolResponse: 查询结果（用户看完整，LLM看脱敏）
    """
    # Token还原
    if _protector and conditions:
        conditions = _protector.unmask_for_tools(conditions)
    
    # 调用原始工具（返回完整数据）
    result = Tool.query_records(table, conditions, limit, offset)
    
    # 双通道处理
    return _process_result(result, "查询记录")


def query_from_cdxml(
    cdxml_path: str,
    table: str = "quotation_records",
    mode: str = "exact",
    limit: int = 100
) -> ToolResponse:
    """从CDXML文件查询报价记录（保护版本）
    
    从CDXML文件中提取分子结构并查询数据库
    
    Args:
        cdxml_path: CDXML文件路径
        table: 数据表名（默认: quotation_records）
        mode: 查询模式 - "exact"(精确匹配) 或 "similarity"(相似度搜索)
        limit: 每个分子返回的最大记录数（默认: 100）
        
    Returns:
        ToolResponse: 查询结果（用户看完整数据，LLM看脱敏数据）
    
    特性:
        - 自动从CDXML提取所有分子的SMILES
        - 支持单分子和多分子CDXML文件
        - 完全复用现有查询逻辑
        - 自动SMILES脱敏保护
    
    示例:
        # 精确查询
        query_from_cdxml("aspirin.cdxml")
        
        # 相似度查询
        query_from_cdxml("reaction.cdxml", mode="similarity")
    """
    # 直接调用Tool.query_from_cdxml
    # CDXML文件路径不需要Token还原
    result = Tool.query_from_cdxml(cdxml_path, table, mode, limit)
    
    # 双通道处理（用户看完整数据，LLM看脱敏数据）
    return _process_result(result, "CDXML查询")


def update_record(
    table: str,
    updates: Dict[str, Any],
    confirm: bool,
    record_id: Optional[str] = None,
    conditions: Optional[Dict[str, Any]] = None
) -> ToolResponse:
    """更新记录（保护版本）- 支持流水号或条件查询
    
    Args:
        table: 表名
        updates: 更新内容（可能包含Token）
        confirm: 是否确认
        record_id: 流水号（可选）
        conditions: 查询条件（可能包含Token，可选）
        
    Returns:
        ToolResponse: 操作结果（用户看完整，LLM看脱敏）
    """
    # Token还原
    if _protector:
        updates = _protector.unmask_for_tools(updates)
        if conditions:
            conditions = _protector.unmask_for_tools(conditions)
    
    # 调用原始工具（返回完整数据）
    result = Tool.update_record(table, updates, confirm, record_id, conditions)
    
    # 双通道处理
    return _process_result(result, "更新记录")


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
        ToolResponse: 操作结果（用户看完整，LLM看脱敏）
    """
    # Token还原
    if _protector:
        conditions = _protector.unmask_for_tools(conditions)
    
    # 调用原始工具（返回完整数据）
    result = Tool.delete_records(table, conditions, confirm)
    
    # 双通道处理
    return _process_result(result, "删除记录")


def insert_from_excel(table: str, file_path: str, handle_duplicates: str = None) -> ToolResponse:
    """从Excel批量插入（保护版本）
    
    注意：Excel中的SMILES是原始数据，不需要Token还原
    但返回结果需要经过双通道处理，防止SMILES泄露给LLM
    
    Args:
        table: 表名
        file_path: Excel文件路径
        handle_duplicates: 如何处理重复SMILES
                          - None: 检测到重复时返回预览（默认）
                          - "skip": 跳过重复行
                          - "allow": 允许插入重复行
        
    Returns:
        ToolResponse: 操作结果（用户看完整，LLM看脱敏）
    """
    # 调用原始工具（返回完整数据，可能包含SMILES信息）
    result = Tool.insert_from_excel(table, file_path, handle_duplicates)
    
    # 双通道处理：保护SMILES数据隐私
    return _process_result(result, "Excel批量插入")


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


def undo_last_operation(confirm: bool = False) -> ToolResponse:
    """撤销上一步操作（保护版本）
    
    Args:
        confirm: 是否确认撤销（默认False）
        
    Returns:
        ToolResponse: 撤销结果
    """
    # 撤销操作不涉及Token，直接调用
    result = Tool.undo_last_operation(confirm)
    
    # 双通道处理
    return _process_result(result, "撤销操作")


def get_last_operation() -> ToolResponse:
    """查看上一次操作信息（保护版本）
    
    Returns:
        ToolResponse: 操作信息
    """
    # 查询操作不涉及Token，直接调用
    result = Tool.get_last_operation()
    
    return result


def delete_all_records(table: str, confirm: bool = False) -> ToolResponse:
    """删除表中所有记录（保护版本）
    
    Args:
        table: 表名
        confirm: 是否确认删除
        
    Returns:
        ToolResponse: 操作结果（用户看完整，LLM看脱敏）
    """
    # 调用原始工具
    result = Tool.delete_all_records(table, confirm)
    
    # 双通道处理：保护SMILES数据隐私
    return _process_result(result, "删除所有记录")
