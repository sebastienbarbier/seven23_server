"""
    Root views of api
"""

import json

import markdown2
from django.http import HttpResponse, JsonResponse
from django.views.decorators.http import require_GET

from django.conf import settings
from django.db import DatabaseError, connection
from rest_framework.decorators import api_view

from seven23.html_sanitize import sanitize_html
from seven23.models.terms.models import TermsAndConditions

@api_view(["GET"])
def api_init(request):
    """
        Return status on client initialisation
    """
    result = {}

    # Return API Version. ``version`` is the package version string ("2.0.0").
    result['version'] = settings.VERSION
    result['api_version'] = settings.API_VERSION
    # Kept for older installed apps. The hosted service is free, so saas is always false.
    result['saas'] = False
    result['allow_account_creation'] = settings.ALLOW_ACCOUNT_CREATION
    result['contact'] = settings.CONTACT_EMAIL
    result['subscription'] = False
    result['shellui'] = {
        'identity_url': settings.SHELLUI_ISSUER,
        'company_id': settings.SHELLUI_COMPANY_ID,
        'admin_url': settings.SHELLUI_ADMIN_URL,
    }

    try:
        terms = TermsAndConditions.objects.latest('date')
        result['terms_and_conditions_date'] = terms.date.strftime("%Y-%m-%d")
        result['terms_and_conditions'] = sanitize_html(markdown2.markdown(terms.markdown))
    except TermsAndConditions.DoesNotExist:
        result['terms_and_conditions_date'] = None
        result['terms_and_conditions'] = None

    # Return json format string.
    j = json.dumps(result, separators=(',', ':'))
    return HttpResponse(j, content_type='application/json')  # pylint: disable=http-response-with-content-type-json


@require_GET
def api_health(request):
    """
        Lightweight health check for Docker and orchestrators.
        Returns 200 when the database answers, 503 otherwise.
    """
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
            cursor.fetchone()
    except DatabaseError:
        return JsonResponse({'status': 'error'}, status=503)
    return JsonResponse({'status': 'ok'})
