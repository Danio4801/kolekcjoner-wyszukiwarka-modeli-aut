import logging
from concurrent.futures import Future
from threading import Lock, Thread

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connections


logger = logging.getLogger(__name__)
_blokada = Lock()
_biezacy_skan = None


def _run_scan(skan):
    blad = None
    try:
        try:
            call_command("scan_products")
        finally:
            connections.close_all()
    except CommandError as exc:
        blad = str(exc)
    except Exception:
        logger.exception("Ręczny skan produktów zakończył się błędem.")
        blad = "Skan zakończył się błędem. Szczegóły są w Terminalu."
    skan.set_result(blad)


def start_product_refresh():
    global _biezacy_skan
    with _blokada:
        if _biezacy_skan is not None and not _biezacy_skan.done():
            return
        skan = Future()
        Thread(target=_run_scan, args=(skan,), daemon=True).start()
        _biezacy_skan = skan


def product_refresh_status():
    with _blokada:
        skan = _biezacy_skan
    if skan is None:
        return False, "Skan nie został uruchomiony."
    if not skan.done():
        return True, None
    return False, skan.result()
