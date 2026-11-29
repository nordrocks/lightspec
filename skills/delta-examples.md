# Примеры входов delta

Примеры содержимого ниже предполагают подключённый стандартный проектный набор.
В другом проекте тип, свойства и разделы выбираются через `schema <тип> --text`;
служебные операции delta остаются теми же.

Новый документ:

```sh
cat > /tmp/auth-api.md <<'EOF'
# API авторизации {type=contract}

Интерфейс открытия сессии.

## login
Type: operation

Открывает сессию после проверки учётных данных.
EOF
lightspec delta --feature login-mfa --path _contracts/auth-api.md --input /tmp/auth-api.md
```

Изменение существующего объекта:

```sh
lightspec get 0000000000000003 --feature login-mfa --text > /tmp/login.md
# В полученном файле изменяется поведение; ID сохраняется.
lightspec delta --feature login-mfa --input /tmp/login.md
```

Для изменения только тела используется обычный текст:

```sh
lightspec delta --feature login-mfa --body 0000000000000003 --input /tmp/login-description.md
```

Добавление части в существующий документ — Markdown без нового ID, с адресуемым родителем:

```markdown
## logout
Parent: [API авторизации](ref:0000000000000002)
Type: operation

Завершает сессию.
```

Этот файл передаётся в `lightspec delta --feature login-mfa --input /tmp/logout.md`.

Удаление объекта — короткая запись без тела:

```markdown
## login {id="0000000000000003"}
Change: REMOVED
```

Она передаётся той же командой `delta`.

Отмена чернового изменения:

```sh
cat > /tmp/drop-login.md <<'EOF'
## login {id="0000000000000003"}
Change: DROP
EOF
lightspec delta --feature login-mfa --input /tmp/drop-login.md
```

`DROP` снимает запись только из `delta`; версия объекта в `main` не меняется. Для чернового `ADDED` отменяется создание нового объекта. ID берётся из существующей записи фичи.

Для переноса документа используется `Change: MOVE` и `--path <новый-путь>`, для переноса части — `Change: MOVE` и новый `Parent`. ID сохраняется.

