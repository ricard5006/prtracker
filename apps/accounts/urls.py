from django.conf import settings
from django.urls import path

from . import views

urlpatterns = [
    path("", views.landing, name="landing"),
    path("health/", views.health, name="health"),
    path("health", views.health),
]

# La URL puede existir en desarrollo, pero la vista vuelve a comprobar
# DEBUG y ENABLE_DEV_LOGIN en cada petición. En producción la bandera es False.
if settings.ENABLE_DEV_LOGIN:
    urlpatterns += [path("dev-login/", views.dev_login, name="dev_login")]
