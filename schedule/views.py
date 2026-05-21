from rest_framework import viewsets, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .models import OperationDelay
from .serializers import OperationDelaySerializer, OperationDelayListSerializer


class OperationDelayViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    queryset = OperationDelay.objects.all()
    serializer_class = OperationDelaySerializer
    lookup_field = 'uuid'
    search_fields = ['vehicle', 'shift']

    def get_serializer_class(self):
        if self.action == 'list':
            return OperationDelayListSerializer
        return OperationDelaySerializer

    def get_queryset(self):
        return OperationDelay.objects.filter(customer=self.request.user.org)

    def create(self, request, *args, **kwargs):
        data = request.data.copy()
        data['customer'] = request.user.org.id
        data['reported_by'] = request.user.id

        serializer = self.get_serializer(data=data)
        if serializer.is_valid():
            serializer.save()
            return Response(
                {'msg': 'Operation delay created successfully', 'data': serializer.data},
                status=status.HTTP_201_CREATED
            )
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def update(self, request, *args, **kwargs):
        data = request.data.copy()
        data['customer'] = request.user.org.id
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(
                {'msg': 'Operation delay updated successfully', 'data': serializer.data},
                status=status.HTTP_200_OK
            )
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
