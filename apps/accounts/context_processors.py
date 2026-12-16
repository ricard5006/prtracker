from django.conf import settings


def site_context(request):
    return {
        "APP_NAME": "PR Tracker",
        "GOOGLE_OAUTH_ENABLED": settings.GOOGLE_OAUTH_ENABLED,
        "ENABLE_DEV_LOGIN": settings.ENABLE_DEV_LOGIN,
    }
