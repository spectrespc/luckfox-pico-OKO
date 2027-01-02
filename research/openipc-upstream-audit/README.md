# Аудит внешних репозиториев OpenIPC/Luckfox: что переносимо в OKO

## Вопрос

Что из свежих изменений `OpenIPC/divinus`, `OpenIPC/linux`
(`rockchip-rv1106`), `OpenIPC/majestic-webui` и `LuckfoxTECH/luckfox-pico`
полезно для OKO (Pro Max / SC230AI, divinus, ядро RV1106), что уже есть в
нашем форке, а что переносить нельзя? Какие процессные правила помогут не
терять такие изменения в следующих задачах?

## Что это

Аудит от 2026-12-31. Локальный `divinus` — форк `bca1932e` с OKO-патчами;
upstream `OpenIPC/divinus` `master` на дату аудита — `72ba36fc` (48 коммитов
после пина, 30 открытых PR). `OpenIPC/linux` — ветка `rockchip-rv1106`
(`8170cfab`, 16 коммитов от базы 5.10.160). `OpenIPC/majestic-webui` `master`
— `26c4ada` (MIT). `LuckfoxTECH/luckfox-pico` `main` — `9765a709`
(2026-12-24), уже синхронизирован записью в `CHANGELOG.md`, новых коммитов
относительно неё нет.

Портирование сделано точечными патчами со ссылками на upstream SHA, без
обновления `DIVINUS_REV` на `72ba36fc` и без wholesale-переноса форка.

Повторная проверка 2027-01-01: `OpenIPC/divinus` `master` по-прежнему
`72ba36fc`; найдены четыре не перенесённых на тот момент исправления
(`1bb2d6dd`, `98af42c6`, `bc74d623`, `72ba36fc`) — они портированы (см.
«Дополнено 2027-01-01» ниже). Утверждение прежней версии этого файла о том,
что `72ba36fc` уже есть в локальном коде, было неточным. `OpenIPC/linux`
`rockchip-rv1106` остался на `8170cfab`, `LuckfoxTECH/luckfox-pico` — на
`9765a709`, а `OpenIPC/majestic-webui` `master` ушёл на два коммита
(`60679dc5`, `3d4324f7`). Идея `60679dc5` (постоянные syslog-файлы в карточке
логов) перенесена 2027-01-02 в `log_file.c/.h`, `/api/log` и WebUI без CGI.

## Выводы для OKO

**Переносимо и уже перенесено (P0 — безопасность/корректность):**

- ONVIF `GetSnapshotUri`/`GetStreamUri` больше не отдают `user:pass` в URL
  (`ca5f9917`). `/onvif` отвечает до web-auth, поэтому пароль администратора
  утекал любому клиенту при выключенной ONVIF-аутентификации.
- OSD-раскрытие ограничено 80 байтами, `getifaddrs`/`/proc/stat` не дают
  цикл/падение, `unescape_uri` отбрасывает управляющие символы (`%0A` больше
  не пишет раздел в `divinus.yaml`) (`fdc3d687`).
- Cross-site guard для `/api` с query/телом и `/exit`: `Sec-Fetch-Site`,
  `Origin`/`Referer`; curl/NVR без этих заголовков не затронуты
  (`fdc3d687`, `006560c2`).
- Очистка `http_headers` перед разбором каждого HTTP-запроса (`8e3875ac`).
- RTSP: границы `track=`, отсутствие ответа в NULL `FILE` при обрыве без CRLF,
  полный пул соединений не завершает RTSP-поток, fd закрывается ровно один
  раз, deadline 1 с для медленного TCP-клиента (`8f38beed`, `006560c2`).
- ONVIF: `base64_decode` не добавляет лишний байт, `sha1_update` использует
  всю длину nonce (`771a0341`); namespace-prefix в action (`c71398a1`);
  разбор WS-Security UsernameToken (`52bd1934`); лимит буфера discovery
  (`2f5657fe`); запрос без action получает 400 (`1fb80099`);
  `GET_PARAMETER`/`SET_PARAMETER` отвечают 200 (`d0e0c287`).

