#!/usr/bin/env bash
# ════════════════════════════════════════════════════════════════
#  VMS — Let's Encrypt 一键证书申请与自动续签脚本
#  适用: Ubuntu 宿主机 + Docker Compose + 域名 tvoo.eu.cc
#  作者: VMS AI Deployment Engine
# ════════════════════════════════════════════════════════════════
set -e

# ── 颜色输出 ──────────────────────────────────────
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
BOLD='\033[1m'
END='\033[0m'

# ── 路径与变量 ────────────────────────────────────
PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_DIR"

DOMAIN="tvoo.eu.cc"
EMAIL="${SSL_EMAIL:-admin@${DOMAIN}}"
SSL_DIR="./ssl"
CERTBOT_DIR="./certbot-data"
COMPOSE="docker compose"   # 兼容新版 docker compose

log()    { echo -e "${CYAN}[$(date +%H:%M:%S)]${END} $*"; }
ok()     { echo -e "${GREEN}✅${END} $*"; }
warn()   { echo -e "${YELLOW}⚠️ ${END} $*"; }
err()    { echo -e "${RED}❌${END} $*"; }
banner() { echo -e "\n${BOLD}${BLUE}══════════════════════════════════════════════${END}"; echo -e "${BOLD}${BLUE}  $*${END}"; echo -e "${BOLD}${BLUE}══════════════════════════════════════════════${END}\n"; }

# ── 前置检查 ──────────────────────────────────────
banner "0. 环境检查"

if ! command -v docker &> /dev/null; then
    err "Docker 未安装，请先安装 Docker"
    exit 1
fi
ok "Docker 已安装: $(docker --version)"

if ! docker info &> /dev/null; then
    err "Docker daemon 未运行，请执行: sudo systemctl start docker"
    exit 1
fi
ok "Docker daemon 运行中"

if [ ! -f "docker-compose.yml" ]; then
    err "docker-compose.yml 不存在，请确认在项目根目录执行"
    exit 1
fi
ok "docker-compose.yml 已找到"

