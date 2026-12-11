"""对比关键词检索与本地中文向量检索，首次运行需要下载模型。"""

import json
from functools import lru_cache

from knowledge_search import KNOWLEDGE_PATH, search_knowledge


# 当前少量样例的实验阈值，后续需要用更多问题验证。
MIN_SCORE = 0.4


@lru_cache(maxsize=1)
def load_vector_index():
    from sentence_transformers import SentenceTransformer

    documents = json.loads(KNOWLEDGE_PATH.read_text(encoding="utf-8"))
    print("正在加载中文向量模型，首次运行需要下载……", flush=True)
    model = SentenceTransformer("BAAI/bge-small-zh-v1.5", device="cpu")
    texts = [document["content"] for document in documents]
    document_vectors = model.encode(texts, normalize_embeddings=True)
    print("资料向量形状：", document_vectors.shape)
    return model, documents, document_vectors


def search_vector_knowledge(query: str):
    if not query.strip():
        return []
    model, documents, document_vectors = load_vector_index()
    query_vector = model.encode(
        "为这个句子生成表示以用于检索相关文章：" + query,
        normalize_embeddings=True,
    )
    # 向量已归一化，点积等于余弦相似度。
    scores = document_vectors @ query_vector
    ranked_indices = scores.argsort()[::-1][:2]
    results = []
    for index in ranked_indices:
        if scores[index] < MIN_SCORE:
            continue
        results.append({
            "id": documents[index]["id"],
            "source": documents[index]["source"],
            "content": documents[index]["content"],
            "score": float(scores[index]),
        })
    return results


def run():
    load_vector_index()
    while True:
        question = input("问题（exit 退出）：").strip()
        if question.lower() == "exit":
            break
        if not question:
            continue
        print("关键词检索：")
        print(json.dumps(search_knowledge(question), ensure_ascii=False, indent=2))

        results = search_vector_knowledge(question)
        print(f"向量检索候选（最低分数：{MIN_SCORE}）：")
        print(json.dumps(results, ensure_ascii=False, indent=2))
        if not results:
            print("没有候选资料达到当前阈值，无法从本次检索结果确认答案。")


if __name__ == "__main__":
    run()