**Переносимо и уже перенесено (P1 — функциональность):**

- MJPEG `qfactor` доходит до HAL через `minQual/maxQual` (`218c3d1c`), HTTP API
  принимает qfactor только 1–99 (`6ed34325`).
- H.265 SDP описан по RFC 7798 (`sprop-vps/sps/pps`) (`cd1e59c1`).
- MP4-фрагмент не отправляется/не пишется для пака только с parameter sets
  (`7f018a90`).
- Снимок адресов сети под mutex, обновление адресов в работе (DHCP после
  старта), повторный join WS-Discovery с fallback на свой интерфейс, mDNS не
  стартует без адреса (`f7a41c54`, `8b3f992e`, `4511067b`).
- RTCP sender reports с заданным интервалом на interleaved-треках
  (`b6357a0b`), guards коротких NAL и `memchr` в `nal_find_startcode`
  (`3c98c2cb`, `4ce22590`), чтение sysfs GPIO (`6d06dbe3`).

**Дополнено 2027-01-01 (follow-up аудита, перенесено):**

- Аудио: `audioOn = 1` до запуска потоков и откат при ошибке
  `pthread_create`/`join` (`1bb2d6dd`); подача MP3 в MP4-муксер только при
  активной записи или MP4-клиенте через `any_http_mp4()` (`98af42c6`);
  точная формула `avg_slots_per_frame` (`bc74d623`) и хостовый тест
  `tests/shine_slots_test.c`.
- `/api/time?ts=`: `strtoll`, обязательный конец строки, `ERANGE` и
  проверка `(time_t)result == result` (`72ba36fc`); локальный порог
  `1000000` сохранён. Прежняя запись «уже есть» была ошибкой: локальный
  код проверял только `remain == value || result < 1000000`.
- README `project/app/divinus` получил команды сборки/прогона новых тестов.

**majestic-webui: что взято/отклонено (итерация 2027-01-01, `master@3d4324f7`):**

