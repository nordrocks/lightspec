# Архитектура тепловой установки {type=design, id="vy1h143xzw0mhz9x"}
Change: ADDED
Source: [Исходная тепловая установка](ref:fy2hfzkfg8j2kd46)

Синтетический исходный проект разделяет модель, расчёт, расписание, прикладной запуск и внешние адаптеры.

## Предметная модель {id="rc5qzrgg37m56en2"}
Change: ADDED
Parent: [Архитектура тепловой установки](ref:vy1h143xzw0mhz9x)
Source: [Исходная тепловая установка](ref:fy2hfzkfg8j2kd46)

Слой domain содержит Vessel, Thermostat, PlantState, проверки числовых параметров и правило гистерезиса. Он зависит только от стандартной библиотеки. Имена ёмкостей и фактическое состояние определяются независимо от JSON и файлов. initial создаёт новое состояние на каждый запуск.

## Расчёт {id="jpztv80ha3kp3sqw"}
Change: ADDED
Parent: [Архитектура тепловой установки](ref:vy1h143xzw0mhz9x)
Source: [Исходная тепловая установка](ref:fy2hfzkfg8j2kd46)

Слой calculation зависит только от domain. advance рассчитывает одну секунду по фактическим мощностям. Он возвращает новое состояние, не меняет вход и не опрашивает контроллер. Все ёмкости вычисляются независимо. Работа с конфигурацией и журналом ему не принадлежит.

## Расписание {id="wterz12bb0s729nr"}
Change: ADDED
Parent: [Архитектура тепловой установки](ref:vy1h143xzw0mhz9x)
Source: [Исходная тепловая установка](ref:fy2hfzkfg8j2kd46)

Слой scheduling зависит только от domain и себя. Event хранит команду, время и цель. event_queue сохраняет исходный порядок команд внутри одного времени. apply меняет рабочее состояние только в области heater/load и возвращает записи команд; управление и физика здесь не исполняются.

## Прикладной запуск {id="1318mv3zfxzakw5f"}
Change: ADDED
Parent: [Архитектура тепловой установки](ref:vy1h143xzw0mhz9x)
Source: [Исходная тепловая установка](ref:fy2hfzkfg8j2kd46)

Слой application зависит от domain, calculation, scheduling. Experiment проверяет ограничения всего эксперимента, включая ссылки и режим управления. run владеет рабочим состоянием и порядком шага, журналом и наблюдениями. Он не читает файлов и не использует адаптеры.

## Адаптеры и CLI {id="gq7z97hen3pkr6cs"}
Change: ADDED
Parent: [Архитектура тепловой установки](ref:vy1h143xzw0mhz9x)
Source: [Исходная тепловая установка](ref:fy2hfzkfg8j2kd46)

adapters зависит от application, scheduling, domain и себя. configuration.parse переводит внешний JSON в Experiment. results кодирует результат и заменяет файл после полной записи. CLI вызывает адаптеры и application, переводит ошибки в внешний контракт; бизнес-правила в CLI не дублируются.

## Границы зависимостей {id="sqpbjakat8ms22j7"}
Change: ADDED
Parent: [Архитектура тепловой установки](ref:vy1h143xzw0mhz9x)
Source: [Исходная тепловая установка](ref:fy2hfzkfg8j2kd46)

Импорты слоёв образуют направленный ациклический граф. Обратные зависимости от domain/calculation/scheduling/application к адаптерам и CLI запрещены и проверяются tests/test_architecture.py.

```mermaid
flowchart TD
    CLI --> Adapters
    CLI --> Application
    Adapters --> Application
    Application --> Calculation
    Application --> Scheduling
    Calculation --> Domain
    Scheduling --> Domain
    Application --> Domain
    Adapters --> Domain
    Adapters --> Scheduling
```
