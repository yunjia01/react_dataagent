# -*- coding: utf-8 -*-
"""SMILES处理工具模块

功能：
1. SMILES合法性校验
2. SMILES标准化（canonical SMILES）
3. Morgan指纹生成
4. Tanimoto相似度计算
"""
from typing import Optional, Tuple

# RDKit导入改为延迟导入，避免在模块加载时因NumPy版本问题导致崩溃
# 只有在实际调用函数时才会导入RDKit，如果导入失败可以在函数内部捕获异常

# 模块级别的缓存，避免重复尝试导入
_rdkit_cache = None  # 缓存导入结果：(Chem, AllChem, DataStructs, error) 或 None


def _import_rdkit():
    """延迟导入RDKit，如果导入失败返回错误信息
    
    使用模块级别缓存，只尝试导入一次。如果导入失败，后续调用直接返回缓存的结果。
    """
    global _rdkit_cache
    
    # 如果已经尝试过导入，直接返回缓存结果
    if _rdkit_cache is not None:
        return _rdkit_cache
    
    # 第一次尝试导入
    try:
        from rdkit import Chem
        from rdkit.Chem import AllChem, DataStructs
        _rdkit_cache = (Chem, AllChem, DataStructs, None)
        return _rdkit_cache
    except ImportError as e:
        error_msg = f"RDKit模块导入失败: {str(e)}"
        _rdkit_cache = (None, None, None, error_msg)
        return _rdkit_cache
    except AttributeError as e:
        # NumPy版本不兼容导致的AttributeError
        error_msg = f"RDKit模块加载失败（NumPy版本不兼容，建议降级到numpy<2）: {str(e)}"
        _rdkit_cache = (None, None, None, error_msg)
        return _rdkit_cache
    except Exception as e:
        error_msg = f"RDKit模块初始化失败: {str(e)}"
        _rdkit_cache = (None, None, None, error_msg)
        return _rdkit_cache


def is_rdkit_available() -> Tuple[bool, Optional[str]]:
    """检查RDKit是否可用
    
    Returns:
        Tuple[bool, Optional[str]]: (是否可用, 错误信息)
                                    如果可用，错误信息为None
    """
    Chem, _, _, error = _import_rdkit()
    return Chem is not None, error


def validate_smiles(smiles: str) -> Tuple[bool, Optional[str]]:
    """校验SMILES字符串的合法性
    
    Args:
        smiles: SMILES字符串
        
    Returns:
        Tuple[bool, Optional[str]]: (是否合法, 错误信息)
                                   如果合法，错误信息为None
    """
    if not smiles or not isinstance(smiles, str):
        return False, "SMILES不能为空且必须是字符串类型"
    
    smiles = smiles.strip()
    if not smiles:
        return False, "SMILES不能为空"
    
    # 延迟导入RDKit
    Chem, _, _, error = _import_rdkit()
    if Chem is None:
        return False, error or "RDKit模块不可用"
    
    try:
        mol = Chem.MolFromSmiles(smiles)
        if mol is None:
            # 不在错误信息中暴露SMILES值，保护数据隐私
            return False, "无效的SMILES格式（请检查字符串是否正确）"
        return True, None
    except Exception as e:
        # 不在错误信息中暴露SMILES值，保护数据隐私
        return False, f"SMILES校验异常: {str(e)}"


def analyze_smiles_format_error(smiles: str) -> Optional[str]:
    """分析SMILES格式错误，提供诊断信息
    
    Args:
        smiles: SMILES字符串
        
    Returns:
        Optional[str]: 格式问题诊断信息，如果没有明显问题返回None
    """
    if not smiles or not isinstance(smiles, str):
        return None
    
    issues = []
    
    # 检查1: 立体化学标记是否用方括号括起来
    # 常见的错误：C@@H 应该是 [C@@H]
    import re
    # 查找 C@@H, C@H 等没有方括号的立体化学标记
    stereo_pattern = r'[A-Z][@]{1,2}[A-Z]'
    matches = re.findall(stereo_pattern, smiles)
    for match in matches:
        # 检查是否被方括号括起来
        if f'[{match}]' not in smiles:
            issues.append(f"立体化学标记 '{match}' 应该用方括号括起来，应该是 '[{match}]'")
    
    # 检查2: 括号是否匹配
    open_brackets = smiles.count('[')
    close_brackets = smiles.count(']')
    if open_brackets != close_brackets:
        issues.append(f"方括号不匹配：有 {open_brackets} 个 '[' 和 {close_brackets} 个 ']'")
    
    open_parens = smiles.count('(')
    close_parens = smiles.count(')')
    if open_parens != close_parens:
        issues.append(f"圆括号不匹配：有 {open_parens} 个 '(' 和 {close_parens} 个 ')'")
    
    # 检查3: 常见的格式错误模式
    if '@@' in smiles and '[C@@' not in smiles and '[N@@' not in smiles and '[O@@' not in smiles:
        # 查找 C@@ 但没有方括号的情况
        if re.search(r'[A-Z]@@[A-Z]', smiles):
            issues.append("立体化学标记 '@@' 需要用方括号括起来，例如 '[C@@H]' 而不是 'C@@H'")
    
    if issues:
        return "格式问题：\n" + "\n".join(f"  - {issue}" for issue in issues)
    
    return None


