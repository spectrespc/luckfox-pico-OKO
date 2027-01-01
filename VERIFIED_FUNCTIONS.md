# Реестр проверенных функций OKO

Реестр фиксирует только то, что проверено на реальном стенде. Непроверенная
комбинация не считается работающей и либо отсутствует в таблице, либо явно
помечена как «ожидает проверки».

## 1. Паспорт проверки

| Поле | Значение |
|---|---|
| Дата | `2026-11-10` |
| Плата | Luckfox Pico Pro Max (RV1106), сенсор SC230AI |
| Прошивка | `output/image/update.img` (sha256 `b72ff200…`); полная прошивка SPI NAND 2026-11-08 с `CONFIG_TUN=y` и `openvpn 2.5.7`, после загрузки восстановлены модели через `/api/models` |
| Стенд | `192.168.52.97` (DHCP, SSH), UART `/dev/ttyACM0` 115200 |
| Методы | SSH, RTSP (PyAV), HTTP API (`curl`, `bench/api_check.py`), WebUI (`bench/ui_check.py`, headless Chromium), скриншоты в `output/bench/ui/` |
| Примечание | 2026-11-05 выполнен полный `./rkflash.sh update` образа с разметкой `userdata` 40 МБ / `rootfs` 168 МБ; вход в Maskrom — `download` из U-Boot по UART (см. `TESTBENCH.md` §7A). 2026-11-06 полный `update.img` не заливался: USB OTG не подключён, компоненты `oem`/`rootfs` обновлены по SSH; образ собран из этих же исходников (`output/image/update.img`) |
| Сборка | нативная на Debian 13 (`tools/native/`); прогон выполнен на продуктовом `BoardConfig-SPI_NAND-Buildroot-RV1106_Luckfox_Pico_Pro_Max-SC230AI.mk`, с 2026-11-26 активный профиль — `...-SC230AI-AOV.mk` |

## 2. Функции

