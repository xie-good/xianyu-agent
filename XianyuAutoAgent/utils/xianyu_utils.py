import json
import os
import time
import random
import hashlib
import base64
import re
from typing import Any, Dict

import msgpack


def env_path() -> str:
    """.env 的绝对路径

    Docker 下 .env 挂在 /app/config/ 而不是工作目录——单文件 bind mount
    绑的是 inode，而续期 Cookie 时的 os.replace 会换掉 inode，导致宿主和
    容器互相看不到对方的写入。所以容器里改挂父目录并用 DOTENV_PATH 指过去。
    """
    return os.getenv("DOTENV_PATH") or os.path.join(os.getcwd(), ".env")


_SENSITIVE_KEYS = re.compile(
    r'(?i)(accessToken|token|sid|cookie|sgcookie|unb|_m_h5_tk\w*|havana\w*|'
    r'apiKey|api_key|password|secret|sign)'
)


def redact(obj: Any, max_len: int = 200) -> str:
    """把对象转成可安全写进日志的字符串。

    凭据字段的值替换成 ***，其余内容截断。日志会落盘、会被贴进工单和聊天，
    所以任何来自认证接口的响应都必须先过这里再进 logger。
    """
    def _walk(node):
        if isinstance(node, dict):
            return {
                k: ("***" if _SENSITIVE_KEYS.search(str(k)) else _walk(v))
                for k, v in node.items()
            }
        if isinstance(node, (list, tuple)):
            return [_walk(x) for x in node]
        return node

    try:
        cleaned = _walk(obj)
        text = cleaned if isinstance(cleaned, str) else json.dumps(cleaned, ensure_ascii=False)
    except Exception:
        text = str(obj)

    # 兜底：即使结构没命中关键字，也拦住裸露的长 token 串
    text = re.sub(r'\b[A-Za-z0-9_\-]{32,}\b', '***', text)
    return text[:max_len] + ("..." if len(text) > max_len else "")


def trans_cookies(cookies_str: str) -> Dict[str, str]:
    """解析cookie字符串为字典"""
    cookies = {}
    for cookie in cookies_str.split("; "):
        try:
            parts = cookie.split('=', 1)
            if len(parts) == 2:
                cookies[parts[0]] = parts[1]
        except:
            continue
    return cookies


def generate_mid() -> str:
    """生成mid"""
    random_part = int(1000 * random.random())
    timestamp = int(time.time() * 1000)
    return f"{random_part}{timestamp} 0"


def generate_uuid() -> str:
    """生成uuid"""
    timestamp = int(time.time() * 1000)
    return f"-{timestamp}1"


def generate_device_id(user_id: str) -> str:
    """生成设备ID"""
    # 字符集
    chars = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
    result = []

    for i in range(36):
        if i in [8, 13, 18, 23]:
            result.append("-")
        elif i == 14:
            result.append("4")
        else:
            if i == 19:
                # 对于位置19，需要特殊处理
                rand_val = int(16 * random.random())
                result.append(chars[(rand_val & 0x3) | 0x8])
            else:
                rand_val = int(16 * random.random())
                result.append(chars[rand_val])

    return ''.join(result) + "-" + user_id


def generate_sign(t: str, token: str, data: str) -> str:
    """生成签名"""
    app_key = "34839810"
    msg = f"{token}&{t}&{app_key}&{data}"

    # 使用MD5生成签名
    md5_hash = hashlib.md5()
    md5_hash.update(msg.encode('utf-8'))
    return md5_hash.hexdigest()


# 预编译：剔除base64字符集之外的字符
_B64_INVALID = re.compile(rb'[^A-Za-z0-9+/=]')


def _b64decode_loose(data: str) -> bytes:
    """容错的base64解码：剔除非法字符并按需补齐padding"""
    raw = _B64_INVALID.sub(b'', data.encode('ascii', 'ignore'))
    return base64.b64decode(raw + b'=' * (-len(raw) % 4))


def _json_default(obj: Any) -> Any:
    """JSON序列化兜底：msgpack的bin类型会解出bytes"""
    if isinstance(obj, bytes):
        try:
            return obj.decode('utf-8')
        except UnicodeDecodeError:
            return base64.b64encode(obj).decode('ascii')
    if hasattr(obj, '__dict__'):
        return obj.__dict__
    return str(obj)


def _str_keys(d: dict) -> dict:
    """把map的非字符串key转成字符串

    旧实现走的是 decrypt() -> json.dumps -> json.loads，JSON的key只能是字符串，
    所以整数key经过这一轮往返后必然变成str，main.py 里 message["1"] 才取得到值。
    decrypt_to_obj 绕开了JSON往返，需要在这里补上同样的转换，
    否则整数key会原样漏出，取值失败且不报错（表现为静默不回复）。
    """
    return {(k if isinstance(k, str) else str(k)): v for k, v in d.items()}


def decrypt_to_obj(data: str) -> Any:
    """解密同步包数据并返回Python对象

    按 base64 -> MessagePack 解析；MessagePack失败时依次退化为utf-8文本、hex表示。
    """
    try:
        decoded = _b64decode_loose(data)
    except Exception as e:
        return {"error": f"Base64 decode failed: {e}", "raw_data": data}

    try:
        return msgpack.unpackb(
            decoded, raw=False, strict_map_key=False, object_hook=_str_keys
        )
    except msgpack.ExtraData as e:
        # 与原解码器行为一致：只取第一个值，忽略尾部多余字节
        return e.unpacked
    except Exception as e:
        try:
            return {"text": decoded.decode('utf-8')}
        except UnicodeDecodeError:
            return {"hex": decoded.hex(), "error": f"Decode failed: {e}"}


def decrypt(data: str) -> str:
    """decrypt_to_obj 的JSON字符串包装，保留旧调用方式"""
    return json.dumps(decrypt_to_obj(data), ensure_ascii=False, default=_json_default)
