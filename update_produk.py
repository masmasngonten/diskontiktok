import html
import json
import os
import re
import urllib.parse
from datetime import datetime
from playwright.sync_api import sync_playwright

PRODUCTS_FILE = "products.json"
ISSUE_BODY = os.environ.get("ISSUE_BODY", "").strip()
ISSUE_NUMBER = os.environ.get("ISSUE_NUMBER", "0")


def clean_text(text: str) -> str:
    if not text:
        return ""
    text = urllib.parse.unquote_plus(text)
    text = html.unescape(text)
    text = re.sub(r"\s*[\|\-–]\s*(TikTok Shop|TikTok|Tokopedia|Shopee).*$", "", text, flags=re.I)
    return re.sub(r"\s+", " ", text).strip()


def format_rp(num: int) -> str:
    return "Rp" + f"{num:,}".replace(",", ".") if num > 0 else ""


def extract_prices(page_text: str) -> tuple[int, int]:
    """Cari semua harga Rp di halaman, lalu ambil promo & normal yang masuk akal."""
    matches = re.findall(r"Rp\s?([\d\.]+)", page_text)
    nums = []
    for m in matches:
        digits = re.sub(r"[^\d]", "", m)
        if digits.isdigit():
            val = int(digits)
            # Filter angka wajar produk (Rp1.000 - Rp50.000.000)
            if 1000 <= val <= 50_000_000:
                nums.append(val)

    if not nums:
        return 0, 0

    # Hapus duplikat dengan tetap menjaga urutan kemunculan
    unique_nums = list(dict.fromkeys(nums))
    promo = unique_nums[0]
    normal = 0
    for n in unique_nums[1:]:
        if n > promo:
            normal = n
            break
    return normal, promo


def fetch_with_playwright(url: str) -> dict:
    result = {"title": "", "image": "", "normal_num": 0, "promo_num": 0}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/122.0.0.0 Safari/537.36"
            ),
            locale="id-ID",
        )
        page = context.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(5000)  # Tunggu JS memuat harga

            title = (
                page.locator('meta[property="og:title"]').get_attribute("content")
                or page.title()
            )
            image = page.locator('meta[property="og:image"]').get_attribute("content") or ""
            body_text = page.inner_text("body")

            normal, promo = extract_prices(body_text)
            result = {
                "title": clean_text(title),
                "image": image.strip(),
                "normal_num": normal,
                "promo_num": promo,
            }
        except Exception as e:
            print(f"Playwright error: {e}")
        finally:
            browser.close()
    return result


def main():
    if not ISSUE_BODY:
        print("Issue body kosong.")
        return

    urls = list(dict.fromkeys(re.findall(r"https?://\S+", ISSUE_BODY)))
    if not urls:
        print("Tidak ada URL di issue.")
        return

    products = []
    if os.path.exists(PRODUCTS_FILE):
        with open(PRODUCTS_FILE, "r", encoding="utf-8") as f:
            products = json.load(f)

    existing_urls = {p.get("affiliate_url") for p in products}
    added = 0

    for idx, url in enumerate(urls, start=1):
        if url in existing_urls:
            print(f"Lewati (duplikat): {url}")
            continue

        print(f"Memproses ({idx}/{len(urls)}): {url}")
        meta = fetch_with_playwright(url)
        print("Hasil Playwright:", meta)

        title = meta["title"] or "Produk Promo TikTok"
        image = meta["image"] or "https://via.placeholder.com/400x400?text=Promo+TikTok"
        normal_num = meta["normal_num"]
        promo_num = meta["promo_num"]

        discount = ""
        if normal_num > promo_num > 0:
            discount = f"{round((normal_num - promo_num) / normal_num * 100)}%"

        products.insert(0, {
            "id": f"prod-{ISSUE_NUMBER}-{idx}-{int(datetime.now().timestamp())}",
            "title": title,
            "category": "Promo",
            "normal_price": format_rp(normal_num) if normal_num > 0 else "",
            "promo_price": format_rp(promo_num) if promo_num > 0 else "Cek Harga Promo",
            "discount": discount,
            "image": image,
            "affiliate_url": url,
            "badge": f"Diskon {discount}" if discount else "Promo Hari Ini",
            "updated_at": datetime.now().strftime("%d/%m/%Y"),
        })
        existing_urls.add(url)
        added += 1

    if added > 0:
        with open(PRODUCTS_FILE, "w", encoding="utf-8") as f:
            json.dump(products, f, ensure_ascii=False, indent=2)
        print(f"{added} produk ditambahkan.")


if __name__ == "__main__":
    main()
