# CDXML文件查询功能使用指南

## 🎯 功能概述

新增的CDXML查询功能允许用户直接上传ChemDraw的CDXML文件来查询报价记录，系统会自动提取文件中的分子结构并进行查询。

---

## ✨ 核心特性

1. **自动提取SMILES** - 从CDXML文件中自动提取所有分子的SMILES结构
2. **支持多分子** - 支持单分子和多分子CDXML文件（如反应式、对比图等）
3. **自动标准化** - 使用RDKit自动标准化SMILES，确保查询准确性
4. **智能去重** - 同一分子在CDXML中出现多次只查询一次
5. **完全集成** - 复用现有的`query_records`查询逻辑，支持精确和相似度两种模式
6. **数据保护** - 自动脱敏SMILES数据，保护隐私

---

## 📦 安装依赖

### 方法1：使用pip（基础安装）

```bash
pip install -r requirements.txt
```

### 方法2：使用conda（推荐，化学库更稳定）

```bash
# 创建conda环境
conda create -n chem_db python=3.10
conda activate chem_db

# 安装化学库
conda install -c conda-forge rdkit openbabel

# 安装其他依赖
pip install agentscope openai python-dotenv pandas openpyxl
```

### 验证安装

```bash
# 验证RDKit
python -c "from rdkit import Chem; print('✅ RDKit 安装成功')"

# 验证Open Babel
python -c "from openbabel import openbabel; print('✅ Open Babel 安装成功')"

# 测试CDXML提取
python cdxml_utils.py test_molecule.cdxml
```

---

## 🚀 使用方法

### 1. 基础用法（精确查询）

**用户对话**：
```
用户："帮我查询这个cdxml文件中分子的报价"
用户：[上传 aspirin.cdxml 文件]
```

**Agent调用**：
```python
query_from_cdxml(cdxml_path="aspirin.cdxml")
```

**输出示例**：
```
📊 CDXML查询结果
===========================================================
文件: aspirin.cdxml
检测到: 1 个唯一分子
查询模式: 精确匹配

分子列表:
  [1] CC(=O)Oc1ccccc1C(=O)O (Aspirin)

===========================================================

找到 5 条报价记录：

[流水号001]
  requester: 研发部-张三
  applicant: 李四
  quotation_amount: 1500.0
  is_deal: 是
  ...
```

---

### 2. 反应式查询（批量查询）

**用户对话**：
```
用户："查询这个反应中所有物质的报价"
用户：[上传 reaction.cdxml - 包含: Benzene + Cl2 → Chlorobenzene + HCl]
```

**Agent调用**：
```python
query_from_cdxml(cdxml_path="reaction.cdxml")
```

**输出示例**：
```
📊 CDXML查询结果
===========================================================
文件: reaction.cdxml
检测到: 4 个唯一分子
查询模式: 精确匹配

分子列表:
  [1] c1ccccc1 (Benzene)
  [2] ClCl (Chlorine)
  [3] Clc1ccccc1 (Chlorobenzene)
  [4] Cl (HCl)

===========================================================

找到 6 条报价记录：

分子#1 (Benzene): 3条记录
分子#2 (Chlorine): 1条记录
分子#3 (Chlorobenzene): 2条记录
分子#4 (HCl): 未找到
...
```

---

### 3. 相似度查询

**用户对话**：
```
用户："查询与这个cdxml文件中分子相似的报价"
```

**Agent调用**：
```python
query_from_cdxml(cdxml_path="molecule.cdxml", mode="similarity")
```

---

### 4. 自定义结果数量

**Agent调用**：
```python
query_from_cdxml(cdxml_path="molecules.cdxml", limit=50)
```

---

## 📝 函数参数说明

### `query_from_cdxml(cdxml_path, table, mode, limit)`

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `cdxml_path` | str | 必需 | CDXML文件路径 |
| `table` | str | `"quotation_records"` | 数据表名 |
| `mode` | str | `"exact"` | 查询模式：`"exact"`(精确) 或 `"similarity"`(相似度) |
| `limit` | int | `100` | 每个分子返回的最大记录数 |

---

## ⚠️ 限制和注意事项

### 文件限制
- ✅ 支持的格式：CDXML（ChemDraw XML格式）
- ⚠️ 文件大小：最大10MB
- ⚠️ 分子数量：最多20个分子（防止过载）

### CDXML要求
- ✅ 必须是有效的ChemDraw CDXML格式
- ✅ 支持单分子和多分子文件
- ✅ 支持反应式（会提取所有反应物和生成物）
- ⚠️ 不支持R-基团和聚合物单元

