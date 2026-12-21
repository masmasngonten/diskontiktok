import html
import json
import os
import re
import urllib.parse
from datetime import datetime, timedelta, timezone
from playwright.sync_api import sync_playwright

PRODUCTS_FILE = "products.json"
ISSUE_BODY = os.environ.get("ISSUE_BODY", "").strip()
ISSUE_NUMBER = os.environ.get("ISSUE_NUMBER", "0")
WIB = timezone(timedelta(hours=7))

# Kategori standar ala TikTok Shop
TIKTOK_CATEGORIES = {
    "Fashion Muslim": [
        "hijab", "jilbab", "bergo", "pashmina", "khimar", "mukena", "kerudung",
        "ciput", "gamis", "abayah", "abaya", "koko", "sarung", "peci", "songkok",
    ],
    "Kecantikan & Perawatan Diri": [
        "serum", "sunscreen", "toner", "moisturizer", "cleanser", "facial wash",
        "sabun muka", "masker wajah", "retinol", "niacinamide", "skincare", "lotion",
        "body wash", "body serum", "lip balm", "micellar", "lipstik", "lip tint",
        "lip cream", "bedak", "cushion", "foundation", "mascara", "eyeliner",
        "eyeshadow", "blush", "parfum", "deodorant", "shampoo", "hair", "catokan",
        "sisir", "makeup", "brow", "eyebrow", "alis", "slavina", "o.two.o",
    ],
    "Fashion Wanita": [
        "dress", "tunik", "blouse", "rok", "outer", "cardigan", "knitted", "bra",
        "tanktop", "heels", "wedges", "flatshoes", "tas wanita", "pajamas",
    ],
    "Fashion Pria": [
        "kemeja pria", "kaos pria", "celana chino", "celana jeans", "boxer",
        "jaket pria", "hoodie", "jersey", "sneakers", "sepatu pria",
    ],
    "Aksesoris Fashion": [
        "jam tangan", "kacamata", "ikat pinggang", "topi", "kaos kaki", "dompet",
        "tas", "ransel", "slingbag", "kalung", "gelang", "anting", "cincin",
    ],
    "Perlengkapan Rumah": [
        "termos", "tumbler", "botol minum", "rak", "sprei", "bantal", "selimut",
        "handuk", "karpet", "panci", "wajan", "piring", "gelas", "pisau", "lap",
        "pel", "sapu", "deterjen", "pewangi", "storage", "hanger", "dapur", "mug",
    ],
    "Handphone & Aksesoris": [
        "casing", "case hp", "tempered glass", "charger", "kabel data", "powerbank",
        "holder hp", "tripod", "ringlight", "stand hp", "adapter", "usb", "type c",
    ],
    "Elektronik": [
        "earphone", "headset", "tws", "speaker", "lampu", "kipas", "mouse",
        "keyboard", "mic", "kamera", "smartwatch", "blender", "setrika", "vacuum",
    ],
    "Makanan & Minuman": [
        "snack", "keripik", "coklat", "kopi", "teh", "susu", "bumbu", "sambal",
        "basreng", "mie", "madu", "kurma", "kue", "biskuit", "minuman", "frozen",
    ],
    "Ibu & Bayi": [
        "bayi", "baby", "popok", "diaper", "dot", "stroller", "baju anak",
        "mainan", "edukasi", "perlengkapan bayi",
    ],
    "Kesehatan": [
        "vitamin", "suplemen", "herbal", "obat", "masker medis", "termometer",
        "timbangan", "minyak kayu putih", "aromaterapi", "korset",
    ],
    "Olahraga & Outdoor": [
        "tenda", "matras", "yoga", "dumbbell", "sepeda", "helm", "jaket gunung",
        "botol olahraga", "sepatu lari", "running", "badminton", "raket",
    ],
}


def now_wib() -> str:
    return datetime.now(WIB).strftime("%d/%m/%Y %H:%M WIB")


def clean_text(text: str) -> str:
    if not text:
        return ""
    text = urllib.parse.unquote_plus(text)
    text = html.unescape(text)
    text = re.sub(r"\s*[\|\-–]\s*(TikTok Shop|TikTok|Tokopedia|Shopee).*$", "", text, flags=re.I)
    return re.sub(r"\s+", " ", text).strip()


def detect_category(title: str) -> str:
    t = title.lower()
    for cat, keywords in TIKTOK_CATEGORIES.items():
        if any(kw in t for kw in keywords):
            return cat
    return "Lainnya"


def format_rp(num: int) -> str:
    return "Rp" + f"{num:,}".replace(",", ".") if num > 0 else ""


def extract_prices(page_text: str) -> tuple[int, int]:
    matches = re.findall(r"Rp\s?([\d\.]+)", page_text)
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
            page.wait_for_timeout(5000)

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
    ts_wib = now_wib()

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
        category = detect_category(title)

        discount = ""
        if normal_num > promo_num > 0:
            discount = f"{round((normal_num - promo_num) / normal_num * 100)}%"

        products.insert(0, {
            "id": f"prod-{ISSUE_NUMBER}-{idx}-{int(datetime.now(WIB).timestamp())}",
            "title": title,
            "category": category,
            "normal_price": format_rp(normal_num) if normal_num > 0 else "",
            "promo_price": format_rp(promo_num) if promo_num > 0 else "Cek Harga Promo",
            "previous_promo_price": "",
            "discount": discount,
            "image": image,
            "affiliate_url": url,
            "badge": f"Diskon {discount}" if discount else "Promo Hari Ini",
            "inserted_at": ts_wib,
            "updated_at": ts_wib,
        })
        existing_urls.add(url)
        added += 1

    if added > 0:
        with open(PRODUCTS_FILE, "w", encoding="utf-8") as f:
            json.dump(products, f, ensure_ascii=False, indent=2)
        print(f"{added} produk ditambahkan.")


if __name__ == "__main__":
    main()
