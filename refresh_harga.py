import json
import os
from datetime import datetime, timedelta, timezone
from playwright.sync_api import sync_playwright
from scraper_hybrid import fetch_layer1_curl_cffi, fetch_layer2_playwright
from update_produk import detect_category, format_rp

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
    curl_ok = 0
    pw_used = 0
    ts_wib = now_wib()

    pw_instance = None
    shared_browser = None

    try:
        for item in products:
            new_cat = detect_category(item.get("title", ""))
            if new_cat != item.get("category"):
                item["category"] = new_cat

            if not item.get("inserted_at"):
                item["inserted_at"] = item.get("updated_at") or ts_wib

            url = item.get("affiliate_url", "")
            if not url:
                continue

            print(f"Cek ulang: {item.get('title', url)}")

            # Layer 1: curl_cffi (irit RAM & cepat)
            meta = fetch_layer1_curl_cffi(url)
            if meta["promo_num"] > 0:
                curl_ok += 1
                print(f"  ✅ Layer 1 (curl_cffi): {meta['promo_num']}")
            else:
                # Layer 2: Lazy launch Playwright hemat hanya saat dibutuhkan
                if shared_browser is None:
                    pw_instance = sync_playwright().start()
                    shared_browser = pw_instance.chromium.launch(headless=True)
                pw_used += 1
                print("  ↪ Fallback ke Layer 2 (Playwright hemat)...")
                meta = fetch_layer2_playwright(url, browser=shared_browser)

            promo_num = meta["promo_num"]
            normal_num = meta["normal_num"]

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

                item["scrape_source"] = meta.get("source", "")
                item["updated_at"] = ts_wib
                item["last_checked_at"] = ts_wib
    finally:
        if shared_browser:
            shared_browser.close()
        if pw_instance:
            pw_instance.stop()

    with open(PRODUCTS_FILE, "w", encoding="utf-8") as f:
        json.dump(products, f, ensure_ascii=False, indent=2)

    print(
        f"Selesai ({ts_wib}). Berubah: {updated_count} | "
        f"Via curl_cffi: {curl_ok} | Via Playwright: {pw_used}"
    )


if __name__ == "__main__":
    main()
