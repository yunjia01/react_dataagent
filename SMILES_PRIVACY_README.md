# SMILES数据保护方案文档

## 📋 方案概述

本系统实现了完整的SMILES数据保护机制，确保化学分子结构信息不被LLM直接访问，同时保持系统的完整功能。

### 核心目标

1. ✅ **输入保护**：用户输入的SMILES自动替换为Token，LLM看不到真实SMILES
2. ✅ **输出过滤**：所有返回结果移除SMILES字段，用户只看业务信息
3. ✅ **数据完整性**：数据库保存原始SMILES和标准化SMILES，用于精确检索
4. ✅ **透明处理**：业务逻辑层无需感知Token机制，自动处理

---

## 🏗️ 架构设计

### 数据流向

```
用户输入 "插入CCO,张三,10000"
    ↓
┌─────────────────────────────────────────────┐
│ 第1层：输入脱敏 (database_agent.py)        │
├─────────────────────────────────────────────┤
│ SMILESProtector.mask_input()               │
│ • 识别SMILES: CCO                          │
│ • 标准化: CCO → CCO (canonical)            │
│ • 生成Token: SMILES_a3c5b7d9               │
│ • 替换: "插入SMILES_a3c5b7d9,张三,10000"   │
└─────────────────────────────────────────────┘
    ↓ Token化输入
┌─────────────────────────────────────────────┐
│ 第2层：LLM处理 (ReActAgent)                │
├─────────────────────────────────────────────┤
│ • 看到: SMILES_a3c5b7d9                    │
│ • 理解意图: 插入操作                        │
│ • 调用工具: insert_record(...)             │
│   data = {"smiles": "SMILES_a3c5b7d9", ...}│
└─────────────────────────────────────────────┘
    ↓ 工具调用
┌─────────────────────────────────────────────┐
│ 第3层：Token还原 (protected_tools.py)      │
├─────────────────────────────────────────────┤
│ protector.unmask_for_tools()               │
│ • 识别Token: SMILES_a3c5b7d9               │
│ • 查找映射表                                │
│ • 还原为: {"original": "CCO",              │
│            "canonical": "CCO"}             │
└─────────────────────────────────────────────┘
    ↓ 真实SMILES (dict格式)
┌─────────────────────────────────────────────┐
│ 第4层：数据库操作 (Tool.py)                │
├─────────────────────────────────────────────┤
│ • 提取original: CCO                        │
│ • 提取canonical: CCO                       │
│ • 存储到数据库:                             │
│   smiles = "CCO" (原始)                    │
│   canonical_smiles = "CCO" (标准化)        │
│ • 过滤返回结果: 移除smiles和canonical字段  │
└─────────────────────────────────────────────┘
    ↓ 过滤后的结果
┌─────────────────────────────────────────────┐
│ 第5层：返回LLM和用户                        │
├─────────────────────────────────────────────┤
│ 返回内容:                                   │
│ "✅ 成功插入1条记录                         │
│  流水号: 1001                               │
│  applicant: 张三                            │
│  quotation_amount: 10000"                  │
│                                             │
│ ⚠️ 不包含smiles字段                         │
└─────────────────────────────────────────────┘
```

---

## 📁 文件结构

### 新增文件

| 文件名 | 作用 | 关键功能 |
|--------|------|---------|
| `smiles_protector.py` | SMILES保护器 | Token生成、映射管理、还原 |
| `protected_tools.py` | 工具保护层 | Token还原、调用Tool.py |
| `migration_canonical.py` | 数据库迁移脚本 | 添加canonical_smiles字段 |

### 修改文件

| 文件名 | 修改内容 |
|--------|---------|
| `schema_registry.py` | 1. smiles字段标记hidden<br>2. 添加canonical_smiles字段<br>3. System Prompt添加Token说明 |
| `Tool.py` | 1. 添加字段过滤函数<br>2. 支持dict格式SMILES<br>3. 使用canonical_smiles检索<br>4. 过滤所有返回结果 |
| `database_agent.py` | 1. 初始化SMILESProtector<br>2. 注册protected_tools<br>3. 输入脱敏处理 |

---

## 🔑 核心组件

### 1. SMILESProtector (smiles_protector.py)

#### 主要方法

```python
class SMILESProtector:
    def mask_input(user_input: str) -> Tuple[str, List[Dict]]:
        """输入脱敏：SMILES → Token"""
        
    def unmask_for_tools(tool_params: Dict) -> Dict:
        """Token还原：Token → {original, canonical}"""
        
    def mask_output(content: str) -> str:
        """输出脱敏（辅助，主要靠字段过滤）"""
```

