# Порядок инициализации прошивки

Документ описывает полную цепочку запуска прошивки Luckfox Pico Pro Max (RV1106):
BootROM → U-Boot → ядро Linux → busybox init → init-скрипты → загрузка модулей ядра →
запуск приложения `divinus`, а также зависимости между разделами, модулями и сервисами.

Продуктовая конфигурация задаётся симлинком `.BoardConfig.mk` →
`project/cfg/BoardConfig_IPC/BoardConfig-SPI_NAND-Buildroot-RV1106_Luckfox_Pico_Pro_Max-SC230AI.mk`;
тем же симлинком переключаются экспериментальные профили (§1.1, §1.2), поэтому
фактическую цель проверяйте `readlink -f .BoardConfig.mk`.

Канонический источник порядка — исходные скрипты и сборочные файлы. Каталог
`output/out/` — это артефакт последней сборки; он может устареть и используется только
для сверки фактического набора файлов.

Сборка прошивки в форке OKO выполняется нативно на хосте Debian 13
(без контейнера): `tools/native/setup_host.sh` ставит зависимости, затем
`source tools/native/env.sh` и `./build.sh`. `env.sh` добавляет кросс-тулчейн
и `sbin` в `PATH`, задаёт `CROSS_COMPILE`/`ARCH` и локаль `C.UTF-8`. Команды
выполняются в корне репозитория; артефакты — в `output/image/`. Быстрый старт
и зависимости — в `README_RU.md`.

## 1. Активная конфигурация и пути загрузки

| Параметр | Значение | Комментарий |
|---|---|---|
| `RK_CHIP` | `rv1106` | RV1106 (Cortex-A7 + NPU 1 Топс + ISP); на плате Pico Max — RV1106G3 (SIP 2 Гбит DDR3L) |
| `RK_APP_TYPE` | `RKIPC_RV1106` | тип приложения SDK; сборка `rkipc` отключена, лаунчер — `oko-lunch.sh` |
| `RK_BOOT_MEDIUM` | `spi_nand` | загрузка с SPI NAND |
| `RK_KERNEL_DTS` | `rv1106g-luckfox-pico-pro-max-sc230ai.dts` | device tree активной платы; `&sc3336`/`&mis5001` выключены |
| I2C3-M1 | `okay`, `100000` Гц, `pinctrl-0 = <&i2c3m1_xfer>` | включён в `rv1106g-luckfox-pico-pro-max-sc230ai.dts`; выводы `GPIO1_D2`/`GPIO1_D3`, узел `/dev/i2c-3` |
| `RK_UBOOT_DEFCONFIG` | `luckfox_rv1106_uboot_defconfig` | конфигурация U-Boot |
| `RK_UBOOT_DEFCONFIG_FRAGMENT` | `rk-sfc.config` | поддержка SPI flash controller |
| `RK_KERNEL_DEFCONFIG` | `luckfox_rv1106_linux_defconfig` | базовая конфигурация ядра |
| `RK_KERNEL_DEFCONFIG_FRAGMENT` | `rv1106-netboot.config rv1106-sc230ai.config rv1106-usb-host.config rv1106-pmu-timeout.config` | netboot (IP_PNP/ROOT_NFS) + `CONFIG_VIDEO_SC230AI=m`; SC3336/IMX415/MIS5001/MIA1321 явно выключены; usb-host — встроенные HID/USB-net/Bluetooth для host-порта (`dr_mode = "host"`) |
| `RK_BOOTARGS_CMA_SIZE` | `66M` | в cmdline попадает как `rk_dma_heap_cma=66M` |
| `RK_CAMERA_SENSOR_IQFILES` | `sc230ai_CMK-OT2115-PC1_30IRC-F16.json` | IQ-файл сенсора |
| `RK_ENABLE_WIFI` | `y` | WiFi-модули собираются и копируются в `/oem/usr/ko` |
| `RK_POST_BUILD_SCRIPT` | **не задан** | init-скрипты не переписываются пост-скриптом |

Используется автономная загрузка из SPI NAND: ядро и корневая ФС находятся
во flash, `oem` и `userdata` монтируются из соответствующих UBI-разделов.
Текущая таблица (`RK_PARTITION_CMD_IN_ENV`):
`256K(env),256K@256K(idblock),512K(uboot),6M(boot),40M(oem),40M(userdata),
168M(rootfs)`. После прошивки том `ubi5_0` (`/userdata`) — около 29 МиБ;
`rootfs` (168 МБ) при образе ~54 МиБ оставляет запас на обновления.
Сетевые сервисы хоста для загрузки не используются.

После того как корневая ФС смонтирована и запущен busybox init, инициализация
выполняется по разделам 3–7.

### 1.1 Экспериментальная thunder-boot (wakeup-IPC) линия

Отдельная сборка для MCU-порта `battery_ipc_demo_v10-SC230AI-ADC`; активный
BoardConfig переключается симлинком `.BoardConfig.mk` на
`BoardConfig-SPI_NAND-Busybox-RV1106_Luckfox_Pico_Pro_Max-SC230AI-IPC_FASTBOOT.mk`.
Продуктовые параметры выше при этом не действуют.

| Параметр | Значение | Комментарий |
|---|---|---|
| `RK_APP_TYPE` | `RKIPC_RV1106_WAKEUP_IPC` | единственный тип, для которого `project/app/Makefile` собирает vendor `rkipc` |
| `RK_KERNEL_DTS` | `rv1106g-luckfox-pico-pro-max-sc230ai-fastboot.dts` | SC230AI на i2c4 (0x32) + `rockchip,amp-shared`, TB-разметка DDR |
| `RK_KERNEL_DEFCONFIG` | `luckfox_rv1106_linux_tb_defconfig` | TB-ядро: ISP/CIF/RGA/SFC built-in |
| `RK_KERNEL_DEFCONFIG_FRAGMENT` | `luckfox_rv1106-tb.config rv1106-smart-door.config rv1106-nand.config rv1106-sc230ai.config rv1106-pmu-timeout.config` | последний включает `CONFIG_SUSPEND` + `CONFIG_RV1106_PMU_WAKEUP_TIMEOUT`; `CONFIG_RV1106_HPMCU_FAST_WAKEUP` намеренно выключен |
| `RK_UBOOT_DEFCONFIG` | `luckfox_rv1106_spi_nand_tb_defconfig` | SPL грузит `Hpmcu` из idblock |
| `RK_UBOOT_RKBIN_MCU_CFG` | `battery_ipc_demo_v10-SC230AI-ADC` | `build_uboot()` собирает MCU и подставляет его как `Hpmcu=` в `RV1106MINIALL_SPI_NAND_TB.ini` |
| `RK_CAMERA_SENSOR_IQFILES` | `sc230ai_CMK-OT2115-PC1_30IRC-F16.bin` | IQ bin едет в `meta`; json для `librkaiq` ставит post-скрипт |
| `RK_POST_BUILD_SCRIPT` | `oko-rv1106-tb-sc230ai-wakeup-post.sh` | rcS запускает `rkipc` после `insmod_ko.sh`, prune Wi-Fi/демо, strip, `RK_SKIP_OKO_PRUNE=y` |
| `RK_BOOTARGS_CMA_SIZE` | `32M` | TB-раскладка DDR |

Разметка TB-линии: `256K(env),1M@256K(idblock),512K(uboot),2M(meta),32M(boot),
20M(userdata)`. `boot` — FIT (`fdt` + gzip `Image` + gzip `erofs`), который
SPL/SFC разворачивает в `ramdisk_r` (0x1790000, 20 МБ); сжатый образ обязан
влезть в `ramdisk_c` (0x2b90000, 16 МБ), а erofs — в 20 МБ. `meta`
загружается в 0x800000, ISP-буфер MCU/Linux — 0x860000 + 0xf30000.

Отличие boot-цепочки: до Linux SPL стартует MCU (`rtthread.bin` из idblock),
MCU инициализирует SC230AI/ISP, делает fast-AE, переводит сенсор в 1920x1080,
отправляет `MCU_STATUS_DONE` (0xdeadbeef) через mailbox и паркуется; ядро по
`rockchip_thunderboot_service` сбрасывает MCU, освобождает его DDR и
продолжает загрузку. AP-политика сна (`video/aov_sleep.c`) при простое
программирует `PMU_WAKEUP_TIMEOUT_CNT` (0xff300048) и пишет `mem` в
`/sys/power/state`; пробуждение — по PMU timeout, MCU в нём не участвует.

