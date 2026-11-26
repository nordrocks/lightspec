#!/bin/sh
# Страховка рефакторинга: вывод команд на фикстуре сравнивается с golden.
# Запуск: sh skills/engine/tests/run.sh   (из корня репозитория)

set -u
cd "$(dirname "$0")/../../.."

T=skills/engine/tests
status=0

for cmd in check-spec check-plan; do
    python3 skills/engine "$cmd" 001-test-fixture --specs "$T/fixture/specs" --all > "/tmp/engine-$cmd.txt" 2>/dev/null

    if diff -u "$T/golden/$cmd.txt" "/tmp/engine-$cmd.txt"; then
        echo "$cmd: OK"
    else
        echo "$cmd: РАСХОЖДЕНИЕ с golden"
        status=1
    fi
done

python3 skills/engine examples > /dev/null 2>&1 || { echo "examples: РАСХОЖДЕНИЕ"; status=1; }

[ $status -eq 0 ] && echo "tests: OK"
exit $status
