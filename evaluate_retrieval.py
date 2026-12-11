"""使用固定问题检查检索结果，不调用 DeepSeek。"""

import json
from pathlib import Path

from vector_search import MIN_SCORE, search_vector_knowledge


def run():
    cases_path = Path(__file__).with_name("retrieval_cases.json")
    cases = json.loads(cases_path.read_text(encoding="utf-8"))
    relevant_count = 0
    top1_hits = 0
    top2_hits = 0
    unrelated_count = 0
    rejected_count = 0

    for case in cases:
        results = search_vector_knowledge(case["query"])
        ids = [result["id"] for result in results]
        expected = case["expected_id"]
        if expected is None:
            unrelated_count += 1
            passed = not results
            rejected_count += int(passed)
        else:
            relevant_count += 1
            passed = bool(ids) and ids[0] == expected
            top1_hits += int(passed)
            top2_hits += int(expected in ids)
        print("通过" if passed else "待检查", case["query"])
        print("  期望：", expected, "实际：", ids)
        print("  分数：", [round(result["score"], 3) for result in results])

    print(f"\n当前阈值：{MIN_SCORE}")
    print(f"相关问题第一名正确：{top1_hits}/{relevant_count}")
    print(f"相关问题前两名包含目标：{top2_hits}/{relevant_count}")
    print(f"无关问题返回空结果：{rejected_count}/{unrelated_count}")


if __name__ == "__main__":
    run()
