# login: documentation
Source: feature:000-base

Как устроен вход.

## Сессии
Source: feature:000-base
Contracts: contract:public-api.session

### How it works

Сессия хранится в PostgreSQL. См. adr:postgres.

## Вход
Source: feature:000-base
Contracts: contract:public-api.login

### How it works

Ошибки входа пишутся в журнал. См. также doc:common/access.
