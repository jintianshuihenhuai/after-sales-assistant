"""本机网页入口，复用已有接口、模型与检索工具。"""

import json
import os
from contextlib import closing
from uuid import uuid4
from pathlib import Path
from typing import Literal

import httpx
from fastapi import HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from main import app, connect_database, TicketCreate
from order_agent import TOOLS, ask_model, execute_tool, initial_messages
from pydantic import ValidationError
from catalog import PRODUCT_TOOLS, query_products


WEB_TOOLS = TOOLS + PRODUCT_TOOLS + [{
    "type": "function",
    "function": {
        "name": "prepare_ticket",
        "description": "用户明确申请报修或创建工单时，生成待确认草稿。必须先收集订单号和至少五个字符的故障描述。",
        "parameters": {
            "type": "object",
            "properties": {"order_id": {"type": "string"}, "description": {"type": "string"}},
            "required": ["order_id", "description"],
            "additionalProperties": False,
        },
    },
}]


def prepare_ticket(raw_arguments):
    try:
        data = TicketCreate.model_validate_json(raw_arguments)
    except ValidationError:
        return {"error": "需要有效订单号和至少五个字符的故障描述"}
    with closing(connect_database()) as connection, connection:
        order = connection.execute("SELECT id FROM orders WHERE id = ?", (data.order_id,)).fetchone()
        if order is None:
            return {"error": "订单不存在"}
        draft_id = uuid4().hex
        connection.execute(
            "INSERT INTO ticket_drafts (id, order_id, description) VALUES (?, ?, ?)",
            (draft_id, data.order_id, data.description),
        )
    return {"draft_id": draft_id, "order_id": data.order_id,
            "description": data.description, "status": "等待用户点击确认，尚未创建工单"}


@app.post("/ticket-drafts/{draft_id}/confirm")
def confirm_ticket(draft_id: str):
    with closing(connect_database()) as connection, connection:
        # 先取得写锁，让并发确认依次检查同一份草稿。
        connection.execute("BEGIN IMMEDIATE")
        draft = connection.execute("SELECT * FROM ticket_drafts WHERE id = ?", (draft_id,)).fetchone()
        if draft is None:
            raise HTTPException(404, "草稿不存在")
        ticket_id = draft["ticket_id"]
        if ticket_id is None:
            ticket_id = "T" + uuid4().hex
            connection.execute(
                "INSERT INTO tickets (id, order_id, description, status) VALUES (?, ?, ?, ?)",
                (ticket_id, draft["order_id"], draft["description"], "待处理"),
            )
            connection.execute("UPDATE ticket_drafts SET ticket_id = ? WHERE id = ?", (ticket_id, draft_id))
        ticket = connection.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
    return dict(ticket)


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=12000)


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=40)
    previous_product_ids: list[str] = Field(default_factory=list, max_length=10)


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(Path(__file__).with_name("chat.html"))


@app.post("/chat")
def chat(request: ChatRequest):
    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        raise HTTPException(503, "服务端未配置 DeepSeek 密钥")
    if request.messages[-1].role != "user":
        raise HTTPException(422, "最后一条消息必须来自用户")
    messages = initial_messages() + [item.model_dump() for item in request.messages]
    messages[0]["content"] += (
        "你也负责虚构台灯导购。选购调用 search_products，按用户明确的预算和属性传参。"
        "比较上一轮商品或询问第几款时调用 compare_previous_products。"
        "商品按工具返回顺序展示，不要自行重排或添加商品。空结果时说明没有匹配商品。"
        "价格和规格取自商品工具。选购知识、订单商品说明书及使用方法调用 search_knowledge，"
        "用户指定订单时先调用 get_order 确认型号，再用商品名和用户问题检索。"
    )
    messages[0]["content"] += "用户明确要求报修且已提供订单号和故障描述时，优先调用 prepare_ticket，工具会检查订单存在性，无需先查订单或排查资料。缺少信息先追问。草稿必须由用户点击网页确认按钮提交，生成草稿时禁止声称已创建工单。工具调用须通过结构化 tool_calls 返回，正文只写给用户看的文字。"
    trace = []
    products = []
    previous_ids = list(dict.fromkeys(request.previous_product_ids))
    try:
        with httpx.Client(headers={"Authorization": f"Bearer {api_key}"}, timeout=60) as client:
            # 允许查订单后继续检索等连续步骤，并限制每轮请求次数。
            for step in range(5):
                message = ask_model(client, messages, tools=WEB_TOOLS)
                messages.append(message)
                calls = message.get("tool_calls") or []
                if not calls:
                    content = message.get("content") or "模型未返回文字，请重试。"
                    if "DSML" in content:
                        messages.append({"role": "system", "content": "上一条正文包含未执行的工具标记。请通过结构化 tool_calls 调用工具，或用普通中文回答。"})
                        continue
                    if any(item["tool"] == "search_products" and item["result"].get("products") == []
                           for item in trace) and not products:
                        content = "当前没有符合筛选条件的在库台灯。"
                    return {"answer": content, "trace": trace, "products": products}
                for tool in calls:
                    name = tool["function"]["name"]
                    arguments = tool["function"]["arguments"]
                    if name == "prepare_ticket":
                        result = prepare_ticket(arguments)
                    elif name in ("search_products", "compare_previous_products"):
                        result = query_products(connect_database, name, arguments, previous_ids)
                        if name == "search_products" and "products" in result:
                            products = result["products"]
                    else:
                        result = execute_tool(tool)
                    trace.append({"tool": name, "result": result})
                    messages.append({"role": "tool", "tool_call_id": tool["id"],
                                     "content": json.dumps(result, ensure_ascii=False)})
                if any(item["tool"] == "prepare_ticket" and "draft_id" in item["result"] for item in trace):
                    return {"answer": "请核对下方工单草稿，确认后点击提交。", "trace": trace}
            return {"answer": "本轮工具调用未能完成，请补充或简化问题后重试。", "trace": trace}
    except httpx.HTTPStatusError as error:
        raise HTTPException(502, f"模型服务返回 HTTP {error.response.status_code}") from error
    except httpx.RequestError as error:
        raise HTTPException(504, "模型连接失败或超时，请重试") from error
