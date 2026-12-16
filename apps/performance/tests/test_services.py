from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from apps.movements.models import MeasurementType, Movement, MovementCategory
from apps.performance.models import PerformanceEntry, PersonalRecord
from apps.performance.services import (
    entries_for_metric,
    format_entry_value,
    format_normalized,
    metric_key_label,
    normalize_entry_fields,
    percent_improvement,
)
from apps.training.models import TrainingSession

User = get_user_model()


class PerformanceServiceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(
            email="atleta@example.com", password="secret"
        )
        cls.deadlift = Movement.objects.get(is_system=True, name="Deadlift")
        cls.squat = Movement.objects.get(is_system=True, name="Back Squat")
        cls.conditioning = MovementCategory.objects.get(slug="conditioning")
        cls.double_unders = Movement.objects.create(
            owner=cls.user,
            name="Double Unders",
            category=cls.conditioning,
            measurement_type=MeasurementType.REPS,
        )
        cls.remo = Movement.objects.create(
            owner=cls.user,
            name="Remo 1 km",
            category=cls.conditioning,
            measurement_type=MeasurementType.TIME,
        )
        cls.row_5k = Movement.objects.create(
            owner=cls.user,
            name="Remo 5 km",
            category=cls.conditioning,
            measurement_type=MeasurementType.DISTANCE,
        )

    def make_entry(
        self,
        movement=None,
        value="100",
        unit="kg",
        *,
        days_ago=0,
        reps=None,
        unbroken=False,
        made_at=None,
    ):
        entry = PerformanceEntry(
            user=self.user,
            movement=movement or self.deadlift,
            result_value=Decimal(str(value)),
            unit=unit,
            repetitions=reps,
            is_unbroken=unbroken,
            performed_at=made_at or (timezone.now() - timedelta(days=days_ago)),
        )
        entry.save()
        return entry

    def current_pr(self, movement, metric_key):
        return PersonalRecord.objects.filter(
            user=self.user, movement=movement, metric_key=metric_key
        ).select_related("performance_entry").first()

    # ------------------------------------------------------------------
    # Normalización y formato
    # ------------------------------------------------------------------
    def test_lb_is_normalized_to_kg_and_displayed_in_preferred_unit(self):
        entry = self.make_entry(value="225", unit="lb", reps=1)

        self.assertEqual(entry.normalized_value, Decimal("102.0583"))
        self.assertEqual(entry.normalized_unit, "kg")
        self.assertEqual(entry.metric_key, "load:1rm")
        self.assertEqual(entry.display_value("lb"), "225 lb")
        self.assertEqual(entry.display_value("kg"), "102.06 kg")

    def test_default_unit_and_aliases(self):
        entry = self.make_entry(value="100", unit="lbs", reps=3)
        self.assertEqual(entry.unit, "lb")
        self.assertEqual(entry.normalized_value, Decimal("45.3592"))
        self.assertEqual(entry.metric_key, "load:3rm")

    def test_invalid_unit_for_measurement_type_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.make_entry(value="100", unit="min")

    def test_non_positive_result_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.make_entry(value="0")

    def test_entry_cannot_be_linked_to_another_users_session(self):
        other = User.objects.create_user(
            email="otra-sesion@example.com", password="secret"
        )
        session = TrainingSession.objects.create(
            user=other, session_date=timezone.now()
        )
        entry = PerformanceEntry(
            user=self.user,
            movement=self.deadlift,
            result_value=Decimal("100"),
            unit="kg",
            repetitions=1,
            performed_at=timezone.now(),
            session=session,
        )
        with self.assertRaises(ValidationError):
            entry.save()
        self.assertFalse(PerformanceEntry.objects.filter(user=self.user).exists())

    def test_load_requires_between_1_and_20_reps(self):
        with self.assertRaises(ValidationError):
            self.make_entry(value="100", reps=21)
        with self.assertRaises(ValidationError):
            self.make_entry(value="100", reps=0)

    def test_reps_must_be_integer_and_separate_unbroken(self):
        standard = self.make_entry(
            movement=self.double_unders, value="100", unit="reps"
        )
        unbroken = self.make_entry(
            movement=self.double_unders,
            value="80",
            unit="reps",
            unbroken=True,
        )
        self.assertEqual(standard.metric_key, "reps:standard")
        self.assertEqual(unbroken.metric_key, "reps:unbroken")
        self.assertEqual(standard.repetitions, 100)

        with self.assertRaises(ValidationError):
            self.make_entry(movement=self.double_unders, value="12.5", unit="reps")

        # 100 con cortes y 80 unbroken son PRs distintos.
        self.assertEqual(
            self.current_pr(self.double_unders, "reps:standard").performance_entry_id,
            standard.id,
        )
        self.assertEqual(
            self.current_pr(self.double_unders, "reps:unbroken").performance_entry_id,
            unbroken.id,
        )

    def test_time_is_normalized_to_seconds_and_lower_is_better(self):
        slow = self.make_entry(
            movement=self.remo, value="4", unit="min", days_ago=3
        )
        fast = self.make_entry(
            movement=self.remo, value="3.5", unit="min", days_ago=1
        )
        self.assertEqual(slow.normalized_value, Decimal("240.0000"))
        self.assertEqual(fast.normalized_value, Decimal("210.0000"))
        self.assertEqual(slow.unit, "min")
        self.assertEqual(slow.metric_key, "time")
        self.assertEqual(fast.metric_key, "time")
        self.assertEqual(fast.display_value("kg"), "3:30 min")
        self.assertEqual(
            self.current_pr(self.remo, "time").performance_entry_id, fast.id
        )

    def test_distance_is_normalized_to_meters(self):
        entry = self.make_entry(movement=self.row_5k, value="5", unit="km")
        self.assertEqual(entry.normalized_value, Decimal("5000.0000"))
        self.assertEqual(entry.display_value(), "5 km")

    def test_change_movement_type_invalidates_unit(self):
        # Un movimiento de carga existente no acepta unidades de tiempo.
        entry = self.make_entry(value="100", reps=1)
        entry.unit = "min"
        with self.assertRaises(ValidationError):
            entry.save()

    def test_format_normalized_for_seconds_and_calories(self):
        self.assertEqual(format_normalized(Decimal("45"), "TIME"), ("45", "s"))
        self.assertEqual(format_normalized(Decimal("225"), "TIME"), ("3:45", "min"))
        self.assertEqual(format_normalized(Decimal("500"), "DISTANCE"), ("500", "m"))
        self.assertEqual(format_normalized(Decimal("80"), "CALORIES"), ("80", "cal"))
        self.assertEqual(format_normalized(Decimal("102.0583"), "LOAD", "lb"), ("225", "lb"))

    def test_metric_key_labels(self):
        self.assertEqual(metric_key_label("load:1rm"), "1RM")
        self.assertEqual(metric_key_label("load:5rm"), "5RM")
        self.assertEqual(metric_key_label("reps:unbroken"), "Sin interrupción")
        self.assertEqual(metric_key_label("reps:standard"), "Total (con cortes)")

    def test_percent_improvement(self):
        self.assertEqual(percent_improvement(100, 120), 20.0)
        self.assertEqual(percent_improvement(120, 100, lower_is_better=True), 16.7)
        self.assertIsNone(percent_improvement(0, 10))

    # ------------------------------------------------------------------
    # Cálculo de PRs
    # ------------------------------------------------------------------
    def test_best_result_is_the_current_pr(self):
        old = self.make_entry(value="140", reps=1, days_ago=30)
        self.make_entry(value="150", reps=1, days_ago=20)
        best = self.make_entry(value="160", reps=1, days_ago=10)

        pr = self.current_pr(self.deadlift, "load:1rm")
        self.assertEqual(pr.performance_entry_id, best.id)
        self.assertEqual(pr.achieved_at, best.performed_at)
        self.assertNotEqual(pr.performance_entry_id, old.id)

    def test_prs_are_separated_by_repetition_modality(self):
        one_rm = self.make_entry(value="180", reps=1)
        five_rm = self.make_entry(value="140", reps=5)
        self.make_entry(value="150", reps=3)

        self.assertEqual(
            self.current_pr(self.deadlift, "load:1rm").performance_entry_id, one_rm.id
        )
        self.assertEqual(
            self.current_pr(self.deadlift, "load:5rm").performance_entry_id, five_rm.id
        )
        self.assertEqual(
            PersonalRecord.objects.filter(user=self.user, movement=self.deadlift).count(),
            3,
        )

    def test_ties_favor_the_earliest_result(self):
        first = self.make_entry(value="180", reps=1, days_ago=10)
        self.make_entry(value="180", reps=1, days_ago=2)
        self.make_entry(value="180", reps=1, days_ago=0)

        pr = self.current_pr(self.deadlift, "load:1rm")
        self.assertEqual(pr.performance_entry_id, first.id)

    def test_comparing_lb_and_kg_uses_normalized_values(self):
        # 225 lb ≈ 102.06 kg es mejor que 100 kg.
        lb_entry = self.make_entry(value="225", unit="lb", reps=1, days_ago=5)
        self.make_entry(value="100", unit="kg", reps=1, days_ago=1)

        pr = self.current_pr(self.deadlift, "load:1rm")
        self.assertEqual(pr.performance_entry_id, lb_entry.id)
        # El PR se muestra en la unidad preferida del usuario.
        self.assertEqual(pr.display_value("kg"), "102.06 kg")
        self.assertEqual(pr.display_value("lb"), "225 lb")

    def test_updating_entry_recalculates_pr(self):
        first = self.make_entry(value="100", reps=1, days_ago=5)
        second = self.make_entry(value="150", reps=1, days_ago=3)
        self.assertEqual(
            self.current_pr(self.deadlift, "load:1rm").performance_entry_id, second.id
        )

        first.result_value = Decimal("200")
        first.save()
        self.assertEqual(
            self.current_pr(self.deadlift, "load:1rm").performance_entry_id, first.id
        )

        first.result_value = Decimal("90")
        first.save()
        self.assertEqual(
            self.current_pr(self.deadlift, "load:1rm").performance_entry_id, second.id
        )

    def test_deleting_entry_recalculates_or_removes_pr(self):
        best = self.make_entry(value="180", reps=1, days_ago=10)
        second = self.make_entry(value="170", reps=1, days_ago=5)
        third = self.make_entry(value="160", reps=1, days_ago=1)

        best.delete()
        self.assertEqual(
            self.current_pr(self.deadlift, "load:1rm").performance_entry_id, second.id
        )

        second.delete()
        self.assertEqual(
            self.current_pr(self.deadlift, "load:1rm").performance_entry_id, third.id
        )

        third.delete()
        self.assertIsNone(self.current_pr(self.deadlift, "load:1rm"))
        self.assertFalse(
            PersonalRecord.objects.filter(user=self.user, movement=self.deadlift).exists()
        )

    def test_changing_modality_moves_the_pr(self):
        one_rm = self.make_entry(value="100", reps=1, days_ago=10)
        three_rm = self.make_entry(value="200", reps=3, days_ago=5)
        self.assertEqual(
            self.current_pr(self.deadlift, "load:3rm").performance_entry_id,
            three_rm.id,
        )

        three_rm.repetitions = 1
        three_rm.save()
        self.assertIsNone(self.current_pr(self.deadlift, "load:3rm"))
        self.assertEqual(
            self.current_pr(self.deadlift, "load:1rm").performance_entry_id,
            three_rm.id,
        )
        self.assertNotEqual(one_rm.id, three_rm.id)

    def test_changing_movement_recalculates_both_movements(self):
        entry = self.make_entry(value="100", reps=1)
        self.assertEqual(
            self.current_pr(self.deadlift, "load:1rm").performance_entry_id, entry.id
        )

        entry.movement = self.squat
        entry.save()
        self.assertIsNone(self.current_pr(self.deadlift, "load:1rm"))
        self.assertEqual(
            self.current_pr(self.squat, "load:1rm").performance_entry_id, entry.id
        )

    def test_user_preferred_unit_does_not_change_normalized_storage(self):
        self.user.profile.preferred_weight_unit = "lb"
        self.user.profile.save()
        entry = self.make_entry(value="100", unit="kg", reps=1)
        self.assertEqual(entry.normalized_value, Decimal("100.0000"))
        self.assertEqual(entry.display_value("lb"), "220.46 lb")

    def test_recalculate_pr_is_idempotent(self):
        entry = self.make_entry(value="120", reps=1)
        from apps.performance.services import recalculate_pr

        recalculate_pr(self.user.id, self.deadlift.id, "load:1rm")
        recalculate_pr(self.user.id, self.deadlift.id, "load:1rm")
        records = PersonalRecord.objects.filter(
            user=self.user, movement=self.deadlift, metric_key="load:1rm"
        )
        self.assertEqual(records.count(), 1)
        self.assertEqual(records.first().performance_entry_id, entry.id)

    def test_entries_for_metric_filters_correctly(self):
        one_rm = self.make_entry(value="100", reps=1)
        self.make_entry(value="80", reps=5)
        qs = entries_for_metric(self.user.id, self.deadlift, "load:1rm")
        self.assertEqual(list(qs), [one_rm])

    def test_normalize_entry_fields_in_memory(self):
        entry = PerformanceEntry(
            user=self.user,
            movement=self.deadlift,
            result_value=Decimal("225"),
            unit="lb",
            repetitions=None,
        )
        normalize_entry_fields(entry)
        self.assertEqual(entry.repetitions, 1)
        self.assertEqual(entry.normalized_value, Decimal("102.0583"))
        self.assertEqual(entry.unit, "lb")
