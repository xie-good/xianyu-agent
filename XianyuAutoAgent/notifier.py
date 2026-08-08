"""飞书群机器人告警推送

设计约束：
1. 永不抛异常——告警是辅助功能，飞书接口抖动不能让机器人挂掉
2. 未配置 webhook 时静默禁用，不影响没配飞书的用户
3. 同类告警有最小间隔，避免网络抖动时刷屏
4. 同步实现（requests），调用点均为低频事件，阻塞代价可接受
"""
import os
import time
from typing import Dict, Optional

import requests
from loguru import logger

# 卡片主题色：飞书 interactive 卡片支持的预设值
_TEMPLATE_BY_LEVEL = {
    "error": "red",
    "warning": "orange",
    "info": "blue",
}


class FeishuNotifier:
    """飞书群自定义机器人推送器

    用法：
        notifier = FeishuNotifier()          # 从环境变量读 FEISHU_WEBHOOK_URL
        notifier.send("Cookie已失效", {"账号": "xxx"}, level="error")

    未配置 FEISHU_WEBHOOK_URL 时所有 send 调用直接返回，不报错。
    """

    def __init__(self, webhook_url: Optional[str] = None, timeout: int = 3):
        self.url = webhook_url if webhook_url is not None else os.getenv("FEISHU_WEBHOOK_URL", "")
        self.timeout = timeout
        # key -> 上次发送时间戳，用于同类告警限流
        self._last_sent: Dict[str, float] = {}

        if not self.url:
            logger.debug("未配置 FEISHU_WEBHOOK_URL，飞书告警已禁用")

    @property
    def enabled(self) -> bool:
        return bool(self.url)

    def send(
        self,
        title: str,
        fields: Optional[Dict[str, str]] = None,
        link: Optional[str] = None,
        level: str = "warning",
        dedup_key: Optional[str] = None,
        min_interval: int = 0,
    ) -> bool:
        """发送一条飞书卡片告警

        Args:
            title: 卡片标题，建议带 emoji
            fields: 键值对，逐行展示在卡片正文
            link: 可选的跳转链接，渲染成卡片底部按钮
            level: error / warning / info，决定卡片颜色
            dedup_key: 限流标识。相同 key 的告警在 min_interval 秒内只发一次。
                       传 None 表示不限流。
            min_interval: 同 key 告警的最小间隔秒数

        Returns:
            True 表示已发出；False 表示被限流、未配置或发送失败。
            调用方通常无需关心返回值——此方法保证不抛异常。
        """
        if not self.url:
            return False

        if dedup_key and min_interval > 0:
            last = self._last_sent.get(dedup_key, 0)
            if time.time() - last < min_interval:
                logger.debug(f"飞书告警[{dedup_key}]在限流窗口内，跳过")
                return False

        try:
            payload = self._build_card(title, fields or {}, link, level)
            resp = requests.post(self.url, json=payload, timeout=self.timeout)

            # 飞书即使 HTTP 200 也可能在 body 里报错
            body = resp.json() if resp.content else {}
            if body.get("code", 0) != 0:
                logger.warning(f"飞书告警被拒绝: {body.get('msg', body)}")
                return False

            if dedup_key:
                self._last_sent[dedup_key] = time.time()
            logger.debug(f"飞书告警已发送: {title}")
            return True

        except Exception as e:
            # 告警失败绝不能影响主流程
            logger.warning(f"飞书告警发送失败: {e}")
            return False

    def _build_card(
        self, title: str, fields: Dict[str, str], link: Optional[str], level: str
    ) -> dict:
        """拼装飞书 interactive 卡片"""
        elements = []

        if fields:
            content = "\n".join(f"**{k}**：{v}" for k, v in fields.items())
            elements.append({"tag": "div", "text": {"tag": "lark_md", "content": content}})

        if link:
            elements.append(
                {
                    "tag": "action",
                    "actions": [
                        {
                            "tag": "button",
                            "text": {"tag": "plain_text", "content": "打开闲鱼"},
                            "url": link,
                            "type": "primary",
                        }
                    ],
                }
            )

        return {
            "msg_type": "interactive",
            "card": {
                "config": {"wide_screen_mode": True},
                "header": {
                    "title": {"tag": "plain_text", "content": title},
                    "template": _TEMPLATE_BY_LEVEL.get(level, "blue"),
                },
                "elements": elements or [{"tag": "div", "text": {"tag": "lark_md", "content": " "}}],
            },
        }
