# Структура проекта

Репозиторий — это Luckfox Pico SDK (Rockchip RV1103/RV1106) с доработками под проект
**OKO**: нативная сборка на Debian 13, автономная загрузка с SPI NAND и поддержка
сенсора SC230AI. Драйвер шагового двигателя 28BYJ-48 и прошивка сопроцессора
на RT-Thread входят в вендорский SDK.

Активная конфигурация платы задаётся симлинком `.BoardConfig.mk`:

```
.BoardConfig.mk -> project/cfg/BoardConfig_IPC/BoardConfig-SPI_NAND-Buildroot-RV1106_Luckfox_Pico_Pro_Max-SC230AI-AOV-PROXY.mk
```

Профиль vendor proxy cycle — SPI NAND, Buildroot, Luckfox Pico Pro Max,
SC230AI (`...-SC230AI-AOV-PROXY.mk`: 1M idblock, meta в OEM, AOV DTS/ядро,
wakeup MCU). `...-SC230AI-AOV.mk` — его исторический алиас. Запасной без
AOV — `...-SC230AI.mk` (256K idblock, продуктовая разметка); тем же
симлинком переключается экспериментальный `...-IPC_FASTBOOT.mk`.
Фактическую цель проверяйте `readlink -f .BoardConfig.mk`.

## Корневые папки

