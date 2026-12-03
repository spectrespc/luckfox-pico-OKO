# Живая перенастройка VENC: bitrate/GOP/RC/FPS/разрешение без пересоздания канала

## Вопрос

Можно ли на RV1106 менять параметры кодирования (bitrate, GOP, режим rate
control, целевой FPS и разрешение) на работающем VENC-канале так, чтобы RTSP-
сессия и `/live/0` не прерывались, а OSD/рамки оставались привязанными? Что из
вендорского `rkipc` переносимо в `divinus`, а что требует полного рестарта?

## Что это

`divinus` строит канал как `VI → VPSS (chn) → VENC`. Атрибуты канала хранятся
в `VENC_CHN_ATTR_S`: `stVencAttr` (кодек, Pic/Vir размеры, `u32BufSize`,
профиль), `stRcAttr` (режим RC, GOP, bitrate, src/dst FPS) и `stGopAttr`
(NormalP/SmartP). `RK_MPI_VENC_GetChnAttr`/`SetChnAttr` — пара чтения и записи
этого блока; `RK_MPI_VENC_SetChnParam`/`SetRcParam` меняют подмножество
параметров канала (FPS-контроль, QP-окно) без замены атрибутов.

Вендорский продукт `project/app/rkipc` (read-only справочник) — единственный
in-tree пример того, какие поля он меняет на живом канале, а какие применяет
только через рестарт. `divinus` уже использует `SetChnParam` для FPS и
`SetRcParam` для QP; новый объём — перенести live-часть `rkipc` и добавить
явный IDR (вендор его не запрашивает).

## Выводы для OKO

**Переносимо (live, без пересоздания канала):**

- **GOP, bitrate, RC mode** — `GetChnAttr` → правка только `stRcAttr` →
  `SetChnAttr`. Вендор делает это в `rk_video_set_gop` (2162-2190),
  `rk_video_set_max_rate` (2200-2238) и `rk_video_set_RC_mode` (2248-2299).
  Для VBR вендор раскладывает один «max_rate» на
  `min = value/3`, `base = value/3*2`, `max = value`.
- **Целевой (dst) FPS** — `rk_video_set_frame_rate` (2524-2629) меняет
  `stRcAttr` и `RK_MPI_VI_SetChnAttr`; при дробном FPS вендор оставляет VI
  на сенсорной частоте и управляет только VENC. В `divinus` VI/VPSS общие для
  каналов, поэтому live-путь ограничивается `stRcAttr`; уже существующий
  `rk_aiisp_update` (rk_hal.c:2028-2052) подтверждает, что
  `SetChnParam(frateOn/srcFps/dstFps)` работает на живом канале.
- **Разрешение** — `rk_video_set_resolution` (2457-2508):
  `UnBind(VI→VENC)` → `GetChnAttr` → `PicWidth/PicHeight/VirWidth/VirHeight`
  → `SetChnAttr` → `VI_SetChnAttr` → перерисовка OSD →
  `rk_osd_privacy_mask_restart()` → `rk_roi_set_all()` → `Bind`.
  JPEG-канал ресайзится тем же `Get/SetChnAttr` без unbind (3171-3191).
  Для `divinus` unbind/bind делается на паре `VPSS chn → VENC`, а размер
  задаётся в `VPSS_CHN_ATTR`; VENC получает только Pic/Vir.
- **Регион при смене размера** — `rkipc_osd_draw_nn_change` (2102-2151):
  `RGN_DetachFromChn` → `RGN_GetAttr` → правка `stOverlay.stSize` →
  `RGN_SetAttr` → `RGN_AttachToChn`, без Destroy/Create. Важное условие:
  регион создан заранее на **максимальный** размер (`rkipc_osd_draw_nn_init`,
  2006-2046, `video.0:max_width/max_height`), а `SetAttr` только уменьшает
  размер до фактического. Наш путь create-once тоже должен резервировать
  канву под group-максимум, иначе live-увеличение размера не гарантировано.

**Наш дифференцированный подход:**

- После live-смены GOP/bitrate/разрешения `divinus` дополнительно запрашивает
  IDR: у вендора в этих функциях IDR нет, но новый SPS/PPS и новая GOP-фаза
  должны дойти до клиента сразу, а не через один старый интервал GOP.
- `divinus` не пересоздаёт регион на каждый кадр и держит два 2BPP-региона
  (YOLO + IVS), чего вендор не делает; поэтому live-resize региона остаётся
  opt-in и проверяется soak-тестом (история KI-063 — destroy/recreate под
  живым энкодером).
- API обязан возвращать фактический результат (`applied: live|rebuild|
  restart`) и откатываться на прежний путь при ошибке любого шага, иначе
  клиент получит «наполовину применённое» состояние.

**Не переносимо (только полный рестарт):**