| Функция | Статус | Доказательство | Ограничения |
|---|---|---|---|
| RTSP `/live/0`, H.265 1920x1080 | работает | PyAV: `codec=hevc`, 1920x1080, 60 кадров за 2.5 с; запись 6 с декодируется | Требуется включённая аутентификация RTSP |
| RTSP `/live/1`, H.265 640x360 | работает | PyAV: `hevc`, 640x360, 30 кадров; после `substream.enable=false` — `HTTPNotFoundError` 404, после `enable=true` — 10 кадров | При включённом IVS свободных VENC-каналов меньше; MJPEG должен быть выключен |
| ePTZ 1x/2x/4x | работает | 2026-11-07: после graceful-рестарта `GET /api/eptz?enable=1&stream=main&zoom=2` → `crop=[480,270,960,540]`, кадр `/live/0` совпал с центром кадра 1x (mean\|diff\| 4.28 против 53.02 к полному; корреляция 0.985 против 0.112), `/image.jpg` не изменился (2.41); `enable=0` вернул полный кадр (4.24, корреляция 1.000); `applied=true`, `rc=0x0`, `chn=0`; повторный POST не рестартит; во время AF — 409 (`output/bench/geometry/zoom-*`) | Только кроп VPSS, без оптического зума; sub-поток выключен на стенде; предпросмотр Live может показывать MJPEG/JPEG, где кроп main не действует |
| Поворот 0/90/180/270 | работает | 2026-11-07: смена угла — graceful-рестарт; канва 1080x1920 на 90/270 и 1920x1080 на 180; `OKO_GEOMETRY_TESTS=1` совместил NN-рамки с повёрнутой маской 0° — IoU 0.624/0.713/0.711; OSD-текст остаётся в правом нижнем и левом верхнем углах на всех углах (12 проверок); артефакты `output/bench/geometry/{boxes,osd}-*` | Реализован через VENC, не через VPSS; смена угла недоступна без рестарта приложения; эталонной разметки на повёрнутой сцене нет |
| SVC, motion deblur, QP live | работает | `GET /api/venc?svc=true&motion_deblur=true&min_qp=20&max_qp=45`; поток hevc 1920x1080, 30 кадров без рестарта | Параметры действуют на работающий канал |
| SmartP после рестарта | не перепроверялся в этой прошивке | Ранее проверялось: `GET /api/venc?smartp=true`, рестарт, меняется GOP | Применяется только при следующем старте |
| AIISP с моделью | работает | В образе есть `rkmodel_1080_1920.aiisp` и `librkpostisp.so`; `GET /api/aiisp?enable=on` → `enable=on`, в `/proc/<pid>/maps` загружен `librkpostisp.so`, открыт `/dev/mpi/aiisp`, поток hevc 1920x1080 декодируется | Нужен `rkmodel_1080_1920.aiisp`; несовместим с HDR |
| Драйвер NPU `rknpu` 0.9.8 | работает | 2026-11-06: импорт upstream `276af44f` (0.9.8/20240828), hot-swap на DUT, `dmesg` — `v0.9.8`, non-IOMMU; YOLO 640×384 @5 fps — main 30–31 fps, NPU 17%, AIISP on — main 30.1 fps, NPU 17%, RSS 19.5 МБ, `CmaAllocated` 52 МБ; три перезагрузки с загрузкой 0.9.8 из `/oem`; 2-часовой soak с YOLO и AIISP без утечек и зависаний; `api_check.py` 88/88, `osd_check.py` 17 с | Рантайм `librknnmrt.so` 1.6.0 не менялся; модель 2.x — отдельный этап; ночная AIISP-сцена на стенде не проверялась |
| Второй рантайм RKNN 2.3.2 | работает (mAP не измерен) | 2026-11-07: `librknnmrt2.so` (SONAME изменён) загружается рядом с `librknnmrt.so` 1.6.0; модель `yolov5n-640x384-r2.rknn` (toolkit 2.3.2) активирована на `yolo.runtime: 2` — `running:true`, NPU 17%, main 30.1 fps, AIISP on; переключение `runtime=1` ↔ `runtime=2` без рестарта; активация модели «чужого» рантайма отклонена с причиной; 2-часовой soak с AIISP 1.6.0 + YOLO 2.x | mAP 2.x-модели на размеченном наборе не измерялся; вендорское колесо только cp38; ночная сцена не проверялась |
| RGA NV12→RGB888 (`yolo.convert: rga`) | работает | 2026-11-07: `rgaImDemo --copy` (CMA fd) и отдельный тест MMZ fd → `imcvtcolor` NV12→RGB888 (`IM_STATUS_SUCCESS`); `divinus` CPU 35.6% → 29.4% при 5 fps 640×384, main 32.1 fps (CPU-путь 30.1), NPU 17%, AIISP on; 2-часовой soak без зависаний: RSS вырос разово на первом событии (12.9→20.1 МБ) и последние 45 мин не менялся | Легаси `c_RkRgaBlit` и блит по `malloc` не используются; RGA-путь требует `/oem/usr/lib/librga.so`, иначе автоматический откат на CPU |
| YOLO (NPU) | работает (`vpss3`; `vi1` отклоняется) | 2026-11-05, модель 640×384 INT8 (2.6 МиБ) активирована: `input 640x384 NHWC stride 640 px, 3 4D outputs (48x80x255, 24x40x255, 12x20x255)`; 5 fps — NPU 17%, CPU `divinus` ~28.5% (без YOLO ~7%), main 30.3 fps; 640×640 @5 fps — NPU 28%, CPU ~66%; событие проверено на демо 640×640 (6 JPEG с `X-Event-*`), `/api/yolo` live enable/disable, `/api/models` upload/hash/activate/delete, `api_check.py` 80/80, RTSP/OSD 20 кадров без регрессии, браузерный `ui_check` проходит; симулятор на `bus.jpg` — 3 person + 1 truck | `vi1` (selfpath) вешает плату; модель не входит в образ, после прошивки загружается через `/api/models`; mAP на валидационном наборе не измерен; для другой модели подбирать `conf_threshold` |
| Рамки детекции на потоке (`yolo.boxes`) | работает (ограничения) | 2026-11-07: `GetCanvasInfo`/`UpdateCanvas` доступны в librockit, регион `12` создан как `1920×1088 2BPP` (layer 6) и виден в `/live/0`; синтетические боксы подтвердили геометрию и оба цвета (класс 0 — красный, прочие — синий), реальные детекции при `conf_threshold=0.05` дали рамки на кадрах; при `0` детекций канва полностью очищается; `boxes=0` и `enable=0` уничтожают регион, повторное включение создаёт его снова; `/api/yolo?boxes=2|bogus` → HTTP 400; поворот 90° на живом канале пересоздал канву `1088×1920`, после отключения — `1920×1088`; 2026-11-07 `OKO_GEOMETRY_TESTS=1` измерил совмещение рамок на 0/90/180/270 (IoU 0.624/0.713/0.711 против повёрнутой маски 0°); CMA +512 КиБ (53 824→54 336), `MemAvailable` 137.6 МБ, CPU `divinus` 29% при 5 fps (без роста); `api_check.py` 88/88 | Только главный поток (по `osd.scope`); два цвета; выравнивание 4 px и толщина 2 px; точное совпадение рамок на повёрнутой сцене не измерялось (нет эталонной разметки); при отсутствии canvas-символов фича отключается с одним предупреждением |
| Полная прошивка из слитого дерева | работает | 2026-11-07: `update.img` `33a86d50…` прошит через Maskrom (U-Boot `download` → bootrom) и `upgrade_tool uf`; после загрузки `marker=OKO-TEST-2026.10-01`, разметка `boot/oem/userdata` 6M/40M/40M и `rootfs` 168M, `/userdata` 29.1 МиБ пересоздан; `/oem/usr/bin/divinus` sha256 `f7a985f9…` совпадает со staged; модель загружена через `/api/models` (2 660 586 Б, `runtime=2`, 640×384, 80 классов) и активирована; `api_check.py` 88/88, `osd_check.py` 17 с, рамки видны на `/live/0` (синяя рамка 896×32), AIISP on, NPU 17% | `/userdata` стирается полной прошивкой; модели и `divinus.yaml` восстанавливаются из бэкапа (`output/bench/rknpu-O-20261107/userdata-backup/`) |
| Модель YOLOv5n 640×384 (Docker) | работает | `tools/rknn-toolkit2/export_yolov5.sh 384 640` → ONNX 7.2 МиБ; `convert_rknn.sh` на 101 кадре SC230AI → `.rknn` 2.6 МиБ, sha256 `8285e1bd…`; `target_platform=rv1106`, INT8; активация на DUT заполнила `models.json` (640×384, 80 классов, runtime 1.6.0) | Образы `oko-rknn-toolkit2:1.6.0` и `oko-yolov5-export` ~2.5 ГБ; `.rknn` в git не коммитится; mAP не измерен |
| Бюджет старта `divinus` (`main → first_frame`) | работает | 2026-11-25: метки `divinus-boot: <stage> dt=<us>` в `/dev/kmsg` (видны в `dmesg` и UART); SIGHUP-перезапуск на DUT `192.168.52.33` — **810 836 мкс (0.811 с)**: `sys_init` 194 780, `aiq_init` 518 248, `aiq_prepare` 6 338, `aiq_start` 1 874, `vi` 36 603, `vi_bind` 5 210, `venc` 2 192, `bind` 12 638, `first_frame` 32 953; повторный прогон после `boot_probe.py vendor` — 764 400 мкс (0.764 с); артефакты `output/bench/boot/*-divinus.txt`, команда `bench/run.sh boot_probe.py divinus` | Замер на прогретом SIGHUP-перезапуске, не на холодной загрузке ядра; вендорский `fastboot_client` на продуктовом образе не стартует (нужны TB `vi_dev`/meta/IQ), его прогон — `output/bench/boot/*-vendor.txt`, см. `TO_DO.md` §14.4 |
| Разметка `userdata`/`rootfs` | работает | 2026-11-05: `/proc/cmdline` и `/proc/mtd` показывают `40M(userdata),168M(rootfs)`; `df -h /userdata` — 29.1 МиБ, `ubi5_0/data_bytes` = 35045376; загрузка `.rknn` ровно 3 МиБ через `/api/models` → HTTP 200, затем delete | Нужна полная прошивка `update.img`; `userdata` пересоздаётся |
| AIISP + YOLO одновременно | работает (640×640 демо) | 2026-11-05, `vpss3`, 3 fps: AIISP off — main 30.25 fps, NPU 28%, max gap 44 мс; AIISP on — `librkpostisp.so` в `/proc/<pid>/maps`, main 32.79 fps, NPU 28%, max gap 41 мс; контроль без YOLO — 30.32 fps, NPU 0%. Плата жива, пропусков в `/live/0` не видно | Ночная точность и CMA под кольцом не измерялись: на стенде нет цели/разметки; проверка на демо-модели 640×640, не на целевой 640×384 |
| IVS MD: старт/стоп | работает | `GET /api/ivs?enable=true&mode=md`, затем `enable=false`; `/api/ivs` отвечает, процесс не падает | Событие движения на статичной сцене не наблюдалось — детекция ограничена сценой/настройками |
| OSD main + IVS + AIISP | работает (ранее) | OSD-регионы видны в RTSP main; в текущей сессии `SetBitmap`-ошибок в `logread` не найдено | `osd.scope=all` заблокирован; JPEG-снимок OSD не содержит |
| Запись H.265 + квота | работает | `GET /api/record?enable=true&start=1`, 6 с записи; файл в `/mnt/sdcard/recordings` содержит 150 кадров, 5.0 с, hevc 1920x1080, успешно декодируется; 2026-11-24 остановка: `enable=false`, одиночный `stop=1`, `stop=1&enable=false` и `enable=false&stop=1`, `stop=1` при `continuous=true` и `stop=1&start=1` в одном запросе дают `recording:false`/`true` как ожидается, конфиг-запрос `max_bytes` сессию не трогает, сегмент после stop финализирован (hevc 1920x1080, 6.33 с, 166 кадров декодированы PyAV), IVS-клип + `stop=1` + новый старт переживает таймер клипа (KI-082); WebUI Start/Stop и `api_check.py` 138/138 | Нужна смонтированная microSD; текущий сегмент может превысить `max_bytes` до ротации |
| microSD: mount/read, `/api/storage` | работает | `GET /api/storage` → `sd_mounted=true`, `device=/dev/mmcblk1p1`, `fs=vfat`, `total_mb=15177`; `/run/oko-sd.state` создан udev-правилом | Запись разрешена только ниже `/mnt/sdcard` |
| WebUI: модели через браузер | работает | `bench/ui_check.py` с новым `oem`: список источников YOLO — только `vpss3`/`vi0`; файл `ui-test.rknn` загружается из карточки Models, активация показывает `rknn_init failed (-1): the model was probably built by an incompatible rknn-toolkit2`, удаление убирает строку; скриншоты в `output/bench/ui/` | Chromium требует `libasound.so.2`; без root он распаковывается из `apt-get download libasound2t64` |
| WebUI: разделы и API | работает | `GET /` → HTTP 200 (`<title>Divinus</title>`); `/api/status`, `/api/streams`, `/api/record`, `/api/storage` отвечают | Аутентификация — по настройкам `web_*` |
| WebUI 2026-11-07: 8 разделов, EN/RU, dirty-state | работает | `bench/ui_check.py`: все восемь разделов открываются, `#isp_mirror` включает `Apply` и точку в меню, после применения кнопка снова выключена, переключение на RU даёт «Видео», 9 плиток телеметрии, 10 OSD-регионов, нет горизонтальной прокрутки на 1440 и 390 px, нет ошибок консоли; `UI check passed`, код 0; прогон с `OKO_FOCUS_AF_TESTS=1` тоже `UI check passed`, код 0 | Playwright + Chromium; установка браузера — см. `bench/README.md` |
| WebUI: сводка SD в «Система → Статус» | работает | 2026-11-07: `bench/ui_check.py` напечатал `SD summary: 14.8 GiB / 14.8 GiB (raw 15177/15171 MiB)`, тексты `#status_sd_total_mb`/`#status_sd_free_mb` совпали с `window.lastStatus` через `fmtMiB`, формат `GiB`, `free ≤ total`; `UI check passed`, код 0; повтор с `OKO_FOCUS_AF_TESTS=1` — тоже `UI check passed` | Наличие карты не требуется: при `sd_total_mb=0` ожидается прочерк; подпись `MB` в карточке «Накопитель» не менялась |
| API-матрица 2026-11-07 | работает | `bench/api_check.py`: 97 проверок — 40 GET, 33 POST no-op, export/log, три 404 на статику, HTTP 400 для `yolo.source=vi1`/`bogus` и негативных параметров фокуса, отказы delete (`..`, `x.txt`, пусто), отказы NTP (`bad..host`) и VPN; 0 ошибок, код 0 | Нужны учётные данные стенда |
| API-матрица 2026-11-08 (с tz) | работает | `bench/api_check.py`: 103 проверки — прежние 98 плюс `tz=Europe/Moscow` → 200, три негативных `tz` → `blocked`, поле `tz` в `GET /api/time`; 0 ошибок, код 0 | — |
| API-матрица 2027-01-01 (cookie/auth/SD) | работает | `bench/api_check.py`: 181 проверка, 0 ошибок, код 0 — добавлены `/login`/`/logout` (401/403/429/303, HttpOnly/SameSite, Basic после выхода), `/api/cmd?log` attachment, `/api/storage` `null` при нездоровом состоянии, живые apply-проверки | Требуется фабричный `admin`/`oko-change-me` (или `OKO_DUT_PASSWORD`); карта должна быть смонтирована |
| VPN: WireGuard `wg0` | работает | 2026-11-08: внешний пир на хосте `wgpeer0` 10.8.0.1:51820, handshake 3 с, `ping` 10.8.0.1 через туннель, split-маршрут `10.8.0.0/24 dev wg0` и его удаление после `down`; `bench/vpn_check.py --type wg` 19/19 | Внешний пир поднимался в привилегированном контейнере; AWG-пир не прогонялся |
| VPN: OpenVPN `tun0` | работает | 2026-11-08: внешний сервер `192.168.52.200:1194`, inline CA/cert/key + `tls-crypt`, `auth-user-pass` из WebUI (`tun0.pass`, 0600), `tun0` 10.8.0.3/24, `ping` 10.8.0.1, iperf3 21–23 Мбит/с; full tunnel `redirect-gateway def1` с guard 15 с, `down` убирает `0.0.0.0/1` и `128.0.0.0/1`; autostart после reboot; отказы plugin и пустых credentials; `bench/vpn_check.py` 23/23 (full+auth+reboot), 21/21 (split); `api_check` 98/0, `ui_check` passed | TAP, `plugin`, `management`, скрипты, `askpass`, `config`, `auth-user-pass <файл>` отклоняются по дизайну |
| NTP через API | работает | `POST /api/time` с `ntp=off` останавливает `ntpd`; `ntp=on&ntp_server=pool.ntp.org` запускает `ntpd -g -c /tmp/divinus-ntp.conf -p /tmp/divinus-ntpd.pid`; пустой `ntp_server` возвращает вендорский `/usr/sbin/ntpd -g -p /var/run/ntpd.pid`; `bad..host` → `{"error":"blocked"}` | Не сохраняется без `/api/cmd?save` |
| NTP после перезагрузки | работает | Три reboot с сохранённым конфигом: `ntp_enable=false` → `pidof ntpd` пуст и `ntp_running=false`; `ntp_enable=true` + пустой сервер → `ntpd -g -p /var/run/ntpd.pid`; `ntp_server=pool.ntp.org` → `ntpd -g -c /tmp/divinus-ntp.conf -p /tmp/divinus-ntpd.pid`, файл содержит `server pool.ntp.org iburst` | Применяется через 10 с после старта (после `S49ntp`); `/api/time` и `date +%s` совпадают после `ts=` |
| Часовой пояс через API | работает | 2026-11-08: `POST /api/time?tz=Europe/Moscow` → 200, `"tz":"Europe/Moscow"`, `"tz_current":"Europe/Moscow"`; смена на `Europe/Berlin` → `readlink /etc/TZ` = `../usr/share/zoneinfo/uclibc/Europe/Berlin`, `date` = CET, в `/userdata/divinus.yaml` появился `tz: Europe/Berlin`, ответ содержит note о graceful-рестарте; `tz=../..`, `tz=Not/Zone`, `tz=/etc/passwd` → `{"error":"blocked","reason":"the time zone is not valid"}`, ссылка не меняется; `GET /api/time` всегда отдаёт `tz` и `tz_current` | `tz` автосохраняется (в отличие от NTP), `tz_current` — фактическая зона из `/etc/TZ`; проверено выкаткой компонентов (`bench/deploy_divinus.py` + файлы rootfs из `output/out`), полный `update.img` не перепрошивался |
| Часовой пояс после перезагрузки и RTC в UTC | работает | 2026-11-08: вручную выставленный `/etc/TZ` → Berlin при `tz: Europe/Moscow` в yaml; после reboot `S20okotz` вернул Moscow; RTC переведён на 1970-01-02, после reboot `S99rtcinit` откалибровал в 2024-01-01 00:00 UTC (`hwclock -u` → 03:00 MSK), NTP восстановил системное время до 2026; `/api/time` после reboot отдаёт сохранённый `tz` | `hwclock -u` показывает локальное время (busybox); UTC в RTC проверяется совпадением `hwclock -u` с `date` |
| Смена пароля спецсимволами | работает | Пароль `P@ss w=rd%1` (пробел, `=`, `%`, `@`): `POST /api/web-auth` → `ok`, старый 401, новый 200, в YAML `web_auth_pass: P@ss w=rd%1`; возврат к `oko-change-me` → 200 | Проверяет порядок `url_decode` после `split` |
| Запись и архив без карты | работает | `action=unmount` → `sd_mounted=false`; `/api/record?enable=true&start=1` → `blocked` «recording requires a mounted microSD card»; `/api/recordings` → `unavailable`; `action=mount` → `sd_mounted=true`, 15175 МБ свободно | Карта возвращена в строй без перезагрузки |
| Формат с неверным токеном | работает | `action=format&fs=fat32&confirm=FORMAT&token=deadbeef…` → `{"error":"blocked","reason":"format confirmation or token is invalid"}` | Разрушающий успешный прогон выполнялся ранее (см. строку «Формат microSD») |
| Телеметрия offline/online | работает | `S21oko-ec stop`, через 45 с `/api/telemetry` → `{"available":false,"age":45}`; `S21oko-ec start` → `available=true, age=1`, 9 плиток в UI | Порог — 30 с |
| MJPEG-предпросмотр | работает | `POST /api/mjpeg enable=true`, в headless Chromium клик MJPEG → `#preview img.naturalWidth > 0`; `bench/ui_check.py` сообщает `mjpeg preview painted: True` | При `enable=false` кнопка показывает сообщение; после теста MJPEG возвращён в `false` |
| MJPEG вместе с IVS | работает (частный случай) | `POST /api/ivs enable=true&mode=md` и `POST /api/mjpeg enable=true`, субпоток выключен: `/mjpeg` отдал 693 КБ за 4 с, предпросмотр в Chromium окрашен | Комбинация sub + MJPEG + IVS не проверялась; после теста IVS и MJPEG выключены |
| Архив записей и удаление | работает | `GET /api/recordings` → 1 файл; удаление тестового `zz_test_01.mp4` → `deleted`; повтор → `notfound`; `../../etc/passwd`, `x.txt`, пустое имя → `blocked`; активный сегмент → `blocked` | Активный сегмент защищён `record_active_path()` |
| Экспорт/импорт конфигурации | работает | `GET /api/cmd?export` → YAML 3399 байт с `ntp_*`; повторный импорт → `imported`; после `restart` файл на месте; импорт `web_port: bogus` → при старте `Configuration error 3; restoring the backup`, `web_port` снова 80, `/api/status` 200 | Откат одноразовый; битый `.bak` тоже приведёт к остановке |
| WebUI cookie-сессия `/login`/`/logout` | работает | 2027-01-01: `GET /` без входа → 302 `/login`; `GET /login` → HTML-форма; `POST /login` неверный пароль → 401, 5 ошибок/60 с → 429 (в т.ч. для верного пароля), успех → 303 `/` + `Set-Cookie: oko_session=…; Path=/; HttpOnly; SameSite=Strict; Max-Age=86400`; `GET /api/status` только с cookie → 200; `GET /image.jpg` с cookie → 200; `/api/update/upload` с cookie → 202/`package-invalid` (без 401); `POST /logout` → 303 `/login`, `Max-Age=0`, старая cookie → 401; `GET /logout` → 405; Basic после выхода → 200; `/api/cmd?restart` и смена пароля сбрасывают сессии; `ui_check.py` входит через форму, `document.cookie` пуст, кнопка «Выйти» возвращает на `/login` | Сессии только в памяти процесса; cross-site POST → 403; заголовок `Set-Cookie` требует корректного CRLF (исправлено) |
| Смена пароля WebUI | работает | 2027-01-01: `POST /api/web-auth` со старым паролем → `ok`/`signed_out:true`, существующая cookie-сессия → 401, старый пароль `/login` → 401, новый → 303 + новая cookie; обратная смена возвращает фабричный пароль; `grep web_auth_pass /userdata/divinus.yaml` показывает новый | Смена пароля инвалидирует все cookie-сессии; браузер переходит на `/login`; Basic-клиент использует новый пароль |
| Телеметрия через API/WebUI | работает | `GET /api/telemetry` → `available=true`, `age=1`, поля `ec`/`ina226`/`sht21`; в UI 9 плиток | Данные старше 30 с → `available=false` |
| Статика только с microSD | работает | `GET //etc/passwd` → 404, `/tmp/divinus.yaml` → 404, `/mnt/sdcard/recordings/recording_20261104-153241.mp4` → 200 (2014174 байта), отсутствующий файл → 404 | **Ломающее** ограничение для сторонних скриптов |
| WebUI: MP4 preview `/video.mp4` | работает | `mp4.enable=true`; raw-ответ начинается с `ftyp`/`moov`, PyAV декодирует 30 кадров hevc 1920x1080 через `http://<DUT>/video.mp4` | Браузер должен поддерживать HEVC; иначе использовать MJPEG |
| WebUI: MJPEG preview `/mjpeg` | работает | `mjpeg.enable=true`; ответ `multipart/x-mixed-replace; boundary=boundarydonotcross`, 1.3 МБ JPEG-кадров за 4 с | При выключенном MJPEG endpoint отдаёт 404, вкладка показывает сообщение |
| HDR2/HDR3 | заблокировано | `GET /api/hdr?mode=hdr2` → `{"error":"blocked","reason":"HDR is not supported by the SC230AI build"}` | Не включать вручную в конфиге |
| `osd.scope=all` | заблокировано | Гейт G4 в `gating.c`; конфиг с `scope=all` возвращает причину | multi-attach RGN на RV1106 не прошёл проверку |
| Формат microSD из WebUI/API | работает | 2027-01-01 (после `__FIX_OKO_LIBBLKID`, rootfs libblkid 2.41.5): неверный токен/`confirm`/ФС → `blocked`; `GET /api/storage?action=format&fs=fat32&confirm=FORMAT&token=...` → `formatted=true`, `health:ok`, `total_mb=15177`; `sfdisk -l` — один раздел FAT32 (2048..31116287), метка `OKO`; `unmount` → `health:unmounted`, `total_mb/free_mb:null`; `mount` → `ok`; unbind `ffaa0000.mmc` → `health:absent`, `total_mb/free_mb:null`, `format` с верным токеном → `failed` без разрушения, bind → `ok`; `OKO_SD_VERIFY_LADDER=1 /usr/bin/oko-sdcard format fat32 /dev/mmcblk1` — лестница 4/8/16/32/64 МиБ; после формата запись `/api/record` и архив `/api/recordings` работают (`recording_*.mp4` 2.5 МБ) | Разрушающая операция; блокируется при записи и без верного токена; физическое извлечение карты не проверялось (absent моделирован unbind/bind) |
| microSD hotplug | работает (моделирование) | `echo mmc1:aaaa > .../mmcblk/unbind` → `present=0`, `not_mounted`; `bind` → `present=1`, автомонтирование `/dev/mmcblk1p1`; физическое извлечение не проверялось | udev-правило в `/lib/udev/rules.d`; vendor `61-sd-cards-auto-mount.rules` заменён заглушкой |
| I2C3-M1 100 кГц | работает | `hexdump -C /sys/class/i2c-adapter/i2c-3/of_node/clock-frequency` → `00 01 86 a0` (100000); `i2cdetect -y 3` видит `0x40`, `0x41`, `0x42`, `0x60`; `oko-ec` запущен | Устройства SHT21/INA3221/STM32 EC рассчитаны на 100 кГц |
| Ethernet: стабильный MAC | работает | MAC `02:47:8d:05:67:56` выводится из serial и хранится в env (`fw_printenv oko_mac`); после полной прошивки и reboot не меняется | `/userdata` и rootfs при полной прошивке пересоздаются, env — нет |
| Ethernet: DHCP | работает | `dhcpcd` (один клиент, client ID = MAC, без DUID), IP `192.168.52.97` сохраняется после reboot; `S41dhcpcd` — заглушка, `udhcpc` не запускается | При смене MAC/сети адрес может измениться один раз |
| Ethernet: static через WebUI/API | работает | `GET /api/network?mode=static&ipaddr=192.168.52.220&netmask=255.255.255.0&gateway=192.168.52.254&dns=192.168.52.254` → `.220`, маршрут/DNS применяются, `dhcpcd` остановлен; после reboot `.220` сохраняется; возврат `mode=dhcp` → `.97` | Ответ приходит до применения; страница может отключиться, нужен reconnect |
| Переразметка NAND 6M/40M/40M/168M | работает | `cat /proc/mtd`: `boot 00600000`, `oem 02800000`, `userdata 02800000`, `rootfs 0a800000`; `cmdline` содержит новую `mtdparts`; `/userdata` ≈29.1 МиБ | Требуется полная прошивка `update.img`; старые `/userdata` и таблица разделов несовместимы |
| Сенсоры SC230AI-only | работает | `ls /oem/usr/ko` → только `sc230ai.ko`; `lsmod` → только `sc230ai`; IQ → только `sc230ai_CMK-OT2115-PC1_30IRC-F16.json`; `sample_*`/`simple_*` отсутствуют | Вендорские DTS/исходники других плат не тронуты |