| Папка | Назначение |
|---|---|
| `config/` | Извлечённые дефконфиги для быстрой настройки: `buildroot_defconfig`, `kernel_defconfig`, `dts_config`. |
| `bench/` | Утилиты тестового стенда: консоль по UART (telnet-мост ESP32 или `/dev/ttyACM*`, `uart.py`/`serial_exec.py`) и SSH-команды (`dut.py`), netboot через TFTP/NFS (`netboot.py`), прошивка SPI NAND по TFTP (`tftp_flash.py`, режим по умолчанию; раскладка читается из `output/image/.env.txt`, компоненты `idblock/uboot/env` доступны явно, перед записью idblock делается SSH-бэкап `/dev/mtdblock1` в `output/bench/backup/`, `--power-cycle` — холодный цикл питания через мост с перехватом U-Boot), питание DUT через ESP32-мост (`power.py`: `off`/`on`/`cycle`/`reset`, `recover_dut.py` — аварийное восстановление после зависшего `[sleep]`), переключение NAND/NFS через env U-Boot (`nfs_env.py`), проверка OSD по RTSP (`osd_check.py`), сквозная проверка UDP/RTP-раздачи через MediaMTX (`stream_check.py`), сквозная проверка событий и роликов (`event_check.py`), их soak (`clip_soak.py`), heartbeat сна (`heartbeat_check.py`), сквозная проверка MQTT (`mqtt_check.py`), матрица HTTP API (`api_check.py`), WebUI в headless Chromium (`ui_check.py`), проверка mDNS сырым UDP-запросом (`mdns_check.py`), soak 2BPP-рамок с контролем fd/RSS/счётчиков ядра (`rgn_boxes_check.py`), AF-метрика и CSV (`focus_check.py`), версии/прошивка контроллеров (`firmware_check.py`), выкатка бинарника в `/oem` (`deploy_divinus.py`), бюджет старта `divinus` по меткам `/dev/kmsg` и проба вендорского `fastboot_client` (`boot_probe.py`, артефакты `output/bench/boot/`), геометрия ePTZ и совмещение рамок/OSD на 0/90/180/270 (`geometry_check.py`), ночная точность YOLO по матрице `{vpss3, vi0} × {AIISP off, on}` (`yolo_night.py`), VPN WireGuard/AmneziaWG/OpenVPN (`vpn_check.py`), кадентность AOV-цикла по read-only монитору UART (`aov_cadence.py`), soak шины I2C3/STM32 EC (`ec_bus_soak.py`), 20-минутный soak двух аплинков (`uplink_soak.py`), venv. В сборке прошивки не участвует. |
| `services/` | Docker-сервисы стенда. `services/docker-compose.yml` — контейнер `oko-services`: TFTP (`output/image`), NFS-экспорт `output/srv/nfs/rootfs`, неактивные шаблоны WireGuard/AmneziaWG/OpenVPN (`conf/`), запуск — `tools/native/setup_netboot.sh`. `services/stream/` — отдельный профиль `oko-mediamtx` (MediaMTX, host-сеть): принимает RTP камеры на `5600/udp` и отдаёт RTSP/HLS/WebRTC; `services/events/` — профиль `oko-events` (FastAPI + ffmpeg, порт 8090): принимает JPEG-пачки и fMP4-ролики событий, хранит их в `output/srv/events`, транскодирует H.265 → H.264 для браузера; `services/mqtt/` — профиль `oko-mqtt` (mosquitto 2.0.23 на 1883 + рекордер на FastAPI/paho, порт 8092): брокер с паролями из env и ACL, JSON-архив событий/телеметрии в `output/srv/mqtt`; `services/converter/` — профиль `oko-converter` (FastAPI + rknn-toolkit2 2.5.0, порт 8091): принимает ONNX 640×384 и калибровочные JPEG, конвертирует в `.rknn` для rv1106, задачи и логи — в `output/srv/converter`. В сборке прошивки не участвуют. |
| `research/` | Архив внешних исследований: заметки о переносимости upstream-кода и минимальные read-only снимки upstream-файлов с провенансом. В сборке прошивки не участвует. |
| `media/` | Медиастек Rockchip: кодеки, 2D-ускорение, ISP, NPU, медиафреймворк и примеры. |
| `project/` | Скрипты сборки, конфигурации плат и прикладные приложения. Основная точка входа сборки. |
| `sysdrv/` | Системный уровень: исходники U-Boot, ядра, Buildroot, прошивка MCU и модули ядра. |
| `tools/` | Хостовые инструменты: кросс-тулчейн, утилиты упаковки и прошивки образов. |
| `output/` | Результаты сборки: готовые образы в `image/`, промежуточные артефакты в `out/`, лог `build_all.log`. В `output/srv/` — данные сервисов контейнера: NFS-экспорт `nfs/rootfs/`, секреты VPN `vpn/` и архив событий `events/` (`oko-events`, gitignore). В `output/bench/` — venv, кадры OSD-проверок, CSV/снимки фокуса в `focus/`, скриншоты WebUI `ui/`, метки старта и отчёты `boot/` (gitignore). |
| `IMAGE/` | Готовые релизные образы: папка текущего релиза с `IMAGES/`, `PATCHES/`, `DEBUG_FILES/` и `build_info.txt`. |
| `presentation/` | Материалы презентации проекта: `FUNCTIONS.md`, `SLIDES.md`, `OKO_DEVICE_PASSPORT.docx`, `OKO_FUNCTIONS.docx`, `img/`. В сборке прошивки не участвует. |
| `.kilo/` | Служебная конфигурация Kilo: команды (`command/`), skill `oko-docs` (`skills/`), планы (`plans/`), настройки (`kilo.jsonc`). Проектных агентов здесь нет. |

## Ключевые вложенные папки

### `config/`

- `buildroot_defconfig` — сохранённая конфигурация Buildroot.
- `kernel_defconfig` — сохранённая конфигурация ядра Linux.
- `dts_config` — настройки Device Tree: выбор `.dts` и связанные dts-файлы под плату.

Дефконфиги здесь — это снимки для удобной правки; рабочая сборка берёт их из
`project/cfg/` и `sysdrv/source/`.

### `media/`

Медиастек Rockchip, собирается как набор библиотек и примеров:

- `mpp` — аппаратные кодеки (кодирование/декодирование видео).
- `rga` — 2D-графика и масштабирование.
- `isp`, `iva`, `ive`, `rkpostisp` — обработка изображения с камеры и ускорение.
- `rknn2` — опциональный второй мини-рантайм RKNN 2.x (`librknnmrt2.so`, SONAME
  отделён от `librknnmrt.so` 1.6.0; см. `media/rknn2/README.md`).
