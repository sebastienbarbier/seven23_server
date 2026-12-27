"""Homepage setup status. The page does not create operators."""

from django.contrib.auth.models import User
from django.test import TestCase


class HomeSetupTest(TestCase):
    """POST / must not create a superuser, even on an empty database."""

    def test_post_does_not_create_a_superuser(self):
        User.objects.all().delete()
        self.assertEqual(User.objects.count(), 0)

        response = self.client.post('/', {
            'username': 'test',
            'email': 'admin@seven23.io',
            'password': 'abcd',
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(User.objects.count(), 0)
        self.assertContains(response, 'createsuperuser')
        self.assertNotContains(response, 'type="password"')

    def test_second_post_still_creates_nobody(self):
        User.objects.create_user('already', 'already@seven23.test', 'a-long-password')
        before = User.objects.count()
        self.client.post('/', {
            'username': 'test',
            'email': 'admin@seven23.io',
            'password': 'abcd',
        })
        self.assertEqual(User.objects.count(), before)
