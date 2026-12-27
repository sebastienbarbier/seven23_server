"""Strip credentials and request bodies from Sentry events."""

_FILTERED = '[Filtered]'

# sentry-sdk 3 replaced ``send_default_pii`` with this option, and an omitted
# category is collected. Name every category that can hold user data.
SENTRY_DATA_COLLECTION = {
    'user_info': False,
    'cookies': {'mode': 'off'},
    'http_headers': {'request': {'mode': 'allowlist', 'terms': ['user-agent', 'content-type']}},
    'http_bodies': [],
    'url_query_params': {'mode': 'off'},
    'database_query_data': False,
    'queues': False,
    'stack_frame_variables': False,
}
_HEADER_NAMES = frozenset({
    'authorization',
    'cookie',
    'set-cookie',
    'x-csrftoken',
    'x-api-key',
})


def sentry_before_send(event, hint):  # pylint: disable=unused-argument
    """Remove tokens, cookies, and bodies before an event is sent.

    ``SENTRY_DATA_COLLECTION`` already leaves them out. This hook still runs so
    a future change there cannot attach an ``Authorization`` header or a ledger
    body.
    """
    if not isinstance(event, dict):
        return event
    request = event.get('request')
    if not isinstance(request, dict):
        return event
    headers = request.get('headers')
    if isinstance(headers, dict):
        for key in list(headers):
            if str(key).lower() in _HEADER_NAMES:
                headers[key] = _FILTERED
    if 'cookies' in request:
        request['cookies'] = _FILTERED
    if 'data' in request:
        request['data'] = _FILTERED
    event['request'] = request
    return event