- `rockit` — фреймворк построения медиапайплайнов.
- `avs`, `common_algorithm` — вспомогательные алгоритмы и панорамная сборка.
- `libdrm`, `libv4l`, `alsa-lib` — системные библиотеки вывода/ввода.
- `luckfox` — платформо-специфичная библиотека (`crypto`, `examples`).
- `samples`, `security`, `sysutils`, `cfg` — примеры, безопасность и служебные утилиты.

### `project/`

- `build.sh` — основной скрипт сборки SDK.
- `rkflash.sh` — прошивка собранного образа на плату.
- `app/` — прикладные приложения: `oko-lunch` (OKO-лаунчер
  `oko-lunch.sh`/`oko-lunch-stop.sh`, вызывается `S21appinit`), `rkipc`
  (исходники остаются в дереве как справочные, пакет собирается только для
  TB-линии), `divinus`
  (вендоренный OpenIPC-стример, единственный стример в образе), `uvc_app_tiny`,
  `rk_smart_door`, `wifi_app`, `fastboot_client`
  (демо thunder-boot медиастека, **не** Android fastboot; в образах не
  используется, цель включается только при `RK_FASTBOOT_CLIENT`),
  `component` (общие компоненты; собирается только явно добавленный
  `component/fastboot_server`, остальное — по зависимостям `rkipc`).
  Каталоги `component/rkadk`, `component/lvgl`, `component/rkfsmk` и `ipcweb`
  удалены 2026-11-25 как неиспользуемые; upstream-ссылки и отметки полезного —
  `TO_DO.md` §15.7.
- `app/divinus/` — пакет `divinus`: `source/` (вендорские `src/`, `res/`, `doc/`,
  лицензии, пин коммита и локальные патчи — `compat.c` (ABI `mmap`), `region.c`
  (`@file`-провайдер текста OSD), `wifi.c` (`/api/wifi*`, обёртка
  `/usr/bin/oko-wifi`), `hal/plus/rk_hal.c`/`rk_rgn.h`/
  `rk_rgn_pack.c`/`rk_rgn_pack.h` (RGN OSD на RV1106: canvas-обновление с
  fallback на `SetBitmap`, `SetDisplayAttr`, упаковка `ARGB1555 → BGRA5551`),
  OKO-модуль `ntp.c` (NTP-клиент WebUI) и NPU-аналитика:
  `analytics/yolo.c` (тред детекции, кольцо кадров, событие),
  `analytics/yolo_postprocess.c` (декод YOLOv5 и NMS),
  `analytics/models.c` (модели в `/userdata/models`), `hal/plus/rk_rknn.h`
  (`dlopen` `librknnmrt.so`); NV12→RGB888 считается на CPU в `yolo.c`;
  `hal/boot_mark.c`/`.h` (метки стадий старта в `/dev/kmsg` для бюджета
  «main → first_frame»); переработанный WebUI —
  `res/index.html` + `doc/WEBUI_REORG.md`; описание патчей — в `README.md`),
  `files/divinus.yaml` (фабричный
  конфиг с OSD-регионами), `Makefile` (кросс-сборка и стейджинг в
  `/oem/usr/bin` и `/oem/usr/share/divinus`), `tests/bmp_align_test.c`
  (хостовый тест выравнивания растра OSD, в сборку не входит),
  `tests/rk_rgn_pack_test.c` (хостовый тест упаковки `ARGB1555 → BGRA5551`,
  в сборку не входит),
  `tests/yolo_postprocess_test.c` (хостовый тест декода/NMS, в сборку не
  входит), `tests/shine_slots_test.c` (хостовый тест длины MP3-кадров
  `lib/shine`, в сборку не входит), `focus.c`/`focus.h` (тред AF-статистики), `focus_geom.*`,
  `focus_proto.*`, `focus_motor.*`, `focus_home.*` (фоновые job’ы
  прижатия к упору и обнуления позиции), `focus_af.*` (фоновый поиск
  автофокуса) и `focus_af_algo.*` (чистые решающие правила, общие с
  `tests/focus_af_test.c`), `flash.*` (фоновый воркер прошивки),
  `firmware_status.*` (кэш версий STM32/STM8),
  `vpn.c`/`vpn.h` (API VPN: профили, живое состояние, импорт/экспорт,
  вызовы `oko-vpn`) и `vpn_conf.c`/`vpn_conf.h` (парсер wg-quick `.conf`,
  общий с `tests/vpn_conf_test.c`),
  `tests/focus_geom_test.c`, `tests/focus_proto_test.c` и
  `tests/focus_af_test.c`. Сборка входит в общий цикл `project/app/Makefile`.
