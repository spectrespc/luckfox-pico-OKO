---
description: Сверить локальные пины и пересечения с внешними репозиториями OpenIPC/Luckfox
agent: code
---

## Снимок локальных пинов

- `OpenIPC/divinus` (`DIVINUS_REV`): !`grep -n '^DIVINUS_REV' project/app/divinus/Makefile`
- `OpenIPC/divinus` (таблица «Источник и пин»): !`sed -n '/## Источник и пин/,/## Состав пакета/p' project/app/divinus/README.md | head -16`
- `LuckfoxTECH/luckfox-pico` (запись синхронизации): !`grep -n '9765a709' CHANGELOG.md | head -3`
- Ядро RV1106: !`grep -nE '^(VERSION|PATCHLEVEL|SUBLEVEL|EXTRAVERSION)' sysdrv/source/kernel/Makefile`
- Активная плата: !`readlink -f .BoardConfig.mk`

## Чек-лист по репозиториям

| Репозиторий | Ветка | Сверить | Что искать |
|---|---|---|---|
| [`OpenIPC/divinus`](https://github.com/OpenIPC/divinus) | `master` | локальный `DIVINUS_REV` и коммиты после него | ONVIF/RTSP/HTTP/OSD/запись/сеть/безопасность; сверить пересечение с OKO-патчами `project/app/divinus` |
| [`OpenIPC/linux`](https://github.com/OpenIPC/linux) | `rockchip-rv1106` | базу и HEAD ветки на дату проверки | MTD/SPI-NAND/SFC, DTS, PM/suspend, драйверы RV1106; отсечь OpenIPC-специфику |
| [`OpenIPC/majestic-webui`](https://github.com/OpenIPC/majestic-webui) | `master` | HEAD на дату проверки | UX/инженерные идеи WebUI: сессии, fallback превью, guard'ы памяти, обработка ошибок API |
| [`LuckfoxTECH/luckfox-pico`](https://github.com/LuckfoxTECH/luckfox-pico) | `main` | последнюю запись синхронизации в `CHANGELOG.md` | платы, сенсоры, BoardConfig, U-Boot/ядро, пакеты; не трогать вендорские `README*`/`UPDATE_LOG*` |

## Порядок выполнения

1. Получи актуальные HEAD и списки новых коммитов/PR:
   `git ls-remote <repo> <branch>`, `gh pr list`/`gh issue list` (при отсутствии
   `gh` — atom-лента или GitHub API через `curl`).
2. Для нужного коммита клонируй репозиторий в `/tmp` (не в рабочее дерево) либо
   открой diff по SHA: `git show <sha>` / `git diff <base>..<head> -- <path>`.
3. Сопоставь с локальным деревом: `grep`/`git diff`, проверь, нет ли уже своего
   фикса, не конфликтует ли патч с OKO-маркерами и спецификой Pro Max/SC230AI.
4. Переноси точечно, со ссылкой на upstream SHA, без wholesale-обновления и без
   изменения `DIVINUS_REV` на весь upstream HEAD, если это не отдельная задача.
5. Зафиксируй результат: для каждого кандидата — SHA, статус
   (перенесено/не применимо/отложено), проверка. Изменение поведения/сборки/
   конфигурации — запись в `CHANGELOG.md` → `[Не выпущено]`; длинные выводы —
   тема в `research/` по правилам `research/README.md`.

## Границы

- Репозитории — справочник, не источник истины для локального кода; не копировать
  вслепую OpenIPC-специфику (платы, сенсоры, split NOR, DTS-оверлеи).
- Проверять лицензию (MIT/совместимость) и обязательно собирать нашим деревом
  (кросс-сборка, host-тесты, доступные стендовые пробы).
- Вендорские `README.md`, `README_CN.md`, `UPDATE_LOG.md`, `UPDATE_LOG_CN.md` не
  редактировать даже по мотивам upstream.
