# -*- coding: utf-8 -*-
"""数据库迁移脚本 - 添加canonical_smiles字段

功能：
1. 为quotation_records表添加canonical_smiles字段
2. 为现有记录计算并填充canonical_smiles
3. 创建索引以加速检索

使用方法：
    python migration_canonical.py
"""
import sqlite3
import os


def migrate_database(db_path: str = "text_data.db"):
    """执行数据库迁移
    
    Args:
        db_path: 数据库文件路径
    """
    if not os.path.exists(db_path):
        print(f"❌ 数据库文件不存在: {db_path}")
        return
    
    print(f"🔄 开始迁移数据库: {db_path}")
    print()
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    try:
        # 步骤1：检查canonical_smiles字段是否已存在
        cursor.execute("PRAGMA table_info(quotation_records)")
        columns = [row[1] for row in cursor.fetchall()]
        
        if "canonical_smiles" in columns:
            print("ℹ️  canonical_smiles字段已存在，跳过添加字段步骤")
        else:
            print("📝 步骤1：添加canonical_smiles字段...")
            cursor.execute("""
                ALTER TABLE quotation_records 
                ADD COLUMN canonical_smiles TEXT
            """)
            conn.commit()
            print("✅ canonical_smiles字段添加成功")
        
        print()
        
        # 步骤2：为现有记录计算canonical_smiles
        print("📝 步骤2：计算并填充canonical_smiles...")
        
        cursor.execute("SELECT id, smiles FROM quotation_records WHERE smiles IS NOT NULL")
        records = cursor.fetchall()
        
        if not records:
            print("ℹ️  数据库中暂无记录，跳过填充步骤")
        else:
            print(f"   找到 {len(records)} 条记录需要处理")
            
            # 导入SMILES标准化工具
            try:
                from smiles_utils import canonicalize_smiles
                
                success_count = 0
                fail_count = 0
                
                for record_id, smiles in records:
                    # 检查是否已有canonical_smiles
                    cursor.execute(
                        "SELECT canonical_smiles FROM quotation_records WHERE id = ?",
                        (record_id,)
                    )
                    existing = cursor.fetchone()[0]
                    
                    if existing:
                        # 已有canonical_smiles，跳过
                        success_count += 1
                        continue
                    
                    # 计算canonical_smiles
                    success, canonical, error = canonicalize_smiles(smiles)
                    
                    if success and canonical:
                        cursor.execute(
                            "UPDATE quotation_records SET canonical_smiles = ? WHERE id = ?",
                            (canonical, record_id)
                        )
                        success_count += 1
                        print(f"   ✓ ID={record_id}: {smiles[:30]}... → {canonical[:30]}...")
                    else:
                        fail_count += 1
                        print(f"   ✗ ID={record_id}: {smiles[:30]}... - 标准化失败: {error}")
                
                conn.commit()
                
                print()
                print(f"✅ 处理完成：成功 {success_count} 条，失败 {fail_count} 条")
                
            except ImportError as e:
                print(f"❌ 无法导入smiles_utils: {e}")
                print("   请确保已安装RDKit: pip install rdkit")
                conn.close()
                return
        
        print()
        
        # 步骤3：创建索引
        print("📝 步骤3：创建索引以加速检索...")
        
        # 检查索引是否已存在
        cursor.execute("""
            SELECT name FROM sqlite_master 
            WHERE type='index' AND name='idx_canonical_smiles'
        """)
        
        if cursor.fetchone():
            print("ℹ️  idx_canonical_smiles索引已存在，跳过创建")
        else:
            cursor.execute("""
                CREATE INDEX idx_canonical_smiles 
                ON quotation_records(canonical_smiles)
            """)
            conn.commit()
            print("✅ idx_canonical_smiles索引创建成功")
        
        print()
        print("=" * 60)
        print("🎉 数据库迁移完成！")
        print("=" * 60)
        print()
        print("📊 迁移摘要：")
        print("  ✅ canonical_smiles字段已添加")
        print("  ✅ 现有记录已填充canonical_smiles")
        print("  ✅ 索引已创建，检索性能已优化")
        print()
        print("💡 下一步：")
        print("  - 重启应用以使用新的数据结构")
        print("  - 新插入的记录会自动计算canonical_smiles")
        print("  - SMILES检索现在会使用canonical_smiles进行精确匹配")
        print()
        
    except Exception as e:
        print(f"❌ 迁移失败: {e}")
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    print()
    print("=" * 60)
    print("🔧 数据库迁移工具 - 添加canonical_smiles字段")
    print("=" * 60)
    print()
    
    # 执行迁移
    migrate_database()
    
    print("✨ 迁移脚本执行完毕")
    print()
