"""比对新旧解码器：结果一致性 + 性能

用法：
    python tests/compare_decoders.py                # 用 tests/samples.txt
    python tests/compare_decoders.py path/to/file   # 指定样本文件

样本文件格式：一行一条 base64 加密串（collect_samples.py 的输出）。
无样本文件时会用合成数据自检，但合成数据无法验证真实 map key 类型。
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import msgpack

from utils.xianyu_utils import decrypt, decrypt_to_obj
from tests._legacy_decoder import legacy_decrypt

SAMPLE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "samples.txt")


def load_samples(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [line.strip() for line in f if line.strip()]


def synth_samples():
    """合成样本：覆盖常见格式，用于无真实数据时的基本自检"""
    import base64
    cases = [
        {"1": "123456@goofish", "3": {"redReminder": "等待买家付款"}},
        {"1": "abc", "2": [1, 2, 3], "3": {"nested": {"deep": True}}},
        {"1": None, "2": -1, "3": 3.14, "4": False},
        {str(i): "x" * 40 for i in range(20)},          # map 16 边界
        {"1": {"10": [{"a": 1}, {"b": [1, 2]}]}},
        [1, "two", None, {"k": "v"}],
        {"bin": b"\x00\x01\xff"},                        # bin 类型
        {"big": 2 ** 40, "neg": -(2 ** 40)},
    ]
    return [base64.b64encode(msgpack.packb(c)).decode() for c in cases]


def key_types(obj, acc=None):
    """收集所有 map key 的类型名，用于确认 int/str key 问题"""
    acc = acc if acc is not None else set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            acc.add(type(k).__name__)
            key_types(v, acc)
    elif isinstance(obj, list):
        for v in obj:
            key_types(v, acc)
    return acc


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else SAMPLE_FILE
    samples = load_samples(path)
    real = bool(samples)
    if not real:
        print(f"未找到样本文件 {path}，改用合成数据自检")
        print("!! 合成数据无法验证真实报文的 map key 类型，请用 collect_samples.py 采集真实数据\n")
        samples = synth_samples()
    else:
        print(f"载入 {len(samples)} 条真实样本: {path}\n")

    # 一致性
    mismatch = []
    all_key_types = set()
    for i, s in enumerate(samples):
        old = legacy_decrypt(s)
        new = decrypt(s)
        obj = decrypt_to_obj(s)
        all_key_types |= key_types(obj)
        if old != new:
            # 再比对象层，排除纯键序差异
            try:
                same = json.loads(old) == json.loads(new)
            except Exception:
                same = False
            if not same:
                mismatch.append((i, s[:60], old[:200], new[:200]))

    print(f"一致性: {len(samples) - len(mismatch)}/{len(samples)} 通过")
    for i, src, old, new in mismatch[:5]:
        print(f"\n  [#{i}] 输入: {src}...")
        print(f"    旧: {old}")
        print(f"    新: {new}")
    if len(mismatch) > 5:
        print(f"\n  ...还有 {len(mismatch) - 5} 条不一致")

    print(f"\nmap key 类型: {sorted(all_key_types) or '(无 map)'}")
    if "int" in all_key_types:
        print("  !! 出现 int key —— main.py 里 message['3'] 会 KeyError，需要改成 message[3]")
    elif "str" in all_key_types:
        print("  OK: 全部为 str key，main.py 的 message['3'] 取法安全")

    # 性能
    rounds = max(1, 2000 // len(samples))
    t0 = time.perf_counter()
    for _ in range(rounds):
        for s in samples:
            legacy_decrypt(s)
    t_old = time.perf_counter() - t0

    t0 = time.perf_counter()
    for _ in range(rounds):
        for s in samples:
            decrypt_to_obj(s)
    t_new = time.perf_counter() - t0

    n = rounds * len(samples)
    print(f"\n性能 ({n} 次解码)")
    print(f"  旧 legacy_decrypt : {t_old * 1000:8.1f} ms  ({t_old / n * 1e6:7.1f} us/条)")
    print(f"  新 decrypt_to_obj : {t_new * 1000:8.1f} ms  ({t_new / n * 1e6:7.1f} us/条)")
    if t_new > 0:
        print(f"  提速: {t_old / t_new:.1f}x")

    if mismatch:
        sys.exit(1)


if __name__ == "__main__":
    main()
