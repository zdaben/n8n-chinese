#!/usr/bin/env python3
"""
自动比对官方 en.json 并为 zh-CN.json 补齐缺失的词条
支持直接调用 Google AI Studio / DeepSeek / OpenAI API 批量自动翻译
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
INTER_BATCH_SLEEP = 1.5


def build_prompt(texts_dict):
    """Build incremental translation prompt for missing locale entries."""
    return f"""你是一个专业的前端国际化翻译助手。请将以下 n8n 工作流软件的前端 JSON 英文词条翻译成简体中文。
要求：
1. 严禁修改或遗漏任何变量占位符，如 {{time}}、{{name}}、{{count}}、{{0}} 等必须原样保留。
2. 保持专业术语（Workflow -> 工作流，Node -> 节点，Credentials -> 凭据，Execution -> 执行，Canvas -> 画布，Insights -> 洞察与指标）。
3. 只返回严格合法的 JSON 格式字典: {{ "key": "翻译后的中文" }}，不要输出任何 Markdown 标记或多余文字。

待翻译 JSON:
{json.dumps(texts_dict, ensure_ascii=False)}
"""


def main():
    parser = argparse.ArgumentParser(description="增量自动翻译 n8n zh-CN 词条")
    parser.add_argument("--en-file", default=os.getenv("EN_JSON_PATH"), help="本地官方 en.json 路径")
    args = parser.parse_args()

    if not os.path.exists(ZH_FILE):
        print(f"❌ 未找到本地字典: {ZH_FILE}", flush=True)
        sys.exit(1)

    with open(ZH_FILE, "r", encoding="utf-8") as f:
        zh_data = json.load(f)

    en_data = fetch_official_en(args.en_file)
    missing = {k: en_data[k] for k in en_data if k not in zh_data}

    print(f"📊 官方有效词条: {len(en_data)} | 本地已有: {len(zh_data)}", flush=True)
    print(f"🔍 待补全缺失词条: {len(missing)}", flush=True)

    if not missing:
        print("🎉 恭喜！当前翻译覆盖率已是 100%，无缺失词条！", flush=True)
        return

    api_key, api_base, model = resolve_ai_provider()

    items = list(missing.items())
    total_batches = (len(items) + BATCH_SIZE - 1) // BATCH_SIZE

    print(f"🤖 开始极速增量翻译 (共 {total_batches} 批)...", flush=True)
    success_count = 0

    for i in range(0, len(items), BATCH_SIZE):
        chunk = dict(items[i:i + BATCH_SIZE])
        batch_idx = i // BATCH_SIZE + 1
        print(f"  -> [批次 {batch_idx}/{total_batches}] 正在翻译 {len(chunk)} 个词条...", flush=True)

        translated_chunk = translate_batch_with_retry(
            build_prompt(chunk),
            api_key,
            api_base,
            model,
            batch_idx,
        )
        if translated_chunk is not None:
            zh_data.update(translated_chunk)
            success_count += len(translated_chunk)
            print(f"     ✅ 批次 {batch_idx} 完成 ({len(translated_chunk)} 条)", flush=True)
        else:
            print(f"     ❌ 批次 {batch_idx} 失败，跳过该批", flush=True)

        if batch_idx < total_batches:
            time.sleep(INTER_BATCH_SLEEP)

    with open(ZH_FILE, "w", encoding="utf-8") as f:
        json.dump(zh_data, f, ensure_ascii=False, indent=2)

    print(f"\n💾 字典增量更新完成！本次新增: {success_count} 条，总有效词条数: {len(zh_data)}", flush=True)


if __name__ == "__main__":
    main()