### 查询行为
- 🔄 自动去重：同一分子在CDXML中出现多次只查询一次
- 🔍 标准化：所有SMILES自动标准化为Canonical SMILES
- 📊 批量查询：使用SQL `IN`子句优化性能

---

## 🛠️ 技术架构

### 数据流

```
用户上传CDXML
    ↓
cdxml_utils.extract_and_canonicalize()
    ├─ Open Babel提取原始SMILES
    ├─ RDKit标准化为Canonical SMILES
    └─ 自动去重
    ↓
Tool.query_from_cdxml()
    ├─ 验证文件和分子数量
    ├─ 构造查询条件
    └─ 调用 query_records() ← 完全复用现有逻辑
    ↓
protected_tools.query_from_cdxml()
    └─ SMILES脱敏保护
    ↓
返回结果（用户看完整，LLM看脱敏）
```

### 核心组件

1. **`cdxml_utils.py`** - CDXML解析和SMILES提取
   - `extract_smiles_from_cdxml()` - 提取原始SMILES
   - `extract_and_canonicalize()` - 提取+标准化+去重
   - `validate_cdxml_file()` - 文件验证

2. **`Tool.py`** - 查询逻辑
   - `query_from_cdxml()` - CDXML查询函数
   - 复用`query_records()` - 统一的查询逻辑

3. **`protected_tools.py`** - 数据保护
   - `query_from_cdxml()` - 保护层包装
   - 自动SMILES脱敏

4. **`database_agent.py`** - 工具注册
   - 注册`query_from_cdxml`到工具集

5. **`schema_registry.py`** - 文档和提示词
   - 工具文档和使用示例

---

## 🧪 测试

### 命令行测试

```bash
# 测试CDXML提取功能
python cdxml_utils.py test_molecule.cdxml

# 输出示例：
# ✅ 成功提取 1 个唯一分子:
# [1] CC(=O)Oc1ccccc1C(=O)O
#     名称: Aspirin
```

### Python测试

```python
from cdxml_utils import extract_and_canonicalize

# 测试提取
molecules, error = extract_and_canonicalize("test.cdxml")
if error:
    print(f"错误: {error}")
else:
    for canonical, name in molecules:
        print(f"{name}: {canonical}")
```

---

## 🐛 故障排查

### 问题1：Open Babel安装失败

**症状**：`ImportError: No module named 'openbabel'`

**解决方案**：
```bash
# Windows用户（推荐conda）
conda install -c conda-forge openbabel

# 或使用预编译包
pip install openbabel-wheel

# 如果仍然失败，安装Visual C++运行库
# https://aka.ms/vs/17/release/vc_redist.x64.exe
```

---

### 问题2：CDXML格式不支持

**症状**：`Open Babel不支持CDXML格式（版本太旧？）`

**解决方案**：
```bash
# 检查Open Babel版本
python -c "from openbabel import openbabel; print(openbabel.OBReleaseVersion())"

# 需要版本 >= 3.1.0
# 升级Open Babel
conda update openbabel
```

---

### 问题3：CDXML解析成功但未提取到分子

**可能原因**：
- CDXML文件只包含图形注释，没有化学结构
- 文件包含R-基团或聚合物单元（不支持）
- 文件损坏或格式不正确

**检查方法**：
```bash
# 在ChemDraw中打开文件，确认是否包含有效的化学结构
# 尝试另存为新的CDXML文件
```

---

### 问题4：查询未找到记录

**可能原因**：
- CDXML中的分子结构在数据库中不存在
- SMILES标准化后的结构与数据库不匹配

**解决方案**：
```python
# 1. 先查看提取的SMILES
from cdxml_utils import extract_and_canonicalize
molecules, _ = extract_and_canonicalize("test.cdxml")
for canonical, name in molecules:
    print(f"Canonical SMILES: {canonical}")

# 2. 手动查询该SMILES
from Tool import query_records
query_records(
    table="quotation_records",
    conditions={"smiles": canonical}
)

# 3. 尝试相似度查询
query_from_cdxml("test.cdxml", mode="similarity")
```

---

## 📚 相关文档

- [RDKit文档](https://www.rdkit.org/docs/)
- [Open Babel文档](https://openbabel.org/docs/dev/)
- [ChemDraw CDXML格式说明](https://www.perkinelmer.com/category/chemdraw)

---

## 🔄 版本历史

### v1.0.0 (2026-01-23)
- ✅ 初始版本
- ✅ 支持CDXML文件解析
- ✅ 支持单分子和多分子查询
- ✅ 完全复用现有查询逻辑
- ✅ 自动SMILES脱敏保护

---

## 📧 支持

如有问题，请查看：
- 日志文件：`database_operations.log`
- 本文档的故障排查部分
- 提交Issue到项目仓库

**最后更新**：2026-01-23
