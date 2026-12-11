import os

import httpx


api_key = os.environ.get("DEEPSEEK_API_KEY")
if not api_key:
    raise SystemExit("当前终端未设置 DEEPSEEK_API_KEY，请先设置密钥。")

print("正在请求 DeepSeek，请稍候……", flush=True)

response = httpx.post(
    "https://api.deepseek.com/chat/completions",
    headers={"Authorization": f"Bearer {api_key}"},
    json={
        "model": "deepseek-flash",
        "messages": [{"role": "user", "content": "请用一句话介绍你自己。"}],
        "stream": False,
    },
    timeout=60,
)
response.raise_for_status()

data = response.json()
answer = data["choices"][0]["message"]["content"]
print("模型回答：", answer)
