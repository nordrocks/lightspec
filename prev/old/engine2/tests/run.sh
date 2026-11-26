#!/bin/sh
# Тесты engine2: round-trip парсер/сериализатор и склейка delta на main.
# Запуск: sh skills/engine2/tests/run.sh   (из корня репозитория)

set -u
cd "$(dirname "$0")/../../.." || exit 1

status=0

for t in roundtrip registry_test merge rules_test write_test commands_test history_test; do
    python3 "skills/engine2/tests/$t.py" || status=1
done

exit $status
