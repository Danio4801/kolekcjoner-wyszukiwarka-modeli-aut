import fcntl

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from collector.models import Source
from collector.services import PARSERS, render_pending_notifications, scan_source


class Command(BaseCommand):
    help = "Pobiera pełne katalogi aktywnych źródeł i przygotowuje e-maile demo."

    def add_arguments(self, parser):
        parser.add_argument("--store", choices=PARSERS)

    def handle(self, *args, **options):
        if settings.DEMO_MODE:
            raise CommandError("Baza demo nie pobiera danych ze sklepów. Użyj demo_new_product.")
        zrodla = Source.objects.filter(enabled=True).select_related("store", "manufacturer")
        sklep = options["store"]
        if sklep:
            zrodla = zrodla.filter(store__slug=sklep)
        if not zrodla.exists():
            raise CommandError("Brak aktywnych źródeł dla tego wyboru.")
        with (settings.DATA_DIR / "scan.lock").open("w") as blokada:
            try:
                fcntl.flock(blokada, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise CommandError("Inny skan jest już uruchomiony.") from exc
            byly_bledy = False
            for zrodlo in zrodla:
                self.stdout.write(f"Sprawdzam {zrodlo}…")
                skan = scan_source(zrodlo)
                if skan.success:
                    self.stdout.write(f"  {skan.product_count} produktów, {skan.new_count} nowych.")
                else:
                    byly_bledy = True
                    self.stderr.write(f"  Błąd: {skan.error}")
            wiadomosci = render_pending_notifications()
            self.stdout.write(f"Przygotowane e-maile demo: {wiadomosci}.")
        if byly_bledy:
            raise CommandError("Nie wszystkie źródła udało się sprawdzić. Zachowano ich poprzednie dane.")