Референс порядка старта для TB-линии — `project/app/fastboot_client/fastboot_client.c`
(вендорское демо thunder-boot медиастека, **не** Android fastboot; в образах
не используется, цель включается только при `RK_FASTBOOT_CLIENT`). Там
`RK_MPI_SYS_Init` → VENC (`test_venc_init`) → VI (`vi_chn_init`) → bind →
AIQ, с комментарием «if is fast boot, must first init venc» (`:776-819`);
`klog()` (`:676-685`) пишет метки стадий в `/dev/kmsg`, пригодные для замера
бюджета по UART/`dmesg`. В продуктовом `divinus` порядок иной — AIQ → VI →
VPSS → VENC (измерено 2026-11-25, см. `TO_DO.md` §14.4); менять его на
TB-порядок в обычной загрузке не требуется.

### 1.2 Основной профиль `-AOV` (PMCU wake proxy; gate KI-072 открыт)

Основной build-профиль с 2026-11-26: `BoardConfig-SPI_NAND-Buildroot-RV1106_Luckfox_Pico_Pro_Max-SC230AI-AOV.mk`.
Сборка/прошивка идут с 1M idblock и AOV-ядром, но сам сон остаётся
выключенным (`[sleep] enable: false`), а AOV-ветка **не для выпуска**, пока
открыт gate KI-072. Запасной профиль без AOV —
`...-SC230AI.mk` (продуктовые параметры §1, 256K idblock). Параметры §1
заменяются только перечисленным ниже.

| Параметр | Значение | Комментарий |
|---|---|---|
| `RK_KERNEL_DTS` | `rv1106g-luckfox-pico-pro-max-sc230ai-aov.dts` | продуктовая плата + reserved-memory `rtos@40000` (240 КиБ), `meta@1000000`, `isp@1060000`; `&i2c4 rockchip,amp-shared`; `&rockchip_suspend oko,aov-mcu` |
| `RK_KERNEL_DEFCONFIG_FRAGMENT` | продуктовый набор + `rv1106-hpmcu-aov.config` | `CONFIG_RV1106_HPMCU_FAST_WAKEUP=y` (sysfs `aov_wakeproxy`/`aov_state`/`aov_heartbeat_wakes`/`aov_quiet_wakes`/`aov_timeout_streak`, release MCU в suspend-exit) |
| `RK_PARTITION_CMD_IN_ENV` | `256K(env),1M@256K(idblock),512K(uboot),6M(boot),40M(oem),40M(userdata),167M(rootfs)` | idblock 1M (как в TB-профиле): Hpmcu+SPL+DDR+usbplug ~300 КБ не влезают в 256K; все разделы после idblock сдвинуты на 768K, rootfs уменьшен до 167M, сумма 255.25 МБ |
| `RK_UBOOT_RKBIN_MCU_CFG` | `oko-wakeup-sc230ai-ADC` | `build.sh` собирает MCU и подставляет `Hpmcu=` в overlay ini |
| `RK_UBOOT_RKBIN_INI_OVERLAY` | `RKBOOT/RV1106MINIALL_SPI_NAND_HPMCU.ini` | `LOADER1=FlashData`, `LOADER2=Hpmcu` (0x40000), `LOADER3=FlashBoot` — штатный SPL, без fastboot |
| `RK_META_SIZE` / `RK_META_PARAM` | `393216` / `--meta_load_addr=0x01000000 --no-compress-iq` | meta-раздела в 256 МБ нет: blob кладётся в `/oem/usr/share/oko/meta.img` |
| `RK_META_CAMERA_SENSOR_IQFILES` | `sc230ai_CMK-OT2115-PC1_30IRC-F16.bin` | MCU получает bin-IQ; AP по-прежнему использует json из `RK_CAMERA_SENSOR_IQFILES` |
| `RK_KERNEL_BOOT_ITS` / `RK_KERNEL_BOOT_IMAGE` | `boot-aov.its` / `Image.gz` | `build_kernel()` после сборки ядра пересобирает `boot.img` (`__BUILD_KERNEL_FIT`): FIT с `compression = "gzip"`, `load = entry = 0x208000`; U-Boot распаковывает ядро сразу в 0x208000 |

Boot-цепочка: BootROM (`LOADER1` DDR init) → `LOADER2=Hpmcu` (образ MCU в
окно 0x40000) → `LOADER3` штатный SPL → U-Boot → FIT `boot-aov.its`
(`Image.gz` → 0x208000, product DTS) → Linux. `textofs` FAST_WAKEUP в
вендорском `arch/arm/Makefile` восстановлен (0x208000), поэтому ядро не
пересекается с окном MCU 0x40000..0x7c000; связка «zImage по 0x8000» с этим
textofs до userspace не доходит (проверено на стенде), вендорский
thunder-boot устроен так же — `load = 0x208000` + `compression = "gzip"`.
divinus при `aov_mcu=1` копирует meta в 0x01000000, пишет
`aov_wakeproxy=1`, программирует PMU timeout и уходит в `mem`; ядро после
PMU-wake освобождает MCU и ждёт `AP_SUSPEND`/`AP_RESUME` в окне 500 мс
(`aov_state=timeout`). Тихий ответ MCU (`quiet`) не поднимает Linux: ядро
переписывает PMU timeout и снова уходит в `mem`, накапливая
`aov_quiet_wakes`; каждый `aov_heartbeat_wakes`-й тихий цикл (N пишет
divinus, `N = heartbeat_interval_s / wake_interval_s`) возвращает Linux с
`aov_state=heartbeat` для телеметрии, а третий таймаут mailbox подряд —
терминальный резюм с `aov_state=timeout` (divinus снимает `aov_mcu`).
При `[sleep] usb_on_motion` divinus отвязывает `xhci-hcd.0.auto` перед
`mem` (HCD всё равно теряет питание) и привязывает обратно только на
движение, повторяя `oko-wifi apply`; тихий resume сокращается с ~2.3 с до
~0.2 с.

Стенд 2026-11-17 (артефакты `output/bench/aov-image-1m/`,
`output/bench/uar0-aov-fit-boot-20261117.log`): NAND грузит FIT с ядром по
0x208000 (`Uncompressing GZIP Kernel Image ... to 0x00208000`), `/proc/mtd` —
idblock 1M / rootfs 167M, `aov_available:true`. Suspend с `aov_mcu=1`
доходит до `-h-wait-` → `-h-timeout-` (2000 мс): MCU не отвечает по mailbox,
AP возвращается по таймауту; `aov_mcu=0` (PMU-only) циклится штатно. В тех же
прогонах — паника `rk3x_i2c_irq` на I2C3 (KI-073), поэтому `[sleep] enable`
держится `false`. Профиль заблокирован до разбора handshake MCU и KI-073
(см. `KNOWN_ISSUES.md` KI-072, KI-073).

## 2. Boot-цепочка

1. **BootROM** читает загрузчик из SPI NAND и передаёт управление TPL/SPL.
2. **U-Boot** (`luckfox_rv1106_uboot_defconfig` + фрагмент `rk-sfc.config`) инициализирует
   SFC и загружает ядро из раздела `boot`: читается FIT-образ (ядро + DTB
   `rv1106g-luckfox-pico-pro-max-sc230ai.dts`); корень — `root=ubi0:rootfs rootfstype=ubifs`.
3. **Ядро Linux 5.10.160** монтирует корень и запускает `/sbin/init` — симлинк на
   `/bin/busybox` (в текущем rootfs отдельного `/init` нет, `init=` в cmdline не задан).
4. **busybox init** читает `/etc/inittab` (раздел 3).

**Переключение на NFS-root (штатный образ).** Фрагмент `rv1106-netboot.config`
(`CONFIG_IP_PNP`, `IP_PNP_DHCP`, `IP_PNP_BOOTP`, `CONFIG_ROOT_NFS`) входит в
основной `boot.img`, отдельного BoardConfig нет. U-Boot при каждой загрузке
дописывает переменную env `sys_bootargs` в `bootargs`
(`arch/arm/mach-rockchip/board.c:bootargs_add_partition`), поэтому режим
переключается только `fw_setenv`:

- NAND (по умолчанию): `ubi.mtd=6 root=ubi0:rootfs rootfstype=ubifs rk_dma_heap_cma=66M`;
- NFS: `root=/dev/nfs rw nfsroot=192.168.99.200:/srv/nfs/rootfs,vers=3,proto=tcp,nolock
  ip=192.168.99.150:192.168.99.200:192.168.99.254:255.255.255.0:luckfox:eth0:off
  rk_dma_heap_cma=66M`.

В NFS-режиме `S20linkmount` монтирует `oem`/`userdata` из
`<nfsroot>/.nfsroot/`, а `oko-lunch.sh` пропускает DHCP (см. раздел 5).
Переключение и проверка — `bench/nfs_env.py on|off`; итерации ядра без
прошивки — `bench/netboot.py` (TFTP `boot.img`, `sys_bootargs` только в RAM
U-Boot). После перезагрузки без остановки U-Boot плата снова грузится из
SPI NAND, если `sys_bootargs` не сохранён в env.

Хостовые TFTP и NFS (порты 69, 111, 2049, 20048) обслуживает контейнер
`services/`; путь экспорта внутри контейнера — `/srv/nfs/rootfs`, поэтому
строка `nfsroot=` выше не меняется (подробности — `TESTBENCH.md` §7D).

## 3. Инициализация busybox (inittab)

Шаблон: `sysdrv/source/buildroot/buildroot-2026.08.3/package/busybox/inittab`.
Записи `::sysinit` выполняются по порядку:

1. `mount -t proc proc /proc`
2. `mount -o remount,rw /`
3. `mkdir -p /dev/pts /dev/shm`
4. `mount -a` (монтирование по `/etc/fstab`)
5. `mkdir -p /run/lock/subsys`
6. `swapon -a`
7. симлинки `/dev/fd`, `/dev/stdin`, `/dev/stdout`, `/dev/stderr`
8. `hostname -F /etc/hostname`
9. `/etc/init.d/rcS` — запуск всех `S??*`-скриптов (раздел 4)

`getty` на `ttyS0` в шаблоне закомментирован. При выключении выполняются
`/etc/init.d/rcK`, `swapoff -a`, `umount -a -r`.

`/etc/init.d/rcS` перебирает `/etc/init.d/S??*` в лексикографическом порядке. Скрипты с
расширением `.sh` выполняются через `source` в подоболочке, остальные — как
`$i start`. «Висячие» симлинки пропускаются.

## 4. Порядок S*-скриптов

Фактический набор в собранном rootfs (`output/out/rootfs_uclibc_rv1106/etc/init.d/`)
совпадает с порядком ниже. Скрипты из оверлея
`project/cfg/BoardConfig_IPC/overlay/overlay-luckfox-buildroot-init/etc/init.d/`
добавляются в общий каталог при сборке.

| № | Скрипт | Назначение | Зависимости / примечания |
|---|---|---|---|
| 1 | `S01seedrng` | инициализация ГПСЧ | — |
| 2 | `S01syslogd` | системный логгер | — |
| 3 | `S02klogd` | логгер ядра | после `S01syslogd` |
| 4 | `S02sysctl` | применение `/etc/sysctl.conf` | `/proc` уже смонтирован |
| 5 | `S10udev` | eudev, создание узлов устройств; правило `60-oko-sdcard.rules` вызывает `oko-sdcard add/remove` и монтирует карту в `/mnt/sdcard` (состояние — `/run/oko-sd.state`) | должен пройти до монтирования по `by-name`; `&sdmmc` в DTS — съёмная карта с `sdmmc0_det` |
| 6 | `S11modules` | загрузка модулей из `/etc/modules-load.d/*.conf` (`modprobe`) | до `S20linkmount`; модули OKO грузит `insmod_ko.sh` из `S21appinit` |
| 7 | `S20linkmount` | симлинки `/dev/block/by-name`, монтирование `oem`/`userdata` | ключевой этап, см. ниже |
| 8 | `S20oko-osd` | `divinus` — единственный стример (всегда создаёт `/userdata/divinus.enable`), бутстрап OSD-конфига, запуск `oko-osd`; `/tmp/osd-sys.txt` — `CPU …\nMEM FREE … SD FREE …\nT …C` | оверлей OKO; после `S20linkmount`, до `S21appinit` |
| 9 | `S20okotz` | применение `[system] tz` из `/userdata/divinus.yaml` к `/etc/TZ`: относительный симлинк на `usr/share/zoneinfo/uclibc/<зона>` | оверлей OKO; после `S20linkmount`/`S20oko-osd`, до `S21appinit`; нет ключа или зона невалидна — остаётся зона образа (`Europe/Moscow`) |
| 10 | `S20oko-update` | пост-проверка обновления ПО: сравнивает `/etc/oko-release` с `/userdata/oko-update.pending`, пишет `/userdata/oko-update.state`, удаляет `sd_update.txt` и образы с microSD | оверлей OKO; после `S20linkmount` (и `S20oko-osd`), до `S21appinit`; при отсутствии `.pending` завершается без работы |
| 11 | `S20urandom` | сохранение/восстановление seed urandom | — |
| 12 | `S21appinit` | `sh /oem/usr/bin/oko-lunch.sh` | **требует смонтированных `/oem` и `/userdata`** |
| 13 | `S21oko-ec` | запуск `oko-ec daemon` (телеметрия EC/INA/SHT21 в `/tmp/oko-ec.json` и `/tmp/oko-ec.osd`) | оверлей OKO; после `S20linkmount` и `S21appinit` (лексикографический порядок), требует `/dev/i2c-3` и `/oem/usr/bin/oko-ec`; opt-out — `/userdata/oko-ec.disable` |
| 14 | `S30dbus-daemon` | системный `dbus-daemon` для BlueZ | после `S21oko-ec`; нужен `bluetoothctl`/`bluetoothd` |
| 15 | `S35iptables` | правила firewall | сеть ещё не обязательна |
| 16 | `S40bluetoothd` | `bluetoothd -n` (BlueZ 5.86) для USB-BT | после `S30dbus-daemon` и `S35iptables`; `btusb`/`bluetooth` в ядре |
| 17 | `S40network` | базовая настройка сети | — |
| 18 | `S41dhcpcd` | заглушка OKO; DHCP управляется `/usr/bin/oko-net` | после `S40network` |
| 19 | `S45oko-vpn` | autostart профилей VPN с `auto=1` и watchdog | оверлей OKO; после `S41dhcpcd` (ждёт default route до 60 с), требует `/oem/usr/bin/{wg,awg}` или `/usr/sbin/openvpn`, `/usr/bin/oko-vpn` и `/userdata/vpn`; профили `wg0`/`awg0`/`tun0`; opt-out — нет профилей с `auto=1` |
| 20 | `S49ntp` | синхронизация времени | требует рабочей сети; `divinus` (запущен раньше, из `S21appinit`) через 10 с учитывает `ntp_enable`/`ntp_server` и может остановить этот демон |
| 21 | `S50crond` | busybox `crond` (pid-файл через `start-stop-daemon`) | после сети (`S50sshd`/`S50telnet`); задачи — `/etc/crontabs` |
| 22 | `S50sshd` | SSH-сервер | сеть |
| 23 | `S50telnet` | telnet-сервер | сеть |
| 24 | `S50usbdevice` | настройка USB-режима (gadget) | при `dr_mode = "host"` выходит сразу (`usb gadget: dr_mode=host, skipping`): UDC нет, gadget невозможен; в `otg` биндит configfs-gadget как раньше; legacy `g_mass_storage` выключен (KI-056/KI-057) |
| 25 | `S60micinit` | настройка микрофонного тракта через `amixer` | аудио-модули ядра |
| 26 | `S60openvpn` | штатный init-скрипт пакета buildroot | **неактивен**: читает `/etc/openvpn/*.conf` (каталога нет), профилями OKO управляет `S45oko-vpn`; не удалять, чтобы пакет оставался целостным |
| 27 | `S97okoroute` | `/usr/bin/oko-route monitor` фоном: единый владелец default-маршрутов, `/etc/resolv.conf`, ARP-тюнинга и policy-таблиц; метрики `oko_net_metric`/`oko_wlan_metric` из env, failover по недоступности шлюза (`ping -I`, 3 отказа → metric+10000, 2 успеха → возврат, cooldown 30 с), при `root=/dev/nfs` eth-маршрут и resolv не трогает | оверлей OKO; после `S21appinit` (eth уже настроен `oko-net apply`) и `S45oko-vpn`, до `S98okowifi`; `fw_printenv`/`fw_setenv`, `ip`, `ping`, `wpa_cli`; opt-out — отсутствие `/usr/bin/oko-route` |
| 28 | `S98okowifi` | `/usr/bin/oko-wifi apply` фоном: ждёт `wlan0` до 30 с и поднимает STA или SoftAP по env `oko_wlan_*`; SoftAP всегда WPA2-PSK — пароль из `oko_wlan_ap_psk` или заводский `ybrjveytljdthzq` | оверлей OKO; после `S21appinit` (`insmod_ko.sh` → `insmod_wifi.sh` фоном) и `S45oko-vpn`; `wpa_supplicant`/`hostapd`/`dnsmasq` из rootfs, `/usr/bin/oko-wifi` |
| 29 | `S99hciinit` | `hciattach` для AIC8800; ветка `wlan0`/`udhcpc` удалена | зависит от `aic8800_fdrv`; `wlan0` принадлежит `S98okowifi` |
| 30 | `S99luckfoxconfigload` | `luckfox-config load` — восстановление настроек | `/userdata` |
| 31 | `S99luckfoxcustomoverlay` | применение пользовательского DT-overlay из `/mnt/cfg` | `dtc`, `configfs` |
| 32 | `S99oko-test` | тестовый маркер OKO: пишет `/tmp/oko-test-ok` и строку в `/dev/kmsg` | оверлей OKO, `MARKER` в скрипте |
| 33 | `S99rtcinit` | калибровка RTC при «нулевом» времени; RTC хранится в UTC (`hwclock -u`, `date -u`) | — |
| 34 | `S99usb0config` | роль-aware настройка `usb0` и watchdog роли | при `dr_mode = "host"` выходит сразу (`usb: dr_mode=host, gadget and usb0 are not configured`); в `otg` определяет роль по `/sys/class/extcon/*/state`, ставит `172.32.0.93` и после host-режима перезапускает `S50usbdevice` с backoff |

