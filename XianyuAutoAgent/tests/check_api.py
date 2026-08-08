"""API 连通性自检：验证 API_KEY / MODEL_BASE_URL / MODEL_NAME 是否真的可用

用法：
    python tests/check_api.py

_verify_env.py 只能查配置项"有没有填"，查不了"有没有效"。
这个脚本直接发一个最小请求，几秒钟确认 key 和模型名是否正确。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

api_key = os.getenv("API_KEY", "")
base_url = os.getenv("MODEL_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
model_name = os.getenv("MODEL_NAME", "qwen-max")

print("=" * 50)
print("API 连通性自检")
print("=" * 50)
print(f"  BASE_URL : {base_url}")
print(f"  MODEL    : {model_name}")
print(f"  API_KEY  : {api_key[:8]}...{api_key[-4:]}" if len(api_key) > 12 else f"  API_KEY  : {api_key}")
print()

client = OpenAI(api_key=api_key, base_url=base_url)

# 1. 列出可用模型（部分服务商不支持该接口，失败不致命）
print("[1/2] 拉取可用模型列表")
available = []
try:
    available = sorted(m.id for m in client.models.list().data)
    print(f"  可用模型 ({len(available)} 个): {', '.join(available)}")
    if model_name in available:
        print(f"  OK: '{model_name}' 在列表中")
    else:
        print(f"  !! '{model_name}' 不在列表中 —— 请从上面挑一个填进 .env 的 MODEL_NAME")
except Exception as e:
    print(f"  (跳过) 该服务商不支持 models.list 或调用失败: {e}")

# 2. 发一个最小对话请求
print("\n[2/2] 发送测试请求")
try:
    resp = client.chat.completions.create(
        model=model_name,
        messages=[{"role": "user", "content": "回复两个字：正常"}],
        max_tokens=10,
    )
    print(f"  模型回复: {resp.choices[0].message.content!r}")
    print("  OK: API 完全可用")
except Exception as e:
    print(f"  !! 调用失败: {type(e).__name__}: {e}")
    print()
    msg = str(e).lower()
    if "authentication" in msg or "401" in msg or "invalid api key" in msg:
        print("  → API_KEY 无效，请检查 .env 中的 API_KEY")
    elif "model" in msg and ("not found" in msg or "not exist" in msg or "404" in msg):
        print("  → 模型名不存在，请检查 .env 中的 MODEL_NAME")
        if available:
            print(f"    可选: {', '.join(available)}")
    elif "insufficient" in msg or "balance" in msg or "quota" in msg:
        print("  → 账户余额不足或配额用尽")
    else:
        print("  → 检查 MODEL_BASE_URL 是否正确，以及网络是否可达")
    sys.exit(1)

print("\n" + "=" * 50)
print("API 就绪")
print("=" * 50)
