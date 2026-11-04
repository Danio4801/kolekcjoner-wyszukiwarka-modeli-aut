import re
from urllib.parse import urlsplit

from .common import Page, ProductData, ScanError, next_page, price_decimal, web_url

WZOR_CENY = re.compile(r"(\d[\d\s]*,\d{2})\s*zł")


def product_key(url):
    sciezka = urlsplit(url).path
    wariant_ubrania = re.search(r"-(i[A-Za-z][A-Za-z0-9-]*)/i\d+$", sciezka)
    if wariant_ubrania:
        return wariant_ubrania.group(1)
    identyfikator = re.search(r"-i(\d+)$", sciezka)
    if identyfikator:
        return identyfikator.group(1)
    return re.sub(r"/i\d+$", "", sciezka)


def adres_zdjecia(karta, url):
    zdjecia = karta.select("img, picture source")
    for atrybut in ("data-src", "data-original", "data-srcset", "srcset", "src"):
        for zdjecie in zdjecia:
            adres = zdjecie.get(atrybut, "").strip()
            if atrybut.endswith("srcset"):
                czesci = adres.split(",", 1)[0].split(maxsplit=1)
                adres = czesci[0] if czesci else ""
            if not adres or adres.startswith(("data:", "#")):
                continue
            try:
                adres = web_url(adres, url)
                nazwa_pliku = urlsplit(adres).path.rsplit("/", 1)[-1].lower()
            except (ScanError, ValueError):
                continue
            if nazwa_pliku and "placeholder" not in nazwa_pliku and not nazwa_pliku.startswith(("no-image.", "spacer.")):
                return adres
    return ""


def parse_page(html, url):
    karty = html.select(".complex-product")
    produkty = []
    for karta in karty:
        link = karta.select_one('a[href*="/pl/pl/p/"][title]')
        if not link or not link["title"].strip():
            raise ScanError("Karta Smyka nie zawiera nazwy lub adresu produktu.")
        adres = web_url(link["href"].split("?")[0], url, same_host=True)
        pole_ceny = karta.select_one(".complex-product__price")
        cena = WZOR_CENY.search(pole_ceny.get_text(" ", strip=True)) if pole_ceny else None
        produkty.append(ProductData(
            external_id=product_key(adres),
            name=link["title"].strip(),
            url=adres,
            price=price_decimal(cena.group(1)) if cena else None,
            image_url=adres_zdjecia(link, url) or adres_zdjecia(karta, url),
        ))
    kolejna = next_page(html, url, "p")
    if kolejna is not None:
        return Page(produkty, kolejna)

    przycisk = html.select_one(".pagination__next")
    ostatnia_strona = przycisk is not None and (
        "disabled" in przycisk.get("class", [])
        or przycisk.select_one('[aria-disabled="true"]') is not None
    )
    licznik = html.select_one(".grid__headline--find span")
    liczba = re.search(r"\d+", licznik.get_text()) if licznik else None
    jedna_strona = liczba is not None and int(liczba.group()) == len(karty)
    if not ostatnia_strona and not jedna_strona:
        raise ScanError("Nie można potwierdzić końca katalogu Smyka. Zweryfikuj paginację.")
    return Page(produkty, None)
