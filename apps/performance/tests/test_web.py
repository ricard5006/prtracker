from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.movements.models import MeasurementType, Movement, MovementCategory, UserMovementPreference
from apps.performance.models import PerformanceEntry, PersonalRecord
from apps.profiles.models import ProfileVisibility, UserProfile
from apps.training.models import TrainingSession

User = get_user_model()


class WebTestBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(
            email="atleta@example.com",
            password="secret",
            first_name="Ana",
            last_name="Pérez",
        )
        cls.other = User.objects.create_user(
            email="otro@example.com",
            password="secret",
            first_name="Beto",
            last_name="Gómez",
        )
        cls.deadlift = Movement.objects.get(is_system=True, name="Deadlift")
        cls.squat = Movement.objects.get(is_system=True, name="Back Squat")
        cls.conditioning = MovementCategory.objects.get(slug="conditioning")

    def login(self, user=None):
        self.client.force_login(user or self.user)

    def make_entry(
        self, user=None, movement=None, value="100", unit="kg", reps=None, **kwargs
    ):
        entry = PerformanceEntry(
            user=user or self.user,
            movement=movement or self.deadlift,
            result_value=Decimal(str(value)),
            unit=unit,
            repetitions=reps,
            performed_at=kwargs.pop(
                "performed_at", timezone.now() - timedelta(days=1)
            ),
            **kwargs,
        )
        entry.save()
        return entry

    def performed_at_value(self, dt=None):
        return timezone.localtime(dt or timezone.now()).strftime("%Y-%m-%dT%H:%M")


