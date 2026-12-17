"""Tests for GET /api/health, used by the Docker HEALTHCHECK."""

from unittest import mock

from django.db import DatabaseError
from django.test import TestCase


class HealthCheckTest(TestCase):
    """Health endpoint used by the container HEALTHCHECK."""

    def test_health_returns_ok_without_authentication(self):
        """The endpoint answers 200 with a status of ok, without authentication."""
        response = self.client.get('/api/health')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'status': 'ok'})
        self.assertIn('application/json', response['Content-Type'])

    def test_health_rejects_post(self):
        """Only GET is allowed."""
        response = self.client.post('/api/health')
        self.assertEqual(response.status_code, 405)

    def test_health_returns_503_when_database_is_down(self):
        """A database error answers 503 with a status of error."""
        with mock.patch('seven23.api.views.connection.cursor', side_effect=DatabaseError):
            response = self.client.get('/api/health')
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {'status': 'error'})

    def test_health_follows_maintenance_mode(self):
        """In maintenance mode the health endpoint is blocked like the other API routes."""
        # The middleware reads MAINTENANCE from the seven23.settings module.
        with mock.patch('seven23.middleware.settings.MAINTENANCE', True):
            self.assertEqual(self.client.get('/api/init').status_code, 503)
            self.assertEqual(self.client.get('/api/health').status_code, 503)