| Идея | Файл/коммит `majestic-webui` | Место в OKO | Статус |
|---|---|---|---|
| Health-вердикт SD + проверка записи, ladder при форматировании | `www/cgi-bin/j/sdcard.cgi`, `www/a/storage-verdict.js`, `www/a/sdcard-health.js` (`3d4324f7`) | `source/src/sd_health.c/.h`, `server.c` (`/api/storage`, `/api/status`, `/api/record`), `oko-sdcard`, `res/index.html`, `tests/sd_health_test.c`, `bench/api_check.py`, `bench/ui_check.py` | взято (health/probe/dmesg/verify; ladder по `OKO_SD_VERIFY_LADDER=1`) |
| «Отсутствие чтения ≠ 0/false», ошибка опроса ≠ факт | `CLAUDE.md`, `www/a/recordings.js`, `www/a/network.js`, `www/a/logs.js` (`3d4324f7`) | `/api/status` `null`, `camera_time`; `res/index.html` (`#stale-note`, `.stale`, `#vpn-stale`, badge `–`, wifiScan error/empty/timeout) | взято (три-значные поля и stale-пометки) |
| Структурированный признак перезапуска вместо текста | `CLAUDE.md`, `www/a/mj-settings.js` (`x-reload`, `3d4324f7`) | `restart_required` в `/api/*` применимых apply-эндпоинтов; `applyGroup()` без regex | взято частично (флаги перезапуска, без полной классификации reload-уровней) |
| Память транспорта превью (pick/auto TTL 6 ч) + окно первого кадра | `www/a/preview-transport.js` (`mj-transport-pick`/`mj-transport-auto`), `docs/live-player.md` (`3d4324f7`) | `res/index.html`: `localStorage` `divinus.preview_pick`/`preview_auto`, 12 с и `loadedmetadata`, суффикс `· авто` | взято (без WebRTC/ICE) |
| Предупреждение о пустом DNS | `www/a/network.js` (`3d4324f7`) | `res/index.html` `onApplyClick()` для network static и Wi-Fi `dhcp=off` | взято (EN/RU confirm-подсказка) |
| Время записей по часам камеры («Two clocks») | `docs/live-player.md` §516, `www/a/recordings.js` (`3d4324f7`) | `server.c` `/api/recordings` `camera_time`; `res/index.html` таблица архива | взято (время камеры + title с временем браузера) |
| Страница/карточка логов | `www/a/logs.js`, `www/cgi-bin/logs.cgi` (`3d4324f7`) | `server.c` `GET /api/log`; `res/index.html` карточка «Системный журнал» (обновить/пауза/фильтр/скачать) | взято (один файл `/var/log/messages`) |
| Постоянные syslog-файлы в логах | `www/cgi-bin/j/logfile.cgi`, `www/a/logs.js`, `www/cgi-bin/logs.cgi` (`60679dc5`) | `source/src/log_file.c/.h`, `server.c` `/api/log` (`list=1`, `file=`, `lines=`, `download=1`), `res/index.html` селектор источника, `tests/log_file_test.c` | взято (2027-01-01: whitelist `messages`/`.1…4`, лимит строк 1…10000, read-only, без записи и без CGI) |
| Постоянный статус хода обновления ПО | `www/a/update.js` (`3d4324f7`) | `res/index.html` `#update-banner` + `updateReconnect` | взято (баннер на время прошивки/reboot) |
| Cookie-сессии/login/logout, POST-only мутации | `www/login.html`, `www/cgi-bin/*` (`3d4324f7`) | `source/src/web_session.c/.h`, `server.c` (`/login`, `/logout`), `res/index.html`, `tests/web_session_test.c`, `bench/api_check.py`/`ui_check.py` | взято в пакете C (2027-01-01): `/login` и `/logout` POST-only, сессии `oko_session` (HttpOnly, SameSite=Strict, idle 12 ч, absolute 24 ч, лимит 5 ошибок/60 с); остальные мутации сохраняют GET для совместимости |
| Уведомления/доставка (text-only fallback, суточные счётчики) | `docs/notifications.md`, `www/a/update.js`-подход | уже есть `http_post.c`/`mqtt_post.c`/`record_clip.c` | отложено (низкий приоритет, сверять с `services/events`) |
| WebRTC/ICE/talk-back, HEVC-WASM, `mjcrypto`, schema-driven настройки, PTZ/Pelco, IR-cut/day-night, `timezone.js`, `sdscan`, counting-зоны | `CLAUDE.md`, `www/a/preview-*.js`, `www/a/mjcrypto.js`, `www/a/time.js`, `www/cgi-bin/counting.cgi` (`3d4324f7`) | нет соответствующего бэкенда/железа в OKO | не применимо |

**Уже есть / не применимо:**

