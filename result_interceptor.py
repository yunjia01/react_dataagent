# -*- coding: utf-8 -*-
"""结果拦截器 - 实现双通道输出

功能：
1. 用户通道：展示完整数据（包含SMILES）
2. LLM通道：展示脱敏数据（SMILES已过滤）

架构：
Tool.py → 完整数据 → ResultInterceptor → 分流 → [用户通道 + LLM通道]
"""
from typing import Any, Dict, Optional
from agentscope.tool import ToolResponse
from agentscope.message import TextBlock
import re


class ResultInterceptor:
    """结果拦截器 - 处理工具返回结果的双通道分流"""
    
    def __init__(self, protector=None, enable_user_channel: bool = True):
        """初始化拦截器
        
        Args:
            protector: SMILESProtector实例
            enable_user_channel: 是否启用用户通道（显示完整数据）
        """
        self.protector = protector
        self.enable_user_channel = enable_user_channel
    
    def intercept(self, result: ToolResponse, tool_name: str = "unknown") -> tuple[str, ToolResponse]:
        """拦截工具结果，分成两个通道
        
        Args:
            result: 工具返回的完整结果
            tool_name: 工具名称
            
        Returns:
            tuple[str, ToolResponse]: (用户通道内容, LLM通道内容)
        """
        # 提取result content
        raw_content = self._extract_content(result)
        
        # 用户通道：完整数据
        user_content = raw_content
        
        # LLM通道：脱敏数据（移除SMILES字段）
        llm_content = self._mask_for_llm(raw_content)
        
        # 构造LLM的ToolResponse
        llm_result = ToolResponse(
            content=[TextBlock(type="text", text=llm_content)]
        )
        
        return user_content, llm_result
    
    def _extract_content(self, result: ToolResponse) -> str:
        """提取ToolResponse中的文本内容
        
        Args:
            result: ToolResponse对象
            
        Returns:
            str: 提取的文本内容
        """
        if hasattr(result, 'content'):
            if isinstance(result.content, list):
                # 如果是TextBlock列表
                texts = []
                for item in result.content:
                    if hasattr(item, 'text'):
                        texts.append(item.text)
                    elif isinstance(item, dict) and 'text' in item:
                        texts.append(item['text'])
                return '\n'.join(texts)
            elif isinstance(result.content, str):
                return result.content
        
        return str(result)
    
    def _mask_for_llm(self, content: str) -> str:
        """为LLM脱敏内容（移除SMILES相关行）
        
        Args:
            content: 原始内容
            
        Returns:
            str: 脱敏后的内容
        """
        if not content:
            return content
        
        lines = content.split('\n')
        filtered_lines = []
        
        for line in lines:
            # 跳过包含smiles的行（不区分大小写）
            if self._is_smiles_line(line):
                continue
            
            # 跳过包含canonical_smiles的行
            if 'canonical_smiles' in line.lower():
                continue
            
            filtered_lines.append(line)
        
        return '\n'.join(filtered_lines)
    
    def _is_smiles_line(self, line: str) -> bool:
        """判断一行是否是SMILES数据行
        
        Args:
            line: 文本行
            
        Returns:
            bool: True表示是SMILES行
        """
        # 匹配 "smiles: ..." 或 "  smiles: ..." 格式
        if re.match(r'^\s*smiles\s*:', line, re.IGNORECASE):
            return True
        
        return False
    
    def display_to_user(self, content: str, tool_name: str = "工具"):
        """向用户展示完整数据
        
        Args:
            content: 要展示的内容
            tool_name: 工具名称
        """
        if not self.enable_user_channel:
            return
        
        print("\n" + "=" * 70)
        print(f"📊 {tool_name} 执行结果（完整数据）")
        print("=" * 70)
        print(content)
        print("=" * 70 + "\n")


def create_interceptor(protector=None, enable_user_channel: bool = True) -> ResultInterceptor:
    """创建结果拦截器实例
    
    Args:
        protector: SMILESProtector实例
        enable_user_channel: 是否启用用户通道
        
    Returns:
        ResultInterceptor: 拦截器实例
    """
    return ResultInterceptor(protector, enable_user_channel)
