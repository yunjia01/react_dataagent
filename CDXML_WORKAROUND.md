# CDXML格式支持说明

## ✅ 最新更新

**系统现已支持直接解析 CDXML 文件！**

当 Open Babel 不支持 CDXML 格式时，系统会**自动使用 XML 解析器**提取分子信息：

1. ✅ **从 XML 属性提取预存储的 SMILES**
2. ✅ **从原子/键信息构建分子结构**
3. ✅ **从文本标签中识别 SMILES**

**大多数情况下，你可以直接上传 .cdxml 文件，系统会自动处理！**

---

## 🔍 技术说明

当前使用的 `openbabel-wheel 3.1.1.22` 版本**不支持 .cdxml 格式**（ChemDraw XML格式）。

但系统已实现**智能后备方案**：当 Open Babel 失败时，自动切换到 XML 直接解析。

---

## ✅ 已安装的依赖

```bash
✅ Python 3.11.3
✅ RDKit 2025.9.3
✅ Open Babel 3.1.1.22 (openbabel-wheel)
```

---

## 📁 支持的文件格式

系统现在支持以下格式：

| 格式 | 扩展名 | 状态 | 推荐度 |
|------|--------|------|--------|
| MDL Molfile | `.mol` | ✅ 完全支持 | ⭐⭐⭐⭐⭐ |
| Structure Data File | `.sdf` | ✅ 完全支持 | ⭐⭐⭐⭐⭐ |
| ChemDraw Binary | `.cdx` | ✅ 支持 | ⭐⭐⭐ |
| ChemDraw XML | `.cdxml` | ❌ 不支持 | - |

---

## 🚀 自动CDXML解析

### 工作原理

系统现在采用**双层解析策略**：

```
CDXML文件
    ↓
尝试Open Babel解析
    ↓
  失败？
    ↓  是
自动切换到XML解析器
    ↓
┌───────────────────────────┐
│  方法1: XML属性提取         │
│  - 查找SMILES属性          │
│  - 查找CanonicalSMILES     │
│  - 查找IsomericSMILES      │
└────────────┬──────────────┘
             ↓ 失败？
┌───────────────────────────┐
│  方法2: 原子/键构建         │
│  - 解析<n>节点（原子）      │
│  - 解析<b>节点（键）        │
│  - 用RDKit构建分子         │
│  - 生成SMILES             │
└────────────┬──────────────┘
             ↓ 失败？
┌───────────────────────────┐
│  方法3: 文本标签识别        │
│  - 查找<t>/<s>文本节点     │
│  - 验证是否为有效SMILES    │
└────────────┬──────────────┘
             ↓
    成功提取SMILES ✅
```

### 支持的CDXML类型

| CDXML来源 | 解析方法 | 成功率 |
|----------|---------|--------|
| PubChem导出 | XML属性提取 | ⭐⭐⭐⭐⭐ |
| ChemDraw绘制（带SMILES） | XML属性/文本 | ⭐⭐⭐⭐ |
| ChemDraw绘制（纯结构） | 原子/键构建 | ⭐⭐⭐ |
| 第三方工具导出 | 多方法尝试 | ⭐⭐⭐ |

---

## 💡 替代解决方案（如果自动解析失败）

### 方案1：转换为 .mol 或 .sdf 格式（推荐）

**在 ChemDraw 中操作：**

1. 打开你的 .cdxml 文件
2. 点击菜单：`File` → `Save As...`
3. 在"保存类型"下拉菜单中选择：
   - **MDL Molfile (*.mol)** - 适合单分子
   - **MDL SD File (*.sdf)** - 适合多分子/反应式
4. 保存文件
5. 将新文件路径发给系统查询

**示例：**
```
用户："查询 C:\Users\xxx\Desktop\aspirin.mol 的报价"
系统：会自动提取SMILES并查询
```

---

### 方案2：直接复制 SMILES（最简单）

**在 ChemDraw 中操作：**

1. 选中分子结构
2. 点击菜单：`Edit` → `Copy As` → `SMILES`
3. 直接把SMILES粘贴给系统

**示例：**
```
用户："查询 CC(=O)Oc1ccccc1C(=O)O 的报价"
系统：直接使用SMILES查询
```

**支持批量：**
```
用户："查询以下分子：CCO, CCCO, C1CCCCC1"
系统：自动批量查询（最多20个）
```

---

