from django.core.exceptions import ValidationError


CYFRY = ["0", "1", "2", "3", "4", "5", "6", "7", "8", "9"]
ZNAKI_SPECJALNE = list("!@#$%^&*()-_=+[]{};:'\",.<>/?\\|`~")


class SimplePasswordValidator:
    def validate(self, password, user=None):
        bledy = []
        if len(password) < 8:
            bledy.append(ValidationError(
                "Hasło musi mieć minimum 8 znaków.", code="password_too_short"
            ))

        ma_cyfre = False
        ma_duza_litere = False
        ma_znak_specjalny = False
        for znak in password:
            if znak in CYFRY:
                ma_cyfre = True
            if znak.isupper():
                ma_duza_litere = True
            if znak in ZNAKI_SPECJALNE:
                ma_znak_specjalny = True

        if not ma_cyfre:
            bledy.append(ValidationError(
                "Hasło musi zawierać cyfrę od 0 do 9.", code="password_missing_digit"
            ))
        if not ma_duza_litere:
            bledy.append(ValidationError(
                "Hasło musi zawierać dużą literę.", code="password_missing_uppercase"
            ))
        if not ma_znak_specjalny:
            bledy.append(ValidationError(
                "Hasło musi zawierać znak specjalny, np. !, @, # lub $.",
                code="password_missing_special",
            ))
        if bledy:
            raise ValidationError(bledy)

    def get_help_text(self):
        return "Hasło musi mieć minimum 8 znaków, dużą literę, cyfrę (0–9) i znak specjalny (np. !, @, #, $)."
