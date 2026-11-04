import re
import time
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from urllib.parse import parse_qs, urljoin, urlsplit

import requests
from bs4 import BeautifulSoup


class ScanError(Exception):
    pass


@dataclass(frozen=True)
class ProductData:
    external_id: str
    name: str
    url: str
    price: Decimal | None = None
    image_url: str = ""


@dataclass(frozen=True)
class Page:
    products: list[ProductData]
    next_url: str | None


def price_decimal(wartosc):
    if wartosc is None or wartosc == "":
        return None
    tekst = re.sub(r"\s", "", str(wartosc)).replace(",", ".")
    try:
        cena = Decimal(tekst)
    except InvalidOperation as exc:
        raise ScanError("Nie udało się odczytać ceny produktu.") from exc
    if not cena.is_finite() or cena < 0 or cena >= Decimal("100000000"):
        raise ScanError("Nieprawidłowa cena produktu.")
    return cena.quantize(Decimal("0.01"))


def web_url(wartosc, baza, same_host=False):
    url = urljoin(baza, str(wartosc or ""))
    adres = urlsplit(url)
    if adres.scheme not in {"http", "https"} or not adres.hostname:
        raise ScanError("Nieprawidłowy adres w danych sklepu.")
    if same_host and adres.hostname != urlsplit(baza).hostname:
        raise ScanError("Adres produktu lub kolejnej strony prowadzi poza sklep.")
    return url


def next_page(html, url, parametr):
    biezacy = urlsplit(url)
    try:
        numer_strony = int(parse_qs(biezacy.query).get(parametr, ["1"])[0])
    except ValueError as exc:
        raise ScanError("Nieprawidłowy numer strony.") from exc
    kolejne = []
    for link in html.select("a[href]"):
        adres = urljoin(url, link["href"])
        czesci = urlsplit(adres)
        if (czesci.netloc, czesci.path) != (biezacy.netloc, biezacy.path):
            continue
        numer = parse_qs(czesci.query).get(parametr, [""])[0]
        if numer.isdigit() and int(numer) > numer_strony:
            kolejne.append((int(numer), adres))
    if not kolejne:
        return None
    numer, adres = min(kolejne)
    if numer != numer_strony + 1:
        raise ScanError("Brakuje linku do kolejnej strony katalogu.")
    return adres


def fetch_catalog(url, parser, *, delay=1.5, max_pages=50, session=None):
    wlasna_sesja = session is None
    sesja = session or requests.Session()
    sesja.headers.update({
        "User-Agent": "Kolekcjoner/1.0 (personal product monitor)",
        "Accept-Language": "pl-PL,pl;q=0.9",
    })
    produkty = {}
    odwiedzone = set()
    try:
        for numer in range(1, max_pages + 1):
            if url in odwiedzone:
                raise ScanError("Paginacja zapętliła się. Poprzednie dane pozostają bez zmian.")
            odwiedzone.add(url)
            if numer > 1:
                time.sleep(delay)
            try:
                odpowiedz = sesja.get(url, timeout=(10, 30))
                odpowiedz.raise_for_status()
            except requests.RequestException as exc:
                raise ScanError(f"Błąd pobierania strony {numer}: {exc}") from exc
            if urlsplit(odpowiedz.url).hostname != urlsplit(url).hostname:
                raise ScanError("Sklep przekierował żądanie poza swoją domenę.")
            html = BeautifulSoup(odpowiedz.content, "html.parser")
            strona = parser(html, url)
            if not strona.products:
                raise ScanError("Brak kart produktów. Sprawdź adres i strukturę strony.")
            poprzednia_liczba = len(produkty)
            for produkt in strona.products:
                produkty[produkt.external_id] = produkt
            if len(produkty) == poprzednia_liczba:
                raise ScanError("Kolejna strona powtarza produkty; nie można potwierdzić kompletności.")
            if strona.next_url is None:
                return list(produkty.values())
            url = web_url(strona.next_url, url, same_host=True)
        raise ScanError("Przekroczono limit stron. Katalog nie został zapisany.")
    finally:
        if wlasna_sesja:
            sesja.close()