| Фокус: AF-метрика (A6) | работает | 2026-11-06, после `POST /api/focus?enable=1`: `status=running`, `af_hw_ver=2`, `cells_used=225`, 20 отсчётов `metric_avg` 527427–530023 (std 1124) в `output/bench/focus/focus-20261106-111557.csv` + снимок. ROI top-left 0,0,2000,2000 → `metric_avg=2635599` (9 ячеек), центр 2500,2500,5000,5000 → 0 (плоская область). Без `af_v31.TuningPara.contrast_af.enable=1` в IQ все ячейки нулевые | AFM-карта остаётся полнокадровой, ROI применяется выбором ячеек в `focus.c`; малые ходы мотора метрику не меняют — оптическая связь объектива не подтверждена |
| Фокус: мотор STM8 | работает | `oko-motor -b 3 -a 0x60 speed 0 300`, `move 0 10` → `position 5012`, `move 0 -10` → `5002`, `status 0`; `move ±200` и `stop` без ошибок | Позиция — счётчик шагов; фактическое движение объектива не подтверждено |
| STM8: загрузчик и обновление | работает | 2026-11-07, прошивка `2.1.1` (релиз `7969e922f`): исходный upstream `2.0.0` заменён `factory.ihx` по ST-Link; `enter-boot` → `info` = `bootloader: 1.0.0, application header: 2.1.1`, `version` в загрузчике → ошибка с подсказкой, `boot-reset` → `app 2.1.1`; `POST /api/flash` (target=stm8, `app-2.1.1.ihx`, confirm=FLASH) → 202, `state=done`, `oko-motor version` = `2.1.1`; сервер сверил версию из имени с заголовком OKO8 (`oko-motor check FILE 2.1.1`); power-cycle сохраняет `2.1.1`; kill -9 хостового `oko-motor flash` оставляет загрузчик, повторная загрузка успешна | Первая запись — только ST-Link/SWIM; обрыв питания при стирании не имитировался (KI-032) |
| STM8: сон привода по тишине I2C | работает (ограничено по объёму проверки) | 2026-11-21, тестовая плата, прошивка `2.3.2` (`BOARD=test`): ST-Link/SWIM `factory-2.3.2.ihx` + `stm8flash -R`; `oko-motor sleep show` до/после тишины — `entries`/`wake i2c`/`timer` растут; `tests/hardware_test.sh` (`BUS=3 ADDR=0x60`, soak 1800 с) 41 PASS / 0 FAIL, включая 12.3 (100 циклов пробуждения, 0 отказов), 12.4 (`entries=103 i2c=103 timer=255`), 12.6 (`entries 104→105`, без IWDG-сброса), 12.7 (позиция стабильна под WDT со сном); `dmesg` DUT без новых `SCL hold by slave`; `/api/firmware.stm8.sleep_*` = `mode 1, state 0, entries, wake_i2c, wake_awu`; `[motor] sleep_enable: true` + HUP принят divinus, последовательность `SET_SLEEP on 3` → тишина → `SET_SLEEP off` + чтение версии проходит. Артефакты: `output/bench/stm8/t8-final-2.3.2.log`, `t8-run-wfi-full.log` (прогон предыдущей ревизии 2.3.0), `ki075-repro-20261121.txt`, `opt-before.ihx`; 2026-11-22: повтор T8 с soak 300 с — 41 PASS / 0 FAIL при одновременном замере ESP32 INA3221, артефакт `output/bench/power/20261122-stm8c/` | Режим — Wait (`WFI`), а не Active-halt: AWU стендового STM8S003F3P6 не считает (KI-077), выигрыш по току уровня Wait. Пока хост опрашивает `0x60` чаще `idle_s` (divinus ~2 с при пороге 3 с), сон не наступает. Полный deep suspend/resume с включённым сном не выполнялся (KI-071/KI-074). Обновление прошивки по I2C — KI-075 |
| Прошивка: валидация и блокировки | работает | `/api/flash`: без `confirm`, неизвестный target, `.txt`, битый `OKO8`, 300 КиБ, без версии в имени (`app.bin`), несовпадение имени с заголовком STM8 (`app-9.9.9.ihx`), `.ihx` для STM32 и >120 КиБ → HTTP 400; второй POST во время работы → 409 `{"error":"busy"}`; `firmware_check.py --negative` — 9/9 | Реальная запись STM32 проверена (см. ниже) |
| Прошивка: реальная прошивка STM32 | работает | 2026-11-06, CBT6: CLI `app-1.0.1.bin` (`0x00010001`) → `Application started`; WebUI `/api/flash` `app-1.0.1.bin` (версия из имени, без поля version) → job `done`, `/api/firmware` = `1.0.1`; rollback `app-1.0.0.bin` → `1.0.0` (progress 0→100); `oko-ec info` `img_size=2324`, `flags=0`; `battery/cells/temp` живы; после reboot — app 1.0.0; oversize 130 КиБ → `ERR_PARAM`, автоматический `RESET`, app 1.0.0 | Установленный MCU — CBT6 (128 КиБ, слот 120 КиБ); C8T6-сборка даёт `img_size=0`, использовать `-DMCU=CBT6`. Обрыв питания в момент стирания не имитировался |
| Прошивка: версии контроллеров | работает | `GET /api/firmware` → STM32 `1.0.0`, STM8 `2.1.1` (точечно, без `0x`); сырой hex STM32 остаётся в `oko-ec info`; после flash и power-cycle значения сохраняются; карточка System в `ui_check.py` | STM32 `state` берётся из `/tmp/oko-ec.json` и считается устаревшим через 15 с |
| OSD: NPU в строке CPU | работает | `/tmp/osd-sys.txt` — literal `\n` (backslash + n) и реальный перевод строки в конце: `CPU 20% NPU 0%\nMEM FREE 81%\nT 61.8C` (`od -c`); три текст-полосы в вырезке sys-региона `output/bench/osd-fix2/`; `GET /api/yolo?enable=1` → `NPU 17%`, после disable — 0%; регион 4 `text=@/tmp/osd-sys.txt` | Текст в кадре не распознавался OCR; проверка по байтам файла и полосам яркости |
| UDP/RTP-раздача `[stream]` | работает | 2026-11-10, стенд `192.168.52.15` → `192.168.52.200:5600`, MediaMTX 1.21.3 (`services/stream/`): в консоли `UDP streaming initialized on port 5600`, `Added UDP client 192.168.52.200:5600 (ID 0)`, `Starting streaming to udp://192.168.52.200:5600...`; `ffprobe` без пароля: `hevc Main 1920x1080 30/1`; 10 мин (`output/bench/stream/20261110-193242/`): 17 922 кадра 29.87 fps против 29.85 fps у RTSP камеры, задержка ретрансляции 1–7 мс (медиана; 6.5 мс на 10-минутном прогоне, 15 699 совпадений, 1 мс после перехода на монотонное сопоставление кадров), 82 кадра в ошибке (0.46 %); `reboot` — поток поднялся сам; два `dest` (unicast + multicast) — `ID 0`/`ID 1`, multicast вторым адресом `seq` 59648→62536 без разрывов (`/tmp`-проба, 2889 пакетов) | Multicast первым адресом — `seq/ssrc=0` (KI-052); H.265 не играет в Chromium (KI-053); потери без FEC (KI-051) |
| Два аплинка eth0 + Wi-Fi STA | работает | 2026-11-12: одновременно два default (`eth0` 100, `wlan0` 600), WebUI/API доступны с `192.168.52.33` и `192.168.44.50`; dead-шлюз eth → `eth0` demote до 10100, `ip route get 8.8.8.8` → `wlan0`, возврат после восстановления шлюза; dead-шлюз wlan → demote до 10600 и возврат; `ip link set eth0 down` → трафик через wlan, после up — снова eth0; equal metric 100/100 разведён до 100/101; пустой `oko_wlan_mode` нормализуется в `sta` и STA считается аплинком; fake `root=/dev/nfs` не меняет eth-метрику и resolv; `bench/uplink_soak.py` — 41 проверка / 0 сбоев за 20,8 мин с чередованием линков | Ручной тест Wi-Fi-аплинка использовал временную открытую точку доступа на host `wlan0` (hostapd в контейнере `oko-services`), в образ не входит; netboot-ветка проверена подменой `/proc/cmdline`, реальный NFS-boot не гонялся |
| Питание: DUT и `[sleep]` через INA3221 моста | работает | 2026-11-22: `bench/ina_log.py` + `bench/sleep_power.py`, CH3 = вход 5 В DUT; `off` 0.8 мА (медиана, переходный отсчёт исключён), `boot` 308 мА, `idle` 364 мА / 1.72 Вт, полка 86 мА (min 47, p05 124, p10 160) — **позже признана недействительной**: окно `PM: suspend entry/exit` 2.4 с — это resume-путь, а сон был 81 мс из-за неверных единиц PMU-таймаута (KI-072); после правки 2026-11-24 полка deep suspend 32.8–36 мА (`output/bench/power/20261124-221009-cycle`), цикл 4.9 мВт·ч / 1.03 мА·ч (медиана, прежний 13-с цикл); 60-мин soak: 279 циклов, ≥200 heartbeat, `fail_streak=0`, `api_check` и `ui_check` код 0; во время restore `/userdata` ушёл в `ro` (KI-071, power cycle вернул `rw`); сверка с бортовым INA3221 на STM8-soak: 232.0 мА против 225.4 мА (−6.7 % тока, −5.4 % мощности). Артефакты: `output/bench/power/20261122-{levels,cycle,peaks,stm8c,soak3}/` | Разрешение 2 Гц не видит миллисекундные пики (для `peaks` — 8 Гц, 125 мс); полка оценивается по распределению тока (2 Гц не даёт границ окна сна); YOLO-пик не измерен — на стенде нет `.rknn`; мост держит ≤3 сессий, скрипт использует одну |
| Сон с IVS (движение) | работает (ограничено) | 2026-11-24, `bench/sleep_power.py --scenario motion`, IVS `min_area=30`, `sensitivity=3`, `wake_check=30`: 3/3 пробуждения без IVS-событий в `/api/ivs` (окно устоятия 3 с, результаты ≥ 900‰ отбрасываются); контроль реального движения вне окна — зум даёт `md area=728/440/871/657‰`. До правки (2026-11-22) было 3/3 `md area=1000‰` (полный кадр) и бодрствование 24–26 с. Артефакты: `output/bench/power/20261124-222248-motion/`, `20261122-motion14/`, `20261122-cycle-wc30/` | Ложное полнокадровое событие после wake — переход AE/ISP после рестарта пайплайна; KI-079 закрыт 2026-11-24 окном устоятия (первые 3 с после старта аналитики отбрасываются только результаты ≥ 900‰). Снижение `sensitivity`/`min_area` на это не влияло. Моторный зум-тест — суррогат реального движения (весь кадр меняется), для приёмочного теста нужна сцена с объектом |
| Питание: интервал PMU-пробуждения `[sleep]` | работает | 2026-11-24: счётчик `0xff300048` тактируется 32 кГц (32768 тиков/с; PVTM-путь активен, `sleep freq (hz):32768`); калибровка 32768/327680/1920000 тиков → сон 1.07/10.07/58.66 с по `last_suspend_time`; `pmu_timeout_hz` по умолчанию 32768, легаси-значение 32 мигрирует при загрузке. Тихий `cycle`: сон 10.08 с при `wake_interval_s=10` и 60.08 с при 60, ровно один цикл на интервал; V1 AOV (`aov_mcu=1`, `keep_isp=1`, 60 с) — интервалы 68–79 с, I2C3 `i2c3m1`, STM8 2.3.2 на каждом пробуждении. Артефакты: `output/bench/power/20261124-{220827-cycle,221009-cycle,221339-aov,222016-cycle}`, `output/bench/eth-probe-20261124/` | Окно `PM: suspend entry→exit` в dmesg — resume-путь, не сон; `count=0` выключает timeout-wake (AP спит до power cycle). Unbind `rk_gmac-dwmac` на сон не влияет, rebind не поднимает встроенный FE-PHY. AOV gate по вендорскому ISP-handover не снят. 2026-11-25, ядро #38: окно mailbox 500 мс — 4/4 `-h-mbox-`, 0 `-h-timeout-`; motion-scenario 3 цикла без ложных событий (`output/bench/power/20261125-073154-aov`, `.../20261125-073741-motion`) |