def canonicalize_smiles(smiles: str) -> Tuple[Optional[str], Optional[str]]:
    """将SMILES标准化为canonical SMILES
    
    Args:
        smiles: 原始SMILES字符串
        
    Returns:
        Tuple[Optional[str], Optional[str]]: (标准化后的SMILES, 错误信息)
                                             如果成功，错误信息为None
    """
    # 先校验合法性
    is_valid, error_msg = validate_smiles(smiles)
    if not is_valid:
        # 如果验证失败，尝试分析格式问题
        format_analysis = analyze_smiles_format_error(smiles)
        if format_analysis:
            error_msg = f"{error_msg}\n\n{format_analysis}"
        return None, error_msg
    
    # 延迟导入RDKit
    Chem, _, _, error = _import_rdkit()
    if Chem is None:
        return None, error or "RDKit模块不可用"
    
    try:
        mol = Chem.MolFromSmiles(smiles.strip())
        if mol is None:
            # 如果解析失败，尝试分析格式问题
            format_analysis = analyze_smiles_format_error(smiles)
            error_detail = f"无法解析SMILES: {smiles}"
            if format_analysis:
                error_detail += f"\n\n{format_analysis}"
            return None, error_detail
        
        # 生成canonical SMILES
        canonical_smiles = Chem.MolToSmiles(mol, canonical=True)
        return canonical_smiles, None
    except Exception as e:
        # 如果标准化失败，尝试分析格式问题
        format_analysis = analyze_smiles_format_error(smiles)
        error_detail = f"SMILES标准化失败: {str(e)}"
        if format_analysis:
            error_detail += f"\n\n{format_analysis}"
        return None, error_detail


def generate_morgan_fingerprint(smiles: str, radius: int = 2, n_bits: int = 2048) -> Tuple[Optional[object], Optional[str]]:
    """生成Morgan指纹
    
    Args:
        smiles: SMILES字符串
        radius: 指纹半径，默认2
        n_bits: 指纹位数，默认2048
        
    Returns:
        Tuple[Optional[object], Optional[str]]: (指纹对象, 错误信息)
    """
    # 先标准化SMILES
    canonical_smiles, error_msg = canonicalize_smiles(smiles)
    if canonical_smiles is None:
        return None, error_msg
    
    # 延迟导入RDKit
    Chem, AllChem, _, error = _import_rdkit()
    if Chem is None:
        return None, error or "RDKit模块不可用"
    
    try:
        mol = Chem.MolFromSmiles(canonical_smiles)
        if mol is None:
            return None, f"无法从标准化SMILES创建分子对象: {canonical_smiles}"
        
        # 生成Morgan指纹
        fp = AllChem.GetMorganFingerprintAsBitVect(mol, radius, nBits=n_bits)
        return fp, None
    except Exception as e:
        return None, f"生成Morgan指纹失败: {str(e)}"


def calculate_tanimoto_similarity(smiles1: str, smiles2: str, radius: int = 2, n_bits: int = 2048) -> Tuple[Optional[float], Optional[str]]:
    """计算两个SMILES之间的Tanimoto相似度
    
    Args:
        smiles1: 第一个SMILES字符串
        smiles2: 第二个SMILES字符串
        radius: 指纹半径，默认2
        n_bits: 指纹位数，默认2048
        
    Returns:
        Tuple[Optional[float], Optional[str]]: (相似度值(0-1), 错误信息)
                                              如果成功，错误信息为None
    """
    # 延迟导入RDKit
    _, _, DataStructs, error = _import_rdkit()
    if DataStructs is None:
        return None, error or "RDKit模块不可用"
    
    # 生成两个指纹
    fp1, error1 = generate_morgan_fingerprint(smiles1, radius, n_bits)
    if fp1 is None:
        return None, f"第一个SMILES处理失败: {error1}"
    
    fp2, error2 = generate_morgan_fingerprint(smiles2, radius, n_bits)
    if fp2 is None:
        return None, f"第二个SMILES处理失败: {error2}"
    
    try:
        # 计算Tanimoto相似度
        similarity = DataStructs.TanimotoSimilarity(fp1, fp2)
        return similarity, None
    except Exception as e:
        return None, f"计算Tanimoto相似度失败: {str(e)}"


def exact_match_smiles(smiles1: str, smiles2: str) -> Tuple[bool, Optional[str]]:
    """精确匹配两个SMILES（基于标准化后的字符串比较）
    
    流程：
    1. 标准化第一个SMILES（查询的SMILES）
    2. 标准化第二个SMILES（数据库中的SMILES）
    3. 比较标准化后的字符串
    
    Args:
        smiles1: 第一个SMILES字符串（查询的SMILES）
        smiles2: 第二个SMILES字符串（数据库中的SMILES）
        
    Returns:
        Tuple[bool, Optional[str]]: (是否匹配, 错误信息)
        - 如果标准化失败，返回 (False, 错误信息)
        - 如果标准化成功但SMILES不同，返回 (False, None)
        - 如果标准化成功且SMILES相同，返回 (True, None)
    """
    # 步骤1: 标准化第一个SMILES（查询的SMILES）
    canonical1, error1 = canonicalize_smiles(smiles1)
    if canonical1 is None:
        return False, f"第一个SMILES标准化失败: {error1} (原始值: {smiles1})"
    
    # 步骤2: 标准化第二个SMILES（数据库中的SMILES）
    canonical2, error2 = canonicalize_smiles(smiles2)
    if canonical2 is None:
        return False, f"第二个SMILES标准化失败: {error2} (原始值: {smiles2})"
    
    # 步骤3: 字符串精确匹配（标准化后的值）
    # 注意：标准化后的SMILES相同才返回True，不同返回False（无错误）
    is_match = canonical1 == canonical2
    return is_match, None