`S20linkmount` генерируется в `project/build.sh` (при разборе таблицы разделов) в файл
`$RK_PROJECT_OUTPUT/S20linkmount` с `bootmedium=$RK_BOOT_MEDIUM`. Для `spi_nand` он:

- создаёт `/dev/block/by-name/{env,idblock,uboot,boot,oem,userdata,rootfs}` →
  `/dev/mtd0…mtd6`;
- `rootfs` не монтирует (корень уже поднят ядром, скрипт лишь печатает устройство);
- монтирует `oem` → `/oem` и `userdata` → `/userdata` как ubifs, при необходимости
  выполняя `ubiattach`/`ubimkvol`.

`rootfs` в этой ветке не участвует (`mountpt=IGNORE`): корень уже поднят ядром
из UBI-раздела. `oem` и `userdata` всегда монтируются из SPI NAND (ubifs).

> **Критическая зависимость:** `S20linkmount` обязан выполниться раньше `S21appinit`.
> `oko-lunch.sh` читает `/oem/usr/bin`, `/oem/usr/ko`, `/oem/usr/share`, пишет в
> `/userdata`. Если монтирование не удалось, приложение не найдёт свои файлы.

`S20okotz` управляет часовым поясом. Образ содержит набор зон
`usr/share/zoneinfo/uclibc` (buildroot `BR2_TARGET_TZ_ZONELIST="default"`) и
`etc/TZ` — относительный симлинк на `Europe/Moscow` (`BR2_TARGET_LOCALTIME`).
Скрипт читает `tz:` из секции `[system]` файла `/userdata/divinus.yaml`
(источник истины; при отсутствии ключа остаётся зона образа), проверяет имя
(только `[A-Za-z0-9_/-]`, без `..` и ведущего `/`) и наличие файла зоны, затем
пере-создаёт `/etc/TZ` относительным симлинком того же формата, что и пакет
`tz` buildroot. uClibc читает `/etc/TZ` один раз на процесс
(`__UCLIBC_HAS_TZ_CACHING__`): новые процессы (`date`, `oko-osd`) видят смену
сразу, а долгоживущий `divinus` перезапускается из `/api/time` (graceful
SIGHUP после автосохранения конфигурации). `S99rtcinit` пишет RTC в UTC
(`hwclock -u`, `date -u`), поэтому смена пояса не сдвигает системное время при
перезагрузке.


`S20oko-update` завершает обновление, подготовленное из WebUI. `apply` пишет
`fw_setenv oko_update 1` и `/userdata/oko-update.pending`, плата перезагружается,
U-Boot штатной командой `sd_update` читает `sd_update.txt` с microSD и пишет
`boot`/`oem`/`rootfs` (полное стирание раздела, строка `reset` отсутствует).
Каждая строка прошивки обёрнута в `if env exists oko_update; then … fi`, поэтому
подготовленный, но не подтверждённый пакет перезагрузку не прошивает.
Скрипт сравнивает `/etc/oko-release` с ожидаемой версией, сохраняет результат в
`/userdata/oko-update.state` (его читает `GET /api/update`) и удаляет с карты
`sd_update.txt` и образы, чтобы оставленная карта не перепрошивала плату при
каждой загрузке. Если Linux не загрузился (обрыв питания во время прошивки),
пост-проверка не выполняется, файлы остаются, и U-Boot повторяет прошивку при
следующей подаче питания. `env delete oko_update; env save` в хвосте скрипта
снимает флаг после успешной записи всех разделов; `postcheck` дополнительно
очищает оставшийся флаг.

U-Boot подхватывает из env только ключи из `CONFIG_ENVF_LIST`, поэтому
`oko_update` (вместе с `oko_mac`/`oko_net_mode`/`oko_ipaddr`/`oko_netmask`/
`oko_gateway`/`oko_dns`, чтобы `env save` не терял настройки сети) добавлен в
`sysdrv/source/uboot/u-boot/configs/luckfox_rv1106_uboot_defconfig`. Без этого
`fw_setenv oko_update 1` из Linux не виден загрузчику. Полный цикл
upload → stage → apply → `sd_update` → postcheck проверен на стенде
2026-11-10.

### Опциональные скрипты вендорских overlay

В таблице выше — фактический набор продуктивного rootfs OKO; дополнительные
скрипты из вендорских overlay в него не входят:

- `overlay-luckfox-fastboot/etc/init.d/S11ethmac` — лежит в
  `project/cfg/BoardConfig_IPC/overlay/overlay-luckfox-fastboot/` и попадает
  в TB-профили, которые подключают этот overlay; после монтирования
  `/userdata` восстанавливает MAC `eth0` из `/userdata/ethadd.txt` (или
  `/userdata/ethaddr.txt`) либо сохраняет текущий MAC.
- `overlay-luckfox-buildroot-nand/etc/init.d/S22nandselftest` и
  `/usr/bin/luckfox-nandctl` — лежат в opt-in overlay
  `project/cfg/BoardConfig_IPC/overlay/overlay-luckfox-buildroot-nand/`, но
  **не подключены** в `RK_POST_OVERLAY` ни одного профиля (включая
  вендорские): при подключении скрипт на каждой загрузке запускает
  `luckfox-nandctl fix -y -q` по всем `/proc/mtd` и меняет BBT (помечает
  bad-блоки). Подключать вручную только для factory/recovery/новой платы;
  ручная процедура — `KNOWN_ISSUES.md` KI-071 и `TESTBENCH.md` §8.

## 5. Запуск приложения (`S21appinit` → `oko-lunch.sh`)

`S21appinit` генерируется в `project/build.sh` (функция `__PACKAGE_OEM`) и копируется в
`/etc/init.d`:

```sh
#!/bin/sh
[ -f /etc/profile.d/RkEnv.sh ] && source /etc/profile.d/RkEnv.sh
case $1 in
	start) sh /oem/usr/bin/oko-lunch.sh ;;
	stop)  sh /oem/usr/bin/oko-lunch-stop.sh ;;
	*)     exit 1 ;;
esac
```

`/oem/usr/bin/oko-lunch.sh` (исходник:
`project/app/oko-lunch/files/oko-lunch.sh`, пакет `project/app/oko-lunch`):

1. Ставит `vm.overcommit_memory=1`. Kernel core dump настраивает не он, а
   `/etc/profile.d/enable_coredump.sh` (генерируется `project/build.sh`):
   `ulimit -c unlimited` и `core_pattern = | /usr/bin/coredump2sdcard.sh %p %e`,
   ядро падает в `/mnt/sdcard/core-<pid>-<exe>`.
