"""Carga un historial de demostración para probar PR Tracker sin Google OAuth."""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.movements.models import MeasurementType, Movement, MovementCategory
from apps.performance.models import PerformanceEntry
from apps.profiles.models import ProfileVisibility, WeightUnit
from apps.training.models import TrainingSession

DEMO_EMAIL = "demo@prtracker.local"
DEMO_USERNAME = "danirojas"


class Command(BaseCommand):
    help = "Crea el atleta demo con movimientos, sesiones y resultados de ejemplo."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Borra el historial actual del usuario demo y lo vuelve a crear.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        User = get_user_model()
        user, created = User.objects.get_or_create(
            email=DEMO_EMAIL,
            defaults={
                "first_name": "Dani",
                "last_name": "Rojas",
                "is_active": True,
            },
        )
        if created:
            user.set_unusable_password()
            user.save(update_fields=["password"])

        profile = user.profile
        profile.username = self._available_username(DEMO_USERNAME, user)
        profile.display_name = "Dani Rojas"
        profile.bio = (
            "CrossFit, fuerza y halterofilia. Registrando cada PR y cada sesión "
            "para no olvidar de dónde vengo."
        )
        profile.profile_visibility = ProfileVisibility.PUBLIC
        profile.preferred_weight_unit = WeightUnit.KG
        profile.timezone = "America/Bogota"
        profile.save()

        has_history = PerformanceEntry.objects.filter(user=user).exists()
        if has_history and not options["reset"]:
            self.stdout.write(
                self.style.WARNING(
                    "El usuario demo ya tiene historial. Usa --reset para recrearlo."
                )
            )
            self._summary(user)
            return

        if options["reset"]:
            PerformanceEntry.objects.filter(user=user).delete()
            TrainingSession.objects.filter(user=user).delete()

        sessions = self._create_sessions(user)
        movements = self._create_movements(user)
        self._create_entries(user, movements, sessions)

        self.stdout.write(self.style.SUCCESS("Datos demo creados correctamente."))
        self._summary(user)

    # ------------------------------------------------------------------
    # Utilidades
    # ------------------------------------------------------------------
    def _available_username(self, base: str, user) -> str:
        from apps.profiles.models import UserProfile

        candidate = base
        suffix = 1
        while (
            UserProfile.objects.filter(username__iexact=candidate)
            .exclude(user=user)
            .exists()
        ):
            suffix += 1
            candidate = f"{base}{suffix}"
        return candidate

    def _category(self, slug: str) -> MovementCategory:
        return MovementCategory.objects.get(slug=slug)

    def _movement(
        self,
        user,
        name: str,
        category_slug: str,
        measurement_type: str,
        description: str,
        *,
        shared: bool = False,
    ) -> Movement:
        movement, _ = Movement.objects.get_or_create(
            owner=user,
            name=name,
            defaults={
                "category": self._category(category_slug),
                "measurement_type": measurement_type,
                "description": description,
                "is_shared": shared,
                "is_system": False,
            },
        )
        return movement

    def _create_movements(self, user) -> dict[str, Movement]:
        movements = {
            "power_snatch": self._movement(
                user,
                "Power Snatch",
                "weightlifting",
                MeasurementType.LOAD,
                "Arrancada de potencia. Registro mi mejor serie por repeticiones.",
                shared=True,
            ),
            "squat_snatch": self._movement(
                user,
                "Squat Snatch",
                "weightlifting",
                MeasurementType.LOAD,
                "Arrancada completa recibiendo en sentadilla.",
            ),
            "double_unders": self._movement(
                user,
                "Double Unders",
                "conditioning",
                MeasurementType.REPS,
                "Saltos dobles con cuerda. Las series unbroken compiten aparte.",
                shared=True,
            ),
            "box_jumps": self._movement(
                user,
                "Box Jumps",
                "conditioning",
                MeasurementType.REPS,
                "Saltos al cajón de 60 cm.",
            ),
            "row_1k": self._movement(
                user,
                "Remo 1 km",
                "conditioning",
                MeasurementType.TIME,
                "1.000 metros en remo. Menos tiempo es mejor.",
            ),
            "toes_to_bar": self._movement(
                user,
                "Toes to Bar",
                "gymnastics",
                MeasurementType.REPS,
                "Toes to bar estrictos o con kipping, según la serie.",
            ),
        }
        for system_name in ("Deadlift", "Back Squat"):
            movement = Movement.objects.filter(
                owner__isnull=True, name__iexact=system_name, is_system=True
            ).first()
            if movement is not None:
                movements[system_name.lower().replace(" ", "_")] = movement
        return movements

    def _create_sessions(self, user) -> dict[str, TrainingSession]:
        now = timezone.now()
        specs = [
            ("Fuerza + técnica", 34, "Trabajo de sentadilla y arrancada. Buenas sensaciones."),
            ("WOD 26.1", 21, "Metabólico corto con double unders y box jumps."),
            ("Día de peso muerto", 13, "Búsqueda de 1RM y series de aproximación."),
            ("Sesión de halterofilia", 6, "Power snatch y squat snatch al 90 %."),
        ]
        sessions: dict[str, TrainingSession] = {}
        for title, days_ago, notes in specs:
            session = TrainingSession.objects.create(
                user=user,
                title=title,
                notes=notes,
                session_date=now - timedelta(days=days_ago),
            )
            sessions[title] = session
        return sessions

    def _create_entries(self, user, movements, sessions):
        now = timezone.now()
        strength = sessions["Fuerza + técnica"]
        metcon = sessions["WOD 26.1"]
        deadlift_day = sessions["Día de peso muerto"]
        weightlifting_day = sessions["Sesión de halterofilia"]

        def add(
            movement,
            value,
            unit,
            days_ago,
            *,
            reps=None,
            unbroken=False,
            visibility=PerformanceEntry.Visibility.PRIVATE,
            session=None,
            notes="",
            hour=18,
        ):
            entry = PerformanceEntry(
                user=user,
                movement=movement,
                result_value=Decimal(str(value)),
                unit=unit,
                repetitions=reps,
                is_unbroken=unbroken,
                performed_at=now - timedelta(days=days_ago, hours=hour),
                visibility=visibility,
                session=session,
                notes=notes,
            )
            entry.save()
            return entry

        deadlift = movements["deadlift"]
        back_squat = movements["back_squat"]

        # Peso muerto: progresión de 1RM con una marca final pública.
        add(deadlift, "140", "kg", 210, notes="Primera marca registrada.")
        add(deadlift, "150", "kg", 165)
        add(deadlift, "160", "kg", 120, notes="Técnica sólida.")
        add(deadlift, "170", "kg", 75)
        add(
            deadlift,
            "180",
            "kg",
            13,
            visibility=PerformanceEntry.Visibility.PUBLIC,
            session=deadlift_day,
            notes="PR de 1RM. Salida limpia.",
        )
        add(deadlift, "175", "kg", 5, session=deadlift_day, notes="Serie de trabajo, no PR.")
        add(deadlift, "160", "kg", 52, reps=3, notes="3RM de referencia.")

        # Sentadilla trasera: 5RM público y 1RM privado.
        add(back_squat, "120", "kg", 190, reps=5)
        add(back_squat, "130", "kg", 140, reps=5)
        add(
            back_squat,
            "140",
            "kg",
            34,
            reps=5,
            visibility=PerformanceEntry.Visibility.PUBLIC,
            session=strength,
            notes="PR de 5RM con dos discos por lado.",
        )
        add(back_squat, "150", "kg", 34, session=strength, notes="1RM privado del mismo día.")

        # Halterofilia.
        power_snatch = movements["power_snatch"]
        add(power_snatch, "75", "kg", 95, notes="Power snatch al 85 %.")
        add(power_snatch, "80", "kg", 48)
        add(
            power_snatch,
            "85",
            "kg",
            6,
            visibility=PerformanceEntry.Visibility.PUBLIC,
            session=weightlifting_day,
            notes="PR de power snatch.",
        )
        add(movements["squat_snatch"], "90", "kg", 41)
        add(movements["squat_snatch"], "95", "kg", 6, session=weightlifting_day)

        # Gimnasia y acondicionamiento.
        double_unders = movements["double_unders"]
        add(double_unders, "70", "reps", 60, notes="Serie con varios cortes.")
        add(
            double_unders,
            "100",
            "reps",
            21,
            unbroken=True,
            visibility=PerformanceEntry.Visibility.PUBLIC,
            session=metcon,
            notes="100 unbroken, sin cortes.",
        )
        add(double_unders, "80", "reps", 9, unbroken=True)
        add(
            movements["box_jumps"],
            "50",
            "reps",
            21,
            visibility=PerformanceEntry.Visibility.PUBLIC,
            session=metcon,
            notes="50 saltos seguidos.",
        )
        add(movements["box_jumps"], "35", "reps", 70)
        # El tiempo se captura como número; en minutos, 3:45 = 3.75 min.
        add(
            movements["row_1k"],
            "3.75",
            "min",
            28,
            notes="Remo 1 km: 3 minutos 45 segundos.",
        )
        # 3:40 = 3.6667 minutos.
        add(
            movements["row_1k"],
            "3.6667",
            "min",
            11,
            visibility=PerformanceEntry.Visibility.PUBLIC,
            notes="Mejor tiempo de 1 km: 3:40.",
        )
        add(movements["toes_to_bar"], "21", "reps", 9, notes="21 T2B con kipping.")

    def _summary(self, user) -> None:
        from apps.performance.models import PersonalRecord

        entries = PerformanceEntry.objects.filter(user=user).count()
        records = PersonalRecord.objects.filter(user=user).count()
        public = PersonalRecord.objects.filter(
            user=user,
            performance_entry__visibility=PerformanceEntry.Visibility.PUBLIC,
        ).count()
        self.stdout.write(
            f"  Usuario: {user.email}\n"
            f"  Perfil:  /u/{user.profile.username}/\n"
            f"  Datos:   {entries} resultados | {records} PRs | {public} PRs públicos"
        )
