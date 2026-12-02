from rest_framework.permissions import AllowAny
from rest_framework.viewsets import ReadOnlyModelViewSet

from .models import Area
from .serializers import AreaSerializer


class AreaViewSet(ReadOnlyModelViewSet):
    permission_classes = [AllowAny]
    serializer_class = AreaSerializer
    queryset = Area.objects.select_related("parent")
