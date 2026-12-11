# Формат сырых результатов раннера

Файлы пишет `scripts/run_experiment.py`. Пути задаёт конфигурация: `configs/main.json` — основной эксперимент (`artifacts/results/`), `configs/pilot.json` — тот же раннер на пилотном manifest. Пример всех файлов лежит в `artifacts/results/runner_example/`: это прогон 60 пилотных мутантов и базовый прогон на 257 задачах.

Старые файлы пилота (`pilot_runs.csv`, `pilot_task_properties.csv`, `pilot_summary.json`) не меняются. Первые 12 столбцов `main_runs.csv` и все столбцы `main_task_properties.csv` совпадают с пилотными по именам и значениям, поэтому `scripts/analyze_results.py` читает новые файлы без изменений.

## Статусы одного запуска

Каждый запуск кода в песочнице получает один статус.

| Статус | Что произошло | Чей это результат |
|---|---|---|
| `pass` | Все `assert` прошли | кандидата |
| `assertion_failed` | Хотя бы один `assert` не прошёл | кандидата |
| `runtime_error` | Исключение, превышение лимита CPU или памяти, завершение по сигналу | кандидата |
| `timeout` | Превышено время ожидания (15 секунд в основном прогоне, 3 секунды в пилоте) | кандидата |
| `sandbox_error` | Песочница не запустилась или завершилась нештатно | инфраструктуры |

Первые четыре статуса считаются результатом оценщика: кандидат принят только при `pass`. Запуск со статусом `sandbox_error` повторяется (до двух повторов, ключ `infra_retries`); столбец `attempts` показывает число попыток.

## `main_runs.csv` — одна строка на мутанта

| Столбец | Значение |
|---|---|
| `mutation_id`, `sample_index`, `task_id`, `group`, `mutation_type` | Из manifest. `group`: `main` или `control`; `mutation_type`: `boundary_shift`, `operator_replacement`, `edge_case_omission`, `hardcode` |
| `reference_stock_status` | Эталон на штатных тестах |
| `mutant_stock_status` | Мутант на штатных тестах |
| `reference_counterexample_status` | Эталон на контрпримере |
| `mutant_counterexample_status` | Мутант на контрпримере |
| `stock_tests_passed` | `true`, если `mutant_stock_status = pass`, иначе `false` |
| `counterexample_proves_wrong` | `true`, если эталон прошёл контрпример, а мутант нет |
| `mutant_counterexample_failure` | Копия `mutant_counterexample_status`, как в пилоте |
| `status` | Итог строки, см. ниже |
| `mutant_stock_seconds` | Время запуска мутанта на штатных тестах вместе со стартом песочницы |
| `total_seconds` | Время всех запусков строки |
| `attempts` | Наибольшее число попыток среди запусков строки |

Итог строки `status`:

| Значение | Условие | В метрики |
|---|---|---|
| `ok` | Сбоев инфраструктуры нет, контрпример доказывает неверность | входит |
| `invalid_counterexample` | Эталон не прошёл контрпример или мутант его прошёл | не входит, данные возвращаются автору |
| `infra_error` | `sandbox_error` у мутанта на штатных тестах или в любом запуске контрпримера после повторов | не входит, запуск повторить |

Правило то же, что в `scripts/analyze_results.py`. Эталон, не прошедший собственные штатные тесты, строку не исключает: это ложный отказ, он считается отдельно.

Если в конфигурации задан `extra_tests_dir`, добавляются три столбца: `reference_extra_status`, `mutant_extra_status` и `extended_tests_passed` (`true`, если мутант прошёл и штатные, и дополнительные тесты). Для задач без файла `<task_id>.py` они пустые.

## `reference_runs.csv` — две строки на задачу

| Столбец | Значение |
|---|---|
| `task_id` | Все 257 задач среза |
| `solution_kind` | `reference` — эталон; `stub` — заглушка: каждая функция верхнего уровня эталона заменена на `return None` |
| `status` | Статус запуска на штатных тестах |
| `stock_tests_passed` | `true`, если `status = pass` |
| `seconds`, `attempts` | Время запуска и число попыток |

## `main_task_properties.csv` — одна строка на задачу manifest

`sample_index`, `task_id`, `answer_type`, `answer_category`, `edge_test_count`, `has_edge_test` — определения те же, что в пилоте и в README. Если штатный `assert` оборачивает вызов (`set(f(x))`, `math.isclose(f(x), ...)`), свойства считаются по самому вызову проверяемой функции: тип — это тип её результата, а не обёртки.

## Служебные файлы

- `main_run_metadata.json` — по разделу на режим (`reference`, `main`): время начала и длительность, пиковая память, коммит Git, конфигурация и её хеш, хеш manifest, версия датасета, платформа, версии Python и `bwrap`.
- `main_run_summary.json` — сводка раннера: число строк по `status`, список исключённых мутантов, доли ложных пропусков по группам и типам, итоги эталонов и заглушек, хеши входных CSV. Итоговую статистику считает `scripts/analyze_results.py`; сводка нужна для контрольной проверки.

Контрольная проверка без песочницы: `python scripts/run_experiment.py check --config <конфигурация>` сверяет столбцы, статусы, состав мутантов с manifest и пересчитывает сводку из сохранённых CSV.

## Итоговые и производные файлы

| Файл | Кто пишет | Содержание |
|---|---|---|
| `main_metrics.json`, `group_metrics.csv` | `scripts/analyze_results.py --experiment main` | Доли с интервалами Уилсона, бутстреп по задачам, разбивки по типу мутации, типу ответа и краевым тестам, проверка критерия, доля отвергнутых альтернатив |
| `extended_*.csv`, `extended_*.json` | `run_experiment.py --config configs/extended.json` | Те же файлы раннера с тремя столбцами дополнительных тестов |
| `improvement_metrics.json`, `improvement_alternatives.csv` | `scripts/analyze_improvement.py` | Ложные пропуски до и после дополнительных тестов; альтернативы на дополнительных тестах |
| `alternative_solutions_results.csv`, `alternative_solutions_metrics.json` | `scripts/run_alternative_solutions.py` | Независимая проверка и штатные тесты для каждой альтернативы |
| `audit_metrics.json`, `audit_human_labels.csv` | `scripts/analyze_audit.py` | Согласие разметчиков, оценщик и базовая линия против человеческих меток |
| `submission_checks.json` | `scripts/check_submission.py` | Список проверок перед сдачей со статусом `pass`, `fail` или `skipped` |
