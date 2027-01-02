# STM8 firmware sources

## Русский

Каталог `project/app/stm8-motor/` — полный репозиторий прошивки STM8
(моторы фокуса/зума, I2C-загрузчик, `oko-motor`, тесты и документация),
импортированный как **git subtree**:

| Поле | Значение |
|---|---|
| Upstream | `https://github.com/spectrespc/stm8s103_i2c_motor` |
| Ветка | `main` |
| Импортированный коммит | `ef106e6513afaf15db71c2cbc57628a9dfb932c3` |
| Дата импорта | `2026-11-06` |
| Upstream `main` (сверка 2027-01-01) | `2de0ef7a2cd322a9363449fc43c2ade9ce479e71` (2.1.1) |
| Локальное состояние | 2.2.0 (`BOARD=oko`) / 2.3.2 (`BOARD=test`), загрузчик 1.1.0 — новее upstream |
| Способ | `git subtree`, история upstream сохранена |

Перед импортом локальные изменения (загрузчик, `0x08 GET_STATE`,
`oko-motor check/boot-reset`, тесты, документация и dual-mode `Makefile`)
отправлены в upstream коммитом `ef106e6`. Локальное дерево новее и
импортированного пина, и upstream `main`: коммиты 2.2.0/2.3.2 и загрузчика
1.1.0 ещё не отправлены в upstream. Направление синхронизации — push через
`tools/stm8_push.sh`; `tools/stm8_pull.sh` вслепую не запускать, потому что
история upstream пересекается с переносом OKO-изменений (`aead2e0` — тот же
коммит, что и `640ee296b` основного дерева OKO).

### Сборка

Standalone (корень `project/app/stm8-motor`):

```sh
make            # build/app-2.0.1.ihx, build/factory-2.0.1.ihx, build/app-2.0.1.bin
make flash      # ST-Link + factory-2.0.1.ihx
make -C util    # util/motorctl
make -C tests test
```

`Makefile` dual-mode: при наличии `../Makefile.param` (SDK OKO) он собирает
только `oko-motor`; иначе включает `Makefile.stm8` и собирает прошивку.

В OKO SDK:

```sh
./build.sh app   # собирает /oem/usr/bin/oko-motor
docker run --rm -v "$PWD:/work" -w /work/project/app/stm8-motor \
    oko-stm8-sdcc make -f Makefile.stm8 all
```

Версия берётся из `src/core/main.h` и попадает в имена файлов; безымянные
`build/app.ihx`/`build/factory.ihx`/`build/app.bin` остаются копиями для
ST-Link-скриптов. Первая запись — `build/factory-2.0.1.ihx` по ST-Link/SWIM;
обновление — `oko-motor flash build/app-2.0.1.ihx` или `/api/flash` в WebUI
(загружать имя с версией). EEPROM-позиции моторов при обновлении flash не
стираются.

### Отправка изменений в STM8-репозиторий

```sh
tools/stm8_push.sh "boot: краткое описание изменения"
```

Скрипт коммитит только `project/app/stm8-motor` и выполняет
`git subtree push --prefix=project/app/stm8-motor stm8 main`. Remote `stm8`
настроен на fetch по HTTPS и push по SSH; если его нет, скрипт создаст его.

Обновление из upstream:

```sh
tools/stm8_pull.sh
```

`git subtree pull` создаёт merge-коммит; локальные правки нужно заранее
закоммитить или спрятать. После pull обновите строку «Импортированный
коммит» выше и запись в `CHANGELOG.md`.

## English

`project/app/stm8-motor/` is the complete STM8 firmware repository (focus/zoom
motors, I2C bootloader, `oko-motor`, tests and documentation), imported as a
**git subtree**:

| Field | Value |
|---|---|
| Upstream | `https://github.com/spectrespc/stm8s103_i2c_motor` |
| Branch | `main` |
| Imported commit | `ef106e6513afaf15db71c2cbc57628a9dfb932c3` |
| Import date | `2026-11-06` |
| Upstream `main` (checked 2027-01-01) | `2de0ef7a2cd322a9363449fc43c2ade9ce479e71` (2.1.1) |
| Local state | 2.2.0 (`BOARD=oko`) / 2.3.2 (`BOARD=test`), bootloader 1.1.0 — newer than upstream |
| Method | `git subtree`; upstream history is preserved |

Before the import, the local changes (bootloader, `0x08 GET_STATE`,
`oko-motor check/boot-reset`, tests, documentation and the dual-mode
`Makefile`) were pushed upstream as commit `ef106e6`. The local tree is newer
than both the imported pin and upstream `main`: the 2.2.0/2.3.2 and bootloader
1.1.0 commits have not been pushed upstream yet. Synchronization direction is
push via `tools/stm8_push.sh`; do not run `tools/stm8_pull.sh` blindly because
upstream history overlaps with the OKO changes transfer (`aead2e0` is the same
commit as `640ee296b` in the main OKO tree).

### Build

Standalone (repository root `project/app/stm8-motor`):

```sh
make            # build/app-2.0.1.ihx, build/factory-2.0.1.ihx, build/app-2.0.1.bin
make flash      # ST-Link + factory-2.0.1.ihx
make -C util    # util/motorctl
make -C tests test
```

`Makefile` is dual-mode: when `../Makefile.param` exists (OKO SDK) it builds
only `oko-motor`; otherwise it includes `Makefile.stm8` and builds the
firmware.

In the OKO SDK:

```sh
./build.sh app   # builds /oem/usr/bin/oko-motor
docker run --rm -v "$PWD:/work" -w /work/project/app/stm8-motor \
    oko-stm8-sdcc make -f Makefile.stm8 all
```

The version comes from `src/core/main.h` and is part of the artifact
names; the unversioned `build/app.ihx`/`build/factory.ihx`/`build/app.bin`
remain as copies for ST-Link scripts. The first write is
`build/factory-2.0.1.ihx` over ST-Link/SWIM; updates use
`oko-motor flash build/app-2.0.1.ihx` or `/api/flash` in the WebUI (upload the
versioned name). Motor EEPROM positions survive a flash update.

### Sending changes to the STM8 repository

```sh
tools/stm8_push.sh "boot: short change description"
```

The script commits only `project/app/stm8-motor` and runs
`git subtree push --prefix=project/app/stm8-motor stm8 main`. The `stm8`
remote fetches over HTTPS and pushes over SSH; the script creates it when
missing.

Pull upstream changes:

```sh
tools/stm8_pull.sh
```

`git subtree pull` creates a merge commit; commit or stash local changes
first. After a pull, update the “Imported commit” row above and the
`CHANGELOG.md` entry.