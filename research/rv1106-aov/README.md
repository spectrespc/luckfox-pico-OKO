# RV1106 AOV, HPMCU/LPMCU и JTAG: внешние материалы

## Вопрос

Что из внешних материалов по RV1106 AOV и MCU применимо к OKO:

- независимый AOV-проект `dehai168/rv1106-aov-ipc` (Pico Max + MIS5001);
- обсуждения Luckfox `#10` и `#99` (HPMCU/LPMCU, JTAG, toolchain, загрузка FW);
- `luyi1888/rv1106-mcu` (userspace-загрузчик MCU и blinky без idblock);
- `liamhays/rk3566-mcu` (устройство SCR1, загрузка, mailbox, таймер, поведение в suspend);

и подтверждается ли тезис, что HPMCU/LPMCU — «те же», что в RK3566, а для
корректного сна нужно периодически опрашивать периферию через MCU.

## Что это

**`dehai168/rv1106-aov-ipc`** — userspace-приложение `ipc_app` (~30 файлов C)
для Luckfox Pico Max (RV1106G3, 256 МБ, MIS5001, SPI NAND + TF), не форк SDK.
24 коммита, `main` = `07a2f553bc83eae8ccb3fa7a805403da6aef6dd7`, `LICENSE` в
корне **нет**. Правки ядра/DTS/U-Boot/Trust в репозитории не лежат — только
описаны в `docs/04-worklog.md` (75 сессий) и `docs/design/aov*.md`
(эти файлы удалены из снимка 2026-11-25 после переноса выводов).
Их «AOV» — это PMU-timer 1 fps + пользовательский `echo mem`; MCU-детекция
движения не сделана (для MIS5001 нет wakeup-прошивки), в soak'ах движение
эмулируется `debug_motion_interval`.

Локальная копия `../rv1106-aov-ipc` (pin тот же, `git status` чистый)
разобрана; после зачистки 2026-11-25 в `snapshot/dehai168-rv1106-aov-ipc/`
осталось 15 файлов (7 577 570 Б): AOV guide PDF, design-материалы
ISP-handover, storage/media/record/OSD/fMP4/RKNN и soak-скрипты.
Отработавшие `worklog`/`todolist`/`aov.md`, `aov_service.c`,
`network_service.c`, `detect_service.c` и `test_aov_fephy_off_mem.sh`
удалены — их выводы перенесены в этот README (см. «Проверенные факты»).
Лицензии нет; снимок включён по решению владельца проекта как read-only
research copy, не для переиспользования кода.

**Luckfox issues.** `#10` — про RISC-V MCU в RV1106: Rockchip не публикует
документацию на MCU; JTAG — IEEE 1149.1, двухпроводный SWD/cJTAG; в `PMU_SGRF`
есть `LPMCU_BOOT_ADDR`, но все известные бинарники Rockchip грузятся в HPMCU.
`#99` — практика: `mcuload` грузит blinky в `0xff6c0000`; найден HPMCU JTAG
(`GPIO1_B2/B3`, `devmem 0xff538008 32 0xff003300`, IDCODE `0xDEB11001`);
toolchain — xPack `riscv-none-embed-gcc 10.2.0-1.2`; HPMCU и ARM имеют общую
карту памяти; отдельно упомянут `RK3566_AMP_SDK` как источник blinky.

**`luyi1888/rv1106-mcu`** — минимальный `mcutool` (GPL-3.0) и blinky-бинарь.
Грузит FW в SRAM `0xff6c0000` через `/dev/mem`, без idblock: сброс
(`0xff3b8a04`), cache-окно (`0xff040024/28`), boot address (`0xff076044`),
release. Последовательность повторяет
`u-boot/arch/arm/mach-rockchip/rv1106/rv1106.c`.

**`liamhays/rk3566-mcu`** — самые подробные публичные заметки (GPL-3.0) по
SCR1 в Rockchip: RV32IMC, 3 стадии, только machine mode, 16-линейный IPIC,
загрузка по 64-КБ границе, `SYSTEM_SRAM` 64 КБ, `PMU_SRAM` 8 КБ только secure,
DDR — только данные, таймер `0xFE7F0000`, INTMUX `0xFE790000`, mailbox
`0xFE780000`, PMU-биты пробуждения MCU. Там же важный отрицательный результат:
на RK3566 MCU **выключается** при suspend (TF-A запрашивает bus idle для
`BIU_BUS` и `BIU_SECURE_FLASH`), поэтому использовать MCU во сне нельзя.

Лицензии: `rv1106-mcu` и `rk3566-mcu` — GPL-3.0; конфиги OpenOCD —
`GPL-2.0-or-later` (SPDX в файле); у `rv1106-aov-ipc` лицензии нет, поэтому
его 15 выбранных файлов включены в `snapshot/` по решению владельца проекта
как read-only research copy, не для переиспользования кода.

**`RV1106 TRM V0.3 Part1`** — 877 страниц, 2022-03-24, основной первоисточник
по PMU/CRU/GRF/MCU/I2C/SPI. Для темы важны: PMU (гл. 7, с. 258–280), MCU
Subsystem (гл. 8, с. 281–298), I2C (гл. 15, с. 444–460), SPI (гл. 23,
с. 747–762), PMU_GRF (с. 160–169). TRM прямо говорит о трёх доменах
`VD_CORE`/`VD_LOGIC`/`VD_PMU` и о clamp `VD_PMU` перед power off `VD_LOGIC`.

**`RV1106 Datasheet Rev 1.8`** (2025-03-12, 25 страниц, зеркало
`atta.szlcsc.com`) — 3 домена `VDD_ARM`/`VDD_LOGIC`/`VDD_PMU`, 8 КБ PMU SRAM,
таблица питания и распиновка. Ключевое для H2: I2C3 M1 — GPIO1_D3/D2
(pins 85/86), их IO-питание `GPIO1_VCC3V3` (pin 81), отдельное от
`DVDD_i`/`VDD_LOGIC`; I2C1 — в PMU-блоке, на GPIO0_A5/A6.

**`RV1106 Datasheet Rev 2.0`** (2026-04-02, 31 страница, зеркало `rockchip.fr`)
— редакция, где в §2.1 order info сведены все три заказные версии:
`RV1106G2` (QFN128, `Cortex A7 + MCU + 1.0 TOPS NPU + 1Gb DDR3L + 5 МП@30`),
`RV1106G3` (QFN128, `Cortex A7 + MCU + 1.0 TOPS NPU + 2Gb DDR3L + 8 МП@15`) и
`RV1106` (BGA313, внешняя DDR2/DDR3/DDR3L/DDR4). Там же §2.2 top marking,
§2.3 package dimension и §2.6 pin number list для G2/G3. Относительно Rev 1.8
исправлена оценка NPU: у обеих SIP-версий 1.0 TOPS (в Rev 1.8 у G2 было
0.5 TOPS). Наш DUT (Luckfox Pico Max) несёт именно `RV1106G3`: 2 Гбит
DDR3L в корпусе, то есть 256 МБ ОЗУ.

**`rkbin/doc/release/RV1106_EN.md`** — журнал версий RV1106-бинарей. Для темы:
`hpmcu_wakeup_v1.00` (первый HPMCU sleep wake-up), `ddr_*_v1.15`
(конфигурация таймеров под suspend/resume), `ddr_924MHz_tb_v1.13`
(DDR sleep/resume), `hpmcu_wrap_v2.03rc4` (AVS-флаг не восстанавливался после
resume). Локальный `rkbin` уже содержит DDR v1.15, wakeup v1.00 и
`hpmcu_tb_sc230ai_v1.90`; upstream новее по wrap, DDR v1.16 (OTP) и TEE/SPL,
но принципиально новых записей по PMU-сну нет.

**`Rockchip I2C Developer Guide V2.2.0`** (2021-12-29, 14 страниц, public).
Даёт диагностическую карту `ipd`/`state`, NACK/timeout cases и требования к
pull-up/rise/fall. Исходный URL отдаёт 403; копия пользователя
`/home/spectre/Rockchip_Developer_Guide_I2C_EN.pdf` (315 278 Б, sha256
`c3f463…`) включена в `snapshot/rockchip-i2c-guide/` и **побайтово
совпадает** с зеркалом `as-jackson/Rockchip-Docs` (pin `a1717bfc…`).

**`linux-rockchip 029415`** (2022-02-10, Jon Lin) — патч
`spi: rockchip: Suspend and resume the bus during NOIRQ_SYSTEM_SLEEP_PM ops`.
Обоснование: wakeup-обработчик не должен трогать SPI, пока шина в suspend;
поэтому `SET_NOIRQ_SYSTEM_SLEEP_PM_OPS` и прямые clk disable/enable.

**`as-jackson/Rockchip-Docs`** — публичное зеркало документации Rockchip
(`en/` + `cn/`, pin `a1717bfc…`). Для темы отобраны 5 public-документов:
Pinctrl V1.0.0 (RV1106 Linux 5.10), IO-Domain V1.0.1, Power Analysis V1.0.1,
Camera Troubleshooting Linux 5.10 V1.0.1 (RV1106/RV1103) и RGA IM2D V2.2.3.
`SOC_Internal_MCU_CN` (V1.0.0, 2024-05-27) просмотрен, но **не копировался**:
помечен «内部资料» и прямо исключает PMU/DDR MCU из публичного описания; его
факты пересказаны ниже.

**`D-Robotics/x5-libcam-sensor`** — userspace sensor-модули для Horizon X5
(pin `8c41592…`). Для SC230AI полезны `sc230ai/inc/sc230ai_setting.h`,
`sc230ai/sc230ai_utility.c`, `sc230ai/MaybeUsed` и
`sc230ai_v4l2/sc230ai_camera_helper.c`: frame-sync master/slave, динамическая
смена FPS через VTS, DOL2-таблица и gain LUT. Код проприетарный (Horizon,
all rights reserved), включён по решению владельца как read-only research copy.

**`Lanxin-MRDVS/CameraSDK`** — SDK для RGBD/dToF-камер Lanxin (pin `e021eba…`),
без SC230AI/RV1106-кода: только готовые библиотеки, C/C++/Python/ROS-обёртки.
Для OKO не используется.

## Выводы для OKO

### Переносимо

| Что | Зачем OKO | Ограничение |
|---|---|---|
| **HPMCU JTAG** | Сейчас MCU отлаживается только по UART2 и косвенным признакам; JTAG даёт halt/step/регистры | Нужен cJTAG-адаптер (DirtyJTAG/J-Link) и освобождение UART2; `devmem 0xff538008 32 0xff003300`, IDCODE `0xDEB11001`; в U-Boot дополнительно `mw.l 0xff076040 0xffff0002` |
| **Загрузка FW через `mcutool`** | Позволяет гонять тестовую прошивку в SRAM без пересборки idblock и без NAND | Только на debug-образе: адрес `0xff6c0000` и сброс HPMCU конфликтуют с AOV-раскладкой OKO (`HPMCU` из idblock, `rtos@40000`) |
| **SCR1/toolchain** | Подтверждает, что OKO использует правильное семейство: RISC-V, xPack 10.2.0, `-march=rv32imc -mabi=ilp32 -misa-spec=2.2` | Флаги из RK3566-заметок; наш `defconfig` уже `CONFIG_ARCH_RISCV=y`, toolchain тот же |
| **Mailbox/PMU wake** | Концептуальная схема «MCU → PMU → AP»: `PMU_INT_MASK_CON`/`PMU_WAKEUP_INT_CON`/`PMU_WAKEUP_INT_ST`, soft IRQ | Адреса RK3566 (`0xFDD9xxxx`, `0xFE780000`) к RV1106 напрямую не применимы; на RV1106 у OKO свой mailbox-протокол (`-h-wait-`/`-h-mbox-`) |
| **LPMCU register map** | В вендорском HAL OKO уже есть `LPMCU_BOOT_ADDR`, soft IRQ, reset-hold и `WFI_HALTED` — это готовая отправная точка для эксперимента | TRM p279 §7.6.2 подтверждает роль LPMCU в software low-power procedure; ISA/debug не описаны, прошивки/драйвера нет; формат `BOOT_ADDR` (20 бит) не подтверждён |
| **AOV-чеклист dehai** | Независимо подтверждает обязательные шаги: deep + `rockchip,rv1106`, FE-PHY off, PMU `ms×32`, `last_resume_reason`. Итог 2026-11-24/25: «PMU `ms×32`» перенесён в divinus (счётчик 32 кГц), кадентность и motion-resume подтверждены; FE-PHY и `last_resume_reason` стендом отвергнуты; deep+compatible и LPMCU изложены в разделах «Переносимо» и «Про периодический опрос» | Код не переносить: лицензии нет, другой сенсор, MCU-детекции нет; снимок удалённых частей заменён выжимкой фактов в этом README |
| **Медиа-грабли (вне AOV)** | Полезный regression-чеклист: VI NV12 через `GetChnFrame` ненадёжен, RGA-цель только MMZ, `MmzFlushCache(RK_FALSE)`, stride/UV по `vir_height`, не блокировать `GetStream`, stage MP4 на TF, OSD `pos` кратен 16, fMP4 `trun=0x701`, RKNN грузить лениво | Это их выводы для MIS5001/их сборки; в OKO часть уже решена иначе |

### HPMCU/LPMCU vs RK3566

| Параметр | RK3566 (заметки) | RV1106 |
|---|---|---|
| Ядро | SCR1, RV32IMC, 3 стадии | HPMCU — RV32I+M+C, 3 стадии, 16 КБ cache, INTMUX (TRM p281); LPMCU — отдельного ISA/debug-раздела в TRM нет |
| Загрузка | `GRF_SOC_CON4`, старшие 16 бит, граница 64 КБ | `SCR1_BOOT_ADDR` в SGRF, default 0, trap `0x001001C0` (TRM p298); OKO: `CORE_SGRF+0x44`, `0x40000` |
| Reset/release | `CRU_SOFTRST_CON26` | `CORECRU_SOFTRST_CON01` (`0xff3b8a04`) |
| Память | `SYSTEM_SRAM` 64 КБ, `PMU_SRAM` 8 КБ secure | `SYSTEM_SRAM` 256 КБ @`0xFF6C0000`, `PMU_SRAM` 8 КБ @`0xFF670000` (TRM p12–13); окно `rtos@40000` (OKO) |
| Mailbox | `0xFE780000` | свой протокол OKO (`-h-wait-`/`-h-mbox-`); PMU_MAILBOX @`0xFF378000` (TRM p12–13) |
| Suspend | MCU выключен (TF-A bus idle) | HPMCU живёт, владеет ISP/sensor |
| JTAG | GPIO0 (на Quartz64 не выведен) | HPMCU: m0 GPIO1_B2/B3, m1 GPIO3_A6/A7; LPMCU: m0 GPIO1_B2/B3, m1 GPIO3_A4/A5; для HPMCU включить `CORE_SGRF CPU_CTRL_CON[1]` (TRM p296) |

TRM (гл. 7–8) уточняет: в RV1106 документирован **один MCU Subsystem —
HP_MCU** (HPMCU, RV32I+M+C, 16 КБ cache, INTMUX). LPMCU нарисован внутри
PMU-блока и имеет `LPMCU_BOOT_ADDR`, soft IRQ, reset-hold и `WFI_HALTED`, но
отдельной главы об его ISA/debug нет. Поэтому «HPMCU/LPMCU — те же SCR1, что в
RK3566» верно только для HPMCU; LPMCU — контроллер в PMU-блоке, а не второй
документированный SCR1.

### TRM/даташит: что подтвердилось и что опровергнуто

- **Deep действительно отключает логику.** PMU поддерживает `VD_CORE`,
  `VD_LOGIC`, `VD_PMU` (TRM p258); `PMU_CRU_PWR_CON0` содержит
  `power_off_ena`, `input_clamp_ena`, `osc_dis_ena`, `alive_32k_ena`
  (TRM p274–275). OKO ставит `POWER_OFF | INPUT_CLAMP | OSC_DIS` в
  `pmu_sleep_config()` — это отключение/изоляция логики.
- **Но это происходит на каждом deep-входе, а не через 60 с.** PMU FSM
  запускается по `PMU_PWR_CON[0]` + WFI и проходит состояния SCU → bus → DDR →
  power gating → clock/reset → sleep (TRM p258–262). «60 с» — это
  `PMU_WAKEUP_TIMEOUT_CNT` (offset `0x48`, reset `0x5DC0`), который divinus
  перепрограммирует в `wake_interval_s × 32`; это таймер **пробуждения**, а не
  порог углубления сна.
- **I2C1 — особый случай.** На блок-диаграмме PMU (TRM p258) `I2C1` находится
  внутри PMU-блока вместе с LPMCU, HPTIMER, PMU_WDT и PMU_MAILBOX. У I2C1 есть
  отдельные PMU hold/reset-биты (`PMUGRF_SOC_CON4/5`). Поэтому «все I2C0–I2C4
  в VD_LOGIC» неверно: I2C1 — PMU-блок, I2C3 — вне его (логика).
- **Пины I2C3 — не VD_LOGIC.** Даташит Rev 1.8 (p17, p20): I2C3 M1 — это
  GPIO1_D3 (SCL, pin 85) и GPIO1_D2 (SDA, pin 86), их IO-питание —
  `GPIO1_VCC3V3` (pin 81), отдельное 3.3 В от `DVDD_i`/`VDD_LOGIC`
  (0.81–0.95 В). Контроллер I2C3 — вне PMU-блока (логика), но пады — на
  отдельной 3.3 В линии; теряются ли они одновременно, зависит от платы, а не от PMU
  power-off. IOMUX для I2C3 M1 — `VENCIOC_GPIO1D_IOMUX_SEL_L` (TRM p457),
  домен этих регистров даташит не уточняет.
- **SPI0/SPI1 к H2 не относятся.** На этой плате `&spi0` disabled, `spi1`
  disabled, NAND — на `&sfc`. Отдельный патч linux-rockchip 029415 объясняет,
  зачем SPI-драйверу `SET_NOIRQ_SYSTEM_SLEEP_PM_OPS`: wakeup-обработчик не
  должен трогать шину, пока она в suspend. Наш `spi-rockchip.c` уже содержит
  эту схему.

### I2C3/H2: диагностика по TRM и I2C guide

TRM (гл. 15, p444–457) и Rockchip I2C Developer Guide (V2.2.0) дают более
точную карту, чем «VD_LOGIC/60 с»:

- `RKI2C_DBGCTRL` (offset `0x224`, TRM p455) имеет `nak_release_scl`:
  `0` — **удерживать SCL низким после NACK**, `1` — отпускать. В
  `i2c-rk3x.c` обращений к `0x224` нет; драйвер использует
  `REG_CON1_NACK_AUTO_STOP` (offset `0x228`) при `autostop_supported`, иначе
  `rk3x_i2c_stop()`. Если NACK пришёл без auto-stop, SCL может остаться
  низким — это проверяемая гипотеза H2, а не установленный факт.
- `ipd` в логе i2c-rk3x (I2C guide §6.1.2):
  `0x00` — IOMUX/pull-up/clock/периферия; `0x10` — CPU не отвечает на IRQ;
  `0x80` — SCL удерживает slave. `state=1` — SDA low, `state=2` — SCL low,
  `state=3` — обе. В KI-080 зафиксировано `SCL=0` и освобождение линии при
  unbind **мастера**, то есть мастер/пад, а не подтверждённый slave.
