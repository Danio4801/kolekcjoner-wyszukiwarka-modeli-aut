import logging

from django.core.mail import send_mail
from django.db import transaction
from django.template.loader import render_to_string
from django.utils import timezone

from .matching import matching_products
from .models import Notification, Preference, Product, Scan, Source
from .scanners import krajen, smyk
from .scanners.common import ScanError, fetch_catalog

logger = logging.getLogger(__name__)
PARSERS = {"smyk": smyk.parse_page, "krajen": krajen.parse_page}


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
    queue_notifications(nowosci)
    return len(nowosci)


def queue_notifications(produkty):
    identyfikatory = [produkt.pk for produkt in produkty]
    if not identyfikatory:
        return
    ustawienia = Preference.objects.filter(email_enabled=True, user__is_active=True).select_related("user")
    for preferencje in ustawienia:
        pasujace = matching_products(preferencje).filter(
            pk__in=identyfikatory, first_seen__gte=preferencje.user.date_joined
        )
        for produkt in pasujace:
            Notification.objects.get_or_create(
                user=preferencje.user,
                product=produkt,
                defaults={
                    "subject": "Nowy produkt pasujący do Twoich preferencji",
                    "body": render_to_string("emails/new_product.txt", {"product": produkt}),
                },
            )


def render_pending_notifications():
    zapisane = 0
    oczekujace = Notification.objects.filter(rendered_at__isnull=True).select_related("user")
    for wiadomosc in oczekujace:
        adres = wiadomosc.user.email
        if not adres or not wiadomosc.user.is_active:
            continue
        preferencje = Preference.objects.filter(user=wiadomosc.user, email_enabled=True).first()
        if not preferencje or not matching_products(preferencje).filter(pk=wiadomosc.product_id).exists():
            continue
        try:
            wynik = send_mail(wiadomosc.subject, wiadomosc.body, None, [adres])
        except (OSError, ValueError):
            logger.exception("Nie udało się zapisać demonstracyjnej wiadomości %s", wiadomosc.pk)
            continue
        if wynik:
            wiadomosc.rendered_at = timezone.now()
            wiadomosc.save(update_fields=["rendered_at"])
            zapisane += 1
    return zapisane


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
