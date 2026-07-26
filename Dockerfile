# ══════════════════════════════════════════════════
#  1. 强行将系统锁死在对 ARM64 兼容性最好的 Debian 11 (Bullseye)
# ══════════════════════════════════════════════════
FROM python:3.11-slim-bullseye

WORKDIR /app

# ══════════════════════════════════════════════════
#  2. 针对 ARM64 / Debian 11 完美优化的全套流媒体图形库依赖
# ══════════════════════════════════════════════════
RUN apt-get update && apt-get install -y --no-install-recommends \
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
    at-spi2-core \
    fonts-liberation \
    fonts-wqy-zenhei \
    fonts-wqy-microhei \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# ══════════════════════════════════════════════════
#  3. 创建固定的非 root 安全运营用户 (UID/GID 999)
# ══════════════════════════════════════════════════
RUN groupadd -r -g 999 appuser && useradd -r -u 999 -g appuser appuser

# ══════════════════════════════════════════════════
#  4. 安装 Python 核心依赖
# ══════════════════════════════════════════════════
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# ══════════════════════════════════════════════════
#  5. 【核心修复】：在 Root 阶段直接下载、锁死并授权无头浏览器路径
# ══════════════════════════════════════════════════
ENV PLAYWRIGHT_BROWSERS_PATH=/app/playwright_browsers
RUN playwright install chromium

# ══════════════════════════════════════════════════
#  6. 复制应用资产并进行全局降权安全解锁
# ══════════════════════════════════════════════════
COPY . .

# 创建必要的存储和缓存目录，并将所有权无缝授予 999 用户
RUN mkdir -p /app/data /app/tmp && \
    chown -R appuser:appuser /app

# ══════════════════════════════════════════════════
#  7. 安全加固：全面切换到非 root 生产隔离用户运行
# ══════════════════════════════════════════════════
USER appuser:appuser

EXPOSE 8000

# 启动命令：完美保持您原有的双 workers 高并发配置
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]
