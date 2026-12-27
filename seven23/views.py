"""
    Main views
"""
from seven23 import settings
from django.shortcuts import render
from django.contrib.auth.models import User

from seven23.models.currency.models import Currency

def home(request):
    """Status page for a self-hosted instance.

    The first operator is created with ``manage.py createsuperuser``. This
    view never creates a user, including when the database is empty.
    """

    # We define current states
    is_database_ready = True
    is_fixtures_loaded = None
    is_superuser_created = None

    # We check is user objects exist,otherwise raise Exception Value: no such table: auth_user
    try:
        User.objects.all().exists()
    except:
        is_database_ready = False

    # If currencies exits, we assume that fixtures are loaded
    if is_database_ready:
        is_fixtures_loaded = Currency.objects.count() != 0

    # If there is no user, it means that no superuser has been created
    if is_database_ready and is_fixtures_loaded:
        is_superuser_created = User.objects.count() != 0

    return render(request, 'self-hosted.html', {
        'settings': settings,
        'user': request.user,
        'is_database_ready': is_database_ready,
        'is_fixtures_loaded': is_fixtures_loaded,
        'is_superuser_created': is_superuser_created,
    })

def robots(request):
    return render(request, 'robots/robots-self-hosted.txt', content_type="text/plain")