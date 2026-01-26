# -*- coding: utf-8 -*-
"""CDXML文件处理工具
从ChemDraw的CDXML格式中提取SMILES结构式
"""

import os
import logging
import xml.etree.ElementTree as ET
from typing import List, Tuple, Optional

logger = logging.getLogger(__name__)

# ==================== CDXML XML解析 ====================

def extract_smiles_from_cdxml_xml(cdxml_path: str) -> Tuple[List[Tuple[str, str]], Optional[str]]:
    """
    直接解析CDXML的XML格式提取分子信息
    
    CDXML是基于XML的格式，此函数尝试多种方法提取SMILES：
    1. 从XML属性中查找预存储的SMILES
    2. 从fragment节点提取原子/键信息并用RDKit构建分子
    3. 从特殊标签（如representations）中提取SMILES
    
    参数:
        cdxml_path: CDXML文件路径
    
    返回:
        (molecules_list, error_message)
    """
    try:
        # 解析XML
        with open(cdxml_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        tree = ET.ElementTree(ET.fromstring(content))
        root = tree.getroot()
        
        molecules = []
        logger.info(f"[CDXML_XML] 开始解析CDXML文件，根标签: {root.tag}")
        
        # 方法1: 查找所有可能包含SMILES的属性
        # 在整个XML树中搜索所有元素
        for elem in root.iter():
            # 检查元素的所有属性
            for attr_name, attr_value in elem.attrib.items():
                if attr_name.lower() in ['smiles', 'canonicalsmiles', 'isomericsmiles']:
                    if attr_value and attr_value.strip() and attr_value not in [mol[0] for mol in molecules]:
                        name = elem.get('name', elem.get('id', f'Molecule_{len(molecules)+1}'))
                        molecules.append((attr_value.strip(), name))
                        logger.info(f"[CDXML_XML] 从属性 {attr_name} 提取: {attr_value[:50]}")
        
        # 方法2: 查找fragment节点（ChemDraw的分子容器）
        fragments = root.findall('.//fragment')
        logger.info(f"[CDXML_XML] 找到 {len(fragments)} 个fragment节点")
        
        for idx, frag in enumerate(fragments):
            # 尝试从fragment构建分子
            atoms = frag.findall('.//n')  # ChemDraw使用<n>表示节点/原子
            bonds = frag.findall('.//b')  # ChemDraw使用<b>表示键
            
            if atoms and bonds:
                logger.info(f"[CDXML_XML] Fragment {idx}: {len(atoms)} 原子, {len(bonds)} 键")
                
                # 尝试用RDKit从原子/键信息构建分子
                smiles = _build_smiles_from_atoms_bonds(atoms, bonds, frag.get('id', f'frag_{idx}'))
                if smiles:
                    name = frag.get('name', frag.get('id', f'Molecule_{len(molecules)+1}'))
                    if smiles not in [mol[0] for mol in molecules]:
                        molecules.append((smiles, name))
        
        # 方法3: 查找text或label节点中的SMILES（有时用户会复制SMILES到文档中）
        text_nodes = root.findall('.//t') + root.findall('.//s')
        for text_node in text_nodes:
            text_content = text_node.text
            if text_content and len(text_content) > 3:
                # 简单检测：SMILES通常包含字母和特殊字符
                if any(c in text_content for c in ['C', 'N', 'O', 'S', '(', ')', '=']):
                    # 验证是否为有效SMILES
                    try:
                        from smiles_utils import canonicalize_smiles
                        canonical, err = canonicalize_smiles(text_content.strip())
                        if canonical and canonical not in [mol[0] for mol in molecules]:
                            molecules.append((canonical, 'TextLabel'))
                            logger.info(f"[CDXML_XML] 从文本节点提取: {text_content[:50]}")
                    except:
                        pass
        
        if molecules:
            logger.info(f"[CDXML_XML] 成功从XML提取 {len(molecules)} 个SMILES")
            return molecules, None
        
        # 如果所有方法都失败，返回详细的诊断信息
        return [], (
            "CDXML文件中未找到SMILES信息\n"
            f"文件包含: {len(list(root.iter()))} 个XML元素\n"
            f"找到 {len(fragments)} 个fragment节点\n"
            "建议：在ChemDraw中另存为.mol或.sdf格式"
        )
        
    except ET.ParseError as e:
        return [], f"XML解析失败: {str(e)}"
    except UnicodeDecodeError:
        # 尝试其他编码
        try:
            with open(cdxml_path, 'r', encoding='gbk') as f:
                content = f.read()
            tree = ET.ElementTree(ET.fromstring(content))
            # 递归调用（使用UTF-8临时文件）
            return extract_smiles_from_cdxml_xml(cdxml_path)
        except:
            return [], "文件编码错误，无法读取CDXML"
    except Exception as e:
        logger.error(f"[CDXML_XML] 解析错误: {str(e)}")
        return [], f"CDXML XML解析错误: {str(e)}"


def _build_smiles_from_atoms_bonds(atoms, bonds, frag_id: str) -> Optional[str]:
    """
    从CDXML的原子和键信息构建SMILES
    
    这是一个复杂的过程，需要：
    1. 解析原子类型和坐标
    2. 解析键的连接关系
    3. 使用RDKit构建分子对象
    4. 生成SMILES
    """
    try:
        from rdkit import Chem
        from rdkit.Chem import AllChem
        
        # 创建一个可编辑的分子
        mol = Chem.RWMol()
        atom_map = {}  # CDXML ID -> RDKit atom index
        
        # 添加原子
        for atom in atoms:
            atom_id = atom.get('id')
            # ChemDraw使用Element属性存储元素符号（如6=C, 7=N, 8=O）
            element_num = atom.get('Element')
            
            if element_num:
                try:
                    element_num = int(element_num)
                    rdkit_atom = Chem.Atom(element_num)
                    idx = mol.AddAtom(rdkit_atom)
                    atom_map[atom_id] = idx
                except:
                    pass
        
        # 添加键
        for bond in bonds:
            begin_id = bond.get('B')  # Begin atom
            end_id = bond.get('E')    # End atom
            order = bond.get('Order', '1')  # Bond order
            
            if begin_id in atom_map and end_id in atom_map:
                begin_idx = atom_map[begin_id]
                end_idx = atom_map[end_id]
                
                # 转换键级
                bond_type = Chem.BondType.SINGLE
                if order == '2':
                    bond_type = Chem.BondType.DOUBLE
                elif order == '3':
                    bond_type = Chem.BondType.TRIPLE
                elif order == '1.5':
                    bond_type = Chem.BondType.AROMATIC
                
                mol.AddBond(begin_idx, end_idx, bond_type)
        
        # 转换为普通分子并生成SMILES
        mol = mol.GetMol()
        if mol and mol.GetNumAtoms() > 0:
            Chem.SanitizeMol(mol)
            smiles = Chem.MolToSmiles(mol)
            logger.info(f"[CDXML_XML] 从原子/键构建分子 {frag_id}: {smiles}")
            return smiles
        
        return None
        
    except Exception as e:
        logger.warning(f"[CDXML_XML] 从原子/键构建失败: {str(e)}")
        return None


# ==================== Open Babel解析 ====================

def extract_smiles_from_cdxml(cdxml_path: str) -> Tuple[List[Tuple[str, str]], Optional[str]]:
    """
    从化学结构文件中提取所有分子的SMILES
    
    支持格式：
        - .cdxml: ChemDraw XML格式（需Open Babel完整版）
        - .cdx: ChemDraw二进制格式
        - .mol: MDL Molfile格式
        - .sdf: Structure Data File格式
    
    参数:
        cdxml_path: 化学结构文件路径
    
    返回:
        (
            [(smiles1, name1), (smiles2, name2), ...],  # 成功提取的分子列表
            error_message  # 错误信息（如果有）
        )
    
    示例:
        molecules, error = extract_smiles_from_cdxml("aspirin.mol")
        if error:
            print(f"错误: {error}")
        else:
            for smiles, name in molecules:
                print(f"{name}: {smiles}")
    """
    # 验证文件存在
    if not os.path.exists(cdxml_path):
        return [], f"文件不存在: {cdxml_path}"
    
    # 获取文件扩展名
    ext = os.path.splitext(cdxml_path)[1].lower()
    
    # 支持的格式映射
    supported_formats = {
        '.cdxml': 'cdxml',
        '.cdx': 'cdx',
        '.mol': 'mol',
        '.sdf': 'sdf',
        '.sd': 'sdf'
    }
    
    if ext not in supported_formats:
        return [], (
            f"不支持的文件格式: {ext}\n"
            f"支持的格式: {', '.join(supported_formats.keys())}"
        )
    
    try:
        # 尝试导入Open Babel
        try:
            from openbabel import openbabel
        except ImportError:
            return [], (
                "未安装 Open Babel 库\n"
                "请运行: pip install openbabel-wheel\n"
                "或: conda install -c conda-forge openbabel"
            )
        
        # 配置转换器
        obConversion = openbabel.OBConversion()
        
        # 根据文件格式设置输入格式
        input_format = supported_formats[ext]
        logger.info(f"[CDXML] 文件格式: {ext} -> Open Babel格式: {input_format}")
        
        # 设置输入和输出格式
        if not obConversion.SetInAndOutFormats(input_format, "smi"):
            # 如果是CDXML格式不支持，尝试XML解析
            if ext == '.cdxml':
                logger.info(f"[CDXML] Open Babel不支持CDXML，尝试XML直接解析...")
                molecules, xml_error = extract_smiles_from_cdxml_xml(cdxml_path)
                
                if molecules:
                    logger.info(f"[CDXML] XML解析成功，提取到 {len(molecules)} 个分子")
                    return molecules, None
                else:
                    # XML解析也失败
                    return [], (
                        f"❌ CDXML文件解析失败\n\n"
                        f"Open Babel: 不支持CDXML格式\n"
                        f"XML解析: {xml_error}\n\n"
                        "💡 解决方案：\n"
                        "1. 在ChemDraw中：File → Save As → 选择 'MDL Molfile (*.mol)' 格式\n"
                        "2. 或者：Edit → Copy As → SMILES，然后直接把SMILES发给我查询\n"
                        "3. 或者：File → Save As → 选择 'SDF (*.sdf)' 格式\n\n"
                        f"当前Open Babel版本: {openbabel.OBReleaseVersion()}\n"
                        f"支持的格式: .mol, .sdf, .cdx（不支持 .cdxml）"
                    )
            else:
                # 其他格式不支持
                return [], (
                    f"❌ 当前Open Babel版本不支持 {ext} 格式\n\n"
                    "💡 解决方案：\n"
                    "1. 在ChemDraw中：File → Save As → 选择 'MDL Molfile (*.mol)' 格式\n"
                    "2. 或者：Edit → Copy As → SMILES，然后直接把SMILES发给我查询\n"
                    "3. 或者：File → Save As → 选择 'SDF (*.sdf)' 格式\n\n"
                    f"当前Open Babel版本: {openbabel.OBReleaseVersion()}\n"
                    f"支持的格式: .mol, .sdf, .cdx（不支持 .cdxml）"
                )
        
        # 读取所有分子
        molecules = []
        mol = openbabel.OBMol()
        
        # 读取第一个分子
        more_molecules = obConversion.ReadFile(mol, cdxml_path)
        
        if not more_molecules:
            return [], "CDXML文件中未找到有效的分子结构"
        
        # 循环读取所有分子
        while more_molecules:
            # 提取SMILES
            smiles = obConversion.WriteString(mol).strip()
            
            # 提取分子名称（如果有）
            title = mol.GetTitle().strip()
            
            # 只添加有效的SMILES
            if smiles and smiles != "":
                molecules.append((smiles, title))
                logger.info(f"[CDXML] 提取分子: {smiles} ({title or '未命名'})")
            
            # 尝试读取下一个分子
            mol = openbabel.OBMol()
            more_molecules = obConversion.Read(mol)
        
        if not molecules:
            return [], "CDXML解析成功，但未提取到有效分子"
        
        logger.info(f"[CDXML] 成功从 {cdxml_path} 提取 {len(molecules)} 个分子")
        return molecules, None
        
    except Exception as e:
        error_msg = f"CDXML解析失败: {str(e)}"
        logger.error(f"[CDXML] {error_msg}")
        return [], error_msg


def extract_and_canonicalize(cdxml_path: str) -> Tuple[List[Tuple[str, str]], Optional[str]]:
    """
    从CDXML提取SMILES并标准化为Canonical SMILES
    
    这是推荐的高级函数，组合了：
    1. Open Babel提取（支持CDXML）
    2. RDKit标准化（与现有系统一致）
    3. 自动去重（同一分子只保留一次）
    
    参数:
        cdxml_path: CDXML文件路径
    
    返回:
        (
            [(canonical_smiles1, name1), ...],  # 标准化后的分子列表（已去重）
            error_message  # 错误信息（如果有）
        )
    
    示例:
        molecules, error = extract_and_canonicalize("reaction.cdxml")
        if error:
            print(f"错误: {error}")
        else:
            print(f"找到 {len(molecules)} 个唯一分子")
            for canonical, name in molecules:
                print(f"{name}: {canonical}")
    """
    # 步骤1: 用Open Babel提取原始SMILES
    raw_molecules, error = extract_smiles_from_cdxml(cdxml_path)
    
    if error:
        return [], error
    
    if not raw_molecules:
        return [], "未提取到任何分子"
    
    # 步骤2: 用RDKit标准化（复用现有工具）
    try:
        from smiles_utils import canonicalize_smiles
    except ImportError:
        return [], "无法导入 smiles_utils 模块"
    
    canonical_molecules = []
    seen_canonical = set()  # 用于去重
    invalid_count = 0
    
    for smiles, name in raw_molecules:
        # 标准化SMILES
        canonical, error_msg = canonicalize_smiles(smiles)
        
        if canonical:
            # 去重：同一个分子只保留第一次出现
            if canonical not in seen_canonical:
                canonical_molecules.append((canonical, name))
                seen_canonical.add(canonical)
                logger.info(f"[CDXML] 标准化: {smiles} → {canonical}")
            else:
                logger.info(f"[CDXML] 去重: {canonical} (重复)")
        else:
            invalid_count += 1
            logger.warning(f"[CDXML] 无效SMILES: {smiles} - {error_msg}")
    
    if not canonical_molecules:
        return [], f"所有分子都无效（共{invalid_count}个）"
    
    logger.info(
        f"[CDXML] 标准化完成: "
        f"{len(raw_molecules)}个原始分子 → "
        f"{len(canonical_molecules)}个唯一分子 "
        f"(跳过{invalid_count}个无效)"
    )
    
    return canonical_molecules, None


# ==================== 便捷函数 ====================

def get_single_smiles_from_cdxml(cdxml_path: str) -> Tuple[Optional[str], Optional[str]]:
    """
    从CDXML提取单个分子的Canonical SMILES
    
    如果CDXML包含多个分子，只返回第一个并警告
    
    返回:
        (canonical_smiles, error_message)
    
    示例:
        smiles, error = get_single_smiles_from_cdxml("benzene.cdxml")
        if error:
            print(f"错误: {error}")
        else:
            print(f"SMILES: {smiles}")
    """
    molecules, error = extract_and_canonicalize(cdxml_path)
    
    if error:
        return None, error
    
    if not molecules:
        return None, "未找到分子"
    
    if len(molecules) > 1:
        logger.warning(
            f"[CDXML] 检测到 {len(molecules)} 个分子，仅返回第一个"
        )
    
    canonical_smiles, name = molecules[0]
    return canonical_smiles, None


def validate_cdxml_file(cdxml_path: str) -> Tuple[bool, str, int]:
    """
    验证CDXML文件并返回基本信息
    
    返回:
        (is_valid, message, molecule_count)
    
    示例:
        valid, msg, count = validate_cdxml_file("test.cdxml")
        if valid:
            print(f"有效: {msg}, 包含{count}个分子")
        else:
            print(f"无效: {msg}")
    """
    # 文件存在性检查
    if not os.path.exists(cdxml_path):
        return False, "文件不存在", 0
    
    # 文件大小检查
    file_size = os.path.getsize(cdxml_path)
    if file_size == 0:
        return False, "文件为空", 0
    
    if file_size > 10 * 1024 * 1024:  # 10MB
        return False, f"文件过大 ({file_size / 1024 / 1024:.1f}MB)，可能不是有效的CDXML", 0
    
    # 尝试提取分子
    molecules, error = extract_and_canonicalize(cdxml_path)
    
    if error:
        return False, error, 0
    
    count = len(molecules)
    if count == 0:
        return False, "未找到有效分子", 0
    
    return True, f"包含 {count} 个有效分子", count


# ==================== 测试函数 ====================

if __name__ == "__main__":
    """测试CDXML提取功能"""
    import sys
    
    # 配置日志
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )
    
    print("=" * 60)
    print("CDXML → SMILES 提取工具")
    print("=" * 60)
    
    # 测试文件路径
    if len(sys.argv) > 1:
        test_file = sys.argv[1]
    else:
        print("\n用法: python cdxml_utils.py <cdxml_file_path>")
        print("\n示例:")
        print("  python cdxml_utils.py aspirin.cdxml")
        print("  python cdxml_utils.py reaction.cdxml")
        sys.exit(0)
    
    print(f"\n📁 文件: {test_file}")
    
    # 验证文件
    print("\n🔍 验证文件...")
    valid, msg, count = validate_cdxml_file(test_file)
    print(f"   {msg}")
    
    if not valid:
        print("\n❌ 验证失败")
        sys.exit(1)
    
    # 提取并标准化
    print(f"\n⚗️  提取分子（共{count}个）...")
    molecules, error = extract_and_canonicalize(test_file)
    
    if error:
        print(f"\n❌ 错误: {error}")
        sys.exit(1)
    
    # 显示结果
    print(f"\n✅ 成功提取 {len(molecules)} 个唯一分子:\n")
    
    for idx, (canonical, name) in enumerate(molecules, 1):
        print(f"[{idx}] {canonical}")
        if name:
            print(f"    名称: {name}")
    
    print("\n" + "=" * 60)
