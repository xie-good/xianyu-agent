"""买家消息告警规则

纯函数实现，不做任何 I/O，可直接单元测试：
    from alert_rules import check_buyer_message
    assert check_buyer_message("我要退款", "default", 0) is not None
"""
import os
from dataclasses import dataclass
from typing import Optional

# 负面情绪关键词——买家已经不满，再让 AI 说下去可能激化矛盾
NEGATIVE_KEYWORDS = (
    "骗子", "投诉", "差评", "垃圾", "举报", "不是正品", "假货", "坑人", "退一赔三"
)

# 退款/退货意向——涉及资金，需要人工确认
REFUND_KEYWORDS = (
    "退款", "退货", "不要了", "申请退", "退钱", "取消订单"
)

# 默认议价轮次阈值：超过这么多轮还没成交，说明 AI 谈不拢
DEFAULT_BARGAIN_THRESHOLD = 5


@dataclass(frozen=True)
class Alert:
    """一条待发送的告警

    title 已含 emoji，可直接作为飞书卡片标题。
    dedup_key 用于限流，同一会话的同类告警不重复轰炸。
    """
    title: str
    reason: str
    level: str = "warning"
    dedup_key: Optional[str] = None


def _bargain_threshold() -> int:
    """议价阈值，可用环境变量覆盖"""
    try:
        return int(os.getenv("ALERT_BARGAIN_THRESHOLD", str(DEFAULT_BARGAIN_THRESHOLD)))
    except ValueError:
        return DEFAULT_BARGAIN_THRESHOLD


def check_buyer_message(
    text: str,
    intent: Optional[str] = None,
    bargain_count: int = 0,
    chat_id: Optional[str] = None,
) -> Optional[Alert]:
    """判断买家消息是否需要人工介入

    规则按严重程度排序，命中即返回——一条消息只产生一条告警。

    Args:
        text: 买家发来的消息原文
        intent: XianyuReplyBot 识别出的意图（price / tech / default / no_reply）
        bargain_count: 该会话已议价轮次（应传自增后的值）
        chat_id: 会话 ID，仅用于生成 dedup_key

    Returns:
        需要告警时返回 Alert，否则返回 None
    """
    if not text:
        return None

    suffix = f":{chat_id}" if chat_id else ""

    # 1. 负面情绪——最紧急，买家已经在气头上
    hit = _first_hit(text, NEGATIVE_KEYWORDS)
    if hit:
        return Alert(
            title="😡 买家情绪负面",
            reason=f"消息中出现「{hit}」，建议立即人工接管",
            level="error",
            dedup_key=f"negative{suffix}",
        )

    # 2. 退款意向——涉及资金，AI 无权承诺
    hit = _first_hit(text, REFUND_KEYWORDS)
    if hit:
        return Alert(
            title="💸 买家提到退款",
            reason=f"消息中出现「{hit}」，需人工确认处理",
            level="error",
            dedup_key=f"refund{suffix}",
        )

    # 3. 议价拉锯——AI 谈不下来，人来拍板
    threshold = _bargain_threshold()
    if intent == "price" and bargain_count >= threshold:
        return Alert(
            title="🔁 议价久拖未成交",
            reason=f"已议价 {bargain_count} 轮（阈值 {threshold}），建议人工介入",
            level="warning",
            dedup_key=f"bargain{suffix}",
        )

    return None


def _first_hit(text: str, keywords) -> Optional[str]:
    """返回第一个命中的关键词，便于在告警里说明触发原因"""
    for kw in keywords:
        if kw in text:
            return kw
    return None
