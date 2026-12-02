from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy
from django.views.generic import TemplateView

from collector import views
from collector.forms import LoginForm, NewPasswordForm, RecoveryEmailForm, UsernameReminderForm

urlpatterns = [
    path("", views.home, name="home"),
    path("jak-to-dziala/", TemplateView.as_view(template_name="collector/how_it_works.html"), name="how_it_works"),
    path("rejestracja/", views.register, name="register"),
    path("rejestracja/sprawdz-login/", views.check_username, name="check_username"),
    path("logowanie/", auth_views.LoginView.as_view(authentication_form=LoginForm), name="login"),
    path("logowanie/przypomnij-login/", auth_views.PasswordResetView.as_view(
        form_class=UsernameReminderForm,
        template_name="registration/recovery_form.html",
        email_template_name="emails/username_reminder.txt",
        subject_template_name="emails/username_reminder_subject.txt",
        success_url=reverse_lazy("username_reminder_done"),
        extra_context={
            "title": "Przypomnij login",
            "description": "Podaj adres e-mail. Jeśli jest przypisany do konta, otrzymasz przypomnienie loginu w ciągu kilku minut.",
            "submit_label": "Przypomnij login",
        },
    ), name="username_reminder"),
    path("logowanie/przypomnij-login/gotowe/", auth_views.PasswordResetDoneView.as_view(
        template_name="registration/recovery_done.html",
        extra_context={
            "confirmation": "Jeśli adres jest przypisany do konta, otrzymasz przypomnienie loginu.",
        },
    ), name="username_reminder_done"),
    path("logowanie/reset-hasla/", auth_views.PasswordResetView.as_view(
        form_class=RecoveryEmailForm,
        template_name="registration/recovery_form.html",
        email_template_name="emails/password_reset.txt",
        subject_template_name="emails/password_reset_subject.txt",
        extra_context={
            "title": "Zresetuj hasło",
            "description": "Podaj adres e-mail. Jeśli jest przypisany do konta, wyślemy Ci link do bezpiecznego ustawienia nowego hasła.",
            "submit_label": "Wyślij link do resetu",
        },
    ), name="password_reset"),
    path("logowanie/reset-hasla/gotowe/", auth_views.PasswordResetDoneView.as_view(
        template_name="registration/recovery_done.html",
        extra_context={
            "confirmation": "Jeśli adres jest przypisany do konta, otrzymasz link do ustawienia nowego hasła.",
        },
    ), name="password_reset_done"),
    path("logowanie/reset-hasla/<uidb64>/<token>/", auth_views.PasswordResetConfirmView.as_view(
        form_class=NewPasswordForm,
    ), name="password_reset_confirm"),
    path("logowanie/reset-hasla/zmienione/", auth_views.PasswordResetCompleteView.as_view(),
         name="password_reset_complete"),
    path("wylogowanie/", auth_views.LogoutView.as_view(), name="logout"),
    path("produkty/", views.products, name="products"),
    path("produkty/odswiez/", views.refresh_products, name="refresh_products"),
    path("preferencje/", views.preferences, name="preferences"),
    path("admin/", admin.site.urls),
]