#### 映射表

| 映射表 | 格式 | 用途 |
|--------|------|------|
| `token_to_data` | Token → {original, canonical} | Token还原（最重要） |
| `canonical_to_token` | Canonical → Token | 保证相同分子同一Token |
| `original_to_token` | Original → Token | 快速查找 |
| `_validation_cache` | SMILES → (success, canonical, error) | 标准化缓存 |

### 2. 字段过滤机制 (Tool.py)

```python
def _filter_hidden_fields(table: str, records: List[Dict]) -> List[Dict]:
    """根据schema的hidden标记过滤字段"""
    
def _build_display_text(record: Dict, table: str, exclude_fields: set) -> str:
    """构建显示文本，自动排除隐藏字段"""
```

### 3. Token格式

- **格式**：`SMILES_<8位MD5哈希>`
- **示例**：`SMILES_a3c5b7d9`
- **生成规则**：基于canonical SMILES的MD5哈希
- **唯一性**：相同分子的不同写法映射到同一Token

---

## 🗃️ 数据库结构

### quotation_records表

| 字段名 | 类型 | 说明 | Hidden |
|--------|------|------|--------|
| `id` | INTEGER | 流水号（主键） | ❌ |
| `smiles` | TEXT | 原始SMILES（用户输入） | ✅ |
| `canonical_smiles` | TEXT | 标准化SMILES（用于检索） | ✅ |
| `applicant` | TEXT | 申请人 | ❌ |
| `application_time` | TIMESTAMP | 申请时间 | ❌ |
| `quotation_amount` | REAL | 报价金额 | ❌ |
| `is_deal` | INTEGER | 是否成单 | ❌ |
| `created_at` | TIMESTAMP | 创建时间 | ❌ |
| `updated_at` | TIMESTAMP | 更新时间 | ❌ |

### 索引

```sql
CREATE INDEX idx_canonical_smiles ON quotation_records(canonical_smiles);
```

---

## 🚀 部署步骤

### 1. 安装依赖

```bash
# 确保已安装RDKit
pip install rdkit

# 或使用conda
conda install -c conda-forge rdkit
```

### 2. 运行数据库迁移

```bash
python migration_canonical.py
```

**输出示例**：
```
🔧 数据库迁移工具 - 添加canonical_smiles字段
🔄 开始迁移数据库: text_data.db

📝 步骤1：添加canonical_smiles字段...
✅ canonical_smiles字段添加成功

📝 步骤2：计算并填充canonical_smiles...
   找到 5 条记录需要处理
   ✓ ID=1: CCO → CCO
   ✓ ID=2: CCCO → CCCO
   ...
✅ 处理完成：成功 5 条，失败 0 条

📝 步骤3：创建索引以加速检索...
✅ idx_canonical_smiles索引创建成功

🎉 数据库迁移完成！
```

### 3. 启动系统

```bash
python database_agent.py
```

---

## 💡 使用示例

### 插入操作

**用户输入**：
```
插入报价：流水号1001，CCO，张三，2024-01-15 10:00:00，金额10000
```

**系统处理**：
1. 检测到SMILES: `CCO`
2. 生成Token: `SMILES_a3c5b7d9`
3. LLM看到: `插入报价：流水号1001，SMILES_a3c5b7d9，张三，...`
4. 工具还原: `CCO` → `{original: "CCO", canonical: "CCO"}`
5. 数据库存储: `smiles="CCO", canonical_smiles="CCO"`
6. 返回结果:
   ```
   ✅ 成功插入1条记录
   流水号: 1001
   applicant: 张三
   quotation_amount: 10000
   application_time: 2024-01-15 10:00:00
   ```
   ⚠️ **不包含smiles字段**

### 查询操作

**用户输入**：
```
查询CCO的报价
```

**系统处理**：
1. 检测到SMILES: `CCO`
2. 生成Token: `SMILES_a3c5b7d9`
3. LLM调用: `query_records(conditions={"smiles": "SMILES_a3c5b7d9"})`
4. Token还原: `{original: "CCO", canonical: "CCO"}`
5. 数据库查询: `WHERE canonical_smiles = "CCO"`
6. 返回结果:
   ```
   🔍 查询结果：
   [ID: 1001]
     applicant: 张三
     quotation_amount: 10000
     application_time: 2024-01-15 10:00:00
   ```
   ⚠️ **不包含smiles字段**

