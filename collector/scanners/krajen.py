import re
from urllib.parse import urljoin, urlsplit

from .common import Page, ProductData, ScanError, price_decimal, web_url


SCIEZKA_STRONY = re.compile(r"/kategoria-produktu/hot-wheels/(?:page/([1-9][0-9]*)/)?")


def next_page(html, url):
    biezacy = urlsplit(url)
    sciezka = SCIEZKA_STRONY.fullmatch(biezacy.path)
    if not sciezka:
        raise ScanError("Nieprawidłowy adres katalogu Krajen.")
    numer_strony = int(sciezka[1] or "1")
    kolejne = {}
    for link in html.select("a[href], link[rel~=next][href]"):
        adres = urljoin(url, link["href"])
        czesci = urlsplit(adres)
        sciezka = SCIEZKA_STRONY.fullmatch(czesci.path)
        if czesci.hostname != biezacy.hostname or not sciezka or not sciezka[1]:
            continue
        numer = int(sciezka[1])
        if numer > numer_strony:
            kolejne[numer] = adres
    if not kolejne:
        return None
    if numer_strony + 1 not in kolejne:
        raise ScanError("Brakuje linku do kolejnej strony katalogu Krajen.")
    return kolejne[numer_strony + 1]


def parse_page(html, url):
    produkty = []
    for karta in html.select(".products .product"):
        link = karta.select_one(
            ".woocommerce-loop-product__title a[href], a.woocommerce-loop-product__link[href]"
        ) or karta.select_one('a[href*="/modele/hot-wheels/"]:not([href*="add-to-cart"])')
        naglowek = karta.select_one(".woocommerce-loop-product__title, h2, h3") or link
        zdjecie = karta.select_one("img")
        nazwa = naglowek.get_text(" ", strip=True) if naglowek else ""
        if not nazwa and zdjecie:
            nazwa = zdjecie.get("alt", "").strip()
        if not link or not nazwa:
            raise ScanError("Karta Krajen nie zawiera nazwy lub adresu produktu.")

        adres = urlsplit(web_url(link["href"], url, same_host=True))
        identyfikator = next(
            (klasa[5:] for klasa in karta.get("class", []) if re.fullmatch(r"post-[0-9]+", klasa)),
            None,
        )
        cena = karta.select_one(".price ins .amount") or karta.select_one(".price .amount")
        obraz = (zdjecie.get("data-src") or zdjecie.get("src", "")) if zdjecie else ""
        produkty.append(ProductData(
            external_id=identyfikator or adres.path.rstrip("/"),
            name=nazwa,
            url=adres._replace(query="", fragment="").geturl(),
            price=price_decimal(cena.get_text(strip=True).removesuffix("zł")) if cena else None,
            image_url=web_url(obraz, url) if obraz and not obraz.startswith("data:") else "",
        ))
    return Page(produkty, next_page(html, url))
