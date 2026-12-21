import html
import json
import os
import re
import urllib.parse
import urllib.request
from datetime import datetime

PRODUCTS_FILE = "products.json"
ISSUE_BODY = os.environ.get("ISSUE_BODY", "").strip()
ISSUE_NUMBER = os.environ.get("ISSUE_NUMBER", "0")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7",
}

CATEGORY_KEYWORDS = {
    "Hijab": ["hijab", "jilbab", "bergo", "pashmina", "khimar", "mukena", "kerudung", "ciput"],
    "Fashion": [
        "gamis", "baju", "kaos", "kemeja", "celana", "rok", "jaket", "hoodie",
        "dress", "tunik", "blouse", "sweater", "sepatu", "sandal", "tas", "dompet",
        "jam tangan", "kacamata", "ikat pinggang", "topi", "kaos kaki", "piyama",
    ],
    "Skincare": [
        "serum", "sunscreen", "toner", "moisturizer", "cleanser", "facial wash",
        "sabun muka", "masker wajah", "retinol", "niacinamide", "skincare", "lotion",
        "body wash", "body serum", "lip balm", "micellar",
    ],
    "Kecantikan": [
        "lipstik", "lip tint", "lip cream", "bedak", "cushion", "foundation",
        "mascara", "eyeliner", "eyeshadow", "blush", "parfum", "deodorant",
        "shampoo", "hair", "catokan", "sisir", "makeup",
    ],
    "Elektronik": [
        "earphone", "headset", "tws", "speaker", "charger", "kabel", "powerbank",
        "lampu", "kipas", "mouse", "keyboard", "casing", "case hp", "holder",
        "tripod", "mic", "kamera", "smartwatch", "usb", "adapter", "blender",
    ],
    "Rumah Tangga": [
        "rak", "sprei", "bantal", "selimut", "handuk", "karpet", "panci", "wajan",
        "piring", "gelas", "botol", "tumbler", "pisau", "lap", "pel", "sapu",
        "deterjen", "pewangi", "kotak penyimpanan", "storage", "hanger", "dapur",
    ],
    "Makanan": [
        "snack", "keripik", "coklat", "kopi", "teh", "susu", "bumbu", "sambal",
        "basreng", "mie", "madu", "kurma", "kue", "biskuit", "minuman",
    ],
    "Ibu & Bayi": [
        "bayi", "baby", "popok", "diaper", "dot", "stroller", "baju anak",
        "mainan", "edukasi", "perlengkapan bayi",
    ],
}


def resolve_redirect(url: str) -> str:
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            final_url = resp.geturl()
            print(f"Resolved URL: {final_url}")
            return final_url
    except Exception as e:
        print(f"Gagal resolve redirect: {e}")
        return url


def clean_text(text: str) -> str:
    if not text:
        return ""
    text = urllib.parse.unquote_plus(text)
    text = html.unescape(text)
    # Hapus embel-embel nama platform di akhir judul
    text = re.sub(r"\s*[\|\-–]\s*(TikTok Shop|TikTok|Tokopedia|Shopee).*$", "", text, flags=re.I)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def detect_category(title: str, description: str = "") -> str:
    combined = f"{title} {description}".lower()
    for category, keywords in CATEGORY_KEYWORDS.items():
        if any(kw in combined for kw in keywords):
            return category
    return "Lainnya"


def parse_price(text: str) -> int:
    digits = re.sub(r"[^\d]", "", str(text or ""))
    return int(digits) if digits else 0


def format_rp(num: int) -> str:
    return "Rp" + f"{num:,}".replace(",", ".") if num > 0 else ""


def extract_prices_from_html(content: str) -> tuple[int, int]:
    """Mencoba mengambil (harga_normal, harga_promo) dari JSON-LD atau meta tag."""
    promo = 0
    normal = 0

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
                    price_val = offers.get("price") or offers.get("lowPrice")
                    high_val = offers.get("highPrice")
                    if price_val:
                        promo = int(float(str(price_val).replace(",", "")))
                    if high_val:
                        normal = int(float(str(high_val).replace(",", "")))
        except Exception:
            continue

    # 2. Cek meta product:price:amount
    if not promo:
        m = re.search(
            r'<meta[^>]+property=["\'](?:product|og):price:amount["\'][^>]+content=["\']([^"\']+)["\']',
            content,
            re.I,
        )
        if m:
            try:
                promo = int(float(m.group(1).replace(",", "")))
            except Exception:
                pass

    # 3. Cek regex JSON internal (contoh: "sale_price" / "original_price")
    if not promo:
        m = re.search(r'"(?:sale_price|promo_price|min_price|price)"\s*:\s*"?(?:Rp\.?\s*)?(\d{4,8})"?', content)
        if m:
            promo = int(m.group(1))
    if not normal:
        m = re.search(r'"(?:original_price|market_price|max_price|line_price)"\s*:\s*"?(?:Rp\.?\s*)?(\d{4,8})"?', content)
        if m:
            normal = int(m.group(1))

    if normal <= promo:
        normal = 0

    return normal, promo


