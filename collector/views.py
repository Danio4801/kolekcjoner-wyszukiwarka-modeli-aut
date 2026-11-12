from datetime import datetime

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods

from .forms import PreferenceForm, RegistrationForm
from .matching import matching_products
from .models import Notification, Preference, Source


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


@login_required
def products(request):
    ustawienia, _ = Preference.objects.get_or_create(user=request.user)
    if not ustawienia.stores.exists() or not ustawienia.manufacturers.exists():
        return redirect("preferences")

    teraz = timezone.now()
    if "products_since" not in request.session:
        request.session["products_since"] = (ustawienia.last_visit or teraz).isoformat()
    nowosci_od = datetime.fromisoformat(request.session["products_since"])
    Preference.objects.filter(pk=ustawienia.pk).update(last_visit=teraz)

    produkty = matching_products(ustawienia).order_by("-first_seen", "name", "pk")
    nowosci = produkty.filter(first_seen__gt=nowosci_od, is_baseline=False)
    tylko_nowe = request.GET.get("filter") == "new"
    strona = Paginator(nowosci if tylko_nowe else produkty, 24).get_page(request.GET.get("page"))
    zrodla = Source.objects.filter(
        store__in=ustawienia.stores.all(), manufacturer__in=ustawienia.manufacturers.all()
    ).select_related("store", "manufacturer").order_by("store__name", "manufacturer__name")
    return render(request, "collector/products.html", {
        "page_obj": strona,
        "tabs": [
            {"key": "all", "label": "Wszystkie", "count": produkty.count()},
            {"key": "new", "label": "Nowe od ostatniej wizyty", "count": nowosci.count()},
        ],
        "active_tab": "new" if tylko_nowe else "all",
        "only_new": tylko_nowe,
        "since": nowosci_od,
        "preference": ustawienia,
        "sources": zrodla,
        "notifications": Notification.objects.filter(user=request.user, rendered_at__isnull=False)[:10],
    })
