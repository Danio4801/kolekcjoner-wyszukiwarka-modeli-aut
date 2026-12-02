from datetime import datetime

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from .forms import PreferenceForm, RegistrationForm
from .matching import listy_produktow
from .models import Notification, Preference, Source
from .product_refresh import product_refresh_status, start_product_refresh


ZAKLADKI = {
    "wanted": "Poszukiwane modele i frazy",
    "other": "Pozostałe modele obserwowanych firm",
    "new-wanted": "Nowe od ostatniej wizyty odpowiadające szukanym frazom",
    "new-other": "Nowe pojazdy od obserwowanych producentów",
}


def home(request):
    if request.user.is_authenticated:
        return redirect("products")
    return render(request, "collector/home.html")


@require_http_methods(["GET", "POST"])
def register(request):
    if request.user.is_authenticated:
        return redirect("products")
    formularz = RegistrationForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and formularz.is_valid():
        try:
            with transaction.atomic():
                uzytkownik = formularz.save()
                Preference.objects.create(user=uzytkownik)
        except IntegrityError:
            formularz = RegistrationForm(request.POST)
            if formularz.is_valid():
                raise
        else:
            login(request, uzytkownik)
            messages.success(request, "Konto utworzone pomyślnie, dziękujemy.")
            return redirect("preferences")
    return render(request, "registration/register.html", {"form": formularz})


@require_GET
def check_username(request):
    formularz = RegistrationForm({"username": request.GET.get("username", "")})
    bledy = formularz.errors.get("username")
    if bledy:
        return JsonResponse({"ok": False, "message": bledy[0]})
    return JsonResponse({"ok": True, "message": "Login jest wolny."})


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def preferences(request):
    ustawienia, _ = Preference.objects.get_or_create(user=request.user)
    formularz = PreferenceForm(
        request.POST if request.method == "POST" else None, instance=ustawienia
    )
    if request.method == "POST" and formularz.is_valid():
        formularz.save()
        messages.success(request, "Preferencje zapisane.")
        return redirect("products")
    return render(request, "collector/preferences.html", {
        "form": formularz,
        "sources": Source.objects.select_related("store", "manufacturer")
        .order_by("store__name", "manufacturer__name"),
    })


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def refresh_products(request):
    if request.method == "GET":
        skan_trwa, _ = product_refresh_status()
        return JsonResponse({"running": skan_trwa})
    if settings.DEMO_MODE:
        messages.warning(request, "Baza demonstracyjna korzysta z przykładowych produktów.")
        return redirect("products")

    start_product_refresh()
    parametry = {"refresh": "1"}
    zakladka = request.POST.get("filter")
    if zakladka in ZAKLADKI or zakladka == "new":
        parametry["filter"] = zakladka
    return redirect(reverse("products", query=parametry))


@never_cache
@login_required
def products(request):
    ustawienia, _ = Preference.objects.get_or_create(user=request.user)
    if not ustawienia.stores.exists() or not ustawienia.manufacturers.exists():
        return redirect("preferences")

    skan_trwa = False
    if request.GET.get("refresh") == "1" and not settings.DEMO_MODE:
        skan_trwa, blad_skanu = product_refresh_status()
        if blad_skanu:
            messages.warning(request, blad_skanu)
        elif not skan_trwa:
            messages.success(request, "Skan zakończony. Wyniki zostały odświeżone.")

    teraz = timezone.now()
    if "products_since" not in request.session:
        request.session["products_since"] = (ustawienia.last_visit or teraz).isoformat()
    nowosci_od = datetime.fromisoformat(request.session["products_since"])
    Preference.objects.filter(pk=ustawienia.pk).update(last_visit=teraz)

    frazy = ustawienia.keyword_list
    wyniki = listy_produktow(ustawienia, frazy, nowosci_od)
    wybrana = request.GET.get("filter")
    if wybrana == "new":
        wybrana = "new-wanted" if frazy else "new-other"
    elif wybrana not in ZAKLADKI:
        wybrana = "wanted" if frazy else "other"

    produkty = wyniki[wybrana].order_by("source__store__name", "search_name", "pk")
    strona = Paginator(produkty, 24).get_page(request.GET.get("page"))
    zakladki = [
        {
            "key": klucz,
            "label": nazwa,
            "count": strona.paginator.count if klucz == wybrana else wyniki[klucz].count(),
        }
        for klucz, nazwa in ZAKLADKI.items()
    ]
    zrodla = Source.objects.filter(
        store__in=ustawienia.stores.all(), manufacturer__in=ustawienia.manufacturers.all()
    ).select_related("store", "manufacturer").order_by("store__name", "manufacturer__name")
    return render(request, "collector/products.html", {
        "page_obj": strona,
        "tabs": zakladki,
        "active_tab": wybrana,
        "only_new": wybrana.startswith("new-"),
        "refresh_running": skan_trwa,
        "since": nowosci_od,
        "preference": ustawienia,
        "sources": zrodla,
        "notifications": Notification.objects.filter(user=request.user, rendered_at__isnull=False)[:10],
    })
