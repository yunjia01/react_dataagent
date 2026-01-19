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

# 导入SMILES工具
from smiles_utils import canonicalize_smiles

# 导入时间规范化工具
from datetime_utils import normalize_datetime, validate_datetime_range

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
        # 创建报价记录表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS quotation_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                smiles TEXT NOT NULL,
                applicant TEXT NOT NULL,
                application_time TIMESTAMP NOT NULL,
                quotation_amount REAL,
                is_deal INTEGER DEFAULT 0,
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


def _filter_hidden_fields(table: str, records: List[Dict]) -> List[Dict]:
    """过滤隐藏字段（如SMILES），确保不返回给用户
    
    Args:
        table: 表名
        records: 记录列表，每条记录是一个字典
        
    Returns:
        List[Dict]: 过滤后的记录列表
    """
    schema = get_schema(table)
    if not schema:
        return records
    
    # 获取所有标记为hidden的字段
    hidden_fields = set()
    for field_name, field_info in schema["fields"].items():
        if field_info.get("hidden", False):
            hidden_fields.add(field_name)
    
    # 如果没有隐藏字段，直接返回
    if not hidden_fields:
        return records
    
    # 过滤每条记录
    filtered = []
    for record in records:
        filtered_record = {
            k: v for k, v in record.items()
            if k not in hidden_fields
        }
        filtered.append(filtered_record)
    
    return filtered


def _build_display_text(record: Dict[str, Any], table: str, exclude_fields: set = None) -> str:
    """构建记录显示文本（自动排除隐藏字段）
    
    Args:
        record: 记录字典
        table: 表名
        exclude_fields: 额外需要排除的字段集合
        
    Returns:
        str: 格式化的显示文本
    """
    schema = get_schema(table)
    if not schema:
        return str(record)
    
    # 获取隐藏字段
    hidden_fields = set()
    for field_name, field_info in schema["fields"].items():
        if field_info.get("hidden", False):
            hidden_fields.add(field_name)
    
    # 合并排除字段
    if exclude_fields:
        hidden_fields.update(exclude_fields)
    
    # 构建显示文本
    lines = []
    for field_name, value in record.items():
        if field_name not in hidden_fields:
            lines.append(f"  {field_name}: {value}")
    
    return "\n".join(lines)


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


def _build_where_clause(conditions: Dict[str, Any], table_name: str) -> tuple[str, List[Any], Optional[Dict[str, Any]]]:
    """构建WHERE子句
    
    Args:
        conditions: 查询条件字典
        table_name: 表名
        
    Returns:
        tuple[str, List[Any], Optional[Dict[str, Any]]]: (WHERE子句, 参数列表, SMILES特殊条件)
        SMILES特殊条件格式: {"smiles": "SMILES值", "mode": "exact"或"similarity", "threshold": 相似度阈值}
    """
    if not conditions:
        return "", [], None
    
    # 解析字段别名
    alias_map = build_alias_map(table_name)
    resolved_conditions = {}
    for key, value in conditions.items():
        actual_field = alias_map.get(key.lower(), key)
        resolved_conditions[actual_field] = value
    
    where_parts = []
    params = []
    smiles_condition = None
    
    for field, value in resolved_conditions.items():
        actual_field, operator = _parse_condition_field(field)
        
        # SMILES字段特殊处理
        if actual_field == "smiles":
            if operator == "similarity" or operator == "similar":
                # 模糊检索：相似度检索
                threshold = 0.7  # 默认相似度阈值
                if isinstance(value, dict):
                    threshold = value.get("threshold", 0.7)
                    smiles_value = value.get("smiles", value)
                else:
                    smiles_value = value
                smiles_condition = {
                    "smiles": smiles_value,
                    "mode": "similarity",
                    "threshold": threshold
                }
                # 不在SQL WHERE子句中处理，后续在Python中处理
                continue
            elif operator == "exact" or operator == "eq" or operator == field:
                # 精确检索：字符串严格匹配（基于标准化SMILES）
                smiles_condition = {
                    "smiles": value,
                    "mode": "exact"
                }
                # 不在SQL WHERE子句中处理，后续在Python中处理
                continue
            else:
                # 默认精确匹配
                smiles_condition = {
                    "smiles": value,
                    "mode": "exact"
                }
                continue
        
        # 其他字段的正常处理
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
    return where_clause, params, smiles_condition


# ==================== 数据库操作工具函数 ====================

