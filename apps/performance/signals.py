from __future__ import annotations

from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from .models import PerformanceEntry


@receiver(pre_save, sender=PerformanceEntry)
def remember_previous_entry(sender, instance, raw=False, **kwargs):
    if raw or not instance.pk:
        instance._previous_pr_state = None
        return
    previous = (
        PerformanceEntry.objects.filter(pk=instance.pk)
        .select_related("movement")
        .first()
    )
    if previous is None:
        instance._previous_pr_state = None
        return
    from .services import metric_key_for_entry

    instance._previous_pr_state = (
        previous.user_id,
        previous.movement_id,
        metric_key_for_entry(previous),
    )


@receiver(post_save, sender=PerformanceEntry)
def update_pr_after_save(sender, instance, raw=False, created=False, **kwargs):
    if raw:
        return
    from .services import metric_key_for_entry, recalculate_pr

    states = set()
    previous = getattr(instance, "_previous_pr_state", None)
    if previous:
        states.add(previous)
    states.add(
        (
            instance.user_id,
            instance.movement_id,
            metric_key_for_entry(instance),
        )
    )
    for user_id, movement_id, metric_key in states:
        if user_id and movement_id and metric_key:
            recalculate_pr(user_id, movement_id, metric_key)
    instance._previous_pr_state = None


@receiver(post_delete, sender=PerformanceEntry)
def update_pr_after_delete(sender, instance, **kwargs):
    from .services import metric_key_for_entry, recalculate_pr

    try:
        metric_key = metric_key_for_entry(instance)
    except Exception:
        return
    if instance.user_id and instance.movement_id:
        recalculate_pr(instance.user_id, instance.movement_id, metric_key)
