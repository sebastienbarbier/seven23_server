from . import settings

def print_settings_report():
    print('################################')
    print('#####    Seven23_server     ####')
    print('################################')

    if settings.DEBUG:
        print('✅ 🔎 🐛 Debug is enabled')

    print(f'Version: {settings.VERSION}')
    print(f'Shellui issuer: {settings.SHELLUI_ISSUER}')

    if 'SECRET_KEY' in settings.errors:
        print('⚠️ Secret key generated. Please set the environment variable SECRET_KEY to avoid this message.')

    if settings.SHELLUI_COMPANY_ID is None:
        print('✅ Shellui company filter is off (single-tenant identity)')
    else:
        print(f'✅ Shellui company id: {settings.SHELLUI_COMPANY_ID}')

    if 'EMAIL_BACKEND' in settings.errors:
        print('❌ ✉️  Emails are displayed in console')

    if 'EMAIL_DISCARD' in settings.errors:
        print('⚠️ EMAIL_HOST is unset. Mail is discarded and is not written to logs.')
