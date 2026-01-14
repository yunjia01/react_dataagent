# -*- coding: utf-8 -*-
"""自然语言数据库操作系统 - 优化版

优化说明：
1. 工具函数使用明确的命名参数，让 LLM 更容易理解和正确调用
2. 查询和删除使用统一的 field + value 接口风格
3. 系统提示词简洁清晰
"""
import asyncio
import os
from dotenv import load_dotenv

import agentscope
from agentscope.agent import ReActAgent, UserAgent
from agentscope.formatter import OpenAIChatFormatter
from agentscope.memory import InMemoryMemory
from agentscope.model import OpenAIChatModel
from agentscope.tool import Toolkit

# 导入数据库操作工具
from Tool import (
    insert_record,
    query_records,
    update_record,
    delete_records,
    get_table_schema,
    insert_from_excel,
)

# 导入Schema Registry
from schema_registry import generate_system_prompt, get_all_tables

# 导入数据提取工具
from data_extractor import extract_data_values

load_dotenv()


# 动态生成系统提示词
SYSTEM_PROMPT = generate_system_prompt()


async def main() -> None:
    """主函数：创建数据库操作对话系统"""
    
    # 连接到 AgentScope Studio
    studio_url = os.environ.get("STUDIO_URL", "http://localhost:3000")
    agentscope.init(
        project="0112-test",
        name="dialog-1",
        studio_url=studio_url,
    )
    print(f"📡 已连接到 AgentScope Studio: {studio_url}")
    
    # 创建工具集
    toolkit = Toolkit()
    
    # 注册数据库操作工具
    toolkit.register_tool_function(insert_record)
    toolkit.register_tool_function(query_records)
    toolkit.register_tool_function(update_record)
    toolkit.register_tool_function(delete_records)
    toolkit.register_tool_function(get_table_schema)
    toolkit.register_tool_function(insert_from_excel)
    
    # 注册数据提取辅助工具
    toolkit.register_tool_function(extract_data_values)
    
    # 创建智能体
    agent = ReActAgent(
        name="智能数仓",
        sys_prompt=SYSTEM_PROMPT,
        model=OpenAIChatModel(
            api_key=os.environ.get("OpenAI_API_KEY"),
            model_name="gpt-5",
            stream=True,
            client_kwargs={
                "base_url": "https://openai-oneapi.atompai.com/v1"
            }
        ),
        formatter=OpenAIChatFormatter(),
        toolkit=toolkit,
        memory=InMemoryMemory(),
    )
    
    # 创建用户代理
    user = UserAgent("用户")
    
    print("=" * 60)
    print("🤖 自然语言数据库操作系统 (优化版)")
    print("=" * 60)
    print("功能：通过对话操作数据库（增删查改）")
    print()
    print("支持的操作：")
    print("  📝 插入：'帮我插入：今天买了鸡蛋'")
    print("  🔍 查询：'查找包含鸡蛋的记录' / '查询ID为5的记录'")
    print("  ✏️ 更新：'把ID为5的记录改成新内容'")
    print("  🗑️ 删除：'删除ID为3的记录'")
    print("  📊 Excel导入：'从data.xlsx文件批量插入数据'")
    print()
    print("输入 'exit' 退出系统")
    print("=" * 60)
    print()
    
    # 对话循环
    msg = None
    while True:
        msg = await user(msg)
        user_input = msg.get_text_content()
        
        if user_input.lower() == "exit":
            print("\n👋 再见！")
            break
        
        msg = await agent(msg)


if __name__ == "__main__":
    asyncio.run(main())
