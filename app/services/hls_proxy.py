import re
from urllib.parse import urljoin, quote

# 需要代理的媒体扩展名
_MEDIA_EXTS = ('.ts', '.m3u8', '.key', '.aac', '.mp4', '.m4s', '.vtt', '.webvtt')


def rewrite_m3u8_content(content: str, original_url: str, proxy_segment_base: str, token: str) -> str:
    """
    解析 m3u8 文本内容，将所有媒体片段/子列表/密钥的 URI
    重写为指向本机 FastAPI /api/proxy/segment 的代理地址。
    
    支持：
    - 普通 .ts / .m3u8 媒体行
    - #EXT-X-KEY URI="..."
    - #EXT-X-MAP URI="..."
    - #EXT-X-MEDIA URI="..."
    """
    lines = content.splitlines()
    output = []

    for line in lines:
        stripped = line.strip()
        if not stripped:
            output.append(line)
            continue

        # ── 1. 处理 EXT-X-KEY 中的加密密钥 URI ──
        if stripped.startswith("#EXT-X-KEY"):
            match = re.search(r'URI="([^"]+)"', stripped)
            if match:
                original_uri = match.group(1)
                abs_uri = urljoin(original_url, original_uri)
                proxy_uri = f"{proxy_segment_base}?target_url={quote(abs_uri, safe='')}&token={token}"
                line = line.replace(f'URI="{original_uri}"', f'URI="{proxy_uri}"')
            output.append(line)
            continue

        # ── 2. 处理 EXT-X-MAP / EXT-X-MEDIA 中的 URI ──
        if stripped.startswith("#EXT-X-MAP") or stripped.startswith("#EXT-X-MEDIA"):
            match = re.search(r'URI="([^"]+)"', stripped)
            if match:
                original_uri = match.group(1)
                abs_uri = urljoin(original_url, original_uri)
                proxy_uri = f"{proxy_segment_base}?target_url={quote(abs_uri, safe='')}&token={token}"
                line = line.replace(f'URI="{original_uri}"', f'URI="{proxy_uri}"')
            output.append(line)
            continue

        # ── 3. 其他 # 标签行原样保留 ──
        if stripped.startswith("#"):
            output.append(line)
            continue

        # ── 4. 媒体 URI 行（非空、非注释）──
        abs_uri = urljoin(original_url, stripped)
        proxy_uri = f"{proxy_segment_base}?target_url={quote(abs_uri, safe='')}&token={token}"
        output.append(proxy_uri)

    return "\n".join(output)
