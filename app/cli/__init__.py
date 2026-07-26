"""
Secure Stream VMS - CLI 工具集
用于自动化扫描、测试、维护等运维操作。
"""
import asyncio
import argparse
import sys
from pathlib import Path

# 确保能找到 app 包
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.auto_scanner import run_scan_and_register


async def scan_command(args):
    """执行自动化扫描并可选注册到数据库"""
    result = await run_scan_and_register(
        target_url=args.url,
        movie_name=args.name,
        auto_register=args.register,
    )
    sys.exit(0 if result.success else 1)


def main():
    parser = argparse.ArgumentParser(
        prog="vms-cli",
        description="Secure Stream VMS - Automation CLI",
    )
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # ── scan 子命令 ───────────────────────────────
    scan_parser = subparsers.add_parser(
        "scan",
        help="Launch Playwright headless scanner to sniff video streams from a target page",
    )
    scan_parser.add_argument(
        "url",
        help="Target page URL (e.g. https://partner.example.com/movie/123)",
    )
    scan_parser.add_argument(
        "-n", "--name",
        default=None,
        help="Movie name for fuzzy search fallback",
    )
    scan_parser.add_argument(
        "--no-register",
        dest="register",
        action="store_false",
        default=True,
        help="Skip auto-registering the result to the database",
    )
    scan_parser.add_argument(
        "--headless",
        action="store_true",
        default=True,
        help="Run browser in headless mode (default)",
    )
    scan_parser.add_argument(
        "--no-headless",
        dest="headless",
        action="store_false",
        help="Run browser in visible mode (for debugging)",
    )

    args = parser.parse_args()

    if args.command == "scan":
        asyncio.run(scan_command(args))
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
