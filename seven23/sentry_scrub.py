"""Strip credentials and request bodies from Sentry events."""

_FILTERED = '[Filtered]'
_HEADER_NAMES = frozenset({
    'authorization',
    'cookie',
    'set-cookie',
    'x-csrftoken',
    'x-api-key',
})


def sentry_before_send(event, hint):  # pylint: disable=unused-argument
    """Remove tokens, cookies, and bodies before an event is sent.

    ``send_default_pii`` stays off. This hook still runs so a future change
    to that flag cannot attach an ``Authorization`` header or a ledger body.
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
