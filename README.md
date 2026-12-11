# 台灯选购与售后助手

本机演示项目，支持订单与工单查询、BGE 中文向量检索、DeepSeek 工具调用，以及用户确认后创建售后工单。全部产品和政策为虚构演示数据，当前接口尚未实现用户身份验证。

## 首次运行（Windows PowerShell）

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-vector.txt
$env:DEEPSEEK_API_KEY = [System.Net.NetworkCredential]::new('', (Read-Host "输入 DeepSeek API 密钥" -AsSecureString)).Password
.\.venv\Scripts\python.exe -m uvicorn web_app:app --host 127.0.0.1 --port 8001
```

打开 http://127.0.0.1:8001 。首次知识检索会下载向量模型，需要网络和充足磁盘空间。调用 DeepSeek 产生 API 用量。数据库在首次启动时自动初始化。此项目用于本机演示。

## 网页版运行与验收

在项目目录打开 PowerShell。使用项目虚拟环境，密钥从 DEEPSEEK_API_KEY 环境变量读取。

```powershell
.\.venv\Scripts\python.exe -m uvicorn web_app:app --host 127.0.0.1 --port 8001
```

打开 http://127.0.0.1:8001 。修改 Python 代码后重启服务，修改页面后刷新浏览器。向量模型在进程内缓存，修改资料后重启以重新生成向量。

可以在同一次对话中依次验收导购和售后。

1. 输入“推荐两款 200 元以内、适合夜间阅读且可以调暖光的台灯”。应展示演示智能台灯（129 元）和暖读台灯（179 元）。
2. 输入“第二款能定时吗？”。应回答暖读台灯支持 30 分钟定时。
3. 输入“查订单 A102 的台灯说明书，我想调亮度”。应引用演示台灯说明书，并说明短按亮度键可在三档之间切换。
4. 输入“推荐一款 10 元以内的阅读台灯”。应提示没有匹配的在库商品。

首次启动会在 SQLite 中导入 10 款虚构商品。导购工具从目录读取价格、库存和规格，售后知识工具从知识库查找使用说明。

1. 输入“帮我查订单 A102”，核对产品、状态和演示物流单号。
2. 输入“演示智能台灯亮得刺眼怎么调”，核对亮度资料及来源。
3. 输入“订单 A102 的台灯插上电源后无法亮起，请帮我创建报修工单”，核对待确认卡片。
4. 点击确认，记录返回的工单编号，再询问该工单状态。
5. 对同一草稿重复确认应返回同一张工单。不同草稿分别代表独立申请。

聊天历史在页面内存中，刷新后清空。正式工单和草稿保存在 SQLite 中。原始 POST /tickets 接口仍直接创建工单，草稿确认的重复提交保护作用于 /ticket-drafts/{draft_id}/confirm。

## 检索评测

```powershell
.\.venv\Scripts\python.exe evaluate_retrieval.py
```

固定问题保存在 retrieval_cases.json，统计第一名正确、前两名包含目标、无关问题返回空结果。阈值 0.4 是当前样例的实验设置。此脚本评测检索，不调用 DeepSeek，也不评测最终回答正确性。

## 启动

在本目录打开 PowerShell，逐行运行。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn main:app --reload --host 127.0.0.1
```

打开 http://127.0.0.1:8000/docs ，展开接口，点击 Try it out，填参数并 Execute。

1. 用 GET /orders/{order_id} 查询 A102，观察产品和订单状态。
2. 用同一个接口查询 A999，观察 HTTP 404 和错误内容。
3. 用 POST /tickets 提交下列内容，复制返回的工单 id。
4. 用 GET /tickets/{ticket_id} 查询刚创建的工单。
5. 重启服务后再查询工单，确认数据仍存在。
6. 把 description 改成空字符串，观察 HTTP 422。

```json
{"order_id": "A102", "description": "台灯插上电源后无法亮起"}
```

## 阅读代码

先读 get_order，追踪路径参数怎样进入函数、SQL 怎样读取一行、Python 怎样返回结果。再读 TicketCreate 和 create_ticket，理解请求体校验和数据库写入。最后读 lifespan，理解建表与演示数据的初始化。

HTTP GET 用于读取，POST 用于提交创建请求。SQLite 将数据保存在本目录 after_sales.db。SQL 中的问号是参数占位符，由数据库驱动绑定输入。

## 第一课练习

先完成上述六次请求，然后回答。

- 为什么输入不存在的订单会返回 404？
- 为什么 description 太短会返回 422？是谁检查的？
- orders 和 tickets 为什么要分别建表？order_id 怎样关联它们？
- 数据库查询里的 fetchone 返回什么？dict(order) 做了什么？

动手修改：给订单增加一个演示用物流单号字段，并让查询接口返回它。考虑已有数据库怎样增加字段，然后再验证 A101 和 A102。完成后用 Git 查看自己改了哪些行。
