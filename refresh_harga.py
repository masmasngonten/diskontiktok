import json
import os
import re
from datetime import datetime, timedelta, timezone
from playwright.sync_api import sync_playwright
from update_produk import detect_category, format_rp, extract_prices

PRODUCTS_FILE = "products.json"
WIB = timezone(timedelta(hours=7))


def now_wib() -> str:
    return datetime.now(WIB).strftime("%d/%m/%Y %H:%M WIB")


def main():
    if not os.path.exists(PRODUCTS_FILE):
        print("products.json tidak ditemukan.")
        return

    with open(PRODUCTS_FILE, "r", encoding="utf-8") as f:
        products = json.load(f)

    if not products:
        print("Tidak ada produk untuk dicek.")
        return

    updated_count = 0
    ts_wib = now_wib()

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

        for item in products:
            # Rapikan kategori lama agar otomatis sesuai TikTok Shop
            new_cat = detect_category(item.get("title", ""))
            if new_cat != item.get("category"):
                item["category"] = new_cat

            # Pastikan inserted_at ada
            if not item.get("inserted_at"):
                item["inserted_at"] = item.get("updated_at") or ts_wib

            url = item.get("affiliate_url", "")
            if not url:
                continue

            print(f"Cek ulang: {item.get('title', url)}")
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=30000)
                page.wait_for_timeout(4000)
                body_text = page.inner_text("body")
                normal_num, promo_num = extract_prices(body_text)

                if promo_num > 0:
                    new_promo = format_rp(promo_num)
                    new_normal = format_rp(normal_num) if normal_num > 0 else ""
                    new_discount = (
                        f"{round((normal_num - promo_num) / normal_num * 100)}%"
                        if normal_num > promo_num > 0
                        else ""
                    )

                    old_promo = item.get("promo_price", "")
                    if new_promo != old_promo or new_normal != item.get("normal_price"):
                        print(f"  Harga berubah: {old_promo} -> {new_promo}")
                        item["previous_promo_price"] = old_promo if old_promo != "Cek Harga Promo" else ""
                        item["promo_price"] = new_promo
                        item["normal_price"] = new_normal
                        item["discount"] = new_discount
                        item["badge"] = f"Diskon {new_discount}" if new_discount else "Promo Hari Ini"
                        updated_count += 1

                    item["updated_at"] = ts_wib
                    item["last_checked_at"] = ts_wib
            except Exception as e:
                print(f"  Gagal cek {url}: {e}")

        browser.close()

    with open(PRODUCTS_FILE, "w", encoding="utf-8") as f:
        json.dump(products, f, ensure_ascii=False, indent=2)

    print(f"Selesai ({ts_wib}). {updated_count} produk mengalami perubahan harga.")


if __name__ == "__main__":
    main()