- `RKI2C_DBGCTRL` также даёт `h0_check_scl`, `flt_en`, `slv_hold_scl_th`
  (TRM p455); `RKI2C_SCL_OE_DB` — debounce slave hold (TRM p452).
- I2C guide требует pull-up и контроля `i2c-scl-rising-time-ns`/
  `i2c-scl-falling-time-ns` (p2, §2.1). В нашем `&i2c3` задан только
  `clock-frequency = <100000>`; rise/fall не измерены.
Полная карта отказов из guide (полезно для H2):

- NACK (`-ENXIO`): неверный адрес; slave без питания или с неверной
  последовательностью питания; несовместимая тайминг-схема (slave ждёт STOP,
  а получает repeated START); внешний сигнал/помеха — смотреть осциллографом.
- Timeout `ipd=0x00`: ошибка IOMUX SCL/SDA; неверное или отсутствующее pull-up;
  линию держит периферия; не включён или слишком медленный `clk_i2c`;
  одновременно выставлены `CON_START` и `CON_STOP`.
- Timeout `ipd=0x10`: контроллер исправен, но CPU не обслуживает IRQ — cpu0
  заблокирован или IRQ замаскирован; смотреть `/proc/interrupts`.
- Timeout `ipd=0x80`: SCL удерживает slave; искать исключением или
  последовательным резистором (≥1/20 от pull-up) + осциллограф; часто
  просаживается SDA.
- `state=1` — SDA low, `state=2` — SCL low, `state=3` — обе.
- Режимы: TX `I2C_CON[1:0]=00`, mix `01/11`, RX `10`; максимум 32 байта за
  транзакцию; `SCL = clk_i2c / (8*(CLKDIVL+1+CLKDIVH+1))`, `clk_i2c`
  100–200 МГц (TRM p444–450).
- `i2c-gpio` (GPIO-эмуляция) в guide считается медленной и не рекомендуется,
  но именно ей можно сделать bit-bang recovery (стандартные 9 тактов SCL),
  если контроллер залип.
- `i2c-tools` (`i2cdetect`, `i2cdump`, `i2cset`, `i2cget`, `i2ctransfer`) —
  штатная проверка после resume.

- Следующий диагностический набор: прочитать `RKI2C_IPD`, `RKI2C_STATUS`,
  `RKI2C_DBGCTRL` сразу после отказа; сравнить с `ipd`/`state`; проверить
  `nak_release_scl=1`; снять SCL/SDA/3V3 осциллографом; только потом делать
  вывод о slave/питании.

### rkbin: что применимо к AOV

- `rv1106_hpmcu_wakeup_v1.00` (2023-08-12) — первый вендорский HPMCU
  sleep wake-up; это базовая линия для наших wakeup-образов.
- `rv1106_ddr_*_v1.15` (2023-12-21) — «Modify timer configuration to fit
  suspend & resume requirements»; локальный `rkbin` уже содержит DDR v1.15.
- `rv1106_ddr_924MHz_tb_v1.13` (2023-07-10) — «Supports DDR sleep and resume»;
  тоже уже покрыто v1.15.
- `rv1106_hpmcu_wrap_v2.03rc4` (2026-03-12) — «Fix avs flag not resumed after
  suspend»; относится к wrap-образу, не к нашему wakeup/tb. Если будем
  использовать wrap, версию стоит обновить.
- `rv1106_hpmcu_tb_sc230ai_v1.90` (2023-12-15) — наш текущий TB-образ;
  upstream-запись про fastae V2.3.2-rc1.

### Вендорский AP-side AOV-сэмпл

Полный Rockchip-сэмпл `project/app/aov_sample` (LubanCat RV06 SDK, он же в
jetkvm/rv1106-system) сохранён отдельной темой:
[`../rv1106-aov-vendor-sample/README.md`](../rv1106-aov-vendor-sample/README.md).
Кратко: вендорский AOV держит процесс живым, паузит AIQ
(`rk_aiq_uapi_sysctl_pause/resume` + `stop/startMotionDetect`) и вычитывает
кадры перед `mem`, а не делает `RK_MPI_SYS_Exit`/VI stop.

Ревизия AIGLASS `AIGLASS_DEV_ENV` (RV1106B/RV1103B SDK V1.0.0, 2024-10-12)
добавила к этому детерминированное ожидание `bind`/`unbind` по
`NETLINK_KOBJECT_UEVENT`, `BindUsb/UnbindUsb` и `sample_aov_bind_test`; разбор
и решение по переносимости — там же, в
[`../rv1106-aov-vendor-sample/README.md`](../rv1106-aov-vendor-sample/README.md).
PDF этой ревизии (API-Differential, Rockit Runtime, VENC, AOV EN V1.1.0 и
другой выпуск Camera trouble-shooting) лежат в
`snapshot/rockchip-docs-aiglass/`.

### Что взять из кода и скриптов dehai

Ссылки на файлы и номера строк ниже — из снимка до зачистки 2026-11-25:
сами `aov_service.c`, `network_service.c`, `detect_service.c`, `aov.md`,
`worklog` и `todolist` удалены, факты сохранены в этом разделе и в
«Проверенные факты».

- **Порядок `prepare_sleep`** (`src/aov/aov_service.c:350-390`): остановить
  preview → завершить event-запись → оставить motion armed (ring пополняется
  через VENC) → FE-PHY off → `SingleFrame` без media-loop / `MultiFrame` с
  media-loop → `storage_prepare_suspend`; при ошибке storage — восстановить
  сеть и уйти в FAULT.
- **PMU timeout** (`aov_service.c:332-348`): `io -4 0xff300048 ms*32`;
  `write_mem_suspend()` пишет ровно 3 байта `"mem"` в `/sys/power/state`
  (`:393-410`). `allow_mem_suspend=0` — dry-run без `mem` (`:431-436`).
- **FE-PHY** (`src/system/network_service.c:489-526`): `wakeup=disabled` →
  `ip link set eth0 down` → unbind `ffa80000.ethernet` из
  `rk_gmac-dwmac`; на пробуждении GMAC **остаётся unbound** на все циклы
  (`:528-536`), rebind + `wakeup=enabled` + link up только при выходе из AOV,
  DHCP отложен (`:538-575`).
- **SD/TF** (`src/system/storage_service.c:663-748`): `umount`, при busy —
  `umount -l`; найти `mmcblkXpN` через `/proc/mounts`/sysfs, unbind
  `dwmmc_rockchip`/`rockchip-dw-mshc`; на resume — bind и до 30 попыток
  `mount` с шагом 100 мс.
- **Медиа**:
  - JPEG combo (`src/media/media_service.c:430-495`): slave JPEG VENC
    привязывается к master H.264/H.265 через `VENC_SetComboAttr`, порядок
    `StartRecvFrame` → `SetComboAttr` → `StopRecvFrame`; `VI_GetChnFrame` не
    нужен.
  - `VENC_GetStream`-поток (`:674-734`) копирует пакет и вызывает listeners
    **до** `ReleaseStream`; поэтому listener обязан не блокироваться.
  - NV12 для NPU (`:1636-1759`): `GetHorStride(vir_width)`, RGA
    `importbuffer_fd`/`physical`, цель — `MmzAlloc_Cached`, `imcopy`,
    `MmzFlushCache(RK_FALSE)`, проверка средней Y.
  - `media_isp_single_frame`/`multi_frame` — это AIQ pause/resume
    (`:1814-1836`), а не VI stop/start.
- **Запись** (`src/record/record_service.c`): stage в
  `<records>/.stage`, финальное имя через `rename` (атомарно на TF)
  (`:232-282`); writer thread и очередь с drop при переполнении
  (`:301-364`, `:539-541`); ждать keyframe; пейсинг под `main_fps`, потому
  что `rkmuxer` штампует 1/fps независимо от PTS (`:505-556`); пустой
  prerecord не должен сбрасывать `waiting_key` (`:558-605`).
- **OSD** (`src/media/media_osd.c:163-183`): `pos_x/pos_y` выравниваются
  `& ~15`; комментарий ссылается на `rk_comm_rgn.h` (OVERLAY stPoint X/Y
  должны быть 16-aligned на VENC).
- **fMP4** (`src/web/fmp4_mux.c:499-586`): `trun` flags `0x00000701`
  (data-offset + duration + size + flags), key sample `0x02000000`,
  non-key `0x01010000`, `tfdt` v1, duration `90000/15`; 15 fps зашито.
- **IVS** (`src/detect/detect_service.c:306-380`): `IVS_MODE_MD_OD`,
  `MDInterval=5`, `MDNightMode`, `ODPercent=7`, пороги
  `ThreshSad 96/72/48/40/24` по чувствительности; bind VI2→IVS
  (`:383-391`).
- **RKNN** (`src/face/rknn_face.c:144-229`): `rknn_init` из файла,
  `RKNN_QUERY_NATIVE_OUTPUT_ATTR` + `rknn_create_mem`/`rknn_set_io_mem` для
  всех выходов, `size_with_stride`; модель `yunet_320.rknn`.
- **Watchdog** (`scripts/ipc_watchdog.sh`):
  `LD_LIBRARY_PATH=/oem/usr/lib:/oem/lib`, `flock /var/run/ipc_app.lock`,
  остановка конфликтующего `rkipc`, лог-ротация 32 КБ; `/userdata` — 2.2 МБ
  UBIFS.
- **AOV defaults** (`config/default_config.json:147-157`): `suspend_ms=1000`,
  `event_fps=25`, `quiet_sec=30`, `event_record_sec=10`,
  `max_cycles_before_reinit=40`, `down_eth=true`,
  `allow_mem_suspend=false`, `debug_motion_interval=4`.
- **Реальный wake reason**: `aov_poll_wake_reason()` возвращает
  `AOV_WAKE_MOTION` только при `debug_motion_interval`, иначе `UNKNOWN`
  (`aov_service.c:277-286`) — MCU `shared_data.md_flag` без MIS5001 FW не
  читается.

### Rockchip-Docs: что ещё пригодилось

- **`SOC_Internal_MCU_CN` (V1.0.0, 2024-05-27, «内部资料»).** Гайд описывает
  только открытый **BUS MCU**; PMU MCU и DDR MCU явно исключены как
  «特定功能专用的 MCU». Это ещё одно подтверждение, что LPMCU/HPMCU RV1106
  нельзя считать документированными по этому гайду. Полезное: AP и MCU часто
  делят один JTAG, переключаемый через GRF (пример RK3576:
  `SYS_GRF_SOC_CON7`, `GPIO2A_IOMUX_SEL_L`), но для RV1106 значения нужно
  брать из TRM, а не из примера.
- **Pinctrl (V1.0.0, 2022-05-10; документ покрывает RV1106 Linux 5.10,
  пример PD — RK3588).** GPIO0 — в `PD_PMU`, GPIO1–GPIO4 — в `PD_BUS`; SMT
  для SDA/SCL I2C улучшает сигнал; states
  `default/init/idle/sleep`; есть userland `iomux` для проверки/установки
  mux. Контроллеры GPIO1–4 в logic domain, но пады I2C3 дополнительно
  питаются `GPIO1_VCC3V3` — это разные вещи.
- **IO-Domain (V1.0.1, 2021-05-28).** `vsel` в GRF/PMUGRF: 1 = 1.8 В
  (1.62–1.98), 0 = 3.3 В (3.00–3.60); драйвер
  `drivers/power/avs/rockchip-io-domain.c` привязывает supply к regulator и
  обновляет `vsel` по notify. Для I2C3 проверить `GPIO1_VCC3V3` и
  соответствующий `vsel`, а не только IOMUX. Список SoC в документе старый
  (RV1106 там нет), поэтому это методика, а не RV1106-специфика.
- **Power Analysis (V1.0.1, 2021-04-29).** Методика: VD/PD, static/dynamic,
  последовательный резистор 0.01 Ом, многоканальный PowerMeterage (20
  каналов), обязательная запись температуры; пример `VD_LOGIC` (I2C, SPI,
  GMAC, USB, EMMC...) и `VD_PMU` (PMU, SRAM, GPIO, PVTM) — это пример RK3399,
  не RV1106, но структура подходит для таблицы AOV-потребления.
- **Camera Troubleshooting Linux 5.10 (V1.0.1, 2024-05-14;
  RV1106/RV1103).** Чеклист sensor I2C: 7-bit адрес, 24 МГц mclk, VDD и
  порядок питания; `i2ctransfer`/`media-ctl`; `select timeout` на MIPI/ISP;
  увеличение ISP frequency; fast boot; режимы sensor sleep/reset/standby и
  `rockchip,camera-module-stb`. Прямо применимо к OKO при отладке SC230AI и
  AOV-пайплайна.
- **RGA IM2D (V2.2.3, 2024-03-06).** Таблицы alignment/stride по версиям
  RGA; API `importbuffer_T`/`wrapbuffer_handle`/`imcopy`. Для RV1106
  проверить версию RGA и требования к NV12 stride; в коде dehai используется
  `GetHorStride` и MMZ-цель.

### SC230AI: что даёт X5 libcam

| Параметр | X5 `sc230ai` | OKO `sc230ai.c` |
|---|---|---|
| Linear init | 170 регистров; явно HTS `0x320c/d=0x0960`, MIPI `0x3018/19`, начальные gain `0x3e06/07/09`, sync-дефолты | 143 регистра; HTS/MIPI/начальные gain не пишутся, полагается на default/контролы |
| Sync master | `0x300a=0x24`, `0x3032=0xa0`, `0x3225=0x30`; edges `0x3216/17`, `0x322e/2f` | только `0x300a/0x3032/0x3222`; нет `0x3225` и программируемых edges |
| Sync slave | `0x300a=0x20`, `0x3032=0x20`, `0x3222=0x01`, `0x3230=0x00`, `0x3231=0x04`, `0x3224=0x82/0x92`, `0x320f=0x64` | `0x300a/0x3222/0x3224/0x3614`; нет `0x320f/0x3230/0x3231` |
| HDR | DOL2: `0x301f=0x29`, VTS `0x092e`, 2 lane 10-bit | SHDR/DCG: `0x301f=0x06`, VTS `0x08ca` |
| FPS | `vts=33750/fps`, `0x320e=(vts>>8)&0x7f`, `0x320f=(vts&0xff)-2` | V4L2 vblank/exposure |
| Gain | LUT + helper 1/2/3.1/6.2/12.4/24.8/49.6/99.2 | `sc230ai_get_gain_reg()` — та же лестница до ~1587.2 |
| Exposure | `lines_per_second=33750`, `VTS=1125`, max 1012 (10 мс) для 30 fps; DOL2 `2*VTS-8` | V4L2 max `vts-5` |
| Power | GPIO toggle + 100 мс | regulator/clock/reset |

Что взять:

- **Frame-sync master/slave.** В `sc230ai_setting.h:26-34` описан FSIN:
  `0x300a=0x24` (output), `0x3032=0xa0` (vsync_tc_en), `0x3225=0x30`
  (vsync_end_man_en), `0x3216/17` — rising edge, `0x322e/2f` — falling edge.
  При 30 fps строка ≈29.6 мкс; высокий уровень FSIN по умолчанию ≈118 мкс,
  `0x322f=0x03` → ≈148 мкс, `0x322f=0x04` → ≈178 мкс. В slave-таблице
  (`:214-398`) есть `0x320f=0x64` («синхронизировать внутреннюю частоту с
  trigger»), `0x3230=0x00`, `0x3231=0x04`, `0x3224=0x82` (efsync) / `0x92`
  (fsync).
- **OKO:** `sc230ai.c:389-410` master ставит только `0x300a/0x3032/0x3222`,
  slave — `0x300a/0x3222/0x3224/0x3614`. Если включать
  `RKMODULE_SET_SYNC_MODE`/`rockchip,camera-module-sync`, эти регистры —
  первый кандидат на стендовую проверку. Сейчас DTS sync-режим не задаёт,
  поэтому путь не активен.
- **Dynamic FPS.** `sc230ai_utility.c:549-591`: `vts=33750/fps`,
  `0x320e=(vts>>8)&0x7f`, `0x320f=(vts&0xff)-2`. Может быть проще V4L2
  vblank для 1/5/10 fps, но проверить взаимодействие с AOV/ISP/VENC.
- **Exposure/gain.** `sc230ai_utility.c:253-277` задаёт `lines_per_second`,
  VTS, max exposure 1012 (10 мс) и DOL2 long max. 10 мс — ограничение
  заказчика X5, не SC230AI; для AOV в темноте OKO может хотеть длиннее.
  `MaybeUsed` и `sc230ai_camera_helper.c:16-86` дают piecewise gain; OKO уже
  реализует ту же лестницу — полезно для сверки границ/округления.
- **DOL2 не смешивать с SHDR/DCG.** X5-таблица — DOL2 (`0x301f=0x29`,
  VTS `0x092e`), OKO — SHDR/DCG (`0x301f=0x06`, VTS `0x08ca`). Для DOL2
  нужна поддержка в rkisp/AIQ; просто подставить таблицу нельзя.
- **Init-таблицу** менять только после дампа регистров на стенде: X5 явно
  пишет HTS/MIPI/начальные gain, OKO полагается на default. Если появятся
  редкие сбои старта — сравнить `0x3018/19`, `0x320c/d`, `0x3e06/07/09`,
  `0x3614`.

### Не переносимо / ограничено

- **«HPMCU/LPMCU — те же, что в RK3566».** Общее — только ядро **SCR1
  (RV32IMC)**: это подтверждают и `luyi1888` («same RISC-V core exists in
  RK3568/RV1126/RV1106»), и RK3566-заметки. Интеграция другая: загрузка,
  адреса, mailbox, PMU и power domains. Для **LPMCU** TRM подтверждает только
  роль в software low-power procedure (p279 §7.6.2); ISA/ядро/debug не
  описаны, в issue #10 это лишь догадка («same as HPMCU at lower frequency or
  completely different»).
- **«MCU выключается в suspend» (RK3566).** К RV1106 это не переносится:
  вендорский AOV на RV1106 специально держит HPMCU живым, пока AP в `mem`, и
  передаёт ему ISP/sensor. OKO KI-072 воспроизводит ту же модель.
- **RK3566-примеры.** Адреса `0xFDC60000`, `0xFDCC0000`, `0xFE780000`,
  `GRF_SOC_CON4` — это RK3566; на RV1106 другие регистры (`CORE_SGRF+0x44`,
  `CORECRU+0x...`, `0xff076040`).
- **`mcu1` в вендорском FIT — не LPMCU.** В `rv1106.c`
  `spl_fit_standalone_release()` для `mcu0` делает reset/release, а для `mcu1`
  только пишет адрес — и **оба** пишут `CORE_SGRF_HPMCU_BOOT_ADDR`. То есть
  второй образ (wakeup) — тоже HPMCU, а не LPMCU.
- **Код dehai.** Нет `LICENSE` (по умолчанию all rights reserved) — копировать
  нельзя; кроме того, MIS5001 и PMU-only путь не доказывают поведение SC230AI.

### Про «периодический опрос периферии через HPMCU/LPMCU»

В доступных первоисточниках это **не подтверждено**:

