# 自然语言数据库操作系统 - 优化版

## 📋 功能特性

### 1. **Dict传参通用接口**
- 所有工具函数使用字典传参，支持动态字段扩展
- 字段增减无需修改函数签名
- 自动处理字段别名和默认值

### 2. **Schema Registry（元数据驱动）**
- 集中管理表结构定义
- 支持字段别名映射（如"内容"→"content"）
- 自动填充默认值
- 字段验证规则

### 3. **Excel批量导入**
- 支持从Excel文件批量插入数据
- Excel第一行为字段名（支持别名）
- 自动处理数据验证和错误报告

### 4. **LLM两阶段调用优化**
- 动态生成System Prompt，根据表结构自动调整
- 支持复杂查询条件（模糊匹配、比较操作符）
- 智能字段匹配和验证

## 🚀 快速开始

### 安装依赖

```bash
pip install agentscope python-dotenv pandas openpyxl
```

### 运行系统

```bash
python database_agent.py
```

## 📖 使用示例

### 插入操作

```
用户: "帮我插入以下信息：今天天气真好"
→ insert_record(table="text_records", data={"content": "今天天气真好"})

用户: "插入一条购物记录：牛奶10元"
→ insert_record(table="text_records", data={"content": "牛奶10元", "category": "购物"})

用户: "插入内容：今天买了鸡蛋，分类是购物"
→ insert_record(table="text_records", data={"内容": "今天买了鸡蛋", "分类": "购物"})
```

**特点：**
- 支持字段别名（"内容"等同于"content"）
- 自动填充默认值（category默认为"general"）
- 自动跳过自增字段（id）和自动字段（created_at, updated_at）

### 查询操作

```
用户: "查询ID为5的记录"
→ query_records(table="text_records", conditions={"id": 5})

用户: "找一下关于鸡蛋的记录"
→ query_records(table="text_records", conditions={"content__like": "鸡蛋"})

用户: "显示购物分类的记录"
→ query_records(table="text_records", conditions={"category": "购物"})

用户: "显示所有记录"
→ query_records(table="text_records")
```

**支持的查询操作符：**
- `__like`: 模糊匹配（如 `{"content__like": "鸡蛋"}`）
- `__lt`: 小于（如 `{"price__lt": 10}`）
- `__gt`: 大于
- `__lte`: 小于等于
- `__gte`: 大于等于
- `__eq` 或不带操作符: 精确匹配（默认）

### 更新操作

```
用户: "把ID为5的记录改成'今天下雨了'"
→ update_record(table="text_records", record_id=5, updates={"content": "今天下雨了"})

用户: "把ID为3的分类改成日记"
→ update_record(table="text_records", record_id=3, updates={"category": "日记"})
```

### 删除操作（两阶段确认）

```
用户: "删除ID为3的记录"
阶段1: delete_records(table="text_records", conditions={"id": 3}, confirm=False) → 预览
用户确认后
阶段2: delete_records(table="text_records", conditions={"id": 3}, confirm=True) → 删除
```

### Excel批量导入

#### 1. 准备Excel文件

Excel文件格式要求：
- **第一行必须是字段名**（支持字段别名）
- 后续行为数据
- 字段名不区分大小写

示例Excel文件（`example_data.xlsx`）：

| content | category |
|---------|----------|
| 今天天气真好 | 日记 |
| 买了2斤鸡蛋 | 购物 |
| 完成项目报告 | 工作 |

或者使用字段别名：

| 内容 | 分类 |
|------|------|
| 今天天气真好 | 日记 |
| 买了2斤鸡蛋 | 购物 |

#### 2. 执行导入

```
用户: "从example_data.xlsx文件批量插入数据到text_records表"
→ insert_from_excel(table="text_records", file_path="example_data.xlsx")
```

**功能特点：**
- 自动解析字段别名
- 自动填充默认值
- 数据验证和错误报告
- 返回成功和失败的条数

#### 3. 创建示例Excel文件

运行以下脚本创建示例文件：

```python
# create_example_excel.py
import pandas as pd

data = [
    {"content": "今天天气真好", "category": "日记"},
    {"content": "买了2斤鸡蛋", "category": "购物"},
    {"content": "完成项目报告", "category": "工作"},
]

df = pd.DataFrame(data)
df.to_excel("example_data.xlsx", index=False)
print("示例Excel文件已创建")
```

## 🏗️ 架构设计

### Schema Registry

表结构定义在 `schema_registry.py` 中：

```python
TABLE_SCHEMAS = {
    "text_records": {
        "table_name": "text_records",
        "description": "文本记录表",
        "fields": {
            "content": {
                "type": "TEXT",
                "required": True,
                "description": "文本内容",
                "aliases": ["内容", "文本", "记录内容"],  # 字段别名
                "validation": {"not_empty": True}
            },
            "category": {
                "type": "TEXT",
                "default": "general",  # 默认值
                "description": "分类标签",
                "aliases": ["分类", "类别", "类型"]
            }
        }
    }
}
```

### 扩展新表

1. 在 `schema_registry.py` 的 `TABLE_SCHEMAS` 中添加新表定义
2. 系统会自动识别并生成对应的Prompt
3. 所有工具函数自动支持新表

### 扩展新字段

1. 在对应表的 `fields` 中添加字段定义
2. 更新数据库表结构（如需要）
3. 系统自动支持新字段的操作

## 🔧 技术实现

### 字段别名解析流程

```
用户输入: {"内容": "文本", "分类": "购物"}
    ↓
resolve_field_aliases()
    ↓
{"content": "文本", "category": "购物"}
    ↓
fill_defaults()  # 填充缺失字段的默认值
    ↓
{"content": "文本", "category": "购物"}  # category已有值，不填充
    ↓
validate_fields()  # 验证必填字段
    ↓
执行数据库操作
```

### Excel导入流程

```
读取Excel文件
    ↓
解析第一行字段名
    ↓
字段别名映射（"内容"→"content"）
    ↓
逐行处理：
    - 解析字段别名
    - 验证字段
    - 填充默认值
    - 执行插入
    ↓
返回成功/失败统计
```

## 📝 注意事项

1. **Excel文件路径**：支持相对路径和绝对路径
2. **字段名匹配**：不区分大小写，支持别名
3. **数据验证**：必填字段缺失会跳过该行并报告错误
4. **默认值**：Excel中缺失的字段会自动填充默认值
5. **错误处理**：导入失败会详细报告每行的错误原因

## 🎯 未来扩展

- [ ] 支持CSV文件导入
- [ ] 支持多表关联查询
- [ ] 支持事务处理
- [ ] 支持数据导出到Excel
- [ ] 支持更复杂的查询条件（OR、IN等）