- `app/stm8-motor/` — полные исходники прошивки STM8S103F3P6 (фокус/зум,
  I2C-загрузчик, `oko-motor`, тесты). Git subtree
  `spectrespc/stm8s103_i2c_motor` на пине
  `ef106e6513afaf15db71c2cbc57628a9dfb932c3`: `src/core`, `src/hal`,
  `src/i2c`, `src/motor`, `src/boot` (boot `0x8000–0x89FF`, заголовок
  `0x8A00`, приложение `0x8A10–0x9FFF`), `src/common` (CRC/заголовок/кадры),
  `tools/mkapp.py` (+ `ihx2bin.py`, `merge_ihx.py`), `util/motorctl.c`
  (`oko-motor`), `tests/` и `Makefile.stm8` (SDCC, запускается в
  `tools/stm8-sdcc`). `Makefile` dual-mode: standalone собирает прошивку, в
  SDK — только `oko-motor`. Push/pull — `tools/stm8_push.sh` /
  `tools/stm8_pull.sh` (`app/STM8_FIRMWARE.md`).
- `app/oko-flash/` — диспетчер прошивки контроллеров (`oko-flash`): STM32 →
  `oko-ec flash`, STM8 → `oko-motor flash`; вызывается воркером `divinus`.
- `app/vpn-tools/` — вендорские `wg` (`wireguard-tools` 1.0.20260223) и `awg`
  (`amneziawg-tools` 3.1.20260812, коммит `ee0f0a9a`) из `vendor/*/src`;
  собираются app-тулчейном и кладутся в `/oem/usr/bin`. `wg-quick`/`awg-quick`
  и хуки не устанавливаются: конфигурацию применяет `/usr/bin/oko-vpn`.
  Версии и причины вендоринга — `README.md` пакета.
- `app/oko-ec/`
- `app/stm32_acpi-ec/` — полные исходники прошивки STM32 ACPI-EC
  (`spectrespc/stm32_acpi-ec`, git subtree, пин
  `41728ddaf6936d49a5fb65676ca5203dd631b4f6`): `boot/`, `app/`,
  `hal/include` + `hal/f1` + `hal/c0`, `common/` (CRC, meta, protocol v3,
  `power_fsm`), `platform/stm32f103` + `platform/stm32c0`, CMake-сборка,
  тесты и `tools/bootloader_tool`. Цели C8T6/CBT6 (F103), C011x6
  (STM32C011F6, стенд, 6 КиБ SRAM) и C031x6 (STM32C031F6, 12 КиБ SRAM):
  кнопка питания + Stop; карта пинов — `docs/hardware.md`.
  Отдельная CMake-сборка, в `./build.sh` и образ OKO не входит; отправка
  изменений — `tools/stm32_push.sh`, обновление — `tools/stm32_pull.sh`
  (`app/STM32_FIRMWARE.md`).
- `app/STM32_FIRMWARE.md` — сборка, пин и порядок push/pull для STM32.
- `app/STM8_FIRMWARE.md` — сборка, пин и порядок push/pull для STM8.
- `app/oko-ec/` — пакет `oko-ec`: `source/` (вендоренный хостовый инструмент
  `spectrespc/stm32_acpi-ec` на пине `41728ddaf6936d49a5fb65676ca5203dd631b4f6`
  — `main.c`, `crc_host.*`, `i2c_transport.*`; локальные `ec_proto.*`,
  `sensors_math.*`, `sensors.*`, `daemon.*`), `Makefile` (кросс-сборка и
  стейджинг `/oem/usr/bin/oko-ec`), `tests/sensors_math_test.c` (хостовый тест,
  в сборку не входит) и `README.md` с пином upstream и локальными патчами.
  Работает с SHT21 `0x40`, INA3221/INA226 `0x41` и STM32 ACPI-EC `0x42` на
  `/dev/i2c-3`:
  команды чтения, OTA STM32 и демон `oko-ec daemon`, который пишет
  `/tmp/oko-ec.json`, `/tmp/oko-ec.osd` и `/tmp/oko-ec.pid`.
