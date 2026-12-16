from __future__ import annotations

from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.profiles.serializers import MeSerializer, MeUpdateSerializer


class MeView(APIView):
    """Usuario autenticado. GET devuelve usuario + perfil; PATCH actualiza datos."""

    def get(self, request):
        return Response(MeSerializer(request.user).data)

    def patch(self, request):
        serializer = MeUpdateSerializer(
            request.user, data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        user = get_user_model().objects.get(pk=request.user.pk)
        return Response(MeSerializer(user).data, status=status.HTTP_200_OK)
