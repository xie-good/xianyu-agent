FROM python:3.12-alpine AS builder

WORKDIR /app

# msgpack 需要编译 C 扩展
RUN apk add --no-cache gcc musl-dev

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt


FROM python:3.12-alpine

LABEL description="闲鱼AI客服机器人"

ENV TZ=Asia/Shanghai \
    PYTHONIOENCODING=utf-8 \
    LANG=C.UTF-8 \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apk add --no-cache tzdata \
    && ln -snf /usr/share/zoneinfo/Asia/Shanghai /etc/localtime \
    && echo Asia/Shanghai > /etc/timezone \
    && rm -rf /var/cache/apk/*

WORKDIR /app

COPY --from=builder /opt/venv /opt/venv

# 注意：不在这里 COPY 提示词。
# prompts/ 和 data/ 都由 compose 挂载进来——提示词是你要频繁调的内容，
# 烤进镜像意味着每次改话术都得 rebuild。
RUN mkdir -p data prompts

COPY main.py XianyuAgent.py XianyuApis.py context_manager.py notifier.py alert_rules.py ./
COPY utils/ utils/

# 非 root。容器内需要写 data/（SQLite）和 .env（Cookie 续期回写）
RUN adduser -D -u 1000 xianyu && chown -R xianyu:xianyu /app
USER xianyu

CMD ["python", "main.py"]
