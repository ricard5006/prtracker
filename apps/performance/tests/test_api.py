from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.movements.models import MeasurementType, Movement, MovementCategory
from apps.performance.models import PerformanceEntry, PersonalRecord
from apps.profiles.models import ProfileVisibility
from apps.training.models import TrainingSession

User = get_user_model()


class APITestBase(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(
            email="api@example.com", password="secret", first_name="Alex"
        )
        cls.other = User.objects.create_user(
            email="other@example.com", password="secret", first_name="Bea"
        )
        cls.deadlift = Movement.objects.get(is_system=True, name="Deadlift")
        cls.squat = Movement.objects.get(is_system=True, name="Back Squat")
        cls.conditioning = MovementCategory.objects.get(slug="conditioning")
        cls.own_movement = Movement.objects.create(
            owner=cls.user,
            name="Double Unders",
            category=cls.conditioning,
            measurement_type=MeasurementType.REPS,
        )
        cls.other_private = Movement.objects.create(
            owner=cls.other,
            name="Snatch privado",
            category=cls.conditioning,
            measurement_type=MeasurementType.LOAD,
        )
        cls.other_shared = Movement.objects.create(
            owner=cls.other,
            name="Box Jumps",
            category=cls.conditioning,
            measurement_type=MeasurementType.REPS,
            is_shared=True,
        )

    def setUp(self):
        self.client.force_authenticate(user=self.user)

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

    def results(self, response):
        data = response.data
        if isinstance(data, dict) and "results" in data:
            return data["results"]
        return data


class MeAndAuthAPITests(APITestBase):
    def test_requires_authentication(self):
        self.client.force_authenticate(user=None)
        response = self.client.get("/api/v1/me/")
        self.assertIn(
            response.status_code, {status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN}
        )

    def test_me_returns_user_and_profile_without_exposing_password(self):
        response = self.client.get("/api/v1/me/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["email"], "api@example.com")
        self.assertEqual(response.data["profile"]["username"], "api")
        self.assertNotIn("password", response.data)

    def test_patch_me_updates_user_and_profile(self):
        response = self.client.patch(
            "/api/v1/me/",
            {
                "first_name": "Alejandro",
                "last_name": "Ríos",
                "display_name": "Alex R.",
                "profile_visibility": ProfileVisibility.PUBLIC,
                "preferred_weight_unit": "lb",
                "timezone": "America/Bogota",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.first_name, "Alejandro")
        self.assertEqual(self.user.profile.display_name, "Alex R.")
        self.assertEqual(self.user.profile.preferred_weight_unit, "lb")
        self.assertEqual(self.user.profile.profile_visibility, ProfileVisibility.PUBLIC)

    def test_patch_me_rejects_duplicate_username(self):
        response = self.client.patch(
            "/api/v1/me/", {"username": self.other.profile.username}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("username", response.data)


class MovementAPITests(APITestBase):
    def test_list_returns_system_own_and_shared_but_not_private_foreign(self):
        response = self.client.get("/api/v1/movements/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        names = {m["name"] for m in self.results(response)}
        self.assertIn("Deadlift", names)
        self.assertIn("Back Squat", names)
        self.assertIn("Double Unders", names)
        self.assertIn("Box Jumps", names)
        self.assertNotIn("Snatch privado", names)

    def test_filter_and_search(self):
        response = self.client.get("/api/v1/movements/?search=double")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(self.results(response)), 1)
        self.assertEqual(self.results(response)[0]["name"], "Double Unders")

        response = self.client.get("/api/v1/movements/?mine=1")
        names = {m["name"] for m in self.results(response)}
        self.assertEqual(names, {"Double Unders"})

        response = self.client.get("/api/v1/movements/?system=1")
        names = {m["name"] for m in self.results(response)}
        self.assertEqual(names, {"Deadlift", "Back Squat"})

    def test_create_movement_sets_owner_and_slug(self):
        response = self.client.post(
            "/api/v1/movements/",
            {
                "name": "Remo 1 km",
                "category": self.conditioning.id,
                "measurement_type": MeasurementType.TIME,
                "description": "1.000 metros",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        movement = Movement.objects.get(pk=response.data["id"])
        self.assertEqual(movement.owner, self.user)
        self.assertFalse(movement.is_system)
        self.assertEqual(movement.slug, "remo-1-km")
        self.assertFalse(response.data["is_archived"])

    def test_cannot_modify_or_delete_foreign_or_system_movements(self):
        response = self.client.patch(
            f"/api/v1/movements/{self.other_private.id}/",
            {"name": "Hackeado"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        response = self.client.delete(f"/api/v1/movements/{self.deadlift.id}/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_cannot_delete_movement_with_entries(self):
        self.make_entry(movement=self.own_movement, value="100", unit="reps")
        response = self.client.delete(f"/api/v1/movements/{self.own_movement.id}/")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_archive_movement_via_api(self):
        response = self.client.patch(
            f"/api/v1/movements/{self.own_movement.id}/",
            {"is_archived": True},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["is_archived"])
        response = self.client.get("/api/v1/movements/")
        names = {m["name"] for m in self.results(response)}
        self.assertNotIn("Double Unders", names)
        response = self.client.get("/api/v1/movements/?include_archived=1")
        names = {m["name"] for m in self.results(response)}
        self.assertIn("Double Unders", names)


class SessionAPITests(APITestBase):
    def test_create_and_list_only_own_sessions(self):
        response = self.client.post(
            "/api/v1/sessions/",
            {"title": "Fuerza", "notes": "Sentadilla"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        session = TrainingSession.objects.get(pk=response.data["id"])
        self.assertEqual(session.user, self.user)

        TrainingSession.objects.create(user=self.other, title="Ajena")
        response = self.client.get("/api/v1/sessions/")
        titles = {s["title"] for s in self.results(response)}
        self.assertEqual(titles, {"Fuerza"})

    def test_cannot_access_foreign_session(self):
        foreign = TrainingSession.objects.create(user=self.other, title="Ajena")
        response = self.client.get(f"/api/v1/sessions/{foreign.id}/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_date_filter(self):
        now = timezone.now()
        TrainingSession.objects.create(
            user=self.user, title="Reciente", session_date=now
        )
        TrainingSession.objects.create(
            user=self.user, title="Antigua", session_date=now - timedelta(days=90)
        )
        date_from = (now - timedelta(days=7)).date().isoformat()
        response = self.client.get(f"/api/v1/sessions/?date_from={date_from}")
        titles = {s["title"] for s in self.results(response)}
        self.assertEqual(titles, {"Reciente"})


class PerformanceAPITests(APITestBase):
    def test_create_entry_normalizes_and_builds_pr(self):
        response = self.client.post(
            "/api/v1/performance/",
            {
                "movement": self.deadlift.id,
                "result_value": "225",
                "unit": "lb",
                "repetitions": 1,
                "performed_at": timezone.now().isoformat(),
                "visibility": "PUBLIC",
                "notes": "Buen levantamiento",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["normalized_value"], "102.0583")
        self.assertEqual(response.data["normalized_unit"], "kg")
        self.assertEqual(response.data["metric_key"], "load:1rm")
        # La vista usa la unidad preferida del usuario (kg por defecto),
        # aunque el resultado se haya capturado en libras.
        self.assertEqual(response.data["display_value"], "102.06 kg")
        self.assertTrue(response.data["is_current_pr"])
        self.assertEqual(PersonalRecord.objects.filter(user=self.user).count(), 1)

    def test_create_entry_rejects_invalid_unit_and_method(self):
        response = self.client.post(
            "/api/v1/performance/",
            {
                "movement": self.deadlift.id,
                "result_value": "100",
                "unit": "reps",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("unit", response.data)

        response = self.client.post(
            "/api/v1/performance/",
            {"movement": self.other_private.id, "result_value": "100", "unit": "kg"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cannot_attach_foreign_session(self):
        foreign = TrainingSession.objects.create(user=self.other, title="Ajena")
        response = self.client.post(
            "/api/v1/performance/",
            {
                "movement": self.deadlift.id,
                "session": foreign.id,
                "result_value": "100",
                "unit": "kg",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("session", response.data)

    def test_list_filters_and_ownership(self):
        first = self.make_entry(movement=self.deadlift, value="100", unit="kg", reps=1)
        second = self.make_entry(
            movement=self.squat,
            value="120",
            unit="kg",
            reps=1,
            visibility="PUBLIC",
            notes="Sentadilla profunda",
        )
        self.make_entry(user=self.other, movement=self.deadlift, value="200")

        response = self.client.get("/api/v1/performance/")
        ids = {e["id"] for e in self.results(response)}
        self.assertEqual(ids, {first.id, second.id})

        response = self.client.get(f"/api/v1/performance/?movement={self.squat.id}")
        self.assertEqual([e["id"] for e in self.results(response)], [second.id])

        response = self.client.get("/api/v1/performance/?visibility=PUBLIC")
        self.assertEqual([e["id"] for e in self.results(response)], [second.id])

        response = self.client.get("/api/v1/performance/?search=profunda")
        self.assertEqual([e["id"] for e in self.results(response)], [second.id])

        response = self.client.get(f"/api/v1/performance/?category={self.conditioning.id}")
        self.assertEqual(self.results(response), [])

    def test_search_does_not_duplicate_results(self):
        entry = self.make_entry(
            movement=self.deadlift,
            notes="Peso muerto con pausa",
        )
        response = self.client.get("/api/v1/performance/?search=peso")
        ids = [e["id"] for e in self.results(response)]
        self.assertEqual(ids, [entry.id])

    def test_cannot_read_update_or_delete_foreign_entry(self):
        foreign = self.make_entry(user=self.other, movement=self.deadlift, value="200")
        self.assertEqual(
            self.client.get(f"/api/v1/performance/{foreign.id}/").status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            self.client.patch(
                f"/api/v1/performance/{foreign.id}/",
                {"result_value": "300"},
                format="json",
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            self.client.delete(f"/api/v1/performance/{foreign.id}/").status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_update_entry_recalculates_pr(self):
        first = self.make_entry(value="100", reps=1)
        second = self.make_entry(value="150", reps=1)
        self.assertEqual(
            PersonalRecord.objects.get(
                user=self.user, movement=self.deadlift, metric_key="load:1rm"
            ).performance_entry_id,
            second.id,
        )
        response = self.client.patch(
            f"/api/v1/performance/{first.id}/",
            {"result_value": "200"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            PersonalRecord.objects.get(
                user=self.user, movement=self.deadlift, metric_key="load:1rm"
            ).performance_entry_id,
            first.id,
        )

    def test_delete_entry_recalculates_pr(self):
        best = self.make_entry(value="180", reps=1)
        second = self.make_entry(value="160", reps=1)
        response = self.client.delete(f"/api/v1/performance/{best.id}/")
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(
            PersonalRecord.objects.get(
                user=self.user, movement=self.deadlift, metric_key="load:1rm"
            ).performance_entry_id,
            second.id,
        )


class PersonalRecordAPITests(APITestBase):
    def test_list_only_own_prs_with_filters(self):
        self.make_entry(movement=self.deadlift, value="180", reps=1)
        self.make_entry(movement=self.squat, value="140", reps=5)
        self.make_entry(user=self.other, movement=self.deadlift, value="200", reps=1)

        response = self.client.get("/api/v1/personal-records/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(self.results(response)), 2)

        response = self.client.get(
            f"/api/v1/personal-records/?movement={self.deadlift.id}"
        )
        records = self.results(response)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["metric_key"], "load:1rm")
        self.assertEqual(records[0]["display_value"], "180 kg")

    def test_metric_key_filter_and_visibility(self):
        self.make_entry(movement=self.deadlift, value="180", reps=1, visibility="PUBLIC")
        self.make_entry(movement=self.deadlift, value="140", reps=5)
        response = self.client.get("/api/v1/personal-records/?visibility=PUBLIC")
        records = self.results(response)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["metric_key"], "load:1rm")

        response = self.client.get("/api/v1/personal-records/?metric_key=load:5rm")
        self.assertEqual(len(self.results(response)), 1)


class PublicProfileAPITests(APITestBase):
    def setUp(self):
        super().setUp()
        self.client.force_authenticate(user=None)

    def test_private_profile_is_hidden(self):
        username = self.user.profile.username
        self.assertEqual(self.user.profile.profile_visibility, ProfileVisibility.PRIVATE)
        response = self.client.get(f"/api/v1/profiles/{username}/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        response = self.client.get(f"/api/v1/profiles/{username}/records/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_public_profile_and_only_public_prs(self):
        profile = self.user.profile
        profile.profile_visibility = ProfileVisibility.PUBLIC
        profile.save()

        # 1RM: el PR vigente (200) es privado, así que su PR no se comparte
        # aunque exista un resultado público inferior (180).
        self.make_entry(
            value="180", reps=1, visibility="PUBLIC", notes="Marca pública"
        )
        self.make_entry(
            value="200", reps=1, visibility="PRIVATE", notes="PR secreto"
        )
        # 5RM: el PR vigente (140) sí es público, así que sí se comparte.
        self.make_entry(
            value="140", reps=5, visibility="PUBLIC", notes="5RM público"
        )
        self.make_entry(value="120", reps=5, visibility="PRIVATE")

        response = self.client.get(f"/api/v1/profiles/{profile.username}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["username"], profile.username)
        self.assertEqual(response.data["public_pr_count"], 1)
        self.assertNotIn("email", response.data)

        response = self.client.get(f"/api/v1/profiles/{profile.username}/records/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        records = self.results(response)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["metric_key"], "load:5rm")
        self.assertEqual(records[0]["display_value"], "140 kg")
        self.assertNotIn("secreto", str(response.data))
        self.assertNotIn("200 kg", str(response.data))

    def test_public_records_filters(self):
        profile = self.user.profile
        profile.profile_visibility = ProfileVisibility.PUBLIC
        profile.save()
        self.make_entry(movement=self.deadlift, value="180", reps=1, visibility="PUBLIC")
        self.make_entry(movement=self.squat, value="140", reps=5, visibility="PUBLIC")

        response = self.client.get(
            f"/api/v1/profiles/{profile.username}/records/?movement=deadlift"
        )
        self.assertEqual(len(self.results(response)), 1)
        response = self.client.get(
            f"/api/v1/profiles/{profile.username}/records/?category=strength"
        )
        self.assertEqual(len(self.results(response)), 2)

    def test_username_lookup_is_case_insensitive(self):
        profile = self.user.profile
        profile.profile_visibility = ProfileVisibility.PUBLIC
        profile.save()
        response = self.client.get(f"/api/v1/profiles/{profile.username.upper()}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
