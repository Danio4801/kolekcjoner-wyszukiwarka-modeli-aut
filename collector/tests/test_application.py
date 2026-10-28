from unittest.mock import patch

from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from collector.forms import RegistrationForm


class RegistrationValidationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("collector", "collector@gmail.com", "TestHaslo-98765")
        self.payload = {
            "username": "newcollector", "email": "fresh@gmail.com",
            "password1": "StrongPass-3917!", "password2": "StrongPass-3917!",
        }

    def test_duplicate_email_shows_login_link_and_does_not_create_account(self):
        for email in ("collector@gmail.com", "COLLECTOR@GMAIL.COM", " collector@gmail.com "):
            with self.subTest(email=email):
                response = self.client.post(reverse("register"), {**self.payload, "email": email})
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.context["form"].has_error("email", "duplicate_email"))
                self.assertContains(response, "Konto o podanym adresie e-mail już istnieje.")
                self.assertContains(response, 'class="field-group has-error"', count=1)
                self.assertContains(response, '<a class="login-link" href="/logowanie/">zalogować</a>', html=True)
                self.assertEqual(User.objects.count(), 1)

    def test_duplicate_username_is_rejected_regardless_of_case(self):
        for username in ("collector", "COLLECTOR", " collector "):
            with self.subTest(username=username):
                response = self.client.post(reverse("register"), {**self.payload, "username": username})
                self.assertTrue(response.context["form"].has_error("username", "unique"))
                self.assertContains(response, "Konto o podanym loginie już istnieje.")
                self.assertEqual(User.objects.count(), 1)

    def test_username_is_limited_to_30_characters(self):
        response = self.client.post(reverse("register"), {**self.payload, "username": "a" * 31})
        self.assertTrue(response.context["form"].has_error("username", "max_length"))
        self.assertEqual(User.objects.count(), 1)
        response = self.client.post(reverse("register"), {**self.payload, "username": "a" * 30})
        self.assertRedirects(response, reverse("preferences"))

    def test_live_username_check(self):
        url = reverse("check_username")
        self.assertEqual(self.client.get(url, {"username": "wolny_login"}).json(), {"ok": True, "message": "Login jest wolny."})
        self.assertEqual(self.client.get(url, {"username": "COLLECTOR"}).json(), {"ok": False, "message": "Konto o podanym loginie już istnieje."})
        self.assertFalse(self.client.get(url, {"username": "zły login!"}).json()["ok"])
        self.assertFalse(self.client.get(url, {"username": "a" * 31}).json()["ok"])
        self.assertEqual(self.client.post(url, {"username": "x"}).status_code, 405)

    def test_fields_with_errors_are_marked_red(self):
        response = self.client.post(reverse("register"), {**self.payload, "username": "collector", "password2": "Inne-Haslo-123!"})
        self.assertContains(response, 'class="field-group has-error"', count=3)

    def test_new_email_is_normalized_and_registration_still_works(self):
        response = self.client.post(reverse("register"), {**self.payload, "email": " Fresh@GMAIL.COM "})
        self.assertRedirects(response, reverse("preferences"))
        self.assertEqual(User.objects.get(username="newcollector").email, "fresh@gmail.com")

    def test_login_suggestion_only_appears_for_existing_email(self):
        response = self.client.post(reverse("register"), {**self.payload, "email": "invalid"})
        self.assertTrue(response.context["form"].has_error("email", "missing_at"))
        self.assertNotContains(response, 'class="login-link"')

    def test_database_rejects_duplicate_email(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create_user("other", "COLLECTOR@gmail.com", "TestHaslo-98765")

    def test_database_rejects_duplicate_login(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create_user("COLLECTOR", "other@example.org", "TestHaslo-98765")

    def test_concurrent_signup_returns_validation_error_instead_of_server_error(self):
        original_is_valid = RegistrationForm.is_valid
        inserted = False

        def competing_signup(form):
            nonlocal inserted
            valid = original_is_valid(form)
            if valid and not inserted:
                User.objects.create_user("competitor", self.payload["email"], "TestHaslo-98765")
                inserted = True
            return valid

        with patch.object(RegistrationForm, "is_valid", competing_signup):
            response = self.client.post(reverse("register"), self.payload)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].has_error("email", "duplicate_email"))
        self.assertFalse(User.objects.filter(username="newcollector").exists())

    def test_short_admin_password_is_still_rejected_in_public_registration(self):
        response = self.client.post(reverse("register"), {
            **self.payload, "password1": "admin", "password2": "admin",
        })
        self.assertTrue(response.context["form"].has_error("password2", "password_too_short"))
        self.assertEqual(User.objects.count(), 1)

    def test_each_password_requirement_has_its_own_error(self):
        cases = [
            ("Abcde1!", "password_too_short"),
            ("Abcdefg!", "password_missing_digit"),
            ("abcdef1!", "password_missing_uppercase"),
            ("Abcdef12", "password_missing_special"),
            ("Abcdef1 ", "password_missing_special"),
            ("Abcdef١!", "password_missing_digit"),
        ]
        for password, error in cases:
            with self.subTest(password=password):
                response = self.client.post(reverse("register"), {
                    **self.payload, "password1": password, "password2": password,
                })
                self.assertTrue(response.context["form"].has_error("password2", error))
                self.assertEqual(User.objects.count(), 1)

    def test_eight_characters_with_each_ascii_digit_are_accepted(self):
        for digit in "0123456789":
            with self.subTest(digit=digit):
                password = "Abcdef" + digit + "!"
                form = RegistrationForm({
                    **self.payload, "password1": password, "password2": password,
                })
                self.assertTrue(form.is_valid(), form.errors)

    def test_password_confirmation_still_has_to_match(self):
        form = RegistrationForm({**self.payload, "password2": "Different-123!"})
        self.assertTrue(form.has_error("password2", "password_mismatch"))

    def test_all_three_email_domains_are_accepted(self):
        for domain in ("icloud.com", "outlook.com", "gmail.com"):
            with self.subTest(domain=domain):
                form = RegistrationForm({**self.payload, "email": "fresh@" + domain})
                self.assertTrue(form.is_valid(), form.errors)

    def test_missing_at_sign_displays_invalid_email_error(self):
        response = self.client.post(reverse("register"), {**self.payload, "email": "freshgmail.com"})
        self.assertContains(response, "Podaj poprawny adres e-mail.")
        self.assertEqual(User.objects.count(), 1)

    def test_other_domains_are_rejected_with_invalid_email_error(self):
        for email in ("fresh@example.com", "fresh@admin.com", "fresh@gmail.com.evil.com", "fresh@sub.gmail.com", "fresh@notgmail.com"):
            with self.subTest(email=email):
                response = self.client.post(reverse("register"), {**self.payload, "email": email})
                self.assertTrue(response.context["form"].has_error("email", "unsupported_domain"))
                self.assertContains(response, "Podaj poprawny adres e-mail.")
                self.assertContains(response, 'class="field-group has-error"', count=1)
                self.assertEqual(User.objects.count(), 1)

    def test_at_sign_and_allowed_domain_do_not_replace_email_syntax_check(self):
        for email in ("@gmail.com", "fresh@@gmail.com", "fresh name@gmail.com"):
            with self.subTest(email=email):
                form = RegistrationForm({**self.payload, "email": email})
                self.assertTrue(form.has_error("email", "invalid"))