### Причина смены DHCP-адреса

До исправления MAC хранился в `/data/ethaddr.txt` (симлинк на `/userdata`), а
`dhcpcd` использовал DUID из `/var/db/dhcpcd`. Полная прошивка пересоздаёт и
`/userdata`, и rootfs, поэтому после каждой прошивки менялись и MAC, и DUID, и
DHCP-сервер выдавал новый адрес. Дополнительно на `eth0` работали два клиента:
`S41dhcpcd` и `udhcpc` из вендорского `RkLunch.sh` (сейчас `oko-lunch.sh`).

Исправление: MAC выводится из `/proc/device-tree/serial-number` и хранится в
env (`oko_mac`); DHCP-клиент один — `dhcpcd` с `clientid` по MAC (без `duid`);
`S41dhcpcd` заменён заглушкой; `oko-lunch.sh` вызывает `oko-net apply`.

## 3. Как проверить

### RTSP

```sh
ffprobe -v error -rtsp_transport tcp \
  -show_entries stream=codec_name,width,height \
  rtsp://<user>:<pass>@<DUT_IP>/live/0
ffprobe -v error -rtsp_transport tcp \
  -show_entries stream=codec_name,width,height \
  rtsp://<user>:<pass>@<DUT_IP>/live/1
```

Краткая запись 5–10 с и проверка декодирования:

