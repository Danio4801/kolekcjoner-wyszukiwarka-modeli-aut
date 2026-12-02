from django import forms
from django.contrib.auth.forms import (
    AuthenticationForm, PasswordResetForm, SetPasswordForm, UserCreationForm, UsernameField,
)
from django.contrib.auth.models import User
from django.core.validators import EmailValidator

from .models import Preference


INVALID_EMAIL_MESSAGE = "Podaj poprawny adres e-mail."
validate_registration_email = EmailValidator(message=INVALID_EMAIL_MESSAGE)


def style_fields(formularz):
    for pole in formularz.fields.values():
        if not isinstance(pole.widget, (forms.CheckboxInput, forms.CheckboxSelectMultiple)):
            pole.widget.attrs["class"] = "form-control"


class RegistrationForm(UserCreationForm):
    username = UsernameField(
        label="Login",
        max_length=30,
        help_text="Wymagany. Maksymalnie 30 znaków. Tylko litery, cyfry i @/./+/-/_.",
        error_messages={"unique": "Konto o podanym loginie już istnieje."},
    )
    email = forms.CharField(
        label="Adres e-mail",
        max_length=254,
        widget=forms.EmailInput,
        help_text="Obsługujemy wyłącznie adresy @icloud.com, @outlook.com i @gmail.com.",
        error_messages={
            "required": INVALID_EMAIL_MESSAGE,
            "max_length": INVALID_EMAIL_MESSAGE,
            "null_characters_not_allowed": INVALID_EMAIL_MESSAGE,
        },
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email", "password1", "password2")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].widget.attrs["autocomplete"] = "email"
        style_fields(self)

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if "@" not in email:
            raise forms.ValidationError(INVALID_EMAIL_MESSAGE, code="missing_at")
        if email.count("@") != 1:
            raise forms.ValidationError(INVALID_EMAIL_MESSAGE, code="invalid")
        domena = email.split("@")[1]
        if domena not in ("icloud.com", "outlook.com", "gmail.com"):
            raise forms.ValidationError(
                INVALID_EMAIL_MESSAGE,
                code="unsupported_domain",
            )
        validate_registration_email(email)
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                "Konto o podanym adresie e-mail już istnieje.",
                code="duplicate_email",
            )
        return email

    @property
    def email_already_registered(self):
        return self.has_error("email", "duplicate_email")


class LoginForm(AuthenticationForm):
    error_messages = {
        **AuthenticationForm.error_messages,
        "invalid_login": "Zła nazwa użytkownika lub hasło.",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "Login"
        style_fields(self)


class RecoveryEmailForm(PasswordResetForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].label = "Adres e-mail"
        style_fields(self)


class UsernameReminderForm(RecoveryEmailForm):
    def save(self, subject_template_name, email_template_name, from_email=None, **kwargs):
        for uzytkownik in self.get_users(self.cleaned_data["email"]):
            self.send_mail(
                subject_template_name, email_template_name, {"user": uzytkownik}, from_email, uzytkownik.email,
            )


class NewPasswordForm(SetPasswordForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style_fields(self)


class PreferenceForm(forms.ModelForm):
    class Meta:
        model = Preference
        fields = ("manufacturers", "stores", "keywords", "email_enabled")
        labels = {
            "manufacturers": "Producenci miniaturek",
            "stores": "Sklepy",
            "keywords": "Marki i modele aut",
            "email_enabled": "Przygotowuj powiadomienia e-mail (demo)",
        }
        widgets = {
            "manufacturers": forms.CheckboxSelectMultiple(),
            "stores": forms.CheckboxSelectMultiple(),
            "keywords": forms.TextInput(attrs={"placeholder": "Porsche, Ferrari, Rexy"}),
        }
        help_texts = {
            "keywords": "Oddziel frazy przecinkami. Wystarczy jedna pasująca fraza. Puste pole oznacza wszystkie modele.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["manufacturers"].required = True
        self.fields["stores"].required = True
        style_fields(self)

    def clean_keywords(self):
        frazy = [fraza.strip() for fraza in self.cleaned_data["keywords"].split(",")]
        return ", ".join(dict.fromkeys(fraza for fraza in frazy if fraza))