- официальный AOV-гайд Rockchip (V1.0.4) не говорит об опросе: он требует
  вычитать остатки кадров, остановить субпоток, выгрузить SD/Ethernet/audio,
  затем отдать ISP MCU на один/несколько кадров и уйти в `mem`;
- вендорский AOV на RV1106 — **не** событийная схема: это цикл «сон →
  пробуждение по PMU-таймеру → один кадр → сон», MCU считает MD только в окне
  пробуждения и сам глушится (`stream.c:640-643`); «HPMCU владеет ISP во
  время сна и будит AP» — гипотеза, опровергнутая 2026-11-25 (KI-072);
- RK3566-заметки дают **обратный** пример: MCU выключен при suspend;
- LPMCU по регистрам (`PMUSGRF+0x20`, soft IRQ, reset-hold, `WFI_HALTED`)
  действительно живёт в PMU-домене; TRM p279 §7.6.2 прямо говорит, что LPMCU
  может выставлять PMU software power control registers для low-power
  procedure. Но это управление PMU, а не «опрос периферии»; прошивок LPMCU нет
  ни в `rkbin`, ни в board-конфигах OKO.

Поэтому «опрос периферии» — это **гипотеза для эксперимента**, а не требование
вендора. Проверять её надо отдельно от задачи владения ISP: сначала измерить,
живёт ли LPMCU в deep suspend (`WFI_HALTED`/`RST_OUT`), затем — минимальная
прошивка, которая дёргает GPIO/I2C и будит PMU. Проблему «AP не выходит из
suspend, потому что MCU ждёт ISP от AP» это не решает.

### Что это меняет для KI-072/KI-080

- dehai независимо подтверждает, что **AP-side deep suspend на Pico Max
  возможен**: после deep + FE-PHY off у них 12/12, затем 5/5 и 2000/2000
  циклов; `wake_ms≈3071` при `suspend_ms=3000` (PMU-таймер точный).
- Но их путь **не требует гасить AIQ**: без media они делают `SingleFrame`,
  а в media-режиме перед сном вызывают `MultiFrame`; по их логу media+motion
  soak 2000/2000 прошёл. Это расходится с наблюдением OKO (`keep_isp=1` даёт
  шторм `mipi-csi2-hw ERR1:0x10` и AP возвращается через ~20 мс). Скорее всего,
  разница в сенсоре/драйвере (MIS5001 vs SC230AI) — проверять, не принимать
  на веру.
- Для KI-080 (мёртвая I2C3) новые материалы дают конкретную диагностику:
  `ipd`/`state`, `RKI2C_DBGCTRL.nak_release_scl`, pull-up/rise time, отдельное
  питание падов `GPIO1_VCC3V3`; см. раздел «I2C3/H2» выше.
- Порядок проверок, который следует из материалов:
  1. прочитать `/sys/kernel/wakeup_reasons/last_resume_reason` после «60-с»
     цикла — сейчас OKO его не читает, а ядро собирает `wakeup_reason.o` при
     `CONFIG_SUSPEND`;
  2. отключать FE-PHY перед `mem` (wakeup off + `eth0 down` + unbind
     `rk_gmac-dwmac`) — в `divinus` этого нет;
  3. проверить источник часов PMU: PVTM (по умолчанию) vs
     `RKPM_SLP_32K_EXT` + `rockchip,rtc-suspend-bypass`;
  4. поднять HPMCU JTAG и снять реальные состояния MCU/PMU вместо догадок по
     UART;
  5. на debug-образе прогнать `mcutool`/свою прошивку в SRAM, чтобы отделить
     idblock/meta от логики пробуждения;
  6. только после этого — эксперимент с LPMCU.

**Итог 2026-11-24 по KI-080 (материалы темы не подтвердились как причина).**
Диагностика `ipd`/`state`/`nak_release_scl` показала, что мёртвая шина — это
не состояние контроллера: I2C3_H2 — конфликт пина в meta. Sensor-init SC230AI
объявлял `ircut_b` на GPIO1_D3 (= I2C3_M1 SCL), и MCU battery-ipc
(`fast_ae.c`, `ircut_switch()`) на каждом решении AE/день-ночь переводил пад
в GPIO-output-low; `i2cdetect` пуст, unbind/rebind не помогает. Проверено
детерминированно (`bench/aov_i2c_diag.py --mux-loss --restore-mux`) и
исправлено переносом `ircut_b` на GPIO1_D1 в
`project/make_meta/sensor_init/sc230ai_init.c`; V1 на NAND #37 — 14/14
пробуждений с живой шиной. Из snapshot темы для этого не понадобился ни один
файл (PDF остаются справкой). Кадентность KI-072 материалами темы на
2026-11-24 не закрывалась: окно deep suspend 2.26–2.27 с не зависит от
`wake_interval_s` (10/60), `last_resume_reason` пуст; 2026-11-25 она
закрыта своей правкой в divinus (счётчик PMU в тиках 32 кГц).

**Итог 2026-11-24 по KI-072/KI-079 (чеклист dehai подтвердился частично).**
Пункт чеклиста **«PMU ms×32»** (`dehai168…/docs/design/aov.md:65`, файл
удалён из снимка 2026-11-25, факт сохранён здесь:
`io -4 0xff300048 $((ms*32))`) оказался верным и **перенесён в divinus**:
счётчик `PMU_WAKEUP_TIMEOUT_CNT` тактируется 32 кГц (32768 тиков/с), а
прежняя формула `wake_interval_s × 32` давала 59 мс вместо 60 с. Замеры
стенда: 32768 → 1.07 с, 327680 → 10.07 с, 1920000 → 58.66 с; после правки
тихий цикл и AOV V1 держат интервал (`KNOWN_ISSUES.md`, KI-072). Пункт
**«FE-PHY off»** для OKO **не подтвердился**: unbind `rk_gmac-dwmac`
не меняет сон, а rebind не поднимает встроенный FE-PHY (`phy_poll_reset
failed`). Пункт **«last_resume_reason»** на этом ядре пуст, источник
пробуждения пришлось мерить через `last_suspend_time` и метки моста.
Медиа-чеклист дал для KI-079 только идею «окна устоятия» — реализовано
своей правкой в `ivs_events.c` (3 с, ≥ 900‰). Неприменённые выводы `aov.md`
(deep+compatible, LPMCU) изложены выше, PDF/гайды остаются справкой.

**Зачистка `snapshot/` 2026-11-25.** После переноса выводов удалены 7
отработавших файлов dehai (выводы применены или отвергнуты стендом):
`docs/design/aov.md`, `docs/07-todolist-aov.md`, `docs/04-worklog.md`,
`src/aov/aov_service.c`, `src/system/network_service.c`,
`src/detect/detect_service.c`, `scripts/test_aov_fephy_off_mem.sh`.
Уникальные факты этих файлов сведены в «Проверенные факты» → «Во внешних
источниках» и в разделы «Переносимо» и «Что взять из кода и скриптов
dehai». Оставлены PDF/TRM, материалы отложенного ISP-handover (JTAG,
mcutool, LPMCU), медиа-грабли и soak-инструментация. Повторное снятие
удалённых файлов не требуется; при необходимости — «Как обновить снимок».

## Эксперимент A: AP-only suspend (псевдо-sleep)

Ветка `feature/mcu-alwayson-bipc` от `main` (`bae0b1a16`, 2026-11-26).
Продолжение закрытой ветки `feature/aov-mcu-alwayson-fastae`: её гейт S0
показал, что непрерывный MCU-контур в `mem` на RV1106 невозможен (HPMCU
в `VD_CORE`, код в DDR, OSC/PLL/VD_LOGIC снимаются). Эксперимент A меняет
цель: не «MCU жив в `mem`», а «AP не уходит в `mem`, а стоит в WFI, пока
включён режим alwayson»; PMU FSM не запускается, домены и такты остаются,
HPMCU не перезапускается и продолжает fast-AE/MD.

### Гипотезы A

- **A-H1.** Без `PMU_PWR_CON[0].powermode_en` FSM не запускается:
  `VD_CORE`, `VD_LOGIC`, `VDD_PMU`, DDR, OSC и PLL остаются под питанием
  (TRM V0.3 §7.3.2 «Operation Mode», §7.6.1). Программные гейты тактов
  (`clock_suspend`) питание не снимают.
- **A-H2.** WFI возвращается по любому pending IRQ, если линия заранее
  включена в GIC и адресована CPU; mailbox HPMCU (SPI 33) и arch timer
  годятся как источник пробуждения. Критично: `hpmcu_start()` не должен
  делать SFTRST на каждом цикле, иначе MCU перезапускается и теряет
  состояние.
- **A-H3.** Сокращённый `clock_suspend` (оставить CORECRU, PMUCRU с GPIO0/
  I2C1/HPTIMER, VICRU) сохраняет ISP/сенсор в окне псевдо-сна; цена —
  полка выше `mem` (ориентир record: ≤150 мА @5 В, стоп-число).
- **A-H4.** fast-AE/MD успевает в окне; MD → mailbox → `/api/status` awake →
  JPEG ≤3 с.

### Гейт A0 (read-only, код не меняется)

1. Подтвердить по TRM/коду, что PMU FSM — единственный путь гашения доменов,
   и без `powermode_en` тракт `cpu_do_idle()` домены не гасит.
2. Подтвердить механику WFI-wake (GIC pending IRQ, mailbox SPI 33, arch
   timer/HPTIMER) и зафиксировать на DUT, что MCU-счётчик в shared meta
   растёт между handshake в окне бодрствования (без выводов про `mem`).
3. Сверить свободный PMUIO/GPIO0-пин; если схемы нет — фиксировать «только
   mailbox-путь».

Гейт пройден, если псевдо-suspend описан регистрами и строками кода. Иначе
фаза A останавливается, отчёт владельцу.

### A0: результат (2026-11-26) — гейт пройден

**1. FSM — единственный путь гашения доменов.** TRM V0.3 §7.3.2 (p. 261) и
§7.6.1 (p. 279): low power mode начинается только после
`PMU_PWR_CON[0] = 1`; бит сам сбрасывается при входе FSM (p. 263). В awake
на DUT `PMU_PWR_CON = 0x4e` (бит 0 = 0), `PMU_GLB_POWER_STS = 0`,
`PMU_CRU_PWR_CON0 = 0`. В коде `pmu_sleep_config()` собирает
`PWRMODE_EN` (`rv1106_pm.c:969-974`) и пишет его на `:1063`; он же
выставляет `OSC_DIS`/`INPUT_CLAMP`/`POWER_OFF` (`:995-1002`),
DDR self-refresh (`:1015-1024`) и PLL power-down (`:1026-1031`).
`clock_suspend()` (`:733-778`) пишет только гейты тактов, питание не
трогает, а `rockchip_lpmode_enter()` — это `cpu_do_idle()`
(`:1335-1344`). Вывод: без `pmu_sleep_config()`/`soc_sleep_config()` FSM не
запускается и домены не гасятся.

**2. WFI-wake без FSM.** `cpu_suspend_abort` (`arch/arm/kernel/sleep.S:90-96`)
нормально разворачивает вызов, когда suspend-функция возвращает 1 после
`wfi`; PMU-reset для возврата не нужен. Mailbox — SPI 33: сегодня
`hpmcu_start()` (`:646-667`) включает её в GIC, но вызывается уже после
WFI (`hpmcu_fast_wkup()`, `:675`), поэтому на границе WFI SPI 33 выключена
(`GICD_ISENABLER1 = 0x08602aa0` в снимке, `0x08002aa0` в
`output/bench/aov-test/gicdiag-wfi-20261117.md`). В alwayson линию надо
включить до WFI, а `hpmcu_start()` сделать идемпотентным (SFTRST только на
первом arm). Команда mailbox уже разбирается: `B2A_STATUS`/`B2A_CMD_0`,
`AP_SUSPEND` → quiet, остальное → motion (`:690-730`); MCU-борда
`oko-wakeup-sc230ai-ADC` (`RT_USING_RK_AOV=y`, `defconfig:361`) идёт по
ветке `wakeup_param` в `stream.c:560-644` и шлёт `CMD_AP_RESUME`/
`CMD_AP_SUSPEND`.

**Живое доказательство в окне бодрствования.** С `aov_keep_isp=1` захваты
2026-11-17 дают `98 -h-wait- / 70 -h-mbox- / 0 -h-timeout-`
(`gicdiag-wfi-20261117.md`) и `344/265/0` за 120 с
(`quiet-differential-20261117.md`), `-h-mbox-` через ~0.2-0.35 с; с
`aov_keep_isp=0` — `7/0/7`, то есть без кадров MCU не отвечает. Это
доказывает жизнь MCU и mailbox-handshake в awake, но ничего не говорит про
`mem`. Свежая попытка замера счётчика meta (`0x1001c10`,
`ae_wakeup_mode=1`, wake 5 с) 2026-11-26 не удалась: AP не вернулся, DUT
снят power cycle, счётчик не прочитан; подробности и восстановление —
`output/bench/aov-test/a0-20261126/measurements.md`. Гейт опирается на
регистровый разбор, а не на этот замер.

**3. Свободный пин.** В продукте `i2c1` и `uart0` выключены
(`rv1106g-luckfox-pico-pro-max.dts:115`, `...-sc230ai.dts:131`,
`rv1106.dtsi:969`), потребителей `gpio0` в board-DTS нет; `gpio-keys`/
`wakeup-source` есть только в EVB-DTS. Линии GPIO0_A2..A6 формально
свободны, но схема Pico Pro Max в репозиторий не входит — по плану
wake-путь фиксируется как **только mailbox**.

**Вывод A0.** Гейт пройден по регистрам/коду для вопросов 1-2; вопрос 3
деградирован до mailbox-only. A1..A4 разрешены. Обязательные условия:
не вызывать `pmu_sleep_config()`/`soc_sleep_config()`/`plls_suspend()`,
держать FSM выключенным, вооружить SPI 33 до WFI, не сбрасывать MCU
повторно и не парковать его в `wfi`. Релизный гейт остаётся **NO-GO**.

### A1: MCU-борда `oko-alwayson-sc230ai-ADC` (2026-11-26)

Копия `oko-wakeup-sc230ai-ADC` (`board.c`/`board.h`/`iomux.*` не менялись).
Отличия defconfig: `CONFIG_RT_BOARD_NAME="oko-alwayson-sc230ai-ADC"` и новый
символ `CONFIG_RT_USING_RK_ALWAYSON=y`; остальное (ISP 0x1060000, meta
0x1000000, `RT_USING_RK_AOV=y`, UART2-консоль) как у wakeup-борды. Символ
объявлен в `applications/Kconfig` (`depends on RT_USING_RK_BATTERY_IPC` и
`RT_USING_RK_AOV`).

Интеграционный патч (`applications/battery-ipc/stream.c`, обоснование — в
коммите): под `RT_USING_RK_ALWAYSON` добавлен отдельный контур
`isp_stream_alwayson()`, который создаётся своим потоком и не блокирует
init-поток RT-Thread. Протокол A2B/B2A:

| Направление | Команда | Значение | Смысл |
|---|---|---|---|
| MCU → AP | `CMD_MCU_ALWAYSON_READY` | `0x1234560e` | mailbox готов, ISP/сенсор припаркованы |
| AP → MCU | `CMD_AP_ALWAYSON_ENTER` | `0x12345610` | AP отпустил ISP, можно стартовать поток |
| MCU → AP | `CMD_AP_RESUME` | `0x12345601` | MD, AP забирает ISP |
| AP → MCU | `CMD_AP_ALWAYSON_EXIT` | `0x12345611` | AP резюмится, поток остановить |

Контур: ждать `ENTER` → `start_stream()` → цикл `rt_thread_sleep(500/fps)`
с опросом `A2B_STATUS`/`A2B[0].CMD` и `md_flag`; MD отправляется только
после сходимости AE (`isae_match()`/`isae_over_range()`) и одного тихого
кадра, чтобы стартовый `g_ae_md=1` не будил AP; по `EXIT`/MD —
`stop_stream()` и снова `READY`. `fast_ae.c` под тем же символом поднимает
`g_fastae_max_run_frame` до `0x7fffffff` (лимит 20 кадров остаётся у всех
остальных борд) и отдаёт `fast_ae_get_md()`; для прочих сборок код
байт-в-байт прежний. Лимит `fast_ae.c:111` снят только под новым символом,
как требует план.

Сборка: `tools/native/build_hpmcu.sh oko-alwayson-sc230ai-ADC` →
`output/out/mcu_out/rtthread.bin` 119 404 Б (окно idblock-reserved
`0x3c000` = 245 760 Б). Комментарий в `build_hpmcu.sh` про «512K idblock»
исправлен на 1 МиБ. Дефолтный профиль `-AOV` по-прежнему собирает
`oko-wakeup-sc230ai-ADC`; alwayson-образ выбирается отдельно для
эксперимента, поэтому `main` и продуктовый сон не меняются.

### A2: ядро — режим alwayson (2026-11-26)

`oko_aov.h`: добавлены состояния `OKO_AOV_ALWAYSON_MOTION`/
`OKO_AOV_ALWAYSON_HEARTBEAT` и глобалы `oko_aov_alwayson` /
`oko_aov_mcu_heartbeat_s` (в `.data`, переживают pseudo-sleep). Весь интерфейс
живёт под `CONFIG_RV1106_HPMCU_FAST_WAKEUP`; при выключенном конфиге это
стабы, а ветка alwayson никогда не активна.

`rockchip_pm_config.c`: sysfs `aov_mode` (`proxy|alwayson`) и
`aov_mcu_heartbeat_s` (0 = выключен, ≤86400). `alwayson` принимается только
при DT `oko,aov-alwayson` и объявленном `oko,aov-mcu`; иначе `-EOPNOTSUPP`.
`aov_wakeproxy` остаётся отдельным arm-флагом, поэтому `main`-путь и
`aov_mcu=proxy` не меняются. В AOV-DTS (`rv1106g-luckfox-pico-pro-max-sc230ai-
aov.dts`) добавлено `oko,aov-alwayson`; это только объявление
возможности — дефолт остаётся `proxy`.

`rv1106_pm.c`: в начале `rv1106_suspend_enter()` стоит runtime-гейт
`oko_aov_enabled && oko_aov_alwayson`; при нём вызывается отдельный
`rv1106_suspend_enter_alwayson()`, который **не** вызывает
`pmu_sleep_config()`/`soc_sleep_config()`/`plls_suspend()`/`gpio_config()` и
не гасит домены. Последовательность:

1. `clock_suspend()` — вендорский all-on набор гейтов (в этой SoC
   `CLK_GATE_SET_TO_DISABLE`: 0 = такт включён), чтобы MCU-ISP имел такты.
   `clock_resume()` в alwayson-ветке **не вызывается**: raw-запись
   сохранённых гейтов обходит clock framework и гасит родительские такты
   SFC/SDMMC под резюмящимися драйверами (это и был KI-071, см. A4). Нормальный
   mem-путь восстанавливает часы как раньше.
2. `hpmcu_start_alwayson()`: SFTRST/boot-адрес — только на первом arm;
   повторные входы лишь включают SPI 33 в GIC и снимают reset.
3. Ожидание `CMD_MCU_ALWAYSON_READY` (1 с); чужой вендорский MCU даёт
   `-ao-unsupported-`, AP не засыпает.
