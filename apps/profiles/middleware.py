from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.utils import timezone


class ProfileTimezoneMiddleware:
    """Activa la zona horaria del perfil durante la petición."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        tz_name = None
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            try:
                tz_name = user.profile.timezone
            except Exception:
                tz_name = None
        if tz_name:
            try:
                timezone.activate(ZoneInfo(tz_name))
            except ZoneInfoNotFoundError:
                timezone.deactivate()
        response = self.get_response(request)
        timezone.deactivate()
        return response
