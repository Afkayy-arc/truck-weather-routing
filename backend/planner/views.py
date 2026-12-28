from django.http import JsonResponse
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.views import exception_handler as default_handler

from .geocoding import search
from .serializers import PlanSerializer
from .service import TripError, plan
from .upstream import UpstreamError
from .vehicle import NoRouteError


class PlanView(APIView):
    throttle_scope = "plan"

    def post(self, request):
        serializer = PlanSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(plan(serializer.trip()))


class GeocodeView(APIView):
    throttle_scope = "geocode"

    def get(self, request):
        text = " ".join(request.query_params.get("q", "").split())[:100]
        return Response({"places": search(text) if len(text) >= 2 else []})


def health(_request):
    return JsonResponse({"status": "ok"})


def exception_handler(error, context):
    """Every error has the same shape: {"detail": "a sentence for the user"}."""
    if isinstance(error, TripError | NoRouteError):
        return Response({"detail": str(error)}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)
    if isinstance(error, UpstreamError):
        return Response({"detail": str(error)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    response = default_handler(error, context)
    if response is not None and "detail" not in response.data:
        response.data = {"detail": "Some trip details are not valid.", "fields": response.data}
    return response
