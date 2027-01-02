# Пакет oko-ec для OKO

Утилита для трёх устройств на шине I2C3-M1 (`/dev/i2c-3`, 100 кГц,
`GPIO1_D2`/`GPIO1_D3`):

| Устройство | 7-бит адрес | Назначение |
|---|---|---|
| SHT21 | `0x40` | температура/влажность |
| INA3221 (или INA226) | `0x41` (`A0` = VS) | напряжение/ток/мощность шунта |
| STM32 ACPI-EC | `0x42` | протокол v2, OTA-прошивка |

Каналы INA3221 на стенде: **CH1 — DRV8833 + двигатели focus/zoom, CH2 — STM32
ACPI-EC, CH3 — RV1106 + STM8**. Канал выбирается `--ina-channel 1..3`
(утилита по умолчанию 1). Демон `oko-ec daemon`, а значит и OSD-строка
`INA3221`, по умолчанию читает **CH3** (RV1106 + STM8): канал задаёт
`INA_CHANNEL` в `S21oko-ec` (по умолчанию 3) или `OKO_EC_INA_CHANNEL`. Замер
2026-11-22 при простое (шина на всех каналах
≈ 4.6–4.7 В): CH1 ≈ 11 мА / 51 мВт, CH2 ≈ 2 мА / 9 мВт, CH3 ≈ 380 мА /
1.8 Вт (RV1106 с камерой и стримером). Абсолютный ток зависит от номинала
шунта (`--shunt-mohm`, по умолчанию 100 мОм).

Один бинарь `/oem/usr/bin/oko-ec`: подкоманды чтения, OTA-прошивка STM32 и
режим демона `oko-ec daemon`, который пишет `/tmp/oko-ec.json` и
`/tmp/oko-ec.osd`. `oko-osd` использует свежий `.osd` (≤ 30 с) и выводит
реальные строки `SHT21` (температура + влажность), `STM32` (напряжение, ток,
температура, SOC, ячейки) и `INA3221`/`INA226` (напряжение, ток, мощность);
без данных остаётся прежняя симуляция `T`/`BAT`.

Датчики читаются напрямую через `i2c-dev`: `CONFIG_HWMON` в ядре выключен,
поэтому драйверов `ina2xx`/`sht21` нет. Правки ядра и DTS под датчики не нужны —
только включённый узел `&i2c3` (`clock-frequency = <100000>`,
`pinctrl-0 = <&i2c3m1_xfer>`).

## Источник и пин

| Поле | Значение |
|---|---|
| Upstream | `https://github.com/spectrespc/stm32_acpi-ec` |
| Пин вендоренных файлов (`source/`) | `41728ddaf6936d49a5fb65676ca5203dd631b4f6` |
| Upstream `main` (сверка 2027-01-01) | `e780691fca2c1310714d777a66bfe396528b031c` |
| Дата вендоринга | `2026-11-04` |
| Лицензия | MIT (`project/app/stm32_acpi-ec/LICENSE`); на момент вендоринга файла `LICENSE` в upstream не было |
| Каталог исходников | `source/` |

Вендорены только файлы хостового инструмента
`tools/bootloader_tool/{main.c,crc_host.c,crc_host.h,i2c_transport.c,i2c_transport.h}`
(пин `41728dd` относился именно к этим файлам и протоколу v2 в
`docs/protocol.md`). Полный репозиторий STM32 лежит в
`project/app/stm32_acpi-ec/` как git subtree и уже содержит более новый
upstream `main` (`e780691`: порт STM32C0 и протокол v3 с
`GET_POWER`/`SET_POWER`); повторно копировать upstream в `source/` не нужно.
Upstream заново не тянется, пока локальные правки хостового инструмента
(раздел «Правила обновления») не сверены с `e780691`.

## Состав пакета

- `Makefile` — кросс-сборка через `$(RK_APP_CROSS)-gcc`, стейджинг
  `out/usr/bin/oko-ec` в `RK_APP_OUTPUT` (попадает в `/oem/usr/bin`).
