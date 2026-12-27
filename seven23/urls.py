"""
    Main path.
"""
from django.urls import re_path, include
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import BasePermission

from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
    SpectacularYAMLAPIView,
)

from seven23.auth.authentication import ShelluiAuthentication

from . import views
from .logs import print_settings_report

admin.autodiscover()


class SchemaAccess(BasePermission):
    """Open API docs in DEBUG. Otherwise only a Django staff session may read them."""

    message = 'API documentation is restricted.'

    def has_permission(self, request, view):
        if settings.DEBUG:
            return True
        user = request.user
        return bool(user and user.is_authenticated and user.is_staff)


_SCHEMA_AUTH = [SessionAuthentication, ShelluiAuthentication]

# Print settings errors load for easier deployment
print_settings_report()

urlpatterns = [

    # Examples:
    # re_path(r'^$', 'seven23.views.home', name='home'),
    # re_path(r'^api-auth/', include('rest_framework.urls', namespace='rest_framework')),

    re_path(r'^$', views.home, name='home'),
    re_path(r'^admin/', admin.site.urls),
    re_path(r'^api/', include("seven23.api.urls")),
    re_path(r'^schema/$', SpectacularAPIView.as_view(
        authentication_classes=_SCHEMA_AUTH,
        permission_classes=[SchemaAccess],
    ), name='schema'),
    re_path(r'^swagger\.json$', SpectacularAPIView.as_view(
        authentication_classes=_SCHEMA_AUTH,
        permission_classes=[SchemaAccess],
    ), name='schema-json'),
    re_path(r'^swagger\.yaml$', SpectacularYAMLAPIView.as_view(
        authentication_classes=_SCHEMA_AUTH,
        permission_classes=[SchemaAccess],
    ), name='schema-yaml'),
    re_path(r'^swagger/$', SpectacularSwaggerView.as_view(
        url_name='schema',
        authentication_classes=_SCHEMA_AUTH,
        permission_classes=[SchemaAccess],
    ), name='schema-swagger-ui'),
    re_path(r'^redoc/$', SpectacularRedocView.as_view(
        url_name='schema',
        authentication_classes=_SCHEMA_AUTH,
        permission_classes=[SchemaAccess],
    ), name='schema-redoc'),
    re_path(r'^robots.txt$', views.robots, name='robots'),
] + static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
