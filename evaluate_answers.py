"""对运行中的网页服务逐题请求，保存回答；最终正确性需人工复核。"""

import json
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path


def run():
    folder = Path(__file__).parent
    reports = folder / "evaluation_results"
    reports.mkdir(exist_ok=True)
    output = reports / (datetime.now().strftime("%Y%m%d-%H%M%S-%f") + ".json")
    cases = json.loads((folder / "answer_cases.json").read_text(encoding="utf-8"))
    print("将向本机 8001 服务发送 6 个独立问题，产生 DeepSeek API 用量；只生成草稿，不确认工单。")
    results = []
    # 本机请求直接连接，避免环境代理转发 localhost。
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open("http://127.0.0.1:8001/", timeout=10) as response:
            response.read(1)
    except (urllib.error.URLError, TimeoutError) as error:
        print("无法连接网页服务：", error)
        print("请先在另一个终端启动 web_app:app（8001 端口），再运行评测。")
        return
    for case in cases:
        record = {**case, "manual_review": "待人工复核"}
        payload = {"messages": [{"role": "user", "content": case["question"]}]}
        request = urllib.request.Request(
            "http://127.0.0.1:8001/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with opener.open(request, timeout=360) as response:
                data = json.load(response)
            tools = [item["tool"] for item in data["trace"]]
            expected_tool = case["expected_tool"]
            tool_pass = expected_tool in tools if expected_tool else not tools
            text_pass = all(text in data["answer"] for text in case["expected_text"])
            record.update({"response": data, "tool_check": tool_pass, "text_check": text_pass})
            print("规则检查通过" if tool_pass and text_pass else "规则检查待检查", case["question"], flush=True)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
            record["error"] = str(error)
            print("请求失败", case["question"], "原因：", error, flush=True)
        results.append(record)
        # 每题后落盘，运行中断时保留已完成结果。
        output.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print("报告：", output)
    print("规则匹配只辅助检查，请对照每题 review 阅读实际回答和工具参数。")


if __name__ == "__main__":
    run()