- `source/main.c` — вендоренный CLI: `info`/`status`/`flash`/`enter-update`/
  `reset`, цель `motor` (включая `motor stlink`); локально добавлены команды
  `battery`/`cells`/`temp`/`ina226`/`sht21`/`sensors`/`scan`/`daemon` и
  глобальные опции (`--dev`, адреса, `--ina-channel`, `--shunt-mohm`,
  `--delay-us`, `--retries`, `--json`, `--quiet`).
- `source/crc_host.c/.h`, `source/i2c_transport.c/.h` — вендоренные; в транспорт
  добавлены `i2c_transport_write_read_timed()` (явные задержка и число попыток),
  `i2c_transport_probe()` (scan) и `i2c_transport_set_verbose()` (демон и scan не
  печатают ошибки каждого опроса). Старая `i2c_transport_write_read()` оставлена
  обёрткой 100 мс × 5 для совместимости.
- `source/ec_proto.c/.h` — новый слой кадров протокола v2: проверка `STATUS` и
  строгих длин ответов (`battery` — 15, `cells` — 7, `temp` — 3).
- `source/sensors_math.c/.h` — чистые целочисленные преобразования
  INA226/INA3221/SHT21 и CRC8 (полином `0x31`), без I/O и без `float`.
- `source/sensors.c/.h` — чтение INA226/INA3221 (big-endian, без записи
  конфигурации/калибровки; чип определяется по `Die ID`: `0x2260` — INA226,
  `0x3220` — INA3221; для INA3221 каналы 1–3 выбираются `--ina-channel`) и
  SHT21 (no-hold `0xE3`/`0xE5`, пауза 90/40 мс, CRC8, 2 повтора при ошибке CRC).
- `source/daemon.c/.h` — цикл (по умолчанию 2 с), атомарная запись
  `/tmp/oko-ec.json` и `/tmp/oko-ec.osd` через `.tmp` + `rename`, PID-файл;
  в JSON добавлены `info_ok`/`device_type`/`proto`/`version`/`img_size`/`flags`
  (версия STM32 доступна и в загрузчике), а цикл берёт `flock`
  `/run/oko-ec.lock`, чтобы `oko-ec flash` не пересекался с опросом
  `/tmp/oko-ec.pid`, лог только при смене состояния устройства.
- `tests/sensors_math_test.c` — хостовый тест, в сборку пакета не входит.

`oko-ec flash` и демон сериализуются через `flock` `/run/oko-ec.lock`: демон
пропускает цикл, пока флешер держит блокировку, а `oko-flash --target stm32`
вызывает `oko-ec flash` только после остановки `S21oko-ec`. При обновлении
через WebUI `divinus` (`flash.c`) делает то же самое: останавливает демон,
приостанавливает опрос STM8, запускает `oko-flash` и восстанавливает демон
после завершения. `oko-flash --target stm8` вместо `oko-ec` вызывает
`oko-motor flash` (I2C-загрузчик STM8), поэтому `oko-ec` протокол STM32 не
меняется.

## Протокол и адреса

- `0x42`: кадры `[LEN_LO][LEN_HI][CMD][PAYLOAD]` → `[LEN_LO][LEN_HI][STATUS]
  [PAYLOAD]`. Протокол описан для 100 кГц; это текущая скорость шины в
  `rv1106g-luckfox-pico-pro-max-sc230ai.dts`.
- `0x41`: INA3221 или INA226, определяется по `Die ID` (`0xFF`):
  - INA3221 (`0x3220`): shunt/bus канала N — регистры `0x01/0x02`, `0x03/0x04`,
    `0x05/0x06`; 13-битные знаковые значения в `D15:D3`, LSB 40 мкВ и 8 мВ;
    канал задаётся `--ina-channel 1..3` (утилита по умолчанию 1, демон и OSD —
    3 через `INA_CHANNEL` в `S21oko-ec`, env `OKO_EC_INA_CHANNEL`); назначение
    каналов на стенде — CH1 DRV8833 + двигатели, CH2 STM32, CH3 RV1106 +
    STM8;
  - INA226 (`0x2260`): shunt `0x01`, bus `0x02`, LSB 2.5 мкВ и 1.25 мВ, канал
    только 1.
  Калибровочный регистр не используется: ток считается по shunt-напряжению и
  сопротивлению шунта (по умолчанию 100 мОм, `--shunt-mohm` /
  `OKO_EC_SHUNT_MOHM`). В конфигурацию чипа утилита не пишет.
