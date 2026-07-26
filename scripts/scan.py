#!/usr/bin/env python3
"""
VMS Auto-Scanner CLI — 一键执行扫描并注册到数据库。
可在宿主机或容器内直接运行。

用法示例（宿主机）：
    python scripts/scan.py https://partner.example.com/movie/123 "My Movie Title"

用法示例（容器内执行）：
    docker exec -it vms_backend python /app/scripts/scan.py https://partner.example.com/movie/123

用法示例（后台扫描，结果自动入库）：
    docker-compose exec backend python /app/scripts/scan.py https://partner.example.com/movie/123 --register
"""
import sys
import os

# 确保能 import app 包
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import asyncio
import argparse
from app.services.auto_scanner import run_scan_and_register


def main():
    parser = argparse.ArgumentParser(
        prog="scan.py",
        description="VMS Playwright Auto-Scanner: sniff video streams and optionally register to DB"
    )
    parser.add_argument("url", help="Target page URL")
    parser.add_argument("name", nargs="?", default=None, help="Movie name (optional)")
    parser.add_argument("--no-register", dest="register", action="store_false", default=True,
                        help="Skip auto-registering to database")
    parser.add_argument("--headless", action="store_true", default=True, help="Headless mode")
    parser.add_argument("--no-headless", dest="headless", action="store_false", help="Visible mode for debug")
    args = parser.parse_args()

    result = asyncio.run(run_scan_and_register(
        target_url=args.url,
        movie_name=args.name,
        auto_register=args.register,
    ))

    if result.success:
        print("\n✅ SCAN COMPLETE")
        print(f"   Stream ID: {result.stream_url}")
        sys.exit(0)
    else:
        print(f"\n❌ SCAN FAILED: {result.message}")
        sys.exit(1)


if __name__ == "__main__":
    main()
