from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from collector.demo import initial_products
from collector.models import Scan, Source
from collector.services import save_catalog


class Command(BaseCommand):
    help = "Wypełnia osobną bazę demonstracyjną fikcyjnymi ofertami."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEMO_MODE:
            raise CommandError("Użyj COLLECTOR_DEMO=1. Dane demo nie mogą trafić do prawdziwego katalogu.")
        zrodla = Source.objects.filter(enabled=True, last_success__isnull=True).select_related("store", "manufacturer")
        for zrodlo in zrodla:
            oferty = initial_products(zrodlo)
            save_catalog(zrodlo, oferty)
            Scan.objects.create(
                source=zrodlo, success=True, product_count=len(oferty), finished_at=timezone.now(),
            )
        self.stdout.write(self.style.SUCCESS("Dane demo gotowe. Załóż własne konto w przeglądarce."))