### 更新操作

**用户输入**：
```
把流水号1001改为成单
```

**预览阶段**：
```
⚠️ 更新预览（ID: 1001）

【当前内容】
  applicant: 张三
  quotation_amount: 10000
  is_deal: 0

【即将更新的字段】
  is_deal: 1
```
⚠️ **不显示smiles**

**执行阶段**（用户确认后）：
```
✅ 成功更新记录

【原始内容】
  ID: 1001
  applicant: 张三
  is_deal: 0

【更新后】
  ID: 1001
  applicant: 张三
  is_deal: 1
```
⚠️ **不显示smiles**

---

## 🔒 安全特性

### 1. 多层保护

| 层级 | 保护措施 | 效果 |
|------|---------|------|
| 输入层 | Token替换 | LLM看不到真实SMILES |
| 处理层 | 自动还原 | 业务逻辑正常运行 |
| 输出层 | 字段过滤 | 用户看不到SMILES |
| 数据层 | 双字段存储 | 保证检索准确性 |

### 2. 数据隔离

- **LLM视图**：只看到Token和业务字段
- **数据库视图**：保存完整SMILES信息
- **用户视图**：只看到业务字段

### 3. Token特性

- ✅ 不可逆：无法从Token反推SMILES
- ✅ 一致性：相同分子同一Token
- ✅ 唯一性：基于MD5哈希生成

---

## 🎯 性能优化

### 1. 索引优化

```sql
CREATE INDEX idx_canonical_smiles ON quotation_records(canonical_smiles);
```

### 2. 缓存机制

- 标准化结果缓存（`_validation_cache`）
- 减少RDKit重复调用

### 3. 精确检索优先

- 使用`canonical_smiles`进行字符串匹配
- 比分子指纹相似度快10-100倍

---

## ⚠️ 注意事项

### 1. RDKit依赖

```bash
# NumPy版本兼容性
# 如果遇到_ARRAY_API错误，降级NumPy
pip install "numpy<2"
```

### 2. 数据迁移

- 必须先运行`migration_canonical.py`
- 确保所有现有记录都有`canonical_smiles`

### 3. Token生命周期

- Token仅在单次对话中有效
- 重启系统后Token映射清空
- 不影响数据库中的真实SMILES

---

## 📊 对比总结

### 修改前 vs 修改后

| 方面 | 修改前 | 修改后 |
|------|--------|--------|
| **LLM输入** | 看到真实SMILES | 只看到Token |
| **LLM输出** | 返回SMILES字段 | 不返回SMILES |
| **用户看到** | 看到SMILES | 只看业务信息 |
| **数据库** | 只有smiles | smiles + canonical_smiles |
| **检索方式** | 直接比较 | 使用canonical精确匹配 |
| **安全性** | ⭐⭐⭐ | ⭐⭐⭐⭐⭐⭐ |

---

## 🐛 故障排查

### 问题1：迁移脚本报错

**错误**：`ModuleNotFoundError: No module named 'rdkit'`

**解决**：
```bash
pip install rdkit
# 或
conda install -c conda-forge rdkit
```

### 问题2：SMILES无法识别

**可能原因**：
- SMILES格式错误
- RDKit版本不兼容

**检查方法**：
```python
from smiles_utils import canonicalize_smiles
success, canonical, error = canonicalize_smiles("CCO")
print(success, canonical, error)
```

### 问题3：Token还原失败

**可能原因**：系统重启导致映射表清空

**解决**：Token映射是临时的，每次重启自动重建

---

## 📚 相关文档

- [RDKit官方文档](https://www.rdkit.org/docs/)
- [SMILES规范](https://en.wikipedia.org/wiki/Simplified_molecular-input_line-entry_system)
- [AgentScope文档](https://github.com/modelscope/agentscope)

---

## ✅ 验证清单

部署完成后，请验证：

- [ ] 运行`migration_canonical.py`成功
- [ ] 数据库中所有记录都有`canonical_smiles`
- [ ] 启动`database_agent.py`无报错
- [ ] 插入操作返回结果不包含smiles
- [ ] 查询操作返回结果不包含smiles
- [ ] 更新预览不显示smiles
- [ ] 删除预览不显示smiles
- [ ] SMILES检索功能正常

---

**文档版本**：v1.0  
**最后更新**：2026-01-16
