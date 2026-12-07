#!/usr/bin/env python3
"""Shared AI translation helpers for n8n-chinese locale scripts."""

import json
import os
import sys
import time
import urllib.error
import urllib.request

EN_URL = "https://raw.githubusercontent.com/n8n-io/n8n/master/packages/frontend/@n8n/i18n/src/locales/en.json"
ZH_FILE = "languages/zh-CN.json"
DEFAULT_GEMINI_MODEL = "gemma-4-26b-a4b-it"


def fetch_official_en(en_file=None):
    """Load en.json from a local file if provided, otherwise fetch from upstream master."""
    if en_file and os.path.exists(en_file):
        print(f"🔍 正在读取本地官方基准字典: {en_file} ...", flush=True)
        with open(en_file, "r", encoding="utf-8") as f:
            return json.load(f)
    print("🔍 正在拉取官方最新的 en.json 基准字典...", flush=True)
    req = urllib.request.Request(EN_URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def resolve_ai_provider():
    """Select the configured AI provider and model from environment variables."""
    gemini_key = os.getenv("GEMINI_API_KEY")
    deepseek_key = os.getenv("DEEPSEEK_API_KEY")
    openai_key = os.getenv("OPENAI_API_KEY")

    if gemini_key:
        model = os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL
        print(f"🌟 使用 Google AI Studio: {model}", flush=True)
        return gemini_key, "https://generativelanguage.googleapis.com/v1beta/openai", model
    if deepseek_key:
        model = os.getenv("DEEPSEEK_MODEL") or "deepseek-chat"
        print(f"🌟 使用 DeepSeek: {model}", flush=True)
        return deepseek_key, "https://api.deepseek.com/v1", model
    if openai_key:
        model = os.getenv("OPENAI_MODEL") or "gpt-4o-mini"
        print(f"🌟 使用 OpenAI: {model}", flush=True)
        return openai_key, "https://api.openai.com/v1", model

    print("❌ 未检测到任何 API_KEY！", flush=True)
    sys.exit(1)


def strip_markdown_fences(text):
    """Strip optional Markdown code fences from an LLM JSON response."""
    content = text.strip()
    if content.startswith("```json"):
        content = content[7:]
    elif content.startswith("```"):
        content = content[3:]
    if content.endswith("```"):
        content = content[:-3]
    return content.strip()


def call_chat_completion(prompt, api_key, api_base, model, timeout=120):
    """Send a chat completion request and parse the returned JSON dictionary."""
    data = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.1,
    }).encode("utf-8")

    req = urllib.request.Request(
        f"{api_base.rstrip('/')}/chat/completions",
        data=data,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
    )

    with urllib.request.urlopen(req, timeout=timeout) as resp:
        res = json.loads(resp.read().decode("utf-8"))
        content = res["choices"][0]["message"]["content"]
        return json.loads(strip_markdown_fences(content))


def _compute_backoff(exc, attempt):
    """Compute retry wait seconds, using longer backoff for HTTP 429 rate limits."""
    if isinstance(exc, urllib.error.HTTPError) and exc.code == 429:
        retry_after = exc.headers.get("Retry-After") if exc.headers else None
        if retry_after and retry_after.isdigit():
            return max(int(retry_after), 20)
        return min(20 * attempt, 60)
    return 3 * attempt


def translate_batch_with_retry(prompt, api_key, api_base, model, batch_idx, max_attempts=4, timeout=120):
    """Execute a translation batch with rate-limit-aware exponential/linear backoff."""
    for attempt in range(1, max_attempts + 1):
        try:
            return call_chat_completion(prompt, api_key, api_base, model, timeout=timeout)
        except Exception as exc:
            detail = f"HTTP {exc.code}" if isinstance(exc, urllib.error.HTTPError) else str(exc)
            print(f"     ⚠️ 批次 {batch_idx} 第 {attempt} 次重试异常: {detail}", flush=True)
            if attempt >= max_attempts:
                return None
            wait_seconds = _compute_backoff(exc, attempt)
            print(f"     ⏳ 等待 {wait_seconds} 秒后重试...", flush=True)
            time.sleep(wait_seconds)
    return None
