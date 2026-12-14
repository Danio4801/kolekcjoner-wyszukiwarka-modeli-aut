from datetime import timedelta
from decimal import Decimal
from io import StringIO
from importlib import import_module
from unittest.mock import patch
from urllib.parse import urlsplit

from django.contrib.auth.models import User
from django.apps import apps
from django.conf import settings
from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, transaction
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from collector.matching import matching_products
from collector.forms import RegistrationForm
from collector.models import Manufacturer, Notification, Preference, Product, Source, Store
from collector.scanners.common import ProductData, ScanError
from collector.services import render_pending_notifications, save_catalog, scan_source


def item(key, name="Hot Wheels Porsche 911", price="39.99"):
    return ProductData(key, name, f"https://www.smyk.com/pl/pl/p/auto-i{key}", Decimal(price))


class CatalogTests(TestCase):
    def setUp(self):
        self.source = Source.objects.get(store__slug="smyk", manufacturer__slug="hot-wheels")
        self.user = User.objects.create_user("daniel", "daniel@example.org", "TestHaslo-98765")
        self.preference = Preference.objects.create(user=self.user, keywords="pOrScHe, Ferrari", email_enabled=True)
        self.preference.stores.add(self.source.store)
        self.preference.manufacturers.add(self.source.manufacturer)

    def test_first_scan_is_baseline_and_does_not_notify(self):
        self.assertEqual(save_catalog(self.source, [item("1")]), 0)
        self.assertTrue(Product.objects.get().is_baseline)
        self.assertEqual(Notification.objects.count(), 0)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_new_product_notifies_only_matching_user_once(self):
        other = User.objects.create_user("other", "other@example.org", "TestHaslo-98765")
        pref = Preference.objects.create(user=other, keywords="Lamborghini", email_enabled=True)
        pref.stores.add(self.source.store)
        pref.manufacturers.add(self.source.manufacturer)
        save_catalog(self.source, [item("1")])
        self.assertEqual(save_catalog(self.source, [item("1"), item("2")]), 1)
        save_catalog(self.source, [item("1"), item("2")])
        self.assertEqual(Notification.objects.count(), 1)
        self.assertEqual(Notification.objects.get().user, self.user)
        self.assertEqual(render_pending_notifications(), 1)
        self.assertEqual(render_pending_notifications(), 0)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.user.email])

    def test_preferences_combine_store_manufacturer_and_any_keyword(self):
        save_catalog(self.source, [item("1"), item("2", "Hot Wheels Ferrari"), item("3", "Hot Wheels Nissan")])
        self.assertEqual(matching_products(self.preference).count(), 2)
        self.preference.keywords = ""
        self.assertEqual(matching_products(self.preference).count(), 3)
        self.preference.manufacturers.set(Manufacturer.objects.filter(slug="bburago"))
        self.assertEqual(matching_products(self.preference).count(), 0)

    def test_polish_case_insensitive_matching(self):
        save_catalog(self.source, [item("1", "Hot Wheels ŻÓŁTY samochód")])
        self.preference.keywords = "żółty"
        self.assertEqual(matching_products(self.preference).count(), 1)

    def test_existing_product_price_change_is_not_new(self):
        save_catalog(self.source, [item("1")])
        self.assertEqual(save_catalog(self.source, [item("1", price="29.99")]), 0)
        self.assertEqual(Product.objects.get().price, Decimal("29.99"))

    def test_returning_product_is_not_new_again(self):
        save_catalog(self.source, [item("1"), item("2")])
        save_catalog(self.source, [item("1")])
        self.assertFalse(Product.objects.get(external_id="2").in_catalog)
        self.assertEqual(save_catalog(self.source, [item("1"), item("2")]), 0)
        self.assertTrue(Product.objects.get(external_id="2").in_catalog)

    def test_failed_scan_preserves_previous_catalog_and_timestamp(self):
        save_catalog(self.source, [item("1"), item("2")])
        self.source.refresh_from_db()
        last_success = self.source.last_success
        with patch("collector.services.fetch_catalog", side_effect=ScanError("Druga strona niedostępna")):
            scan = scan_source(self.source)
        self.source.refresh_from_db()
        self.assertFalse(scan.success)
        self.assertIn("Druga strona", scan.error)
        self.assertEqual(Product.objects.filter(in_catalog=True).count(), 2)
        self.assertEqual(self.source.last_success, last_success)

    def test_failure_during_save_rolls_back_whole_catalog(self):
        save_catalog(self.source, [item("1")])
        with patch("collector.services.queue_notifications", side_effect=RuntimeError("failure")):
            with self.assertRaises(RuntimeError):
                save_catalog(self.source, [item("2")])
        self.assertEqual(list(Product.objects.values_list("external_id", flat=True)), ["1"])
        self.assertTrue(Product.objects.get().in_catalog)

    def test_empty_result_cannot_overwrite_catalog(self):
        save_catalog(self.source, [item("1")])
        with self.assertRaises(ScanError):
            save_catalog(self.source, [])
        self.assertTrue(Product.objects.get().in_catalog)

    def test_opt_out_suppresses_pending_email(self):
        save_catalog(self.source, [item("1")])
        save_catalog(self.source, [item("1"), item("2")])
        self.preference.email_enabled = False
        self.preference.save()
        self.assertEqual(render_pending_notifications(), 0)

    def test_plain_text_notification_preserves_ampersands(self):
        save_catalog(self.source, [item("1")])
        new_item = ProductData("2", "Hot Wheels Porsche & Fleet Flyer", "https://www.smyk.com/pl/pl/p/auto-i2?a=1&b=2")
        save_catalog(self.source, [item("1"), new_item])
        body = Notification.objects.get().body
        self.assertIn("Porsche & Fleet Flyer", body)
        self.assertIn("?a=1&b=2", body)
        self.assertNotIn("&amp;", body)

    def test_source_seed_can_run_again_without_overwriting_configuration(self):
        self.source.enabled = False
        self.source.save(update_fields=["enabled"])
        source_count = Source.objects.count()
        store_count = Store.objects.count()
        migration = import_module("collector.migrations.0002_sources")
        migration.add_sources(apps, None)
        migration.add_sources(apps, None)
        self.source.refresh_from_db()
        self.assertFalse(self.source.enabled)
        self.assertEqual(Source.objects.count(), source_count)
        self.assertEqual(Store.objects.count(), store_count)
        self.assertEqual(Manufacturer.objects.count(), 2)


class AccountAndViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("alice", "alice@example.org", "TestHaslo-98765")
        self.preference = Preference.objects.create(user=self.user)
        self.preference.stores.set(Store.objects.all())
        self.preference.manufacturers.set(Manufacturer.objects.all())
        self.source = Source.objects.get(store__slug="smyk", manufacturer__slug="hot-wheels")

    def test_public_pages_render_and_private_pages_require_login(self):
        for name in ("home", "how_it_works", "register", "login"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200)
        for name in ("products", "preferences"):
            self.assertRedirects(self.client.get(reverse(name)), reverse("login") + "?next=" + reverse(name))

    def test_registration_hashes_password_and_creates_preference(self):
        response = self.client.post(reverse("register"), {
            "username": "newcollector", "email": "new@gmail.com",
            "password1": "StrongPass-3917!", "password2": "StrongPass-3917!",
        })
        self.assertRedirects(response, reverse("preferences"))
        user = User.objects.get(username="newcollector")
        self.assertTrue(user.check_password("StrongPass-3917!"))
        self.assertNotEqual(user.password, "StrongPass-3917!")
        self.assertTrue(Preference.objects.filter(user=user).exists())

    def test_preferences_cannot_modify_another_user(self):
        bob = User.objects.create_user("bob", "bob@example.org", "TestHaslo-98765")
        other = Preference.objects.create(user=bob, keywords="Ferrari")
        self.client.force_login(self.user)
        response = self.client.post(reverse("preferences"), {
            "user": bob.pk, "manufacturers": [self.source.manufacturer_id],
            "stores": [self.source.store_id], "keywords": "Porsche",
        })
        self.assertEqual(response.status_code, 302)
        other.refresh_from_db()
        self.preference.refresh_from_db()
        self.assertEqual(other.keywords, "Ferrari")
        self.assertEqual(self.preference.keywords, "Porsche")

    def test_empty_preferences_show_validation_errors(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse("preferences"), {})
        self.assertEqual(response.status_code, 200)
        self.assertIn("manufacturers", response.context["form"].errors)
        self.assertIn("stores", response.context["form"].errors)

    def test_csrf_protection_and_post_only_logout(self):
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(client.post(reverse("register"), {}).status_code, 403)
        client.force_login(self.user)
        self.assertEqual(client.post(reverse("preferences"), {}).status_code, 403)
        self.assertEqual(client.post(reverse("refresh_products"), {}).status_code, 403)
        self.assertEqual(client.get(reverse("logout")).status_code, 405)

    @override_settings(DEMO_MODE=False)
    def test_only_signed_in_post_requests_a_product_scan(self):
        refresh_url = reverse("refresh_products")
        with patch("collector.views.start_product_refresh") as start_refresh:
            response = self.client.post(refresh_url)
            self.assertRedirects(response, reverse("login") + "?next=" + refresh_url)
            self.client.force_login(self.user)
            self.assertContains(self.client.get(reverse("products")), "Odśwież wyniki")
            self.assertEqual(self.client.get(refresh_url).json(), {"running": False})
            start_refresh.assert_not_called()
            response = self.client.post(refresh_url, {"filter": "new-other"})
            self.assertRedirects(
                response, reverse("products") + "?refresh=1&filter=new-other", fetch_redirect_response=False,
            )
            start_refresh.assert_called_once_with()

    def test_new_filter_survives_refresh_and_pagination(self):
        save_catalog(self.source, [item("1")])
        self.preference.last_visit = timezone.now() - timedelta(days=1)
        self.preference.save()
        save_catalog(self.source, [item("1"), item("2")])
        self.client.force_login(self.user)
        for _ in range(2):
            response = self.client.get(reverse("products") + "?filter=new")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.context["active_tab"], "new-other")
            self.assertEqual(response.context["page_obj"].paginator.count, 1)
            self.assertEqual(response.context["page_obj"].object_list[0].external_id, "2")

    def test_product_tabs_split_wanted_and_other_models_and_their_new_arrivals(self):
        krajen = Source.objects.get(store__slug="krajen", manufacturer__slug="hot-wheels")
        bburago = Source.objects.get(store__slug="smyk", manufacturer__slug="bburago")
        other_shop = Store.objects.create(slug="inny", name="Inny sklep", url="https://example.org")
        unselected_store = Source.objects.create(
            store=other_shop, manufacturer=krajen.manufacturer, url=other_shop.url,
        )
        matchbox = Manufacturer.objects.create(slug="matchbox", name="Matchbox")
        unselected_brand = Source.objects.create(store=krajen.store, manufacturer=matchbox, url=krajen.url)
        self.preference.stores.set([self.source.store, krajen.store])
        self.preference.keywords = "porsche, team transport"
        self.preference.last_visit = timezone.now() - timedelta(days=1)
        self.preference.save()

        old = self.preference.last_visit - timedelta(days=1)
        new = self.preference.last_visit + timedelta(hours=1)
        for source, key, name, first_seen, in_catalog, baseline in (
            (krajen, "porsche-z", "Z Porsche Hot Wheels", new, True, False),
            (krajen, "porsche-a", "a Porsche Hot Wheels", old, True, False),
            (bburago, "porsche-bb", "Bburago Porsche Macan", new, True, False),
            (krajen, "alpine", "Alpine Hot Wheels", new, True, False),
            (self.source, "ford", "Ford Hot Wheels", old, True, False),
            (self.source, "baseline", "Hot Wheels Honda", new, True, True),
            (self.source, "transport", "Hot Wheels Team Transport", old, True, False),
            (krajen, "matchbox-krajen", "Matchbox Porsche 911", new, True, False),
            (self.source, "licensed", "Clementoni, Hot Wheels, puzzle Porsche", new, True, False),
            (self.source, "book", "Hot Wheels. ABC wyścigów", new, True, False),
            (unselected_brand, "matchbox", "Porsche Matchbox", new, True, False),
            (unselected_store, "other-store", "Hot Wheels Porsche", new, True, False),
            (self.source, "gone", "Hot Wheels Porsche 911", new, False, False),
        ):
            Product.objects.create(
                source=source, external_id=key, name=name, url=source.url,
                first_seen=first_seen, in_catalog=in_catalog, is_baseline=baseline,
            )

        self.client.force_login(self.user)
        products_url = reverse("products")
        listings = {
            "wanted": ["porsche-a", "porsche-z", "porsche-bb", "transport"],
            "other": ["alpine", "ford", "baseline"],
            "new-wanted": ["porsche-z", "porsche-bb"],
            "new-other": ["alpine"],
        }
        for tab, expected in listings.items():
            with self.subTest(tab=tab):
                response = self.client.get(products_url, {"filter": tab})
                self.assertEqual(response.context["active_tab"], tab)
                self.assertEqual(
                    [product.external_id for product in response.context["page_obj"]], expected,
                )
                self.assertEqual(
                    {item["key"]: item["count"] for item in response.context["tabs"]},
                    {key: len(products) for key, products in listings.items()},
                )
        self.assertEqual(self.client.get(products_url).context["active_tab"], "wanted")

    def test_product_markup_is_escaped(self):
        save_catalog(self.source, [item("1", '<script>alert("x")</script>')])
        self.client.force_login(self.user)
        response = self.client.get(reverse("products"))
        self.assertNotContains(response, '<script>alert("x")</script>')
        self.assertContains(response, "&lt;script&gt;")

    def test_only_own_notification_is_visible(self):
        save_catalog(self.source, [item("1")])
        bob = User.objects.create_user("bob", "bob@example.org", "TestHaslo-98765")
        Notification.objects.create(user=bob, product=Product.objects.get(), subject="test", body="PRIVATE-BOB", rendered_at=timezone.now())
        self.client.force_login(self.user)
        self.assertNotContains(self.client.get(reverse("products")), "PRIVATE-BOB")

    @override_settings(DEMO_MODE=False)
    def test_demo_commands_cannot_write_to_real_catalog(self):
        for command in ("seed_demo", "demo_new_product"):
            with self.subTest(command=command), self.assertRaises(CommandError):
                call_command(command, stdout=StringIO())
        self.assertEqual(Product.objects.count(), 0)

    @override_settings(DEMO_MODE=True)
    def test_demo_seed_and_new_product_are_repeatable(self):
        call_command("seed_demo", stdout=StringIO())
        count = Product.objects.count()
        call_command("seed_demo", stdout=StringIO())
        self.assertEqual(Product.objects.count(), count)
        call_command("demo_new_product", stdout=StringIO())
        call_command("demo_new_product", stdout=StringIO())
        self.assertEqual(Product.objects.count(), count + 1)