4. A2B `CMD_AP_ALWAYSON_ENTER`, затем `cpu_do_idle()` — WFI без PMU FSM.
5. Пробуждение: сначала читается `B2A_STATUS`/`B2A_CMD` (`CMD_AP_RESUME` →
   `alwayson_motion`, иначе `alwayson_heartbeat`), затем A2B
   `CMD_AP_ALWAYSON_EXIT`, ожидание READY (bring-up 2026-11-26: до 10 с,
   потому что `stop_stream()`/`stop_ae()` на MCU занимает >3 с) и маркер
   `-ao-keep-clocks-`; `clock_resume()` пропускается (all-on остаётся).

WFI-wake — mailbox SPI 33 через `gic_irq_en()` (как в вендорском
`hpmcu_start`); `enable_irq_wake()` не используется, потому что у SPI 33 нет
Linux `irq_desc` — вендорский путь работает с GIC напрямую. Watchdog
`aov_mcu_heartbeat_s` — RTC-алярм, который **divinus** пишет в
`/sys/class/rtc/rtc0/wakealarm` перед `mem`; вариант в arch `.prepare`
зависал на RTC-мьютексе в bring-up 2026-11-26 и снят. SPI 130 — единственная
таймерная линия, которую GIC держит включённой на границе WFI по
`gicdiag-wfi-20261117.md`; без алярма AP спит до mailbox. Two-tier
`aov_heartbeat_wakes` в alwayson не применяется: каждый heartbeat — полный
возврат в userspace, чтобы divinus проверил MCU.

Сокращённый набор гейтов из плана отложен: полярность `CLK_GATE_SET_TO_
DISABLE` делает вендорский `clock_suspend()` не «гашением», а all-on, и
первый alwayson-образ использует именно его; точечное гашение — оптимизация
A4 по замеру полки. Сборка: `./build.sh kernel` — успешно, DTB AOV содержит
`oko,aov-mcu` и `oko,aov-alwayson`.

### A3: divinus — ключ `[sleep] aov_mode` (2026-11-26)

`app_config`: `sleep_aov_mode` (`off|proxy|alwayson|bipc`), дефолт `off`;
`aov_mode` в YAML имеет приоритет, отсутствие ключа выводит режим из legacy
`aov_mcu` (`true` = `proxy`, `false` = `off`). Сохранение YAML пишет новый
ключ только для `alwayson`/`bipc` — YAML продукта не меняется.

`POST /api/sleep?aov_mode=` и `GET /api/sleep`/`/api/status.sleep` отдают
`aov_mode` и `mcu_alive_s` (счётчик `aov_mcu_run_count`, окна захвата MCU),
`aov_mcu=true` остаётся синонимом `proxy`. `alwayson` требует ядро с
`aov_mode`/DT `oko,aov-alwayson`; `bipc` принимается парсером, но API
отклоняет его как незарезервированный до battery-IPC-этапа. `sleep` без
`pmu_timer_wake` разрешён **только** для `alwayson`: AP будят mailbox и RTC,
а не PMU-таймаут.

`aov_prepare()` при `alwayson` пишет `aov_mode=alwayson` и
`aov_mcu_heartbeat_s` (из `heartbeat_interval_s`, 0 если heartbeat off),
загружает meta и оставляет `aov_wakeproxy=0`; `sleep_policy_suspend()`
взводит `aov_wakeproxy=1` и **не** программирует tier-2
`aov_heartbeat_wakes` (в alwayson каждый heartbeat — полный резюм). При
`proxy` пишутся только прежние файлы; `aov_mode` сбрасывается в `proxy`
лишь если ядро реально сообщает другой режим (новый предикат
`sleep_aov_mode_needs_kernel_mode`). Классификаторы
`sleep_aov_state_is_heartbeat`/`needs_heal`/`sleep_usb_bind_on_wake`
понимают `alwayson_motion`/`alwayson_heartbeat`/`unsupported`; по
`unsupported` divinus снимает AOV и возвращает 60-секундный интервал.

Хост-тест: `gcc -std=c99 … tests/sleep_logic_test.c` — все проверки
`aov_mode` (имена, round-trip, матрицы, «proxy/off не пишут новых sysfs»,
alwayson-состояния) зелёные; `./build.sh app` проходит.

### A4: bench alwayson — гейт не пройден (2026-11-26)

Сценарии готовы: `bench/sleep_power.py --scenario alwayson` (включает
`aov_mode=alwayson`, `pmu_timer_wake=0`, `aov_keep_isp=0`, RTC-watchdog и
метки `alwayson_heartbeat`/`alwayson_motion`) и
`bench/aov_resume_matrix.py --mode alwayson` (по циклу на resume, `heartbeat
interval` = `--interval`). Прошивка залита: idblock с
`oko-alwayson-sc230ai-ADC`, boot с alwayson-веткой и oem с `aov_mode`.

**Что подтвердилось.** AP доходит до ветки alwayson (`rv1106 alwayson
enter`, `-ao-ready-`, баннер MCU, `-ao-wfi-`). Первый прогон показал
`A2B_STATUS=0` после записи ENTER: mailbox поднимает статус только после
записи **CMD и DAT** в этом порядке (TRM §27.5), а AP писал только CMD.
После добавления `A2B_DAT_0` MCU видит ENTER (`alwayson: enter`,
`alwayson: stream on`), а тестовый B2A `CMD_AP_RESUME` будит AP из WFI:
`-ao-wake-0x00000001-0x12345601`. То есть **mailbox-пробуждение работает**,
и MCU-контур стартует.

**Handover: причина 10 с и фикс.** Сам `stop_ae()` завершается за ~14
тиков (<15 мс). 10 с давал `ISP_STREAM_OFF` с `is_force=false`: вендорская
AOV-ветка ждёт MD-кадры. В alwayson теперь `is_force=true` — стоп <1 мс,
READY сразу. Первый `hpmcu_start()` поднимает RT-Thread ~5 с, поэтому окно
первого READY увеличено до 6 с; повторные arm'ы READY не ждут
(`-ao-no-ready-wait-`) и не получают `-ao-timeout-` из-за уже прочитанного
READY. На DUT прошли 4 цикла подряд:
`-ao-enter → stream on → -ao-wake → stop <1 мс → READY → -ao-keep-clocks-`.

**AP resume — оставшийся блокер.** `fast_resume=exec` после wake занимает
~22 с (медиа/AIQ поднимаются заново); `live`/`aiq` дают шторм
`rkcif-mipi-lvds: csi size err`: AP держит CSI/ISP, а MCU их
переинициализирует. `aov_keep_isp=true` — правильный режим (вендорский
keep-pipeline), но AP resume для alwayson ещё не решён. NAND при этом
чист.

**NAND: причина найдена (2026-11-26).** Прогон с `clock_resume()` в
alwayson-ветке дал `UBIFS error -5`, `rockchip-sfc DMA wait ... timeout`,
`mmc1 DTO`. A/B без `clock_resume()` (all-on гейты остаются): один
handover/resume, `/`, `/oem`, `/userdata` остались `rw`, в `dmesg` нет
`sfc`/`ubi`/`ubifs` ошибок. Причина — raw-запись сохранённых CRU-гейтов:
она обходит clock framework и гасит родительские такты SFC/SDMMC под уже
резюмящимися драйверами; в AP-only режиме SoC не сбрасывается, поэтому
вендорская пара `clock_suspend/clock_resume` (рассчитанная на PMU
FSM/reset) неприменима. Вендорский AOV-сэмпл всегда делает `echo mem` с
PMU-reset и unbind только `ffaa0000.mmc`; SPI-NAND + живой pseudo-suspend
в примерах не покрыт. Исправление: в alwayson-ветке `clock_resume()` не
вызывать (в источнике оставлен `-ao-keep-clocks-`); нормальный mem-путь
восстанавливает часы как раньше. После этого NAND-ошибок нет, но AP в том
же прогоне упал в отдельном rockit `valloc_release` — это handover, не NAND.

RTC-путь: `.prepare`-вариант в ядре зависал на RTC-мьютексе; снят, alarm
теперь пишет divinus в `/sys/class/rtc/rtc0/wakealarm` (`alwayson RTC
watchdog +10 s`). Чистого подтверждения, что RTC-алярм будит AP, получить
не удалось: один прогон не проснулся, следующий был искажён NAND-ошибками.
`mcu_alive_s` исправлен на `memremap()`; на DUT залит boot с этим фиксом.

**Гейт A4 не пройден.** Handover и NAND исправлены, но AP resume остаётся:
`exec` ~22 с, `live`/`aiq` — MIPI CSI storm; latency >3 с, 60-минутный soak
и 20 MD-инъекций не выполнялись, поэтому стоп-правило по латентности
сработало. Фаза A остановлена, D0-D5 не запускались, релизный гейт
**NO-GO**. Артефакты:
`output/bench/aov-test/a4-20261126/` (`measurements.md`,
`uart-motion2.log`, `uart-testresume.log`, `flash-*.log`). DUT после серии
восстановлен: `aov_state=off`, `aov_mode=proxy`, `enable=false`, meta
`ae=0`. На NAND остался диагностический idblock с тестовым RESUME; в
исходниках тестовый RESUME убран, чистый `rtthread.bin` 119 660 Б.

### Флаги и совместимость A

- DT `oko,aov-alwayson` (только профиль `-AOV`), sysfs `aov_mode`
  (`proxy|alwayson`), ключ divinus `[sleep] aov_mode`
  (`off|proxy|alwayson|bipc`, legacy `aov_mcu=true` = `proxy`).
- Весь код под `CONFIG_RV1106_HPMCU_FAST_WAKEUP` + DT + mode; выключенный
  флаг = поведение побайтно как `main`.

### Критерии A (record & report)

Стабильные wake-циклы без регрессий KI-071/KI-078/KI-080; латентность
MD→`/api/status` и →JPEG, полка @5 В, счётчик MCU в meta; soak 60 мин ≥20
MD-инъекций; жёсткие стопы — >3 с latency и >150 мА после трёх итераций.

### R1/R2: keep-media ISP3A (ветка `research/aov-isp3a-keepmedia`, 2026-12-04)

Исследовательский путь из «Итог по alwayson MD»: не давать media-драйверам
AP гасить железо в DPM, чтобы SC230AI→DPHY→CSI2→rkcif→rkisp оставался
потоковым в AP-only pseudo-suspend, а HPMCU читал 3A-статистику ISP **без
владения ISP**. Ветка создана от `main` (`92211eae7`) и cherry-pick'ом
поднята на фундаменте `feature/mcu-alwayson-bipc` (`f02d4d87d`…`3e9dddc63`);
в `main` не мержится, `-AOV*` профили и дефолты не меняются.

**R1 (ядро).** DT-свойство `oko,keep-media-suspend` на `rockchip,pm-config`
и sysfs `keep_media_suspend` управляют общим флагом `oko_keep_media_suspend`
(`drivers/soc/rockchip/oko_keep_media.c`). При флаге пропускаются:
`pm_runtime_force_suspend/resume` в `rkisp hw.c`; `s_stream(0)`/`s_power(0)`
в `rkisp_pm_prepare` и обратный путь в `rkisp_pm_complete`; весь
`rkcif_sleep_suspend/resume` и VICAP `rkcif_disable_sys_clk()`;
`__sc230ai_power_off/on`; `clk_unprepare()` для amp-shared i2c4. Флаг по
умолчанию 0 — продуктовая ветка сна не меняется. Для R1 без MCU добавлены
DT `oko,aov-alwayson-nomcu` и sysfs `aov_alwayson_nomcu`: при флаге
alwayson-путь не поднимает HPMCU и не ждёт A2B READY/EXIT, а стоит в WFI
до RTC-watchdog. Сборка: `./build.sh kernel` и `./build.sh driver` проходят,
`keep_media_suspend` есть в DTB и в built-in `vmlinux`;
rkisp/rkcif/sc230ai-модули ссылаются на экспортированный символ.

**R2 (MCU).** Новая борда `oko-isp3a-sc230ai-ADC` (клон
`oko-alwayson-sc230ai-ADC`), Kconfig `RT_USING_RK_ISP3A_READONLY`, loop
`applications/battery-ipc/isp3a_readonly.c`: ждёт ENTER, **не** делает
`start_stream`, i2c и `RKISP_WRITE`; читает `ISP3X_ISP_3A_RIS`
(`0xffa005d4`), RAWAE lite/big (mean), AWB sums, BAY3D LODIF/HIDIF
(`0xffa02cb4/cbc`), пишет только mailbox и `rtt_2a_res` мета; wake — по
|Δ| hidif/lodif с EMA-базлайном и дебаунсом, режимы `ae_wakeup_mode`
(0/1/2) и `mcu_max_run_count` сохранены. `tools/native/build_hpmcu.sh
oko-isp3a-sc230ai-ADC` — успешно, `rtthread.bin` 56 256 Б (окно 240 КиБ).

**R3.** Критерий wake и мета-поля реализованы в том же loop; порог —
`ISP3A_MD_TRIGGER_PCT=30 %` от базлайна BAY3D, дебаунс 3 кадра,
`ISP3A_MD_MIN_DELTA=1000`. Тюнинг — константы в `isp3a_readonly.c`,
поля `ae_wakeup_mode`/`mcu_max_run_count` — через
`tools/native/patch_meta_aov.py`.

**Стендовый статус (2026-12-04).** Продуктовый образ
`output/image/update-isp3a.img` (ядро `5.10.160 #35`, новые модули и
divinus) прошит через Maskrom; старый `update-aov.img` сохранён как
recovery. DUT грузится, `keep_media_suspend` и `aov_alwayson_nomcu` в
sysfs, divinus отдаёт `/api/status` 200 и поток идёт. После KI-085 стенд
переведён на `rootfs-main-busybox.img` (main busybox 906 КиБ + sshd +
`S21appinit`, собран без `-F`), SSH 22 и API 200, `[sleep] enable` в
`/userdata/divinus.yaml` выключен; `update-isp3a2.img` — recovery. R1 доведён до
`rv1106 alwayson enter` и `-ao-nomcu-wfi-` (AP-only WFI без A2B), но
RTC-watchdog не разбудил AP: после 10-секундного окна порты остались
закрыты, понадобился power cycle. RTC-only no-MCU вариант для сна
непригоден — нужен A2B-путь с alwayson MCU или фикс arming RTC-alarm.
**Вариант C (2026-12-05): MCU-лог в DDR.** MCU пишет кольцо в reserved
DDR `0x01660000` (1024×48 Б) и сбрасывает D-cache; AP читает через
`/dev/mem` (`bench/mcu_log.py`, ring в `isp3a_check.py`). На стенде
`magic_ok=True`, записи READY/ENTER/POLL/RESUME; во сне прочитаны
`ris=7287`, `ae=1725544044`, `lo=971744`, `hi=140752050`; AP разбужен
MCU принудительно (`ae_wakeup_mode=1`), т.е. read-only тракт и
handshake работают. RTC-wake остаётся открытым (KI-086); таймерный
10–30-с сон и H1–H3 по кадрам всё ещё не подтверждены. `bench/isp3a_check.py` готов (RTC-only/`--with-mcu`), `devmem`-чтения
работают.

**R2-гейт (2026-12-05): 10/10 PASS.** Тестовый режим MCU
`ae_wakeup_mode=5` держит read-only 10 с, пишет ring и посылает
AP_RESUME. `bench/isp3a_mcu_cycle.py`: 10 циклов, сон 10.03–10.05 с,
`ring_magic=True`, записи poll/resume с `ris/ae/lodif/hidif`,
`sfc=ubi=mipi=0`, divinus не рестартовал. По пути исправлена гонка
повторного ENTER: если AP присылал ENTER, пока MCU ждал EXIT,
handshake терялся (2-й цикл); теперь `isp3a_wait_exit()` возвращает
«ENTER уже пришёл». RTC-wake (KI-086) остаётся открытым, mode 5 — хук
стенда; счётчик `ISP3X_ISP_FRAME_COUNT` (0x3FF) как метрика потока
непригоден, вместо него ring/BAY3D.

**R4 (2026-12-05): энергетика NO-GO для продукта.** INA3221 CH3, 3 цикла
по 10 с: полка сна p10/p50 164–187 мА (min 136.8 — выброс), awake
237–253 мА; keep-media ≈0.8 Вт против proxy 57.7 мА. Это закрывает
**продуктовый выход** по энергии, но не режим детекции: продуктовая
планка 80 мА / стоп 150 мА к нему не применяется.

**R3 (2026-12-05): детекция во сне работает.** `bench/isp3a_motion.py`:
AP в alwayson WFI, MCU по BAY3D LODIF/HIDIF ловит реальное движение и
шлёт AP_RESUME. Событие PASS: `aov_state=alwayson_motion`, ring с
motion/resume, `lodif/hidif` изменились, `mipi/fsfe/sfc/ubi=0`; wall
10.58 с (человек + boot MCU), внутренняя задержка MCU poll 20 мс +
debounce 3 ≤60 мс. Ветка продолжается как исследование детекции; полный
R3 — 20 событий/ложные срабатывания; `bench/isp3a_power.py` — фазовая
INA-обвязка для продуктовой энергетики.

**Регрессия quiet/meta и ring (2026-12-05).** Непроверенная надстройка
quiet-heartbeat + запись meta из ядра + RTC level поверх рабочего
состояния оставила AP в WFI. Откат к ядру/DTS `e1a22fc40` и MCU
`d6ef33055` вернул mode 5. `ring_magic=False` был багом хоста:
`_ring_read_cmd` без аргумента числа слов. После фикса 3/3 и 10/10
mode 5 PASS, ring с poll/resume. Quiet-heartbeat (AP→MCU время простоя)
включим отдельно через divinus `/dev/mem` в `wakeup_param.quiet_timeout_s`
(без kernel-записи и без MCU dcache invalidate).

**RTC-wake (2026-12-05): опровергнут.** MCU-ring показывает
`RTC_STATUS0` bit4=1 и `RTC_INT0_EN=0xff` (alarm сработал), но GICD
enable/pending для SPI 98 = 0/0; `enable_irq_wake`, level-конфиг и
bypass вкл/выкл не помогают, батарейка держит время. PMU-wake маска
содержит GPIO/timeout, `CPU_INT_EN` закомментирован: RTC не является
always-on/PMU wake-source. Драйверной правкой это не решается; нужен
HW/PMU/secure-wake-line. Камера будится только MCU-детекцией; ветка
детекции продолжается. Стоп-правила плана в силе:
поток встал после N кадров → вариант «MI WR off»; два неудачных подхода →
закрытие ветки с рефутацией; сон-полка >150 мА → NO-GO по энергетике.

## Эксперимент D: battery-IPC (AP off + fast boot)

Полный вендорский battery-IPC: AP выключается, ISP и сенсор остаются у
живого MCU, AP поднимается по событию через fast/thunder boot. Это не
handover на границе сна, а смена архитектуры: AP — гость, MCU — хозяин
камеры.

### Гипотезы D

- **D-H1.** HPMCU переживает выключение A7 (cluster off / reset только
  CPU), потому что он в `VD_CORE` и имеет отдельный hold/reset.
- **D-H2.** AP будится из off фронтом GPIO0 (пин PMUIO, `wakeup_gpio_int_en`)
  или PMU `wakeup_rst_ena`/timeout; mailbox-путь для off не годится.
