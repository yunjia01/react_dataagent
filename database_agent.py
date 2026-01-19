# -*- coding: utf-8 -*-
"""化学分子报价管理系统 - 智能对话助手

系统功能：
1. 通过自然语言管理化学分子的SMILES结构式报价记录
2. 支持报价申请录入、查询、更新和删除操作
3. 提供SMILES精确检索和相似度检索功能
4. 批量导入Excel报价数据

核心特性：
- SMILES结构式自动校验（基于RDKit）
- 流水号唯一性约束
- 两阶段确认（更新/删除操作）
- 智能字段映射和别名支持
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

# 导入SMILES保护器和结果拦截器
from smiles_protector import SMILESProtector
from result_interceptor import create_interceptor
import protected_tools

# 导入Schema Registry
from schema_registry import generate_system_prompt, get_all_tables

# 导入数据提取工具
from data_extractor import extract_data_values

# 导入Msg类（用于构造消息）
from agentscope.message import Msg

load_dotenv()


# 动态生成系统提示词
SYSTEM_PROMPT = generate_system_prompt()


async def main() -> None:
    """主函数：创建化学分子报价管理对话系统"""
    
    # 连接到 AgentScope Studio
    studio_url = os.environ.get("STUDIO_URL", "http://localhost:3000")
    agentscope.init(
        project="chemical-quotation",
        name="quotation-dialog",
        studio_url=studio_url,
    )
    print(f"📡 已连接到 AgentScope Studio: {studio_url}")
    
    # ⭐ 初始化SMILES保护器
    protector = SMILESProtector(debug=False)
    protected_tools.set_protector(protector)
    
    # ⭐ 初始化结果拦截器（双通道输出）
    interceptor = create_interceptor(protector, enable_user_channel=True)
    protected_tools.set_interceptor(interceptor)
    
    print("🛡️  SMILES数据保护已启用")
    print("   ├─ 输入脱敏：SMILES → Token")
    print("   ├─ 用户通道：显示完整数据（包含SMILES）")
    print("   └─ LLM通道：移除SMILES字段（仅看脱敏数据）\n")
    
    # 创建工具集
    toolkit = Toolkit()
    
    # ⭐ 注册保护层工具（而不是直接注册Tool中的函数）
    toolkit.register_tool_function(protected_tools.insert_record)
    toolkit.register_tool_function(protected_tools.query_records)
    toolkit.register_tool_function(protected_tools.update_record)
    toolkit.register_tool_function(protected_tools.delete_records)
    toolkit.register_tool_function(protected_tools.get_table_schema)
    toolkit.register_tool_function(protected_tools.insert_from_excel)
    
    # 注册数据提取辅助工具
    toolkit.register_tool_function(extract_data_values)
    
    # 创建智能体
    agent = ReActAgent(
        name="化学分子报价助手",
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
    
    print("=" * 80)
    print("🧪 化学分子报价管理系统 - 智能对话助手")
    print("=" * 80)
    print("系统说明：专业的化学分子报价管理系统，支持SMILES结构式录入和智能检索")
    print()
    print("📋 业务场景：")
    print("  • 管理化学分子的SMILES结构式报价申请")
    print("  • 记录申请报价人和报价金额信息")
    print("  • 跟踪报价成单状态和时间记录")
    print()
    print("💡 支持的操作：")
    print("  📝 新增报价：'流水号1001，CCO，张三，2024-01-15 10:30:00，金额10000'")
    print("              或：'插入报价：流水号1001，SMILES是CCO，申请人张三，时间2024-01-15 10:30:00，金额10000'")
    print("  🔍 查询报价：'查询CCO的报价' / '查找张三的报价记录' / '流水号1001相关'")
    print("  ✏️ 更新状态：'把流水号1001改为成单' / 'CCO 张三 成交' / '更新报价金额为15000'")
    print("  🗑️ 删除记录：'删除流水号1001的记录' / '删除CCO的未成单记录'")
    print("  📊 批量导入：'从quotation_data.xlsx文件批量导入报价'")
    print()
    print("🚨 重要提示：")
    print("  • 流水号必须唯一，重复会报错")
    print("  • SMILES格式区分大小写（如：CCO表示乙醇，cco无效）")
    print("  • 必填字段：流水号、SMILES、申请人、申请时间")
    print("  • 更新和删除操作需要二次确认")
    print()
    print("输入 'exit' 退出系统")
    print("=" * 80)
    print()
    
    # 对话循环
    msg = None
    while True:
        msg = await user(msg)
        user_input = msg.get_text_content()
        
        if user_input.lower() == "exit":
            print("\n👋 再见！")
            break
        
        # ⭐ 输入脱敏：将用户输入的SMILES替换为Token
        masked_input, detected = protector.mask_input(user_input)
        
        if detected:
            print(f"✅ 已保护 {len(detected)} 个SMILES数据")
            for item in detected:
                print(f"   {item['original'][:20]}... → {item['token']}")
            print()
        
        # ⭐ 使用脱敏后的输入构造消息传递给Agent
        masked_msg = Msg(name="用户", content=masked_input, role="user")
        msg = await agent(masked_msg)


if __name__ == "__main__":
    asyncio.run(main())
