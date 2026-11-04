from django.db import transaction
from django.utils import timezone

from .models import Product, Scan, Source
from .scanners import smyk
from .scanners.common import ScanError, fetch_catalog

PARSERS = {"smyk": smyk.parse_page}


@transaction.atomic
def save_catalog(zrodlo, oferty):
    if not oferty:
        raise ScanError("Pusty katalog nie zastąpi poprzednich danych.")
    if len({oferta.external_id for oferta in oferty}) != len(oferty):
        raise ScanError("Katalog zawiera powielone identyfikatory.")
    zrodlo = Source.objects.get(pk=zrodlo.pk)
    pierwszy_skan = zrodlo.last_success is None
    teraz = timezone.now()
    znalezione_id = []
    nowosci = []
    for oferta in oferty:
        produkt, dodany = Product.objects.get_or_create(
            source=zrodlo,
            external_id=oferta.external_id,
            defaults={
                "name": oferta.name,
                "price": oferta.price,
                "url": oferta.url,
                "image_url": oferta.image_url,
                "first_seen": teraz,
                "last_seen": teraz,
                "is_baseline": pierwszy_skan,
            },
        )
        if not dodany:
            produkt.name = oferta.name
            produkt.price = oferta.price
            produkt.url = oferta.url
            produkt.image_url = oferta.image_url
            produkt.last_seen = teraz
            produkt.in_catalog = True
            produkt.save()
        elif not pierwszy_skan:
            nowosci.append(produkt)
        znalezione_id.append(produkt.pk)
    Product.objects.filter(source=zrodlo).exclude(pk__in=znalezione_id).update(in_catalog=False)
    zrodlo.last_success = teraz
    zrodlo.save(update_fields=["last_success"])
    return len(nowosci)


def scan_source(zrodlo):
    skan = Scan.objects.create(source=zrodlo)
    try:
        parser = PARSERS.get(zrodlo.store.slug)
        if parser is None:
            raise ScanError("Brak parsera dla tego sklepu.")
        oferty = fetch_catalog(zrodlo.url, parser)
        skan.new_count = save_catalog(zrodlo, oferty)
        skan.product_count = len(oferty)
        skan.success = True
    except ScanError as exc:
        skan.error = str(exc)
    finally:
        skan.finished_at = timezone.now()
        skan.save()
    return skan
