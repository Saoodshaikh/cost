from django.test import TestCase
from rest_framework.test import APITestCase
from rest_framework import status
from django.urls import reverse
from users.models import Organisation, User
from .models import OperationDelay


class OperationDelayModelTest(TestCase):
    def setUp(self):
        self.org = Organisation.objects.create(name='Test Org', domain='test.com')
        self.user = User.objects.create_user(
            email='test@test.com', password='testpass123',
            first_name='Test', last_name='User', org=self.org
        )

    def test_create_operation_delay(self):
        delay = OperationDelay.objects.create(
            customer=self.org, vehicle='Vehicle-001', shift='Morning'
        )
        self.assertEqual(delay.vehicle, 'Vehicle-001')
        self.assertEqual(delay.shift, 'Morning')


class OperationDelayAPITest(APITestCase):
    def setUp(self):
        self.org = Organisation.objects.create(name='Test Org', domain='test.com')
        self.user = User.objects.create_user(
            email='test@test.com', password='testpass123',
            first_name='Test', last_name='User', org=self.org
        )
        self.client.force_authenticate(user=self.user)
        self.url = reverse('operation-delay-list')

    def test_create_operation_delay_success(self):
        data = {'vehicle': 'Vehicle-001', 'shift': 'Morning', 'reason': 'Traffic'}
        response = self.client.post(self.url, data)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_create_operation_delay_empty_vehicle(self):
        data = {'vehicle': '', 'shift': 'Morning'}
        response = self.client.post(self.url, data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('vehicle', response.data)

    def test_create_operation_delay_empty_shift(self):
        data = {'vehicle': 'Vehicle-001', 'shift': ''}
        response = self.client.post(self.url, data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('shift', response.data)

    def test_create_operation_delay_missing_vehicle(self):
        data = {'shift': 'Morning'}
        response = self.client.post(self.url, data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('vehicle', response.data)

    def test_create_operation_delay_missing_shift(self):
        data = {'vehicle': 'Vehicle-001'}
        response = self.client.post(self.url, data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('shift', response.data)

    def test_create_operation_delay_whitespace_vehicle(self):
        data = {'vehicle': '   ', 'shift': 'Morning'}
        response = self.client.post(self.url, data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('vehicle', response.data)

    def test_create_operation_delay_whitespace_shift(self):
        data = {'vehicle': 'Vehicle-001', 'shift': '   '}
        response = self.client.post(self.url, data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('shift', response.data)