def fetch_og_direct(url: str) -> dict:
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            content = resp.read().decode("utf-8", errors="ignore")

            title_match = re.search(
                r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']',
                content,
                re.I,
            ) or re.search(r"<title[^>]*>([^<]+)</title>", content, re.I)

            desc_match = re.search(
                r'<meta[^>]+(?:property=["\']og:description["\']|name=["\']description["\'])[^>]+content=["\']([^"\']+)["\']',
                content,
                re.I,
            )

            img_match = re.search(
                r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']',
                content,
                re.I,
            )

            normal, promo = extract_prices_from_html(content)

            return {
                "title": clean_text(title_match.group(1)) if title_match else "",
                "description": clean_text(desc_match.group(1)) if desc_match else "",
                "image": html.unescape(img_match.group(1)).strip() if img_match else "",
                "normal_num": normal,
                "promo_num": promo,
            }
    except Exception as e:
        print(f"Direct OG error: {e}")
    return {"title": "", "description": "", "image": "", "normal_num": 0, "promo_num": 0}


def fetch_og_microlink(url: str) -> dict:
    api_url = "https://api.microlink.io/?url=" + urllib.parse.quote(url, safe="")
    req = urllib.request.Request(api_url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if data.get("status") == "success" and data.get("data"):
                d = data["data"]
                img = d.get("image", {})
                return {
                    "title": clean_text(d.get("title") or ""),
                    "description": clean_text(d.get("description") or ""),
                    "image": (img.get("url") if isinstance(img, dict) else "") or "",
                }
    except Exception as e:
        print(f"Microlink error: {e}")
    return {"title": "", "description": "", "image": ""}


def fetch_product_meta(url: str) -> dict:
    final_url = resolve_redirect(url)
    og = fetch_og_direct(final_url)
    if not (og["title"] and og["image"]):
        ml = fetch_og_microlink(final_url)
        og["title"] = og["title"] or ml["title"]
        og["description"] = og["description"] or ml["description"]
        og["image"] = og["image"] or ml["image"]
    return og


def parse_issue_items(body: str) -> list[dict]:
    """
    Mendukung dua mode input:
    1) Cukup paste 1 atau banyak URL saja (satu URL per baris).
    2) Format key:value lama jika ingin override manual.
    """
    urls = []
    overrides = {}

    for line in body.splitlines():
        line = line.strip()
        if not line:
            continue

        if re.match(r"^https?://", line, re.I):
            urls.append(line)
        elif ":" in line:
            key, val = line.split(":", 1)
            k = key.strip().lower()
            v = val.strip()
            if k in ("link", "url") and v:
                urls.append(v)
            elif k in ("kategori", "category"):
                overrides["category"] = v
            elif k in ("normal", "harga normal", "harga_normal"):
                overrides["normal_price"] = v
            elif k in ("promo", "harga promo", "harga_promo"):
                overrides["promo_price"] = v
            elif k in ("badge", "label"):
                overrides["badge"] = v
            elif k in ("judul", "title"):
                overrides["title"] = v
            elif k in ("gambar", "image", "foto"):
                overrides["image"] = v
            elif k in ("deskripsi", "description"):
                overrides["description"] = v

    # Hilangkan duplikat URL di dalam 1 issue
    unique_urls = list(dict.fromkeys(urls))
    return [{"affiliate_url": u, **overrides} for u in unique_urls]


def main():
    if not ISSUE_BODY:
        print("Issue body kosong, berhenti.")
        return

    items = parse_issue_items(ISSUE_BODY)
    if not items:
        print("Tidak ada URL produk ditemukan di issue.")
        return

    products = []
    if os.path.exists(PRODUCTS_FILE):
        with open(PRODUCTS_FILE, "r", encoding="utf-8") as f:
            products = json.load(f)

    existing_urls = {p.get("affiliate_url") for p in products}
    added_count = 0

    for idx, item in enumerate(items, start=1):
        url = item["affiliate_url"]
        if url in existing_urls:
            print(f"Lewati (sudah ada): {url}")
            continue

        print(f"Memproses ({idx}/{len(items)}): {url}")
        meta = fetch_product_meta(url)
        print("Hasil meta:", meta)

        title = clean_text(item.get("title") or meta["title"]) or "Produk Promo TikTok"
        description = clean_text(item.get("description") or meta["description"])
        image = item.get("image") or meta["image"] or "https://via.placeholder.com/400x400?text=Promo+TikTok"
        category = item.get("category") or detect_category(title, description)

        normal_num = parse_price(item.get("normal_price")) or meta["normal_num"]
        promo_num = parse_price(item.get("promo_price")) or meta["promo_num"]

        discount = ""
        if normal_num > promo_num > 0:
            discount = f"{round((normal_num - promo_num) / normal_num * 100)}%"

        badge = item.get("badge") or (f"Diskon {discount}" if discount else "Promo Hari Ini")

        new_product = {
            "id": f"prod-{ISSUE_NUMBER}-{idx}-{int(datetime.now().timestamp())}",
            "title": title,
            "description": description,
            "category": category,
            "normal_price": format_rp(normal_num) if normal_num > 0 else "",
            "promo_price": format_rp(promo_num) if promo_num > 0 else "Cek Harga Promo",
            "discount": discount,
            "image": image,
            "affiliate_url": url,
            "badge": badge,
            "updated_at": datetime.now().strftime("%d/%m/%Y"),
        }

        products.insert(0, new_product)
        existing_urls.add(url)
        added_count += 1
        print(f"Ditambahkan: {title} | Kategori: {category} | Promo: {new_product['promo_price']}")

    if added_count > 0:
        with open(PRODUCTS_FILE, "w", encoding="utf-8") as f:
            json.dump(products, f, ensure_ascii=False, indent=2)
        print(f"Total {added_count} produk baru disimpan.")
    else:
        print("Tidak ada produk baru yang ditambahkan.")


if __name__ == "__main__":
    main()