def insert_record(table: str, data: Dict[str, Any]) -> ToolResponse:
    """插入一条记录到数据库（通用版本）
    
    ⚠️⚠️⚠️ 此函数需要两个必填参数：table 和 data，缺一不可！⚠️⚠️⚠️
    
    Args:
        table (str): 表名（必填），如 "quotation_records"
        data (dict): 字段-值字典（必填），如 {"smiles": "CCO", "applicant": "张三", "application_time": "2024-01-01"}
                    支持字段别名，如 {"SMILES": "CCO", "申请报价人": "张三"}
        
    Returns:
        ToolResponse: 操作结果，包含插入的记录ID和内容
        
    正确示例：
        insert_record(table="quotation_records", data={"smiles": "CCO", "applicant": "张三", "application_time": "2024-01-01 10:00:00"})
        insert_record(table="quotation_records", data={"分子结构": "CCO", "申请报价人": "李四", "报价金额": 1000})
    
    错误示例（会导致错误）：
        insert_record(table="quotation_records")  # ❌ 缺少data参数
        insert_record(data={"smiles": "CCO"})  # ❌ 缺少table参数
        
    特殊说明：
        - SMILES字段会自动校验合法性，无效的SMILES会被拒绝
        - 数据库存储原始SMILES字符串，检索时会进行标准化比较
    """
    try:
        # 0. 参数验证
        if not table:
            return _error_response(
                "❌ 错误：缺少 table 参数！\n"
                "insert_record 函数需要两个必填参数：table 和 data\n"
                "正确调用方式: insert_record(table=\"quotation_records\", data={\"smiles\": \"CCO\", \"applicant\": \"张三\"})\n"
                "示例: insert_record(table=\"quotation_records\", data={\"smiles\": \"CCO\", \"applicant\": \"张三\", \"application_time\": \"2024-01-01 10:00:00\"})"
            )
        
        if not data or not isinstance(data, dict):
            return _error_response(
                f"❌ 错误：缺少或格式错误的 data 参数！\n"
                f"insert_record 函数需要两个必填参数：table 和 data\n"
                f"data 必须是字典类型，包含要插入的字段和值\n"
                f"正确调用方式: insert_record(table=\"{table}\", data={{\"smiles\": \"CCO\", \"applicant\": \"张三\"}})\n"
                f"示例: insert_record(table=\"{table}\", data={{\"smiles\": \"CCO\", \"applicant\": \"张三\", \"application_time\": \"2024-01-01 10:00:00\"}})"
            )
        
        # 1. 验证表是否存在
        schema = get_schema(table)
        if not schema:
            return _error_response(f"表 {table} 不存在。可用表: {', '.join(get_all_tables())}")
        
        # 2. 解析字段别名
        resolved_data = resolve_field_aliases(table, data)
        
        # 2.5. 处理时间字段（自动规范化）
        if "application_time" in resolved_data:
            time_value = resolved_data["application_time"]
            if isinstance(time_value, str):
                normalized_time, time_error = normalize_datetime(time_value)
                if time_error:
                    return _error_response(f"时间格式错误：{time_error}")
                
                # 验证时间范围
                is_valid, range_error = validate_datetime_range(normalized_time)
                if not is_valid:
                    return _error_response(f"时间范围错误：{range_error}")
                
                resolved_data["application_time"] = normalized_time
        
        # 3. 处理SMILES字段（支持Token还原后的dict格式）
        if "smiles" in resolved_data:
            smiles_value = resolved_data["smiles"]
            
            if isinstance(smiles_value, dict):
                # Token还原后的格式：{"original": "CCO", "canonical": "CCO"}
                original_smiles = smiles_value.get("original")
                canonical_smiles = smiles_value.get("canonical")
                
                if not original_smiles or not canonical_smiles:
                    return _error_response("SMILES数据格式错误：缺少original或canonical字段")
                
                # 使用原始SMILES作为smiles字段值
                resolved_data["smiles"] = original_smiles
                # 添加canonical_smiles字段
                resolved_data["canonical_smiles"] = canonical_smiles
                
            elif isinstance(smiles_value, str):
                # 直接输入的原始SMILES字符串（需要标准化）
                from smiles_utils import canonicalize_smiles
                canonical, error = canonicalize_smiles(smiles_value)
                if not canonical:
                    return _error_response(f"❌ SMILES标准化失败: {error}")
                
                # 保持原始SMILES，添加canonical_smiles
                resolved_data["canonical_smiles"] = canonical
            else:
                return _error_response("SMILES字段必须是字符串或字典类型")
        
        # 4. 验证字段（包括SMILES校验）
        is_valid, error_msg = validate_fields(table, resolved_data)
        if not is_valid:
            return _error_response(error_msg)
        
        # 5. 填充默认值
        complete_data = fill_defaults(table, resolved_data)
        
        # 5. 检查流水号（id）是否已存在
        if "id" in complete_data:
            record_id = complete_data["id"]
            conn = _db_manager.get_connection()
            cursor = conn.cursor()
            cursor.execute(f"SELECT id FROM {table} WHERE id = ?", (record_id,))
            existing = cursor.fetchone()
            conn.close()
            
            if existing:
                return _error_response(
                    f"❌ 错误：流水号 {record_id} 已存在！\n"
                    f"表 {table} 中已有ID为 {record_id} 的记录\n"
                    f"流水号必须唯一，请使用其他流水号或不指定ID让系统自动生成"
                )
        
        # 6. 过滤掉自动字段（但保留id字段，因为现在允许手动指定）
        fields_to_insert = []
        values_to_insert = []
        for field_name, field_info in schema["fields"].items():
            # 只过滤自动字段，不过滤id（id现在可以手动指定）
            if field_info.get("auto"):
                continue
            if field_name in complete_data:
                fields_to_insert.append(field_name)
                values_to_insert.append(complete_data[field_name])
        
        if not fields_to_insert:
            return _error_response("没有可插入的字段")
        
        # 7. 执行插入
        conn = _db_manager.get_connection()
        cursor = conn.cursor()
        
        placeholders = ", ".join(["?"] * len(fields_to_insert))
        fields_str = ", ".join(fields_to_insert)
        
        try:
            cursor.execute(
                f"INSERT INTO {table} ({fields_str}) VALUES ({placeholders})",
                values_to_insert
            )
            # 如果用户提供了id，使用用户提供的；否则使用lastrowid
            if "id" in complete_data:
                record_id = complete_data["id"]
            else:
                record_id = cursor.lastrowid
            conn.commit()
        except Exception as e:
            conn.rollback()
            # 捕获UNIQUE constraint错误
            if "UNIQUE constraint failed" in str(e) or "unique" in str(e).lower():
                conn.close()
                return _error_response(
                    f"❌ 错误：流水号重复！\n"
                    f"表 {table} 中已存在相同的流水号\n"
                    f"流水号必须唯一，请使用其他流水号\n"
                    f"详细错误: {str(e)}"
                )
            conn.close()
            raise
        
        conn.close()
        
        # 8. 返回结果（包含完整数据，供用户查看）
        # 注意：SMILES字段会被包含在返回中，但会在protected_tools层处理
        result_text = f"✅ 成功插入1条记录\n"
        result_text += f"表: {table}\n"
        result_text += f"流水号(ID): {record_id}\n"
        
        # 显示所有字段（包含SMILES）
        for field, value in complete_data.items():
            if field != "id":  # id已经单独显示过了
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
        table: 表名（必填），如 "quotation_records"
        conditions: 查询条件字典（可选），如 {"applicant": "张三"} 或 {"smiles": "CCO"}
                   支持操作符: __like(模糊), __lt(小于), __gt(大于), __eq(等于，默认)
                   SMILES字段特殊检索（自动采用精确优先策略）：
                   - 精确检索: {"smiles": "CCO"} 或 {"smiles__exact": "CCO"} - 仅进行精确匹配
                   - 智能检索: {"smiles__similarity": "CCO"} - 先精确匹配，无结果时自动尝试相似度匹配（默认阈值0.7）
                   ✅ 优化：所有SMILES检索都优先尝试精确匹配，提高检索精确度
        limit: 返回结果数量限制，默认 10
        offset: 偏移量，用于分页，默认 0
        
    Returns:
        ToolResponse: 查询结果
        
    示例：
        query_records(table="quotation_records")  # 查询所有记录
        query_records(table="quotation_records", conditions={"id": 5})  # 按ID查询
        query_records(table="quotation_records", conditions={"smiles": "CCO"})  # SMILES精确检索
        query_records(table="quotation_records", conditions={"smiles__similarity": "CCO"})  # SMILES智能检索（先精确后相似）
        query_records(table="quotation_records", conditions={"applicant": "张三"})  # 按申请人查询
    """
    try:
        # 参数验证
        if not table:
            return _error_response("table 参数不能为空。正确调用方式: query_records(table=\"quotation_records\")")
        
        # 验证表是否存在
        schema = get_schema(table)
        if not schema:
            return _error_response(f"表 {table} 不存在。可用表: {', '.join(get_all_tables())}")
        
        conn = _db_manager.get_connection()
        cursor = conn.cursor()
        
        # 处理SMILES条件（支持Token还原后的dict格式）
        processed_conditions = conditions.copy() if conditions else {}
        if processed_conditions and "smiles" in processed_conditions:
            smiles_value = processed_conditions["smiles"]
            
            if isinstance(smiles_value, dict):
                # Token还原后的格式：{"original": "CCO", "canonical": "CCO"}
                canonical = smiles_value.get("canonical")
                if not canonical:
                    return _error_response("SMILES数据格式错误：缺少canonical字段")
                
                # 使用canonical_smiles进行检索
                processed_conditions["canonical_smiles"] = canonical
                del processed_conditions["smiles"]
                
            elif isinstance(smiles_value, str):
                # 直接输入的原始SMILES（需要标准化后再检索）
                from smiles_utils import canonicalize_smiles
                canonical, error = canonicalize_smiles(smiles_value)
                if not canonical:
                    return _error_response(f"❌ 查询SMILES标准化失败: {error}")
                
                # 使用canonical_smiles进行检索
                processed_conditions["canonical_smiles"] = canonical
                del processed_conditions["smiles"]
        
        # 构建查询
        fields = list(schema["fields"].keys())
        fields_str = ", ".join(fields)
        base_query = f"SELECT {fields_str} FROM {table}"
        
        # 构建WHERE子句（使用处理后的条件）
        where_clause, params, smiles_condition = _build_where_clause(processed_conditions, table)
        
        # 执行基础查询（如果涉及SMILES，先获取所有记录，后续在Python中过滤）
        if smiles_condition:
            # SMILES检索需要特殊处理，先获取所有记录
            query = f"{base_query}{where_clause}"
            if where_clause:
                cursor.execute(query, params)
            else:
                cursor.execute(query)
            all_results = cursor.fetchall()
            
            # 处理SMILES检索
            filtered_results = []
            try:
                from smiles_utils import exact_match_smiles, calculate_tanimoto_similarity, is_rdkit_available
                # 提前检查RDKit是否可用
                rdkit_available, rdkit_error = is_rdkit_available()
                if not rdkit_available:
                    # RDKit不可用，提前返回错误
                    conn.close()
                    if rdkit_error and ("NumPy" in rdkit_error or "_ARRAY_API" in rdkit_error):
                        return _error_response(
                            "SMILES检索功能不可用：RDKit模块与当前NumPy版本不兼容。\n"
                            "建议解决方案：降级NumPy版本（numpy<2）或升级RDKit模块。\n"
                            f"错误详情: {rdkit_error}"
                        )
                    return _error_response(f"SMILES检索功能不可用: {rdkit_error or 'RDKit模块加载失败'}")
            except (ImportError, AttributeError, Exception) as e:
                # 如果导入失败（可能是NumPy版本问题），返回友好的错误信息
                conn.close()
                error_msg = str(e)
                if "_ARRAY_API" in error_msg or "NumPy" in error_msg:
                    return _error_response(
                        "SMILES检索功能不可用：RDKit模块与当前NumPy版本不兼容。\n"
                        "建议解决方案：降级NumPy版本（numpy<2）或升级RDKit模块。\n"
                        "错误详情: " + error_msg
                    )
                return _error_response(f"SMILES验证模块加载失败: {error_msg}")
            
            # 在开始处理记录之前，先验证查询SMILES是否能标准化
            # 如果查询SMILES本身无法标准化，立即返回错误，不继续执行
            query_smiles = smiles_condition["smiles"]
            from smiles_utils import canonicalize_smiles
            
            canonical_query, query_error = canonicalize_smiles(query_smiles)
            if canonical_query is None:
                # 查询SMILES无法标准化，立即返回错误，不继续执行
                conn.close()
                error_msg = f"SMILES标准化失败，无法进行检索\n\n"
                error_msg += f"查询的SMILES: {query_smiles}\n"
                error_msg += f"错误详情: {query_error}\n\n"
                error_msg += "可能的原因：\n"
                error_msg += "1. SMILES格式错误，无法被RDKit解析\n"
                error_msg += "2. SMILES字符串包含无效字符或结构\n"
                error_msg += "3. RDKit模块不可用（NumPy版本不兼容）\n\n"
                error_msg += "解决方案：\n"
                error_msg += "- 检查SMILES格式是否正确（如立体化学标记需要用方括号括起来：`[C@@H]` 而不是 `C@@H`）\n"
                error_msg += "- 如果RDKit不可用，请降级NumPy版本（numpy<2）"
                return _error_response(error_msg)
            
            # 记录SMILES匹配过程中的错误（但不中断整个查询）
            smiles_errors = []
            
            # 优化策略：无论什么模式，都先尝试精确匹配
            # 如果精确匹配有结果，直接返回；无结果时再尝试相似度匹配
            
            # 步骤1：先尝试精确匹配
            for record in all_results:
                # 找到smiles字段的索引
                smiles_idx = fields.index("smiles") if "smiles" in fields else None
                if smiles_idx is None:
                    continue
                
                db_smiles = record[smiles_idx]
                if not db_smiles:
                    continue
                
                # 精确匹配：必须经过标准化后才能匹配
                is_match, error = exact_match_smiles(smiles_condition["smiles"], db_smiles)
                if error:
                    # 标准化失败，记录详细错误信息
                    error_detail = {
                        "query_smiles": smiles_condition["smiles"],
                        "db_smiles": db_smiles,
                        "error": error
                    }
                    if error not in smiles_errors:
                        smiles_errors.append(error_detail)
                    continue
                if is_match:
                    filtered_results.append(record)
            
            # 步骤2：如果精确匹配没有结果，且原始模式是相似度匹配，则尝试相似度匹配
            if len(filtered_results) == 0 and smiles_condition["mode"] == "similarity":
                # 清空错误记录，准备相似度匹配
                smiles_errors = []
                
                for record in all_results:
                    smiles_idx = fields.index("smiles") if "smiles" in fields else None
                    if smiles_idx is None:
                        continue
                    
                    db_smiles = record[smiles_idx]
                    if not db_smiles:
                        continue
                    
                    # 相似度匹配
                    similarity, error = calculate_tanimoto_similarity(
                        smiles_condition["smiles"], 
                        db_smiles
                    )
                    if error:
                        # 记录错误但不中断，继续处理其他记录
                        if error not in smiles_errors:
                            smiles_errors.append(error)
                        continue
                    threshold = smiles_condition.get("threshold", 0.7)
                    if similarity >= threshold:
                        filtered_results.append(record)
            
            # 如果有SMILES处理错误，在结果中提示（但不影响返回结果）
            if smiles_errors and len(filtered_results) == 0:
                # 如果没有找到匹配记录且有错误，返回详细的错误信息
                conn.close()
                error_detail = smiles_errors[0]
                if isinstance(error_detail, dict):
                    error_msg = f"SMILES标准化失败，无法进行检索\n\n"
                    error_msg += f"查询的SMILES: {error_detail.get('query_smiles', 'N/A')}\n"
                    error_msg += f"数据库中的SMILES: {error_detail.get('db_smiles', 'N/A')}\n"
                    error_msg += f"错误详情: {error_detail.get('error', 'N/A')}\n\n"
                    error_msg += "可能的原因：\n"
                    error_msg += "1. RDKit模块不可用（NumPy版本不兼容）\n"
                    error_msg += "2. SMILES格式错误，无法被RDKit解析\n"
                    error_msg += "3. SMILES字符串包含无效字符或结构\n\n"
                    error_msg += "解决方案：\n"
                    error_msg += "- 检查SMILES格式是否正确\n"
                    error_msg += "- 如果RDKit不可用，请降级NumPy版本（numpy<2）"
                else:
                    error_msg = f"SMILES检索失败: {error_detail}\n"
                    error_msg += "可能原因：RDKit模块不可用或SMILES格式错误"
                
                return _error_response(error_msg)
            
            # 应用分页
            total_count = len(filtered_results)
            results = filtered_results[offset:offset + limit]
        else:
            # 普通查询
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
        
        # 格式化结果（包含完整数据）
        # 将结果转换为字典列表
        formatted_results = []
        for row in results:
            record = {}
            for i, field in enumerate(fields):
                record[field] = row[i]
            formatted_results.append(record)
        
        # 构建显示文本（包含所有字段）
        if conditions:
            result_text = f"🔍 查询结果（表: {table}）：\n"
        else:
            result_text = f"🔍 所有记录（表: {table}）：\n"
        
        result_text += f"共找到 {total_count} 条，当前显示第 {offset + 1}-{offset + len(results)} 条\n\n"
        
        for record in formatted_results:
            result_text += f"[ID: {record.get('id', 'N/A')}]\n"
            # 显示所有字段（包含SMILES）
            for field_name, value in record.items():
                if field_name != 'id':  # id已显示
                    result_text += f"  {field_name}: {value}\n"
            result_text += "\n"
        
        if offset + len(results) < total_count:
            result_text += f"💡 还有更多记录，使用 offset={offset + limit} 查看下一页"
        
        return _success_response(result_text)
        
    except Exception as e:
        return _error_response(f"查询失败: {str(e)}")


def update_record(
    table: str,
    record_id: int,
    updates: Dict[str, Any],
    confirm: bool
) -> ToolResponse:
    """更新指定ID的记录（通用版本，强制两阶段确认）
    
    Args:
        table: 表名（必填），如 "quotation_records"
        record_id: 要更新的记录ID（必填，整数）
        updates: 要更新的字段-值字典（必填），如 {"quotation_amount": 2000} 或 {"smiles": "CCCO"}
        confirm: 是否确认更新（必填，无默认值，必须明确传递）
                 - False: 预览模式，仅显示当前记录内容和即将更新的内容，不执行更新
                 - True: 执行模式，确认并执行更新操作
        
    Returns:
        ToolResponse: 操作结果
                     - confirm=False时：返回预览信息
                     - confirm=True时：返回更新前后的对比信息
        
    🚨 强制两阶段确认流程：
        阶段1：update_record(table="quotation_records", record_id=5, updates={"quotation_amount": 2000}, confirm=False)
              返回预览信息，展示给用户
        阶段2：用户明确确认后（说"确认"、"执行"、"可以"等）
              update_record(table="quotation_records", record_id=5, updates={"quotation_amount": 2000}, confirm=True)
              执行实际更新
    
    示例：
        # 正确流程
        步骤1：update_record(table="quotation_records", record_id=5, updates={"quotation_amount": 2000}, confirm=False)  # 预览
        步骤2：向用户展示预览内容
        步骤3：用户确认后，update_record(table="quotation_records", record_id=5, updates={"quotation_amount": 2000}, confirm=True)  # 执行
        
    特殊说明：
        - SMILES字段更新时会自动校验合法性，无效的SMILES会被拒绝
        - 必须使用用户原始输入的SMILES，不要修改大小写或格式
        - 数据库存储原始SMILES字符串，检索时会进行标准化比较
        - ⚠️ confirm参数必须明确传递，不能省略
    """
    try:
        # 参数验证
        if not table:
            return _error_response("table 参数不能为空。正确调用方式: update_record(table=\"quotation_records\", record_id=5, updates={\"quotation_amount\": 2000}, confirm=False)")
        
        if not isinstance(record_id, int):
            return _error_response(f"record_id 必须是整数。正确调用方式: update_record(table=\"{table}\", record_id=5, updates={{\"quotation_amount\": 2000}}, confirm=False)")
        
        if not updates or not isinstance(updates, dict):
            return _error_response(f"updates 参数必须是字典类型。正确调用方式: update_record(table=\"{table}\", record_id={record_id}, updates={{\"quotation_amount\": 2000}}, confirm=False)")
        
        # 验证表是否存在
        schema = get_schema(table)
        if not schema:
            return _error_response(f"表 {table} 不存在。可用表: {', '.join(get_all_tables())}")
        
        # 解析字段别名
        resolved_updates = resolve_field_aliases(table, updates)
        
        # 处理时间字段（自动规范化）
        if "application_time" in resolved_updates:
            time_value = resolved_updates["application_time"]
            if isinstance(time_value, str):
                normalized_time, time_error = normalize_datetime(time_value)
                if time_error:
                    return _error_response(f"时间格式错误：{time_error}")
                
                # 验证时间范围
                is_valid, range_error = validate_datetime_range(normalized_time)
                if not is_valid:
                    return _error_response(f"时间范围错误：{range_error}")
                
                resolved_updates["application_time"] = normalized_time
        
        # 处理SMILES字段（支持Token还原后的dict格式）
        if "smiles" in resolved_updates:
            smiles_value = resolved_updates["smiles"]
            
            if isinstance(smiles_value, dict):
                # Token还原后的格式
                original_smiles = smiles_value.get("original")
                canonical_smiles = smiles_value.get("canonical")
                
                if not original_smiles or not canonical_smiles:
                    return _error_response("SMILES数据格式错误：缺少original或canonical字段")
                
                resolved_updates["smiles"] = original_smiles
                resolved_updates["canonical_smiles"] = canonical_smiles
                
            elif isinstance(smiles_value, str):
                # 直接输入的原始SMILES
                from smiles_utils import canonicalize_smiles
                canonical, error = canonicalize_smiles(smiles_value)
                if not canonical:
                    return _error_response(f"❌ SMILES标准化失败: {error}")
                
                resolved_updates["canonical_smiles"] = canonical
        
        # 验证字段
        is_valid, error_msg = validate_fields(table, resolved_updates, is_update=True)
        if not is_valid:
            return _error_response(error_msg)
        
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
        
        # 如果是预览模式，显示当前内容和即将更新的内容（包含完整数据）
        if not confirm:
            conn.close()
            
            # 将record转换为字典
            record_dict = {}
            for i, field_name in enumerate(fields):
                record_dict[field_name] = record[i]
            
            result_text = f"⚠️ 更新预览（ID: {record_id}）\n\n"
            result_text += f"【当前内容】\n"
            # 显示所有字段（包含SMILES）
            for field_name, value in record_dict.items():
                if field_name != 'id':
                    result_text += f"  {field_name}: {value}\n"
            
            result_text += f"\n【即将更新的字段】\n"
            for field_name, value in resolved_updates.items():
                result_text += f"  {field_name}: {value}\n"
            
            result_text += f"\n⚠️ 请用户确认后，使用 update_record(table=\"{table}\", record_id={record_id}, updates={resolved_updates}, confirm=True) 执行更新"
            return _success_response(result_text)
        
        # 确认模式：执行更新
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
        
        # 格式化结果（包含完整数据）
        old_record = {}
        new_record = {}
        for i, field_name in enumerate(fields):
            old_record[field_name] = record[i]
            new_record[field_name] = updated[i]
        
        result_text = f"✅ 成功更新记录\n\n"
        result_text += f"【原始内容】\n"
        result_text += f"  ID: {record_id}\n"
        # 显示所有字段（包含SMILES）
        for field_name, value in old_record.items():
            if field_name != 'id':
                result_text += f"  {field_name}: {value}\n"
        
        result_text += f"\n【更新后】\n"
        result_text += f"  ID: {updated[0]}\n"
        for field_name, value in new_record.items():
            if field_name != 'id':
                result_text += f"  {field_name}: {value}\n"
        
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
        table: 表名，如 "quotation_records"
        conditions: 删除条件字典，格式同查询条件
                   SMILES字段支持精确检索: {"smiles": "CCO"} 或 {"smiles__exact": "CCO"}
                   注意：删除操作暂不支持SMILES相似度检索
        confirm: 是否确认删除，默认 False
                 - False: 仅预览待删除的记录，不执行删除
                 - True: 确认并执行删除操作
        
    Returns:
        ToolResponse: 操作结果
        
    示例：
        delete_records(table="quotation_records", conditions={"id": 5}, confirm=False)  # 预览
        delete_records(table="quotation_records", conditions={"id": 5}, confirm=True)   # 确认删除
        delete_records(table="quotation_records", conditions={"smiles": "CCO"}, confirm=False)  # SMILES精确匹配预览
    """
    try:
        # 参数验证
        if not table:
            return _error_response("table 参数不能为空。正确调用方式: delete_records(table=\"quotation_records\", conditions={\"id\": 5}, confirm=False)")
        
        if not conditions or not isinstance(conditions, dict):
            return _error_response(f"conditions 参数必须是字典类型。正确调用方式: delete_records(table=\"{table}\", conditions={{\"id\": 5}}, confirm=False)")
        
        # 验证表是否存在
        schema = get_schema(table)
        if not schema:
            return _error_response(f"表 {table} 不存在。可用表: {', '.join(get_all_tables())}")
        
        conn = _db_manager.get_connection()
        cursor = conn.cursor()
        
        # 构建WHERE子句
        where_clause, params, smiles_condition = _build_where_clause(conditions, table)
        
        # 如果涉及SMILES条件，需要特殊处理（删除操作暂不支持SMILES相似度检索）
        if smiles_condition and smiles_condition["mode"] == "similarity":
            return _error_response("删除操作暂不支持SMILES相似度检索，请使用精确匹配")
        
        # 查询匹配的记录
        fields = list(schema["fields"].keys())
        fields_str = ", ".join(fields)
        
        # 如果涉及SMILES精确匹配，需要特殊处理
        if smiles_condition and smiles_condition["mode"] == "exact":
            # 先获取所有记录（基于其他条件）
            query = f"SELECT {fields_str} FROM {table}{where_clause}"
            if where_clause:
                cursor.execute(query, params)
            else:
                cursor.execute(query)
            all_records = cursor.fetchall()
            
            # 使用Python进行SMILES精确匹配过滤
            try:
                from smiles_utils import exact_match_smiles, is_rdkit_available
                # 提前检查RDKit是否可用
                rdkit_available, rdkit_error = is_rdkit_available()
                if not rdkit_available:
                    # RDKit不可用，提前返回错误
                    conn.close()
                    if rdkit_error and ("NumPy" in rdkit_error or "_ARRAY_API" in rdkit_error):
                        return _error_response(
                            "SMILES检索功能不可用：RDKit模块与当前NumPy版本不兼容。\n"
                            "建议解决方案：降级NumPy版本（numpy<2）或升级RDKit模块。\n"
                            f"错误详情: {rdkit_error}"
                        )
                    return _error_response(f"SMILES检索功能不可用: {rdkit_error or 'RDKit模块加载失败'}")
            except (ImportError, AttributeError, Exception) as e:
                # 如果导入失败（可能是NumPy版本问题），返回友好的错误信息
                conn.close()
                error_msg = str(e)
                if "_ARRAY_API" in error_msg or "NumPy" in error_msg:
                    return _error_response(
                        "SMILES检索功能不可用：RDKit模块与当前NumPy版本不兼容。\n"
                        "建议解决方案：降级NumPy版本（numpy<2）或升级RDKit模块。\n"
                        "错误详情: " + error_msg
                    )
                return _error_response(f"SMILES验证模块加载失败: {error_msg}")
            
            records = []
            smiles_idx = fields.index("smiles") if "smiles" in fields else None
            smiles_errors = []
            
            for record in all_records:
                if smiles_idx is not None:
                    db_smiles = record[smiles_idx]
                    if db_smiles:
                        is_match, error = exact_match_smiles(smiles_condition["smiles"], db_smiles)
                        if error:
                            # 记录错误但不中断，继续处理其他记录
                            if error not in smiles_errors:
                                smiles_errors.append(error)
                            continue
                        if not is_match:
                            continue
                records.append(record)
            
            # 如果有SMILES处理错误且没有找到匹配记录，返回错误信息
            if smiles_errors and len(records) == 0:
                conn.close()
                return _error_response(
                    f"SMILES检索失败: {smiles_errors[0]}\n"
                    "可能原因：RDKit模块不可用或SMILES格式错误"
                )
        else:
            # 普通查询
            cursor.execute(
                f"SELECT {fields_str} FROM {table}{where_clause}",
                params
            )
            records = cursor.fetchall()
        
        if not records:
            conn.close()
            return _success_response("未找到匹配条件的记录")
        
        if not confirm:
            # 预览模式（包含完整数据）
            conn.close()
            
            # 转换为字典
            records_dict = []
            for record in records:
                record_dict = {}
                for i, field_name in enumerate(fields):
                    record_dict[field_name] = record[i]
                records_dict.append(record_dict)
            
            result_text = f"⚠️ 找到 {len(records_dict)} 条待删除记录：\n\n"
            for record in records_dict:
                result_text += f"[ID: {record.get('id', 'N/A')}]\n"
                # 显示所有字段（包含SMILES）
                for field_name, value in record.items():
                    if field_name != 'id':
                        result_text += f"  {field_name}: {value}\n"
                result_text += "\n"
            
            result_text += "⚠️ 删除操作不可撤销！\n"
            result_text += f"确认删除请调用: delete_records(table=\"{table}\", conditions={conditions}, confirm=True)"
            
            return _success_response(result_text)
        else:
            # 执行删除
            deleted_ids = [r[0] for r in records]
            # 如果涉及SMILES精确匹配，需要根据ID删除
            if smiles_condition and smiles_condition["mode"] == "exact":
                placeholders = ",".join(["?"] * len(deleted_ids))
                cursor.execute(
                    f"DELETE FROM {table} WHERE id IN ({placeholders})",
                    deleted_ids
                )
            else:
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
        table: 表名，如 "quotation_records"
        file_path: Excel文件路径（相对路径或绝对路径）
                   Excel第一行必须是字段名（支持字段别名）
        
    Returns:
        ToolResponse: 操作结果，包含成功和失败的条数
        
    示例：
        insert_from_excel(table="quotation_records", file_path="data.xlsx")
        insert_from_excel(table="quotation_records", file_path="C:/data/quotation_data.xlsx")
        
    特殊说明：
        - SMILES字段会自动校验合法性，无效的SMILES会被拒绝并记录错误
        - 数据库存储原始SMILES字符串，检索时会进行标准化比较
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
        
        # 获取要插入的字段（排除自动字段，但允许id字段）
        fields_to_insert = []
        for field_name, field_info in schema["fields"].items():
            # 只排除自动字段，不排除id（id现在可以手动指定）
            if not field_info.get("auto"):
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
                
                # 验证字段（包括SMILES校验）
                # validate_fields已经包含了SMILES的合法性校验，只有在基本验证通过后才会进行SMILES验证
                # 这样可以避免在数据不合法时还导入可能有问题的模块
                is_valid, error_msg = validate_fields(table, resolved_data)
                if not is_valid:
                    fail_count += 1
                    fail_details.append(f"第{idx+2}行: {error_msg}")  # +2因为Excel从第2行开始（第1行是标题）
                    continue
                
                # 注意：SMILES的合法性已经在validate_fields中验证过了，这里不再重复验证
                # 数据库存储原始SMILES字符串，检索时会进行标准化比较
                
                # 填充默认值
                complete_data = fill_defaults(table, resolved_data)
                
                # 检查流水号（id）是否已存在
                if "id" in complete_data:
                    check_id = complete_data["id"]
                    cursor.execute(f"SELECT id FROM {table} WHERE id = ?", (check_id,))
                    if cursor.fetchone():
                        fail_count += 1
                        fail_details.append(f"第{idx+2}行: 流水号 {check_id} 已存在，流水号必须唯一")
                        continue
                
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
                
                try:
                    cursor.execute(
                        f"INSERT INTO {table} ({fields_str}) VALUES ({placeholders})",
                        insert_values
                    )
                    success_count += 1
                except Exception as e:
                    # 捕获UNIQUE constraint错误
                    if "UNIQUE constraint failed" in str(e) or "unique" in str(e).lower():
                        fail_count += 1
                        fail_details.append(f"第{idx+2}行: 流水号重复或唯一性约束冲突")
                    else:
                        raise
                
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