- `0x40`: SHT21, no-hold измерения; единственные записи на шине — команды
  измерения SHT21 и кадры STM32. В INA и пользовательский регистр SHT21
  утилита не пишет.
- Без внешних pull-up (типично 2.2–4.7 кОм к 3.3 В) шина не поднимется:
  в DTS `pcfg_pull_none_smt`.

## Порядок прошивки STM32

`oko-ec flash <file.bin> <version>` сам проводит устройство по всем ролям:

1. `GET_INFO` (0x01): если `device_type=1` — загрузчик уже активен; если
   `device_type=2` — отправить `ENTER_UPDATE` (0x0E) и ждать до 5 с, пока
   `GET_INFO` не вернёт `device_type=1`.
2. `BEGIN_UPDATE` (0x02) → `WRITE_DATA` (0x03) → `VERIFY_UPDATE` (0x04) →
   `COMMIT` (0x05).
3. `RESET` (0x08) и ожидание приложения до 3 с (`device_type=2`). Если
   приложение не подтвердило запуск, образ уже записан: печатается
   предупреждение, надо повторить `oko-ec reset` или передёрнуть питание.
   При ошибке записи `oko-ec flash` сам отправляет `RESET` и пытается
   вернуть предыдущее приложение (если образ не был затёрт).

До этого исправления `BEGIN_UPDATE` уходил в работающее приложение (оно
принимает только `ENTER_UPDATE`) и получал `ERR_CMD`, а после `COMMIT`
загрузчик оставался активным.

Проверка перехода без записи (безопасно, образ не меняется):

```sh
oko-ec info            # device_type: 2 (application)
oko-ec enter-update    # 0x0E, пауза 3 с
oko-ec info            # device_type: 1 (bootloader)
oko-ec reset
oko-ec info            # снова device_type: 2
```

## Правила обновления

1. Клонировать upstream, перейти на новый коммит и скопировать пять файлов
   `tools/bootloader_tool/` в `source/` (без `CMakeLists.txt`).
2. Записать в таблицу выше новый **полный** хеш (`git rev-parse HEAD`) и дату.
3. **Повторно применить локальные изменения**:
   - `i2c_transport.c/.h` — timed/probe/verbose, обёртка старой функции;
   - `main.c` — новые команды, опции, целочисленный вывод размеров/прогресса
     OTA, совместимость `ec <i2c-dev> <cmd>` и `motor`; локально добавлены
     `ensure_bootloader()`/`wait_for_role()` (0x0E перед записью, `RESET`
     0x08 после `COMMIT`) — перенести их при обновлении upstream;
   - `ec_proto.*`, `sensors_math.*`, `sensors.*`, `daemon.*` — локальные файлы,
     upstream их не содержит; при смене протокола сверить длины и поля с
     `docs/protocol.md` upstream.
4. Собрать `./build.sh app` и проверить `output/out/app_out/usr/bin/oko-ec`
   (`file` → ARM EABI, hard-float), а также `output/out/oem/usr/bin/oko-ec`.
5. Прогнать хостовый тест:
   ```sh
   gcc -std=c99 -Wall -Wextra -Iproject/app/oko-ec/source \
       project/app/oko-ec/source/sensors_math.c \
       project/app/oko-ec/tests/sensors_math_test.c -o /tmp/oko-ec-test
   /tmp/oko-ec-test
   ```
6. На стенде: `oko-ec scan`, `info`, `battery`, `sensors`; проверить
   `/tmp/oko-ec.json` и `/tmp/oko-ec.osd`, затем OSD.