```sh
ffmpeg -v error -rtsp_transport tcp -i rtsp://<user>:<pass>@<DUT_IP>/live/0 \
  -t 8 -c copy /tmp/live0.mkv
ffprobe -v error -count_frames -show_entries stream=nb_read_frames /tmp/live0.mkv
```

### API

```sh
curl -s 'http://<DUT_IP>/api/status'
curl -s 'http://<DUT_IP>/api/streams'
curl -s 'http://<DUT_IP>/api/storage'
curl -s 'http://<DUT_IP>/api/record?enable=true&start=1'
curl -s 'http://<DUT_IP>/api/record?stop=1'
curl -s 'http://<DUT_IP>/api/record?enable=false'
```

Формат карты (разрушающая операция, только после подтверждения):

```sh
STATUS=$(curl -s 'http://<DUT_IP>/api/storage')
TOKEN=$(printf '%s' "$STATUS" | sed -n 's/.*"format_token":"\([0-9a-f]*\)".*/\1/p')
curl -s "http://<DUT_IP>/api/storage?action=format&fs=fat32&confirm=FORMAT&token=$TOKEN"
```

### Фокус, прошивка и NPU (2026-11-06)

```sh
# AF-метрика: 20 отсчётов + CSV + снимок
G=$(curl -s -X POST -u admin:oko-change-me 'http://<DUT_IP>/api/focus?enable=1')
bench/run.sh focus_check.py --seconds 20 --interval 1 --snapshot     --out output/bench/focus
curl -s -u admin:oko-change-me 'http://<DUT_IP>/api/focus?map=1'

# STM8: версия/роль, загрузчик, обновление через WebUI
/oem/usr/bin/oko-motor -b 3 -a 0x60 version
/oem/usr/bin/oko-motor -b 3 -a 0x60 enter-boot
/oem/usr/bin/oko-motor -b 3 -a 0x60 info
/oem/usr/bin/oko-motor -b 3 -a 0x60 boot-reset
bench/run.sh firmware_check.py --flash --target stm8     --file project/app/stm8-motor/build/app-2.1.1.ihx --confirm FLASH
/oem/usr/bin/oko-motor check /tmp/app-2.1.1.ihx 2.1.1      # rc 0
/oem/usr/bin/oko-motor check /tmp/app-2.1.1.ihx 9.9.9      # rc 2

# STM32 (CBT6): CLI 1.0.1, затем WebUI 1.0.0 (rollback)
/oem/usr/bin/oko-ec flash /tmp/app-1.0.1.bin 0x00010001
bench/run.sh firmware_check.py --flash --target stm32 \
  --file output/bench/stm32/app-1.0.0.bin --confirm FLASH
/oem/usr/bin/oko-ec info; /oem/usr/bin/oko-ec battery

# негативные проверки прошивки (400/409)
bench/run.sh firmware_check.py --negative

# версии и NPU
curl -s -u admin:oko-change-me http://<DUT_IP>/api/firmware
cat /tmp/osd-sys.txt; cat /proc/rknpu/load
```

