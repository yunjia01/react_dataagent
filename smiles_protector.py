# -*- coding: utf-8 -*-
"""SMILES数据保护器 - 实现Token化和脱敏

功能：
1. 输入脱敏：将用户输入的SMILES替换为Token
2. Token还原：将Token还原为真实SMILES（供工具函数使用）
3. 输出过滤：移除工具返回中的SMILES字段
4. 映射管理：维护Token与SMILES的映射关系
"""
import hashlib
import re
from typing import Dict, Any, List, Tuple, Optional, Set


class SMILESProtector:
    """SMILES数据保护器
    
    核心功能：
    - mask_input(): 输入脱敏，SMILES → Token
    - unmask_for_tools(): Token还原，Token → {original, canonical}
    - mask_output(): 输出脱敏（本方案中简化，主要靠字段过滤）
    """
    
    # SMILES合法字符集
    SMILES_VALID_CHARS = set(
        'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'
        '0123456789@+\\-=#$:/.()[]%'
    )
    
    def __init__(self, debug: bool = False):
        """初始化保护器
        
        Args:
            debug: 是否开启调试模式
        """
        self.debug = debug
        
        # 映射表1: Token → {original_smiles, canonical_smiles}
        # 这是最重要的映射，保证原始SMILES不丢失
        self.token_to_data: Dict[str, Dict[str, str]] = {}
        
        # 映射表2: Canonical SMILES → Token
        # 保证相同分子使用同一个Token
        self.canonical_to_token: Dict[str, str] = {}
        
        # 映射表3: Original SMILES → Token
        # 用于快速查找已处理的SMILES
        self.original_to_token: Dict[str, str] = {}
        
        # 缓存：SMILES标准化结果
        self._validation_cache: Dict[str, Tuple[bool, Optional[str], Optional[str]]] = {}
    
    def mask_input(self, user_input: str) -> Tuple[str, List[Dict[str, str]]]:
        """输入脱敏：将用户输入中的SMILES替换为Token
        
        Args:
            user_input: 用户原始输入
            
        Returns:
            Tuple[str, List[Dict]]: (脱敏后的文本, 检测到的SMILES列表)
        """
        if not user_input or not isinstance(user_input, str):
            return user_input, []
        
        # ⭐ 优化：如果输入全是非ASCII字符，直接跳过（避免中文等导致的死循环）
        if not any(c.isascii() for c in user_input):
            if self.debug:
                print("[DEBUG] 输入不包含ASCII字符，跳过SMILES检测")
            return user_input, []
        
        # ⭐ 异常保护：提取候选时捕获异常
        try:
            # 提取所有可能的SMILES候选
            candidates = self._extract_candidates_by_scan(user_input)
        except Exception as e:
            if self.debug:
                print(f"[DEBUG] 提取SMILES候选时出错: {e}")
            return user_input, []
        
        if not candidates:
            return user_input, []
        
        # 验证和Token化
        detected_smiles = []
        replacements = []  # (原始SMILES, Token, 起始位置, 结束位置)
        
        for candidate, start_pos, end_pos in candidates:
            # 快速过滤明显不是SMILES的字符串
            if not self._quick_filter(candidate):
                continue
            
            # ⭐ 异常保护：验证SMILES时捕获异常
            try:
                # 使用RDKit验证并标准化
                success, canonical, error = self._canonicalize_cached(candidate)
            except Exception as e:
                if self.debug:
                    print(f"[DEBUG] 验证SMILES '{candidate}' 时出错: {e}")
                continue
            
            if success and canonical:
                # 生成或获取Token
                token = self._generate_token(candidate, canonical)
                
                replacements.append((candidate, token, start_pos, end_pos))
                detected_smiles.append({
                    'original': candidate,
                    'canonical': canonical,
                    'token': token
                })
                
                if self.debug:
                    print(f"[DEBUG] 检测到SMILES: {candidate} → {token}")
        
        # 替换（从后往前替换，避免位置偏移）
        masked_input = user_input
        for original, token, start_pos, end_pos in reversed(replacements):
            masked_input = masked_input[:start_pos] + token + masked_input[end_pos:]
        
        return masked_input, detected_smiles
    
    def unmask_for_tools(self, tool_params: Dict[str, Any]) -> Dict[str, Any]:
        """Token还原：将工具参数中的Token还原为真实SMILES
        
        Args:
            tool_params: 工具函数参数字典
            
        Returns:
            Dict[str, Any]: 还原后的参数字典
        """
        if not tool_params:
            return tool_params
        
        return self._unmask_recursive(tool_params)
    
    def _unmask_recursive(self, obj: Any) -> Any:
        """递归还原Token
        
        Args:
            obj: 任意对象（dict, list, str等）
            
        Returns:
            Any: 还原后的对象
        """
        if isinstance(obj, dict):
            result = {}
            for key, value in obj.items():
                result[key] = self._unmask_recursive(value)
            return result
        
        elif isinstance(obj, list):
            return [self._unmask_recursive(item) for item in obj]
        
        elif isinstance(obj, str):
            # 检查是否是Token
            if obj.startswith("SMILES_") and len(obj) == 15:  # SMILES_ + 8位哈希
                token_data = self.token_to_data.get(obj)
                if token_data:
                    # 返回完整的SMILES数据（包含original和canonical）
                    return {
                        'original': token_data['original'],
                        'canonical': token_data['canonical']
                    }
            return obj
        
        else:
            return obj
    
    def mask_output(self, content: str) -> str:
        """输出脱敏：将输出中的SMILES替换为Token（可选）
        
        注意：本方案中主要通过字段过滤实现，此函数作为补充
        
        Args:
            content: 工具输出内容
            
        Returns:
            str: 脱敏后的内容
        """
        if not content or not isinstance(content, str):
            return content
        
        # 遍历所有已知的canonical SMILES，替换为Token
        masked_content = content
        for canonical, token in self.canonical_to_token.items():
            if canonical in masked_content:
                masked_content = masked_content.replace(canonical, token)
        
        return masked_content
    
    def _extract_candidates_by_scan(self, text: str) -> List[Tuple[str, int, int]]:
        """通过字符扫描提取SMILES候选
        
        Args:
            text: 输入文本
            
        Returns:
            List[Tuple[str, int, int]]: [(候选SMILES, 起始位置, 结束位置), ...]
        """
        candidates = []
        i = 0
        
        while i < len(text):
            char = text[i]
            
            # ⭐ 修复：SMILES必须以ASCII字母或方括号开头（排除中文等Unicode字符）
            if (char.isascii() and char.isalpha()) or char == '[':
                # 扫描连续的SMILES字符
                start = i
                while i < len(text) and text[i] in self.SMILES_VALID_CHARS:
                    i += 1
                
                candidate = text[start:i]
                if len(candidate) >= 2:  # SMILES至少2个字符
                    candidates.append((candidate, start, i))
            else:
                i += 1
        
        return candidates
    
    def _quick_filter(self, candidate: str) -> bool:
        """快速过滤明显不是SMILES的字符串
        
        Args:
            candidate: 候选字符串
            
        Returns:
            bool: True表示可能是SMILES，需要进一步验证
        """
        # 长度检查
        if len(candidate) < 2 or len(candidate) > 500:
            return False
        
        # ⭐ 修复：必须以ASCII字母或方括号开头
        if not ((candidate[0].isascii() and candidate[0].isalpha()) or candidate[0] == '['):
            return False
        
        # 不能是纯数字
        if candidate.isdigit():
            return False
        
        # ⭐ 优化：至少包含一个字母（排除纯符号）
        if not any(c.isalpha() for c in candidate):
            return False
        
        # 常见的非SMILES关键词（中文、常见英文词）
        non_smiles_keywords = {
            '申请', '报价', '金额', '成单', '未成单', '时间', '日期',
            'insert', 'query', 'update', 'delete', 'table', 'data',
            'true', 'false', 'null', 'none', 'select', 'from', 'where'
        }
        if candidate.lower() in non_smiles_keywords:
            return False
        
        return True
    
    def _canonicalize_cached(self, smiles: str) -> Tuple[bool, Optional[str], Optional[str]]:
        """标准化SMILES（带缓存）
        
        Args:
            smiles: 原始SMILES字符串
            
        Returns:
            Tuple[bool, Optional[str], Optional[str]]: (是否成功, canonical_smiles, 错误信息)
        """
        # 检查缓存
        if smiles in self._validation_cache:
            return self._validation_cache[smiles]
        
        # ⭐ 安全检查：空字符串或过长
        if not smiles or len(smiles) > 1000:
            error_msg = "SMILES为空或过长"
            self._validation_cache[smiles] = (False, None, error_msg)
            return False, None, error_msg
        
        # 调用smiles_utils进行标准化
        try:
            from smiles_utils import canonicalize_smiles
            canonical, error = canonicalize_smiles(smiles)
            success = (canonical is not None)
            
            # 缓存结果
            self._validation_cache[smiles] = (success, canonical, error)
            
            return success, canonical, error
        except Exception as e:
            error_msg = f"标准化失败: {str(e)}"
            self._validation_cache[smiles] = (False, None, error_msg)
            return False, None, error_msg
    
    def _generate_token(self, original: str, canonical: str) -> str:
        """生成Token（基于canonical SMILES）
        
        Args:
            original: 原始SMILES
            canonical: 标准化SMILES
            
        Returns:
            str: Token字符串，格式为 SMILES_<8位哈希>
        """
        # 检查是否已经为这个canonical SMILES生成过Token
        if canonical in self.canonical_to_token:
            existing_token = self.canonical_to_token[canonical]
            
            # 更新original到Token的映射（可能有多个original对应同一个canonical）
            if original not in self.original_to_token:
                self.original_to_token[original] = existing_token
            
            return existing_token
        
        # 生成新Token（基于canonical SMILES的哈希）
        hash_obj = hashlib.md5(canonical.encode('utf-8'))
        hash_hex = hash_obj.hexdigest()[:8]
        token = f"SMILES_{hash_hex}"
        
        # 更新所有映射表
        self.token_to_data[token] = {
            'original': original,
            'canonical': canonical
        }
        self.canonical_to_token[canonical] = token
        self.original_to_token[original] = token
        
        if self.debug:
            print(f"[DEBUG] 生成Token: {original} → {canonical} → {token}")
        
        return token
    
    def get_stats(self) -> Dict[str, int]:
        """获取保护器统计信息
        
        Returns:
            Dict[str, int]: 统计信息
        """
        return {
            'total_tokens': len(self.token_to_data),
            'unique_canonical': len(self.canonical_to_token),
            'unique_original': len(self.original_to_token),
            'cache_size': len(self._validation_cache)
        }
