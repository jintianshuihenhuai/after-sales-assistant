"""第三课第一步：使用人工整理的关键词检索知识段落。"""

import json
from pathlib import Path


KNOWLEDGE_PATH = Path(__file__).with_name("knowledge.json")


def search_knowledge(query: str):
    documents = json.loads(KNOWLEDGE_PATH.read_text(encoding="utf-8"))
    # 统计每个关键词出现在多少段资料中，每段内同一个词只计一次。
    keyword_counts = {}
    for document in documents:
        for word in set(document["keywords"]):
            keyword_counts[word] = keyword_counts.get(word, 0) + 1

    matches = []
    for document in documents:
        matched_keywords = list(dict.fromkeys(
            word for word in document["keywords"] if word in query
        ))
        # 出现在多段资料中的通用词权重更低。
        score = sum(1 / keyword_counts[word] for word in matched_keywords)
        if score > 0:
            matches.append({
                "id": document["id"],
                "source": document["source"],
                "content": document["content"],
                "matched_keywords": matched_keywords,
                "score": score,
            })
    matches.sort(key=lambda item: item["score"], reverse=True)
    return matches[:2]


if __name__ == "__main__":
    question = input("请输入知识库问题：").strip()
    results = search_knowledge(question)
    print(json.dumps(results, ensure_ascii=False, indent=2))
    if not results:
        print("没有匹配到资料。")
