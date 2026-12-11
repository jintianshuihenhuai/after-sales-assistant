"""第一课：用 HTTP 接口查询订单、创建和查询工单。"""

import sqlite3
from contextlib import asynccontextmanager, closing
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from catalog import initialize_catalog


DATABASE_PATH = Path(__file__).with_name("after_sales.db")


def connect_database():
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


@asynccontextmanager
async def lifespan(app: FastAPI):
    # with connection 负责事务，closing 负责关闭数据库连接。
    with closing(connect_database()) as connection, connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id TEXT PRIMARY KEY,
                product TEXT NOT NULL,
                status TEXT NOT NULL
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS tickets (
                id TEXT PRIMARY KEY,
                order_id TEXT NOT NULL REFERENCES orders(id),
                description TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        # 已有的表不会被 CREATE TABLE IF NOT EXISTS 更新，需要单独增加列。
        connection.execute("""
            CREATE TABLE IF NOT EXISTS ticket_drafts (
                id TEXT PRIMARY KEY,
                order_id TEXT NOT NULL REFERENCES orders(id),
                description TEXT NOT NULL,
                ticket_id TEXT UNIQUE REFERENCES tickets(id)
            )
        """)
        columns = connection.execute("PRAGMA table_info(orders)").fetchall()
        column_names = [column["name"] for column in columns]
        initialize_catalog(connection)
        if "product_id" not in column_names:
            connection.execute("ALTER TABLE orders ADD COLUMN product_id TEXT REFERENCES products(id)")
        if "tracking_number" not in column_names:
            connection.execute("ALTER TABLE orders ADD COLUMN tracking_number TEXT")

        connection.executemany(
            "INSERT OR IGNORE INTO orders (id, product, status) VALUES (?, ?, ?)",
            [("A101", "无线耳机", "已发货"), ("A102", "智能台灯", "已签收")],
        )
        # 只为尚无物流单号的演示订单补充虚构数据。
        connection.executemany(
            "UPDATE orders SET tracking_number = ? WHERE id = ? AND tracking_number IS NULL",
            [("DEMO-A101", "A101"), ("DEMO-A102", "A102")],
        )
        connection.execute("UPDATE orders SET product_id = 'L01' WHERE id = 'A102' AND product_id IS NULL")
    yield


app = FastAPI(title="售后助手学习项目", lifespan=lifespan)


class TicketCreate(BaseModel):
    model_config = {"str_strip_whitespace": True}
    order_id: str = Field(min_length=1, max_length=40)
    description: str = Field(min_length=5, max_length=1000)


@app.get("/orders/{order_id}")
def get_order(order_id: str):
    print(f"查询订单 {order_id}")

    with closing(connect_database()) as connection:
        order = connection.execute(
            "SELECT * FROM orders WHERE id = ?", (order_id,)
        ).fetchone()

    print("查询结果：",dict(order) if order is not None else None)
    
    if order is None:
        raise HTTPException(status_code=404, detail="订单不存在")
    return dict(order)


@app.post("/tickets", status_code=201)
def create_ticket(ticket: TicketCreate):
    ticket_id = "T" + uuid4().hex
    with closing(connect_database()) as connection, connection:
        order = connection.execute(
            "SELECT id FROM orders WHERE id = ?", (ticket.order_id,)
        ).fetchone()
        if order is None:
            raise HTTPException(status_code=404, detail="订单不存在")
        connection.execute(
            "INSERT INTO tickets (id, order_id, description, status) VALUES (?, ?, ?, ?)",
            (ticket_id, ticket.order_id, ticket.description, "待处理"),
        )
        result = connection.execute(
            "SELECT * FROM tickets WHERE id = ?", (ticket_id,)
        ).fetchone()
    return dict(result)


@app.get("/tickets/{ticket_id}")
def get_ticket(ticket_id: str):
    with closing(connect_database()) as connection:
        ticket = connection.execute(
            "SELECT * FROM tickets WHERE id = ?", (ticket_id,)
        ).fetchone()
    if ticket is None:
        raise HTTPException(status_code=404, detail="工单不存在")
    return dict(ticket)
