# -*- coding: utf-8 -*-
"""数据库操作工具 - Dict传参通用版

优化说明：
1. 使用Dict传参，支持动态字段扩展
2. 集成Schema Registry，支持字段别名和默认值
3. 支持Excel批量导入
4. 通用查询条件，支持操作符
"""
import sqlite3
import os
from typing import Optional, Dict, Any, List
from agentscope.tool import ToolResponse
from agentscope.message import TextBlock

# 导入Schema Registry
from schema_registry import (
    get_schema,
    resolve_field_aliases,
    fill_defaults,
    validate_fields,
    get_schema_for_prompt,
    build_alias_map,
    get_all_tables
)

try:
    import pandas as pd
    PANDAS_AVAILABLE = True
except ImportError:
    PANDAS_AVAILABLE = False


# ==================== 数据库连接管理 ====================

class DatabaseManager:
    """数据库连接管理器"""
    
    def __init__(self, db_path: str = "text_data.db"):
        self.db_path = db_path
        self._init_database()
    
    def _init_database(self):
        """初始化数据库表结构"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS text_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                content TEXT NOT NULL,
                category TEXT DEFAULT 'general',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()
        conn.close()
    
    def get_connection(self):
        """获取数据库连接"""
        return sqlite3.connect(self.db_path)


# 全局数据库管理器实例
_db_manager = DatabaseManager()


# ==================== 辅助函数 ====================

def _error_response(message: str) -> ToolResponse:
    """生成错误响应"""
    return ToolResponse(
        content=[TextBlock(type="text", text=f"❌ 错误：{message}")]
    )


def _success_response(message: str) -> ToolResponse:
    """生成成功响应"""
    return ToolResponse(
        content=[TextBlock(type="text", text=message)]
    )


def _parse_condition_field(field: str) -> tuple[str, str]:
    """解析条件字段，支持操作符后缀
    
    Args:
        field: 字段名，可能包含操作符，如 "price__lt", "content__like"
        
    Returns:
        tuple[str, str]: (实际字段名, 操作符)
    """
    if "__" in field:
        parts = field.rsplit("__", 1)
        return parts[0], parts[1]
    return field, "eq"


def _build_where_clause(conditions: Dict[str, Any], table_name: str) -> tuple[str, List[Any]]:
    """构建WHERE子句
    
    Args:
        conditions: 查询条件字典
        table_name: 表名
        
    Returns:
        tuple[str, List[Any]]: (WHERE子句, 参数列表)
    """
    if not conditions:
        return "", []
    
    # 解析字段别名
    alias_map = build_alias_map(table_name)
    resolved_conditions = {}
    for key, value in conditions.items():
        actual_field = alias_map.get(key.lower(), key)
        resolved_conditions[actual_field] = value
    
    where_parts = []
    params = []
    
    for field, value in resolved_conditions.items():
        actual_field, operator = _parse_condition_field(field)
        
        if operator == "like":
            where_parts.append(f"{actual_field} LIKE ?")
            params.append(f"%{value}%")
        elif operator == "lt":
            where_parts.append(f"{actual_field} < ?")
            params.append(value)
        elif operator == "gt":
            where_parts.append(f"{actual_field} > ?")
            params.append(value)
        elif operator == "lte":
            where_parts.append(f"{actual_field} <= ?")
            params.append(value)
        elif operator == "gte":
            where_parts.append(f"{actual_field} >= ?")
            params.append(value)
        elif operator == "eq" or operator == field:
            where_parts.append(f"{actual_field} = ?")
            params.append(value)
        else:
            # 默认精确匹配
            where_parts.append(f"{actual_field} = ?")
            params.append(value)
    
    where_clause = " WHERE " + " AND ".join(where_parts) if where_parts else ""
    return where_clause, params


# ==================== 数据库操作工具函数 ====================

def insert_record(table: str, data: Dict[str, Any]) -> ToolResponse:
    """插入一条记录到数据库（通用版本）
    
    ⚠️⚠️⚠️ 此函数需要两个必填参数：table 和 data，缺一不可！⚠️⚠️⚠️
    
    Args:
        table (str): 表名（必填），如 "text_records"
        data (dict): 字段-值字典（必填），如 {"content": "文本内容", "category": "分类"}
                    支持字段别名，如 {"内容": "文本", "分类": "购物"}
        
    Returns:
        ToolResponse: 操作结果，包含插入的记录ID和内容
        
    正确示例：
        insert_record(table="text_records", data={"content": "今天天气真好"})
        insert_record(table="text_records", data={"内容": "今天天气真好", "分类": "日记"})
    
    错误示例（会导致错误）：
        insert_record(table="text_records")  # ❌ 缺少data参数
        insert_record(data={"content": "文本"})  # ❌ 缺少table参数
    """
    try:
        # 0. 参数验证
        if not table:
            return _error_response(
                "❌ 错误：缺少 table 参数！\n"
                "insert_record 函数需要两个必填参数：table 和 data\n"
                "正确调用方式: insert_record(table=\"text_records\", data={\"content\": \"文本内容\"})\n"
                "示例: insert_record(table=\"text_records\", data={\"content\": \"今天天气真好\"})"
            )
        
        if not data or not isinstance(data, dict):
            return _error_response(
                f"❌ 错误：缺少或格式错误的 data 参数！\n"
                f"insert_record 函数需要两个必填参数：table 和 data\n"
                f"data 必须是字典类型，包含要插入的字段和值\n"
                f"正确调用方式: insert_record(table=\"{table}\", data={{\"content\": \"文本内容\"}})\n"
                f"示例: insert_record(table=\"{table}\", data={{\"content\": \"用户输入的内容\"}})"
            )
        
        # 1. 验证表是否存在
        schema = get_schema(table)
        if not schema:
            return _error_response(f"表 {table} 不存在。可用表: {', '.join(get_all_tables())}")
        
        # 2. 解析字段别名
        resolved_data = resolve_field_aliases(table, data)
        
        # 3. 验证字段
        is_valid, error_msg = validate_fields(table, resolved_data)
        if not is_valid:
            return _error_response(error_msg)
        
        # 4. 填充默认值
        complete_data = fill_defaults(table, resolved_data)
        
        # 5. 过滤掉自增和自动字段
        fields_to_insert = []
        values_to_insert = []
        for field_name, field_info in schema["fields"].items():
            if field_info.get("auto_increment") or field_info.get("auto"):
                continue
            if field_name in complete_data:
                fields_to_insert.append(field_name)
                values_to_insert.append(complete_data[field_name])
        
        if not fields_to_insert:
            return _error_response("没有可插入的字段")
        
        # 6. 执行插入
        conn = _db_manager.get_connection()
        cursor = conn.cursor()
        
        placeholders = ", ".join(["?"] * len(fields_to_insert))
        fields_str = ", ".join(fields_to_insert)
        
        cursor.execute(
            f"INSERT INTO {table} ({fields_str}) VALUES ({placeholders})",
            values_to_insert
        )
        record_id = cursor.lastrowid
        conn.commit()
        conn.close()
        
        # 7. 返回结果
        result_text = f"✅ 成功插入1条记录\n"
        result_text += f"表: {table}\n"
        result_text += f"ID: {record_id}\n"
        for field, value in complete_data.items():
            result_text += f"{field}: {value}\n"
        
        return _success_response(result_text)
        
    except Exception as e:
        return _error_response(f"插入失败: {str(e)}")


def query_records(
    table: str,
    conditions: Optional[Dict[str, Any]] = None,
    limit: int = 10,
    offset: int = 0
) -> ToolResponse:
    """查询数据库中的记录（通用版本）
    
    Args:
        table: 表名（必填）
        conditions: 查询条件字典（可选），如 {"category": "购物"} 或 {"content__like": "鸡蛋", "price__lt": 10}
                   支持操作符: __like(模糊), __lt(小于), __gt(大于), __eq(等于，默认)
        limit: 返回结果数量限制，默认 10
        offset: 偏移量，用于分页，默认 0
        
    Returns:
        ToolResponse: 查询结果
        
    示例：
        query_records(table="text_records")  # 查询所有记录
        query_records(table="text_records", conditions={"id": 5})  # 按ID查询
        query_records(table="text_records", conditions={"content__like": "鸡蛋"})  # 模糊查询
        query_records(table="products", conditions={"price__lt": 10})  # 价格小于10
    """
    try:
        # 参数验证
        if not table:
            return _error_response("table 参数不能为空。正确调用方式: query_records(table=\"text_records\")")
        
        # 验证表是否存在
        schema = get_schema(table)
        if not schema:
            return _error_response(f"表 {table} 不存在。可用表: {', '.join(get_all_tables())}")
        
        conn = _db_manager.get_connection()
        cursor = conn.cursor()
        
        # 构建查询
        fields = list(schema["fields"].keys())
        fields_str = ", ".join(fields)
        base_query = f"SELECT {fields_str} FROM {table}"
        
        # 构建WHERE子句
        where_clause, params = _build_where_clause(conditions or {}, table)
        
        # 获取总数
        count_query = f"SELECT COUNT(*) FROM {table}{where_clause}"
        cursor.execute(count_query, params)
        total_count = cursor.fetchone()[0]
        
        # 执行查询
        query = f"{base_query}{where_clause} ORDER BY id DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])
        cursor.execute(query, params)
        results = cursor.fetchall()
        
        conn.close()
        
        if not results:
            if conditions:
                return _success_response(f"未找到匹配条件的记录（共 {total_count} 条）")
            else:
                return _success_response("数据库中暂无记录")
        
        # 格式化结果
        if conditions:
            result_text = f"🔍 查询结果（表: {table}）：\n"
        else:
            result_text = f"🔍 所有记录（表: {table}）：\n"
        
        result_text += f"共找到 {total_count} 条，当前显示第 {offset + 1}-{offset + len(results)} 条\n\n"
        
        for record in results:
            result_text += f"[ID: {record[0]}]\n"
            for i, field_name in enumerate(fields[1:], 1):  # 跳过id字段
                result_text += f"  {field_name}: {record[i]}\n"
            result_text += "\n"
        
        if offset + len(results) < total_count:
            result_text += f"💡 还有更多记录，使用 offset={offset + limit} 查看下一页"
        
        return _success_response(result_text)
        
    except Exception as e:
        return _error_response(f"查询失败: {str(e)}")


def update_record(
    table: str,
    record_id: int,
    updates: Dict[str, Any]
) -> ToolResponse:
    """更新指定ID的记录（通用版本）
    
    Args:
        table: 表名（必填）
        record_id: 要更新的记录ID（必填，整数）
        updates: 要更新的字段-值字典（必填），如 {"content": "新内容", "category": "新分类"}
        
    Returns:
        ToolResponse: 操作结果，包含原始内容和更新后的内容
        
    示例：
        update_record(table="text_records", record_id=5, updates={"content": "更新后的内容"})
        update_record(table="text_records", record_id=5, updates={"category": "日记"})
        update_record(table="text_records", record_id=5, updates={"内容": "新内容", "分类": "工作"})
    """
    try:
        # 参数验证
        if not table:
            return _error_response("table 参数不能为空。正确调用方式: update_record(table=\"text_records\", record_id=5, updates={\"content\": \"新内容\"})")
        
        if not isinstance(record_id, int):
            return _error_response(f"record_id 必须是整数。正确调用方式: update_record(table=\"{table}\", record_id=5, updates={{\"content\": \"新内容\"}})")
        
        if not updates or not isinstance(updates, dict):
            return _error_response(f"updates 参数必须是字典类型。正确调用方式: update_record(table=\"{table}\", record_id={record_id}, updates={{\"content\": \"新内容\"}})")
        
        # 验证表是否存在
        schema = get_schema(table)
        if not schema:
            return _error_response(f"表 {table} 不存在。可用表: {', '.join(get_all_tables())}")
        
        # 解析字段别名
        resolved_updates = resolve_field_aliases(table, updates)
        
        conn = _db_manager.get_connection()
        cursor = conn.cursor()
        
        # 查询原记录
        fields = list(schema["fields"].keys())
        fields_str = ", ".join(fields)
        cursor.execute(
            f"SELECT {fields_str} FROM {table} WHERE id = ?",
            (record_id,)
        )
        record = cursor.fetchone()
        
        if not record:
            conn.close()
            return _error_response(f"未找到 ID={record_id} 的记录")
        
        # 构建更新语句
        update_parts = []
        update_params = []
        
        for field_name, value in resolved_updates.items():
            # 检查字段是否存在且不是自增/自动字段
            if field_name not in schema["fields"]:
                continue
            field_info = schema["fields"][field_name]
            if field_info.get("auto_increment"):
                continue
            
            update_parts.append(f"{field_name} = ?")
            update_params.append(value)
        
        if not update_parts:
            conn.close()
            return _error_response("没有有效的更新字段")
        
        # 更新时间戳
        if "updated_at" in schema["fields"]:
            update_parts.append("updated_at = CURRENT_TIMESTAMP")
        
        # 执行更新
        update_params.append(record_id)
        cursor.execute(
            f"UPDATE {table} SET {', '.join(update_parts)} WHERE id = ?",
            update_params
        )
        conn.commit()
        
        # 查询更新后的记录
        cursor.execute(
            f"SELECT {fields_str} FROM {table} WHERE id = ?",
            (record_id,)
        )
        updated = cursor.fetchone()
        conn.close()
        
        # 格式化结果
        result_text = f"✅ 成功更新记录\n\n"
        result_text += f"【原始内容】\n"
        result_text += f"  ID: {record_id}\n"
        for i, field_name in enumerate(fields[1:], 1):  # 跳过id
            result_text += f"  {field_name}: {record[i]}\n"
        
        result_text += f"\n【更新后】\n"
        result_text += f"  ID: {updated[0]}\n"
        for i, field_name in enumerate(fields[1:], 1):
            result_text += f"  {field_name}: {updated[i]}\n"
        
        return _success_response(result_text)
        
    except Exception as e:
        return _error_response(f"更新失败: {str(e)}")


def delete_records(
    table: str,
    conditions: Dict[str, Any],
    confirm: bool = False
) -> ToolResponse:
    """删除匹配条件的记录（通用版本）
    
    Args:
        table: 表名
        conditions: 删除条件字典，格式同查询条件
        confirm: 是否确认删除，默认 False
                 - False: 仅预览待删除的记录，不执行删除
                 - True: 确认并执行删除操作
        
    Returns:
        ToolResponse: 操作结果
        
    示例：
        delete_records(table="text_records", conditions={"id": 5}, confirm=False)  # 预览
        delete_records(table="text_records", conditions={"id": 5}, confirm=True)   # 确认删除
        delete_records(table="text_records", conditions={"content__like": "鸡蛋"}, confirm=False)
    """
    try:
        # 参数验证
        if not table:
            return _error_response("table 参数不能为空。正确调用方式: delete_records(table=\"text_records\", conditions={\"id\": 5}, confirm=False)")
        
        if not conditions or not isinstance(conditions, dict):
            return _error_response(f"conditions 参数必须是字典类型。正确调用方式: delete_records(table=\"{table}\", conditions={{\"id\": 5}}, confirm=False)")
        
        # 验证表是否存在
        schema = get_schema(table)
        if not schema:
            return _error_response(f"表 {table} 不存在。可用表: {', '.join(get_all_tables())}")
        
        conn = _db_manager.get_connection()
        cursor = conn.cursor()
        
        # 构建WHERE子句
        where_clause, params = _build_where_clause(conditions, table)
        
        # 查询匹配的记录
        fields = list(schema["fields"].keys())
        fields_str = ", ".join(fields)
        cursor.execute(
            f"SELECT {fields_str} FROM {table}{where_clause}",
            params
        )
        records = cursor.fetchall()
        
        if not records:
            conn.close()
            return _success_response("未找到匹配条件的记录")
        
        if not confirm:
            # 预览模式
            conn.close()
            result_text = f"⚠️ 找到 {len(records)} 条待删除记录：\n\n"
            for record in records:
                result_text += f"[ID: {record[0]}]\n"
                for i, field_name in enumerate(fields[1:], 1):
                    result_text += f"  {field_name}: {record[i]}\n"
                result_text += "\n"
            
            result_text += "⚠️ 删除操作不可撤销！\n"
            result_text += f"确认删除请调用: delete_records(table=\"{table}\", conditions={conditions}, confirm=True)"
            
            return _success_response(result_text)
        else:
            # 执行删除
            deleted_ids = [r[0] for r in records]
            cursor.execute(
                f"DELETE FROM {table}{where_clause}",
                params
            )
            conn.commit()
            conn.close()
            
            result_text = f"✅ 成功删除 {len(deleted_ids)} 条记录\n"
            result_text += f"表: {table}\n"
            result_text += f"已删除的ID: {', '.join(map(str, deleted_ids))}"
            
            return _success_response(result_text)
            
    except Exception as e:
        return _error_response(f"删除失败: {str(e)}")


def insert_from_excel(table: str, file_path: str) -> ToolResponse:
    """从Excel文件批量插入记录
    
    Args:
        table: 表名
        file_path: Excel文件路径（相对路径或绝对路径）
                   Excel第一行必须是字段名（支持字段别名）
        
    Returns:
        ToolResponse: 操作结果，包含成功和失败的条数
        
    示例：
        insert_from_excel(table="text_records", file_path="data.xlsx")
        insert_from_excel(table="products", file_path="C:/data/products.xlsx")
    """
    try:
        if not PANDAS_AVAILABLE:
            return _error_response("需要安装pandas库：pip install pandas openpyxl")
        
        # 验证表是否存在
        schema = get_schema(table)
        if not schema:
            return _error_response(f"表 {table} 不存在")
        
        # 检查文件是否存在
        if not os.path.exists(file_path):
            return _error_response(f"文件不存在: {file_path}")
        
        # 读取Excel文件
        try:
            df = pd.read_excel(file_path)
        except Exception as e:
            return _error_response(f"读取Excel文件失败: {str(e)}")
        
        if df.empty:
            return _error_response("Excel文件为空")
        
        # 解析字段别名，将Excel列名转换为实际字段名
        alias_map = build_alias_map(table)
        column_mapping = {}
        for col in df.columns:
            # 尝试匹配别名（不区分大小写）
            actual_field = alias_map.get(str(col).lower(), str(col))
            column_mapping[col] = actual_field
        
        # 验证字段是否存在
        valid_fields = set(schema["fields"].keys())
        for col, field in column_mapping.items():
            if field not in valid_fields:
                return _error_response(f"Excel列 '{col}' 无法映射到表字段。可用字段: {', '.join(valid_fields)}")
        
        # 执行批量插入
        conn = _db_manager.get_connection()
        cursor = conn.cursor()
        
        success_count = 0
        fail_count = 0
        fail_details = []
        
        # 获取要插入的字段（排除自增和自动字段）
        fields_to_insert = []
        for field_name, field_info in schema["fields"].items():
            if not field_info.get("auto_increment") and not field_info.get("auto"):
                fields_to_insert.append(field_name)
        
        # 为每行数据填充默认值
        for idx, row in df.iterrows():
            try:
                # 构建数据字典
                data = {}
                for col, field in column_mapping.items():
                    if field in fields_to_insert:
                        value = row[col]
                        # 处理NaN值
                        if pd.isna(value):
                            continue
                        data[field] = str(value).strip() if isinstance(value, str) else value
                
                # 解析字段别名（虽然已经映射，但为了统一处理）
                resolved_data = resolve_field_aliases(table, data)
                
                # 验证字段
                is_valid, error_msg = validate_fields(table, resolved_data)
                if not is_valid:
                    fail_count += 1
                    fail_details.append(f"第{idx+2}行: {error_msg}")  # +2因为Excel从第2行开始（第1行是标题）
                    continue
                
                # 填充默认值
                complete_data = fill_defaults(table, resolved_data)
                
                # 构建插入语句
                insert_fields = []
                insert_values = []
                for field in fields_to_insert:
                    if field in complete_data:
                        insert_fields.append(field)
                        insert_values.append(complete_data[field])
                
                if not insert_fields:
                    fail_count += 1
                    fail_details.append(f"第{idx+2}行: 没有可插入的字段")
                    continue
                
                placeholders = ", ".join(["?"] * len(insert_fields))
                fields_str = ", ".join(insert_fields)
                
                cursor.execute(
                    f"INSERT INTO {table} ({fields_str}) VALUES ({placeholders})",
                    insert_values
                )
                success_count += 1
                
            except Exception as e:
                fail_count += 1
                fail_details.append(f"第{idx+2}行: {str(e)}")
        
        conn.commit()
        conn.close()
        
        # 格式化结果
        result_text = f"✅ Excel批量插入完成\n"
        result_text += f"表: {table}\n"
        result_text += f"文件: {file_path}\n"
        result_text += f"成功插入: {success_count} 条\n"
        result_text += f"失败: {fail_count} 条\n"
        
        if fail_details:
            result_text += f"\n失败的记录详情：\n"
            for detail in fail_details[:10]:  # 最多显示10条错误
                result_text += f"  - {detail}\n"
            if len(fail_details) > 10:
                result_text += f"  ... 还有 {len(fail_details) - 10} 条错误未显示\n"
        
        return _success_response(result_text)
        
    except Exception as e:
        return _error_response(f"Excel导入失败: {str(e)}")


def get_table_schema(table: str) -> ToolResponse:
    """获取数据库表结构信息
    
    Args:
        table: 表名
        
    Returns:
        ToolResponse: 表结构信息，包含字段定义和当前记录数
    """
    try:
        schema = get_schema(table)
        if not schema:
            return _error_response(f"表 {table} 不存在")
        
        conn = _db_manager.get_connection()
        cursor = conn.cursor()
        
        cursor.execute(f"SELECT COUNT(*) FROM {table}")
        total_count = cursor.fetchone()[0]
        
        conn.close()
        
        schema_text = f"📋 数据库表结构\n"
        schema_text += "=" * 50 + "\n"
        schema_text += f"表名: {table} ({schema['description']})\n\n"
        schema_text += "字段列表：\n"
        schema_text += "┌────────────┬──────────┬────────────────────┐\n"
        schema_text += "│ 字段名      │ 类型     │ 说明                │\n"
        schema_text += "├────────────┼──────────┼────────────────────┤\n"
        
        for field_name, field_info in schema["fields"].items():
            dtype = field_info["type"]
            desc = field_info["description"]
            required = "必填" if field_info.get("required") else "可选"
            default = field_info.get("default")
            default_str = f"，默认: {default}" if default is not None else ""
            
            schema_text += f"│ {field_name:<10} │ {dtype:<8} │ {desc} [{required}]{default_str:<18} │\n"
        
        schema_text += "└────────────┴──────────┴────────────────────┘\n"
        schema_text += f"\n总记录数: {total_count}\n"
        
        return _success_response(schema_text)
        
    except Exception as e:
        return _error_response(f"获取表结构失败: {str(e)}")