- codec (`rk_video_set_output_data_type`, 2309-2316),
  H.264 profile (2437-2444), gop_mode/SmartP (2404-2411),
  src FPS (`rk_video_set_frame_rate_in`, 2656-2671) — все вызывают
  `rk_video_restart()` (3424-3439: storage deinit → video deinit →
  ISP deinit/init → video init → storage init).
- В `divinus` к этому списку добавляется порядок каналов: sub-канал нельзя
  создавать/удалять после JPEG без рестарта (RGN attach ломается на RV1106),
  поэтому создание/удаление sub по-прежнему идёт через graceful SIGHUP.

**Ограничения из вендорской документации:**

- `Rockchip_Trouble_Shooting_Linux_VENC_EN.pdf` §6.4: выходной буфер
  (`u32BufSize`) нужно задавать по максимальному разрешению, чтобы
  динамическое переключение на больший размер не ломалось; «adaptive
  resolution» включается через `SetChnParam`, но по умолчанию энкодер кодирует
  фактический вход.
- Там же §6.7: динамические параметры рекомендуется ставить после создания
  канала и до старта кодирования, чтобы не дёргать их часто на ходу. Для нас
  это ограничение UX: live-смена допустима, но не в цикле «каждый кадр».
- GOP рекомендуется кратен выходному FPS (§8).

## Проверенные факты

- `project/app/rkipc/rkipc/src/rv1106_ipc/video/video.c:2162-2190` —
  `rk_video_set_gop`: `GetChnAttr` → `u32Gop` в CBR/VBR H.264/H.265 →
  `SetChnAttr`; рестарта нет.
- `.../video.c:2200-2238` — `rk_video_set_max_rate`: CBR → `u32BitRate`;
  VBR → min/base/max (`/3`, `/3*2`, value); рестарта нет.
- `.../video.c:2248-2299` — `rk_video_set_RC_mode`: меняет `enRcMode` и поля
  соответствующего CBR/VBR union, затем `rk_video_reset_frame_rate()`;
  рестарта нет.
- `.../video.c:2524-2629` — `rk_video_set_frame_rate`: `VI_SetChnAttr` +
  `SetChnAttr`; для `den != 1` VI остаётся на сенсорной частоте.
- `.../video.c:2457-2508` — `rk_video_set_resolution`: unbind, Pic/Vir в
  `SetChnAttr`, `VI_SetChnAttr`, `rkipc_osd_draw_nn_change`,
  `rk_osd_privacy_mask_restart`, `rk_roi_set_all`, bind.
- `.../video.c:2102-2151` — `rkipc_osd_draw_nn_change`: detach → GetAttr →
  `stSize` → SetAttr → attach; Destroy/Create отсутствуют.
- `.../video.c:2006-2046` — `rkipc_osd_draw_nn_init`: регион создаётся на
  `max_width/max_height`, затем `SetAttr` уменьшает его до фактического.
- `.../video.c:2309-2316`, `2404-2411`, `2437-2444`, `2656-2671` —
  codec/profile/gop_mode/src FPS вызывают `rk_video_restart`.
- `.../video.c:3424-3439` — `rk_video_restart`: полный цикл
  storage/video/ISP deinit-init.
- `.../video.c:3171-3191` — JPEG-разрешение меняется `Get/SetChnAttr` без
  unbind и без рестарта.
- `project/app/divinus/source/src/hal/plus/rk_hal.c:1185-1257` — текущая
  карта `hal_vidconfig` (codec × mode) в `rk_venc_chn.rate`; её же нужно
  использовать для live-применения, чтобы не расходиться с созданием канала.
- `project/app/divinus/source/src/hal/plus/rk_hal.c:2028-2052` —
  `rk_aiisp_update`: живая смена FPS через `Get/SetChannelParam`.
- `project/app/divinus/source/src/hal/plus/rk_hal.c:697-715` — текущая ветка
  «размер региона изменился → detach всех каналов → DestroyRegion →
  CreateRegion»; кандидат на замену live-resize при `venc.resolution_mode=live`.
- `project/app/divinus/source/src/media.c:1222-1252` —
  `media_apply_venc_extras` — образец нового `media_apply_venc_rc`.
- `media/rockit/rockit/mpi/sdk/include/rk_comm_venc.h:358-393` — состав
  `VENC_ATTR_S` (`u32MaxPicWidth/Height`, `u32PicWidth/Height`,
  `u32VirWidth/Height`, `u32BufSize`) и `VENC_CHN_ATTR_S`.
- `media/rockit/rockit/mpi/sdk/include/rk_mpi_venc.h:28-29` —
  `RK_MPI_VENC_SetChnAttr`/`GetChnAttr` объявлены для running-канала.
- `Rockchip_Trouble_Shooting_Linux_VENC_EN.pdf` §6.4, §6.7, §8 —
  буфер под максимальное разрешение, рекомендация не дёргать динамические
  параметры часто, GOP кратен FPS.
