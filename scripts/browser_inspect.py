import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=['--no-sandbox'])
        context = await browser.new_context(ignore_https_errors=True, viewport={'width': 1280, 'height': 800})
        page = await context.new_page()

        page_errors = []
        page.on("console", lambda msg: page_errors.append(f"[{msg.type}] {msg.text}") if msg.type in ("error",) else None)
        page.on("pageerror", lambda err: page_errors.append(f"[pageerror] {err}"))

        # 1. 主页
        print("=== 1. 主页 ===")
        try:
            resp = await page.goto("https://tvoo.eu.cc/", wait_until="domcontentloaded", timeout=30000)
            print(f"Status: {resp.status if resp else 'N/A'}")
        except Exception as e:
            print(f"Error: {e}")
        await page.wait_for_timeout(2000)
        await page.screenshot(path="/app/data/screenshot_home.png", full_page=True)
        print(f"Title: {await page.title()}")
        print(f"URL: {page.url}")

        # 抓取所有链接和按钮
        elements = await page.evaluate("""
            () => {
                const items = [];
                document.querySelectorAll('a, button, [role="button"], [onclick]').forEach(el => {
                    items.push({
                        tag: el.tagName,
                        text: (el.innerText||'').trim().substring(0, 80),
                        href: el.getAttribute('href') || '',
                        onclick: el.getAttribute('onclick') || '',
                        id: el.id || '',
                        class: el.className || ''
                    });
                });
                return items;
            }
        """)
        print(f"\n=== 主页可点击元素 ({len(elements)}) ===")
        for e in elements:
            print(f"  [{e['tag']}] id={e['id']!r} class={e['class'][:30]!r} text={e['text']!r} href={e['href']!r}")

        # 抓取 body 文本
        body = await page.evaluate("() => document.body.innerText.substring(0, 1000)")
        print(f"\n=== 主页 body 文本 ===\n{body}")

        # 2. admin
        print("\n\n=== 2. Admin 页面 ===")
        try:
            resp = await page.goto("https://tvoo.eu.cc/static/admin.html", wait_until="domcontentloaded", timeout=30000)
            print(f"Status: {resp.status if resp else 'N/A'}")
        except Exception as e:
            print(f"Error: {e}")
        await page.wait_for_timeout(2000)
        await page.screenshot(path="/app/data/screenshot_admin.png", full_page=True)
        print(f"URL: {page.url}")
        print(f"Title: {await page.title()}")

        elements = await page.evaluate("""
            () => {
                const items = [];
                document.querySelectorAll('a, button, input, [onclick]').forEach(el => {
                    items.push({
                        tag: el.tagName,
                        type: el.type || '',
                        text: (el.innerText||'').trim().substring(0, 80),
                        placeholder: el.placeholder || '',
                        href: el.getAttribute('href') || '',
                        onclick: el.getAttribute('onclick') || '',
                        id: el.id || ''
                    });
                });
                return items;
            }
        """)
        print(f"\n=== Admin 元素 ({len(elements)}) ===")
        for e in elements:
            print(f"  [{e['tag']}] type={e['type']!r} id={e['id']!r} text={e['text']!r} placeholder={e['placeholder']!r} href={e['href']!r}")

        # 3. player
        print("\n\n=== 3. Player 页面 ===")
        try:
            resp = await page.goto("https://tvoo.eu.cc/static/player.html", wait_until="domcontentloaded", timeout=30000)
            print(f"Status: {resp.status if resp else 'N/A'}")
        except Exception as e:
            print(f"Error: {e}")
        await page.wait_for_timeout(2000)
        await page.screenshot(path="/app/data/screenshot_player.png", full_page=True)
        print(f"URL: {page.url}")

        # 4. 错误
        if page_errors:
            print(f"\n=== 控制台错误 ({len(page_errors)}) ===")
            for e in page_errors[:20]:
                print(f"  {e}")

        await browser.close()
        print("\n=== 完成 ===")

asyncio.run(main())