- **D-H3.** ISP можно передавать между MCU и AP по протоколу A2B mailbox +
  `memory-region-thunderboot`; при boot AP забирает ISP, при off — отдаёт.
- **D-H4.** Бюджет boot SPL→kernel→divinus→первый кадр ≤3 с (стоп-число).

### Гейт D0 (read-only)

1. Выживает ли HPMCU при A7-off.
2. Механизм wake AP из off (GPIO0-фронт vs PMU reset/timeout), конфиг-матрица.
3. Протокол владения ISP на boot/off и тайминги.
4. Бюджет boot по существующим TB-артефактам.

Ответы оформляются таблицей «механизм — регистр/строка — вердикт». Без
положительных ответов 1–3 фаза D не начинается.

### Флаги и профиль D

DT `oko,aov-bipc`, sysfs `aov_mode=bipc`, `[sleep] aov_mode: bipc`, профиль
`...-SC230AI-BIPC.mk` (layout AOV 1M idblock, divinus, UBIFS), MCU-борда
`oko-bipc-sc230ai-ADC`, U-Boot TB-фрагменты — отдельными обоснованными
интеграционными патчами.

### Критерии D (record & report)

Latency MD→status и status→JPEG отдельно, полка @5 В, soak 60 мин ≥20
событий, регрессии KI-071/KI-078/KI-080; стоп >3 с и >150 мА; откат
прошивки из `output/bench/backup/`.

## Общие правила ветки

- Ветка не мержится в `main`; `main` и дефолты `-AOV` не меняются.
- Вендорский код (`sysdrv/source/mcu`, `project/app/rkipc`, U-Boot TB) —
  только справочник; интеграционные патчи — с обоснованием в коммите и
  записью в CHANGELOG.
- Бинарники MCU (`rtthread.bin/.elf/.map`, `.config`) не коммитятся.
- Порядок: A0 → A1..A4 → D0 → D1..D5; каждый этап — коммит с документацией.
- Стоп-правила: гейт без регистра/строки кода не пройден; AP не грузится с
  бэкапом idblock — остановка и восстановление; повтор KI-071 — power cycle,
  затем только с `sd_off=1`, при повторяемости — стоп ветки.

## Проверенные факты

### В дереве OKO

- `sysdrv/source/kernel/arch/arm/boot/dts/rv1106g-luckfox-pico-pro-max-sc230ai.dts:19`
  — root compatible содержит `"rockchip,rv1106"` (условие deep suspend уже
  выполнено).
- `sysdrv/source/kernel/arch/arm/mach-rockchip/rv1106_pm.h:127,214` —
  `RV1106_CORESGRF_HPMCU_BOOTADDR 0x44`, `RV1106_HPMCU_BOOT_ADDR 0x40000`.
- `sysdrv/source/kernel/arch/arm/mach-rockchip/rv1106_pm.c:531-552`
  — `hpmcu_start()`: mailbox IRQ, `SYS_IS_WKUP`, cache-окно, reset/release,
  запись boot address в `CORE_SGRF+0x44`.
- `sysdrv/source/uboot/u-boot/arch/arm/mach-rockchip/rv1106/rv1106.c:548-566`
  — `spl_fit_standalone_release()`: `mcu0` — reset/release, `mcu1` — только
  адрес; оба пишут `CORE_SGRF_HPMCU_BOOT_ADDR`.
- `sysdrv/source/mcu/rt-thread/bsp/rockchip/common/hal/lib/CMSIS/Device/RV1106/Include/rv1106.h`
  - `:52` — `LPMCU_BOOT_ADDR` (offset `0x20` в `PMUSGRF`);
  - `:970-971` — `LPMCU_SOFT_IRQ` (bit 9 `PMUGRF_SOC_CON1`);
  - `:1028-1046` — `RESETN_LPMCU_*`/`TRESETN_LPMCU_*` и
    `LPMCU_WFI_HALTED`/`LPMCU_RST_OUT` в `PMUGRF_SOC_STATUS`;
  - `:1268-1269` — `LPMCU_HPROT_SECURE_CTRL`;
  - `:1290-1293` — поле `LPMCU_BOOT_ADDR`, маска 20 бит (`0xFFFFF`).
- `sysdrv/source/kernel/arch/arm/boot/dts/rv1106-pinctrl.dtsi:351-369`
  — `lpmcu` JTAG: m0 на GPIO1_B2/B3, m1 на GPIO3_A4/A5, func 4.
- `sysdrv/source/mcu/rt-thread/bsp/rockchip/rv1106-mcu/board/` — wakeup-борды
  только `rv1106_evb2_wakeup-SC200AI-ADC`, `rv1106_evb2_wakeup-SC3338-ADC` и
  OKO `oko-wakeup-sc230ai-ADC`; LPMCU-борда нет.
- `sysdrv/source/mcu/rt-thread/bsp/rockchip/rv1106-mcu/board/oko-wakeup-sc230ai-ADC/defconfig:57,59,341-342`
  — консоль UART2, `CONFIG_ARCH_RISCV=y`, UART включён для отладки handshake.
- `sysdrv/source/mcu/prebuilts/gcc/linux-x86/riscv64/xpack-riscv-none-embed-gcc-10.2.0-1.2/`
  — тот же toolchain, что рекомендует issue #99.
- `sysdrv/source/uboot/rkbin/bin/rv11/` — только `*hpmcu_*`
  (`hpmcu_wakeup_v1.00`, `hpmcu_tb_sc230ai_v1.90`, `hpmcu_wrap_v1.70`), ни
  одного `*lpmcu*`.
- `project/cfg/BoardConfig_IPC/BoardConfig-SPI_NAND-Buildroot-RV1106_Luckfox_Pico_Pro_Max-SC230AI-AOV.mk:106,116-117,150-155`
  — фрагменты ядра, `boot-aov.its`/`Image.gz`, `RK_UBOOT_RKBIN_MCU_CFG=oko-wakeup-sc230ai-ADC`,
  `RK_UBOOT_RKBIN_INI_OVERLAY=...HPMCU.ini`.
- `sysdrv/source/kernel/arch/arm/configs/rv1106-pmu-timeout.config:1-5`
  — `PM_SLEEP`, `SUSPEND`, `PM_WAKELOCKS`, `ROCKCHIP_SUSPEND_MODE`,
  `RV1106_PMU_WAKEUP_TIMEOUT`; `CONFIG_ROCKCHIP_GRF` здесь не задан.
- `sysdrv/source/kernel/arch/arm/configs/luckfox_rv1106_linux_defconfig:443`
  — `CONFIG_RK_CONSOLE_THREAD=y` (гайд Rockchip для AOV-таймингов советует
  выключить).
- `sysdrv/source/kernel/kernel/power/Makefile:20` — `wakeup_reason.o`
  собирается при `CONFIG_SUSPEND`, то есть `last_resume_reason` на AOV-образе
  должен быть доступен.
- `project/app/divinus/source/src/sleep_policy.c:713,731,843-847`
  — перед suspend только `sync()`, счётчик PMU `interval × hz`,
  `aov_keep_isp` включает сохранение CSI/ISP.
- `project/app/divinus/source/src/app_config.c:699` — `pmu_timeout_hz=32`.
- `project/app/divinus/source/src` — нет `ip link`/`eth0 down`/unbind
  `ffa80000.ethernet` (grep находит только MAC и `ifr_name`), то есть FE-PHY
  перед сном не отключается.

### Во внешних источниках

- `dehai168/rv1106-aov-ipc` (pin `07a2f55`):
  - deep suspend заработал только после добавления `"rockchip,rv1106"` в
    root compatible; до этого `/sys/power/mem_sleep` был только `s2idle`;
  - перед `mem` обязательны `wakeup=disabled`, `eth0 down` и unbind
    `rk_gmac-dwmac` (`network_prepare_aov_suspend()`); одного `ip link down`
    недостаточно;
  - PMU-таймер: `io -4 0xff300048 ms*32`; soak 12/12, затем 2000/2000,
    `wake_ms≈3071` при 3000 мс;
  - для MIS5001 нет wakeup-прошивки MCU: готовые board-конфиги только
    SC200AI/SC3338; MCU-детекция отложена;
  - `rmmod rockit` в рантайме вешает систему (refcnt −1);
  - `/userdata` у них ~2 МБ, YUV/записи только на TF.
  - Официальная схема AOV (из `docs/design/aov.md`, файл удалён из снимка
    2026-11-25; **сверена с руководством 2026-11-25 — правка ниже**):
    `SetSuspendTime(1000)` → ISP single frame → umount TF → `echo mem`;
    HPMCU-wakeup переживает цикл и по PMU-таймеру отдаёт ~1 fps lapse
    (`AOV_LAPSE`, `rkadk_aov.c`/`rkadk_muxer.c`), а MCU FastAeMd/mailbox
    переключает пайплайн на `MultiFrame` 20–30 fps.
    Trust-образ — `RV1106TOS_WAKEUP.ini` + `rv1106_hpmcu_wakeup_*.bin@0x40000`.
    MVP-состояния: `ALWAYS_ON ↔ AOV_IDLE → PREPARE_SLEEP → SLEEPING →
    POST_WAKE → LAPSE_1FPS|FULL_RECORD`, API `/api/v1/aov/*`.
  - **Уточнение по руководству V1.0.4 (2026-11-25), важно для OKO:**
    `snapshot/dehai168-rv1106-aov-ipc/docs/design/aov-guide-extract.txt`
    описывает AOV как **цикл «сон → пробуждение → один кадр → сон»**
    (`--suspend_time 1000` мс, стр. 15), а не как непрерывное владение ISP.
    Во сне «питание есть только у PMUIO, остальные IO обесточены» (`:197`),
    базовый сон ≈5 мВт (`:609`), 3V3_STB 0.05 мА (`:642`), весь цикл
    «1000 мс сна + 75 мс работы» = **39 мВт** (`:646`); сенсор в это время в
    standby либо обесточен (§3.2.3). Источники пробуждения — PMU-таймер,
    PIR/GPIO-кнопка, WiFi/4G (§1.1, §3.2.2), MCU-прерывания «по движению»
    в схеме нет: `battery-ipc/stream.c` в обеих ветках заканчивается
    `sysTick_stop(); while (1) asm("wfi")` (`:556-559`, `:640-643`), а
    «непрерывная» demo-борда `battery_ipc_demo_v10-SC230AI-ADC` — это
    не-AOV вариант (без `RT_USING_RK_AOV`). Вывод для OKO: «MCU держит
    ISP/SC230AI при мёртвом AP» не переносимо и не поддерживается железом
    (в PMU один общий `RV1106_PMU_POWER_OFF_ENA`, `rv1106_pm.c:880-887`);
    совместимая схема — `aov_mcu=1` + `keep_isp=1` + PMU-таймер (KI-072).
  - Их собственные результаты (`docs/07-todolist-aov.md`,
    `docs/04-worklog.md`; удалены 2026-11-25; MIS5001, на SC230AI не
    переносятся): `lapse_loop` 5/5, `wake_ms≈3071` при 3000 мс;
    media+motion soak2000 — `done ok=2000 fail=0`, `FULL_RECORD`×500,
    12 непустых MP4 по 190–240 кадров; periodic reinit 24/50 восстановился;
    отключение AOV возвращает Phase 1 (`--record 8` frames=230,
    `--detect 25` PASSED). Их firmware gap: для MIS5001 нет wakeup-прошивки
    MCU (только SC200AI/SC3338), RKADK по умолчанию `-DENABLE_AOV=OFF`;
    до `deep-compatible` + FE-PHY off `mem` не резюмился (TF-проба видела
    `before_mem*`, но не `RESUME_OK`).
- Luckfox `#10`:
  - документации на MCU Rockchip не даёт;
  - JTAG — IEEE 1149.1, двухпроводный SWD/cJTAG;
  - `LPMCU_BOOT_ADDR` находится в `PMU_SGRF`;
  - все известные MCU-бинарники Rockchip загружаются в HPMCU;
  - тип LPMCU не подтверждён.
- Luckfox `#99`:
  - `mcuload execute 0xff6c0000 ...` запускает blinky на RV1106 (и RV1103);
  - HPMCU JTAG: `devmem 0xff538008 32 0xff003300`, IDCODE `0xDEB11001`;
  - ARM JTAG: `0xff538008 = 0xff001100`, SWCLK/SWDIO на GPIO1_B2/B3;
  - в U-Boot: `mw.l 0xff076040 0xffff0002`;
  - toolchain — xPack `riscv-none-embed-gcc 10.2.0-1.2`;
  - HPMCU и ARM используют общую карту памяти;
  - `RK3566_AMP_SDK` содержит RV1106 MCU support;
  - позже — HAL с CRU-фиксом (`Sekilsgs2/external_hal`, ветка `CRU_FIX`).
- `luyi1888/rv1106-mcu`:
  - MCU — Syntacore SCR1; то же ядро в RK3568/RV1126/RV1106;
  - `mcutool` грузит FW в `0xff6c0000`, boot address — `0xff076044`,
    reset — `0xff3b8a04`, cache-окно — `0xff040024/0xff040028`.
- `liamhays/rk3566-mcu`:
  - SCR1: RV32IMC, 3 стадии, только machine mode, 16-линейный IPIC;
  - boot address — старшие 16 бит в `GRF_SOC_CON4`, код на границе 64 КБ;
  - `SYSTEM_SRAM` 64 КБ (`0xFDCC0000`), `PMU_SRAM` 8 КБ только secure,
    DDR — только данные;
  - таймер `0xFE7F0000`, INTMUX `0xFE790000`, mailbox `0xFE780000`;
  - PMU: `wakeup_mcu_sft`/`wakeup_mcu_sft_en`/`wakeup_sys_int_st`;
  - **на RK3566 MCU выключается при suspend** из-за TF-A bus idle;
  - сборка: xPack, `-march=rv32imc -mabi=ilp32 -misa-spec=2.2`,
    `-static -nostdlib`, не использовать `-linux` toolchain.

### TRM, даташит, rkbin и I2C guide

- RV1106 TRM V0.3 Part1 (2022-03-24, 877 с.):
  - p258 — PMU: `VD_CORE`, `VD_LOGIC`, `VD_PMU`; clamp `VD_PMU` input before
    power off `VD_LOGIC`; low-frequency clock PVTM/RTC; LPMCU can write
    `PMU_BIU_IDLE_SFTCON`.
  - p261–262 — `PMU_PWR_CON`/FSM; p266 — `PMU_WAKEUP_TIMEOUT_CNT` offset
    `0x48`, reset `0x5DC0`.
  - p274–275 — `PMU_CRU_PWR_CON0`: `power_off_ena`, `input_clamp_ena`,
    `osc_dis_ena`, `alive_32k_ena`.
  - p279 — `PMU_SYS_REG0–7` always on; §7.6.2 — LPMCU can execute software
    low-power procedure.
  - p281–298 — HP_MCU: RV32I+M+C, 3-stage, 16 КБ cache, INTMUX; boot via
    `SCR1_BOOT_ADDR` in SGRF, trap `0x001001C0`; JTAG m0 GPIO1_B2/B3,
    m1 GPIO3_A6/A7, `CORE_SGRF CPU_CTRL_CON[1]`.
  - p444–457 — I2C0–4, 400 kbps, clock stretching, glitch filter;
    `CLKDIV` formula; `RKI2C_DBGCTRL` `nak_release_scl`/`h0_check_scl`/
    `flt_en`; I2C3 M1 on GPIO1_D3/D2, `VENCIOC_GPIO1D_IOMUX_SEL_L`.
- RV1106 Datasheet Rev 1.8 (2025-03-12, 25 с.):
  - p6 — 8 КБ PMU SRAM;
  - p7 — 3 домена `VDD_ARM`/`VDD_LOGIC`/`VDD_PMU`;
  - p17 — I2C3 M1 GPIO1_D3/D2 (pins 85/86), `GPIO1_VCC3V3` pin 81;
    HPMCU/LPMCU JTAG on GPIO1_B2/B3 и GPIO3_A4–A7;
  - p20 — `DVDD_i` (LOGIC) 0.81–0.95 В; `GPIO1_VCC3V3`/`PMU_VCC3V3` 3.3 В.
- RV1106 Datasheet Rev 2.0 (2026-04-02, 31 с.):
  - §2.1 (p16) — order information: `RV1106G2`/`RV1106G3` — QFN128,
    `RV1106G3` = 1.0 TOPS NPU + 2Gb DDR3L + 8 МП@15, `RV1106G2` = 1.0 TOPS
    NPU + 1Gb DDR3L + 5 МП@30, `RV1106` — BGA313 без SIP-памяти;
  - §2.2 (p16) — top marking: `RVXXXX` chip name, subcontractor code,
    die lot, date code; отдельные POD-рисунки G2/G3 и RV1106;
  - §1.2.2 — встроенная память `RV1106G3` (DDR3L SIP) описана явно;
  - revision history (p2) — 2.0 от 2026-04-02, среди правок «Correct NPU
    performance as 1 TOPS» (в Rev 1.8 у G2 стояло 0.5 TOPS).
- rkbin release notes (pin `3e288fe8…`): wakeup v1.00, DDR v1.15 timer for
  suspend/resume, DDR v1.13 sleep/resume, wrap v2.03rc4 AVS resume fix,
  tb_sc230ai v1.90. Локальный `rkbin` имеет DDR v1.15/wakeup v1.00/tb v1.90.
- I2C guide V2.2.0 (2021-12-29, 14 с.): p2 — pull-ups/rise/fall;
  §6.1.2.3 (p12) — `ipd=0x00/0x10/0x80`; §6.3 (p14) — `state=1/2/3`;
  §2.1 — rise/fall DTS.
- linux-rockchip 029415 (2022-02-10): SPI noirq patch; rationale — wakeup
  handler must not access a suspended bus.

### X5 SC230AI

- `sc230ai/inc/sc230ai_setting.h:26-34` — FSIN master: `0x300a=0x24`,
  `0x3032=0xa0`, `0x3225=0x30`, edges `0x3216/17` и `0x322e/2f`; pulse
  118/148/178 мкс.
- `:214-398` — slave: `0x320f=0x64`, `0x3230=0x00`, `0x3231=0x04`,
  `0x3224=0x82/0x92`.
- `:402-700` — DOL2 2-lane 10-bit 1920×1080 30 fps (`0x301f=0x29`,
  VTS `0x092e`).
- `sc230ai_utility.c:253-277` — `lines_per_second=33750`, VTS 1125,
  exposure max 1012; `:549-591` — dynamic FPS.
- `MaybeUsed` и `sc230ai_v4l2/sc230ai_camera_helper.c:16-86` — gain LUT и
  формулы.
- OKO: `sc230ai.c:389-410` — sync master/slave; `:417-568` — linear;
  `:568-743` — SHDR/DCG HDR; `:892-945` — gain.

## Ссылки

- AOV-проект: https://github.com/dehai168/rv1106-aov-ipc
- Обзор AOV-гайда Rockchip (PDF + текстовый экстракт):
  https://github.com/dehai168/rv1106-aov-ipc/tree/main/docs
  (`docs/Rockchip_RV1106_Developer_Guide_Linux_AOV_CN.pdf`,
  `docs/design/aov-guide-extract.txt`)