- Таймзона и пустой `text=` OSD — локальные OKO-фиксы
  (`7842fd86`, PR #109); `/api/time?ts=` был исправлен локально
  (`59ba45f7`), но его `72ba36fc`-часть портирована только 2027-01-01.
- `mmap` 32-bit offset (`a903df91`) — не переносить вслепую: у нас свой
  `compat.c` под uClibc hard-float.
- `OpenIPC/linux` `rockchip-rv1106`: почти всё — OpenIPC-специфика (split NOR,
  свои платы/сенсоры, USB DTS). `51b339a2` (cap SFC 50/25 МГц) — только
  A/B-эксперимент для KI-071; `e04a475e` (generic SPI-NAND fallback) не нужен,
  наш `F35SQA001G` есть в вендорской таблице; `8170cfab` (DT-оверлеи до
  unflatten) — идея на будущее.

**Закрыто в итерации (2027-01-01):**

- `format` SD: `libfdisk`/`sfdisk` 2.41.5 из buildroot требуют
  `blkid_wipe_all@BLKID_2_40`, а `eudev`-пакет (util-linux 2.37.2)
  перезаписывал `libblkid.so.1.1.0` в rootfs более старой версией. Исправлено
  в `project/build.sh` (`__FIX_OKO_LIBBLKID` возвращает `libblkid` 2.41.5 из
  buildroot target после eudev), образ пересобран; на стенде проверены
  API-format, метка `OKO`, лестница `OKO_SD_VERIFY_LADDER=1` (4–64 МиБ) и
  запись/архив после формата.
- пакет C: cookie-сессии `/login`/`/logout`, HttpOnly/SameSite=Strict,
  лимит 5 ошибок/60 с, инвалидация при смене пароля и рестарте; Basic для
  API/RTSP сохранён; first-run смена пароля остаётся открытой.

**Отложено (P2 / идеи, без кода в этой итерации):**

- `divinus`: уведомления (text-only fallback/отчёт о доставке), focus-by-ear,
  разбор PR #114/#119/#120/#73/#76/#113/#95; first-run смена пароля WebUI;
- `majestic-webui`: RAM guard для `/tmp`-клипов (связано с KI-006);
- `OpenIPC/linux`: SFC clock cap 25 МГц (только A/B soak для KI-071).

**Процесс:**

- В `AGENTS.md` добавлен §8 с четырьмя репозиториями, триггерами, read-only
  процедурой и границами; `AGENTS.md` §7 получил `/upstream-check`.
- `.kilo/command/upstream-check.md` инжектит локальные пины и чек-лист по
  репозиториям.

## Проверенные факты

- `project/app/divinus/Makefile:15` — `DIVINUS_REV := bca1932e`;
  `project/app/divinus/README.md` — таблица «Источник и пин».
- `project/app/divinus/source/src/onvif.c` — URL без credentials, action с
  prefix, WS-Security через `onvif_xml_value`, discovery с лимитом и retry.
- `project/app/divinus/source/src/hal/tools.c` — исправленные
  `base64_decode` и `unescape_uri`.
- `project/app/divinus/source/src/region.c` — `region_append()` и проверки
  `getifaddrs`/`/proc/stat`/`strftime`.
- `project/app/divinus/source/src/server.c` — `cross_site_request()`,
  `memset(http_headers, ...)`, 400 на ONVIF без action, qfactor 1–99,
  `gotSlice` для MP4, `any_http_mp4()`, строгий разбор `/api/time?ts=`
  (`72ba36fc`).
- `project/app/divinus/source/src/rtsp/rtsp.c`,
  `project/app/divinus/source/src/rtsp/rtp.c`,
  `project/app/divinus/source/src/rtsp/rtsp.h` — hardening, parameter methods,
  RFC 7798 SDP, RTCP, fast path NAL.
- `project/app/divinus/source/src/network.c`, `network.h` — `netinfoLock`,
  `network_refresh()`, `network_address()`, mDNS только с адресом.
- `project/app/divinus/source/src/media.c`, `record.c`, `hal/gpio.c` — MJPEG
  qual, parameter-set-only fragment, sysfs read, `audioOn` до старта потоков
  (`1bb2d6dd`), условный `mp4_ingest_audio()` (`98af42c6`).
- `project/app/divinus/source/src/lib/shine/layer3.c` — точный
  `avg_slots_per_frame` (`bc74d623`).
- `project/app/divinus/tests/{unescape_uri,base64,osd_expand,onvif_action,onvif_auth}_test.c`
  — новые хостовые тесты; `tests/shine_slots_test.c` — тест длины
  MP3-кадров.
- `project/app/divinus/source/src/sd_health.c/.h`, `server.c` (`/api/storage`,
  `/api/status`, `/api/record`, `/api/log`, `restart_required`),
  `res/index.html` (health/stale/логи/превью/баннер/DNS),
  `oko-sdcard`/`oko-wifi` — перенос идей majestic-webui;
  `tests/sd_health_test.c` — хостовый тест `/proc/mounts` и вердиктов;
  `source/src/log_file.c/.h`, `/api/log?list=1|file=|lines=|download=1`,
  `tests/log_file_test.c` — постоянные syslog-файлы (`60679dc5`).
- `project/app/divinus/source/src/web_session.c/.h`, `server.c` (`/login`,
  `/logout`, `cookie_extract_session`, `send_login_page`, лимит ошибок),
  `res/index.html` (форма-редирект, кнопка «Выйти», 401→`/login`),
  `tests/web_session_test.c`, `bench/api_check.py` (cookie/401/403/429),
  `bench/ui_check.py` (вход формой, HttpOnly, выход) — пакет C;
  `project/build.sh` (`__FIX_OKO_LIBBLKID`) — исправление rootfs libblkid,
  формат и лестница проверки microSD на стенде 2027-01-01.

## Ссылки

- `https://github.com/OpenIPC/divinus` — `ca5f9917`, `fdc3d687`, `006560c2`,
  `8f38beed`, `8e3875ac`, `771a0341`, `c71398a1`, `52bd1934`, `2f5657fe`,
  `1fb80099`, `d0e0c287`, `218c3d1c`, `6ed34325`, `cd1e59c1`, `7f018a90`,
  `f7a41c54`, `8b3f992e`, `4511067b`, `b6357a0b`, `3c98c2cb`, `4ce22590`,
  `6d06dbe3`, `1bb2d6dd`, `98af42c6`, `bc74d623`, `72ba36fc`.
- `https://github.com/OpenIPC/linux` (`rockchip-rv1106`) — `51b339a2`,
  `e04a475e`, `8170cfab`.
- `https://github.com/OpenIPC/majestic-webui` — `master@3d4324f7`
  (`60679dc5`, `3d4324f7` на 2027-01-01): идеи WebUI/памяти/логов/SD-health.
- `https://github.com/LuckfoxTECH/luckfox-pico` — синхронизация `9765a709`.

## Провенанс снимков

Снимки upstream-файлов не создавались: аудит выполнен по клонам в `/tmp` и
diff по SHA, в дерево ничего не копировалось. Перенесённые изменения — точечные
патчи в существующих файлах (см. `project/app/divinus/README.md`, раздел
«Портированные исправления upstream»).

| Репозиторий | Ветка | HEAD на дату аудита | Лицензия | Дата снятия |
|---|---|---|---|---|
| `OpenIPC/divinus` | `master` | `72ba36fc` | MIT | 2026-12-31 |
| `OpenIPC/linux` | `rockchip-rv1106` | `8170cfab` | GPL-2.0 | 2026-12-31 |
| `OpenIPC/majestic-webui` | `master` | `3d4324f7` (аудит `26c4ada`, 2027-01-01 +2 коммита) | MIT | 2027-01-01 |
| `LuckfoxTECH/luckfox-pico` | `main` | `9765a709` | проприетарная (вендорский SDK) | 2026-12-31 |

## Как обновить снимок

Снимков нет. Для повторного аудита:

```sh
git ls-remote https://github.com/OpenIPC/divinus refs/heads/master
git ls-remote https://github.com/OpenIPC/linux refs/heads/rockchip-rv1106
git ls-remote https://github.com/OpenIPC/majestic-webui refs/heads/master
git ls-remote https://github.com/LuckfoxTECH/luckfox-pico refs/heads/main
```

и сверить новые коммиты после `bca1932e` (divinus), `8170cfab` (linux),
`26c4ada`/`3d4324f7` (webui) и `9765a709` (luckfox) с нашим деревом по правилам
`AGENTS.md` §8.
