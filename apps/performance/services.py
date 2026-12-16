"""Reglas de negocio de rendimiento: normalización, PRs y formato.

Toda la lógica de comparación vive aquí para que vistas, API, formularios,
señales y pruebas compartan exactamente las mismas reglas.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django.core.exceptions import ValidationError
from django.db import transaction

from apps.movements.models import DEFAULT_UNIT, UNIT_OPTIONS, MeasurementType

LB_TO_KG = Decimal("0.45359237")
KG_TO_LB = Decimal("1") / LB_TO_KG
FOUR_PLACES = Decimal("0.0001")
THREE_PLACES = Decimal("0.001")

UNIT_ALIASES = {
    "kgs": "kg",
    "kilo": "kg",
    "kilos": "kg",
    "kilogramo": "kg",
    "kilogramos": "kg",
    "lbs": "lb",
    "libra": "lb",
    "libras": "lb",
    "rep": "reps",
    "repeticion": "reps",
    "repeticiones": "reps",
    "seg": "s",
    "segundo": "s",
    "segundos": "s",
    "sec": "s",
    "second": "s",
    "seconds": "s",
    "minuto": "min",
    "minutos": "min",
    "mins": "min",
    "mts": "m",
    "metro": "m",
    "metros": "m",
    "kilometro": "km",
    "kilometros": "km",
    "kms": "km",
    "ronda": "rounds",
    "rondas": "rounds",
    "round": "rounds",
    "caloria": "cal",
    "calorias": "cal",
    "kcal": "kcal",
}

CANONICAL_UNIT = {
    MeasurementType.LOAD: "kg",
    MeasurementType.REPS: "reps",
    MeasurementType.TIME: "s",
    MeasurementType.DISTANCE: "m",
    MeasurementType.ROUNDS: "rounds",
    MeasurementType.CALORIES: "cal",
}

ALL_UNIT_CHOICES = [
    ("kg", "kg"),
    ("lb", "lb"),
    ("reps", "reps"),
    ("s", "segundos"),
    ("min", "minutos"),
    ("m", "metros"),
    ("km", "kilómetros"),
    ("rounds", "rondas"),
    ("cal", "calorías"),
    ("kcal", "kcal"),
]

METRIC_ORDER = {
    "time": 0,
    "distance": 1,
    "rounds": 2,
    "calories": 3,
}


def _to_decimal(value) -> Decimal:
    if value is None or value == "":
        raise ValidationError({"result_value": "Introduce un valor."})
    try:
        number = value if isinstance(value, Decimal) else Decimal(str(value).strip())
    except (InvalidOperation, ValueError, TypeError, AttributeError):
        raise ValidationError({"result_value": "Introduce un número válido."})
    if not number.is_finite():
        raise ValidationError({"result_value": "Introduce un número válido."})
    return number


def normalize_unit(measurement_type: str, unit: str | None) -> str:
    raw = (unit or "").strip().lower()
    if not raw:
        return DEFAULT_UNIT.get(measurement_type, "")
    canonical = UNIT_ALIASES.get(raw, raw)
    allowed = {code for code, _ in UNIT_OPTIONS.get(measurement_type, [])}
    if canonical not in allowed:
        raise ValidationError(
            {"unit": f"La unidad «{unit}» no corresponde a este tipo de movimiento."}
        )
    return canonical


def normalized_unit_for(measurement_type: str) -> str:
    return CANONICAL_UNIT.get(measurement_type, "")


def is_lower_better(measurement_type: str) -> bool:
    return measurement_type == MeasurementType.TIME


def normalize_entry_fields(entry) -> None:
    """Normaliza y valida un PerformanceEntry en memoria (no guarda).

    - Pesos: se guardan normalizados en kilogramos.
    - Tiempo: normalizado en segundos; duration_seconds se completa.
    - Distancia: normalizada en metros.
    - Calorías: normalizadas en calorías (kcal * 1000).
    - Repeticiones: se exige entero y se copia a repetitions.
    """
    movement = getattr(entry, "movement", None)
    if movement is None:
        raise ValidationError({"movement": "Selecciona un movimiento."})

    session = getattr(entry, "session", None)
    if (
        session is not None
        and getattr(entry, "user_id", None)
        and session.user_id != entry.user_id
    ):
        raise ValidationError(
            {"session": "No puedes asociar una sesión de otro usuario."}
        )

    measurement_type = movement.measurement_type
    value = _to_decimal(getattr(entry, "result_value", None))
    if value <= 0:
        raise ValidationError({"result_value": "El resultado debe ser mayor que cero."})
    if value > Decimal("100000000"):
        raise ValidationError({"result_value": "El resultado es demasiado grande."})

    unit = normalize_unit(measurement_type, getattr(entry, "unit", None))
    errors: dict[str, str] = {}
    normalized = value
    repetitions = None
    is_unbroken = False
    duration_seconds = None

    if measurement_type == MeasurementType.LOAD:
        if unit == "lb":
            normalized = value * LB_TO_KG
        reps = getattr(entry, "repetitions", None)
        if reps in (None, ""):
            reps = 1
        try:
            reps = int(reps)
        except (TypeError, ValueError):
            raise ValidationError({"repetitions": "Indica un número de repeticiones válido."})
        if reps < 1 or reps > 20:
            raise ValidationError(
                {"repetitions": "El número de repeticiones debe estar entre 1 y 20."}
            )
        repetitions = reps

    elif measurement_type == MeasurementType.REPS:
        if value != value.to_integral_value():
            raise ValidationError(
                {"result_value": "Las repeticiones deben ser un número entero."}
            )
        if value > Decimal("1000000"):
            raise ValidationError({"result_value": "El resultado es demasiado grande."})
        repetitions = int(value)
        is_unbroken = bool(getattr(entry, "is_unbroken", False))

    elif measurement_type == MeasurementType.TIME:
        if unit == "min":
            normalized = value * Decimal("60")
        duration_seconds = int(normalized.to_integral_value(rounding=ROUND_HALF_UP))
        if duration_seconds < 1:
            raise ValidationError({"result_value": "El tiempo debe ser de al menos 1 segundo."})
        if duration_seconds > 86400 * 7:
            raise ValidationError({"result_value": "El tiempo no puede superar 7 días."})

    elif measurement_type == MeasurementType.DISTANCE:
        if unit == "km":
            normalized = value * Decimal("1000")

    elif measurement_type == MeasurementType.CALORIES:
        if unit == "kcal":
            normalized = value * Decimal("1000")

    elif measurement_type == MeasurementType.ROUNDS:
        normalized = value

    else:
        raise ValidationError({"movement": "Tipo de medición desconocido."})

    if errors:
        raise ValidationError(errors)

    entry.result_value = value.quantize(THREE_PLACES, rounding=ROUND_HALF_UP)
    entry.unit = unit
    entry.normalized_value = normalized.quantize(FOUR_PLACES, rounding=ROUND_HALF_UP)
    entry.repetitions = repetitions
    entry.is_unbroken = is_unbroken
    entry.duration_seconds = duration_seconds


def metric_key_for_entry(entry) -> str:
    measurement_type = entry.movement.measurement_type
    if measurement_type == MeasurementType.LOAD:
        return f"load:{entry.repetitions or 1}rm"
    if measurement_type == MeasurementType.REPS:
        return "reps:unbroken" if entry.is_unbroken else "reps:standard"
    if measurement_type == MeasurementType.TIME:
        return "time"
    if measurement_type == MeasurementType.DISTANCE:
        return "distance"
    if measurement_type == MeasurementType.ROUNDS:
        return "rounds"
    if measurement_type == MeasurementType.CALORIES:
        return "calories"
    return measurement_type.lower()


def metric_key_label(metric_key: str) -> str:
    if not metric_key:
        return ""
    if metric_key.startswith("load:"):
        suffix = metric_key.split(":", 1)[1]
        return suffix.upper() if suffix.endswith("rm") else metric_key
    labels = {
        "reps:unbroken": "Sin interrupción",
        "reps:standard": "Total (con cortes)",
        "time": "Tiempo",
        "distance": "Distancia",
        "rounds": "Rondas",
        "calories": "Calorías",
    }
    return labels.get(metric_key, metric_key)


def metric_sort_key(metric_key: str):
    if metric_key.startswith("load:"):
        raw = metric_key.split(":", 1)[1].replace("rm", "")
        try:
            return (0, int(raw), "")
        except ValueError:
            return (0, 999, metric_key)
    if metric_key == "reps:unbroken":
        return (1, 0, "")
    if metric_key == "reps:standard":
        return (1, 1, "")
    return (2, METRIC_ORDER.get(metric_key, 99), metric_key)


def _filter_for_metric(qs, measurement_type: str, metric_key: str):
    if measurement_type == MeasurementType.LOAD:
        if not metric_key.startswith("load:") or not metric_key.endswith("rm"):
            return qs.none()
        try:
            reps = int(metric_key.split(":", 1)[1][:-2])
        except ValueError:
            return qs.none()
        return qs.filter(repetitions=reps)
    if measurement_type == MeasurementType.REPS:
        if metric_key == "reps:unbroken":
            return qs.filter(is_unbroken=True)
        if metric_key == "reps:standard":
            return qs.filter(is_unbroken=False)
        return qs.none()
    if metric_key == measurement_type.lower():
        return qs
    return qs.none()


def entries_for_metric(user_id: int, movement, metric_key: str):
    from .models import PerformanceEntry

    qs = PerformanceEntry.objects.filter(user_id=user_id, movement=movement)
    return _filter_for_metric(qs, movement.measurement_type, metric_key)


@transaction.atomic
def recalculate_pr(user_id: int, movement_id: int, metric_key: str):
    """Recalcula el PR vigente para (usuario, movimiento, modalidad).

    El PR es una proyección del historial: si el resultado que lo respaldaba
    desaparece o cambia, el siguiente mejor resultado ocupa su lugar.
    En empates gana el resultado más antiguo.
    """
    from django.contrib.auth import get_user_model

    from apps.movements.models import Movement

    from .models import PersonalRecord

    if not get_user_model().objects.filter(pk=user_id).exists():
        return None

    movement = Movement.objects.filter(pk=movement_id).only("measurement_type").first()
    if movement is None:
        PersonalRecord.objects.filter(
            user_id=user_id, movement_id=movement_id, metric_key=metric_key
        ).delete()
        return None

    qs = entries_for_metric(user_id, movement, metric_key)
    if is_lower_better(movement.measurement_type):
        order = ["normalized_value", "performed_at", "id"]
    else:
        order = ["-normalized_value", "performed_at", "id"]
    best = qs.order_by(*order).first()

    if best is None:
        PersonalRecord.objects.filter(
            user_id=user_id, movement_id=movement_id, metric_key=metric_key
        ).delete()
        return None

    # Un resultado solo puede respaldar un PR vigente.
    PersonalRecord.objects.filter(performance_entry=best).exclude(
        user_id=user_id, movement_id=movement_id, metric_key=metric_key
    ).delete()

    pr, _ = PersonalRecord.objects.update_or_create(
        user_id=user_id,
        movement_id=movement_id,
        metric_key=metric_key,
        defaults={
            "performance_entry": best,
            "achieved_at": best.performed_at,
        },
    )
    return pr


def recalculate_pr_for_entry(entry) -> None:
    recalculate_pr(entry.user_id, entry.movement_id, metric_key_for_entry(entry))


def recalculate_all_for_movement(movement_id: int) -> None:
    """Recalcula todos los PRs de un movimiento (útil desde el admin)."""
    from apps.movements.models import Movement

    from .models import PerformanceEntry, PersonalRecord

    movement = Movement.objects.filter(pk=movement_id).first()
    if movement is None:
        return
    keys: set[tuple[int, str]] = set()
    for entry in PerformanceEntry.objects.filter(movement=movement).select_related("movement"):
        keys.add((entry.user_id, metric_key_for_entry(entry)))
    for user_id, key in keys:
        recalculate_pr(user_id, movement_id, key)
    valid = {(user_id, key) for user_id, key in keys}
    for pr in PersonalRecord.objects.filter(movement_id=movement_id):
        if (pr.user_id, pr.metric_key) not in valid:
            pr.delete()


# ---------------------------------------------------------------------------
# Conversión y formato para mostrar resultados
# ---------------------------------------------------------------------------
def preferred_weight_value(normalized_kg: Decimal, unit: str) -> tuple[Decimal, str]:
    if unit == "lb":
        return normalized_kg * KG_TO_LB, "lb"
    return normalized_kg, "kg"


def _trim_decimal(value: Decimal, places: int = 2) -> str:
    quant = Decimal(1).scaleb(-places)
    rounded = value.quantize(quant, rounding=ROUND_HALF_UP)
    text = format(rounded, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def format_normalized(normalized_value: Decimal, measurement_type: str, preferred_unit: str = "kg") -> tuple[str, str]:
    """Devuelve (número formateado, etiqueta de unidad) para mostrar."""
    value = Decimal(normalized_value)

    if measurement_type == MeasurementType.LOAD:
        converted, unit = preferred_weight_value(value, preferred_unit)
        return _trim_decimal(converted, 2), unit

    if measurement_type == MeasurementType.REPS:
        return _trim_decimal(value, 0), "reps"

    if measurement_type == MeasurementType.TIME:
        if value >= 60:
            minutes = int(value // 60)
            remainder = value - Decimal(minutes * 60)
            if remainder == remainder.to_integral_value():
                return f"{minutes}:{int(remainder):02d}", "min"
            return f"{minutes}:{float(remainder):04.1f}", "min"
        return _trim_decimal(value, 1), "s"

    if measurement_type == MeasurementType.DISTANCE:
        if value >= 1000:
            return _trim_decimal(value / Decimal("1000"), 2), "km"
        return _trim_decimal(value, 1), "m"

    if measurement_type == MeasurementType.ROUNDS:
        return _trim_decimal(value, 1), "rondas"

    if measurement_type == MeasurementType.CALORIES:
        if value >= 1000:
            return _trim_decimal(value, 0), "cal"
        return _trim_decimal(value, 0), "cal"

    return _trim_decimal(value, 2), ""


def format_entry_value(entry, preferred_unit: str = "kg") -> str:
    number, unit = format_normalized(
        entry.normalized_value, entry.movement.measurement_type, preferred_unit
    )
    return f"{number} {unit}".strip()


def display_metric_value(entry, preferred_unit: str = "kg") -> str:
    """Versión que acepta entradas de PR (performance_entry) o entradas normales."""
    target = getattr(entry, "performance_entry", entry)
    return format_entry_value(target, preferred_unit)


def chart_point(target, preferred_unit: str = "kg") -> tuple[float, str]:
    """Valor numérico y unidad para graficar (siempre en la misma escala)."""
    entry = getattr(target, "performance_entry", target)
    measurement_type = entry.movement.measurement_type
    value = Decimal(entry.normalized_value)

    if measurement_type == MeasurementType.LOAD:
        converted, unit = preferred_weight_value(value, preferred_unit)
        return float(converted), unit
    if measurement_type == MeasurementType.REPS:
        return float(value), "reps"
    if measurement_type == MeasurementType.TIME:
        return float(value), "s"
    if measurement_type == MeasurementType.DISTANCE:
        return float(value), "m"
    if measurement_type == MeasurementType.ROUNDS:
        return float(value), "rondas"
    if measurement_type == MeasurementType.CALORIES:
        return float(value), "cal"
    return float(value), ""


def percent_improvement(first: float, last: float, lower_is_better: bool = False) -> float | None:
    if first == 0:
        return None
    change = (last - first) / abs(first) * 100
    if lower_is_better:
        change = -change
    return round(change, 1)