2. Запускает `post_chk &` и сразу завершается — `rcS` продолжает работу, не дожидаясь
   инициализации приложения. Цикла `rcS` по `/oem/usr/etc/init.d/S??*` больше нет:
   каталога в образе нет.

`post_chk` (в фоне):

1. Ожидает монтирование `/userdata` (до 30 попыток по 0.1 с, т.е. ~3 с).
2. Выбирает каталог модулей: `/oem/usr/ko`, если там есть `insmod_ko.sh`, иначе `/ko`,
   и выполняет `sh insmod_ko.sh` (раздел 6).
3. Запускает `network_init &`: если в `/proc/cmdline` есть `nfsroot=`,
   функция только поднимает `eth0` (адрес уже задан параметром `ip=` ядра) и
   не трогает MAC/DHCP — иначе развалились бы установленные NFS-соединения.
   В обычной загрузке с NAND: если есть `/usr/bin/oko-net`, вызывает
   `oko-net apply`. MAC и режим сети (`oko_mac`, `oko_net_mode`, `oko_ipaddr`,
   `oko_netmask`, `oko_gateway`, `oko_dns`) читаются из env-раздела U-Boot
   через `fw_printenv`; MAC при первом запуске выводится из
   `/proc/device-tree/serial-number` и сохраняется в env. В режиме `dhcp`
   запускается `dhcpcd -b eth0` (client ID = MAC, без DUID), в режиме
   `static` — статический адрес/маршрут/DNS и DHCP-клиент не запускается.
   `oko-net` — жёсткая зависимость: если `/usr/bin/oko-net` нет (сборка без
   оверлея `overlay-luckfox-buildroot-init`), в консоль выводится явное
   сообщение, и сеть не поднимается. Vendor-fallback с `/data/ethaddr.txt` и
   `udhcpc` удалён.
4. Создаёт симлинки для веб-интерфейса: `/userdata → /oem/usr/www/userdata`,
   `/media/usb0 → /oem/usr/www/usb0`, `/oem/usr/www/sdcard → /mnt/sdcard`.
   Сам `/mnt/sdcard` — точка монтирования microSD: udev-правило
   `lib/udev/rules.d/60-oko-sdcard.rules` и скрипт `usr/bin/oko-sdcard`
   (оверлей OKO) монтируют первый раздел `mmcblk*` и снимают его при
   извлечении, записывая состояние в `/run/oko-sd.state`
   (`present`, `mounted`, `device`, `error`, `fs`, `total_kb`, `free_kb`).
   Скрипт также выполняет команды WebUI:
   - `oko-sdcard mount [device]` — смонтировать карту (устройство из state,
     ровно один `mmcblk` с `device/type=SD` или явный `/dev/mmcblkX`;
     `/sys/block/*/removable` в этом ядре всегда 0, поэтому тип карты
     проверяется через `device/type`);
   - `oko-sdcard unmount` — снять `/mnt/sdcard` (lazy, если занята);
   - `oko-sdcard format [fat32] [device]` — `wipefs -a` при наличии,
     `sfdisk` (MBR, раздел `0x0c`, метка `OKO`) + `mkfs.vfat -F 32`, затем
     mount с `uid=1000,gid=1000,fmask=0133,dmask=0022`.
   Формат разрешён только для `mmcblk` с `device/type=SD` (eMMC = `MMC`);
   `/dev/mtd*`, `/dev/ubi*`, `/dev/root` и eMMC boot-разделы отвергаются.
   eudev читает только `/lib/udev/rules.d`, поэтому правило лежит там, а не в
   `/etc/udev/rules.d`. Вендорское `61-sd-cards-auto-mount.rules` заменено
   заглушкой: его безусловный `ACTION=="remove"` размонтировал только что
   отформатированную карту на stale-событиях `sfdisk`/`partprobe`. Монтажом и
   состоянием управляет только `oko-sdcard`; stale-remove для ещё существующего
   `mmcblkX` игнорируется. Все операции
   (`add`/`remove`/`mount`/`unmount`/`format`) сериализуются lock-каталогом
   `/run/oko-sd.lock`, чтобы udev не вмешался в форматирование. После успешного
   `add`/`mount` скрипт фоном вызывает `oko-wifi sdimport`: файл
   `/mnt/sdcard/oko-wifi.conf` импортируется один раз и переименовывается в
   `oko-wifi.conf.applied-<sha1-8>`. При активной
   записи `/api/storage` блокирует `unmount`/`format`; при потере монтирования
   recorder закрывает текущий сегмент и не пишет в NAND.
5. Проверяет маркер `/userdata/divinus.enable` — `divinus` (MIT, вендорен в
   `project/app/divinus/`) единственный стример: `rkipc` и его ресурсы
   вырезаны из образа при упаковке (`oko-prune.list`), поэтому fallback на
   `rkipc` в `oko-lunch.sh` отсутствует. Маркер всегда создаётся скриптом
   `S20oko-osd` (оверлей OKO, выполняется до `S21appinit`).
   - `S20oko-osd` заранее бутстрапит `/userdata/divinus.yaml`: при отсутствии
     файла или отсутствии в нём `reg0_text`/`reg0_size`/`reg0_color`/`reg3_text`
     (старый/ручной конфиг) файл сохраняется как `divinus.yaml.bak` и
     перезаписывается фабричным `/oem/usr/share/divinus/divinus.yaml` с тремя
     OSD-регионами (дата/время, телеметрия, внешние сообщения); в `post_chk`
     остаётся только резервное копирование фабричного конфига при отсутствии
     файла;
   - `post_chk` переходит в `/userdata` (конфиг ищется в каталоге исполняемого
     файла, затем в `./`, затем в `/etc/divinus.yaml`; при сохранении из WebUI файл
     пере-создаётся рядом с текущим каталогом, поэтому `/userdata/divinus.yaml`
     остаётся постоянным);
   - если маркера или `/oem/usr/bin/divinus` нет, в консоль выводится явное
     сообщение и стример не запускается; иначе выполняется
     `/oem/usr/bin/divinus &`.

`S21appinit stop` вызывает `/oem/usr/bin/oko-lunch-stop.sh` (исходник
`project/app/oko-lunch/files/oko-lunch-stop.sh`): снимает зависший фоновый
`post_chk` по pid-файлу `/var/run/oko-lunch.pid` (в busybox образа нет
`pgrep`/`pkill`), завершает `divinus`, `udhcpc` и `dhcpcd`, ждёт выхода
`divinus` до 10 с, при необходимости отправляет `SIGKILL` и повторно снимает
`udhcpc`/`dhcpcd` (поздний `oko-net apply` не должен вернуть сеть). Цикла `rcK`
по `/oem/usr/etc/init.d` нет.

## 6. Порядок загрузки модулей ядра (`insmod_ko.sh`)

Источник: `sysdrv/drv_ko/insmod_ko.sh`; при сборке копируется в `/oem/usr/ko/` вместе с
модулями. Скрипт выполняется из своего каталога, поэтому имена `.ko` относительные.
Функция `__insmod` вставляет модуль только при наличии файла (`[ -f "$1" ]`), поэтому
отсутствующие модули молча пропускаются.

