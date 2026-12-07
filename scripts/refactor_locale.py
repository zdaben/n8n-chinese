#!/usr/bin/env python3
"""
全量校对并标准化重构 zh-CN.json 翻译词条
支持直接调用 Google AI Studio / DeepSeek / OpenAI API 批量处理
"""
import argparse
import json
import os
import sys
import time

from ai_translator import (
    ZH_FILE,
    fetch_official_en,
    resolve_ai_provider,
    translate_batch_with_retry,
)

BATCH_SIZE = 100
INTER_BATCH_SLEEP = 2.0


def build_prompt(texts_dict):
    """Build terminology-standardization prompt for full locale proofreading."""
    return f"""你是一个专业的前端国际化翻译专家。请对以下 n8n 自动化软件的前端 JSON 英文词条进行【统一术语标准化翻译与文案润色】。
要求：
1. 严禁修改或遗漏任何变量占位符，如 {{time}}、{{name}}、{{count}}、{{0}}、HTML标签 <b> 等必须100%原样保留。
2. 保持专业规范术语（Workflow -> 工作流，Node -> 节点，Credentials -> 凭据，Execution -> 执行，Canvas -> 画布，Pin Data -> 固定数据，Insights -> 数据洞察，Webhook/API/JSON -> 保留大写）。
3. 只返回严格合法的 JSON 格式字典: {{ "key": "润色后的中文" }}，不要输出任何 Markdown 标记或解释文字。

待翻译 JSON:
{json.dumps(texts_dict, ensure_ascii=False)}
"""


def main():
    parser = argparse.ArgumentParser(description="全量校对重构 n8n zh-CN 词条")
    parser.add_argument("--en-file", default=os.getenv("EN_JSON_PATH"), help="本地官方 en.json 路径")
    args = parser.parse_args()

    if not os.path.exists(ZH_FILE):
        print(f"❌ 未找到本地字典: {ZH_FILE}", flush=True)
        sys.exit(1)

    with open(ZH_FILE, "r", encoding="utf-8") as f:
        zh_data = json.load(f)

    en_data = fetch_official_en(args.en_file)
    items = list(en_data.items())
    total_count = len(items)
    print(f"📊 官方基准有效词条: {total_count} 项，启动全量标准化校对重构...", flush=True)

    api_key, api_base, model = resolve_ai_provider()

    total_batches = (total_count + BATCH_SIZE - 1) // BATCH_SIZE
    print(f"🤖 开始分批全量校对 (共 {total_batches} 批，每批 {BATCH_SIZE} 条)...", flush=True)

    refactored_data = dict(zh_data)
    success_count = 0

    for i in range(0, total_count, BATCH_SIZE):
        chunk = dict(items[i:i + BATCH_SIZE])
        batch_idx = i // BATCH_SIZE + 1
        print(f"  -> [批次 {batch_idx}/{total_batches}] 正在校对重构 {len(chunk)} 个词条...", flush=True)

        translated_chunk = translate_batch_with_retry(
            build_prompt(chunk),
            api_key,
            api_base,
            model,
            batch_idx,
        )
        if translated_chunk is not None:
            refactored_data.update(translated_chunk)
            success_count += len(translated_chunk)
            print(f"     ✅ 批次 {batch_idx} 完成，已处理 {len(translated_chunk)} 条", flush=True)

            # 增量实时写回，保证安全
            with open(ZH_FILE, "w", encoding="utf-8") as f:
                json.dump(refactored_data, f, ensure_ascii=False, indent=2)
        else:
            print(f"     ❌ 批次 {batch_idx} 失败，保留当前原样", flush=True)

        if batch_idx < total_batches:
            time.sleep(INTER_BATCH_SLEEP)

    print(f"\n🎉 全量重构校对完成！成功校对: {success_count}/{total_count} 项！", flush=True)


if __name__ == "__main__":
    main()
