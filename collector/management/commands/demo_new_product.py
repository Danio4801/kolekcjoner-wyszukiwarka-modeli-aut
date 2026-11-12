from decimal import Decimal

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from collector.models import Scan, Source
from collector.scanners.common import ProductData
from collector.services import render_pending_notifications, save_catalog


class Command(BaseCommand):
    help = "Symuluje jedną nową ofertę Hot Wheels Porsche Rexy w Smyku."

    def handle(self, *args, **options):
        if not settings.DEMO_MODE:
            raise CommandError("Ta komenda wymaga COLLECTOR_DEMO=1.")
        zrodlo = Source.objects.select_related("store", "manufacturer").get(
            store__slug="smyk", manufacturer__slug="hot-wheels"
        )
        if zrodlo.last_success is None:
            raise CommandError("Najpierw wykonaj seed_demo.")
        produkty = zrodlo.products.filter(in_catalog=True).exclude(external_id="demo-rexy")
        oferty = [
            ProductData(produkt.external_id, produkt.name, produkt.url, produkt.price, produkt.image_url)
            for produkt in produkty
        ]
        oferty.append(ProductData(
            "demo-rexy", "Hot Wheels Porsche 911 GT3 R Rexy — Fleet Flyer", zrodlo.url, Decimal("119.99")
        ))
        with transaction.atomic():
            nowosci = save_catalog(zrodlo, oferty)
            Scan.objects.create(
                source=zrodlo, success=True, product_count=len(oferty), new_count=nowosci, finished_at=timezone.now(),
            )
        wiadomosci = render_pending_notifications()
        self.stdout.write(f"Nowe produkty: {nowosci}. E-maile demo: {wiadomosci}. Odśwież listę w przeglądarce.")
        if not nowosci:
            self.stdout.write("Ten produkt był już dodany. Ponowienie nie tworzy duplikatu.")
