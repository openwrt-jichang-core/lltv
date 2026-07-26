import asyncio
import json
import re
from urllib.parse import urljoin, urlparse
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field

from playwright.async_api import async_playwright, Page, Response
from bs4 import BeautifulSoup
import httpx

# ── API 基地址 ────────────────────────────────────
API_BASE = "http://localhost:8000"
DEFAULT_ADMIN_USER = "admin"
DEFAULT_ADMIN_PASS = "admin123"


@dataclass
class SniffResult:
    """嗅探结果"""
    success: bool
    title: str = ""
    cover_url: Optional[str] = None
    stream_url: Optional[str] = None
    stream_type: str = "hls"           # "hls" | "mp4"
    custom_headers: Optional[str] = None  # JSON string
    source_url: str = ""
    message: str = ""


class StreamScanner:
    """
    基于 Playwright 的无头浏览器自动化嗅探引擎。
    用于扫描合作方提供的第三方电影展示页面，自动提取视频直链。
    
    ⚠️ 合规声明：仅扫描用户已获合法授权的页面。
    """

    # ── 常见播放按钮 CSS 选择器 ──────────────────
    PLAY_SELECTORS = [
        ".play", ".play-btn", ".player-btn", ".video-play", ".start-video",
        ".btn-play", "button.play", ".vjs-play-control", ".dplayer-play-icon",
        ".video-js .vjs-big-play-button", ".artplayer-app .art-state",
        ".plyr__control--overlaid", ".plyr__video-wrapper",
        "[class*='play']", "[id*='play']",
        "video", "iframe[src*='player']", ".player",
    ]

    # ── 搜索框 CSS 选择器 ───────────────────────
    SEARCH_INPUT_SELECTORS = [
        'input[type="search"]',
        'input[name="keyword"]',
        'input[name="q"]',
        'input[name="query"]',
        'input[name="wd"]',
        'input[placeholder*="搜索"]',
        'input[placeholder*="search" i]',
        '.search-input', '#search-input',
        'input.search',
    ]

    SEARCH_BUTTON_SELECTORS = [
        'button[type="submit"]',
        'input[type="submit"]',
        '.search-btn', '.search-button', '#search-button',
        'button:has-text("搜索")',
        'button:has-text("Search")',
        'button:has-text("搜")',
    ]

    # ── 流地址特征 ───────────────────────────────
    STREAM_PATTERNS = [".m3u8", ".mp4", ".m4s"]
    M3U8_CONTENT_TYPES = ["mpegurl", "application/vnd.apple.mpegurl"]

    def __init__(self, headless: bool = True, request_timeout: int = 30000):
        self.headless = headless
        self.request_timeout = request_timeout
        self._captured_streams: List[Dict[str, Any]] = []
        self._page_domain = ""

    # ═══════════════════════════════════════════
    #  公共入口
    # ═══════════════════════════════════════════

    async def sniff(self, target_url: str, movie_name: Optional[str] = None,
                    max_depth: int = 1, current_depth: int = 0) -> SniffResult:
        """
        主入口：扫描单个页面，提取视频流。
        
        Args:
            target_url: 目标展示页面 URL
            movie_name: 电影名称（用于模糊搜索兜底）
            max_depth: 最大搜索递归深度（防无限循环）
            current_depth: 当前递归深度
        """
        if current_depth > max_depth:
            return SniffResult(success=False, message="Max search depth reached", source_url=target_url)

        movie_name = movie_name or self._guess_movie_name(target_url)
        self._captured_streams.clear()
        self._page_domain = urlparse(target_url).netloc

        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(
                    headless=self.headless,
                    args=[
                        "--no-sandbox",
                        "--disable-setuid-sandbox",
                        "--disable-dev-shm-usage",
                        "--disable-gpu",
                        "--disable-web-security",
                        "--disable-features=IsolateOrigins,site-per-process",
                    ]
                )
                context = await browser.new_context(
                    viewport={"width": 1920, "height": 1080},
                    user_agent="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
                )
                page = await context.new_page()

                # 监听网络请求，捕获视频流
                page.on("response", self._on_response)

                # ── 1. 导航至目标页面 ───────────────────
                print(f"[Scanner] Navigating to: {target_url}")
                try:
                    await page.goto(target_url, wait_until="networkidle", timeout=self.request_timeout)
                except Exception as e:
                    # networkidle 可能超时，但页面已加载
                    print(f"[Scanner] Navigate warning (continuing): {e}")

                # 等待页面内容稳定
                await page.wait_for_timeout(2000)

                html = await page.content()
                soup = BeautifulSoup(html, "lxml")

                # ── 2. 提取元数据 ───────────────────────
                meta = await self._extract_metadata(page, soup)
                title = meta.get("title") or movie_name or "Unknown"
                cover = meta.get("cover_url")

                # ── 3. 模拟点击播放 ─────────────────────
                clicked = await self._try_click_play(page)
                if clicked:
                    await page.wait_for_timeout(5000)   # 等待流加载

                # ── 4. 检查是否已捕获 ──────────────────
                if self._captured_streams:
                    stream = self._captured_streams[0]
                    await browser.close()
                    return SniffResult(
                        success=True,
                        title=title,
                        cover_url=cover,
                        stream_url=stream["url"],
                        stream_type=stream["type"],
                        custom_headers=json.dumps({"Referer": target_url, "User-Agent": context.pages[0].evaluate("() => navigator.userAgent")}),
                        source_url=target_url,
                        message="Stream captured via click interception",
                    )

                # ── 5. 兜底：模糊搜索 ──────────────────
                if current_depth < max_depth and movie_name:
                    print(f"[Scanner] No stream found. Attempting search fallback with: '{movie_name}'")
                    search_result_url = await self._try_search_fallback(page, movie_name)
                    await browser.close()

                    if search_result_url:
                        print(f"[Scanner] Found search result: {search_result_url}")
                        return await self.sniff(search_result_url, movie_name, max_depth, current_depth + 1)

                await browser.close()
                return SniffResult(
                    success=False,
                    title=title,
                    cover_url=cover,
                    source_url=target_url,
                    message="No video stream found after click and search fallback",
                )

        except Exception as e:
            return SniffResult(success=False, message=f"Scanner error: {str(e)}", source_url=target_url)

    # ═══════════════════════════════════════════
    #  网络请求拦截（核心嗅探逻辑）
    # ═══════════════════════════════════════════

    def _on_response(self, response: Response):
        """Playwright 响应拦截回调"""
        try:
            url = response.url
            content_type = response.headers.get("content-type", "")
            status = response.status

            if status != 200:
                return

            # 检测 m3u8
            if ".m3u8" in url.lower():
                self._captured_streams.append({"url": url, "type": "hls", "content_type": content_type})
                print(f"[Scanner] 🎯 Captured HLS: {url}")
                return

            # 检测 mp4
            if ".mp4" in url.lower():
                self._captured_streams.append({"url": url, "type": "mp4", "content_type": content_type})
                print(f"[Scanner] 🎯 Captured MP4: {url}")
                return

            # 通过 Content-Type 检测 m3u8（某些 URL 不带 .m3u8 后缀）
            if any(t in content_type.lower() for t in self.M3U8_CONTENT_TYPES):
                self._captured_streams.append({"url": url, "type": "hls", "content_type": content_type})
                print(f"[Scanner] 🎯 Captured HLS by Content-Type: {url}")
                return

        except Exception:
            pass

    # ═══════════════════════════════════════════
    #  元数据提取（标题 / 封面）
    # ═══════════════════════════════════════════

    async def _extract_metadata(self, page: Page, soup: BeautifulSoup) -> Dict[str, Any]:
        """提取页面标题和封面图"""
        result: Dict[str, Any] = {"title": None, "cover_url": None}

        # 标题优先级：og:title > h1 > title tag
        og_title = soup.find("meta", property="og:title")
        if og_title and og_title.get("content"):
            result["title"] = og_title["content"].strip()
        else:
            h1 = soup.find("h1")
            if h1:
                result["title"] = h1.get_text(strip=True)
            else:
                title_tag = soup.find("title")
                if title_tag:
                    result["title"] = title_tag.get_text(strip=True)

        # 封面优先级：og:image > 页面第一张较大图片
        og_image = soup.find("meta", property="og:image")
        if og_image and og_image.get("content"):
            result["cover_url"] = og_image["content"].strip()
        else:
            # 尝试找第一张尺寸较大的图片
            imgs = soup.find_all("img")
            for img in imgs:
                src = img.get("src") or img.get("data-src") or img.get("data-original")
                if src:
                    # 跳过图标、小图、广告常见路径
                    if any(x in src.lower() for x in ["icon", "logo", "avatar", "user", "thumb"]):
                        continue
                    result["cover_url"] = urljoin(page.url, src)
                    break

        return result

    # ═══════════════════════════════════════════
    #  播放按钮点击
    # ═══════════════════════════════════════════

    async def _try_click_play(self, page: Page) -> bool:
        """尝试找到并点击播放按钮"""
        for selector in self.PLAY_SELECTORS:
            try:
                elem = await page.query_selector(selector)
                if elem:
                    print(f"[Scanner] Clicking play button: {selector}")
                    await elem.scroll_into_view_if_needed()
                    await elem.click(force=True, timeout=3000)
                    await page.wait_for_timeout(2000)
                    return True
            except Exception:
                continue
        print("[Scanner] No play button found.")
        return False

    # ═══════════════════════════════════════════
    #  模糊搜索兜底
    # ═══════════════════════════════════════════

    async def _try_search_fallback(self, page: Page, movie_name: str) -> Optional[str]:
        """
        在页面上搜索电影名称，返回搜索结果第一项的 URL。
        """
        # 1. 定位搜索框
        search_input = None
        for selector in self.SEARCH_INPUT_SELECTORS:
            try:
                search_input = await page.query_selector(selector)
                if search_input:
                    print(f"[Scanner] Found search input: {selector}")
                    break
            except Exception:
                continue

        if not search_input:
            print("[Scanner] No search input found.")
            return None

        # 2. 输入电影名称
        try:
            await search_input.fill("")
            await search_input.fill(movie_name)
            await page.wait_for_timeout(500)
        except Exception as e:
            print(f"[Scanner] Failed to fill search: {e}")
            return None

        # 3. 触发搜索（Enter 或点击搜索按钮）
        submitted = False
        try:
            await search_input.press("Enter")
            submitted = True
            print("[Scanner] Submitted search via Enter")
        except Exception:
            pass

        if not submitted:
            for selector in self.SEARCH_BUTTON_SELECTORS:
                try:
                    btn = await page.query_selector(selector)
                    if btn:
                        await btn.click(timeout=3000)
                        submitted = True
                        print(f"[Scanner] Submitted search via button: {selector}")
                        break
                except Exception:
                    continue

        if not submitted:
            return None

        # 4. 等待搜索结果加载
        try:
            await page.wait_for_load_state("networkidle", timeout=15000)
        except Exception:
            pass
        await page.wait_for_timeout(3000)

        # 5. 提取搜索结果第一项的链接
        # 常见搜索结果链接选择器
        result_selectors = [
            ".search-result a", ".result-item a", ".movie-item a",
            ".item a", ".list a", ".video-item a", ".card a",
            "a[href*=""detail""]", "a[href*=""play""]",
            "a[href*=""movie""]", "a[href*=""video""]",
        ]

        for selector in result_selectors:
            try:
                elems = await page.query_selector_all(selector)
                if elems:
                    href = await elems[0].get_attribute("href")
                    if href:
                        full_url = urljoin(page.url, href)
                        print(f"[Scanner] Search result link: {full_url}")
                        return full_url
            except Exception:
                continue

        # 兜底：取页面上所有非外部链接的第一个 a 标签
        try:
            all_links = await page.query_selector_all("a[href]")
            for link in all_links:
                href = await link.get_attribute("href")
                if href and not href.startswith("http") and not href.startswith("#") and not href.startswith("javascript"):
                    full_url = urljoin(page.url, href)
                    # 简单过滤：链接应包含电影相关路径特征
                    if any(k in full_url.lower() for k in ["detail", "play", "video", "movie", "watch", "view", "index"]):
                        print(f"[Scanner] Fallback search result link: {full_url}")
                        return full_url
        except Exception:
            pass

        return None

    # ═══════════════════════════════════════════
    #  辅助方法
    # ═══════════════════════════════════════════

    def _guess_movie_name(self, url: str) -> str:
        """从 URL 路径中猜测电影名称"""
        path = urlparse(url).path
        # 取最后一段，去除数字 ID
        name = path.strip("/").split("/")[-1]
        name = re.sub(r"[_\-]+", " ", name)
        name = re.sub(r"\d+", "", name).strip()
        return name or "Unknown"