### WebUI и API-матрица (2026-11-08)

```sh
# 181 проверка: GET, POST no-op, вложения, cookie-вход/выход, негативные случаи, tz
bench/run.sh api_check.py

# WebUI в headless Chromium: разделы, EN/RU, Apply/dirty, мобильная раскладка
python3 -m venv /tmp/pw && /tmp/pw/bin/pip install playwright
/tmp/pw/bin/playwright install chromium
LD_LIBRARY_PATH=/tmp/kilo/libasound/usr/lib/x86_64-linux-gnu bench/run.sh ui_check.py

# скриншоты разделов и мобильной версии
ls output/bench/ui/
```

Если Chromium не стартует с `libasound.so.2: cannot open shared object file`,
поставьте пакет `libasound2t64`/`libasound2` или распакуйте его в каталог и
запустите с `LD_LIBRARY_PATH`.

### VPN (2026-11-08)

Полный `update.img` с `CONFIG_TUN=y` и `openvpn 2.5.7` прошит через Maskrom
(`download` из U-Boot, `./rkflash.sh update`). На хосте поднят привилегированный
контейнер `oko-ovpn-server` (`--network host`): сервер OpenVPN на
`192.168.52.200:1194` (`10.8.0.0/24`, `tls-crypt`, `auth-user-pass-optional`),
`iperf3 -s`, а также `wgpeer0` 10.8.0.1:51820 для регрессии WireGuard.