- `app/oko-lunch/` — пакет лаунчера: `files/oko-lunch.sh` (ожидание
  `/userdata`, `insmod_ko.sh`, сеть через `oko-net` или netboot-ветка, симлинки
  WebUI, запуск `divinus` из `/userdata`) и `files/oko-lunch-stop.sh`
  (останов `divinus`/сетевого клиента с ожиданием до 10 с); `Makefile`
  стейджит оба скрипта в `/oem/usr/bin`. Перенос тела из вендорского
  `RkLunch.sh` и список удалённых веток — в `README.md` пакета.
- `cfg/BoardConfig_IPC/` — конфигурации плат (`BoardConfig-*.mk`), папка `overlay/`
  (активный профиль — `...-SC230AI-AOV.mk` с 1M idblock и meta в OEM;
  `...-SC230AI.mk` остаётся запасным без AOV/MCU).
  с оверлеями rootfs и pre/post-скрипты (`*-pre.sh`, `*-post.sh`),
  `oko-prune.list` (пути, вырезаемые из rootfs и `oem` при упаковке; применяет
  `__RUN_POST_CLEAN_FILES`). В оверлее OKO
  `overlay-luckfox-buildroot-init/`: `etc/init.d/S20oko-osd` (divinus —
  единственный стример, всегда создаёт маркер, бутстрап OSD-конфига, запуск
  демона), `etc/init.d/S21oko-ec`
  (запуск `oko-ec daemon`, opt-out `/userdata/oko-ec.disable`), `usr/bin/oko-osd`
  (телеметрия и FIFO-сообщения для OSD; реальные `T`/`BAT` из
  `/tmp/oko-ec.osd`), `usr/bin/oko-sdcard` + `lib/udev/rules.d/60-oko-sdcard.rules`
  (монтирование microSD в `/mnt/sdcard`, состояние `/run/oko-sd.state`,
  `mount`/`unmount`/`format` для `/api/storage`, lock `/run/oko-sd.lock`;
  eudev в этом образе читает только `/lib/udev/rules.d`),
  `usr/bin/oko-update` (подготовка `.okp` на microSD: манифест, sha256,
  размеры разделов, `sd_update.txt`; `stage`/`apply`/`postcheck`/`clear`,
  состояние `/run/oko-update.stage`, токен `/run/oko-update.token`),
  `etc/init.d/S20oko-update` (пост-проверка после прошивки и очистка карты),
  `etc/oko-release` (`OKO_VERSION`, синхронизируется с выпуском CHANGELOG),
  `usr/bin/oko-net` + `etc/fw_env.config` (MAC, DHCP/static в env-разделе
  U-Boot), `usr/bin/oko-wifi` + `etc/init.d/S98okowifi` (USB Wi-Fi:
  STA/SoftAP-фолбэк, скан, SD-импорт `oko-wifi.conf`; настройки
  `oko_wlan_*` в env; `S99hciinit` оставлен только для BT),
  `usr/bin/oko-route` + `etc/init.d/S97okoroute` (единый владелец
  default-маршрутов eth0/wlan0, `/etc/resolv.conf`, ARP-тюнинга и
  policy-таблиц 100/101 (`arp_ignore`/`arp_announce`, weak-host защита
  одной подсети): метрики `oko_net_metric`/`oko_wlan_metric`, failover по
  шлюзу, netboot-guard),
  `lib/dhcpcd/dhcpcd-hooks/20-oko-route` (сохраняет резолверы eth-lease для
  `oko-route`), `usr/bin/oko-vpn` (применение профилей WireGuard/AmneziaWG,
  маршруты, guard полного туннеля, autostart/watchdog; профили и состояние —
  `/userdata/vpn`), `etc/init.d/S45oko-vpn` (autostart после появления
  default route и watchdog), `etc/init.d/S41dhcpcd` (заглушка, DHCP только
  через `oko-net`) и `etc/dhcpcd.conf` (client ID по MAC, без DUID,
  `nohook resolv.conf` — resolv пишет только `oko-route`);
  `etc/init.d/S99oko-test` (маркер тестовой сборки).
