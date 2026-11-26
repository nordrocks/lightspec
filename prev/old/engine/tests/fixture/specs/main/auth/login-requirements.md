# login: requirements
Source: feature:000-base

Бизнес-правила входа.

## AUTH-001: Вход по паролю
Source: feature:000-base

### Scenario: Успешный вход
Contracts: contract:public-api.login, contract:public-api.ghost

- **Дано** аккаунт active
- **Когда** клиент вызывает вход
- **Тогда** сессия открыта
