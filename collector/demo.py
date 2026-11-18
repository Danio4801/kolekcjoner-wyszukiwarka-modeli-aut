from decimal import Decimal

from .scanners.common import ProductData

DEMO_PRODUCTS = {
    ("smyk", "hot-wheels"): [
        ("hw-porsche", "Hot Wheels Porsche 911 GT3", "39.99"),
        ("hw-ferrari", "Hot Wheels Ferrari Testarossa", "24.99"),
        ("hw-nissan", "Hot Wheels Nissan Skyline GT-R", "19.99"),
    ],
    ("smyk", "bburago"): [
        ("bb-ferrari", "Bburago Ferrari F40 1:24", "89.99"),
        ("bb-porsche", "Bburago Porsche 911 1:24", "79.99"),
    ],
    ("krajen", "hot-wheels"): [
        ("krajen-hw-porsche", "Hot Wheels Porsche 935 — zestaw 2 pojazdów", "99.99"),
        ("krajen-hw-liberty", "Hot Wheels Nissan Liberty Walk", "34.99"),
    ],
}


def initial_products(zrodlo):
    klucz_zrodla = (zrodlo.store.slug, zrodlo.manufacturer.slug)
    return [
        ProductData(klucz, nazwa, zrodlo.url, Decimal(cena))
        for klucz, nazwa, cena in DEMO_PRODUCTS[klucz_zrodla]
    ]