```sh
bench/run.sh vpn_check.py --dut 192.168.52.97 --type ovpn   --profile output/bench/vpn-server/client-full.ovpn   --creds-user oko --creds-pass oko-secret   --ping-target 10.8.0.1 --iperf-peer 10.8.0.1 --reboot
# 23/23: import, up, tun0 10.8.0.3/24, ping, iperf3, down, отказы,
# full tunnel, autostart после reboot, delete
bench/run.sh vpn_check.py --dut 192.168.52.97 --type ovpn   --profile output/bench/vpn-server/client-split.ovpn   --ping-target 10.8.0.1 --iperf-peer 10.8.0.1
# 21/21: профиль без auth-user-pass
bench/run.sh vpn_check.py --dut 192.168.52.97 --type wg   --profile /tmp/kilo/wg0.conf --ping-target 10.8.0.1
# 19/19: регрессия WG
```

Проверено: `ls -l /dev/net/tun`, `openvpn --version` → 2.5.7 (OpenSSL,
LZO, LZ4), `GET /api/vpn` → `ovpn_bin=true`, `tunip`, `rx/tx`, `handshake_age:
null`; `GET /api/vpn` не содержит ключей; `S60openvpn` неактивен; после
`reboot` профиль `auto=1` поднимается сам, `192.168.52.200/32` остаётся
on-link (`dev eth0`), SSH и WebUI доступны.

### Образ и разделы

После миграции 2026-11-08 rootfs собран на Buildroot 2026.08.1: busybox
1.38.0, Python 3.14.8, OpenSSL 3.6.5, GnuTLS 3.8.13, OpenVPN 2.7.8,
OpenSSH 10.6p1; U-Boot и ядро 5.10.160 не менялись.

```sh
strings output/image/env.img | grep mtdparts
# ожидается: 6M(boot),40M(oem),40M(userdata),168M(rootfs)
```

На DUT после полной прошивки:

