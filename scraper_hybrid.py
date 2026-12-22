import html
import json
import re
import urllib.parse
from curl_cffi import requests as cffi_requests
from playwright.sync_api import sync_playwright

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/122.0.0.0 Safari/537.36"
)


def clean_text(text: str) -> str:
    if not text:
        return ""
    text = urllib.parse.unquote_plus(text)
    text = html.unescape(text)
    text = re.sub(r"\s*[\|\-–]\s*(TikTok Shop|TikTok|Tokopedia|Shopee).*$", "", text, flags=re.I)
    return re.sub(r"\s+", " ", text).strip()


def extract_prices_from_text(page_text: str) -> tuple[int, int]:
    """Cari semua harga Rp di teks halaman, lalu ambil (harga_normal, harga_promo)."""
    matches = re.findall(r"Rp\s?([\d\.]+)", page_text or "")
    nums = []
    for m in matches:
        digits = re.sub(r"[^\d]", "", m)
        if digits.isdigit():
            val = int(digits)
            if 1000 <= val <= 50_000_000:
                nums.append(val)

    if not nums:
        return 0, 0

    unique_nums = list(dict.fromkeys(nums))
    promo = unique_nums[0]
    normal = 0
    for n in unique_nums[1:]:
        if n > promo:
            normal = n
            break
    return normal, promo


def extract_prices_from_html(content: str) -> tuple[int, int]:
    """Coba ambil harga dari JSON-LD, meta tag, JSON internal TikTok/Tokopedia, atau teks Rp."""
    promo = 0
    normal = 0

    def to_int(val) -> int:
        if val is None:
            return 0
        digits = re.sub(r"[^\d]", "", str(val))
        if digits.isdigit():
            n = int(digits)
            if 1000 <= n <= 50_000_000:
                return n
        return 0

    # 1. Cek JSON-LD (application/ld+json)
    for match in re.finditer(
        r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        content,
        re.I | re.S,
    ):
        try:
            data = json.loads(match.group(1).strip())
            items = data if isinstance(data, list) else [data]
            for obj in items:
                if not isinstance(obj, dict):
                    continue
                offers = obj.get("offers")
                if isinstance(offers, dict):
                    promo = promo or to_int(offers.get("price") or offers.get("lowPrice"))
                    normal = normal or to_int(offers.get("highPrice"))
        except Exception:
            continue

    # 2. Cek meta product:price:amount / og:price:amount
    if not promo:
        m = re.search(
            r'<meta[^>]+property=["\'](?:product|og):price:amount["\'][^>]+content=["\']([^"\']+)["\']',
            content,
            re.I,
        )
        if m:
            promo = to_int(m.group(1))

    # 3. Cek key JSON internal TikTok / Tokopedia Shop (sale_price, real_price, price_val, dll.)
    promo_keys = [
        r'"real_price"\s*:\s*"?([^",}]+)"?',
        r'"sale_price_format"\s*:\s*"?([^",}]+)"?',
        r'"sale_price"\s*:\s*"?([^",}]+)"?',
        r'"promo_price"\s*:\s*"?([^",}]+)"?',
        r'"min_sku_price"\s*:\s*"?([^",}]+)"?',
        r'"min_price"\s*:\s*"?([^",}]+)"?',
        r'"price_val"\s*:\s*"?([^",}]+)"?',
        r'"price_str"\s*:\s*"?([^",}]+)"?',
        r'"price"\s*:\s*"?(?:Rp\.?\s*)?(\d[\d\.,]{3,12})"?',
    ]
    normal_keys = [
        r'"original_price_format"\s*:\s*"?([^",}]+)"?',
        r'"original_price"\s*:\s*"?([^",}]+)"?',
        r'"market_price_format"\s*:\s*"?([^",}]+)"?',
        r'"market_price"\s*:\s*"?([^",}]+)"?',
        r'"line_price"\s*:\s*"?([^",}]+)"?',
        r'"max_sku_price"\s*:\s*"?([^",}]+)"?',
        r'"max_price"\s*:\s*"?([^",}]+)"?',
    ]

    if not promo:
        for pat in promo_keys:
            m = re.search(pat, content, re.I)
            if m:
                val = to_int(m.group(1))
                if val:
                    promo = val
                    break

    if not normal:
        for pat in normal_keys:
            m = re.search(pat, content, re.I)
            if m:
                val = to_int(m.group(1))
                if val and val > promo:
                    normal = val
                    break

    # 4. Fallback terakhir di Layer 1: cari teks "RpXX.XXX" langsung di HTML
    if not promo:
        n_txt, p_txt = extract_prices_from_text(content)
        if p_txt:
            promo = p_txt
            if not normal and n_txt > promo:
                normal = n_txt

    if normal <= promo:
        normal = 0

    return normal, promo