class AuthAndNavigationWebTests(WebTestBase):
    def test_protected_pages_require_login(self):
        protected = [
            reverse("dashboard"),
            reverse("record_list"),
            reverse("profile"),
            reverse("settings"),
            reverse("movement_list"),
            reverse("session_list"),
            reverse("history"),
            reverse("stats"),
            reverse("log_entry"),
        ]
        for url in protected:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 302)
                self.assertIn(reverse("account_login"), response["Location"])

    def test_landing_and_login_pages_render(self):
        for url in (reverse("landing"), reverse("account_login")):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)

    def test_unknown_page_renders_custom_404(self):
        response = self.client.get("/esta-pagina-no-existe/")
        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, "404.html")

    def test_main_pages_render_with_data(self):
        self.login()
        public_entry = self.make_entry(
            value="180", reps=1, visibility="PUBLIC", notes="Sesión fuerte"
        )
        self.make_entry(movement=self.squat, value="140", reps=5, unit="kg")
        session = TrainingSession.objects.create(user=self.user, title="Fuerza")
        public_entry.session = session
        public_entry.save()

        urls = [
            reverse("dashboard"),
            reverse("record_list"),
            reverse("profile"),
            reverse("settings"),
            reverse("movement_list"),
            reverse("session_list"),
            reverse("session_detail", args=[session.pk]),
            reverse("history"),
            reverse("stats"),
            reverse("stats") + f"?movement={self.deadlift.id}&metric=load:1rm",
            reverse("log_entry"),
            reverse("log_entry") + f"?movement={self.deadlift.id}&session={session.pk}",
            reverse("entry_edit", args=[public_entry.pk]),
            reverse("session_edit", args=[session.pk]),
        ]
        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200, f"Falló {url}")

        self.assertTemplateUsed(
            self.client.get(reverse("dashboard")), "dashboard.html"
        )
        self.assertTemplateUsed(
            self.client.get(reverse("profile")), "profiles/profile.html"
        )
        self.assertTemplateUsed(
            self.client.get(reverse("settings")), "profiles/settings.html"
        )

    def test_dashboard_shows_summary(self):
        self.login()
        self.make_entry(value="180", reps=1, visibility="PUBLIC")
        response = self.client.get(reverse("dashboard"))
        self.assertContains(response, "Deadlift")
        self.assertContains(response, "180 kg")
        self.assertEqual(response.context["pr_count"], 1)
        self.assertEqual(response.context["public_pr_count"], 1)
        self.assertEqual(response.context["active_nav"], "dashboard")

    def test_records_page_groups_and_filters(self):
        self.login()
        self.make_entry(value="180", reps=1)
        self.make_entry(movement=self.squat, value="140", reps=5)
        response = self.client.get(reverse("record_list"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_records"], 2)
        self.assertEqual(response.context["active_nav"], "records")

        response = self.client.get(
            reverse("record_list") + f"?category={self.conditioning.slug}"
        )
        self.assertEqual(response.context["total_records"], 0)


class EntryWebFlowTests(WebTestBase):
    def entry_payload(self, **overrides):
        data = {
            "movement": self.deadlift.id,
            "result_value": "225",
            "unit": "lb",
            "repetitions": "1",
            "performed_at": self.performed_at_value(),
            "session": "",
            "notes": "Tirada limpia",
            "visibility": "PUBLIC",
        }
        data.update(overrides)
        return data

    def test_log_entry_creates_normalized_entry_and_pr(self):
        self.login()
        response = self.client.post(reverse("log_entry"), self.entry_payload())
        self.assertEqual(response.status_code, 302)

        entry = PerformanceEntry.objects.get(user=self.user)
        self.assertEqual(entry.normalized_value, Decimal("102.0583"))
        self.assertEqual(entry.metric_key, "load:1rm")
        self.assertEqual(entry.visibility, "PUBLIC")
        self.assertTrue(
            PersonalRecord.objects.filter(
                user=self.user, performance_entry=entry
            ).exists()
        )
        self.assertIn(f"movement={self.deadlift.id}", response["Location"])

        follow = self.client.get(response["Location"])
        self.assertContains(follow, "Nuevo PR")
        self.assertContains(follow, "Deadlift")

    def test_log_entry_invalid_data_shows_errors(self):
        self.login()
        response = self.client.post(
            reverse("log_entry"), self.entry_payload(unit="min")
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(PerformanceEntry.objects.exists())
        self.assertTrue(response.context["form"].errors)

    def test_non_pr_result_message_mentions_current_pr(self):
        self.login()
        self.make_entry(value="180", reps=1)
        response = self.client.post(
            reverse("log_entry"),
            self.entry_payload(
                movement=self.deadlift.id,
                result_value="100",
                unit="kg",
            ),
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Resultado guardado")
        self.assertContains(response, "180 kg")
        self.assertEqual(PerformanceEntry.objects.filter(user=self.user).count(), 2)

    def test_edit_entry_updates_result_and_recalculates_pr(self):
        self.login()
        first = self.make_entry(value="100", reps=1)
        second = self.make_entry(value="150", reps=1)

        response = self.client.get(reverse("entry_edit", args=[first.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="movement-config"')
        self.assertContains(response, 'id="preferred-unit-data"')

        response = self.client.post(
            reverse("entry_edit", args=[first.pk]),
            self.entry_payload(
                movement=self.deadlift.id,
                result_value="200",
                unit="kg",
                next=reverse("history"),
            ),
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("history"))
        first.refresh_from_db()
        self.assertEqual(first.result_value, Decimal("200.000"))
        self.assertEqual(
            PersonalRecord.objects.get(
                user=self.user, movement=self.deadlift, metric_key="load:1rm"
            ).performance_entry_id,
            first.id,
        )
        self.assertNotEqual(first.id, second.id)

    def test_edit_entry_rejects_external_next_redirect(self):
        self.login()
        entry = self.make_entry(value="100", reps=1)
        response = self.client.post(
            reverse("entry_edit", args=[entry.pk]),
            self.entry_payload(
                movement=self.deadlift.id,
                result_value="110",
                unit="kg",
                next="https://evil.example/phishing",
            ),
        )
        self.assertEqual(response.status_code, 302)
        self.assertNotIn("evil.example", response["Location"])
        self.assertIn(reverse("log_entry"), response["Location"])

    def test_editing_entry_keeps_archived_movement_selectable(self):
        self.login()
        entry = self.make_entry(movement=self.deadlift, value="100", reps=1)
        UserMovementPreference.objects.create(
            user=self.user, movement=self.deadlift, is_archived=True
        )
        response = self.client.get(reverse("entry_edit", args=[entry.pk]))
        self.assertEqual(response.status_code, 200)
        config = response.context["movement_config"]
        self.assertIn(self.deadlift.id, [item["id"] for item in config])

    def test_delete_entry_recalculates_pr(self):
        self.login()
        best = self.make_entry(value="180", reps=1)
        second = self.make_entry(value="150", reps=1)

        response = self.client.post(reverse("entry_delete", args=[best.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(PerformanceEntry.objects.filter(pk=best.pk).exists())
        self.assertEqual(
            PersonalRecord.objects.get(
                user=self.user, movement=self.deadlift, metric_key="load:1rm"
            ).performance_entry_id,
            second.id,
        )

    def test_get_delete_entry_is_not_allowed(self):
        self.login()
        entry = self.make_entry()
        response = self.client.get(reverse("entry_delete", args=[entry.pk]))
        self.assertEqual(response.status_code, 405)
        self.assertTrue(PerformanceEntry.objects.filter(pk=entry.pk).exists())

    def test_cannot_edit_or_delete_foreign_entry(self):
        entry = self.make_entry(user=self.other, value="200", reps=1)
        self.login()
        self.assertEqual(
            self.client.get(reverse("entry_edit", args=[entry.pk])).status_code, 404
        )
        self.assertEqual(
            self.client.post(
                reverse("entry_edit", args=[entry.pk]),
                self.entry_payload(),
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(reverse("entry_delete", args=[entry.pk])).status_code, 404
        )
        self.assertTrue(PerformanceEntry.objects.filter(pk=entry.pk).exists())

    def test_history_filters_by_movement(self):
        self.login()
        self.make_entry(movement=self.deadlift, value="180", reps=1)
        self.make_entry(movement=self.squat, value="140", reps=5)
        response = self.client.get(
            reverse("history") + f"?movement={self.squat.id}"
        )
        self.assertEqual(response.status_code, 200)
        entries = list(response.context["entries"])
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].movement, self.squat)

    def test_stats_page_and_chart_data(self):
        self.login()
        self.make_entry(
            value="100",
            reps=1,
            performed_at=timezone.now() - timedelta(days=20),
        )
        self.make_entry(
            value="120",
            reps=1,
            performed_at=timezone.now() - timedelta(days=5),
        )
        response = self.client.get(
            reverse("stats")
            + f"?movement={self.deadlift.id}&metric=load:1rm"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["selected_metric"], "load:1rm")
        self.assertEqual(response.context["series_count"], 2)
        self.assertEqual(response.context["improvement"], 20.0)
        self.assertContains(response, 'id="chart-data"')

    def test_other_user_cannot_use_my_session_in_entry_form(self):
        self.login()
        foreign_session = TrainingSession.objects.create(
            user=self.other, title="Ajena"
        )
        response = self.client.post(
            reverse("log_entry"),
            self.entry_payload(session=foreign_session.pk),
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(PerformanceEntry.objects.exists())
        self.assertIn("session", response.context["form"].errors)


class MovementWebTests(WebTestBase):
    def test_create_edit_and_archive_movement(self):
        self.login()
        response = self.client.post(
            reverse("movement_list"),
            {
                "name": "Double Unders",
                "category": self.conditioning.id,
                "measurement_type": MeasurementType.REPS,
                "description": "Sin interrupción",
                "is_shared": "on",
            },
        )
        self.assertEqual(response.status_code, 302)
        movement = Movement.objects.get(name="Double Unders")
        self.assertEqual(movement.owner, self.user)
        self.assertTrue(movement.is_shared)

        response = self.client.get(reverse("movement_list"))
        self.assertContains(response, "Double Unders")

        response = self.client.post(
            reverse("movement_edit", args=[movement.pk]),
            {
                "name": "Double Unders",
                "category": self.conditioning.id,
                "measurement_type": MeasurementType.REPS,
                "description": "Actualizado",
            },
        )
        self.assertEqual(response.status_code, 302)
        movement.refresh_from_db()
        self.assertEqual(movement.description, "Actualizado")
        self.assertFalse(movement.is_shared)

        response = self.client.post(reverse("movement_toggle_archive", args=[movement.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            UserMovementPreference.objects.get(
                user=self.user, movement=movement
            ).is_archived
        )

        # Archivado: no aparece en el formulario de registro.
        response = self.client.get(reverse("log_entry"))
        self.assertNotIn(
            movement.id, [m.id for m in response.context["movements"]]
        )

        self.client.post(reverse("movement_toggle_archive", args=[movement.pk]))
        response = self.client.get(reverse("log_entry"))
        self.assertIn(
            movement.id, [m.id for m in response.context["movements"]]
        )

    def test_custom_movement_privacy_between_users(self):
        private = Movement.objects.create(
            owner=self.user,
            name="Squat Snatch",
            category=self.conditioning,
            measurement_type=MeasurementType.LOAD,
        )
        shared = Movement.objects.create(
            owner=self.user,
            name="Box Jumps",
            category=self.conditioning,
            measurement_type=MeasurementType.REPS,
            is_shared=True,
        )

        self.login(self.other)
        response = self.client.get(reverse("movement_list"))
        self.assertNotContains(response, "Squat Snatch")
        self.assertContains(response, "Box Jumps")

        response = self.client.get(reverse("log_entry"))
        ids = [m.id for m in response.context["movements"]]
        self.assertNotIn(private.id, ids)
        self.assertIn(shared.id, ids)

        self.assertEqual(
            self.client.get(reverse("movement_edit", args=[private.pk])).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                reverse("movement_edit", args=[private.pk]),
                {
                    "name": "Hackeado",
                    "category": self.conditioning.id,
                    "measurement_type": MeasurementType.LOAD,
                },
            ).status_code,
            404,
        )

    def test_archived_movement_keeps_history_and_pr(self):
        self.login()
        entry = self.make_entry(movement=self.deadlift, value="180", reps=1)
        response = self.client.post(
            reverse("movement_toggle_archive", args=[self.deadlift.pk])
        )
        self.assertEqual(response.status_code, 302)

        # El historial y el PR siguen intactos.
        response = self.client.get(reverse("history"))
        self.assertContains(response, "Deadlift")
        self.assertTrue(
            PerformanceEntry.objects.filter(pk=entry.pk).exists()
        )
        self.assertTrue(
            PersonalRecord.objects.filter(user=self.user, movement=self.deadlift).exists()
        )

        # Ya no se ofrece para registrar.
        response = self.client.get(reverse("log_entry"))
        self.assertNotIn(
            self.deadlift.id, [m.id for m in response.context["movements"]]
        )


class SessionWebTests(WebTestBase):
    def test_session_create_attach_entry_edit_and_delete(self):
        self.login()
        response = self.client.post(
            reverse("session_list"),
            {
                "title": "Fuerza + técnica",
                "session_date": self.performed_at_value(),
                "notes": "Buen día",
            },
        )
        self.assertEqual(response.status_code, 302)
        session = TrainingSession.objects.get(user=self.user)
        self.assertEqual(session.title, "Fuerza + técnica")

        detail_url = reverse("session_detail", args=[session.pk])
        response = self.client.get(detail_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["pr_count"], 0)

        response = self.client.post(
            reverse("log_entry"),
            {
                "movement": self.deadlift.id,
                "result_value": "180",
                "unit": "kg",
                "repetitions": "1",
                "performed_at": self.performed_at_value(),
                "session": session.pk,
                "notes": "",
                "visibility": "PRIVATE",
            },
        )
        self.assertEqual(response.status_code, 302)
        entry = PerformanceEntry.objects.get(user=self.user)
        self.assertEqual(entry.session, session)

        response = self.client.get(detail_url)
        self.assertEqual(response.context["pr_count"], 1)
        self.assertContains(response, "Deadlift")
        self.assertContains(response, "180 kg")

        response = self.client.post(
            reverse("session_edit", args=[session.pk]),
            {
                "title": "Fuerza actualizada",
                "session_date": self.performed_at_value(),
                "notes": "Notas nuevas",
            },
        )
        self.assertEqual(response.status_code, 302)
        session.refresh_from_db()
        self.assertEqual(session.title, "Fuerza actualizada")

        response = self.client.post(reverse("session_delete", args=[session.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(TrainingSession.objects.filter(pk=session.pk).exists())
        entry.refresh_from_db()
        self.assertIsNone(entry.session)

    def test_cannot_access_foreign_session(self):
        session = TrainingSession.objects.create(user=self.other, title="Ajena")
        self.login()
        self.assertEqual(
            self.client.get(reverse("session_detail", args=[session.pk])).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(reverse("session_edit", args=[session.pk])).status_code, 404
        )
        self.assertEqual(
            self.client.post(reverse("session_delete", args=[session.pk])).status_code,
            404,
        )
        self.assertTrue(TrainingSession.objects.filter(pk=session.pk).exists())


class ProfileAndPrivacyWebTests(WebTestBase):
    def test_private_profile_is_hidden_from_everyone_but_owner(self):
        profile = self.user.profile
        self.assertEqual(profile.profile_visibility, ProfileVisibility.PRIVATE)
        url = reverse("public_profile", args=[profile.username])

        response = self.client.get(url)
        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, "profiles/public_private.html")

        self.login(self.other)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 404)

        self.login(self.user)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "profiles/public.html")
        self.assertContains(response, "Vista previa")

    def test_public_profile_only_exposes_shared_prs(self):
        profile = self.user.profile
        profile.profile_visibility = ProfileVisibility.PUBLIC
        profile.save()

        # 5RM: el PR vigente es público y debe mostrarse.
        self.make_entry(
            movement=self.deadlift,
            value="140",
            reps=5,
            visibility="PUBLIC",
            notes="Nota pública",
        )
        # 1RM: el PR vigente es privado y no debe mostrarse.
        self.make_entry(
            movement=self.deadlift,
            value="150",
            reps=1,
            visibility="PUBLIC",
            notes="Marca pública no vigente",
        )
        self.make_entry(
            movement=self.deadlift,
            value="200",
            reps=1,
            visibility="PRIVATE",
            notes="Secreto privado",
        )
        # Sentadilla: resultado público no vigente (el privado es mayor).
        self.make_entry(movement=self.squat, value="120", reps=5, visibility="PUBLIC")
        self.make_entry(movement=self.squat, value="130", reps=5, visibility="PRIVATE")

        url = reverse("public_profile", args=[profile.username])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "profiles/public.html")
        self.assertContains(response, "140 kg")
        self.assertNotContains(response, "200 kg")
        self.assertNotContains(response, "150 kg")
        self.assertNotContains(response, "130 kg")
        self.assertNotContains(response, "Secreto privado")
        self.assertNotContains(response, "atleta@example.com")
        self.assertEqual(len(response.context["public_records"]), 1)
        self.assertNotContains(response, "Vista previa")

        # Otro usuario autenticado también puede verlo.
        self.login(self.other)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "140 kg")

    def test_unknown_public_profile_returns_404_page(self):
        response = self.client.get("/u/no-existe/")
        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, "profiles/public_private.html")

    def test_profile_update_and_duplicate_username(self):
        self.login()
        response = self.client.post(
            reverse("profile"),
            {
                "username": "ana-lifts",
                "display_name": "Ana L.",
                "photo_url": "",
                "bio": "Nueva bio",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.profile.username, "ana-lifts")
        self.assertEqual(self.user.profile.display_name, "Ana L.")

        response = self.client.post(
            reverse("profile"),
            {
                "username": self.other.profile.username,
                "display_name": "Ana",
                "photo_url": "",
                "bio": "",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)

    def test_profile_cannot_be_updated_to_duplicate_ignoring_case(self):
        self.login()
        self.other.profile.username = "ana-lifts"
        self.other.profile.save()
        response = self.client.post(
            reverse("profile"),
            {
                "username": "ANA-LIFTS",
                "display_name": "Ana",
                "photo_url": "",
                "bio": "",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)
        self.user.profile.refresh_from_db()
        self.assertNotEqual(self.user.profile.username, "ana-lifts")

    def test_settings_update_preferred_unit_and_visibility(self):
        self.login()
        self.make_entry(value="100", reps=1)
        response = self.client.post(
            reverse("settings"),
            {
                "first_name": "Ana María",
                "last_name": "Pérez",
                "profile_visibility": ProfileVisibility.PUBLIC,
                "preferred_weight_unit": "lb",
                "timezone": "America/Bogota",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.user.refresh_from_db()
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.first_name, "Ana María")
        self.assertEqual(self.user.profile.profile_visibility, ProfileVisibility.PUBLIC)
        self.assertEqual(self.user.profile.preferred_weight_unit, "lb")

        response = self.client.get(reverse("record_list"))
        self.assertContains(response, "220.46 lb")