```sh
cat /proc/cmdline
cat /proc/mtd
# boot 0x600000, oem 0x02800000, userdata 0x02800000, rootfs 0x0a800000
df -h /oem /mnt/sdcard
ls /oem/usr/ko | grep -E 'sc3336|mis5001|imx415|mia1321'   # пусто
ls /oem/usr/share/iqfiles                                   # только sc230ai_*.json
ls /oem/usr/bin/sample_* /oem/usr/bin/simple_* 2>/dev/null  # пусто
dmesg | grep -i sc230ai
lsmod | grep -E 'sc3336|mis5001|imx415|mia1321'             # пусто
```

### Сеть и I2C

```sh
hexdump -C /sys/class/i2c-adapter/i2c-3/of_node/clock-frequency
# ожидается: 00 01 86 a0  (100000 Гц)
i2cdetect -y 3

fw_printenv oko_mac oko_net_mode oko_ipaddr oko_netmask oko_gateway oko_dns
oko-net env
ps | grep -E 'dhcpcd|udhcpc' | grep -v grep

# GET и static
curl -s -u admin:oko-change-me http://<DUT_IP>/api/network
curl -s -u admin:oko-change-me \
  'http://<DUT_IP>/api/network?mode=static&ipaddr=192.168.52.220&netmask=255.255.255.0&gateway=192.168.52.254&dns=192.168.52.254'
# после reconnect на .220 вернуть DHCP; параметры IP можно оставить
curl -s -u admin:oko-change-me \
  'http://192.168.52.220/api/network?mode=dhcp&ipaddr=192.168.52.220&netmask=255.255.255.0&gateway=192.168.52.254&dns=192.168.52.254'
```

### Питание и сон (2026-11-22)

```sh
# быстрый замер входа 5 В DUT (CH3) с хоста
bench/run.sh ina_log.py --duration 30 --label idle

# baseline: off → boot → idle → suspend floor
bench/run.sh sleep_power.py --scenario levels --hz 5

# один цикл сна (idle 30 с, wake 10 с, probe 5 с)
bench/run.sh sleep_power.py --scenario cycle --hz 5

# сон с включённой IVS: 3 цикла, зум-инъекция, IVS-события
bench/run.sh sleep_power.py --scenario motion

# парный baseline без IVS при том же wake_check
bench/run.sh sleep_power.py --scenario cycle --wake-check 30

# 60-мин soak с heartbeat: приёмник обязателен
docker compose -f services/events/docker-compose.yml up -d
bench/run.sh sleep_power.py --scenario soak --soak-minutes 60

# фактический сон последнего цикла (dmesg entry→exit — это resume-путь!)
cat /sys/kernel/wakeup_reasons/last_suspend_time
# ожидаемо: "<resume ~2.4> <сон ≈ wake_interval_s + 0.07>"

# окна resume-пути (не сна) в dmesg
dmesg | grep 'PM: suspend' | tail
```

Артефакты: `output/bench/power/<stamp>-<scenario>/` (`raw.csv`,
`events.log`, `summary.json`, `report.md`); подробности — `TESTBENCH.md` §8.

**2026-11-23, STM8/I2C без suspend (проверено):**

```sh
bench/run.sh sleep_power.py --scenario i2c --i2c-cycles 300 --expect-present
```

300 циклов `oko-motor sleep show` + `move zoom ±5`: 0 ошибок команд,
`0x60` отвечает, `motor.present=true`, артефакт
`output/bench/power/20261123-101015-i2c/`. Это чистый контроль для KI-080:
вне suspend шина и привод не деградируют. Прогоны `aov` с `aov_mcu=1`
наоборот дают отказ I2C3/AP (KI-080), поэтому в реестр как «работает» не
вносятся. Повтор 2026-11-24 на том же образе (после правки KI-080/KI-072)
дал 3–5 одиночных ошибок команд из 600 (`present=true` в конце, в `dmesg`
нет `rk3x`/`SCL hold`/Oops): это таймауты отдельных команд при занятом
STM8, а не отказ шины; артефакты `output/bench/power/20261124-2228*-i2c/`.
Повтор 2026-11-25 на ядре #38: 4–5 таких же одиночных ошибок на 300 циклов,
все — `sleep show` с `device reports 0.0.0` (нулевой ответ GET_STATE во время
движения мотора), `present=true` в конце, шина `i2c3m1`, SDA/SCL=1; артефакты
`output/bench/power/20261125-075350-i2c/`, `.../20261125-075624-i2c/`.

### Сон камеры: развязка USB и microSD (2026-11-26)

```sh
# тихий цикл с отвязкой microSD (recording включается отдельно)
bench/run.sh sleep_power.py --scenario aov --idle 20 --wake-interval 15 \
  --aov-wake-check 8 --aov-seconds 300 --sd-off

# USB-хост только на движение (USB остаётся отвязанным в тихом цикле)
bench/run.sh sleep_power.py --scenario aov --idle 20 --wake-interval 20 \
  --aov-wake-check 10 --aov-seconds 200 --usb-on-motion

# проверить новые ключи и состояние ожидания
curl -s -u admin:… http://192.168.52.33/api/sleep
# ожидаемо: usb_bind_timeout_ms, usb_wait ("done"/"timeout"/"idle"),
#           sd_off, sd_state, sd_reason
```

Результаты 2026-11-26 (NAND #38, `aov_mcu=0`):
`sd_off=1`, `wake_interval_s=15`, 9 пробуждений — фактический сон 15.07 с
(`last_suspend_time`), resume-путь 2.25–2.26 с, STM8 2.3.2 и `i2c3m1` на
каждом wake, новая запись после resume декодируется (320 кадров
1920×1080); `usb_on_motion=1` — HCD отвязан весь тихий прогон, resume-путь
0.20–0.21 с, restore-путь поднимает wlan0 192.168.43.1. Артефакты:
`output/bench/power/20261126-092412-aov`,
`.../20261126-094513-motion`, `.../20261126-095045-aov`. Ограничение:
`aov_mcu=1`+`aov_keep_isp=1` остаётся NO-GO (зависание в `/tmp/aiq0.lock`
после первого пробуждения, KI-072); `sd_off` не отвязывает карту при OTA,
event-clip и передаче outbox.

### Запись и защита от NAND

```sh
# без карты
curl -s 'http://<DUT_IP>/api/storage?action=unmount'
curl -s 'http://<DUT_IP>/api/record?enable=true&start=1'
# ожидается blocked и сообщение про microSD

# с картой
curl -s 'http://<DUT_IP>/api/storage?action=mount'
curl -s 'http://<DUT_IP>/api/record?enable=true&start=1'
sleep 5
curl -s 'http://<DUT_IP>/api/record?stop=1'
ls -l /mnt/sdcard/recordings
ffprobe -v error -show_entries format=duration /mnt/sdcard/recordings/*.mp4
```

При извлечении карты во время записи файл должен закрыться, а новых файлов в
`/oem` и `/userdata` быть не должно.

## 4. Правило ведения

- Строка «работает» допустима только после проверки на стенде с указанной
  прошивкой; в доказательстве — команда, лог или артефакт.
- При изменении функциональности обновляйте строку, дату в §1 и доказательство.
- Непроверенное оформляйте как «ожидает проверки» или «заблокировано», а не как
  «работает».
- Ограничения и известные дефекты не удаляйте при обновлении: заменяйте на
  актуальные.
