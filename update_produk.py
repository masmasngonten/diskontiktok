import json
import os
import re
import urllib.parse
import urllib.request
from datetime import datetime

PRODUCTS_FILE = "products.json"
ISSUE_BODY = os.environ.get("ISSUE_BODY", "").strip()
ISSUE_NUMBER = os.environ.get("ISSUE_NUMBER", "0")


def fetch_og(url: str) -> dict:
    api_url = "https://api.microlink.io/?url=" + urllib.parse.quote(url, safe="")
    req = urllib.request.Request(api_url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if data.get("status") == "success" and data.get("data"):
                d = data["data"]
                img = d.get("image", {})
                return {
                    "title": d.get("title") or "",
                    "image": img.get("url") if isinstance(img, dict) else "",
                }
    except Exception as e:
        print(f"Gagal ambil OG: {e}")
    return {"title": "", "image": ""}


def parse_price(text: str) -> int:
    digits = re.sub(r"[^\d]", "", text or "")
    return int(digits) if digits else 0


def format_rp(num: int) -> str:
    return "Rp" + f"{num:,}".replace(",", ".") if num > 0 else ""


def parse_issue(body: str) -> dict:
    result = {
        "affiliate_url": "",
        "category": "Lainnya",
        "normal_price": "",
        "promo_price": "",
        "badge": "Promo",
        "title": "",
        "image": "",
    }
    for line in body.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("http") and not result["affiliate_url"]:
            result["affiliate_url"] = line
        elif ":" in line:
            key, val = line.split(":", 1)
            k = key.strip().lower()
            v = val.strip()
            if k in ("link", "url"):
                result["affiliate_url"] = v
            elif k in ("kategori", "category"):
                result["category"] = v
            elif k in ("normal", "harga normal", "harga_normal"):
                result["normal_price"] = v
            elif k in ("promo", "harga promo", "harga_promo"):
                result["promo_price"] = v
            elif k in ("badge", "label"):
                result["badge"] = v
            elif k in ("judul", "title"):
                result["title"] = v
            elif k in ("gambar", "image", "foto"):
                result["image"] = v
    return result


def main():
    if not ISSUE_BODY:
        print("Issue body kosong, berhenti.")
        return

    item = parse_issue(ISSUE_BODY)
    if not item["affiliate_url"]:
        print("Tidak ada URL produk di issue.")
        return

    og = fetch_og(item["affiliate_url"])
    title = item["title"] or og["title"] or "Produk Promo TikTok"
    image = item["image"] or og["image"] or "https://via.placeholder.com/400x400?text=Promo+TikTok"

    normal_num = parse_price(item["normal_price"])
    promo_num = parse_price(item["promo_price"])
    discount = ""
    if normal_num > promo_num > 0:
        discount = f"{round((normal_num - promo_num) / normal_num * 100)}%"

    new_product = {
        "id": f"prod-{ISSUE_NUMBER}-{int(datetime.now().timestamp())}",
        "title": title,
        "category": item["category"],
        "normal_price": format_rp(normal_num) or item["normal_price"],
        "promo_price": format_rp(promo_num) or item["promo_price"] or "Cek di TikTok",
        "discount": discount,
        "image": image,
        "affiliate_url": item["affiliate_url"],
        "badge": item["badge"],
        "updated_at": datetime.now().strftime("%d/%m/%Y"),
    }

    products = []
    if os.path.exists(PRODUCTS_FILE):
        with open(PRODUCTS_FILE, "r", encoding="utf-8") as f:
            products = json.load(f)

    # Tambahkan ke paling atas
    products.insert(0, new_product)

    with open(PRODUCTS_FILE, "w", encoding="utf-8") as f:
        json.dump(products, f, ensure_ascii=False, indent=2)

    print("Berhasil menambahkan:", new_product["title"])


if __name__ == "__main__":
    main()
