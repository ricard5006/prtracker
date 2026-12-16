from __future__ import annotations

from django import template

from apps.performance.services import (
    display_metric_value,
    format_normalized,
    metric_key_label as service_metric_key_label,
)

register = template.Library()


@register.filter
def display_value(target, preferred_unit="kg"):
    return display_metric_value(target, preferred_unit or "kg")


@register.filter
def display_unit(target, preferred_unit="kg"):
    entry = getattr(target, "performance_entry", target)
    _, unit = format_normalized(
        entry.normalized_value, entry.movement.measurement_type, preferred_unit or "kg"
    )
    return unit


@register.filter
def metric_label(value):
    if isinstance(value, str):
        return service_metric_key_label(value)
    key = getattr(value, "metric_key", "")
    return service_metric_key_label(key)


@register.filter
def signed_percent(value):
    if value is None:
        return "—"
    return f"{value:+.1f}%"


@register.filter
def visibility_label(value):
    return "Público" if value == "PUBLIC" else "Privado"
