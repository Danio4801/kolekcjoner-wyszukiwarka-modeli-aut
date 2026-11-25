from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import path
from django.views.generic import TemplateView

from collector import views
from collector.forms import LoginForm

urlpatterns = [
    path("", views.home, name="home"),
    path("jak-to-dziala/", TemplateView.as_view(template_name="collector/how_it_works.html"), name="how_it_works"),
    path("rejestracja/", views.register, name="register"),
    path("rejestracja/sprawdz-login/", views.check_username, name="check_username"),
    path("logowanie/", auth_views.LoginView.as_view(authentication_form=LoginForm), name="login"),
    path("wylogowanie/", auth_views.LogoutView.as_view(), name="logout"),
    path("produkty/", views.products, name="products"),
    path("produkty/odswiez/", views.refresh_products, name="refresh_products"),
    path("preferencje/", views.preferences, name="preferences"),
    path("admin/", admin.site.urls),
]
