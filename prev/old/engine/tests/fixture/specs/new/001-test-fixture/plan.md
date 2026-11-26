# 001-test-fixture: plan

## Техническое решение

- локальная оптимизация запроса входа

## Tasks

### [ ] Task 001: Оптимизация логина
Implements: req:AUTH-001, contract:public-api.login
Review: тесты сценариев req:AUTH-001

- Действие: оптимизация
  - Что: вход отвечает быстрее

### [ ] Task 002: Операция MFA
Implements: contract:public-api.mfa
Review: контрактные тесты contract:public-api.mfa

- Действие: новая операция
  - Что: вход с двухфакторной проверкой