- `cfg-all-items-introduction.txt` — описание всех параметров BoardConfig.
- `scripts/`, `make_meta/`, `sfc_scripts/` — вспомогательные скрипты сборки и
  упаковки метаданных/разделов.

### `sysdrv/`

- `source/uboot` — исходники загрузчика U-Boot; в `configs/luckfox_rv1106_uboot_defconfig`
  `CONFIG_ENVF_LIST` дополнен ключами `oko_update`/`oko_mac`/`oko_net_*`, чтобы
  OTA-флаг и сетевые настройки из Linux были видны U-Boot и переживали `env save`.
- `source/kernel` — исходники ядра Linux; активный DTS
  `arch/arm/boot/dts/rv1106g-luckfox-pico-pro-max-sc230ai.dts` (Pro Max +
  выключенные `&sc3336`/`&mis5001`), фрагмент `rv1106-sc230ai.config` собирает
  только `sc230ai`, фрагмент `rv1106-usb-host.config` — встроенные HID,
  USB-сеть и Bluetooth для USB-порта в host-режиме.
- `source/buildroot` — распакованное дерево Buildroot (корневая файловая
  система); в git не хранится.
- `tools/board/buildroot` — вендорская обвязка Buildroot: tarball
  `buildroot-2026.08.3.tar.gz` (sha256 в `make_tarball.sh`),
  `luckfox_pico_defconfig`, `luckfox_pico_w_defconfig`, `busybox.config`,
  `busybox_patch/` и патч-серия `patches-2026.08/` (gnutls, libv4l, dbus,
  bluez5_utils), подключаемая через `BR2_GLOBAL_PATCH_DIR`.
- `source/mcu` — прошивка сопроцессора MCU на RT-Thread (вендорская часть SDK).
  Экспериментальный OKO-борд AOV-профиля — `bsp/rockchip/rv1106-mcu/board/
  oko-wakeup-sc230ai-ADC` (SC230AI + `RT_USING_RK_AOV`, meta 0x01000000,
  ISP 0x01060000); собирается `./build.sh mcu oko-wakeup-sc230ai-ADC`
  или `tools/native/build_hpmcu.sh [board]`.
- `source/uboot/rkbin/RKBOOT/RV1106MINIALL_SPI_NAND_HPMCU.ini` — overlay
  загрузчика AOV: `LOADER1=FlashData`, `LOADER2=Hpmcu`, `LOADER3` — штатный
  SPL; `build.sh` подставляет в него путь к `rtthread.bin`. Только для
  экспериментального профиля `-AOV` (KI-072).
- `source/objs_kernel` — промежуточные объекты сборки ядра.
- `drv_ko/kmpp`, `drv_ko/rockit`, `drv_ko/wifi` — модули ядра для медиастека и Wi-Fi.
  В `drv_ko/wifi/rtl8821cu/` — USB-драйвер RTL8821CU/RTL8811CU
  (morrownr `8821cu-20210916`, GPL-2.0), собирается в `8821cu.ko`.
- `drv_ko/amneziawg` — out-of-tree модуль `amneziawg.ko` (вендорский слепок
  `amneziawg-linux-kernel-module` @ `v3.1.20261113-02`, без правок); собирается
  при `RK_ENABLE_AWG=y`, грузится по требованию из `oko-vpn`, встроенный
  `CONFIG_WIREGUARD=y` остаётся. Версия и проверка — `README.md` каталога.
- `drv_ko/insmod_ko.sh` — загрузка модулей ядра.
- `cfg/`, `tools/`, `out/` — конфигурации, вспомогательные инструменты и артефакты сборки.

### `tools/`

