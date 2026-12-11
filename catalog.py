"""虚构台灯目录，以及供导购工具使用的结构化筛选。"""

from contextlib import closing

from pydantic import BaseModel, Field, ValidationError


def initialize_catalog(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS products (
            id TEXT PRIMARY KEY, name TEXT NOT NULL, price_yuan INTEGER NOT NULL,
            stock INTEGER NOT NULL, warmth_min_k INTEGER NOT NULL,
            warmth_max_k INTEGER NOT NULL, brightness_levels INTEGER NOT NULL,
            timer_minutes INTEGER NOT NULL, reading INTEGER NOT NULL
        )
    """)
    connection.executemany(
        "INSERT OR IGNORE INTO products VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            ("L01", "演示智能台灯", 129, 8, 3000, 5000, 3, 0, 1),
            ("L02", "暖读台灯", 179, 6, 2700, 5000, 5, 30, 1),
            ("L03", "便携夜灯", 59, 11, 2700, 2700, 2, 15, 0),
            ("L04", "晨光阅读灯", 109, 4, 4000, 5000, 3, 0, 1),
            ("L05", "长臂阅读灯", 229, 5, 3000, 5500, 5, 45, 1),
            ("L06", "夹式阅读灯", 89, 0, 3000, 4500, 3, 0, 1),
            ("L07", "双区工作灯", 289, 3, 3000, 6000, 6, 60, 1),
            ("L08", "暖光氛围灯", 99, 9, 2700, 3000, 3, 30, 0),
            ("L09", "简约书桌灯", 149, 7, 4000, 5500, 4, 0, 1),
            ("L10", "可折叠读写灯", 219, 4, 3000, 5000, 4, 30, 1),
        ],
    )


class ProductSearch(BaseModel):
    max_price_yuan: int | None = Field(default=None, ge=0)
    reading: bool = False
    warm_light: bool = False
    timer: bool = False
    limit: int = Field(default=3, ge=1, le=10)


PRODUCT_TOOLS = [
    {"type": "function", "function": {
        "name": "search_products",
        "description": "筛选有库存的虚构台灯。录入用户明确的预算、阅读、暖光或定时要求。",
        "parameters": ProductSearch.model_json_schema(),
    }},
    {"type": "function", "function": {
        "name": "compare_previous_products",
        "description": "核对上一轮展示商品的规格。比较两款时省略 position，询问第几款时填从 1 开始的序号。",
        "parameters": {"type": "object", "properties": {
            "position": {"type": "integer", "minimum": 1}
        }},
    }},
]


class PreviousProducts(BaseModel):
    position: int | None = Field(default=None, ge=1)


def query_products(connection_factory, name, arguments, previous_ids):
    try:
        if name == "search_products":
            search = ProductSearch.model_validate_json(arguments)
            with closing(connection_factory()) as connection:
                rows = connection.execute("""
                    SELECT * FROM products WHERE stock > 0
                    AND (? IS NULL OR price_yuan <= ?)
                    AND (NOT ? OR reading = 1)
                    AND (NOT ? OR warmth_min_k <= 3000)
                    AND (NOT ? OR timer_minutes > 0)
                    ORDER BY price_yuan, id LIMIT ?
                """, (search.max_price_yuan, search.max_price_yuan, search.reading,
                      search.warm_light, search.timer, search.limit)).fetchall()
        else:
            position = PreviousProducts.model_validate_json(arguments).position
            if not previous_ids or (position is not None and position > len(previous_ids)):
                return {"error": "上一轮展示中没有对应商品，请重新搜索或说明要比较哪款。"}
            ids = previous_ids if position is None else [previous_ids[position - 1]]
            with closing(connection_factory()) as connection:
                placeholders = ", ".join("?" for _ in ids)
                found = connection.execute(f"SELECT * FROM products WHERE id IN ({placeholders})", ids)
                by_id = {row["id"]: row for row in found}
                rows = [by_id[product_id] for product_id in ids if product_id in by_id]
    except ValidationError:
        return {"error": "商品工具参数无效。"}
    return {"products": [dict(row) for row in rows]}
