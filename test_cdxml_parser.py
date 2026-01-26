# -*- coding: utf-8 -*-
"""
CDXML解析器测试脚本

用法:
    python test_cdxml_parser.py <cdxml_file_path>
"""

import sys
import logging
from cdxml_utils import extract_smiles_from_cdxml, extract_smiles_from_cdxml_xml

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

def test_cdxml_parser(cdxml_path):
    """测试CDXML解析器"""
    print("=" * 70)
    print("CDXML 解析器测试")
    print("=" * 70)
    print(f"\n📁 文件: {cdxml_path}\n")
    
    # 测试主解析函数（包含Open Babel + XML解析）
    print("🔍 测试方法1: 主解析函数 (extract_smiles_from_cdxml)")
    print("-" * 70)
    molecules, error = extract_smiles_from_cdxml(cdxml_path)
    
    if error:
        print(f"❌ 解析失败:\n{error}\n")
    else:
        print(f"✅ 解析成功! 找到 {len(molecules)} 个分子:\n")
        for idx, (smiles, name) in enumerate(molecules, 1):
            print(f"  [{idx}] {smiles}")
            if name:
                print(f"      名称: {name}")
        print()
    
    # 测试纯XML解析
    print("🔍 测试方法2: 纯XML解析 (extract_smiles_from_cdxml_xml)")
    print("-" * 70)
    molecules_xml, error_xml = extract_smiles_from_cdxml_xml(cdxml_path)
    
    if error_xml:
        print(f"❌ XML解析失败:\n{error_xml}\n")
    else:
        print(f"✅ XML解析成功! 找到 {len(molecules_xml)} 个分子:\n")
        for idx, (smiles, name) in enumerate(molecules_xml, 1):
            print(f"  [{idx}] {smiles}")
            if name:
                print(f"      名称: {name}")
        print()
    
    # 验证SMILES
    if molecules:
        print("✓ 验证SMILES (使用RDKit)")
        print("-" * 70)
        try:
            from smiles_utils import canonicalize_smiles
            for smiles, name in molecules:
                canonical, err = canonicalize_smiles(smiles)
                if canonical:
                    print(f"  ✅ {smiles[:50]} → 有效")
                else:
                    print(f"  ❌ {smiles[:50]} → 无效: {err}")
        except ImportError:
            print("  ⚠️  无法导入smiles_utils，跳过验证")
        print()
    
    print("=" * 70)
    print("测试完成")
    print("=" * 70)

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("使用方法:")
        print("  python test_cdxml_parser.py <cdxml_file_path>")
        print("\n示例:")
        print("  python test_cdxml_parser.py C:\\Users\\xxx\\Desktop\\molecule.cdxml")
        sys.exit(0)
    
    cdxml_file = sys.argv[1]
    test_cdxml_parser(cdxml_file)