- `native/` — нативная среда сборки: `setup_host.sh` (apt-пакеты Debian 13,
  проверка кросс-тулчейна), `env.sh` (`PATH`, `CROSS_COMPILE`, `ARCH`, локаль),
  `smoke.sh` (отчёт `output/bench/native/smoke.log`), `setup_netboot.sh`
  (поднимает контейнер `services/` с TFTP и NFS-экспортом),
  `build_hpmcu.sh` (сборка AOV-MCU в `output/out/mcu_out/rtthread.bin`),
  `make_oko_update.sh` (пакет `.okp` для обновления из WebUI: манифест
  `oko-update.conf` + `boot.img`/`oem.img`/`rootfs.img`, несжатый tar; смещения
  и размеры читаются из `output/image/.env.txt`, поэтому tool работает и с
  раскладкой `-AOV`),
  `check_image_contents.sh` (статичная проверка `output/out/oem` и rootfs:
  обязательные файлы OKO на месте, позиций из `oko-prune.list` нет).
- `linux/toolchain/` — кросс-компилятор `arm-rockchip830-linux-uclibcgnueabihf`.
- `linux/Linux_Pack_Firmware`, `linux/Linux_Upgrade_Tool` — упаковка образов и
  прошивка по USB.
- `linux/SocToolKit` — низкоуровневые утилиты работы с SoC.
- `rknn-toolkit2/` — Docker-сборка YOLOv5n → ONNX → INT8 `.rknn` для `rv1106`:
  `Dockerfile.toolkit` (rknn-toolkit2 1.6.0), `Dockerfile.toolkit2` (2.3.2 для
  `yolo.runtime: 2`), `Dockerfile.runtime` (patchelf для `librknnmrt2.so`),
  `Dockerfile.export` (Torch/YOLOv5), `export_yolov5.sh`, `convert_rknn.sh`,
  `convert.py`; артефакты — в `output/rknn/`.
- `stm32_push.sh`, `stm32_pull.sh` — commit и `git subtree push/pull` для
  `project/app/stm32_acpi-ec` относительно remote `stm32`.
- `stm8_push.sh`, `stm8_pull.sh` — то же для `project/app/stm8-motor` и
  remote `stm8`; коммитится только этот каталог.
- `stm8-sdcc/` — отдельный Docker-образ для прошивки STM8: Debian bookworm
  (SDCC 4.2), `bschwand/STM8-SPL-SDCC` на пине
  `14b1afd61e8155bceecf78b358b225b34920f0f6`; используется только
  `project/app/stm8-motor/Makefile.stm8`, в основной builder не входит.
- `windows/` — Windows-версии утилит (`DriverAssitant`, `FactoryTool`, `SocToolKit`).

### `research/`

- `README.md` — назначение архива внешних исследований, правила оформления тем
  (разделы заметки, лимиты, провенанс, запрет сборочного участия) и индекс тем.
  В сборке прошивки папка не участвует.
- `buildroot-2026-08/` — миграция rootfs на upstream Buildroot 2026.08.3 (ветка 2026.08):
  вендорская дельта, патчи под uClibc/gcc 8, версии пакетов (`inventory.md`).
- `rockchip-npu-mainline/` — разбор mainline-драйвера NPU Rockchip
  `drivers/accel/rocket` (RK3588), его UAPI и применимости к RV1106.
  - `README.md` — вопрос, устройство драйвера, выводы для OKO, проверенные
    факты, ссылки, провенанс и порядок обновления.
  - `snapshot/` — read-only копии upstream-файлов: `rocket_Kconfig`,
    `rocket_Makefile`, `rocket_drv.c`, `rocket_registers.h`, `rocket_accel.h`,
    `index.rst` с пином `d48723711bae9b8cdc56719c448ba42fef28cbee`.
- `rgn-mpp-lifecycle/` — 2BPP overlay-регионы `RK_MPI_RGN_*` (рамки YOLO/IVS):
  вендорный жизненный цикл create/attach/`UpdateCanvas`/destroy по трём
  источникам (`test_mpi_rgn.cpp`, `rkipc/video.c`, заголовки `rk_mpi_rgn.h`)
  и применимость к OKO; разбирается дефект пересоздания региона на лету
  (KI-063) и вопрос живой смены `ivs.boxes`.
