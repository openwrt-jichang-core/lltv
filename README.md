# Secure Stream VMS

Authorized stream proxy management system with HMAC-signed playback URLs, reverse proxy for partner streams with custom headers, and pre-roll ad testing platform.

## Quick Start

```bash
# 1. Clone/navigate to project
cd secure-stream-vms

# 2. Set environment (optional but recommended)
cp .env.example .env
# Edit .env to set SECRET_KEY

# 3. Create data directory
mkdir -p data nginx-cache nginx-tmp

# 4. Build and run
docker-compose up --build -d

# 5. Access
curl http://localhost/health
curl http://localhost/api/docs    # OpenAPI docs
open http://localhost/static/player.html  # Player demo
```

## API Endpoints

### Streams
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/streams` | Add a new stream source |
| GET | `/api/streams` | List all streams |
| GET | `/api/streams/{id}` | Get stream details |
| GET | `/api/streams/{id}/play` | Get **signed** playback URL |
| DELETE | `/api/streams/{id}` | Remove stream |

### Stream Proxy
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/proxy/stream?token=xxx` | Proxied stream (requires signed token) |
| GET | `/api/proxy/direct?url=xxx` | Direct proxy for HLS segments |

### Ads
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/ads` | Create ad config |
| GET | `/api/ads/playback/config` | Get active pre-roll ad config |

## Security Features

- **Non-root containers**: Backend runs as UID 999, nginx as UID 101
- **Read-only root filesystem**: `/app` is read-only; only `/app/data` is writable
- **HMAC-SHA256 signed URLs**: Playback URLs expire in 5 minutes (configurable)
- **No-new-privileges**: Containers cannot escalate privileges
- **Capability dropping**: All unnecessary Linux capabilities removed
- **WAL mode SQLite**: Better concurrency for multi-worker setup

## Architecture

```
┌─────────────┐     ┌─────────────┐     ┌─────────────────────────────┐
│   Client    │────▶│   Nginx     │────▶│      FastAPI Backend        │
│             │     │  (reverse)    │     │                             │
└─────────────┘     └─────────────┘     │  ┌───────────────────────┐  │
                                        │  │ Stream Management     │  │
                                        │  │ Ad Configuration      │  │
                                        │  │ HMAC URL Signer       │  │
                                        │  │ Reverse Proxy Service │  │
                                        │  └───────────────────────┘  │
                                        │              │              │
                                        │              ▼              │
                                        │       ┌──────────────┐      │
                                        │       │   SQLite   │      │
                                        │       │   (WAL)    │      │
                                        └───────┴──────────────┴──────┘
```

## Adding a Test Stream

```bash
curl -X POST http://localhost/api/streams \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Demo Stream",
    "stream_url": "https://example.com/stream.m3u8",
    "stream_type": "hls",
    "cover_url": "https://example.com/cover.jpg",
    "custom_headers": "{\"Referer\":\"https://example.com\",\"User-Agent\":\"Mozilla/5.0\"}"
  }'
```

## Adding a Test Ad

```bash
curl -X POST http://localhost/api/ads \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Test Preroll",
    "media_type": "image",
    "media_url": "https://via.placeholder.com/640x360/ff6b6b/ffffff?text=Advertisement",
    "click_url": "https://example.com",
    "countdown_seconds": 15
  }'
```
