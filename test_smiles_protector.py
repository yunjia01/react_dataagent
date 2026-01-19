# -*- coding: utf-8 -*-
"""SMILES保护器测试脚本

用于验证修复后的SMILES保护器是否正常工作
"""
from smiles_protector import SMILESProtector


def test_chinese_input():
    """测试1：纯中文输入（之前会死循环）"""
    print("=" * 60)
    print("测试1：纯中文输入")
    print("=" * 60)
    
    protector = SMILESProtector(debug=True)
    
    test_cases = [
        "你好",
        "查询报价",
        "插入数据",
        "删除记录"
    ]
    
    for text in test_cases:
        print(f"\n输入: {text}")
        try:
            masked, detected = protector.mask_input(text)
            print(f"✅ 成功处理")
            print(f"   输出: {masked}")
            print(f"   检测到SMILES: {len(detected)} 个")
        except Exception as e:
            print(f"❌ 失败: {e}")
    
    print("\n" + "=" * 60)


def test_english_smiles():
    """测试2：英文SMILES输入"""
    print("\n测试2：英文SMILES输入")
    print("=" * 60)
    
    protector = SMILESProtector(debug=True)
    
    test_cases = [
        "CCO",
        "查询CCO的报价",
        "插入报价：CCO，张三，10000",
        "CCCO和CC(=O)O的区别"
    ]
    
    for text in test_cases:
        print(f"\n输入: {text}")
        try:
            masked, detected = protector.mask_input(text)
            print(f"✅ 成功处理")
            print(f"   输出: {masked}")
            print(f"   检测到SMILES: {len(detected)} 个")
            for item in detected:
                print(f"     - {item['original']} → {item['token']}")
        except Exception as e:
            print(f"❌ 失败: {e}")
    
    print("\n" + "=" * 60)


def test_mixed_input():
    """测试3：混合输入"""
    print("\n测试3：混合输入")
    print("=" * 60)
    
    protector = SMILESProtector(debug=True)
    
    test_cases = [
        "你好CCO世界",
        "查询 CCO 和 CCCO",
        "中文CCO英文",
        "[C@@H](O)C化合物"
    ]
    
    for text in test_cases:
        print(f"\n输入: {text}")
        try:
            masked, detected = protector.mask_input(text)
            print(f"✅ 成功处理")
            print(f"   输出: {masked}")
            print(f"   检测到SMILES: {len(detected)} 个")
        except Exception as e:
            print(f"❌ 失败: {e}")
    
    print("\n" + "=" * 60)


def test_edge_cases():
    """测试4：边界情况"""
    print("\n测试4：边界情况")
    print("=" * 60)
    
    protector = SMILESProtector(debug=True)
    
    test_cases = [
        ("", "空字符串"),
        ("C", "单字符"),
        ("A" * 1000, "超长字符串"),
        ("123456", "纯数字"),
        ("select from table", "SQL关键词"),
    ]
    
    for text, desc in test_cases:
        print(f"\n测试: {desc}")
        print(f"输入: {text[:50]}{'...' if len(text) > 50 else ''}")
        try:
            masked, detected = protector.mask_input(text)
            print(f"✅ 成功处理")
            print(f"   检测到SMILES: {len(detected)} 个")
        except Exception as e:
            print(f"❌ 失败: {e}")
    
    print("\n" + "=" * 60)


def test_performance():
    """测试5：性能测试"""
    print("\n测试5：性能测试")
    print("=" * 60)
    
    import time
    
    protector = SMILESProtector(debug=False)
    
    test_cases = [
        ("你好" * 100, "纯中文 * 100"),
        ("CCO" * 50, "SMILES * 50"),
        ("查询CCO " * 20, "混合 * 20"),
    ]
    
    for text, desc in test_cases:
        print(f"\n测试: {desc}")
        start = time.time()
        try:
            masked, detected = protector.mask_input(text)
            elapsed = (time.time() - start) * 1000
            print(f"✅ 成功")
            print(f"   耗时: {elapsed:.2f}ms")
            print(f"   检测到: {len(detected)} 个SMILES")
        except Exception as e:
            print(f"❌ 失败: {e}")
    
    print("\n" + "=" * 60)


def main():
    """运行所有测试"""
    print("\n")
    print("🧪 SMILES保护器修复验证测试")
    print("=" * 60)
    print("测试目标：验证中文输入不再导致死循环")
    print("=" * 60)
    print("\n")
    
    try:
        test_chinese_input()
        test_english_smiles()
        test_mixed_input()
        test_edge_cases()
        test_performance()
        
        print("\n" + "=" * 60)
        print("🎉 所有测试完成！")
        print("=" * 60)
        print("\n✅ 如果所有测试都显示'成功处理'，说明修复有效")
        print("❌ 如果出现'失败'或程序卡死，说明还有问题\n")
        
    except KeyboardInterrupt:
        print("\n\n⚠️  测试被中断（Ctrl+C）")
        print("如果在纯中文测试中被中断，说明死循环问题仍然存在\n")
    except Exception as e:
        print(f"\n\n❌ 测试过程中出现异常: {e}\n")


if __name__ == "__main__":
    main()