class LoginRecoveryTests(TestCase):
    def setUp(self):
        self.credentials = {"username": "kolekcjoner", "password": "StrongPass-3917!"}
        self.user = User.objects.create_user(email="kolekcjoner@gmail.com", **self.credentials)
        cache.clear()

    def test_login_is_blocked_after_five_failed_attempts(self):
        for _ in range(5):
            self.client.post(reverse("login"), {**self.credentials, "password": "zle_haslo"})
        response = self.client.post(reverse("login"), self.credentials)
        self.assertContains(response, "Zbyt wiele nieudanych prób. Spróbuj ponownie za 5 minut.")
        self.assertNotIn("_auth_user_id", self.client.session)
        cache.clear()
        response = self.client.post(reverse("login"), self.credentials)
        self.assertRedirects(response, reverse("products"), fetch_redirect_response=False)

    def test_test_account_from_migration_can_log_in(self):
        konto = User.objects.get(username="admin")
        self.assertFalse(konto.is_staff)
        self.assertFalse(konto.is_superuser)
        response = self.client.post(reverse("login"), {"username": "admin", "password": "Admin123!"})
        self.assertRedirects(response, reverse("products"))

    def test_bad_credentials_and_recovery_links(self):
        response = self.client.post(reverse("login"), {**self.credentials, "password": "zle_haslo"})
        self.assertContains(response, "Zła nazwa użytkownika lub hasło.")
        self.assertContains(response, reverse("username_reminder"))
        self.assertContains(response, reverse("password_reset"))
        self.assertNotContains(response, "Sprawdź modele pasujące do Twojej kolekcji.")

    def test_recovery_confirmation_does_not_reveal_whether_email_is_registered(self):
        for route in ("username_reminder", "password_reset"):
            with self.subTest(route=route):
                mail.outbox.clear()
                unknown = self.client.post(reverse(route), {"email": "brak@gmail.com"}, follow=True)
                self.assertEqual(len(mail.outbox), 0)
                known = self.client.post(reverse(route), {"email": "KOLEKCJONER@GMAIL.COM"}, follow=True)
                self.assertEqual(known.redirect_chain, unknown.redirect_chain)
                self.assertEqual(known.content, unknown.content)
                self.assertEqual(len(mail.outbox), 1)
                self.assertEqual(mail.outbox[0].to, [self.user.email])
                if route == "username_reminder":
                    self.assertIn(f"Twój login w aplikacji Kolekcjoner to {self.user.username}.", mail.outbox[0].body)

    def test_password_reset_link_works_once(self):
        self.client.post(reverse("password_reset"), {"email": self.user.email})
        link = next(line for line in mail.outbox[0].body.splitlines() if line.startswith("http"))
        link_path = urlsplit(link).path
        response = self.client.get(link_path, follow=True)
        self.assertTrue(response.context["validlink"])
        change_path, _ = response.redirect_chain[-1]
        password = "NoweHaslo-123!"
        response = self.client.post(change_path, {"new_password1": password, "new_password2": password})
        self.assertRedirects(response, reverse("password_reset_complete"))
        self.assertTrue(self.client.login(username=self.user.username, password=password))
        self.assertFalse(self.client.get(link_path).context["validlink"])

    def test_logout_invalidates_private_session_and_old_login_form_is_rejected(self):
        preference = Preference.objects.create(user=self.user)
        source = Source.objects.get(store__slug="smyk", manufacturer__slug="hot-wheels")
        preference.stores.add(source.store)
        preference.manufacturers.add(source.manufacturer)
        browser = Client(enforce_csrf_checks=True)
        login_url = reverse("login")
        browser.get(login_url)
        old_csrf = browser.cookies[settings.CSRF_COOKIE_NAME].value
        response = browser.post(login_url, {**self.credentials, "csrfmiddlewaretoken": old_csrf})
        self.assertRedirects(response, reverse("products"), fetch_redirect_response=False)
        session_id = browser.cookies[settings.SESSION_COOKIE_NAME].value

        for page in ("products", "preferences"):
            response = browser.get(reverse(page))
            self.assertIn("no-store", response.headers["Cache-Control"])
            self.assertIn("private", response.headers["Cache-Control"])
            self.assertContains(response, 'addEventListener("pageshow"')

        csrf = browser.cookies[settings.CSRF_COOKIE_NAME].value
        self.assertNotEqual(csrf, old_csrf)
        self.assertRedirects(browser.post(reverse("logout"), {"csrfmiddlewaretoken": csrf}), reverse("home"))
        stale_browser = Client()
        stale_browser.cookies[settings.SESSION_COOKIE_NAME] = session_id
        for page in ("products", "preferences"):
            self.assertRedirects(stale_browser.get(reverse(page)), f"{login_url}?next={reverse(page)}")

        rejected = browser.post(login_url, {**self.credentials, "csrfmiddlewaretoken": old_csrf})
        self.assertContains(rejected, "Odśwież formularz", status_code=403)
        self.assertContains(rejected, "Wróć do logowania", status_code=403)
        self.assertNotContains(rejected, "Reason given for failure", status_code=403)
        browser.get(login_url)
        fresh_csrf = browser.cookies[settings.CSRF_COOKIE_NAME].value
        self.assertRedirects(
            browser.post(login_url, {**self.credentials, "csrfmiddlewaretoken": fresh_csrf}),
            reverse("products"),
        )


class RegistrationValidationTests(TestCase):
    def setUp(self):
        User.objects.filter(username="admin").delete()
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