### 方案3：使用 .cdx 二进制格式

**在 ChemDraw 中操作：**

1. 打开你的 .cdxml 文件
2. 点击菜单：`File` → `Save As...`
3. 选择：**CDX Document (*.cdx)**
4. 保存文件
5. 将 .cdx 文件路径发给系统

---

## 🎯 推荐工作流程（已更新）

```
┌──────────────────────────────┐
│  用户有化学结构需要查询       │
└──────────┬───────────────────┘
           │
    ┌──────┴──────┐
    │             │
 有文件？      只有结构
    │             │
    │      在ChemDraw中复制为SMILES
    │             │
    │      直接发送SMILES查询 ✅
    │
文件格式是？
    │
┌───┴────┬────────┬────────┬─────────┐
│        │        │        │         │
.mol   .sdf    .cdx    .cdxml      其他
│        │        │        │         │
直接查询  直接查询  直接查询  直接查询   转换格式
✅       ✅       ✅       ✅(自动)   ⚠️
                                 │
                          系统自动尝试：
                          1. XML属性提取
                          2. 原子/键构建
                          3. 文本标签识别
```

**🎉 现在可以直接使用 .cdxml 文件！**

---

## 🧪 测试验证

验证系统是否正常工作：

```bash
# 测试 RDKit
python -c "from rdkit import Chem; print('RDKit OK:', Chem.MolFromSmiles('CCO'))"

# 测试 Open Babel
python -c "from openbabel import openbabel; print('Open Babel OK')"

# 测试支持的格式
python -c "from openbabel import openbabel; conv = openbabel.OBConversion(); print('MOL支持:', conv.SetInAndOutFormats('mol', 'smi'))"
```

---

## 📝 示例对话

### 🆕 使用 .cdxml 文件（推荐，现已支持）

```
用户："查询 C:\Users\xxx\Desktop\aspirin.cdxml 的报价"
系统：
  [自动处理]
  → Open Babel不支持，切换到XML解析
  → 成功从XML属性提取SMILES
  
  📊 化学结构查询结果
  文件: aspirin.cdxml
  检测到: 1 个唯一分子
  
  [记录 1] (相似度: 1.000 (精确匹配))
    流水号: 202601230001
    申请人: 张三
    报价金额: 5000
    ...
```

### 使用 .mol 文件

```
用户："查询 D:\molecules\aspirin.mol 的报价"
系统：
  📊 化学结构查询结果
  文件: aspirin.mol
  检测到: 1 个唯一分子
  
  [记录 1] (相似度: 1.000 (精确匹配))
    流水号: 202601230001
    申请人: 张三
    报价金额: 5000
    ...
```

### 使用 SMILES 直接查询

```
用户："查询 CCO 的报价"
系统：
  🔍 查询结果：
  [记录 1] (相似度: 1.000 (精确匹配))
    流水号: 202601230002
    申请人: 李四
    报价金额: 3000
    ...
```

### 批量查询

```
用户："查询这些分子：CCO, CCCO, C1CCCCC1"
系统：
  🔍 查询结果（共3个分子）：
  
  【分子 1/3】CCO
    [记录 1] (相似度: 1.000 (精确匹配))
    ...
  
  【分子 2/3】CCCO
    [记录 1] (相似度: 0.950 (高度相似))
    ...
```

---

## ⚠️ 注意事项

1. **CDXML自动解析**：系统会自动尝试多种方法解析CDXML
2. **文件路径**：支持绝对路径和相对路径
3. **分子数量限制**：单次查询最多20个分子
4. **相似度阈值**：默认0.8，返回前5条
5. **格式验证**：系统会自动验证文件格式和内容
6. **后备方案**：如果CDXML解析失败，系统会提示使用.mol/.sdf格式

---

## 🔄 未来可能的升级

如果将来需要完整的 .cdxml 支持，可以考虑：

1. **使用 Conda 环境**：
   ```bash
   conda create -n chem_env python=3.11
   conda activate chem_env
   conda install -c conda-forge openbabel rdkit
   ```

2. **使用 Docker 容器**：打包完整的化学信息学环境

3. **使用在线转换服务**：通过API转换格式

---

## 📞 需要帮助？

如果遇到问题，请提供：
- 文件格式（.mol / .sdf / .cdx / .cdxml）
- 错误信息
- Python环境信息（`python --version`, `pip list`）

系统会根据具体情况给出解决方案！
