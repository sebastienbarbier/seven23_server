"""Run in its own process: send one failing request and print the Sentry event.

``sentry_sdk.init`` patches Django for the whole process, so this stays out of the
test runner. The caller passes the data collection and the secrets as JSON.
"""
import json
import sys

import sentry_sdk
from sentry_sdk.integrations.django import DjangoIntegration

config = json.loads(sys.argv[1])
events = []
sentry_sdk.init(
    dsn='https://key@sentry.invalid/1',
    integrations=[DjangoIntegration()],
    data_collection=config['data_collection'],
    before_send=lambda event, hint: events.append(event),
)

import django  # noqa: E402  pylint: disable=wrong-import-position
from django.conf import settings  # noqa: E402  pylint: disable=wrong-import-position

settings.configure(
    ALLOWED_HOSTS=['*'], ROOT_URLCONF=__name__, SECRET_KEY='test', INSTALLED_APPS=[],
)
django.setup()

from django.test import Client  # noqa: E402  pylint: disable=wrong-import-position
from django.urls import path  # noqa: E402  pylint: disable=wrong-import-position


def view(request):
    ledger = request.body  # noqa: F841  pylint: disable=unused-variable
    raise RuntimeError('boom')


urlpatterns = [path('fail/', view)]

if __name__ == '__main__':
    secrets = config['secrets']
    client = Client(raise_request_exception=False, REMOTE_ADDR=secrets['ip'])
    client.cookies['choice'] = secrets['cookie']
    client.post(
        '/fail/?q=' + secrets['query'], json.dumps({'blob': secrets['body']}),
        content_type='application/json', headers={'x-person': secrets['header']},
    )
    print(json.dumps([event for event in events if 'exception' in event], default=str))
