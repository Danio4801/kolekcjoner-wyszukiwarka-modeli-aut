from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_http_methods

from .forms import PreferenceForm, RegistrationForm
from .models import Preference, Source


def home(request):
    if request.user.is_authenticated:
        return redirect("preferences")
    return render(request, "collector/home.html")


@require_http_methods(["GET", "POST"])
def register(request):
    if request.user.is_authenticated:
        return redirect("preferences")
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
        return redirect("preferences")
    return render(request, "collector/preferences.html", {
        "form": formularz,
        "sources": Source.objects.select_related("store", "manufacturer")
        .order_by("store__name", "manufacturer__name"),
    })
