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
        # ⭐ P0: 文件格式验证
        # 1. 检查文件是否为二进制CDX格式
        with open(cdxml_path, 'rb') as f:
            header = f.read(4)
            if header == b'VjCD':
                logger.error(f"[CDXML_XML] 文件 {cdxml_path} 是CDX二进制格式，不是CDXML文本格式")
                return [], "错误：这是CDX二进制文件，请使用CDXML格式或转换后重试"
        
        # 2. 读取文件内容（支持多种编码）
        content = None
        for encoding in ['utf-8', 'utf-8-sig', 'gbk', 'latin-1']:
            try:
                with open(cdxml_path, 'r', encoding=encoding) as f:
                    content = f.read()
                logger.debug(f"[CDXML_XML] 成功使用 {encoding} 编码读取文件")
                break
            except UnicodeDecodeError:
                continue
        
        if not content:
            logger.error(f"[CDXML_XML] 无法读取文件 {cdxml_path}，尝试了多种编码均失败")
            return [], "文件编码错误，无法读取"
        
        # 3. 验证XML格式
        if not content.strip().startswith('<?xml') and not content.strip().startswith('<CDXML'):
            logger.error(f"[CDXML_XML] 文件不是有效的XML/CDXML格式")
            return [], "文件格式错误：不是有效的CDXML文件"
        
        tree = ET.ElementTree(ET.fromstring(content))
        root = tree.getroot()
        
        molecules = []
        seen_canonical = set()  # 使用canonical SMILES进行去重
        logger.info(f"[CDXML_XML] 开始解析CDXML文件，根标签: {root.tag}")
        
        # 方法1: 查找所有可能包含SMILES的属性
        # 在整个XML树中搜索所有元素
        for elem in root.iter():
            # 检查元素的所有属性
            for attr_name, attr_value in elem.attrib.items():
                if attr_name.lower() in ['smiles', 'canonicalsmiles', 'isomericsmiles']:
                    if attr_value and attr_value.strip():
                        # 使用canonical SMILES进行去重
                        try:
                            from smiles_utils import canonicalize_smiles
                            canonical, err = canonicalize_smiles(attr_value.strip())
                            if canonical and canonical not in seen_canonical:
                                name = elem.get('name', elem.get('id', f'Molecule_{len(molecules)+1}'))
                                molecules.append((canonical, name))
                                seen_canonical.add(canonical)
                                logger.info(f"[CDXML_XML] 从属性 {attr_name} 提取: {attr_value[:50]} -> {canonical[:50]}")
                        except Exception as e:
                            logger.debug(f"[CDXML_XML] SMILES标准化失败: {attr_value} - {e}")
        
        # ⭐ P1: 检测反应式（包含反应箭头）
        arrows = root.findall('.//arrow')
        if arrows:
            logger.warning(f"[CDXML_XML] ⚠️  检测到 {len(arrows)} 个反应箭头！")
            logger.warning(f"[CDXML_XML] 这可能是反应式而非单一分子，建议分别保存反应物和产物")
        
        # 方法2: 查找fragment节点（ChemDraw的分子容器）
        fragments = root.findall('.//fragment')
        logger.info(f"[CDXML_XML] 找到 {len(fragments)} 个fragment节点")
        
        # ⭐ P0: 检测空白文件
        if not fragments:
            logger.warning(f"[CDXML_XML] ⚠️  文件中未发现任何fragment节点")
            return [], "文件中没有化学结构"
        
        # 检查是否所有fragment都为空
        all_empty = all(len(f.findall('.//n')) == 0 for f in fragments)
        if all_empty:
            logger.warning(f"[CDXML_XML] ⚠️  所有fragment都为空，文件中无有效化学结构")
            return [], "文件中没有有效的化学结构"
        
        for idx, frag in enumerate(fragments):
            # 尝试从fragment构建分子
            atoms = frag.findall('.//n')  # ChemDraw使用<n>表示节点/原子
            bonds = frag.findall('.//b')  # ChemDraw使用<b>表示键
            
            if atoms and bonds:
                logger.info(f"[CDXML_XML] Fragment {idx}: {len(atoms)} 原子, {len(bonds)} 键")
                
                # 尝试用RDKit从原子/键信息构建分子
                smiles = _build_smiles_from_atoms_bonds(atoms, bonds, frag.get('id', f'frag_{idx}'))
                if smiles:
                    # 使用canonical SMILES进行去重
                    try:
                        from smiles_utils import canonicalize_smiles
                        canonical, err = canonicalize_smiles(smiles)
                        if canonical and canonical not in seen_canonical:
                            name = frag.get('name', frag.get('id', f'Molecule_{len(molecules)+1}'))
                            molecules.append((canonical, name))
                            seen_canonical.add(canonical)
                            logger.info(f"[CDXML_XML] Fragment构建成功: {smiles} -> {canonical}")
                    except Exception as e:
                        logger.debug(f"[CDXML_XML] SMILES标准化失败: {smiles} - {e}")
        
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
                        if canonical and canonical not in seen_canonical:
                            molecules.append((canonical, 'TextLabel'))
                            seen_canonical.add(canonical)
                            logger.info(f"[CDXML_XML] 从文本节点提取: {text_content[:50]} -> {canonical[:50]}")
                    except:
                        pass
        
        if molecules:
            logger.info(f"[CDXML_XML] 成功从XML提取 {len(molecules)} 个唯一SMILES（标准化后）")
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
    
    增强功能：
    - 支持原子电荷（Charge属性）
    - 支持同位素（Isotope属性）
    - 支持显式氢（NumHydrogens属性）
    - 支持自由基（Radical属性）⭐ NEW
    - 详细的错误诊断
    """
    
    # ⭐ P0: 超大分子预警
    if len(atoms) > 200:
        logger.warning(f"[CDXML_XML] ⚠️  超大分子警告: Fragment {frag_id} 包含 {len(atoms)} 个原子，处理可能耗时较长")
    try:
        from rdkit import Chem
        from rdkit.Chem import AllChem
        
        # 创建一个可编辑的分子
        mol = Chem.RWMol()
        atom_map = {}  # CDXML ID -> RDKit atom index
        parse_errors = []  # 记录解析错误
        
        # 添加原子
        for atom in atoms:
            atom_id = atom.get('id')
            # ChemDraw使用Element属性存储元素符号（如6=C, 7=N, 8=O）
            element_num = atom.get('Element')
            
            if not element_num:
                # 尝试从NodeType或其他属性推断
                node_type = atom.get('NodeType')
                element_label = atom.get('Element_label')  # 某些CDXML版本使用
                
                # 🔧 改进：深度提取文本标签中的元素信息
                text_label = None
                for child in atom:
                    if child.tag == 't':
                        # 深入<t>标签内部查找<s>标签（ChemDraw 23.x格式）
                        for subchild in child:
                            if subchild.tag == 's' and subchild.text:
                                text_label = subchild.text.strip()
                                break
                        if not text_label and child.text:
                            text_label = child.text.strip()
                    elif child.tag == 's' and child.text:
                        text_label = child.text.strip()
                    
                    if text_label:
                        break
                
                # 🔧 改进：从文本标签解析元素符号（处理C+, O-, Cl等）
                if text_label:
                    # 去除电荷符号和数字，提取元素符号
                    element_symbol = text_label.replace('+', '').replace('-', '')
                    # 去除数字（如2+变成空）
                    import re
                    element_symbol = re.sub(r'\d', '', element_symbol).strip()
                    
                    element_map = {
                        'C': 6, 'N': 7, 'O': 8, 'S': 16, 'P': 15, 
                        'F': 9, 'Cl': 17, 'Br': 35, 'I': 53, 'H': 1,
                        'B': 5, 'Si': 14, 'Se': 34, 'As': 33
                    }
                    
                    if element_symbol in element_map:
                        element_num = str(element_map[element_symbol])
                        logger.debug(f"[CDXML_XML] 原子 {atom_id}: 从文本标签 '{text_label}' 推断元素 {element_symbol} -> {element_num}")
                
                # 如果文本标签解析失败，尝试其他方法
                if not element_num and element_label:
                    # 尝试从标签推断元素
                    element_map = {'C': 6, 'N': 7, 'O': 8, 'S': 16, 'P': 15, 'F': 9, 'Cl': 17, 'Br': 35, 'I': 53}
                    element_num = str(element_map.get(element_label, 6))
                    logger.debug(f"[CDXML_XML] 原子 {atom_id}: 从Element_label推断元素 {element_label} -> {element_num}")
                
                if not element_num and (node_type == 'Unspecified' or node_type == 'GenericNickname'):
                    # 默认为碳原子
                    element_num = '6'
                    logger.debug(f"[CDXML_XML] 原子 {atom_id}: NodeType={node_type}，默认为碳")
                
                # 最后的默认处理：即使有文本标签但无法推断，也默认为碳
                if not element_num:
                    if text_label:
                        logger.warning(f"[CDXML_XML] 原子 {atom_id}: 无法从标签 '{text_label}' 推断元素，默认为碳")
                    else:
                        logger.debug(f"[CDXML_XML] 原子 {atom_id}: 无Element属性且无标签，默认为碳（隐式碳）")
                    element_num = '6'  # ✅ 改为默认碳而不是跳过原子
            
            try:
                element_num = int(element_num)
                rdkit_atom = Chem.Atom(element_num)
                
                # 处理原子电荷
                charge = atom.get('Charge')
                if charge:
                    try:
                        rdkit_atom.SetFormalCharge(int(charge))
                        logger.debug(f"[CDXML_XML] 原子 {atom_id}: 设置电荷 {charge}")
                    except ValueError:
                        parse_errors.append(f"原子 {atom_id} 电荷格式错误: {charge}")
                
                # 处理同位素
                isotope = atom.get('Isotope')
                if isotope:
                    try:
                        rdkit_atom.SetIsotope(int(isotope))
                        logger.debug(f"[CDXML_XML] 原子 {atom_id}: 设置同位素 {isotope}")
                    except ValueError:
                        parse_errors.append(f"原子 {atom_id} 同位素格式错误: {isotope}")
                
                # 处理显式氢数
                num_hydrogens = atom.get('NumHydrogens')
                if num_hydrogens:
                    try:
                        rdkit_atom.SetNumExplicitHs(int(num_hydrogens))
                        logger.debug(f"[CDXML_XML] 原子 {atom_id}: 设置氢数 {num_hydrogens}")
                    except ValueError:
                        parse_errors.append(f"原子 {atom_id} 氢数格式错误: {num_hydrogens}")
                
                # ⭐ P0: 处理自由基 (Radical属性)
                radical = atom.get('Radical')
                if radical:
                    try:
                        # ChemDraw的Radical类型: Singlet, Doublet, Triplet, None
                        radical_electrons = 0
                        if radical == 'Doublet':
                            radical_electrons = 1
                        elif radical == 'Triplet':
                            radical_electrons = 2
                        
                        if radical_electrons > 0:
                            rdkit_atom.SetNumRadicalElectrons(radical_electrons)
                            logger.debug(f"[CDXML_XML] 原子 {atom_id}: 设置自由基电子数 {radical_electrons}")
                    except Exception as e:
                        parse_errors.append(f"原子 {atom_id} 自由基设置错误: {radical} - {e}")
                
                idx = mol.AddAtom(rdkit_atom)
                atom_map[atom_id] = idx
                
            except Exception as e:
                parse_errors.append(f"原子 {atom_id} 解析失败: {str(e)}")
                logger.debug(f"[CDXML_XML] 原子解析错误: {e}")
        
        # 添加键
        bond_errors = []  # 记录键解析错误
        for bond in bonds:
            begin_id = bond.get('B')  # Begin atom
            end_id = bond.get('E')    # End atom
            order = bond.get('Order', '1')  # Bond order
            
            if not begin_id or not end_id:
                bond_errors.append(f"键缺少起始或结束原子: B={begin_id}, E={end_id}")
                continue
            
            if begin_id not in atom_map or end_id not in atom_map:
                bond_errors.append(f"键引用了未知原子: B={begin_id}, E={end_id}")
                continue
            
            begin_idx = atom_map[begin_id]
            end_idx = atom_map[end_id]
            
            # 转换键级
            bond_type = Chem.BondType.SINGLE
            bond_dir = Chem.BondDir.NONE  # 立体化学方向信息
            
            try:
                # ⭐ P0: 检测配位键（金属配合物）
                display_type = bond.get('Display', '')
                bond_display = bond.get('BondDisplay', '')
                
                if display_type == 'Coordination' or bond_display == 'Coordination':
                    # 配位键（金属-配体键）
                    bond_type = Chem.BondType.DATIVE
                    logger.debug(f"[CDXML_XML] 键 {begin_id}-{end_id}: 设置为配位键")
                # 基本键类型
                elif order == '2':
                    bond_type = Chem.BondType.DOUBLE
                elif order == '3':
                    bond_type = Chem.BondType.TRIPLE
                elif order == '1.5':
                    bond_type = Chem.BondType.AROMATIC
                elif order == '1':
                    bond_type = Chem.BondType.SINGLE
                else:
                    # 尝试转换为浮点数
                    try:
                        order_float = float(order)
                        if 1.4 <= order_float <= 1.6:
                            bond_type = Chem.BondType.AROMATIC
                        else:
                            logger.debug(f"[CDXML_XML] 未知键级 {order}，默认为单键")
                    except ValueError:
                        logger.debug(f"[CDXML_XML] 无法解析键级 {order}，默认为单键")
                
                # 处理立体化学信息 - 使用BondDir而不是BondStereo
                # (display_type 和 bond_display 已在前面获取)
                
                if display_type == 'WedgeBegin' or bond_display == 'WedgeBegin':
                    bond_dir = Chem.BondDir.BEGINWEDGE
                    logger.debug(f"[CDXML_XML] 键 {begin_id}-{end_id}: 设置为楔形键（向前）")
                elif display_type == 'WedgedHashBegin' or display_type == 'WedgedHashEnd' or bond_display == 'WedgedHashBegin' or bond_display == 'WedgedHashEnd':
                    bond_dir = Chem.BondDir.BEGINDASH
                    logger.debug(f"[CDXML_XML] 键 {begin_id}-{end_id}: 设置为虚线键（向后）")
                elif display_type == 'Hash' or bond_display == 'Hash':
                    bond_dir = Chem.BondDir.BEGINDASH
                    logger.debug(f"[CDXML_XML] 键 {begin_id}-{end_id}: 设置为虚线键")
                
                # 添加键
                bond_idx = mol.AddBond(begin_idx, end_idx, bond_type) - 1
                
                # 设置立体化学方向信息 - 使用SetBondDir而不是SetStereo
                if bond_dir != Chem.BondDir.NONE:
                    mol.GetBondWithIdx(bond_idx).SetBondDir(bond_dir)
                
            except Exception as e:
                bond_errors.append(f"键 {begin_id}-{end_id} 添加失败: {str(e)}")
                logger.debug(f"[CDXML_XML] 键添加错误: {e}")
        
        # 汇总诊断信息
        if parse_errors or bond_errors:
            logger.info(f"[CDXML_XML] 解析警告 - 原子错误: {len(parse_errors)}, 键错误: {len(bond_errors)}")
            for err in parse_errors[:3]:  # 只记录前3个错误
                logger.debug(f"  原子: {err}")
            for err in bond_errors[:3]:
                logger.debug(f"  键: {err}")
        
        # 转换为普通分子并验证
        mol = mol.GetMol()
        if not mol or mol.GetNumAtoms() == 0:
            error_msg = f"构建失败: 0个有效原子"
            if parse_errors:
                error_msg += f"（{len(parse_errors)}个原子解析错误）"
            logger.warning(f"[CDXML_XML] {error_msg}")
            return None
        
        # 分子验证和规范化
        try:
            Chem.SanitizeMol(mol)
            
            # 检查分子是否化学上合理
            # 1. 检查是否有孤立的原子（没有键）
            num_bonds = mol.GetNumBonds()
            num_atoms = mol.GetNumAtoms()
            if num_bonds == 0 and num_atoms > 1:
                logger.warning(f"[CDXML_XML] 分子 {frag_id} 包含 {num_atoms} 个孤立原子，可能不完整")
            
            # 2. 生成SMILES（保留立体化学信息）
            # AssignStereochemistry会根据BondDir自动推断手性中心
            Chem.AssignStereochemistry(mol, cleanIt=True, force=True)
            
            # ⭐ P1: 手性中心检测
            try:
                chiral_centers = Chem.FindMolChiralCenters(mol, includeUnassigned=True)
                unassigned = [c for c in chiral_centers if c[1] == '?']
                if unassigned:
                    logger.warning(f"[CDXML_XML] 分子 {frag_id} 存在 {len(unassigned)} 个未指定立体化学的手性中心")
                    logger.debug(f"  └─ 未指定手性原子: {[c[0] for c in unassigned]}")
            except Exception as e:
                logger.debug(f"[CDXML_XML] 手性中心检测失败: {e}")
            
            smiles = Chem.MolToSmiles(mol, isomericSmiles=True)  # 启用同分异构体SMILES
            
            # 3. 验证SMILES可以被解析回分子（双向验证）
            test_mol = Chem.MolFromSmiles(smiles)
            if not test_mol:
                logger.warning(f"[CDXML_XML] 生成的SMILES无法被解析: {smiles}")
                return None
            
            logger.info(f"[CDXML_XML] 从原子/键构建分子 {frag_id}: {smiles} ({num_atoms}原子, {num_bonds}键)")
            
            # 额外的诊断信息
            if parse_errors or bond_errors:
                logger.info(f"  └─ 成功构建，但有警告: {len(parse_errors)}个原子问题, {len(bond_errors)}个键问题")
            
            return smiles
            
        except Exception as e:
            logger.warning(f"[CDXML_XML] 分子规范化失败 {frag_id}: {str(e)}")
            logger.debug(f"  └─ 原子数: {mol.GetNumAtoms()}, 键数: {mol.GetNumBonds()}")
            logger.debug(f"  └─ 原子错误: {len(parse_errors)}, 键错误: {len(bond_errors)}")
            return None
        
    except Exception as e:
        logger.warning(f"[CDXML_XML] 从原子/键构建失败 {frag_id}: {str(e)}")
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