- `rkadk-guide/` — вендорский `Rockchip RKADK Development Guide` (EN, 152 с.,
  2024-01-08): API записи/фото/стриминга, RTSP/RTMP, storage, OSD/watermark,
  параметры/INI и examples; разбор, что из этого применимо к `divinus`, а что
  не переносится (AOV — отдельный гайд). Снимок PDF — в `snapshot/`.
- `rv1106-aov/` — внешние материалы по AOV, PMU/MCU и I2C RV1106: проект
  `dehai168` (deep suspend, FE-PHY, PMU-таймер; снимок worklog, AOV guide,
  `aov_service`/network/storage/media/record/OSD/fMP4/RKNN/IVS и скриптов),
  Luckfox #10/#99 (HPMCU/LPMCU, JTAG, `mcutool`), `luyi1888/rv1106-mcu`,
  заметки по SCR1/RK3566, TRM V0.3 и даташиты Rev 1.8/2.0 (домены питания,
  PMU/MCU/I2C, order info G2/G3), rkbin release notes, Rockchip I2C guide, `Rockchip-Docs`
  (pinctrl RV1106, IO-domain, power, camera 5.10, RGA) и X5 SC230AI
  (sync/FPS/HDR/gain); снимок `mcutool.c`, OpenOCD-конфигов и
  RK3566-примеров с провенансом; что переносимо в OKO, а что осталось
  неподтверждённой гипотезой.

## Корневые файлы

- `build.sh`, `rkflash.sh` — симлинки на `project/build.sh` и `project/rkflash.sh`.
- `AGENTS.md` — правила агента `code`: карта документации, делегирование, инструменты.
- `README_RU.md` — русскоязычная точка входа OKO-форка: быстрый старт, сборка, ссылки.
- `FEATURES.md` — точка входа в описание функционала: паспорт платформы,
  индекс по файлам статусов проверки и краткие команды проверки.
- `FEATURES_VERIFIED.md` — подтверждённые функции и возможности: видео и
  стриминг, сеть, телеметрия `oko-ec`, WebUI/API, microSD.
- `FEATURES_UNVERIFIED.md` — ограниченные и заблокированные возможности,
  непроверенные комбинации потоков, датчиков и microSD.
- `STRUCTURE.md`, `INIT_ORDER.md`, `TESTBENCH.md` — документация проекта: структура
  репозитория, порядок инициализации, параметры тестового стенда.
- `VERIFIED_FUNCTIONS.md` — реестр проверенных на стенде функций: статус,
  доказательство, ограничения и команды воспроизведения.
- `KNOWN_ISSUES.md` — известные ошибки и ограничения с обходами: NPU/YOLO,
  RGA, OSD, IVS, прошивка, безопасность и инструменты.
- `TO_DO.md` — план работ по фокусу/автофокусу (STM8), видеоаналитике на NPU
  и переносу полезного из вендорского `fastboot_client.c`:
  состав этапов §1–§15 (включая каталог остатков вендорского кода и аудит
  ядра), статус выполнения и открытые пункты (дата 2026-11-25).
- `CHANGELOG.md` — история изменений OKO-форка (Keep a Changelog + SemVer).
- `README.md` / `README_CN.md` — документация SDK (EN/CN).
- `UPDATE_LOG.md` / `UPDATE_LOG_CN.md` — журнал изменений SDK (EN/CN).

## Служебные папки

- `.kilo/` — конфигурация Kilo: `command/` (команды `/bench`, `/docs-check`),
  `skills/oko-docs/`, `plans/`, `kilo.jsonc`; к сборке не относится. Проектные агенты
  `.kilo/agent/*.md` не создаются.
- `.git/` — служебные данные Git, в описании структуры не рассматривается.

## Примечания

- `IMAGE/` содержит только актуальную релизную сборку
  `SC230AI_SPI_NAND_BUILDROOT_RV1106_LUCKFOX_PICO_PRO_MAX_..._RELEASE_TEST`
  под активную конфигурацию (RV1106 Pro Max + SC230AI). Устаревший артефакт
  RV1103 Pico Mini удалён 2026-11-08.
- Каталоги `out/`, `build/`, `objs_kernel/` — артефакты сборки, их внутреннее
  содержимое намеренно не детализируется.