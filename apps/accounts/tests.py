from __future__ import annotations

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.profiles.models import ProfileVisibility, UserProfile, WeightUnit
from apps.profiles.services import get_or_create_profile

User = get_user_model()


class ProfileCreationTests(TestCase):
    def test_creating_user_creates_private_profile_with_public_username(self):
        user = User.objects.create_user(
            email="ana.lopez@example.com",
            password="secret",
            first_name="Ana",
            last_name="López",
        )
        profile = user.profile
        self.assertEqual(profile.username, "ana.lopez")
        self.assertEqual(profile.display_name, "Ana López")
        # El correo no es la identidad pública.
        self.assertNotIn("@", profile.get_absolute_url())
        self.assertEqual(profile.get_absolute_url(), "/u/ana.lopez/")
        self.assertEqual(profile.profile_visibility, ProfileVisibility.PRIVATE)
        self.assertEqual(profile.preferred_weight_unit, WeightUnit.KG)

    def test_username_collision_gets_unique_suffix(self):
        first = User.objects.create_user(email="ana@example.com", password="x")
        second = User.objects.create_user(email="ana@otra.com", password="x")
        self.assertEqual(first.profile.username, "ana")
        self.assertEqual(second.profile.username, "ana2")
        self.assertEqual(UserProfile.objects.count(), 2)

    def test_get_or_create_profile_is_idempotent(self):
        user = User.objects.create_user(email="idem@example.com", password="x")
        same = get_or_create_profile(user)
        self.assertEqual(same.pk, user.profile.pk)

    def test_short_email_local_part_still_generates_valid_username(self):
        user = User.objects.create_user(email="ab@example.com", password="x")
        self.assertGreaterEqual(len(user.profile.username), 3)


class HealthCheckTests(TestCase):
    def test_health_endpoint_reports_database_ok(self):
        for url in ("/health/", "/health"):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(
                response.json(), {"status": "ok", "database": "ok"}
            )


class DevLoginTests(TestCase):
    @override_settings(DEBUG=True, ENABLE_DEV_LOGIN=True)
    def test_dev_login_creates_and_logs_in_demo_user(self):
        url = reverse("dev_login")
        response = self.client.post(url)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("dashboard"))
        user = User.objects.get(email="demo@prtracker.local")
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)
        self.assertTrue(user.profile.username)

    @override_settings(DEBUG=True, ENABLE_DEV_LOGIN=False)
    def test_dev_login_is_disabled_when_flag_is_off(self):
        url = reverse("dev_login")
        response = self.client.post(url)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("account_login"))
        self.assertFalse(User.objects.filter(email="demo@prtracker.local").exists())

    @override_settings(GOOGLE_OAUTH_ENABLED=False)
    def test_login_page_renders_with_google_setup_note_in_development(self):
        response = self.client.get(reverse("account_login"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Google OAuth aún no está configurado.")
