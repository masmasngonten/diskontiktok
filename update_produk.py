import json
import os
import re
from datetime import datetime, timedelta, timezone
from scraper_hybrid import fetch_product_hybrid

PRODUCTS_FILE = "products.json"
ISSUE_BODY = os.environ.get("ISSUE_BODY", "").strip()
ISSUE_NUMBER = os.environ.get("ISSUE_NUMBER", "0")
WIB = timezone(timedelta(hours=7))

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


def detect_category(title: str) -> str:
    t = title.lower()
    for cat, keywords in TIKTOK_CATEGORIES.items():
        if any(kw in t for kw in keywords):
            return cat
    return "Lainnya"


def format_rp(num: int) -> str:
    return "Rp" + f"{num:,}".replace(",", ".") if num > 0 else ""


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
        meta = fetch_product_hybrid(url)
        print("Hasil Hybrid:", meta)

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
            "scrape_source": meta.get("source", ""),
            "inserted_at": ts_wib,
            "updated_at": ts_wib,
            "last_checked_at": ts_wib,
        })
        existing_urls.add(url)
        added += 1

    if added > 0:
        with open(PRODUCTS_FILE, "w", encoding="utf-8") as f:
            json.dump(products, f, ensure_ascii=False, indent=2)
        print(f"{added} produk ditambahkan.")


if __name__ == "__main__":
    main()
