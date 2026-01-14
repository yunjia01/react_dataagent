# -*- coding: utf-8 -*-
"""数据提取和字段映射模块

功能：
1. 从自然语言输入中提取数据值
2. 根据表结构判断数据值所属字段
3. 生成结构化的数据字典，便于后续数据库操作
"""
from typing import Dict, List, Optional, Any, Tuple
from schema_registry import get_schema, get_all_tables, build_alias_map, get_field_info


# -*- coding: utf-8 -*-
"""数据提取和字段映射模块

功能：
1. 从自然语言输入中提取数据值
2. 根据表结构判断数据值所属字段
3. 生成结构化的数据字典，便于后续数据库操作
"""
from typing import Dict, List, Optional, Any, Tuple
from agentscope.tool import ToolResponse
from agentscope.message import TextBlock
from schema_registry import get_schema, get_all_tables, build_alias_map, get_field_info, resolve_field_aliases


def extract_data_values(user_input: str, table: str) -> ToolResponse:
    """从用户输入中提取数据值，并根据表结构映射到对应字段
    
    这是一个辅助工具，帮助LLM理解用户输入并构建正确的data字典。
    
    Args:
        user_input: 用户的自然语言输入
        table: 目标表名
        
    Returns:
        ToolResponse: 包含提取的数据值和字段映射建议
        
    示例：
        extract_data_values("插入内容：今天买了鸡蛋，分类是购物", "text_records")
        → 返回字段提取指导和映射建议
    """
    
    try:
        # 1. 验证表是否存在
        schema = get_schema(table)
        if not schema:
            return ToolResponse(
                content=[TextBlock(
                    type="text",
                    text=f"❌ 错误：表 {table} 不存在。可用表: {', '.join(get_all_tables())}"
                )]
            )
        
        # 2. 获取字段信息和别名映射
        fields = schema["fields"]
        alias_map = build_alias_map(table)
        
        # 3. 构建字段描述信息（用于LLM理解）
        field_descriptions = []
        for field_name, field_info in fields.items():
            if field_info.get("auto_increment") or field_info.get("auto"):
                continue
            
            desc = field_info.get("description", "")
            aliases = field_info.get("aliases", [])
            required = "必填" if field_info.get("required") else "可选"
            default = field_info.get("default")
            
            alias_str = f"（别名: {', '.join(aliases)}）" if aliases else ""
            default_str = f"，默认值: {default}" if default is not None else ""
            
            field_descriptions.append(
                f"- {field_name}: {desc} [{required}]{default_str} {alias_str}"
            )
        
        # 4. 生成提取指导
        result_text = f"📋 数据提取分析（表: {table}）\n"
        result_text += "=" * 60 + "\n\n"
        result_text += f"用户输入: {user_input}\n\n"
        result_text += "【表字段信息】\n"
        result_text += "\n".join(field_descriptions) + "\n\n"
        
        result_text += "【提取指导】\n"
        result_text += "请根据用户输入和表字段信息，提取数据值并映射到对应字段：\n\n"
        
        # 5. 提供提取示例
        result_text += "【提取示例】\n"
        result_text += "用户输入: \"插入内容：今天买了鸡蛋，分类是购物\"\n"
        result_text += "提取结果:\n"
        result_text += "  - 数据值: \"今天买了鸡蛋\" → 字段: content（文本内容）\n"
        result_text += "  - 数据值: \"购物\" → 字段: category（分类标签）\n"
        result_text += "建议的data字典: {\"content\": \"今天买了鸡蛋\", \"category\": \"购物\"}\n\n"
        
        result_text += "用户输入: \"插入周末去哪玩\"\n"
        result_text += "提取结果:\n"
        result_text += "  - 数据值: \"周末去哪玩\" → 字段: content（文本内容，必填）\n"
        result_text += "  - 数据值: 无 → 字段: category（分类标签，可选，默认general）\n"
        result_text += "建议的data字典: {\"content\": \"周末去哪玩\"}\n\n"
        
        result_text += "【提取规则】\n"
        result_text += "1. 识别用户输入中的实际数据值（排除操作指令如\"插入\"、\"添加\"等）\n"
        result_text += "2. 根据关键词匹配字段（如\"分类\"、\"类别\"→category，\"内容\"、\"文本\"→content）\n"
        result_text += "3. 如果用户只说了内容，默认映射到content字段\n"
        result_text += "4. 如果用户明确提到了字段名或别名，使用该字段\n"
        result_text += "5. 必填字段必须有值，可选字段可以缺失（会自动填充默认值）\n"
        
        return ToolResponse(
            content=[TextBlock(type="text", text=result_text)]
        )
        
    except Exception as e:
        return ToolResponse(
            content=[TextBlock(type="text", text=f"❌ 数据提取失败: {str(e)}")]
        )


def map_values_to_fields(values: Dict[str, str], table: str) -> Dict[str, Any]:
    """将提取的数据值映射到表字段
    
    Args:
        values: 数据值字典，键为字段名或别名，值为数据值
                如 {"内容": "今天买了鸡蛋", "分类": "购物"}
        table: 表名
        
    Returns:
        Dict[str, Any]: 映射后的字段-值字典
                       如 {"content": "今天买了鸡蛋", "category": "购物"}
    """
    # 使用已有的别名解析功能
    return resolve_field_aliases(table, values)


def get_field_extraction_guide(table: str) -> str:
    """获取字段提取指导信息（用于Prompt）
    
    Args:
        table: 表名
        
    Returns:
        str: 字段提取指导文本
    """
    schema = get_schema(table)
    if not schema:
        return ""
    
    guide = f"\n【{table} 表的字段提取指导】\n"
    
    for field_name, field_info in schema["fields"].items():
        if field_info.get("auto_increment") or field_info.get("auto"):
            continue
        
        desc = field_info.get("description", "")
        aliases = field_info.get("aliases", [])
        required = "必填" if field_info.get("required") else "可选"
        
        guide += f"\n字段: {field_name}\n"
        guide += f"  描述: {desc}\n"
        guide += f"  是否必填: {required}\n"
        if aliases:
            guide += f"  识别关键词: {', '.join(aliases)}\n"
        guide += f"  提取规则: 如果用户输入中包含以上关键词或类似含义，提取对应的值映射到此字段\n"
    
    return guide
