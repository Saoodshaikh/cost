import logging

from django.core.exceptions import ValidationError
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import OperationalDelay
from .serializers import OperationalDelayListSerializer, OperationalDelaySerializer
from .services import fetch_shifts_from_siteops, fetch_vehicles_from_siteops

logger = logging.getLogger(__name__)


class OperationalDelayViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    search_fields = ['title', 'delay_reason', 'vehicle', 'shift', 'status']
    queryset = OperationalDelay.objects.all()
    serializer_class = OperationalDelaySerializer
    lookup_field = 'uuid'
    ordering = '-created_at'

    def get_serializer_class(self):
        if self.action == 'list':
            return OperationalDelayListSerializer
        return OperationalDelaySerializer

    def get_queryset(self):
        queryset = OperationalDelay.objects.filter(
            customer=self.request.user.org, is_active=True
        )

        filter_map = {
            'status': self.request.query_params.get('status', None),
            'vehicle': self.request.query_params.get('vehicle', None),
            'shift': self.request.query_params.get('shift', None),
        }
        filters = {k: v for k, v in filter_map.items() if v not in [None, ""]}
        return queryset.filter(**filters)

    def create(self, request, *args, **kwargs):
        data = request.data.copy()
        data['customer'] = request.user.org.id

        serializer = OperationalDelaySerializer(data=data)
        try:
            if serializer.is_valid():
                serializer.save()
            else:
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except ValidationError as e:
            return Response({'msg': str(e)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({'msg': 'success', 'data': serializer.data}, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        try:
            data = request.data.copy()
            data['customer'] = request.user.org.id
            data['updated_at'] = timezone.now()

            instance = self.get_object()
            serializer = OperationalDelaySerializer(instance, data=data, partial=True)
            if serializer.is_valid():
                serializer.save()
            else:
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
            return Response({'msg': 'success'}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        instance.is_active = False
        instance.save()
        return Response({'msg': 'Operational delay deleted'}, status=status.HTTP_200_OK)

    @action(detail=False, methods=['get'], url_path='shifts')
    def get_shifts(self, request):
        params = {}
        search = request.query_params.get('search', None)
        if search:
            params['search'] = search
        shifts_data = fetch_shifts_from_siteops(params=params)
        return Response(shifts_data, status=status.HTTP_200_OK)

    @action(detail=False, methods=['get'], url_path='vehicles')
    def get_vehicles(self, request):
        params = {}
        search = request.query_params.get('search', None)
        if search:
            params['search'] = search
        vehicles_data = fetch_vehicles_from_siteops(params=params)
        return Response(vehicles_data, status=status.HTTP_200_OK)
