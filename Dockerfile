FROM python:3.11-slim

WORKDIR /app

# ══════════════════════════════════════════════════
#  1. 安装系统级依赖（Chromium + 中文字体）
# ══════════════════════════════════════════════════
RUN apt-get update && apt-get install -y --no-install-recommends \
    # Chromium 基础运行依赖
    libglib2.0-0 \
    libnss3 \
    libnspr4 \
    libatk1.0-0 \
    libatk-bridge2.0-0 \
    libcups2 \
    libdrm2 \
    libxkbcommon0 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxrandr2 \
    libgbm1 \
    libpango-1.0-0 \
    libcairo2 \
    libasound2 \
    libatspi2.0-0 \
    # 字体（避免中文乱码）
    fonts-liberation \
    fonts-wqy-zenhei \
    fonts-wqy-microhei \
    fonts-unifont \
    # 工具
    curl \
    ca-certificates \
    # 清理
    && rm -rf /var/lib/apt/lists/*

# ══════════════════════════════════════════════════
#  2. 创建非 root 用户（固定 UID/GID 999）
# ══════════════════════════════════════════════════
RUN groupadd -r -g 999 appuser && useradd -r -u 999 -g appuser appuser

# ══════════════════════════════════════════════════
#  3. 安装 Python 依赖
# ══════════════════════════════════════════════════
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# ══════════════════════════════════════════════════
#  4. 安装 Playwright Chromium 浏览器
# ══════════════════════════════════════════════════
RUN python -m playwright install chromium

# ══════════════════════════════════════════════════
#  5. 将浏览器目录移给 appuser 并设置环境变量
# ══════════════════════════════════════════════════
RUN mkdir -p /home/appuser/.cache && \
    cp -r /root/.cache/ms-playwright /home/appuser/.cache/ && \
    chown -R appuser:appuser /home/appuser/.cache && \
    rm -rf /root/.cache/ms-playwright

ENV PLAYWRIGHT_BROWSERS_PATH=/home/appuser/.cache/ms-playwright

# ══════════════════════════════════════════════════
#  6. 复制应用代码
# ══════════════════════════════════════════════════
COPY app/ ./app/
COPY scripts/ ./scripts/

# ══════════════════════════════════════════════════
#  7. 创建必要目录并修正权限
# ══════════════════════════════════════════════════
RUN mkdir -p /app/data /app/tmp /home/appuser/Downloads && \
    chown -R appuser:appuser /app /home/appuser

# ══════════════════════════════════════════════════
#  8. 安全加固：切换到非 root 用户运行
# ══════════════════════════════════════════════════
USER appuser:appuser

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]
