# public-api: contract
Source: feature:000-base

Мобильное приложение. HTTPS, JSON.

## public-api.login
Source: feature:000-base
Type: operation
Output: contract:public-api.session

Вход по логину и паролю.

## public-api.session
Source: feature:000-base
Type: model

Открытая сессия пользователя.

### Fields

| Поле | Тип | Формат | Обязательно | Описание |
|---|---|---|---|---|
| token | string | JWT | да | для вызовов от имени пользователя |

## public-api.refresh
Source: feature:000-base
Type: operation

Продление сессии без повторного ввода пароля.