def fetch_layer1_curl_cffi(url: str) -> dict:
    """Lapisan 1: Request ringan meniru TLS fingerprint Chrome."""
    result = {"title": "", "image": "", "normal_num": 0, "promo_num": 0, "source": "curl_cffi"}
    try:
        resp = cffi_requests.get(
            url,
            impersonate="chrome",
            allow_redirects=True,
            timeout=15,
            headers={"Accept-Language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7"},
        )
        content = resp.text or ""
        print(f"  [DEBUG curl_cffi] status={resp.status_code} len={len(content)} final_url={resp.url}")
        title_match = re.search(
            r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']',
            content,
            re.I,
        ) or re.search(r"<title[^>]*>([^<]+)</title>", content, re.I)

        img_match = re.search(
            r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']',
            content,
            re.I,
        )

        normal, promo = extract_prices_from_html(content)
        result["title"] = clean_text(title_match.group(1)) if title_match else ""
        result["image"] = html.unescape(img_match.group(1)).strip() if img_match else ""
        result["normal_num"] = normal
        result["promo_num"] = promo
    except Exception as e:
        print(f"  [Layer 1 curl_cffi] gagal: {e}")
    return result


def fetch_layer2_playwright(url: str, browser=None) -> dict:
    """Lapisan 2: Playwright hemat (blokir gambar, CSS, font, media)."""
    result = {"title": "", "image": "", "normal_num": 0, "promo_num": 0, "source": "playwright_lite"}
    own_playwright = None
    own_browser = None

    try:
        if browser is None:
            own_playwright = sync_playwright().start()
            own_browser = own_playwright.chromium.launch(headless=True)
            browser = own_browser

        context = browser.new_context(user_agent=USER_AGENT, locale="id-ID")
        page = context.new_page()

        # Blokir aset berat agar RAM & waktu muat jauh lebih irit
        def block_heavy_assets(route):
            if route.request.resource_type in ("image", "stylesheet", "font", "media"):
                return route.abort()
            return route.continue_()

        page.route("**/*", block_heavy_assets)

        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(3500)

        title = (
            page.locator('meta[property="og:title"]').get_attribute("content")
            or page.title()
        )
        image = page.locator('meta[property="og:image"]').get_attribute("content") or ""
        body_text = page.inner_text("body")

        normal, promo = extract_prices_from_text(body_text)
        if not promo:
            normal, promo = extract_prices_from_html(page.content())

        result["title"] = clean_text(title)
        result["image"] = image.strip()
        result["normal_num"] = normal
        result["promo_num"] = promo
        context.close()
    except Exception as e:
        print(f"  [Layer 2 Playwright] gagal: {e}")
    finally:
        if own_browser:
            own_browser.close()
        if own_playwright:
            own_playwright.stop()
    return result


def fetch_product_hybrid(url: str, shared_browser=None) -> dict:
    """Jalankan Layer 1 dulu; hanya panggil Playwright jika harga belum didapat."""
    l1 = fetch_layer1_curl_cffi(url)
    if l1["promo_num"] > 0 and l1["title"] and l1["image"]:
        print(f"  ✅ Berhasil via curl_cffi (hemat RAM): {l1['promo_num']}")
        return l1

    print("  ↪ Harga/meta belum lengkap di Layer 1, lanjut ke Playwright hemat...")
    l2 = fetch_layer2_playwright(url, browser=shared_browser)
    return {
        "title": l2["title"] or l1["title"],
        "image": l2["image"] or l1["image"],
        "normal_num": l2["normal_num"] or l1["normal_num"],
        "promo_num": l2["promo_num"] or l1["promo_num"],
        "source": l2["source"] if l2["promo_num"] > 0 else l1["source"],
    }
