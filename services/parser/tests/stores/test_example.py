from src.stores.example import parse


SAMPLE_HTML = """
<html><body>
  <div class="product-item">
    <span class="product-name">Widget Pro</span>
    <span class="product-price">$29.99</span>
    <div data-sku="WGT-001" class="in-stock"></div>
  </div>
  <div class="product-item">
    <span class="product-name">Gadget Plus</span>
    <span class="product-price">$49.00</span>
    <div data-sku="GDG-002"></div>
  </div>
  <div class="product-item">
    <span class="product-name">No SKU item</span>
  </div>
</body></html>
"""


def test_parse_returns_products():
    products = parse(SAMPLE_HTML, {"url": "https://example.com/products"})
    assert len(products) == 2


def test_parse_product_fields():
    products = parse(SAMPLE_HTML, {"url": "https://example.com/products"})
    widget = next(p for p in products if p.sku == "WGT-001")
    assert widget.name == "Widget Pro"
    assert widget.price == 29.99
    assert widget.availability == "in_stock"
    assert widget.store == "example"


def test_parse_availability_unknown_when_not_in_stock():
    products = parse(SAMPLE_HTML, {"url": "https://example.com/products"})
    gadget = next(p for p in products if p.sku == "GDG-002")
    assert gadget.availability == "unknown"


def test_parse_skips_items_without_sku():
    products = parse(SAMPLE_HTML, {"url": "https://example.com/products"})
    names = [p.name for p in products]
    assert "No SKU item" not in names
