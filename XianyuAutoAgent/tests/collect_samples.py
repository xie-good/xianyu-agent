"""采集真实加密报文样本

用法：
    python tests/collect_samples.py

会以正常方式连上闲鱼 WebSocket，把每条走加密分支的 sync_data["data"]
原样追加写入 tests/samples.txt（一行一条 base64 串），不做任何解析。
按 Ctrl+C 停止。收够几十条即可。

注意：samples.txt 含真实会话内容，已加入 .gitignore，不要提交。
"""
import asyncio
import base64
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
from loguru import logger

from main import XianyuLive

SAMPLE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "samples.txt")


def _is_plain_json(data: str) -> bool:
    """与 main.py 一致的判断：能直接 base64->utf8->json 的不算加密报文"""
    try:
        json.loads(base64.b64decode(data).decode("utf-8"))
        return True
    except Exception:
        return False


class SampleCollector(XianyuLive):
    """复用登录/心跳逻辑，只把加密报文落盘，不做业务处理"""

    def __init__(self, cookies_str):
        super().__init__(cookies_str)
        self.count = 0

    async def handle_message(self, message_data, websocket):
        try:
            if not self.is_sync_package(message_data):
                return
            sync_data = message_data["body"]["syncPushPackage"]["data"][0]
            if "data" not in sync_data:
                return
            data = sync_data["data"]
            if _is_plain_json(data):
                return

            with open(SAMPLE_FILE, "a", encoding="utf-8") as f:
                f.write(data + "\n")
            self.count += 1
            logger.info(f"已采集 {self.count} 条加密样本 -> {SAMPLE_FILE}")
        except Exception as e:
            logger.error(f"采集失败: {e}")


async def main():
    load_dotenv()
    cookies_str = os.getenv("COOKIES_STR")
    if not cookies_str:
        print("请先在 .env 填写 COOKIES_STR")
        sys.exit(1)
    collector = SampleCollector(cookies_str)
    logger.info("开始采集，收到消息即写入。给自己的商品发几条消息、下个单，覆盖多种消息类型。Ctrl+C 停止。")
    await collector.main()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n采集结束")