| Шаг | Действие | Модули / параметры |
|---|---|---|
| 1 | остановка обработки udev-событий | `udevadm control --stop-exec-queue` |
| 2 | DMA-буферы | `rk_dvbm.ko` |
| 3 | подсистема V4L2 | `videobuf2-memops.ko`, `videobuf2-common.ko`, `videobuf2-v4l2.ko`, `videobuf2-vmalloc.ko`, `videobuf2-cma-sg.ko` |
| 4 | драйверы сенсоров | в образе активной платы только **`sc230ai.ko`**; вендорские ветки `imx415`, `os04a10`, `sc4336`, `sc3336`, `sc530ai`, `gc2053`, `sc200ai`, `sc401ai`, `sc450ai`, `techpoint`, `mis5001`, `mia1321` остаются в общем `insmod_ko.sh`, но их `.ko` в oem отсутствуют и `__insmod` их пропускает |
| 5 | захват/обработка видео | `video_rkcif.ko`, `video_rkisp.ko` |
| 6 | MIPI CSI2 D-PHY | `phy-rockchip-csi2-dphy-hw.ko`, `phy-rockchip-csi2-dphy.ko` |
| 7 | выгрузка неиспользуемых сенсоров | `__rmmod_camera_sensor`: `rmmod` для модулей с refcount 0 |
| 9 | сброс «неготовых» устройств | `echo 1 > /sys/module/video_rkcif/parameters/clr_unready_dev` и аналогично для `video_rkisp` |
| 10 | 2D-ускоритель | `rga3.ko` |
| 11 | видео-кодек | `mpp_vcodec.ko` |
| 12 | NPU | `rknpu.ko` |
| 13 | аудио | `snd-soc-rv1106.ko` |
| 14 | определение высоты сенсора | парсинг `Input Format` из `/proc/rkisp-vir0` или `/proc/rkisp0` в `sensor_height` |
| 15 | медиа-сервер | `rockit.ko mcu_fw_path="./hpmcu_wrap.bin" mcu_fw_addr=0xff6fe000 isp_max_h=$sensor_height` |
| 16 | видео-энкодер | `rve.ko` |
| 17 | возобновление udev | `udevadm control --start-exec-queue` |
| 19 | WiFi (фоном) | `$(pwd)/insmod_wifi.sh &` |

`insmod_wifi.sh` определяет чип по `uevent` SDIO/USB и загружает соответствующий набор:
AIC8800 (`aic_load_fw` → `aic8800_fdrv`), AP6XXX (`bcmdhd`), RTL8723BS
(`cfg80211` + `mac80211` + `r8723bs`), RTL8723DS, RTL8189FS, RTL8188FU,
RTL8821CU/RTL8811CU (`0bda:c811` и родственные ID, `cfg80211` + `8821cu`), ATBM и др.
Загрузка WiFi не блокирует запуск `divinus`.

`amneziawg.ko` в этот список **не входит**: модуль лежит в `/oem/usr/ko`, но
загружается по требованию из `/usr/bin/oko-vpn` при первом `up` профиля
`type=awg` (`insmod /oem/usr/ko/amneziawg.ko`). Встроенный `wireguard` ядра
(`CONFIG_WIREGUARD=y`) используется для профилей `type=wg` и не требует
отдельного модуля.

## 7. Зависимости

### Разделы и файловая система

- `S20linkmount` → `S21appinit`: без смонтированных `/oem` и `/userdata`
  `oko-lunch.sh` не найдёт `/oem/usr/bin/oko-lunch.sh`, модули и IQ-файлы.
  Источник этих разделов — ubifs из SPI NAND.
- `/etc/iqfiles` — симлинк на `../oem/usr/share/iqfiles`, создаётся при упаковке
  (`build.sh`); IQ-файлы сенсора использует медиастек `divinus`/`librkaiq`.

### Пакет oko-lunch (лаунчер)

`project/app/oko-lunch` ставит `/oem/usr/bin/oko-lunch.sh` и
`/oem/usr/bin/oko-lunch-stop.sh`; `S21appinit` вызывает их по `start`/`stop`.
Пакет `project/app/rkipc` не собирается (исключён из `app_src` в
`project/app/Makefile`), его исходники остаются в дереве как справочные.
Стример и его ресурсы (`usr/bin/rkipc`, `rkipc-*.ini`, `image.bmp`,
`speaker_test.wav`) и старые `RkLunch*.sh` перечислены в `oko-prune.list` и
вырезаются при упаковке; выбор `rkipc-*.ini`, `/userdata/rkipc.ini` и
переключение `csi_unite` удалены ещё в первой OKO-правке лаунчера.

### Приложение divinus (единственный стример)

`/oem/usr/bin/divinus` запускается из `post_chk` при наличии
`/userdata/divinus.enable`; маркер всегда создаёт `S20oko-osd`:

- зависит от тех же `insmod_ko.sh`, `/oem/usr/share/iqfiles` и смонтированных
  `/oem`/`/userdata`; отдельного набора модулей ядра не требует;
- вендорные библиотеки `librockit.so` и `librkaiq.so` загружает через
  `dlopen`/`dlsym` из `LD_LIBRARY_PATH`, который задаёт `RkEnv.sh`
  (`/oem/usr/lib`), наследуемый от `S21appinit`;
- конфиг — `/userdata/divinus.yaml` (фабричный шаблон —
  `/oem/usr/share/divinus/divinus.yaml`); при старте каталог — `/userdata`, чтобы
  сохранение из WebUI пере-создавало именно этот файл, а не симлинк; если файл
  не разбирается (ручная правка, импорт), `main.c` один раз восстанавливает
  `divinus.yaml.bak` и повторяет разбор, и только затем завершается;
- OSD-текст с датой/временем рендерится самим divinus (`reg0_text: "$t"`),
  время — в правом нижнем углу; снимок `/image.jpg` кодируется отдельным
  VENC-каналом и OSD не содержит (ограничение RGN на RV1106);
- NTP: дистрибутивный `S49ntp` запускается после `S21appinit`, поэтому divinus
  применяет `[system] ntp_enable`/`ntp_server` из своего конфига через 10 с
  после старта (`ntp_startup_schedule`): при `ntp_enable=false` останавливает
  `ntpd`, при заданном сервере перезапускает его с `/tmp/divinus-ntp.conf`, при
  пустом сервере оставляет вендорский `/usr/sbin/ntpd -g -p
  /var/run/ntpd.pid` (или поднимает его, если `S49ntp` не смог);
- mDNS: `network_start()` вызывается до `S41dhcpcd`/`S97okoroute`/`S98okowifi`,
  поэтому responder стартует не при запуске приложения, а из `network_tick()`
  в главном цикле: раз в 10 с собираются не-loopback IPv4 и при
  `[mdns] enable: true` публикуется `oko-<4 hex MAC eth0>.local` с A-записями
  по всем адресам (до трёх). Смена набора пересоздаёт responder, потеря всех
  адресов его останавливает; публикация идёт на интерфейсе
  multicast-маршрута, SoftAP `192.168.43.0/24` и VPN-подсети не обслуживаются
  (KI-067);
- `reg1` — телеметрия `T/BAT/LTE/WiFi` четырьмя строками в левом верхнем углу,
  `reg2` — GPS в правом верхнем, `reg3` — сообщения из FIFO под телеметрией,
  `reg4` — реальные CPU load, свободная память со сводкой SD
  (`SD FREE <free>/<cap>GiB`, `SD FREE -` без карты) и температура CPU тремя
  строками в левом нижнем углу;
  телеметрия и GPS пишутся через `@file`-провайдер (локальный патч `region.c`):
  `/tmp/osd-dyn.txt`, `/tmp/osd-gps.txt`, `/tmp/osd-sys.txt` и
  `/tmp/osd-msg.txt` пишет демон
  `oko-osd`, который запускает `S20oko-osd` вместе с FIFO `/tmp/osd.fifo`;
  `@file` читается только до первого реального перевода строки, поэтому
  переносы внутри строки задаются literal `\n` (backslash + n), как в
  `oko-osd`; реальные `0x0A` оставят в кадре только первую строку;
  `WiFi` — реальный уровень STA: `wpa_cli status`/`signal_poll` (nl80211,
  dBm) при `wpa_state=COMPLETED`; при работающем SoftAP (`hostapd` с
  pid-файлом `/run/hostapd-wlan0.pid`, живым процессом `hostapd` и IPv4 на
  `wlan0`) выводится `wifi ap`; при наличии `wlan0` без ассоциации и без AP
  (скан, `mode=off`) — `wifi off`; без интерфейса `wlan0` поле и его строка
  отсутствуют целиком (пустой `@file` скрывает регион); эмулированные `GPS`,
  температура, батарея и `LTE` (dBm + полосы) обновляются раз в 15 с, как и
  реальный RSSI;
- размер шрифта всех OSD-регионов задан `regN_size: 24.0`, цвет текста —
  `regN_color: 0x07e0` (ярко-зелёный RGB565), контур — `regN_outl: 0x8000`
  (чёрный) толщиной `regN_thick: 1.0` в фабричном `divinus.yaml`;
  RGN использует один canvas, чтобы OSD не отставал на секунду;
- `reg5` (`@/tmp/osd-ivs.txt`) — индикатор IVS `MOTION HH:MM:SS` под
  сообщениями; файл пишет поток аналитики при `ivs.act_osd`, через 10 с без
  движения регион гаснет;
