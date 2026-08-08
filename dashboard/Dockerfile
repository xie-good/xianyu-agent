# 工作台前端构建（Node）→ 后端运行（Python）
FROM node:20-alpine AS web

WORKDIR /web
COPY web/package.json web/package-lock.json* ./
# 有锁文件用 ci（可复现），没有则退回 install
RUN if [ -f package-lock.json ]; then npm ci; else npm install; fi
COPY web/ ./
RUN npm run build


FROM python:3.12-alpine

ENV TZ=Asia/Shanghai \
    PYTHONIOENCODING=utf-8 \
    LANG=C.UTF-8 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apk add --no-cache tzdata \
    && ln -snf /usr/share/zoneinfo/Asia/Shanghai /etc/localtime \
    && rm -rf /var/cache/apk/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY server.py .
COPY --from=web /web/dist ./web/dist

# 非 root。工作台只读数据库，不需要任何写权限
RUN adduser -D -u 1000 dash && chown -R dash:dash /app
USER dash

# 容器内绑 0.0.0.0 才能被端口映射转发到；
# 对外的暴露范围由 compose 的 ports 控制（默认只绑宿主 127.0.0.1）
ENV DASHBOARD_HOST=0.0.0.0

CMD ["python", "server.py"]
