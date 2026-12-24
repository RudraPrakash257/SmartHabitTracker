from django.test import TestCase
from django.contrib.auth.models import User
from django.urls import reverse

class AccountsTests(TestCase):
    def test_register_view(self):
        response = self.client.get(reverse('accounts:register'))
        self.assertEqual(response.status_code, 200)

    def test_login_view(self):
        response = self.client.get(reverse('login'))
        self.assertEqual(response.status_code, 200)