- NPU-аналитика (`[yolo] enable`, по умолчанию выключена) стартует после
  `sdk_start()` и IVS: `yolo_start()` открывает источник кадров
  (`yolo.source`, по умолчанию VPSS chn3), отдельный VENC-канал JPEG 4 и
  загружает `.rknn` из `yolo.model`; при ошибке модель/источник не трогают
  основной поток. Останавливается `yolo_stop()` до `sdk_stop()`, чтобы
  освободить VI/VPSS/VENC раньше пайплайна. Индикатор события пишет тот же
  `/tmp/osd-ivs.txt`, что и IVS, поэтому при одновременном включении
  приоритет у последнего записавшего;
- второй H.26x-поток (`substream.enable`) публикуется как `/live/1`;
  main остаётся `/live/0`. IVS берёт кадры с отдельного VI-канала 2
  (`ivs.width`×`ivs.height`, по умолчанию 640×360) и VPSS-канал не занимает:
  привязка IVS к выходу VPSS создаёт канал, но результатов не даёт. Аллокатор
  потоков при этом по-прежнему оставляет VPSS-канал 3 свободным при
  `ivs.enable`, поэтому бюджет потоков не изменился;
- запись (`record.*`) разрешена только при реально смонтированной microSD
  (`/mnt/sdcard`), пути `/oem` и `/userdata` отвергаются; `record.max_bytes`
  и `record.min_free_mb` удаляют самые старые `.mp4` перед открытием
  следующего сегмента; без карты `/api/record?enable=true` возвращает
  `blocked`;
- `divinus` использует пропатченный `compat.c` (libc `mmap` с 32-битным `off_t`),
  поэтому дополнительный `LD_PRELOAD` не нужен;
- `divinus` — единственный пользователь rockit/ISP-конвейера в образе
  (`rkipc` вырезан в `oko-prune.list`), поэтому конфликта за конвейер нет.

### VPN (`oko-vpn`)

- `S45oko-vpn` запускает `oko-vpn autostart` и `oko-vpn watchdog 30` после
  `S41dhcpcd`, поэтому профилям нужен default route и адрес на `eth0`.
- `wg`/`awg` лежат в `/oem/usr/bin` (модуль `amneziawg.ko` — в
  `/oem/usr/ko`), `openvpn` — в `/usr/sbin` rootfs (пакет buildroot
  `openvpn 2.5.7`), TUN — `/dev/net/tun` из ядра (`CONFIG_TUN=y`).
- Профили и состояние — `/userdata/vpn` (`<profile>.conf`, `<profile>.pass`,
  `state/`), логи — `/var/log/vpn.log` и `/var/log/ovpn-<profile>.log`.
- Для `ovpn` helper до старта демона добавляет on-link маршрут
  `<server>/32 dev eth0`, а после `Initialization Sequence Completed`
  удаляет `via <default-gateway>` и восстанавливает прямой маршрут, иначе
  ответы LAN-сервера уходят через шлюз с NAT и `tun0` теряет keepalive.
- `S60openvpn` из пакета buildroot неактивен: `/etc/openvpn/` нет, профилями
  владеет `oko-vpn` (`tun0`).

### Демон oko-ec

`/oem/usr/bin/oko-ec daemon` запускается из `S21oko-ec` (после `S20linkmount`,
`S20oko-osd` и `S21appinit`) и опрашивает три устройства на `/dev/i2c-3`:

- `SHT21 0x40` — no-hold измерения температуры и влажности;
- `INA3221 0x41` (или INA226) — bus/shunt-напряжение, ток и мощность канала
  1..3 (определяется по `Die ID`; без калибровочного регистра; шунт 100 мОм по
  умолчанию). Номер канала для демона задаёт `INA_CHANNEL` в `S21oko-ec`
  (по умолчанию 3 = RV1106 + STM8, это же значение попадает в OSD и
  `/api/telemetry`; CH1 — DRV8833 + двигатели, CH2 — STM32) или переменная
  `OKO_EC_INA_CHANNEL`;
- `STM32 ACPI-EC 0x42` — `GET_BATTERY_DATA` (только при `device_type = 2`).

Зависимости и условия:

- `/dev/i2c-3` создаётся драйвером `i2c-rk3x` из узла `&i2c3` в DTS
  (`status = "okay"`, 100 кГц, `i2c3m1_xfer`); без узла демон не стартует;
- `/oem/usr/bin/oko-ec` собирается пакетом `project/app/oko-ec` и попадает в
  образ через `RK_BUILD_APP_TO_OEM_PARTITION=y`;
- opt-out — маркер `/userdata/oko-ec.disable` (демон не запускается, OSD
  остаётся на симуляции);
- `/userdata` должен быть смонтирован (`S21oko-ec` ждёт монтирования, как
  `S20oko-osd`);
- демон сам пишет `/tmp/oko-ec.pid`, `/tmp/oko-ec.json` и `/tmp/oko-ec.osd`;
  init-скрипт только читает PID-файл для `stop`/`status`;
- `oko-osd` использует `/tmp/oko-ec.osd`, пока он свежий (≤ 30 с) и `OK 1`:
  выводит строки SHT21 (температура/влажность), STM32 (напряжение/ток/
  температура/SOC/ячейки) и INA3221 (напряжение/ток/мощность); при ошибке
  датчиков или остановленном демоне возвращается к симуляции `T`/`BAT`.

- демон берёт неблокирующий `flock` `/run/oko-ec.lock` на каждый цикл;
  `oko-ec flash` держит тот же лок exclusive, поэтому демон пропускает циклы,
  пока идёт обновление STM32.
- `oko-osd` читает `/proc/rknpu/load` (если `rknpu.ko` загружен) и добавляет
  ` NPU NN%` к строке `CPU`; четвёртая строка OSD не добавляется.

### Прошивка контроллеров и STM8

- `divinus` (`/api/flash`) запускает `oko-flash` в фоновом потоке: сначала
  `S21oko-ec stop`, затем `focus_motor_suspend(1)` и `oko-motor`/`oko-ec flash`,
  после — `S21oko-ec start`, `focus_motor_suspend(0)`, `focus_motor_probe()` и
  принудительное обновление `firmware_status`.
- `oko-motor` и `divinus` сериализуют доступ к STM8 локом
  `/run/oko-motor.lock` (divinus — shared на чтение, `oko-motor` — exclusive).
- STM8 (адрес `0x60` на `/dev/i2c-3`): приложение при команде `0x07` пишет
  `0x42` в EEPROM `0x4010`, перестаёт кормить IWDG и сбрасывается; загрузчик
  стирает магию и остаётся в режиме обновления. Разметка: boot
  `0x8000–0x89FF`, заголовок `0x8A00`, приложение `0x8A10–0x9FFF`.
- `firmware_status` (0.2 Гц) читает `/tmp/oko-ec.json` для STM32 и `0x60`
  для STM8; во время прошивки STM8 пропускается (`focus_motor_suspended`).

### Обновление ПО (`oko-update`)

- `/usr/bin/oko-update` (оверлей rootfs) готовит microSD: проверяет манифест
  `oko-update.conf`, размеры (не больше полного раздела) и sha256 образов,
  кладёт `boot.img`/`oem.img`/`rootfs.img` в корень FAT и пишет `sd_update.txt`
  последним; состояние — `/run/oko-update.stage`, токен — `/run/oko-update.token`,
  блокировка — `/run/oko-update.lock`.
- `divinus` (`update.c`, `GET/POST /api/update*`) принимает пакет потоком на
  карту (обходя общий буфер 4 МиБ), запускает `stage`, выдаёт одноразовый токен
  и после `confirm=APPLY` вызывает `apply`; перезагрузка выполняется воркером
  после ответа API.
- `S20oko-update` требует смонтированный `/userdata` (как `S20oko-osd`) и
  вызывается до `S21appinit`, чтобы `GET /api/update` уже отдавал результат.
- `fw_setenv`/`fw_printenv` берут конфигурацию из `/etc/fw_env.config`
  (`/dev/mtd0`, env 256 КиБ) — она должна совпадать с env-разделом U-Boot.

### Модули ядра

- `video_rkisp` / `video_rkcif` зависят от `videobuf2-*` и модуля сенсора.
- `rockit.ko` зависит от результата детекции высоты сенсора (`/proc/rkisp-vir0`) и
  прошивки MCU `hpmcu_wrap.bin` (путь `./hpmcu_wrap.bin`, адрес `0xff6fe000`).
