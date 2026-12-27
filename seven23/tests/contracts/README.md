# API contract tests

Kept under ``seven23.tests`` (not under ``seven23.api``) so this package can be
removed without touching API implementation modules.

- `shapes.py`: shared JSON shape matcher
- `v2/`: frozen contracts for `API_VERSION = [2, 0, 0]`

v1 password-auth contracts were removed in 2.0.0 together with those routes.
Resource JSON (accounts, categories, changes, currencies, debits and credits)
is still checked here.

```shell
uv run python manage.py test seven23.tests.contracts --settings seven23.settings_tests --parallel auto
```