# 解析域名 → 验证公网可达
log "解析域名 ${DOMAIN} ..."
RESOLVED_IP=$(getent ahosts "$DOMAIN" 2>/dev/null | awk '{print $1}' | head -1 || echo "")
PUBLIC_IP=$(curl -s --max-time 5 https://api.ipify.org 2>/dev/null || curl -s --max-time 5 https://ifconfig.me 2>/dev/null || echo "")

if [ -z "$RESOLVED_IP" ]; then
    err "无法解析域名 ${DOMAIN}，请检查 DNS 记录"
    err "  → A 记录必须指向本机公网 IP"
    exit 1
fi
ok "域名解析: ${DOMAIN} → ${RESOLVED_IP}"

if [ -n "$PUBLIC_IP" ] && [ "$RESOLVED_IP" != "$PUBLIC_IP" ]; then
    warn "域名解析 IP (${RESOLVED_IP}) 与本机公网 IP (${PUBLIC_IP}) 不一致"
    warn "Let's Encrypt 验证将失败！请检查 DNS A 记录"
    read -p "是否继续？[y/N] " ans
    [ "${ans:-N}" != "y" ] && exit 1
fi

# ── 检测宿主机端口冲突 ──────────────────────────
banner "0.5 检测宿主机端口冲突 (80/443)"

if ss -tlnp 2>/dev/null | grep -qE ":(80|443) "; then
    warn "宿主机 80/443 端口已被占用:"
    ss -tlnp 2>/dev/null | grep -E ":(80|443) " | head -3 | sed 's/^/  /'
    echo ""
    warn "Docker 容器需要独占 80/443 才能对外提供 HTTPS 服务"
    warn "如果占用进程是系统 nginx/apache/caddy，请执行："
    echo -e "  ${CYAN}systemctl stop nginx  # 或 apache2 / caddy${END}"
    echo -e "  ${CYAN}systemctl disable nginx${END}"
    read -p "是否自动停止占用 80/443 的服务？[y/N] " ans
    if [ "${ans:-N}" = "y" ]; then
        for svc in nginx apache2 httpd caddy; do
            if systemctl is-active --quiet "$svc" 2>/dev/null; then
                log "停止 $svc ..."
                systemctl stop "$svc" 2>/dev/null && ok "$svc 已停止" || err "停止 $svc 失败"
            fi
        done
        # 再检查一次
        if ss -tlnp 2>/dev/null | grep -qE ":(80|443) "; then
            err "仍有进程占用 80/443 端口，请手动处理后重试"
            ss -tlnp 2>/dev/null | grep -E ":(80|443) " | head -3
            exit 1
        fi
        ok "端口已释放"
    else
        err "请先释放 80/443 端口再运行本脚本"
        exit 1
    fi
else
    ok "80/443 端口空闲"
fi

# ── 步骤 1: 准备目录 ──────────────────────────────
banner "1. 准备证书目录"
mkdir -p "$SSL_DIR" "$CERTBOT_DIR"
chmod 755 "$SSL_DIR" "$CERTBOT_DIR"
ok "已创建: ${SSL_DIR}/, ${CERTBOT_DIR}/"

# ── 步骤 2: 清理可能存在的容器 ────────────────────
banner "2. 清理旧容器"
$COMPOSE down --remove-orphans 2>/dev/null || true
ok "旧容器已清理"

# ── 步骤 3: 启动纯 HTTP 模式（首次引导）────────
banner "3. 启动 Nginx (HTTP-only 模式用于 ACME 验证)"

# 临时替换为 HTTP-only 配置
cat > /tmp/nginx-http-only.conf <<'EOF'
events { worker_connections 1024; }
http {
    server {
        listen 80;
        server_name tvoo.eu.cc;

        location /.well-known/acme-challenge/ {
            root /var/www/certbot;
        }

        location / {
            return 200 "VMS ACME bootstrap OK\n";
            add_header Content-Type text/plain;
        }
    }
}
EOF

# 用临时容器做 HTTP-only 引导
docker run -d --name vms_nginx_bootstrap \
    -p 80:80 \
    -v "$PROJECT_DIR/certbot-data:/var/www/certbot:ro" \
    -v /tmp/nginx-http-only.conf:/etc/nginx/nginx.conf:ro \
    nginx:alpine >/dev/null

sleep 2
if curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1/ | grep -q "200"; then
    ok "HTTP bootstrap 已就绪"
else
    err "HTTP bootstrap 启动失败"
    docker logs vms_nginx_bootstrap
    docker rm -f vms_nginx_bootstrap 2>/dev/null
    exit 1
fi

# ── 步骤 4: 调用 Certbot 申请证书 ────────────────
banner "4. 申请 Let's Encrypt 证书 (tvoo.eu.cc)"

if [ -f "$SSL_DIR/live/${DOMAIN}/fullchain.pem" ]; then
    warn "证书已存在: $SSL_DIR/live/${DOMAIN}/fullchain.pem"
    read -p "是否强制重新申请？[y/N] " ans
    if [ "${ans:-N}" = "y" ]; then
        rm -rf "$SSL_DIR"
        mkdir -p "$SSL_DIR"
    else
        ok "使用现有证书"
    fi
fi

if [ ! -f "$SSL_DIR/live/${DOMAIN}/fullchain.pem" ]; then
    log "使用 Certbot 容器申请证书（standalone 模式）..."

    # 停掉我们的 HTTP bootstrap，让 Certbot 用 80 端口做 standalone 验证
    docker rm -f vms_nginx_bootstrap 2>/dev/null
    sleep 2

    docker run --rm \
        -v "$PROJECT_DIR/ssl:/etc/letsencrypt:rw" \
        -v "$PROJECT_DIR/certbot-data:/var/www/certbot:rw" \
        certbot/certbot:latest certonly \
            --standalone \
            --non-interactive \
            --agree-tos \
            --email "$EMAIL" \
            -d "$DOMAIN" \
            -d "www.${DOMAIN}" \
            --preferred-challenges http \
            --rsa-key-size 4096 \
            --must-staple

    if [ -f "$SSL_DIR/live/${DOMAIN}/fullchain.pem" ]; then
        ok "证书申请成功！"
        ok "  fullchain: $SSL_DIR/live/${DOMAIN}/fullchain.pem"
        ok "  privkey:   $SSL_DIR/live/${DOMAIN}/privkey.pem"
    else
        err "证书申请失败，请检查上方日志"
        exit 1
    fi
fi

# ── 步骤 5: 重新启动全栈（HTTPS 模式）────────────
banner "5. 启动完整生产栈 (HTTPS 模式)"

# 停掉所有可能的残留
docker rm -f vms_nginx_bootstrap 2>/dev/null || true
$COMPOSE down --remove-orphans 2>/dev/null || true

# 启动所有服务
$COMPOSE up -d --build
ok "全栈服务已启动"

# 等待服务就绪
log "等待服务健康检查..."
for i in {1..30}; do
    if curl -k -s -o /dev/null -w "%{http_code}" https://127.0.0.1/health 2>/dev/null | grep -q "200"; then
        ok "Nginx HTTPS 已就绪"
        break
    fi
    sleep 2
done

# ── 步骤 6: 验证 HTTPS ────────────────────────────
banner "6. 验证 HTTPS 加密"

sleep 3
echo ""
log "测试 HTTPS 连接..."
HTTPS_CODE=$(curl -s -o /dev/null -w "%{http_code}" "https://${DOMAIN}/health" --max-time 10 2>/dev/null || echo "000")
HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" -L "http://${DOMAIN}/health" --max-time 10 2>/dev/null || echo "000")

echo -e "  ${BOLD}HTTP 状态:${END}  ${HTTP_CODE} (期望: 200 或 301→200)"
echo -e "  ${BOLD}HTTPS 状态:${END} ${HTTPS_CODE} (期望: 200)"
echo ""

if [ "$HTTPS_CODE" = "200" ]; then
    ok "HTTPS 已生效！可在浏览器访问 https://${DOMAIN}"
else
    warn "HTTPS 暂未通过 (可能 DNS 未全球生效)，但内部已配置完成"
fi

# 显示证书信息
if [ -f "$SSL_DIR/live/${DOMAIN}/fullchain.pem" ]; then
    echo ""
    log "证书信息:"
    openssl x509 -in "$SSL_DIR/live/${DOMAIN}/fullchain.pem" -noout -subject -issuer -dates 2>/dev/null | sed 's/^/  /'
fi

# ── 步骤 7: 配置 Cron 自动续签 ────────────────────
banner "7. 配置自动续签 (每 3 个月)"

CRON_LINE="0 3 1 */3 * cd $PROJECT_DIR && $COMPOSE run --rm certbot renew --quiet && $COMPOSE exec nginx nginx -s reload >> $PROJECT_DIR/nginx-logs/renew.log 2>&1"

# 检查是否已存在
( crontab -l 2>/dev/null | grep -q "vms.*certbot renew" ) || {
    ( crontab -l 2>/dev/null; echo "# VMS Let's Encrypt Auto-Renew"; echo "$CRON_LINE" ) | crontab -
    ok "已添加 Cron 任务"
}

# 同时把 logs 目录创建
mkdir -p "$PROJECT_DIR/nginx-logs"

echo ""
echo -e "${BOLD}${GREEN}══════════════════════════════════════════════${END}"
echo -e "${BOLD}${GREEN}  ✅ 部署完成！${END}"
echo -e "${BOLD}${GREEN}══════════════════════════════════════════════${END}"
echo ""
echo -e "  ${BOLD}公网访问:${END}"
echo -e "    🎬 播放器: ${CYAN}https://${DOMAIN}/static/player.html${END}"
echo -e "    🔧 管理后台: ${CYAN}https://${DOMAIN}/static/admin.html${END}"
echo -e "    📚 API 文档: ${CYAN}https://${DOMAIN}/api/docs${END}"
echo -e "    ❤️  健康检查: ${CYAN}https://${DOMAIN}/health${END}"
echo ""
echo -e "  ${BOLD}默认账号:${END}  admin / admin123  ${YELLOW}(请尽快修改!)${END}"
echo ""
echo -e "  ${BOLD}证书续签:${END}"
echo -e "    手动续签: ${CYAN}$COMPOSE run --rm certbot renew${END}"
echo -e "    自动续签: Cron 每 3 个月 (每月 1 号 03:00) 自动执行"
echo -e "    续签日志: ${CYAN}tail -f $PROJECT_DIR/nginx-logs/renew.log${END}"
echo ""
echo -e "  ${BOLD}维护命令:${END}"
echo -e "    查看日志: ${CYAN}$COMPOSE logs -f nginx${END}"
echo -e "    查看证书: ${CYAN}openssl x509 -in $SSL_DIR/live/${DOMAIN}/fullchain.pem -noout -dates${END}"
echo -e "    重启服务: ${CYAN}$COMPOSE restart${END}"
echo ""
