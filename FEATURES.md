# Поддерживаемый функционал OKO

Точка входа в описание возможностей прошивки OKO для Luckfox Pico Pro Max
(RV1106G3, SPI NAND, Buildroot) с сенсором SC230AI: паспорт платформы, индекс по
файлам статусов проверки и краткие команды проверки.

Статус на 2026-11-21. Пометки: **работает** — проверено на стенде;
**ограничено** — работает с оговоркой; **заблокировано** — отказ с причиной.

| Файл | Содержание |
|---|---|
| `FEATURES_VERIFIED.md` | только подтверждённые функции и возможности (**работает**) |
| `FEATURES_UNVERIFIED.md` | проверенные не полностью (**ограничено**) и непроверенные или заблокированные (**заблокировано**) |
| `VERIFIED_FUNCTIONS.md` | подробные доказательства, ограничения и команды воспроизведения |
| `project/app/divinus/source/doc/README.md` | результаты гейтов медиастека |

## Русский

### Паспорт платформы

| Параметр | Значение |
|---|---|
| Плата / SoC | Luckfox Pico Pro Max, Rockchip RV1106G3 (Cortex-A7 + NPU 1 Топс + ISP; QFN128, SIP 2 Гбит DDR3L) — [Datasheet Rev 2.0](https://rockchip.fr/RV1106%20datasheet%20V2.0.pdf) |
| ОЗУ | 256 МБ DDR3L в корпусе SoC (SIP `RV1106G3`) — отдельно от 256 МБ SPI NAND |
| Сенсор | SC230AI, режимы 1080p30 и 480p120 |
| Загрузка | SPI NAND 256 МБ, U-Boot → ядро 5.10.160 → busybox init |
| Корневая ФС | Buildroot |
| Разделы | `env` 256K, `idblock` 256K, `uboot` 512K, `boot` 6M, `oem` 40M, `userdata` 40M, `rootfs` 168M |
| Активный DTS | `rv1106g-luckfox-pico-pro-max-sc230ai.dts` |
| USB | host-only (`dr_mode = "host"`): хаб и устройства за ним; встроенные HID, USB-сеть (RNDIS/CDC/ASIX/Realtek), Bluetooth (`btusb` + bluez `bluetoothctl`); gadget/adb недоступны (KI-057) |
| Медиастек | `divinus` (OpenIPC), H.265/H.264, JPEG, RTSP, WebUI |
| NPU-стек | драйвер `rknpu` 0.9.8 (`20240828`, non-IOMMU), мини-рантайм `librknnmrt.so` 1.6.0; второй `librknnmrt2.so` **2.5.0** (`yolo.runtime: 2`) для YOLOv5/YOLO11 RKOPT, RGA-конверсия NV12→RGB888 по fd (`yolo.convert: rga`), рамки детекции на видеопотоке (`yolo.boxes`, 2BPP RGN 12, два цвета), отдельные рамки движения/OD (`ivs.boxes`, RGN 13, слой 5) и ролики событий pre/post (`record_clip`, fMP4 → `services/events`) |
| Сборка | нативная на Debian 13 (`tools/native/setup_host.sh`, `./build.sh firmware`), результат — `output/image/update.img` |

### Как проверить

```sh
# матрица API и WebUI на стенде
bench/run.sh api_check.py
bench/run.sh ui_check.py            # нужен Playwright + Chromium
bench/run.sh live_video_check.py --mode rc --cycles 100 --no-substream
bench/run.sh live_video_check.py --mode res --cycles 200

# состав образа: обязательные файлы на месте, вырезанных нет
tools/native/check_image_contents.sh

# помощь фокусировке и прошивка контроллеров
bench/run.sh focus_check.py --enable --seconds 20 --snapshot
bench/run.sh firmware_check.py --negative

# статус платы
curl -u admin:oko-change-me http://192.168.99.188/api/status

# MQTT: брокер + рекордер и сквозная проверка камеры
bench/run.sh mqtt_check.py

# USB: роль порта, хаб и устройства за ним (нужен OTG-переходник + питание 5 В)
bench/run.sh dut.py --host 192.168.99.188 'cat /proc/device-tree/usbdrd/usb@ffb00000/dr_mode; lsusb'
```

Полный набор команд — `TESTBENCH.md` §8 и `VERIFIED_FUNCTIONS.md` §3; процедура
прошивки и адреса стенда — `TESTBENCH.md`.

### Общие примечания

- Открытые дефекты, ограничения и обходы — `KNOWN_ISSUES.md`.
- `/userdata` после переразметки — UBIFS-том `ubi5_0` около 29 МиБ (свободно
  ~28 МиБ): квота загрузки 3 МиБ на модель достижима, помещается несколько
  моделей. Раздел `userdata` расширен с 10 до 40 МБ за счёт `rootfs`
  (198→168 МБ); прошивка — только полным `update.img`.
- Живая перенастройка энкодера: `/api/mp4` и `/api/substream` меняют
  `fps`/`gop`/`bitrate`/`mode` через `GetChnAttr → SetChnAttr` + IDR без
  пересоздания канала и обрыва RTSP (`applied:live`); при
  `[venc] resolution_mode: live` так же меняется `width/height`
  (`applied:live-resize`, RGN `SetAttr`, IDR). `codec`, `profile` и `enable`
  применяются graceful-рестартом приложения (`applied:restart`), потому что
  частичный destroy/recreate VENC ломает RGN-привязку (KI-083).
- WebUI/API (2027-01-01, идеи `majestic-webui`): `/api/storage` отдаёт
  вердикт microSD `health` (`ok/readonly/unmounted/unreadable/unformatted/
  absent`), `probe` (запись temp-файла только при `?probe=1`),
  `fs_errors` из `dmesg` для нездоровых состояний; `oko-sdcard format`
  проверяет метку записью/чтением (`verify-failed`), а `mount` различает
  `unformatted`/`mount-failed`. `/api/status` печатает `null` вместо
  отсутствующих `temp`/`sd_*`, `/api/recordings` — `camera_time` камеры,
  `/api/log` — inline-журнал для карточки «Системный журнал»; apply-эндпоинты
  сообщают `restart_required`. WebUI помечает устаревшие чтения, различает
  ошибку/пусто/таймаут Wi-Fi scan, помнит выбор и авто-понижение транспорта
  превью (`localStorage`), показывает баннер прошивки и предупреждает о пустом
  DNS. Проверено на стенде: `api_check.py` 181/0, `ui_check.py` зелёный,
  remount `ro` даёт `health:readonly, blocked:true` и возврат в `ok` после
  `rw`. Коллизия `libblkid` исправлена в `project/build.sh`
  (`__FIX_OKO_LIBBLKID`: eudev-пакет util-linux 2.37.2 перезаписывал
  buildroot-овский `libblkid` 2.41.5 без `blkid_wipe_all`, нужного
  `libfdisk`/`sfdisk`); 2027-01-01 `format` FAT32, метка `OKO`, лестница
  `OKO_SD_VERIFY_LADDER=1` (4/8/16/32/64 МиБ), unmount/mount, запись и архив
  на отформатированной карте проверены end-to-end через API.
- Ручная правка YAML санитизируется при старте: HDR откатывается,
  `osd.scope=all` приводится к `main`.
- Шрифт OSD — ASCII без кириллицы; текст OSD пишется латиницей.
- Полный `update.img` перезаписывает `env.img`: MAC восстанавливается из serial,
  статические настройки нужно задать заново. Покомпонентная прошивка
  `oem`/`rootfs` env не трогает.
- I2C3-M1 работает на 100 кГц — это требование SHT21/INA3221/STM32 EC.
- Фабричные учётные данные — `admin` / `oko-change-me`; пароль нужно сменить до
  подключения камеры к недоверенной сети (см. `TESTBENCH.md` §6).
- WebUI входит через `/login` (in-memory cookie-сессия `oko_session`, HttpOnly,
  SameSite=Strict, idle 12 ч, absolute 24 ч, максимум 8; при рестарте приложения
  и смене пароля сессии теряются), выход — `POST /logout`; HTTP Basic для
  API/RTSP/ONVIF сохранён. HTTPS не поддерживается, пароли хранятся в
  `divinus.yaml` открытым текстом (KI-029). Пароли RTSP/ONVIF/WebUI не читаются
  через API.
- Конфиг, который не разбирается при старте, откатывается из
  `divinus.yaml.bak` (один раз); импорт из WebUI сохраняет предыдущий файл как
  `.bak`.
- Статика отдаётся только с `/mnt/sdcard/`; для файлов вне карты сервер
  возвращает 404 (раньше отдавал любой абсолютный путь).
- В `divinus` нельзя использовать макросы ctype (`isalnum`, `isspace`):
  `compat.c` определяет `__ctype_b` и перекрывает таблицу uClibc — процесс
  падает. Проверки символов делаются ASCII-сравнениями.
- Сеть: eth0 и wlan0 (STA) — равноправные аплинки, оба могут быть подняты
  одновременно. Приоритет задаётся метриками `oko_net_metric` (по умолчанию
  100) и `oko_wlan_metric` (600) в env; `S97okoroute` держит по одному
  default на аплинк, переключает трафик при недоступности шлюза (3 отказа →
  metric+10000, 2 успеха → возврат) и единолично пишет `/etc/resolv.conf`
  (DNS обоих линков, порядок по метрикам). SoftAP — управляющая сеть
  **WPA2-PSK** с заводским паролем `ybrjveytljdthzq`, пока `oko_wlan_ap_psk`
  не задан (сменить — KI-030); не аплинк; при `root=/dev/nfs` eth-маршрут и
  resolv не трогаются. Равные
  метрики разводятся (Wi-Fi получает +1), потому что ядро хранит один default
  на metric. VPN-туннель при failover переподнимается на новом аплинке;
  per-VPN pin по интерфейсу не поддерживается.
- Сеть: если eth0 и wlan0 подключены к одной подсети, `oko-route` включает
  weak-host защиту — `arp_ignore=1`/`arp_announce=2`, loose `rp_filter` при
  строгом значении, per-interface таблицы 100/101 с правилами
  `from <ip>/32`/`iif <if>`. Пересборка только по смене штампа адрес/шлюз;
  чужие занятые приоритеты обходятся выбором свободного. Состояние отдаётся
  в `/api/network` (`multihome`, `arp_tuning`, `policy_tables`, `eth_addr`,
  `wlan_addr`) и показывается в WebUI. Стенд 2026-11-12: eth0 `.33/24` +
  wlan0 `.44/24` в одной подсети — параллельный ping 20/20 на каждый адрес,
  ARP 1 IP = 1 MAC, HTTP/RTSP 200 на обоих адресах, static+static 10/10,
  failover и возврат, 3 цикла link down/up (`FEATURES_VERIFIED.md`).
- mDNS: `divinus` публикует `oko-<4 hex MAC eth0>.local` встроенным
  `tinysvcmdns` без Avahi; A-записи — по всем не-loopback IPv4 (до трёх),
  набор сверяется раз в 10 с, запуск отложен до появления адреса (старт
  раньше DHCP). Управление — `[mdns] enable` (по умолчанию `true`),
  `GET/POST /api/mdns`, WebUI **Сеть → mDNS**; discovery работает на
  интерфейсе multicast-маршрута, SoftAP и VPN не обслуживаются (KI-067).
  Service-записей (`_http._tcp`, `_rtsp._tcp`) нет.
- MQTT: JSON-публикатор MQTT 3.1.1 в `divinus` (`mqtt.c`/`mqtt_post.c`) —
  события motion/yolo/clip/heartbeat в `oko/<id>/event` (QoS1), снимок
  `oko-ec` в `oko/<id>/telemetry` (QoS0 retained, `available`/`age` для
  устаревшего файла) и retained-статус `oko/<id>/status` + LWT
  `online:false`; `id` по умолчанию — `oko-<4 hex MAC>`. Управление —
  секция `[mqtt]`, `GET/POST /api/mqtt`, WebUI **Events → MQTT (события,
  телеметрия)**; `enable` стартует/останавливает поток без рестарта и без
  обрыва потока, отправка не блокирует аналитику (очередь 64 JSON, PUBACK
  ждёт только mqtt-поток). Стендовый профиль `services/mqtt` — mosquitto с
  паролем и рекордер с HTTP-API на 8092. Статус —
  `FEATURES_VERIFIED.md`; ограничения (нет TLS и входящих команд, потеря
  событий при suspend, пароль в yaml открытым текстом) —
  `FEATURES_UNVERIFIED.md`.
- VPN: WireGuard (`type=wg`, встроенный модуль ядра), AmneziaWG (`type=awg`,
  out-of-tree `amneziawg.ko`, `RK_ENABLE_AWG=y`) и OpenVPN-клиент (`type=ovpn`,
  пакет `openvpn 2.5.7` + `CONFIG_TUN=y`) применяются своим POSIX-хелпером
  `/usr/bin/oko-vpn`; `wg-quick`/`awg-quick` и скриптовые хуки не используются.
  Профили — `/userdata/vpn/*.conf` (chmod 600), по одному на интерфейс
  (`wg0`, `awg0`, `tun0`), autostart — `S45oko-vpn` + watchdog. OpenVPN
  клиентский: `dev tap`, `plugin`, `management`, внешние скрипты и
  `auth-user-pass <файл>` отклоняются; `auth-user-pass` через WebUI
  сохраняется в `/userdata/vpn/<name>.pass` (0600) и не отдаётся API.
  `redirect-gateway` принудительно получает `def1`; `AllowedIPs` дают
  split-tunnel, для `0.0.0.0/0`/`::/0` (и OpenVPN full tunnel) включается
  guard с откатом default route через 15 с. Приватные ключи не отдаются в
  `GET /api/vpn`; `GET /api/vpn/export` скачивает файл целиком (как
  `/api/log`). Статус проверки — в `FEATURES_VERIFIED.md` (WG/OpenVPN) и
  `FEATURES_UNVERIFIED.md` (AWG).
- Ограничения и непроверенные комбинации потоков, YOLO, датчиков и microSD
  собраны в `FEATURES_UNVERIFIED.md`.
- USB-порт закреплён в host-режиме (`dr_mode = "host"`): хаб и устройства за
  ним работают без переключения ролей, gadget (`usb0`/RNDIS) и adb при этом
  недоступны (`S50usbdevice` и `S99usb0config` сами выходят по `dr_mode`).
  VBUS 5 В SoC не управляет — хаб и устройства питаются от платы или внешнего
  источника. Стенд 2026-11-11: после прошивки по TFTP плата загрузилась с
  `root=ubi0:rootfs`, `dr_mode = "host"`, хаб `1a40:0101` и `0bda:c811` за ним
  видны в `lsusb` без ручного `otg_mode`; UDC отсутствует, `usb0`/adbd не
  запускаются. HID-устройство, USB-сеть и BT-донгл за хабом не подключались.
  Прошивка по умолчанию — TFTP (`TESTBENCH.md` §7-TFTP). Статусы —
  `FEATURES_UNVERIFIED.md`, ограничения — `KNOWN_ISSUES.md`
  (KI-054, KI-057), команды — `TESTBENCH.md` §8.
- Часовой пояс: набор зон buildroot в `/usr/share/zoneinfo/uclibc`, `/etc/TZ` —
  относительный симлинк на выбранную зону; управление — `/api/time` (`tz=`),
  ключ `[system] tz` и WebUI «Синхронизация времени» (рядом с NTP показан
  текущий пояс `tz_current`), при загрузке применяет `S20okotz`; RTC хранится
  в UTC (`S99rtcinit`), поэтому смена пояса не сдвигает время при перезагрузке.
  Статус проверки — `FEATURES_VERIFIED.md`.
- Обновление ПО из WebUI: пакет `.okp` (манифест + `boot`/`oem`/`rootfs`)
  готовится на microSD (`/api/update*`, `/usr/bin/oko-update`), прошивку
  выполняет U-Boot `sd_update` после `confirm=APPLY` и перезагрузки;
  пост-проверка — `S20oko-update`. Статус — **не проверено** на стенде
  (гейтовые эксперименты не выполнены), см. `FEATURES_UNVERIFIED.md`.
- Помощь фокусировке, STM8/STM32, WebUI и прочие подтверждённые функции —
  в `FEATURES_VERIFIED.md`; ограничения — в `FEATURES_UNVERIFIED.md`; открытые
  дефекты и обходы — в `KNOWN_ISSUES.md`.

## English

Entry point for OKO capabilities on the Luckfox Pico Pro Max (RV1106G3, SPI NAND,
Buildroot) with the SC230AI sensor: platform passport, an index of the
verification-status files and short verification commands.

Status as of 2026-11-21. Markers: **works**, **limited**, **blocked**.

| File | Content |
|---|---|
| `FEATURES_VERIFIED.md` | confirmed features only (**works**) |
| `FEATURES_UNVERIFIED.md` | partially verified (**limited**) and unverified or blocked (**blocked**) features |
| `VERIFIED_FUNCTIONS.md` | detailed evidence, limitations and reproduction commands |
| `project/app/divinus/source/doc/README.md` | media stack gate results |

Platform: Luckfox Pico Pro Max (Rockchip RV1106G3: QFN128, SIP 2 Gb DDR3L =
256 MB RAM, 1 TOPS NPU), SC230AI, 256 MB SPI NAND, Buildroot, kernel 5.10.160;
datasheet: [RV1106 Datasheet Rev 2.0](https://rockchip.fr/RV1106%20datasheet%20V2.0.pdf).
Partitions: `env` 256K, `idblock` 256K, `uboot` 512K, `boot` 6M,
`oem` 40M, `userdata` 40M, `rootfs` 168M. Active DTS:
`rv1106g-luckfox-pico-pro-max-sc230ai.dts`. Media stack: `divinus` (OpenIPC),
H.265/H.264, JPEG, RTSP, WebUI; `/api/mp4` and `/api/substream` apply
FPS/GOP/bitrate/RC-mode live through `GetChnAttr → SetChnAttr` plus an IDR
(`applied:live`); with `[venc] resolution_mode: live` the same applies to
`width/height` (`applied:live-resize`, RGN `SetAttr`, IDR), while codec,
profile and enable use a graceful application restart (`applied:restart`),
because a partial VENC destroy/recreate invalidates the RGN mapping (KI-083). NPU stack: `rknpu` driver 0.9.8 (`20240828`,
non-IOMMU) with the `librknnmrt.so` 1.6.0 mini-runtime and an optional second
`librknnmrt2.so` **2.5.0** (`yolo.runtime: 2`, YOLOv5 and YOLO11 RKOPT), optional RGA NV12→RGB888
over dma-buf fds (`yolo.convert: rga`) and detection boxes on the stream
(`yolo.boxes`, 2BPP RGN 12, two colours), separate motion/OD boxes (`ivs.boxes`, RGN 13, layer 5). Build: native on Debian 13
(`./build.sh firmware`), output `output/image/update.img`.

Software update from the WebUI stages a `.okp` package (manifest + `boot`,
`oem`, `rootfs`) on the microSD card (`/api/update*`, `/usr/bin/oko-update`);
U-Boot `sd_update` flashes after `confirm=APPLY` and a reboot, and
`S20oko-update` records the result. It is **unverified** on the bench (the gating
experiments were not run); see `FEATURES_UNVERIFIED.md`. Shared notes: see the
Russian section above; open defects are in `KNOWN_ISSUES.md`, and unverified stream combinations, YOLO, sensors and
microSD limits are in `FEATURES_UNVERIFIED.md`. A real STM32 update (CBT6,
WebUI `app-1.0.1.bin` → rollback `app-1.0.0.bin`, dotted `1.0.0` in
`/api/firmware`) is verified; since 2026-11-13 the bench EC is an
STM32C011F6P6 (proto v3, 20 KiB application slot), and the host STM32
size gate matches that slot. Flashing procedure and bench addresses are in
`TESTBENCH.md`; evidence is in `VERIFIED_FUNCTIONS.md`.

MQTT: a JSON-only MQTT 3.1.1 publisher in `divinus` (`mqtt.c`/`mqtt_post.c`)
sends motion/yolo/clip/heartbeat events to `oko/<id>/event` (QoS1), the
`oko-ec` snapshot to `oko/<id>/telemetry` (QoS0 retained, `available`/`age`
for a stale file) and the retained `oko/<id>/status` plus the `online:false`
LWT; `id` defaults to `oko-<4 hex MAC>`. Control: the `[mqtt]` section,
`GET/POST /api/mqtt`, WebUI **Events → MQTT (events, telemetry)**; `enable`
starts/stops the thread without a restart or a stream interruption, and
publishing never blocks analytics (64-message queue, only the MQTT thread
waits for PUBACK). The bench profile `services/mqtt` is mosquitto with a
password file plus a recorder HTTP API on 8092. Status is in
`FEATURES_VERIFIED.md`; limits (no TLS or inbound commands, events lost
during suspend, plaintext password in the yaml) are in
`FEATURES_UNVERIFIED.md`.

Ethernet and a Wi-Fi station (`eth0`, `wlan0`) are peer uplinks and can be up
at the same time. Their priority is set by `oko_net_metric` (default 100) and
`oko_wlan_metric` (600) in the U-Boot env; `S97okoroute` keeps one default
route per uplink, moves traffic when a gateway stops answering (three failures
→ metric+10000, two successes → restore) and is the only writer of
`/etc/resolv.conf` (resolvers of both links, ordered by metric). The SoftAP is
a **WPA2-PSK** management network protected by the factory password
`ybrjveytljdthzq` while `oko_wlan_ap_psk` is unset (change it — KI-030), not
an uplink; under `root=/dev/nfs` the eth route and
resolv are left untouched. Equal metrics are separated (Wi-Fi gets +1) because
the kernel stores one default per metric. A VPN tunnel is re-established on the
new uplink after a failover; per-VPN interface pinning is not supported.

mDNS is served by the built-in `tinysvcmdns` (no avahi): the camera publishes
`oko-<last four hex of the eth0 MAC>.local` with A records for every
non-loopback IPv4 address (up to three). Publication waits for the first
address (`divinus` starts before DHCP) and the set is reconciled every 10 s.
`[mdns] enable` defaults to `true`; `GET/POST /api/mdns` and the WebUI
**Network → mDNS discovery** control it. Discovery works on the
multicast-route interface only — the SoftAP subnet and VPN tunnels are not
served, and there are no service records (KI-067).

The USB port is pinned to host mode (`dr_mode = "host"`): a hub and its devices
work without role switching, while the gadget (`usb0`/RNDIS) and adb are
unavailable (`S50usbdevice` and `S99usb0config` exit on `dr_mode`). The SoC does
not control VBUS 5 V, so the hub and its devices are powered by the board or an
external supply. Bench 2026-11-11: after flashing over TFTP the board boots with
`root=ubi0:rootfs`, `dr_mode = "host"`, and the hub `1a40:0101` plus the
`0bda:c811` behind it appear in `lsusb` without a manual `otg_mode`; there is no
UDC and neither `usb0` nor adbd starts. A HID device, USB networking and a BT
dongle were not attached. TFTP is the default flashing mode
(`TESTBENCH.md` §7-TFTP). Status —
`FEATURES_UNVERIFIED.md`, limits — `KNOWN_ISSUES.md` (KI-054, KI-057),
commands — `TESTBENCH.md` §8.