import json
import os
import re
from datetime import datetime
from playwright.sync_api import sync_playwright

PRODUCTS_FILE = "products.json"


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
            url = item.get("affiliate_url", "")
            if not url:
                continue

            print(f"Cek ulang: {item.get('title', url)}")
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=30000)
                page.wait_for_timeout(4000)
                body_text = page.inner_text("body")
                normal_num, promo_num = extract_prices(body_text)

                # Update hanya jika harga baru berhasil terbaca (tidak menimpa jadi kosong)
                if promo_num > 0:
                    new_promo = format_rp(promo_num)
                    new_normal = format_rp(normal_num) if normal_num > 0 else ""
                    new_discount = (
                        f"{round((normal_num - promo_num) / normal_num * 100)}%"
                        if normal_num > promo_num > 0
                        else ""
                    )

                    if (
                        new_promo != item.get("promo_price")
                        or new_normal != item.get("normal_price")
                    ):
                        print(f"  Harga berubah: {item.get('promo_price')} -> {new_promo}")
                        item["promo_price"] = new_promo
                        item["normal_price"] = new_normal
                        item["discount"] = new_discount
                        item["badge"] = (
                            f"Diskon {new_discount}" if new_discount else "Promo Hari Ini"
                        )
                        updated_count += 1

                    item["updated_at"] = datetime.now().strftime("%d/%m/%Y %H:%M")
            except Exception as e:
                print(f"  Gagal cek {url}: {e}")

        browser.close()

    with open(PRODUCTS_FILE, "w", encoding="utf-8") as f:
        json.dump(products, f, ensure_ascii=False, indent=2)

    print(f"Selesai. {updated_count} produk mengalami perubahan harga.")


if __name__ == "__main__":
    main()