- `sc230ai.ko` — единственный сенсорный модуль в текущем образе; IQ-каталог
  `/oem/usr/share/iqfiles` содержит только
  `sc230ai_CMK-OT2115-PC1_30IRC-F16.json`. Остальные сенсорные `.ko`/IQ
  удаляются из oem при сборке (`__RUN_POST_CLEAN_FILES`), поэтому шаг 4
  `insmod_ko.sh` загружает только `sc230ai`, а шаг 7 не находит лишних
  модулей. Вендорские исходники и DTS других плат не изменяются.
- WiFi-модули зависят от `cfg80211`, а для RTL8723BS — ещё и от `mac80211` и
  крипто-модулей (`libarc4`, `aes_generic` и т.п.); состав определяется чипом.
  RTL8821CU (`8821cu.ko`) — USB-драйвер с cfg80211; `oko-wifi` работает через
  `wpa_supplicant -D nl80211`, `hostapd` и `dnsmasq`, поставленные пакетом
  `wifi_app` в rootfs, а `wireless-regdb` даёт `/lib/firmware/regulatory.db`.
  AP+STA для него не поддержан (`ap_st_unsupported`): драйвер не объявляет
  совместимые комбинации интерфейсов.
- **`amneziawg.ko` — условный модуль по требованию.** Флаг `RK_ENABLE_AWG=y`
  в активном board config включает сборку `drv_ko/amneziawg`; файл попадает в
  `/oem/usr/ko`, но `insmod_ko.sh` его не загружает. `oko-vpn` делает `insmod`
  при первом профиле `type=awg`; `lsmod` до этого пуст. Модуль и утилита `awg`
  должны быть одного поколения (v3.1), иначе пир отвергнет handshake.
- `hpmcu_wrap.bin` — прошивка встроенного MCU, загружается драйвером `rockit`.

### Сеть

- `oko-lunch.sh` вызывает `oko-net apply`; `S41dhcpcd` заменён заглушкой.
- `S45oko-vpn` выполняется после `S41dhcpcd`, ждёт default route до 60 с,
  запускает `oko-vpn autostart` (профили с `auto=1`) и `oko-vpn watchdog 30`.
  Watchdog считает профиль `ovpn` живым по pid-файлу
  `/var/run/ovpn-<profile>.pid` и перезапускает демон, если он упал.
  `S60openvpn` из пакета buildroot неактивен: `/etc/openvpn/` отсутствует,
  OpenVPN-клиентами владеет `oko-vpn` (`tun0`, конфиг `/userdata/vpn/tun0.conf`,
  учётные данные `/userdata/vpn/tun0.pass`).
  Профили и состояние маршрутов — `/userdata/vpn` (теряются при полной
  прошивке `update.img`, как и остальной `/userdata`).
  MAC хранится в env (`oko_mac`), поэтому не зависит от `/userdata` и
  переживает полную прошивку; DHCP-клиент один (`dhcpcd`), его client ID —
  MAC, а не DUID из `/var/db/dhcpcd` (иначе после перепрошивки менялся бы
  адрес). Настройки статического IP также лежат в env-разделе.
- `S97okoroute` запускается до `S98okowifi` и держит `oko-route monitor`:
  один default-маршрут на аплинк с метриками `oko_net_metric` (100) и
  `oko_wlan_metric` (600) из env, повторное выравнивание после renew DHCP,
  failover по недоступности шлюза (`ping -I`, 3 отказа → metric+10000,
  2 успеха → возврат, cooldown 30 с). `/etc/resolv.conf` пишет только
  `oko-route`: в `/etc/dhcpcd.conf` добавлен `nohook resolv.conf`, резолверы
  eth сохраняет хук `/lib/dhcpcd/dhcpcd-hooks/20-oko-route`, резолверы wlan —
  `/tmp/wlan.dns`; порядок — по эффективным метрикам, до трёх серверов.
  При `root=/dev/nfs` демон не трогает eth-маршрут и resolv.conf
  (наблюдение и лог). `oko-net apply` и `oko-wifi apply` вызывают
  `oko-route once` после настройки интерфейса. Равные метрики kernel не
  хранит в одной таблице, поэтому `oko-route` разводит их (wlan = +1).
- `S98okowifi` запускается после `S21appinit`; `insmod_wifi.sh` загружает USB
  драйвер фоном, поэтому скрипт ждёт `wlan0` до 30 с. STA ставит default
  route через `wlan0` с `oko_wlan_metric`; Ethernet остаётся приоритетным при
  меньшей метрике, при недоступном STA поднимается SoftAP `192.168.43.1/24`.
  SoftAP всегда WPA2-PSK: пароль берётся из `oko_wlan_ap_psk`, а при пустом
  значении — заводский `ybrjveytljdthzq` (публичный дефолт KI-030: сменить
  через `oko-wifi set`/`/api/wifi`, вернуть — `fw_setenv oko_wlan_ap_psk`).
  Открытой точки нет. SoftAP — управляющая сеть, не аплинк: `oko-route`
  учитывает wlan0 только
  при `wpa_state=COMPLETED`. Настройки — env `oko_wlan_*`, сканирование и
  SD-импорт — `/usr/bin/oko-wifi`.
- `oko-route` — единственный владелец weak-host защиты, когда eth0 и wlan0
  находятся в одной подсети. В `once` и в каждом витке `monitor` он
  идемпотентно пишет `net.ipv4.conf.{all,default}.arp_ignore=1` и
  `arp_announce=2`, а строгий `rp_filter=1` переводит в loose-режим `2`.
  Для интерфейсов с IPv4 он держит таблицы 100 (eth0) и 101 (wlan0) с
  connected-префиксом и default через шлюз, плюс правила `from <ip>/32`
  (100/200) и `iif <if>` (110/210), чтобы ответ уходил тем же интерфейсом.
  Пересборка выполняется только при смене штампа адрес/шлюз
  (`/run/oko-route/policy.stamp`); занятые чужие приоритеты обходятся
  выбором свободного номера (`/run/oko-route/policy.rules`). При
  `root=/dev/nfs` таблицы ставятся теми же, потому что их default совпадает
  с main и NFS-путь не меняется.
- `S49ntp`, `S50sshd`, `S50telnet` рассчитывают на уже поднятую сеть.

## 8. Источники и проверка

| Этап | Исходный файл |
|---|---|
| Конфигурация платы | `project/cfg/BoardConfig_IPC/BoardConfig-SPI_NAND-Buildroot-RV1106_Luckfox_Pico_Pro_Max-SC230AI.mk` |
| Окружение сборки | `tools/native/setup_host.sh`, `tools/native/env.sh` |
| U-Boot / ядро / cmdline | `project/build.sh` (генерация `S20linkmount`, `S21appinit`), `sysdrv/source/kernel/arch/arm/configs/rv1106-sc230ai.config` |
| inittab | `sysdrv/source/buildroot/buildroot-2026.08.3/package/busybox/inittab` |
| Init-скрипты (оверлей) | `project/cfg/BoardConfig_IPC/overlay/overlay-luckfox-buildroot-init/etc/init.d/` |
| Загрузка модулей | `sysdrv/drv_ko/insmod_ko.sh` |
| WiFi | `sysdrv/drv_ko/wifi/insmod_wifi.sh` |
| Приложение | `project/app/oko-lunch/files/oko-lunch.sh` |
| Вырезание из образа | `project/cfg/BoardConfig_IPC/oko-prune.list`, `project/build.sh` (`__RUN_POST_CLEAN_FILES`) |
| Сверка артефакта | `output/out/rootfs_uclibc_rv1106/etc/init.d/`, `output/out/oem/usr/ko/` |

Быстрая проверка после изменений:

```sh
# фактический список init-скриптов
ls output/out/rootfs_uclibc_rv1106/etc/init.d/S??*

# порядок загрузки модулей
grep -n "__insmod\|insmod_wifi" sysdrv/drv_ko/insmod_ko.sh

# наличие условных модулей
ls output/out/oem/usr/ko/ | grep -E "motor|hpmcu"

# зависимости приложения
grep -n "insmod_ko\|iqfiles\|divinus" \
  project/app/oko-lunch/files/oko-lunch.sh

# вырезанные из образа пути
tools/native/check_image_contents.sh
```