- Luckfox #10: https://github.com/LuckfoxTECH/luckfox-pico/issues/10
- Luckfox #99: https://github.com/LuckfoxTECH/luckfox-pico/issues/99
- Luckfox #112 (JTAG): https://github.com/LuckfoxTECH/luckfox-pico/issues/112
- `luyi1888/rv1106-mcu`: https://github.com/luyi1888/rv1106-mcu
- `luyi1888/openocd` (target/interface configs):
  https://github.com/luyi1888/openocd
- `liamhays/rk3566-mcu`: https://github.com/liamhays/rk3566-mcu
- `D-Robotics/x5-libcam-sensor`:
  https://github.com/D-Robotics/x5-libcam-sensor
- `Lanxin-MRDVS/CameraSDK`:
  https://github.com/Lanxin-MRDVS/CameraSDK
- RK3568 TRM (основа RK3566-заметок):
  https://opensource.rock-chips.com/images/2/26/Rockchip_RK3568_TRM_Part1_V1.3-20220930P.PDF
- Rockchip `rkbin` (HPMCU-бинарники):
  https://github.com/rockchip-linux/rkbin/tree/master/bin/rv11
- Сторонний HAL с CRU-фиксом (упомянут в #99):
  https://github.com/Sekilsgs2/external_hal/tree/CRU_FIX
- RV1106 TRM V0.3 Part1:
  https://rockchip.fr/Rockchip%20RV1106%20TRM%20V0.3%20Part1.pdf
- RV1106 Datasheet Rev 1.8 (зеркало):
  https://atta.szlcsc.com/upload/public/pdf/source/20250728/0F25565987B346BAFAE15AD3F3BED3E9.pdf
- RV1106 Datasheet Rev 2.0:
  https://rockchip.fr/RV1106%20datasheet%20V2.0.pdf
- rkbin RV1106 release notes:
  https://github.com/rockchip-linux/rkbin/blob/master/doc/release/RV1106_EN.md
- Rockchip I2C Developer Guide V2.2.0 (original; 403 на 2026-11-24):
  http://pro934ad4.pic3.ysjianzhan.cn/upload/Rockchip_Developer_Guide_I2C_EN.pdf
  Локальная копия: `/home/spectre/Rockchip_Developer_Guide_I2C_EN.pdf`
  (sha256 `c3f463…`, идентична зеркалу); снимок —
  `snapshot/rockchip-i2c-guide/Rockchip_Developer_Guide_I2C_EN.pdf`.
  Зеркало:
  https://github.com/as-jackson/Rockchip-Docs/blob/main/en/Common/I2C/Rockchip_Developer_Guide_I2C_EN.pdf
- linux-rockchip 029415:
  https://lists.infradead.org/pipermail/linux-rockchip/2022-February/029415.html
- Зеркало документации Rockchip:
  https://github.com/as-jackson/Rockchip-Docs
- `SOC_Internal_MCU_CN` (internal, не копировался):
  https://github.com/as-jackson/Rockchip-Docs/blob/main/cn/Common/MCU/Rockchip_Developer_Guide_SOC_Internal_MCU_CN.pdf

## Провенанс снимков

Снимок: 43 файла, 48 558 657 Б. Лимита на число файлов и размер нет.
Дата снятия — 2026-11-24 (Rev 2.0 даташита и PDF AIGLASS добавлены 2026-11-25/26);
зачистка отработавших файлов — 2026-11-25
(удалено 7 файлов dehai, 107 191 Б; повторное снятие — «Как обновить
снимок»). Файлы не редактировались.

| Upstream path | Локальный путь | Лицензия / SPDX | sha256 | Размер | Дата | Pin |
|---|---|---|---|---|---|---|
| `rv1106-mcu/README.md` | `snapshot/luyi1888-rv1106-mcu/README.md` | GPL-3.0 (repo `LICENSE`) | `52d7f9599279eff37d5d8f95301fd0b343a27d47131219131c9082c295abf07b` | 621 | 2026-11-24 | `a72209af76abc32f5d88e1292cbb023a6b0ada9b` |
| `rv1106-mcu/mcutool.c` | `snapshot/luyi1888-rv1106-mcu/mcutool.c` | GPL-3.0 (repo `LICENSE`) | `13ad0b276f66f32c49ca2e512025a81d0788c01f35b5d5e0b25f1c9edca86cb8` | 4213 | 2026-11-24 | `a72209af76abc32f5d88e1292cbb023a6b0ada9b` |
| `openocd/tcl/target/rv1106-mcu.cfg` | `snapshot/luyi1888-openocd/tcl/target/rv1106-mcu.cfg` | GPL-2.0-or-later (SPDX) | `e05011574f2cfde72db051abee13ff74972d8c1bdb6b276391f7cef4b3c567b0` | 606 | 2026-11-24 | `0678540e99f708e06d09b34f23f9d1acaf4530c6` |
| `openocd/tcl/interface/dirtyjtag-cjtag.cfg` | `snapshot/luyi1888-openocd/tcl/interface/dirtyjtag-cjtag.cfg` | GPL-2.0-or-later (SPDX) | `ce9c0e26e98dbbcd8fae59a768b8faceec7bb2f5591e998a0217254293e18b6b` | 202 | 2026-11-24 | `0678540e99f708e06d09b34f23f9d1acaf4530c6` |
| `rk3566-mcu/rk3566_mcu_notes.md` | `snapshot/liamhays-rk3566-mcu/rk3566_mcu_notes.md` | GPL-3.0 (repo `LICENSE`) | `4619da10f29113d36cf9d13c86416505c07bf9b98891221db4b9c42eedf0f265` | 37422 | 2026-11-24 | `16e975a9a405dc4d79ab510bdbf37a1d5bb1a060` |
| `rk3566-mcu/examples/mcu_wakeup/mcu_wakeup.c` | `snapshot/liamhays-rk3566-mcu/examples/mcu_wakeup/mcu_wakeup.c` | GPL-3.0 (repo `LICENSE`) | `7daf55de3986611f05ff2330405be1a4b7fae056bffd841c82190ce040b7093c` | 7046 | 2026-11-24 | `16e975a9a405dc4d79ab510bdbf37a1d5bb1a060` |
| `rk3566-mcu/examples/hello_mailbox/hello_mailbox.c` | `snapshot/liamhays-rk3566-mcu/examples/hello_mailbox/hello_mailbox.c` | GPL-3.0 (repo `LICENSE`) | `ccdcf4049e1b50d46df8392da38bff82e98794cfd1f44cf1b88da77cbc16b79c` | 4205 | 2026-11-24 | `16e975a9a405dc4d79ab510bdbf37a1d5bb1a060` |
| `rk3566-mcu/rk3566_mbox.dts` | `snapshot/liamhays-rk3566-mcu/rk3566_mbox.dts` | GPL-2.0 (Rockchip BSP, per header); repo GPL-3.0 | `8142d059872b0dce3876beb25a8e133a4e17349fa74ef2d476f75003f6178cd7` | 735 | 2026-11-24 | `16e975a9a405dc4d79ab510bdbf37a1d5bb1a060` |
| `rockchip-rv1106-trm/Rockchip_RV1106_TRM_V0.3_Part1.pdf` | `snapshot/rockchip-rv1106-trm/Rockchip_RV1106_TRM_V0.3_Part1.pdf` | Rockchip doc; all rights reserved (research copy) | `dc0121f7b67611af35c84b7a49e4a0c33585999059ad5a9bbf5b331c15ac9184` | 24 621 576 | 2026-11-24 | V0.3, 2022-03-24, 877 с.; static PDF |
| `rockchip-rv1106-datasheet/RV1106_Datasheet_Rev1.8.pdf` | `snapshot/rockchip-rv1106-datasheet/RV1106_Datasheet_Rev1.8.pdf` | Rockchip datasheet; all rights reserved (research copy) | `2cac8eded045e404dc67d4d4662684cbef48ffb1737e3533f52e798e5ba4a017` | 1 919 244 | 2026-11-24 | Rev 1.8, 2025-03-12, 25 с.; static PDF |
| `rockchip-rv1106-datasheet/RV1106_Datasheet_Rev2.0.pdf` | `snapshot/rockchip-rv1106-datasheet/RV1106_Datasheet_Rev2.0.pdf` | Rockchip datasheet; all rights reserved (research copy) | `53476c5ad66bc0cb8da5d7c5c4e72cd6f3365c9ad3209a36855a523c7b453284` | 2 382 782 | 2026-11-25 | Rev 2.0, 2026-04-02, 31 с.; static PDF |
| `rockchip-i2c-guide/Rockchip_Developer_Guide_I2C_EN.pdf` | `snapshot/rockchip-i2c-guide/Rockchip_Developer_Guide_I2C_EN.pdf` | Rockchip public doc; all rights reserved (research copy) | `c3f463921e446e7afd70b87f9a77dd9fc32f3568728c3ecf5a42f1a7981a98cb` | 315 278 | 2026-11-24 | local = mirror `a1717bfc5f2412d7b1c06633debb896154699807`; original URL 403 |
| `rockchip-linux-rkbin/doc/release/RV1106_EN.md` | `snapshot/rockchip-linux-rkbin/doc/release/RV1106_EN.md` | Rockchip release notes (repo) | `cde13f19c93dce5a15dd806582f494a1f3f22f3dcfde76476fcdbf856c6f6b36` | 43 323 | 2026-11-24 | `3e288fe814e059dd06833495f845cab04ac20a5c` |
| `linux-rockchip/2022-February/029415.html` | `snapshot/linux-rockchip/2022-February/029415.html` | public mailing list; kernel patch GPL-2.0-or-later | `686d5cbdd6ee292d6dde8a9dea330cdb96c1999d9a4c4bf6ecd3d8db15387080` | 5 043 | 2026-11-24 | 2022-02-10, no pin |

### dehai168/rv1106-aov-ipc (pin `07a2f553…`)

Репозиторий без `LICENSE`; после зачистки 2026-11-25 осталось 15 выбранных файлов, они включены по решению владельца
проекта как read-only research copy, не для переиспользования кода. Полный
репозиторий не копировался: UI, `www/`, `third_party/`, `models/`, `assets/`
и остальные файлы остались в локальной копии `../rv1106-aov-ipc`.

| Upstream path | Локальный путь | Лицензия | sha256 | Размер | Дата | Pin |
|---|---|---|---|---|---|---|
| `README.md` | `snapshot/dehai168-rv1106-aov-ipc/README.md` | no LICENSE (all rights reserved; owner-approved research copy) | `6ada9d1a3eb75c6a740eecaf101f5a76d2f7d6bc831e075e767c1fd239f4d213` | 3514 | 2026-11-24 | `07a2f553bc83eae8ccb3fa7a805403da6aef6dd7` |
| `docs/design/aov-probe-notes.md` | `snapshot/dehai168-rv1106-aov-ipc/docs/design/aov-probe-notes.md` | no LICENSE (all rights reserved; owner-approved research copy) | `bd2ec08787a23655f4e29b54eb835e36b17d2d61614b4c135bce7d7717f0cfd7` | 4377 | 2026-11-24 | `07a2f553bc83eae8ccb3fa7a805403da6aef6dd7` |
| `docs/design/aov-resume-blockers.md` | `snapshot/dehai168-rv1106-aov-ipc/docs/design/aov-resume-blockers.md` | no LICENSE (all rights reserved; owner-approved research copy) | `b1a663704c16fd2dc89ea57836f93005c0dded260a7f086c1520ef347e6e5d5c` | 3810 | 2026-11-24 | `07a2f553bc83eae8ccb3fa7a805403da6aef6dd7` |
| `docs/design/aov-hpmcu-wakeup-plan.md` | `snapshot/dehai168-rv1106-aov-ipc/docs/design/aov-hpmcu-wakeup-plan.md` | no LICENSE (all rights reserved; owner-approved research copy) | `438b11bd880d0cbbefbfc6de842fa3e6214ccfab9304c50bfd96f316b73e4fb1` | 3584 | 2026-11-24 | `07a2f553bc83eae8ccb3fa7a805403da6aef6dd7` |
| `docs/design/aov-guide-extract.txt` | `snapshot/dehai168-rv1106-aov-ipc/docs/design/aov-guide-extract.txt` | no LICENSE (all rights reserved; owner-approved research copy) | `d25de2ea56e5ecd9b8f785f7b3e43a9335b5578bbe36900b2a2d0dfb94d927bd` | 30853 | 2026-11-24 | `07a2f553bc83eae8ccb3fa7a805403da6aef6dd7` |
| `docs/Rockchip_RV1106_Developer_Guide_Linux_AOV_CN.pdf` | `snapshot/dehai168-rv1106-aov-ipc/docs/Rockchip_RV1106_Developer_Guide_Linux_AOV_CN.pdf` | Rockchip doc, no LICENSE in repo (owner-approved research copy) | `e51a74d6e8fc90684d9148e5dd6732f61eae04bbf584e50613a83c6705c0da57` | 7 377 217 | 2026-11-24 | `07a2f553bc83eae8ccb3fa7a805403da6aef6dd7` |
| `config/default_config.json` | `snapshot/dehai168-rv1106-aov-ipc/config/default_config.json` | no LICENSE (all rights reserved; owner-approved research copy) | `292e0230eeb53dc305587f11db3f63b3d04a9da6434941fb6bfa1472ec5e503a` | 4139 | 2026-11-24 | `07a2f553bc83eae8ccb3fa7a805403da6aef6dd7` |
| `src/system/storage_service.c` | `snapshot/dehai168-rv1106-aov-ipc/src/system/storage_service.c` | no LICENSE (all rights reserved; owner-approved research copy) | `1db825e13f8332900db86aa611aee45b8460d8bc3ae7c89a2ef4a8c25d371f66` | 21252 | 2026-11-24 | `07a2f553bc83eae8ccb3fa7a805403da6aef6dd7` |
| `src/media/media_service.c` | `snapshot/dehai168-rv1106-aov-ipc/src/media/media_service.c` | no LICENSE (all rights reserved; owner-approved research copy) | `e4c2d40354f670b1febec54774c76ea84e278443bb78a9de441f5d0017ab67e1` | 52322 | 2026-11-24 | `07a2f553bc83eae8ccb3fa7a805403da6aef6dd7` |
| `src/media/media_osd.c` | `snapshot/dehai168-rv1106-aov-ipc/src/media/media_osd.c` | no LICENSE (all rights reserved; owner-approved research copy) | `ef874308fc0845e78ee15ef2053b4de974354b8b3a3ffc17b9a2947a738d2230` | 21070 | 2026-11-24 | `07a2f553bc83eae8ccb3fa7a805403da6aef6dd7` |
| `src/record/record_service.c` | `snapshot/dehai168-rv1106-aov-ipc/src/record/record_service.c` | no LICENSE (all rights reserved; owner-approved research copy) | `b3124f574e20a77d4d91086bcacc519e2aa76503d94fc6cab67934bad42c94d9` | 29492 | 2026-11-24 | `07a2f553bc83eae8ccb3fa7a805403da6aef6dd7` |
| `src/web/fmp4_mux.c` | `snapshot/dehai168-rv1106-aov-ipc/src/web/fmp4_mux.c` | no LICENSE (all rights reserved; owner-approved research copy) | `3ce0f3bafb936ee31a68c2a4cfbe6527bb61d86406103e6df9a6490c96d53c32` | 12874 | 2026-11-24 | `07a2f553bc83eae8ccb3fa7a805403da6aef6dd7` |
| `src/face/rknn_face.c` | `snapshot/dehai168-rv1106-aov-ipc/src/face/rknn_face.c` | no LICENSE (all rights reserved; owner-approved research copy) | `237759b70797c20592c2583a5fc127d21488cbc7bd6dc3bc42bb1cae80af7c14` | 10414 | 2026-11-24 | `07a2f553bc83eae8ccb3fa7a805403da6aef6dd7` |
| `scripts/run_aov_soak.sh` | `snapshot/dehai168-rv1106-aov-ipc/scripts/run_aov_soak.sh` | no LICENSE (all rights reserved; owner-approved research copy) | `b6422a1109252353bf958be58ce89aedb01979f6b828b0e4a765d46a80040ffe` | 975 | 2026-11-24 | `07a2f553bc83eae8ccb3fa7a805403da6aef6dd7` |
| `scripts/ipc_watchdog.sh` | `snapshot/dehai168-rv1106-aov-ipc/scripts/ipc_watchdog.sh` | no LICENSE (all rights reserved; owner-approved research copy) | `80e8ee9226b2ca0cf8c3f36b0d38f99614525d399431795e1331bf202eebdc79` | 1677 | 2026-11-24 | `07a2f553bc83eae8ccb3fa7a805403da6aef6dd7` |

### as-jackson/Rockchip-Docs (pin `a1717bfc…`)

5 public-документов Rockchip. `SOC_Internal_MCU_CN` не копировался: помечен
«内部资料»; его факты пересказаны в разделе выше.

| Upstream path | Локальный путь | Лицензия | sha256 | Размер | Дата | Pin |
|---|---|---|---|---|---|---|
| `Common/IO-DOMAIN/Rockchip_Developer_Guide_Linux_IO_DOMAIN_CN.pdf` | `snapshot/rockchip-docs/Common/IO-DOMAIN/Rockchip_Developer_Guide_Linux_IO_DOMAIN_CN.pdf` | Rockchip public doc; all rights reserved (research copy) | `18181dd8abc73802b4518d886ab870f571e4a5bb3c40fcc05079c48c720c0a87` | 687 874 | 2026-11-24 | `a1717bfc5f2412d7b1c06633debb896154699807` |
| `Common/PINCTRL/Rockchip_Developer_Guide_Linux_Pinctrl_EN.pdf` | `snapshot/rockchip-docs/Common/PINCTRL/Rockchip_Developer_Guide_Linux_Pinctrl_EN.pdf` | Rockchip public doc; all rights reserved (research copy) | `538f09c11e85cae62cd80c41260f6373f76cdd0597f8815f650b5dead36f0335` | 104 099 | 2026-11-24 | `a1717bfc5f2412d7b1c06633debb896154699807` |
| `Common/POWER/Rockchip_Developer_Guide_Power_Analysis_EN.pdf` | `snapshot/rockchip-docs/Common/POWER/Rockchip_Developer_Guide_Power_Analysis_EN.pdf` | Rockchip public doc; all rights reserved (research copy) | `0e38ef1ccd4c04aa33050ec2d9591d278856938835457ca57b6d78b2215aa1ff` | 1 139 838 | 2026-11-24 | `a1717bfc5f2412d7b1c06633debb896154699807` |
| `Common/RGA/Rockchip_Developer_Guide_RGA_EN.pdf` | `snapshot/rockchip-docs/Common/RGA/Rockchip_Developer_Guide_RGA_EN.pdf` | Rockchip public doc; all rights reserved (research copy) | `4b5845e3093bfc4d2611352307ac14a73c9d3dd5ff69fc3c5f2443c5d3fd0999` | 494 388 | 2026-11-24 | `a1717bfc5f2412d7b1c06633debb896154699807` |
| `Linux/Camera/Rockchip_Trouble_Shooting_Linux5.10_Camera_EN.pdf` | `snapshot/rockchip-docs/Linux/Camera/Rockchip_Trouble_Shooting_Linux5.10_Camera_EN.pdf` | Rockchip public doc; all rights reserved (research copy) | `222405ebd79df4045ddededd8bcf56d1be81225f15eb43984ef7b7a72275b355` | 403 306 | 2026-11-24 | `a1717bfc5f2412d7b1c06633debb896154699807` |

### makevary/AIGLASS_DEV_ENV (pin `1baceb45…`)

PDF из SDK AIGLASS (RV1106B/RV1103B IPC V1.0.0, 2024-10-12), путь сохранён
после `rk_docs/en/`. `Rockchip_Developer_Guide_Linux_AOV_EN.pdf` — V1.1.0
(2024-10-14, 37 с.) новее нашей CN V1.0.4 (2024-04-27, 26 с.), поэтому взят;
`Rockchip_Trouble_Shooting_Linux5.10_Camera_EN.pdf` — другой выпуск, чем в
`rockchip-docs/` (429 753 Б против 403 306 Б, sha не совпадает), хранится как
отдельная копия. README репозитория Apache-2.0, сами PDF — Rockchip public
doc, all rights reserved (research copy).

| Upstream path | Локальный путь | Лицензия | sha256 | Размер | Дата | Pin |
|---|---|---|---|---|---|---|
| `rk_docs/en/ipc/Rockchip_RV1106_RV1103B_Instructions_API_Differential_EN.pdf` | `snapshot/rockchip-docs-aiglass/ipc/Rockchip_RV1106_RV1103B_Instructions_API_Differential_EN.pdf` | Rockchip public doc; all rights reserved (research copy) | `23a45d656de514bbc40d76cbd31112e24c4a858b87f81057163ba16e52ddb53f` | 116 956 | 2026-11-26 | `1baceb45c22deb0a3d086ad5c128aeb18c6fae6f`; V1.0.0, 2024-09-01 |
| `rk_docs/en/media/Rockchip_Developer_Guide_Linux_Rockit_Runtime_EN.pdf` | `snapshot/rockchip-docs-aiglass/media/Rockchip_Developer_Guide_Linux_Rockit_Runtime_EN.pdf` | Rockchip public doc; all rights reserved (research copy) | `2c3a34dfdbe1d5682257f71e205e369f61f1cebd0809246d4477a9c033d86d17` | 201 500 | 2026-11-26 | `1baceb45c22deb0a3d086ad5c128aeb18c6fae6f` |
| `rk_docs/en/media/Rockchip_Trouble_Shooting_Linux_VENC_EN.pdf` | `snapshot/rockchip-docs-aiglass/media/Rockchip_Trouble_Shooting_Linux_VENC_EN.pdf` | Rockchip public doc; all rights reserved (research copy) | `9d4b03521049900e0328988802daf30cd17eedbb5daae1ee45a1d8f300a86ac7` | 251 363 | 2026-11-26 | `1baceb45c22deb0a3d086ad5c128aeb18c6fae6f` |
| `rk_docs/en/media/Rockchip_Developer_Guide_Linux_AOV_EN.pdf` | `snapshot/rockchip-docs-aiglass/media/Rockchip_Developer_Guide_Linux_AOV_EN.pdf` | Rockchip public doc; all rights reserved (research copy) | `e29ebad7598f12fb7245e0dd6c821c4da2fb62cf306da65d4e554cc152addeac` | 7 759 224 | 2026-11-26 | `1baceb45c22deb0a3d086ad5c128aeb18c6fae6f`; V1.1.0, 2024-10-14 |
| `rk_docs/en/media/Rockchip_Trouble_Shooting_Linux5.10_Camera_EN.pdf` | `snapshot/rockchip-docs-aiglass/media/Rockchip_Trouble_Shooting_Linux5.10_Camera_EN.pdf` | Rockchip public doc; all rights reserved (research copy) | `287a43249b924eba1a9ef1e355a3a5f61de4df81d11b6780295f47cf70d8ef38` | 429 753 | 2026-11-26 | `1baceb45c22deb0a3d086ad5c128aeb18c6fae6f` |

Причина хранения 7.7 МБ AOV EN: единственная версия новее CN V1.0.4, содержит
раздел 3.1.3 (resume периферии, включая `SAMPLE_COMM_AOV_BindUsb`) и раздел
5.x с потреблением RV1106B; без неё нельзя проверить, что AOV-API чипа не
менялись.

### D-Robotics/x5-libcam-sensor (pin `8c41592…`)

Код проприетарный (Horizon, all rights reserved, без `LICENSE`); 4 файла
включены по решению владельца как read-only research copy. `Lanxin CameraSDK`
не копировался: в нём нет SC230AI/RV1106-кода.

| Upstream path | Локальный путь | Лицензия | sha256 | Размер | Дата | Pin |
|---|---|---|---|---|---|---|
| `sc230ai/inc/sc230ai_setting.h` | `snapshot/drobotics-x5-libcam-sensor/sc230ai/inc/sc230ai_setting.h` | no LICENSE (Horizon all rights reserved; owner-approved research copy) | `d4eabdc27c308e40620aa1c28b45da43e5b511df72947789c921a1468e7e0eae` | 18 681 | 2026-11-24 | `8c4159238e5a0db768d273853e4dce0039522cba` |
| `sc230ai/sc230ai_utility.c` | `snapshot/drobotics-x5-libcam-sensor/sc230ai/sc230ai_utility.c` | no LICENSE (Horizon all rights reserved; owner-approved research copy) | `3ad03e6920c5dc5d440e20d907e6dfb9b59cb7ba4e127bec71da174505ee8c74` | 25 721 | 2026-11-24 | `8c4159238e5a0db768d273853e4dce0039522cba` |
| `sc230ai/MaybeUsed` | `snapshot/drobotics-x5-libcam-sensor/sc230ai/MaybeUsed` | no LICENSE (Horizon all rights reserved; owner-approved research copy) | `061183ab36e7b67e92095aa62bfeba939d1f37b7b8643eaf8f7a9980c275d3ee` | 3 753 | 2026-11-24 | `8c4159238e5a0db768d273853e4dce0039522cba` |
| `sc230ai_v4l2/sc230ai_camera_helper.c` | `snapshot/drobotics-x5-libcam-sensor/sc230ai_v4l2/sc230ai_camera_helper.c` | no LICENSE (Horizon all rights reserved; owner-approved research copy) | `3da75b352b026c6415dcea276d812d0febece0059c8cec5d36dc0dd9e091e408` | 2 335 | 2026-11-24 | `8c4159238e5a0db768d273853e4dce0039522cba` |

Не снято:

- `dehai168/rv1106-aov-ipc` — остальные файлы репозитория (UI, `www/`,
  `third_party/`, `models/`, `assets/` и не выбранные docs/src) не
  копировались; 15 оставшихся файлов — в таблице выше (7 отработавших удалены 2026-11-25). У репозитория нет
  `LICENSE`; снимок включён по решению владельца проекта.
- `Rockchip_RV1106_Developer_Guide_Linux_AOV_CN.pdf` — включён в снимок dehai
  (таблица выше) вместе с текстовым экстрактом.
- `cn/Common/MCU/Rockchip_Developer_Guide_SOC_Internal_MCU_CN.pdf` — помечен
  «内部资料»; не копировался. Факты: гайд покрывает только открытый BUS MCU,
  PMU/DDR MCU исключены; AP/MCU JTAG переключается через GRF (пример RK3576,
  не RV1106).
- `Lanxin-MRDVS/CameraSDK` — не копировался: в дереве нет SC230AI/RV1106-кода,
  только проприетарные библиотеки/API для RGBD/dToF-камер Lanxin.
- Остальные файлы X5 (`camera_sensor_*`, другие сенсоры, Makefile) не
  копировались; выбраны 4 файла SC230AI.
- `luyi1888/rv1106-mcu/rv1106-mcu-led-blinky.bin` — бинарник, не текст; не
  входит в снимок, ссылка и команда запуска выше.

### Крупные источники

TRM, datasheet, I2C guide, AOV guide PDF и 5 документов Rockchip-Docs —
проприетарные документы Rockchip; они включены в `snapshot/` как read-only
research copy. `rkbin` release notes и письмо linux-rockchip — обычные
текстовые снимки. Остальные файлы dehai, X5 и Lanxin — см. «Не снято».

## Как обновить снимок

```bash
git clone --depth 1 https://github.com/luyi1888/rv1106-mcu.git /tmp/kilo/research-src/rv1106-mcu
git clone --depth 1 https://github.com/liamhays/rk3566-mcu.git /tmp/kilo/research-src/rk3566-mcu
git clone --depth 1 https://github.com/luyi1888/openocd.git /tmp/kilo/research-src/openocd
git clone https://github.com/dehai168/rv1106-aov-ipc.git /tmp/kilo/research-src/rv1106-aov-ipc
git clone --depth 1 https://github.com/as-jackson/Rockchip-Docs.git /tmp/kilo/research-src/Rockchip-Docs
git clone --depth 1 https://github.com/D-Robotics/x5-libcam-sensor.git /tmp/kilo/research-src/x5-libcam-sensor
git -C /tmp/kilo/research-src/rv1106-mcu rev-parse HEAD
git -C /tmp/kilo/research-src/rk3566-mcu rev-parse HEAD
git -C /tmp/kilo/research-src/openocd rev-parse HEAD
git -C /tmp/kilo/research-src/rv1106-aov-ipc rev-parse HEAD
git -C /tmp/kilo/research-src/Rockchip-Docs rev-parse HEAD
git -C /tmp/kilo/research-src/x5-libcam-sensor rev-parse HEAD
```

Скачивание и проверка крупных источников:

```bash
curl -sS -L -o /tmp/kilo/rv1106-src/rv1106-trm-v0.3-part1.pdf 'https://rockchip.fr/Rockchip%20RV1106%20TRM%20V0.3%20Part1.pdf'
curl -sS -L -o /tmp/kilo/rv1106-src/atta.pdf 'https://atta.szlcsc.com/upload/public/pdf/source/20250728/0F25565987B346BAFAE15AD3F3BED3E9.pdf'
curl -sS -L -o /tmp/kilo/rv1106-src/RV1106_Datasheet_Rev2.0.pdf 'https://rockchip.fr/RV1106%20datasheet%20V2.0.pdf'
curl -sS -L -o /tmp/kilo/rv1106-src/rkbin-RV1106_EN.md 'https://raw.githubusercontent.com/rockchip-linux/rkbin/master/doc/release/RV1106_EN.md'
curl -sS -L -o /tmp/kilo/rv1106-src/rockchip-i2c-guide-en.pdf 'https://raw.githubusercontent.com/as-jackson/Rockchip-Docs/main/en/Common/I2C/Rockchip_Developer_Guide_I2C_EN.pdf'
curl -sS -L -o /tmp/kilo/rv1106-src/linux-rockchip-029415.html 'https://lists.infradead.org/pipermail/linux-rockchip/2022-February/029415.html'
sha256sum /tmp/kilo/rv1106-src/rv1106-trm-v0.3-part1.pdf /tmp/kilo/rv1106-src/atta.pdf /tmp/kilo/rv1106-src/RV1106_Datasheet_Rev2.0.pdf /tmp/kilo/rv1106-src/rkbin-RV1106_EN.md /tmp/kilo/rv1106-src/rockchip-i2c-guide-en.pdf /tmp/kilo/rv1106-src/linux-rockchip-029415.html
cp /tmp/kilo/rv1106-src/rv1106-trm-v0.3-part1.pdf research/rv1106-aov/snapshot/rockchip-rv1106-trm/Rockchip_RV1106_TRM_V0.3_Part1.pdf
cp /tmp/kilo/rv1106-src/atta.pdf research/rv1106-aov/snapshot/rockchip-rv1106-datasheet/RV1106_Datasheet_Rev1.8.pdf
cp /tmp/kilo/rv1106-src/RV1106_Datasheet_Rev2.0.pdf research/rv1106-aov/snapshot/rockchip-rv1106-datasheet/RV1106_Datasheet_Rev2.0.pdf
cp /tmp/kilo/rv1106-src/rockchip-i2c-guide-en.pdf research/rv1106-aov/snapshot/rockchip-i2c-guide/Rockchip_Developer_Guide_I2C_EN.pdf
cp /tmp/kilo/rv1106-src/rkbin-RV1106_EN.md research/rv1106-aov/snapshot/rockchip-linux-rkbin/doc/release/RV1106_EN.md
cp /tmp/kilo/rv1106-src/linux-rockchip-029415.html research/rv1106-aov/snapshot/linux-rockchip/2022-February/029415.html
```

Исходный URL I2C guide (`http://pro934ad4.pic3.ysjianzhan.cn/...`) отдаёт
403; для проверки используется зеркало `as-jackson/Rockchip-Docs`.

Для dehai скопировать 15 путей из таблицы `dehai168/rv1106-aov-ipc`, для
Rockchip-Docs — 5 путей, для X5 — 4 пути из соответствующих таблиц; для
остальных репозиторных снимков — перечисленные файлы в те же пути
`snapshot/`. Затем пересчитать `sha256sum`, обновить таблицу провенанса, дату
снятия и запись в `CHANGELOG.md` → `[Не выпущено]`. Править файлы внутри `snapshot/` нельзя:
обновление — только новой копией с новым пином.

AIGLASS PDF (путь после `rk_docs/en/`):

```bash
AIGLASS=https://raw.githubusercontent.com/makevary/AIGLASS_DEV_ENV/1baceb45c22deb0a3d086ad5c128aeb18c6fae6f
curl -fsSL -o research/rv1106-aov/snapshot/rockchip-docs-aiglass/ipc/Rockchip_RV1106_RV1103B_Instructions_API_Differential_EN.pdf "$AIGLASS/rk_docs/en/ipc/Rockchip_RV1106_RV1103B_Instructions_API_Differential_EN.pdf"
curl -fsSL -o research/rv1106-aov/snapshot/rockchip-docs-aiglass/media/Rockchip_Developer_Guide_Linux_Rockit_Runtime_EN.pdf "$AIGLASS/rk_docs/en/media/Rockchip_Developer_Guide_Linux_Rockit_Runtime_EN.pdf"
curl -fsSL -o research/rv1106-aov/snapshot/rockchip-docs-aiglass/media/Rockchip_Trouble_Shooting_Linux_VENC_EN.pdf "$AIGLASS/rk_docs/en/media/Rockchip_Trouble_Shooting_Linux_VENC_EN.pdf"
curl -fsSL -o research/rv1106-aov/snapshot/rockchip-docs-aiglass/media/Rockchip_Developer_Guide_Linux_AOV_EN.pdf "$AIGLASS/rk_docs/en/media/Rockchip_Developer_Guide_Linux_AOV_EN.pdf"
curl -fsSL -o research/rv1106-aov/snapshot/rockchip-docs-aiglass/media/Rockchip_Trouble_Shooting_Linux5.10_Camera_EN.pdf "$AIGLASS/rk_docs/en/media/Rockchip_Trouble_Shooting_Linux5.10_Camera_EN.pdf"
sha256sum research/rv1106-aov/snapshot/rockchip-docs-aiglass/*/*.pdf
```
## D2/TB: итоги экспериментальной линии (ветка `feature/mcu-alwayson-bipc`)

Полная история и цифры — в ветке (`research/rv1106-aov/README.md` §D2.9,
76 коммитов); в `main` перенесены только независимые фиксы и инструменты.

- **A4 подтверждён:** в AP-only pseudo-suspend (AP в WFI, PMU FSM off) MCU
  после DPM suspend не получает ISP-кадры/статистику (`ISP_GET_STATS`
  виснет, `ris/mis=0`); `aov_keep_isp=1` даёт KI-071, pre-ENTER ломается
  на общем I2C4. Воспроизведено и на AOV-, и на TB-образе. Поэтому
  «MCU-MD + wake-proxy» архитектурно заблокирован.
- **TB AP-камера:** причина `mipi-csi2-hw ERR1:0x10 (fs/fe mis)` —
  `CONFIG_VIDEO_ROCKCHIP_THUNDER_BOOT_ISP=y` (в AOV-ядре выключен) и
  отсутствие `aov-reserved` у `rkcif_mipi_lvds`; после их правки AP
  стримит (RTSP H265 `/live/0`).
- **Продуктовая схема на TB:** AP владеет ISP, PMU-таймер будит AP,
  после deep-resume сторож переоткрывает камеру (`suspend_stats` →
  `setsid rkipc`): 30 с — 57.7 мА (стенд) / 44.5 мА (демон за час),
  10 с — 81.2 мА; NAND-ошибок нет; 2-часовой soak 165 циклов.
- **В `main` из этого перенесено:** фикс распаковки (`rockchip_decompress`),
  `keep-mcu` (`rockchip_thunderboot_service`), `fast_resume=media` и
  ускоренный exec-resume в divinus, `bench/tb_wake_cycle.py` и обновлённые
  bench-инструменты.

## R5: итог keep-media ISP3A (ветка `research/aov-isp3a-keepmedia`, 2026-12-06)

Ветка от `main`, в `main` не мержится. Профиль
`BoardConfig-...-SC230AI-ISP3A.mk`: main U-Boot/busybox, 1M idblock,
MCU-борд `oko-isp3a-sc230ai-ADC`; DUT — `rootfs-main-busybox.img`
(KI-085), ядро с гейтами keep-media.

**Гипотезы.**

- **H1 (ISP-конвейер и 3A живут во сне) — подтверждено.** R2-гейт
  `bench/isp3a_mcu_cycle.py` (mode 5): 10/10 циклов, сон 10.03–10.05 с,
  ring `magic_ok=True`, в каждом цикле свежие POLL с меняющимися BAY3D
  LODIF/HIDIF и AE/AWB, `mipi/fsfe/sfc/ubi=0`. При
  `keep_media_suspend=1` rkisp/rkcif/sc230ai/i2c-rk3x не разбирают
  конвейер SC230AI→CSI2→rkcif→rkisp на suspend, и MCU читает 3A-регистры
  без владения ISP.
- **H2 (3A без владения ISP) — подтверждено с оговоркой.** Read-only loop
  публикует `rtt_2a_res` и DDR-ring; абсолютные значения с AP-3A
  (rkaiq) не сверялись, доказана пригодность для MD и изменение
  статистики, а не калибровка.
- **H3 (wake ≤100 мс) — не подтверждено end-to-end.** Решение MCU
  (дебаунс + mailbox) укладывается в ≤60 мс, но путь
  AP_RESUME→API/кадр занимает 2.9–41.8 с (exec-resume, media, сеть).
  Для продукта нужен отдельный бюджет resume-пути, а не только MCU.

**R3 — детекция.** `bench/isp3a_motion.py --events 20` → **20/20 PASS**:
AP в WFI, MCU по BAY3D ловит реальное движение и шлёт AP_RESUME;
`aov_state=alwayson_motion`, ring RESUME `md=1`, `mipi/fsfe/sfc/ubi=0`;
wall от suspend до API 2.91–41.75 с (медиана 5.69, среднее 12.06).
В первом прогоне 3 события подряд дали «AP did not suspend»: движение в
момент `echo mem` абортирует вход в сон (AP получает AP_RESUME до
power-down, `wait_down` не видит down). Это артефакт харнеса, не дефект
MCU; повторная арминга теперь ждёт 5 с (`isp3a_motion.py`), после чего
20/20.

**R4 — энергия (INA3221 CH3, ESP32-мост).**

- alwayson + keep-media (режим детекции), 60-мин соак
  `sleep_power.py --scenario alwayson --aov-seconds 3600 --aov-keep-isp
  --heartbeat-seconds 30 --fast-resume exec`: **полка 127.6 мА** (p50;
  mean 136 по всему 68-мин прогону, min 96), awake 237–256 мА. Первые
  ~10 мин были частые motion-пробуждения (p50 фазы 204), затем AP ушёл в
  непрерывный сон на ~58 мин. Артефакт —
  `output/bench/power/20261206-114510-alwayson/`.
  **Quiet-HB через divinus не подтверждён:** при `heartbeat: true`,
  `heartbeat_interval_s: 30` и `quiet_timeout_s=30` в meta AP не
  проснулся за 58 мин (ручной путь с `devmem 0x1001c24=30` просыпался,
  но по motion, `aov_state=alwayson_motion`); см. KI-087.
- alwayson без keep-media (`--scenario soak`, PMU-путь): полка
  77.6/80.4 мА (p10/p50, mean 111.6 с учётом wake), awake mean 237.5 мА.
- proxy-продукт (10-с цикл, fast_resume=media): ~100 мА средняя,
  Ethernet/API в wake-окне недоступны.
- Вердикт: **NO-GO по продуктовой энергии** (планка 80 мА; стоп-порог
  150 мА для keep-media превышен). **Режим детекции — GO
  функционально**: MD + read-only 3A + AP_RESUME работают 20/20;
  продуктовая планка 80 мА к нему не применяется.

**RTC-wake опровергнут (KI-086).** Alarm срабатывает
(`RTC_STATUS0` bit4=1, `INT0_EN=0xff`), но GIC SPI 98 остаётся 0/0;
AP будится только MCU-детекцией.

**Интеграционные разрывы (KI-087).** `aov_keep_isp` в divinus управляет
только userspace `services_stop`; kernel-sysfs `keep_media_suspend`
пишется вручную (`echo 1 > .../keep_media_suspend`, иначе полка ~80 мА
и MCU не видит свежих 3A). Кроме того, установленный на DUT
`/oem/usr/bin/divinus` был старой сборкой без `meta_write_quiet`
(`quiet_timeout_s` в `meta.img` = `0xffffffff`, HB не срабатывал);
новая divinus ставится на стенд вручную, `oem.img` в `output/image/`
ещё старый. Для продукта нужны: API→sysfs keep-media, `meta_write_quiet`
в oem-образе и когерентный профиль.

**Осталось за скоупом R5:** сверка 3A с AP-3A, end-to-end resume-бюджет,
выключение MI/VENC в сне для снижения полки, 2-часовой соак без
SFC/UBI (KI-071/KI-085), перенос в продуктовую ветку.

## R6: чистый alwayson-соак и бюджет resume (2026-12-06)

- **Соак** `--scenario alwayson --aov-seconds 3600 --aov-keep-isp
  --heartbeat-seconds 30`: 54 HB-пробуждения, интервалы median 39.9 с
  (min 15.4, max 78.5), в логе `isp3a: quiet 30s, heartbeat`,
  `aov alwayson_heartb`, `keep_media_suspend=1`; CH3 p50 130 мА
  (mean 156.1, energy 849 мВт·ч за 68 мин, фаза suspend mean 154.2).
- **Отказ:** после ~35 мин (19:15) HB замолчал; AP спал 33 мин, API/SSH
  недоступны, `restore` не выполнился (STM8), помог только power-cycle —
  KI-088. До фикса alwayson не считать надёжным для продукта.
- **H3** (`bench/isp3a_resume_budget.py`, mode 5, 3 цикла): suspend
  обнаружен через 1.71 с; AP_RESUME→API 7.31–9.71 с (median 8.51),
  JPEG +0.05–0.08 с; kernel `PM: suspend entry→exit` 0.38 с. Доминирует
  userspace/network/media; divinus exec добавляется сверху.
- **Вывод:** HB работает, но нестабилен; энергетика продукта NO-GO
  (p50 130 мА > 80), детекция GO с оговоркой KI-088.

- **Фикс KI-088 (2026-12-06):** MCU шлёт `CMD_MCU_ALWAYSON_ENTER_ACK
  (0x12345612)` сразу после ENTER; ядро ждёт ACK до 1 с и при отсутствии
  шлёт EXIT/`-ao-stale-`, возвращает `-EAGAIN` — suspend отменяется,
  AP остаётся жив. Проверено: MCU входит в loop (`isp3a: t=...`),
  motion-resume и alwayson-цикл идут; длительный соак — следующий шаг.

## R7: 60-мин соак с ACK-фиксом KI-088 (2026-12-06)

- 69 HB-пробуждений за 60 мин (68 интервалов, median 44.8 с, min 31.0,
  max 78.9); цикл идёт до конца — **silent-stop из KI-088 не
  проявился**.
- **7 раз `-ao-stale-`**: ACK ENTER не пришёл за 1 с, ядро отменило
  suspend (`-EAGAIN`), divinus переармился — AP остался жив. Guard
  работает; остаточные пропуски ACK требуют retry/удлинения окна.
- CH3 p50 169.2 мА (mean 165.6, min 100), awake 875 с из 61 мин:
  exec-resume и 7 отмен дороже R6; продукт NO-GO остаётся.
- В UART **41 SFC DMA timeout / 55 UBIFS error** (`ubi0:0`) под
  alwayson+keep — KI-071; restore в конце не удался, power-cycle
  восстановил `rw`/dmesg без ошибок. 2-часовой KI-071 отложен до
  разбора SFC.

## R8: media-vs-exec и триггер KI-071 (2026-12-07)

- **exec** (R7, 60 мин): 41 `SFC DMA timeout` / 55 `UBIFS error`,
  p50 169 мА, API в wake-окне поднимается.
- **media** (30 мин, `fast_resume=media`): **0 SFC / 0 UBIFS**, p50
  83.2 мА, но API в HB-окне не поднимается (`resumes=0` в sampler;
  UART подтверждает HB-циклы и 2 `-ao-stale-`).
- **Вывод:** SFC DMA timeout вызывает exec/чтение rootfs (libc/OSD)
  под уже стримящим ISP, а не сам keep-media/alwayson. Media-HB дешёвый
  и без SFC, но не отдаёт API. Далее: hybrid media(HB)/exec(motion),
  preload/pin libs перед exec или retry после reset в SFC-драйвере.

## R9: SFC PIO как workaround KI-071 (2026-12-07)

- **DMA** exec (R7): 41 SFC / 55 UBIFS за 60 мин; preload шрифтов/libs
  (30 мин) — 67/34, не помог.
- **PIO** (`rockchip,sfc-no-dma` в AOV DTS): 30-мин exec — **0 SFC /
  0 UBIFS**, 41 resume, 1 `-ao-stale-`, p50 160.4 мА, restore True.
- Причина: SFC DMA под стримящим ISP; PIO (CPU-поллинг) надёжен, но
  NAND медленнее (boot/OTA). 2-часовой soak — следующий шаг.

## R10: 2-часовой PIO soak (2026-12-07)

- 139 resume, 138 интервалов (median 44.4 с, min 21.4, max 79.3);
  **0 SFC / 0 UBIFS**, 7 `-ao-stale-` (ACK-guard отменял suspend, AP жив);
  p50 172.8 мА (mean 166.9), restore True.
- KI-071 workaround подтверждён: PIO убирает SFC/UBIFS на 2 ч. Цена —
  NAND медленнее (boot/OTA); DMA-причина и остаточные ACK-пропуски
  (7/139) остаются открытыми.
- Далее: продуктовый PIO-vs-DMA trade-off, H2 (сверка AP-3A) или hybrid
  media(HB)/exec(motion).

## R11: 3A MCU↔AP сравнение (2026-12-09)

- Метод: mailbox ENTER (`0xff5c0008=0x12345610`) при **живом AP** (без
  suspend/WFI), MCU poll-first + snapshot в DDR-ring `state=9`
  (`POLL_POST`); AP параллельно читает `RAWAE_LITE_RO_MEAN`,
  `RAWAWB_SUM_RGAIN_NOR_0`, BAY3D.
- Результат (`output/bench/isp3a/20261209-161913-3a`):
  **AE_MEAN AP = MCU = `0x66D9B66C`** (ratio 1.0, бит-в-бит);
  `AWB_SUM` 0/0; BAY3D `lodif` ratio 0.887, `hidif` 0.974 (разные
  моменты сэмпла); `RIS` у MCU 7287 vs AP 0 — счётчик имеет другой
  смысл, для 3A не используется.
- **H2 подтверждён**: read-only MCU видит те же AE/AWB/BAY3D, что AP
  rkaiq. Калибровка абсолютных величин не проверялась (только
  согласованность).
- Артефакт: `output/bench/isp3a/20261209-161913-3a`.

## R12: research-запись и wake→SD (2026-12-10)

- **Регресс research-divinus: 0-байтная запись + зависший HTTP.** Причина —
  `fmt/mp4.c` добавил `pthread_mutex_lock(&mp4_mtx)` в `mp4_set_*`/
  `mp4_get_*`, тогда как `record.c` (`record_emit_fragment_locked`) и
  `server.c` уже держат этот мьютекс и вызывают те же функции повторно.
  Обычный мьютекс давал self-deadlock на первом фрагменте: файл открыт,
  `recordSize=0`, `/api/record` и `/api/status` зависают. Фикс — рекурсивный
  `mp4_mtx` (`PTHREAD_RECURSIVE_MUTEX_INITIALIZER_NP`); защита от live-resize
  сохранена.
- **A/B записи на свежей FAT:** AOV-divinus — 4 119 922 Б за 8 с;
  research-divinus после фикса — 3 813 060 Б за 8 с, сегмент финализируется,
  API остаётся живым.
- **IDR на старте записи:** `record_start()`/`record_start_event()` просят
  IDR у выбранного канала, чтобы не ждать GOP 50 (до 1.67 с) до появления
  VPS/SPS/PPS. При уже работающем media API start→первый байт — **0.23 с**.
- **Wake→SD, force PMU wake** (`bench/isp3a_sd_wake.py`, idle 12 с,
  `wake_interval_s=2`, `fast_resume=exec`, `sd_off=false`):
  - `aov_mode=proxy`, `aov_keep_isp=true`: 2.92 / 2.45 / 2.37 / 2.31 / 2.28 с,
    median **2.37 с**;
  - `aov_mode=off`: 1.24 с (один прогон).
  Первый ненулевой файл после resume; пред-сонный сегмент исключается
  списком имён. Доминирует не GOP/IDR, а exec+media init; запись стартует
  практически сразу после `sdk_start` (0.23 с).
- **SD:** в ходе A/B FAT снова стала read-only (`fat_get_cluster`,
  `Invalid FSINFO`), `fsck.vfat`/`mkfs.vfat` зависали на MM C timeout;
  power-cycle снял клин, форматирование прошло после временного отключения
  `60-oko-sdcard.rules` (udev успевал смонтировать раздел во время записи).
  После форматирования 14.8 ГиБ, RW_OK и запись 3.8–5.4 МБ проверены.
- **Реальный MCU-motion (2026-12-10):** камера уснула, MCU разбудил AP по
  движению, после resume появились сегменты 7.4 МБ и 3.3 МБ. Точный
  `wake→SD` не снят: watcher не поймал короткий suspend (0.3–0.4 с), а
  SD-контроллер один раз заклинил (`DTO timeout`, `pre recovery failed`) и
  потребовал power-cycle + повторного форматирования. Это остаток KI-081,
  не логика divinus.
- **Ограничение:** продуктовый `motion→SD` с точной меткой MCU wake ещё не
  измерен; force baseline 2.37 с остаётся нижней/репрезентативной оценкой
  AP-пути.
- Артефакты: `output/bench/isp3a/20261210-121910-sdwake`,
  `...-122024-sdwake`, `...-122058-sdwake`, `...-122134-sdwake`;
  real-motion попытки — `...-190047-sdwake`, `...-190811-sdwake`.

## R13: порядок инициализации SDMMC и таймауты карты (2026-12-12)

- **Симптом:** после record+suspend/resume карта `SC16G` периодически уходила в
  `mmc1: Timeout sending command`, `DTO timeout when already completed`,
  `mmc1: tried to HW reset card, got error -110`, `pre recovery failed`;
  FAT становилась read-only/теряла записи. Raw-запись вне resume работала,
  то есть это не была только файловая система.
- **Причина в DTS платы:** `rv1106g-luckfox-pico-pro-max*.dts` переопределял
  `&sdmmc` с `pinctrl-names = "default"` (без idle state) и с опечаткой
  `max-freqency`. В `dw_mci_set_ios()` (локальный 5.10) пауза
  `power-off-delay-ms` выполняется только внутри успешного
  `pinctrl_select_state(idle_state)`. Без idle state карта включалась без
  200-мс паузы питания, и повторная инициализация после resume иногда
  попадала в таймаут контроллера. Это расходится с вендорским
  `rv1106-ipc.dtsi` и `rv1106g-38x38-ipc-v10-spi-nand.dts`, где есть
  `normal,idle`, idle-пины и `max-frequency=50M`.
- **Фикс:** в `rv1106g-luckfox-pico-pro-max.dts`,
  `...-sc230ai.dts` и `...-sc230ai-fastboot.dts`:
  `max-freqency` → `max-frequency = <50000000>`, добавлены `no-sdio`,
  `pinctrl-names = "normal", "idle"`,
  `pinctrl-1 = <&sdmmc0_idle_pins &sdmmc0_det>` и
  `power-off-delay-ms = <200>`. Драйвер не менялся.
- **Проверка:** `./build.sh kernel`, прошит только `boot`; DTB содержит
  `max-frequency=0x02faf080`, `power-off-delay-ms=0xc8`,
  `pinctrl-names="normal\0idle"`. 20 циклов
  `bench/isp3a_sd_wake.py --aov proxy --keep-isp --idle 12 --wake 2`:
  `mmc1 Timeout`/`DTO timeout`/`pre recovery`/`FAT-fs`/`I/O error` — 0;
  raw 512 МБ write+read — `dd_rc=0`, md5 совпал; cold boot — automount
  `/mnt/sdcard` работает. `wake→SD` остаётся ~2.2–3.1 с.
- **Остаток:** это 20 циклов, не часовой soak; карта `SC16G` ранее уже имела
  повреждения FAT, поэтому при повторе нужна проверка другой карты и
  длительного цикла. `sd_off=true` остаётся вендорским fallback.

## R14: xHCI/USB wake, async bind и замер сервисов (2026-12-12)

- **Аборт suspend 0.37 с:** в dmesg `xhci-hcd ... xHC error in resume,
  USBSTS 0x401, Reinit`, `Resume cause unknown`. Причина — USB-хост не
  отвязан перед `mem`; PMU/MCU здесь ни при чём. `usb_on_motion=true` в
  `[sleep]` отвязывает `xhci-hcd.0.auto`, после чего proxy-сон держится.
- **Задержка сервисов ~20 с:** на resume `usb_host_set(1)` синхронно ждал
  xHCI и `oko-wifi apply` (и `usb_wait_for`). Переведено на
  `usb_bind_async()`; API/JPEG/RTSP больше не ждут USB.
- **Замер proxy + PMU 45 с** (`bench/isp3a_motion_budget.py --aov proxy
  --usb-on-motion --idle 20 --wake 45 --hz 10`):
  - сон p50 **34.0–34.8 мА** (170 мВт);
  - awake p50 **204–213 мА**;
  - запись p50 **201–228 мА**;
  - после resume: API **0.29–0.39 с**, JPEG **0.61–0.74 с**,
    RTSP **0.85–0.99 с**, первый SD **2.40–2.42 с**.
  Артефакты: `output/bench/isp3a/20261212-124734-motion`,
  `...-124956-motion`.
- **Real MCU motion пока не подтверждён в этом цикле:** proxy ring не
  содержит `state=4`/`motion=1`; alwayson с USB unbind выходит через ~7 с
  (ring `state=5`) и даёт JPEG/RTSP ~21 с. Нужен отдельный фикс MCU
  proxy/alwayson meta; цифры выше — AP-путь по PMU, не detection.
- **Вывод:** xHCI/USB — обязательный элемент wake-пути; без `usb_on_motion`
  любой «сон» на этой плате абортится, а синхронный bind добавляет ~20 с.


## R15: alwayson handshake, RTC IRQ и no-motion матрица (2026-12-31)

- **Причины «alwayson выходит через ~7 с» / `state=5`:** H2-ядро проверяло в
  DDR-кольце только последнюю запись `state=2`; пачка ENTER/PRE/POST/POLL
  обгоняла чтение, `-ao-stale-` возвращал `EAGAIN`, а WFI фактически не
  работал. `ioremap(0x01660000)` возвращал `NULL`, потому что область лежала
  в linear map. RTC alarm использовал hwirq 98 вместо 130 (`GIC_SPI 98 + 32`)
  и без level-конфигурации.
- **Исправления (коммит `87fbcdcba`):**
  - снимок head кольца до ENTER и скан всех новых записей (а не последней),
    resync при переинициализации кольца и ограничение скана 1024 записями;
  - постоянный маппинг кольца, `no-map` для `oko_isp3a_log` (`log@1660000`)
    в AOV DTS;
  - RTC alarm hwirq 130 + `gic_irq_set_level()`.
- **Проверено без движения в кадре (remote, 2026-12-31):**
  - `mode=5` (искусственный AP_RESUME через 10 с): 10/10 циклов, сон
    10.04–10.05 с, ring `state=2` + ~199 poll + `state=4 motion=1`,
    `aov_state=alwayson_motion`, `xHC error=0`;
  - `mode=1` (после power-cycle): 5/5, сон 0.02–0.04 с, `state=4 motion=1`;
  - RTC-only (meta=0, `wakealarm=+20`): 3/3, сон 18.2–19.1 с,
    `aov_state=alwayson_heartbeat`, ring `state=2` + ~199 poll + `state=5`,
    `state=4`/`motion` = 0;
  - divinus-driven alwayson: квартет 10/10 циклов
    (`output/bench/isp3a/20261231-235030-alwayson-b1-10a`), один цикл
    heartbeat 12 с/`wake_check=30`: сон 11.73 с, API 0.348 с, JPEG 0.423 с,
    RTSP 0.424 с, первый SD-сегмент 2.25 с от resume, 534 poll, `xHC=0`;
  - proxy no-motion: сон 60.10 с, ring только `state=1` (read-only MCU не
    получает `ALWAYSON_ENTER` в proxy), API/JPEG/RTSP 0.40/0.80/1.12 с;
  - статичная 3A: `ae_mean` отношение 1.000, BAY3D lo 1.014 / hi 0.999
    (`20270101-112352-3a`).
- **Ограничения/дефекты:** на всегда-включённом пути после серии циклов
  SDMMC runtime resume падает (`DTO timeout` → `mmc1 error -110` →
  `pre recovery failed`/I/O error) — см. KI-090; `sd_off=true` 3/3 цикла без
  DTO, main PMU-путь 20/20 чист. Real MCU motion от сцены и multi-scene
  3A остаются заблокированными внешними условиями (нет жеста, нет
  управляемого света/ИК: `/api/night` отдаёт `irled_pin=999`,
  `ircut_pin=999`); см. KI-091. Remote-процедура на будущий жест —
  `bench/isp3a_man_motion_cycle.py`.