# ═══════════════════════════════════════════════
#  API 自动打通层
# ═══════════════════════════════════════════════

class ScannerAPIClient:
    """自动调用本系统后端 API，将嗅探结果注册到数据库"""

    def __init__(self, base_url: str = API_BASE):
        self.base_url = base_url
        self.token: Optional[str] = None
        self.client = httpx.AsyncClient(timeout=30.0)

    async def login(self, username: str = DEFAULT_ADMIN_USER, password: str = DEFAULT_ADMIN_PASS) -> bool:
        """JWT 登录"""
        try:
            resp = await self.client.post(
                f"{self.base_url}/api/auth/login",
                data={"username": username, "password": password},
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            if resp.status_code == 200:
                data = resp.json()
                self.token = data["access_token"]
                print(f"[API] Logged in as '{username}'")
                return True
            else:
                print(f"[API] Login failed: {resp.status_code} {resp.text}")
                return False
        except Exception as e:
            print(f"[API] Login error: {e}")
            return False

    async def register_stream(self, result: SniffResult) -> bool:
        """将嗅探结果注册为 StreamSource"""
        if not self.token:
            ok = await self.login()
            if not ok:
                return False

        payload = {
            "title": result.title,
            "stream_url": result.stream_url,
            "stream_type": result.stream_type,
            "cover_url": result.cover_url,
            "description": f"Auto-scanned from {result.source_url}",
            "custom_headers": result.custom_headers,
            "is_active": True,
        }

        try:
            resp = await self.client.post(
                f"{self.base_url}/api/streams",
                json=payload,
                headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"},
            )
            if resp.status_code in (200, 201):
                data = resp.json()
                print(f"[API] ✅ Stream registered: ID={data['id']}, Title='{data['title']}'")
                return True
            else:
                print(f"[API] ❌ Register failed: {resp.status_code} {resp.text}")
                return False
        except Exception as e:
            print(f"[API] Register error: {e}")
            return False

    async def close(self):
        await self.client.aclose()


# ═══════════════════════════════════════════════
#  一键测试入口
# ═══════════════════════════════════════════════

async def run_scan_and_register(target_url: str, movie_name: Optional[str] = None,
                                  auto_register: bool = True) -> SniffResult:
    """
    一键执行：扫描目标页面 -> 提取流 -> 自动注册到数据库。
    
    使用示例:
        python -c "import asyncio; from app.services.auto_scanner import run_scan_and_register; asyncio.run(run_scan_and_register('https://partner.example.com/movie/123'))"
    """
    print("=" * 60)
    print(f"[Scan Job] URL: {target_url}")
    print(f"[Scan Job] Movie: {movie_name or 'Auto-guess'}")
    print("=" * 60)

    scanner = StreamScanner(headless=True)
    result = await scanner.sniff(target_url, movie_name=movie_name, max_depth=1)

    if result.success:
        print(f"\n✅ Scan Success!")
        print(f"   Title:  {result.title}")
        print(f"   Stream: {result.stream_url}")
        print(f"   Type:   {result.stream_type}")
        print(f"   Cover:  {result.cover_url}")
        print(f"   Source: {result.source_url}")

        if auto_register:
            api = ScannerAPIClient()
            try:
                ok = await api.register_stream(result)
                if ok:
                    print("\n✅ Auto-registered to database.")
                else:
                    print("\n❌ Auto-register failed.")
            finally:
                await api.close()
    else:
        print(f"\n❌ Scan Failed: {result.message}")

    return result


# 如果直接运行本文件，执行测试
if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("Usage: python auto_scanner.py <TARGET_URL> [MOVIE_NAME]")
        sys.exit(1)

    url = sys.argv[1]
    name = sys.argv[2] if len(sys.argv) > 2 else None
    asyncio.run(run_scan_and_register(url, name))
