## AUTH-001: Вход по паролю
Change: MODIFIED
Source: feature:000-base
Reason: None

### Scenario: Успешный вход
Contracts: contract:public-api.login, contract:public-api.ghost

- **Дано** аккаунт active
- **Когда** клиент вызывает contract:public-api.login
- **Тогда** сессия открыта
