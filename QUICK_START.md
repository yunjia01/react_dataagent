# 快速入门指南

## 🚀 5分钟部署SMILES脱敏系统

### 步骤1：安装依赖

```bash
# 方法1：使用pip（推荐）
pip install -r requirements.txt

# 方法2：如果pip安装rdkit失败，使用conda
conda install -c conda-forge rdkit
pip install agentscope pandas openpyxl python-dotenv
```

**遇到NumPy兼容问题？**
```bash
pip install "numpy<2.0.0"
```

---

### 步骤2：数据库迁移

```bash
python migration_canonical.py
```

**预期输出**：
```
🔧 数据库迁移工具 - 添加canonical_smiles字段
✅ canonical_smiles字段添加成功
✅ 处理完成：成功 X 条
✅ idx_canonical_smiles索引创建成功
🎉 数据库迁移完成！
```

---

### 步骤3：启动系统

```bash
python database_agent.py
```

**预期输出**：
```
📡 已连接到 AgentScope Studio
🛡️  SMILES数据保护已启用
   ├─ 输入脱敏：SMILES → Token
   └─ 输出过滤：移除SMILES字段

🧪 化学分子报价管理系统 - 智能对话助手
```

---

### 步骤4：测试脱敏功能

#### 测试1：插入操作

**输入**：
```
插入报价：流水号1001，CCO，张三，2024-01-15 10:00:00，金额10000
```

**观察点**：
- ✅ 系统显示："已保护 1 个SMILES数据"
- ✅ 返回结果不包含smiles字段

**预期返回**：
```
✅ 成功插入1条记录
流水号: 1001
applicant: 张三
quotation_amount: 10000
application_time: 2024-01-15 10:00:00
```

#### 测试2：查询操作

**输入**：
```
查询CCO的报价
```

**观察点**：
- ✅ 系统显示："已保护 1 个SMILES数据"
- ✅ 返回结果不包含smiles字段

**预期返回**：
```
🔍 查询结果：
[ID: 1001]
  applicant: 张三
  quotation_amount: 10000
  application_time: 2024-01-15 10:00:00
```

#### 测试3：更新操作

**输入**：
```
把流水号1001改为成单
```

**预期返回（预览阶段）**：
```
⚠️ 更新预览（ID: 1001）

【当前内容】
  applicant: 张三
  is_deal: 0

【即将更新的字段】
  is_deal: 1
```
⚠️ 注意：不显示smiles字段

**输入（确认）**：
```
确认
```

**预期返回（执行阶段）**：
```
✅ 成功更新记录

【原始内容】
  applicant: 张三
  is_deal: 0

【更新后】
  applicant: 张三
  is_deal: 1
```

---

## ✅ 验证清单

部署完成后，请逐项验证：

### 基础功能
- [ ] `migration_canonical.py` 运行成功
- [ ] `database_agent.py` 启动无报错
- [ ] 看到"SMILES数据保护已启用"提示

### 脱敏功能
- [ ] 插入SMILES时显示"已保护 X 个SMILES数据"
- [ ] 插入返回结果不包含smiles字段
- [ ] 查询SMILES时显示"已保护 X 个SMILES数据"
- [ ] 查询返回结果不包含smiles字段
- [ ] 更新预览不显示smiles字段
- [ ] 删除预览不显示smiles字段

### 数据库
- [ ] 数据库表中有`canonical_smiles`字段
- [ ] 插入的记录包含`smiles`和`canonical_smiles`两个字段
- [ ] 使用不同写法的SMILES（如CCO和CCO）能正确匹配

---

## 🐛 常见问题

### Q1: 提示"ModuleNotFoundError: No module named 'rdkit'"

**A**: 使用conda安装RDKit：
```bash
conda install -c conda-forge rdkit
```

### Q2: 提示"_ARRAY_API"或NumPy相关错误

**A**: 降级NumPy版本：
```bash
pip install "numpy<2.0.0"
```

### Q3: SMILES无法识别

**A**: 检查SMILES格式：
```python
from smiles_utils import canonicalize_smiles
success, canonical, error = canonicalize_smiles("CCO")
print(f"成功: {success}, 标准化: {canonical}, 错误: {error}")
```

### Q4: 数据库迁移失败

**A**: 检查数据库文件是否存在：
```bash
# 如果text_data.db不存在，先运行一次系统自动创建
python database_agent.py
# 然后退出，再运行迁移
python migration_canonical.py
```

---

## 📚 更多文档

- **完整方案文档**: [SMILES_PRIVACY_README.md](SMILES_PRIVACY_README.md)
- **代码注释**: 查看各个文件中的详细注释
- **系统提示词**: [schema_registry.py](schema_registry.py) 中的`generate_system_prompt()`

---

## 💡 提示

### 开启调试模式

修改 `database_agent.py` 第60行：
```python
protector = SMILESProtector(debug=True)  # 改为True
```

调试模式会显示：
- 每个检测到的SMILES
- Token生成过程
- 映射表更新

### 查看保护器统计

在Python REPL中：
```python
from smiles_protector import SMILESProtector
protector = SMILESProtector()
# ... 运行一些操作 ...
print(protector.get_stats())
# 输出：{'total_tokens': 5, 'unique_canonical': 5, ...}
```

---

## 🎯 下一步

1. ✅ 完成验证清单
2. 📖 阅读 [SMILES_PRIVACY_README.md](SMILES_PRIVACY_README.md) 了解架构
3. 🧪 测试更多场景（批量导入、相似度检索等）
4. 🚀 部署到生产环境

---

**祝你使用愉快！**  
有问题请查看详细文档或提issue。