- `Rockchip_Developer_Guide_Linux_Rockit_Runtime_EN.pdf` §8 (стр. 17-22) —
  поля `dumpsys venc` (`Gop`, `RcMode`, `Br`, `ViFr`, `TrgFr`, `MinQp`…),
  пригодные для стендовой проверки применённых значений; §9 (стр. 22-23) —
  `cat /dev/mpi/vrgn` показывает `width/height/format/refcnt` региона.

## Ссылки

- `project/app/rkipc/rkipc/src/rv1106_ipc/video/video.c` — вендорский
  live-reconfig (read-only, не редактируется).
- `media/rockit/rockit/mpi/sdk/include/rk_mpi_venc.h`,
  `rk_comm_venc.h` — публичный API и структуры VENC.
- `media/rockit/rockit/mpi/sdk/include/rk_mpi_rgn.h`,
  `rk_comm_rgn.h` — регионы, `RGN_ATTR_S`.
- `research/rgn-mpp-lifecycle/README.md` — жизненный цикл регионов;
  выводы этой темы уточняют его (live-resize через SetAttr).
- `research/rv1106-aov/snapshot/rockchip-docs-aiglass/media/` — PDF Rockit
  Runtime и VENC troubleshooting, откуда взяты §6.4/§6.7/§8/§9.
- `KNOWN_ISSUES.md` KI-063 — история SIGSEGV на destroy/recreate региона.

## Провенанс снимков

Снимки в `snapshot/` для этой темы **не снимаются**: все источники — файлы
вендорского SDK и PDF, уже лежащие в дереве, read-only. Копия дублировала бы
вендорский код и несколько мегабайт PDF без пользы. Ниже — фиксация версий.

| Upstream-путь (в дереве) | Лицензия | sha256 | Размер | Дата снятия | Pin |
|---|---|---|---|---|---|
| `project/app/rkipc/rkipc/src/rv1106_ipc/video/video.c` | vendor SDK, проприетарная | `eba534e462d01a5307b61bfeb70299fa5f9173eb0ac5bc40fed1ef99e4a43968` | 119 КиБ | 2026-12-03 | репозиторий OKO, `d74498057` |
| `media/rockit/rockit/mpi/sdk/include/rk_mpi_venc.h` | vendor SDK, проприетарная | `7f7c1e3ee3806294d1b375e7e0751d53f538538e8ccd41a7ee1a609c738c9ddd` | 8,5 КиБ | 2026-12-03 | репозиторий OKO, `d74498057` |
| `media/rockit/rockit/mpi/sdk/include/rk_comm_venc.h` | vendor SDK, проприетарная | `ccf46c45c23e139580f3bfcfc7ec09ee2b89d5d9f30e49137bdf87a056b0955e` | 45 КиБ | 2026-12-03 | репозиторий OKO, `d74498057` |
| `media/rockit/rockit/mpi/sdk/include/rk_mpi_rgn.h` | vendor SDK, проприетарная | `4e1e01df6604c1498d664ec4655ddf0bb48e609f74c42eb78ffb04e8fe5ad5ab` | 5 КиБ | 2026-12-03 | репозиторий OKO, `d74498057` |
| `research/rv1106-aov/snapshot/rockchip-docs-aiglass/media/Rockchip_Developer_Guide_Linux_Rockit_Runtime_EN.pdf` | Rockchip, публичный документ | — (в теме `rv1106-aov`) | 197 КиБ | 2026-11-26 | RK-KF-YF-939, V2.13.0, 2024-10-16 |
| `research/rv1106-aov/snapshot/rockchip-docs-aiglass/media/Rockchip_Trouble_Shooting_Linux_VENC_EN.pdf` | Rockchip, публичный документ | — (в теме `rv1106-aov`) | 246 КиБ | 2026-11-26 | вендорский PDF, 16 с., без номера ревизии в шапке |

## Как обновить снимок

Снимков нет. При обновлении вендорского SDK перепроверить:

```sh
sha256sum project/app/rkipc/rkipc/src/rv1106_ipc/video/video.c \
  media/rockit/rockit/mpi/sdk/include/rk_mpi_venc.h \
  media/rockit/rockit/mpi/sdk/include/rk_comm_venc.h \
  media/rockit/rockit/mpi/sdk/include/rk_mpi_rgn.h
grep -n "rk_video_set_gop\|rk_video_set_max_rate\|rk_video_set_RC_mode\|rk_video_set_resolution\|rk_video_set_frame_rate\|rkipc_osd_draw_nn_change\|rk_video_restart" \
  project/app/rkipc/rkipc/src/rv1106_ipc/video/video.c
```

и обновить таблицу выше. Выводы пересмотреть, если вендор начнёт менять
codec/profile/gop_mode без рестарта, если появится live-resize региона без
create на максимальный размер или если изменится состав
`VENC_CHN_ATTR_S`.