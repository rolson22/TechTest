"""Example store parser — replace with real selectors for a live store."""
from bs4 import BeautifulSoup

from shared.models.product import Product


def parse(html: str, metadata: dict) -> list[Product]:
    soup = BeautifulSoup(html, "lxml")
    products: list[Product] = []

    for item in soup.select(".product-item"):
        name_el = item.select_one(".product-name")
        price_el = item.select_one(".product-price")
        sku_el = item.select_one("[data-sku]")

        if not name_el or not sku_el:
            continue

        price = None
        if price_el:
            try:
                price = float(price_el.get_text(strip=True).replace("$", "").replace(",", ""))
            except ValueError:
                pass

        products.append(
            Product(
                store="example",
                sku=sku_el["data-sku"],
                name=name_el.get_text(strip=True),
                price=price,
                availability="in_stock" if item.select_one(".in-stock") else "unknown",
                url=metadata.get("url", ""),
            )
        )

    return products
