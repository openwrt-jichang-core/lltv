#!/bin/sh
set -e

echo "🔧 Nginx Entrypoint: Preparing environment..."

# 确保缓存/日志/运行目录存在
mkdir -p /var/cache/nginx/segment /var/cache/nginx/client_temp \
         /var/cache/nginx/proxy_temp /var/cache/nginx/fastcgi_temp \
         /var/cache/nginx/uwsgi_temp /var/cache/nginx/scgi_temp \
         /var/log/nginx /var/run /var/www/certbot /etc/letsencrypt/live/tvoo.eu.cc

# 权限修正
chown -R nginx:nginx /var/cache/nginx /var/log/nginx
chmod -R 755 /var/cache/nginx /var/log/nginx

# 检测证书是否存在
LE_CERT="/etc/letsencrypt/live/tvoo.eu.cc/fullchain.pem"
FALLBACK_CERT="/etc/nginx/ssl/cert.pem"

if [ -f "$LE_CERT" ]; then
    echo "✅ Let's Encrypt certificate detected: $LE_CERT"
elif [ -f "$FALLBACK_CERT" ] && [ -s "$FALLBACK_CERT" ]; then
    echo "⚠️  No LE cert found, using fallback: $FALLBACK_CERT"
else
    echo "🔐 Generating temporary self-signed certificate (for first boot)..."
    mkdir -p /etc/nginx/ssl
    openssl req -x509 -nodes -days 1 -newkey rsa:2048 \
        -keyout /etc/nginx/ssl/key.pem \
        -out /etc/nginx/ssl/cert.pem \
        -subj "/C=CN/ST=Beijing/L=Beijing/O=SecureStream/OU=Dev/CN=tvoo.eu.cc" \
        2>/dev/null
    echo "⚠️  Temporary cert generated. Run scripts/setup_ssl.sh for real cert."
fi

echo "🔍 Checking nginx configuration..."
nginx -t

echo "🚀 Starting nginx..."
exec nginx -g 'daemon off;'
