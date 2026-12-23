# Paragon PR7-VE: notes for Claude

**Paragon PR7-VE** is the owner's personal video editor: Python (**PySide6** + **MLT 7** through ctypes) that **works the
way DaVinci Resolve works** (EDIT, COLOR, AUDIO and DELIVER pages), in the Paragon family look
(PR7-Z ... PR7-BK, PR7-TM `ARYEZ/Paragon-PR7-TM`). Windows 10/11 x64 is the target; it runs on Linux for tests. The owner
writes Python; explain the why.

## How it's built

- **No video code of our own** (PR7-Z's rule): decoding, compositing, dissolves, filters and encoding are MLT + FFmpeg,
  unmodified. Windows: MSYS2 UCRT64's `mingw-w64-ucrt-x86_64-mlt` / `-ffmpeg`, copied by `tools/stage_engine.sh` into
  `engine/` (bin, lib/mlt-7 modules, share/mlt-7, every DLL they need found with ntldd; `PACKAGES.txt` + `licenses/`);
  the spec bundles it as `_internal/engine`. Linux tests: Ubuntu's libmlt7 7.22. `mlt.engine_dir`: PR7VE_MLT, frozen
  `sys._MEIPASS/engine`, else the system's.
- `pr7ve/mlt.py` (no Qt): the C API through ctypes (`Engine` = repository + profile, `Producer`, `Playlist`, filters,
  transitions, tractor); `Producer.render(path, progress, stop, **props)` (avformat consumer; None-valued props skipped;
  False when stopped), `set_range` / `playtime`. MLT is used from **one thread at a time** per Engine.
- `pr7ve/project.py` (no Qt, no MLT): `Project` (media, tracks, clips in frames; overwrite edits, trims, split,
  ripple delete, linked video + sound, dissolves needing handles), `to_dict` is both the Undo snapshot and the .pr7ve file.
- `pr7ve/build.py` (no Qt): a Project -> MLT tractor (black under everything, `affine` per video track, `mix` per audio
  track; each clip wrapped in its own playlist so its filters survive `mlt_playlist_mix`). Transforms are scaled to the
  engine's size, so a render at another size keeps positions.
- `pr7ve/player.py`: playback on a thread (frames dropped, never slowed), sound to a QAudioSink; J / K / L.
- `pr7ve/pool.py` (media pool, thumbnails / peaks on a worker with its own Engine), `timeline_view.py` (painted timeline;
  every change through `edit(fn, label)`; tools on PR7-S's keys: 1 select, 2 range (`range` = (a, b, track ids);
  `project.lift_range` / `delete_range` on Backspace / Delete, Esc clears), 3 blade, 4 glue (`project.glue`: only a
  cut put back); A / B too), `inspector.py`, `widgets.py` (keys, knobs, the mark).
- `pr7ve/deliver.py` (no Qt): render settings (`Settings`, FORMATS / VIDEO / AUDIO / SIZES, PRESETS), `consumer_props`
  (FFmpeg options per encoder, colour tags BT.709 / BT.601 so players read colours right), `problem` (checks before
  queueing), `Job` (a snapshot of the project: later edits don't change a queued render), `Queue` (one job at a time on a
  thread, its own Engine; writes `name.part.ext` then os.replace; stopped / failed jobs delete the part file).
  **NVENC is tested in a separate process** (`hardware_works` -> `PR7-VE.exe --probe-encoder ENC` / `python -m
  pr7ve.deliver ENC`): without an NVIDIA card MLT can crash. `try_encoder` gives each encoder its own preset names.
- `pr7ve/deliver_page.py`: the DELIVER page (presets, settings remembered in the `deliver` setting, queue rows painted,
  render thread news through a queued `_Bridge` signal carrying the state). Open when done: PR7-M via `family.launch`.
- `pr7ve/grade.py` (no Qt): a clip's grade (props in `project.GRADE`) -> **one 33^3 3D LUT**: `run` (offset, temp / tint,
  contrast about pivot, lift / gain, gamma, saturation (Rec.709 luma), Y then R/G/B curves (monotone cubic), the user's
  .cube last), `lut_file` (cached by content hash in PR7VE_LUTS / temp; None when neutral), `read_cube`; build.py adds
  it as `avfilter.lut3d` (tetrahedral); a bad / missing .cube goes to `Timeline.problems` and plays ungraded. Wheels
  (`from_wheel` / `to_wheel`, R at RED_ANGLE), scopes (`waveform`, `histogram`, `vector_xy`), `apply` (the preview).
- `pr7ve/color_page.py`: Wheel / Scrub / Curves / Scopes / ClipStrip widgets and `ColorPage`. A drag changes the props
  (`set_value`), shows `grade.apply` on the ungraded "before" frame (`Timeline(ungraded={id})`) at once, and the window
  rebuilds REBUILD_MS after the last change (`_grade_timer`). Split, copy / paste / = / reset, LUT list (`luts` setting).
- `pr7ve/audio.py` (no Qt): the AUDIO page's sound. Clip level = MLT's `volume` filter, `level` keyframed in dB
  (`clip_level`: a key per frame in fades, one per point; offset by a dissolve's handle). Track EQ = **SoX through MLT's
  `sox` filter**, one effect per filter (`eq_effects`: highpass / bass / equalizer / treble): zero delay, and
  `eq_response` uses the same Audio EQ Cookbook formulas, so the page's curve is the sound (FFmpeg's biquads do nothing
  in MLT 7.22, firequalizer delays the sound). Compressor = `avfilter.acompressor`, MAIN limiter = `avfilter.alimiter`
  (`level` 0; off by default). Loudness = MLT's `loudness_meter` (`read_loudness`); `measure` renders the sound alone
  with its own Engine (NORMALIZE, on a thread). build.py: `mixer(track)` (EQ, compressor, fader, panner, `audiolevel`
  per audio track), `main(tractor)` (fader, limiter, audiolevel, loudness); `Timeline.levels()`; mute = hide, solo via
  `project.audible`. Windows needs the `sox` and `normalize` modules (stage_engine.sh). Tests: a seek starts filters
  from rest, so `steady_db` skips two frames; 8 kHz at 48 kHz peaks at 0.866 (`SAMPLE_PEAK_8K`).
- `pr7ve/audio_page.py`: `AudioTimeline` (a TimelineView with HEAD / `lane_h` overridden; selection is the EDIT
  timeline's via `edit_tl`; volume line, points, fades), `Strip`s, `EQGraph`, `Transfer`, `LoudnessView`, `Meters`
  (fall / hold). Drags: `begin` (one Undo step) then `set_value(s)` / `set_clip` -> rebuild after REBUILD_MS; one-click
  changes go through `live` (rebuild now, playing on). Meters come from the player thread: `player.probe` (the
  window's `_probe` reads levels + the loudness meter) -> `metered`; `player.call(fn)` runs fn in that thread (RESET).
  Removed strips are hidden before deleteLater (it waits for the event loop).
- **Titles**: `pr7ve/titles.py` draws a title with Qt (QtGui only) into a transparent PNG at the engine's size, cached
  by content hash in PR7VE_TITLES / temp (`image_file`; `CACHE_VERSION`); a scroll is drawn once and cut into
  frame-sized pages (`scroll_files`). build.py reads the PNG with FFmpeg (`picture`, as on Windows, whose engine has
  no Qt module); `scroll` = a see-through base plus one lane per page, each slid by its own affine filter (keyframes
  local to the page's first frame); fades = brightness alpha keys; `prune` closes pictures a new build doesn't use.
  **Stills (`build.still`)**: FFmpeg sees a picture as a one-frame video and must only be asked for frame 0 (white
  when another frame is asked first; on MLT 7.42, Windows', a wrong picture for a later frame at a new size even after
  frame 0), so `still` is a playlist repeating a one-frame cut (`Playlist.repeat`); MLT's `hold` producer is no fix
  (an empty picture at any size but the engine's, i.e. in the viewer). Linux's 7.22 passes either way: only Windows
  CI catches this. Project: `TITLE_KINDS` / `title_preset` (positions as fractions; "solid" is a
  generator with no text), `add_title`, title clips are `media == TITLE_MEDIA`. Window: `effects.py` (the Effects
  library; tiles drawn by `titles.render`; TITLE_MIME drags), `title_panel.py` (the inspector's TITLE tab; one typing
  spell = one Undo step), the viewer's dashed box (`Viewer.set_box`, `box_moved`), `tl.edit_title` on double-click.
- **Keyframes**: `pr7ve/keys.py` (no Qt): `props["keys"]` = {param: ((frame in the clip, value, ease), ...)}; eases
  are MLT's sinusoidal ops (`MLT_OP`: "" / a / b / c), so `value_at` is what MLT plays; volume keys are the AUDIO
  page's `points`. `fit` keeps keys in the picture after trims / blade (per-frame keys where an eased stretch is cut),
  `join` for glue. Project: `set_value` (animated -> a key at that frame), `toggle_key`, `remove_key`, `set_key_ease`,
  `move_key`. build.py: zoom / x / y share one affine rect (MLT's own keys when all share frames and eases, else a
  rect per frame), rotation `fix_rotate_x`, opacity brightness `alpha`; **pan keys = one panner per span** (MLT 7.22's
  panner doesn't animate `start`; eased spans in 4-frame pieces). Window: `Knob` ◀ ◆ ▶ (`set_keys`;
  `Inspector.update_values(at)` from `_shown`), `MainWindow.toggle_key` / `jump_key` ([ / ]) / `ease_menu`
  (`_ask("key_menu")`), `Viewer.set_path` (the motion path), `TimelineView.keys_open` (the KEYFRAMES lane under the
  clip's track: `lane_top` / `lane_index` account for it, `lane_h` shrinks to LANE_MIN so every track fits; key drags
  -> `move_key`).
- **Speed**: `pr7ve/speed.py` (no Qt): `props["retime"]` = ((w0, pct, s0), ...), pieces in **retimed frames**, source(w)
  = s0 + (w - w0) * pct / 100 (negative = backwards, 0 = a freeze). A clip's src_in / src_out count retimed frames, so
  trim, blade, glue, dissolve handles and keys work unchanged; `Project.span` = `speed.total`. Edits return how much the
  clip grew; `Project.retime(op)` / `change_speed` do the linked clips alike, `_settle` ripples or limits it (ValueError
  from `speed.check` -> EditError). build.py: 100 % = the source, other speeds MLT's `timewarp` (pitch kept by
  rubberband: `warp_pitch`, the `rubberband` module staged on Windows), a freeze = one frame repeated (silence); never
  ask timewarp for a frame past the source's last (wrong picture): clamp. Window: `TimelineView.retime_ids` (Ctrl+R:
  speed bar, ▾ -> `speed_menu`, point drags -> "move_point"), `MainWindow.speed_menu` (`_ask("speed_menu")`), R =
  `speed_dialog.SpeedDialog` (`_ask("change_speed")`), `Inspector.speed` (`SpeedPanel`, `_speed_info`); Ripple
  Sequence remembered as the `speed_ripple` setting. The inspector sits in a QScrollArea (its sections never squeeze
  the timeline).
- **Transitions**: `pr7ve/transitions.py` (no Qt, no MLT): a transition belongs to the clip coming in: `Clip.dissolve`
  = its length (the name kept for old files), `tr_*` props (`DEFAULTS`: kind, align, ease, angle, feather, color,
  reverse; audio kinds "+3" / "0" / "-3"). `split(align)` -> frames before / after the cut; `Project.transition_span`
  shortens it to the handles there; `set_transition` / `remove_transition`. build.py: head / tail from the spans, then
  `Playlist.mix` with `mix_transition`: wipes = `luma` with a 16-bit PGM map (`map_file`, cached in PR7VE_LUMAS / temp;
  ease baked into the greys, feather = softness), dissolve = luma (eased: an `affine` opacity fade), dip = affine
  filters over a colour background + a dissolve, push / slide = an `affine` rect (push also moves A out), audio = `mix`
  plus per-frame `volume` keys (`gains`). **MLT's affine filter ping-pongs its keyframes after the last key unless
  `transition.repeat_off=1`** (0.5.0's keyframed transforms had it; set on every affine with keys). Window:
  `effects.py` TRANSITIONS tiles (TRANSITION_MIME drags, ★ = the standard: settings `standard_transition` /
  `standard_audio_transition`), `TimelineView.transition_rect` / `transition_hit` / `cut_near` (drops within DROP_PX),
  `tr_selected`, end drags; `transition_panel.py` (the inspector's TRANSITION section); `MainWindow.add_transition`
  (Ctrl+T both, Alt+T video, Shift+T audio: the Timeline menu's mnemonic is "T&imeline" so Alt+T isn't eaten),
  `transition_menu` (`_ask("transition_menu")`, `"transition_duration"`), `tr_clipboard`.
- **Proxies**: `pr7ve/proxies.py` (no Qt): Resolve 18's place, a `Proxy` folder beside the media (`beside`), else the
  `proxy_folder` setting, else PR7VE_PROXIES / LOCALAPPDATA\Paragon\PR7-VE\Proxy with hashed names (`writable` probes for
  real); formats DNxHR LB .mov (default), ProRes 422 Proxy, H.264 all-intra; sizes auto (halve to <= 540 lines) / half
  ... sixteenth, even; sound copied as PCM. `make` writes `<stem>.part<ext>` then os.replace, its own `mlt.Engine`
  (closed after). **FFmpeg's dnxhd refuses frames under 256 x 120 and MLT then segfaults**: `at_least` grows the size.
  `fits` = same frame count (`TOLERANCE`); `link_found` links what's already there (import, open). `Queue` (one at a
  time on a thread, `sync` in tests). `Media.proxy` = the link, **kept out of Undo** (`History._keep_proxies`), marks
  the project changed (`links_changed`). `chosen(project, mode)`: prefer / originals (proxy only while the original is
  offline) / off (setting `proxy_handling`, Playback > Proxy Handling). build.py: `Timeline(proxies=)` reads the proxy
  for picture (and sound when the original is offline); its producers' keys hold "proxy" + the path and `prune` closes
  the ones a build doesn't use (Windows won't delete an open file). DELIVER renders originals unless `use_proxies`.
  Window: `proxy_ui.ProxyManager` (pool menu via `_ask("pool_menu")`, `proxy_file` / `proxy_replace` /
  `proxy_delete` / `proxy_settings`), the pool's badges (`ThumbDelegate._proxy_badge`), the status line, the viewer
  note "PROXY · w × h". Selftest makes a real DNxHR proxy and reads a frame back.
- **Clipboard and edit keys**: `pr7ve/edits.py` (no Qt, no MLT): `Copied` = deep copies with (kind, track position among
  that kind, offset); `paste` overwrites at a frame (new ids, links remapped, a transition kept only with its outgoing
  clip, missing tracks added), `insert=True` first `make_room` (every unlocked track bladed, later clips moved);
  `paste_attributes` by `GROUPS` (video onto video clips, sound onto audio; maintain timing drops keys past the end,
  stretch scales them; a group the copied clip doesn't set is reset). F9 / F10 / F11 / F12 = `insert` / `overwrite` /
  `replace` / `place_on_top` with the pool's first chosen clip; `source_range` = the three-point rule (In = where, In +
  Out = how long, a still STILL_SECONDS). Window: `copy` / `cut` / `paste` / `paste_attributes` / `edit_key`; on the
  COLOR page Ctrl+C / Ctrl+V go to the grade (one QAction per key: two with one shortcut and Qt fires neither;
  tests/test_edits_window.py checks no key is used twice); `paste_dialog.py` (`_ask("paste_attributes")`). The playhead
  can sit at `length` (the end, after the last frame: Player.seek / set_producer, `go_end`) so pasting twice in a row
  doesn't overwrite.
- **Trim Edit mode**: `pr7ve/trims.py` (no Qt, no MLT): `ripple_trim` (every unlocked track after the clip's old end
  moves; stops where a moving clip would hit one that stays), `roll` (`pairs_at_cut`: linked cuts on the same frame),
  `slip`, `slide` (touching neighbours give / take, or the gap); each clamps to every clip's limits and returns the
  frames moved. A chosen edit is a dict (`apply`, `edit_frame`, `still_there`, `nearest` = V, `toggle_side` = U); slip's
  sign is reversed in `apply` (drag right = earlier frames). Window: tool "trim" (T), `TimelineView.trim_hit` (ROLL_PX
  on a cut, ripple beside it, NAME_H bar = slide, below = slip), `trim_sel`, drags paint a preview project
  (`_trim_drag`: a `from_dict(to_dict())` copy, never deepcopy: itertools in the project) and `edit` on release;
  `_trim_marks`. `MainWindow.nudge` (, . Shift ×NUDGE_MANY; clips when no edit), `trim_by` (tries a copy first: no
  Undo step at a limit), `extend_edit` E, `select_nearest_edit` V, `toggle_edit_side` U; Esc (`clear_range`) clears.
- **Markers**: `pr7ve/markers.py` (no Qt): `project.markers` = {frame: {name, note, color, frames}} (`normal` reads an
  old project's plain name string); `COLORS` are the family's eight; `add` / `update` / `move` (refuses an occupied
  frame) / `delete` / `clear` / `near` / `at_or_over`. YouTube: `chapter_list` / `chapters` (an Intro at 0, counted
  from a render's first frame) and `chapter_problems` (>= 3, each >= 10 s); `index_csv` (Edit Index columns, CRLF).
  Window: M = `add_marker` (on one: `edit_marker`, `_ask("marker")` -> dict or "delete"; the colour remembered as
  `marker_color`), flags in `TimelineView` (`marker_hit`, drag -> `markers.move`, `marker_edit` / `marker_menu`
  signals; `_marker_names` lays out names and the ruler skips timecodes under them), `_shown` re-syncs the status
  when the marker under the playhead changes (the viewer's "MARKER · NAME"). `marker_dialog.py`. DELIVER:
  `Settings.chapters` writes `chapters_file(final)` after the render's os.replace.
- **Subtitles**: `pr7ve/subtitles.py` (no Qt, no MLT). A subtitle track is `Track(kind="subtitle")` ("ST1", id "s…",
  `project.add_track("subtitle")`); video / audio code uses `video_tracks()` / `audio_tracks()` and never sees it, so
  any new code that walks `p.tracks` must think about kind "subtitle". Captions are clips of the built-in media
  `SUBTITLE_MEDIA` (kind "subtitle", still), words in `props["text"]`: every edit (move, blade, ripple, trims, copy /
  paste, Undo) works on them unchanged. SubRip: `parse_srt` / `to_srt` / `read_srt` (UTF-8, else cp1252);
  `import_srt` (a new track), `cues` / `export_srt` (a render's range, timed from its start), `problems` (said, never
  refused). Burn-in: `burn_tracks` turns visible subtitle tracks into video tracks of title clips (`title_values`:
  centred, the bottom line `STYLE["position"]` above the foot) laid over everything by `build.Timeline(subtitles=True)`
  (the viewer, DELIVER's "burn"). DELIVER `Settings.subtitles` off / file / burn: "file" writes `subtitle_files` after
  os.replace. Window: lanes on top (`lanes()`), `_caption` painting, double-click -> `edit_caption` (`_ask("caption")`;
  cancelling a just-added one undoes it), File > Import / Export Subtitle, Timeline > Add Subtitle Track / Add Subtitle.
- **Compound clips**: `pr7ve/compound.py` (no Qt, no MLT). Media kind "compound", its inside in
  `project.compounds[mid]` = {"tracks": [track dicts], "markers"}; `pool_items()` = files + compounds. `make` (linked
  clips too; refuses captions, locked tracks, an unchosen clip between), `decompose` (blades the inside at the shown
  range, new ids, inner track n -> outer base+n), `open_inside` / `close`: the project's tracks / markers are swapped
  with the inside and the outer ones wait in `project.stack` (saved, part of Undo), so every edit works inside unchanged;
  `close` writes back, sets the length and `fit`s clips past the new end (here, in compounds, in the stack).
  `check_placeable` (no loops; `place` calls it). build.py plays one as a nested Timeline (`nested=`; a loop plays black
  and is a problem); DELIVER renders `compound.outermost`. Speed is refused on a compound clip. Window: Timeline menu
  (newcompound / opencompound / decompose / closecompound), `tl.open_compound` on double-click, `breadcrumb()` links in
  `tl_name`, `pool.follow` after each rebuild (the list only; a bins row is rebuilt only for other bins).
- **Timelines**: `pr7ve/timelines.py` (no Qt, no MLT). Media kind "timeline" (first id "t1", then `new_id("t")`);
  `project.timeline` = the one in `tracks`, the others wait in `project.compounds` like compound insides (plus "at",
  their playhead), so compound.py plays / opens / decomposes a nested timeline (`compound.NESTED`; `check_placeable`
  counts the open timeline as open). `switch` closes the stack, `_leave` stores (length, `compound.fit`), `_enter`
  pops. `ensure` (from_dict) gives pre-0.14 files Timeline 1. `pool_items()` lists timelines last; `timelines.sync`
  keeps the open one's length in `_rebuild`. Window: File > New Timeline (Ctrl+N) / Duplicate / Rename / Delete
  (`_chosen_timeline`: the pool's, else the open one), `pool_open` (a timeline's double-click opens it), the
  breadcrumb's first name = `compound.path`. Any code that walks `p.media` must think about kind "timeline".
- **Smart bins**: `pr7ve/smartbins.py` (no Qt, no MLT): `project.smart_bins` = [{name, match all / any, rules
  [{field, op, value}]}] (FIELDS: name, extension, type (`kind_of`), usage (`used`: every track in the open timeline,
  compounds and stack), duration in seconds, bin, proxy); `check` (EditError wording), `add` / `change` / `remove`,
  `items` (what the pool shows), `describe` (the tooltip). Pool: `_bin_names()` = bins + smart bins; buttons in
  `bin_keys` (objectName "smartbin", property "bin_name", right-click -> `smart_menu`); `follow` rebuilds the row when
  the names or rules differ. Window: File > New / Edit / Delete Smart Bin (`_ask("smart_bin")` =
  `smartbin_dialog.SmartBinDialog`, `_ask("smart_bin_menu")`).
- **Power bins**: `pr7ve/powerbins.py` (no Qt, no MLT): `Store` = <data>/powerbins.json (PR7VE_DATA; conftest gives
  each test its own folder, `own_data`; screenshots.py a temporary one), read again on every look, written through
  `.part` + os.replace; never in the project or Undo. Items keep the probe info and the rate they were read at
  (`as_media` rescales); pool ids `item_id` = "power:" + a path hash (thumbnails cached by it). Pool: `power` (the power
  bin shown, else None), buttons objectName "powerbin" / property "power_name", `power_menu`; `_keys_wanted` vs
  `_keys_shown` decide a bins-row rebuild; `_analyse_power` asks the analyser for their thumbnails. Window:
  `take_power` (the one way in: an item -> the project's media id, importing it the first time; used by `pool_open`,
  `append_selected`, `edit_key`, the timeline's drop via `tl.take` / `tl.outside`), File > New / Add to / Rename /
  Delete Power Bin, `proxy_ui.pool_menu` sends power items to `power_item_menu` and offers ("power", name) for files.
- **Source viewer**: the one viewer shows the timeline or `source` (dict media / name / length / pos / marks), a
  one-clip Project built on its own (`source_tl`, producers in `source_sources`); `viewing` = "source" | "timeline",
  set **before** the new producer is shown (`_shown` files frames by it). `load_source` (pool double-click on a file,
  power items without importing), `show_viewer` / `toggle_viewer` (Q), `_tl_pos` = the timeline's playhead while the
  source shows; `mark` / `clear_marks` / `go_end` / `jump_edit` act on `_side_marks` / `_side_length`. `edit_key` and
  `append_selected` take the source and its marks (`edits.source_range(..., source=)`), else the pool's choice.
  `_timeline_seek` (a timeline click) and `show_page` (non-EDIT) go back to the timeline; `_load_project` drops it.
  F / X: `edits.clip_under` (a chosen clip under the playhead, else the topmost visible video track, else audio),
  `match_frame` (speed.source_at for retimed clips), `matching_frames` (source -> timeline), `clip_marks`;
  window `match_frame`, `mark_clip`, `go_mark` (Shift+I / O), `clear_mark` (Alt+I / O).
- **Destination controls**: `Track.props["patch"]` "on" (the destination) / "off" (its kind unplugged), else the
  first unlocked track; `edits.destination`, `set_patch` (a click: move here, or unplug on the destination),
  `_destinations` (edit keys, append; locked -> EditError), `place_on_top` leaves an unplugged kind out. Timeline:
  `patch_rect` = the name in the head (`_patch` paints it), `_head_click`; the AUDIO page has its own heads.
- Shift+F11 `edits.fit_to_fill` (four points; clears the timeline range, places the shorter length, then one retime
  piece ((0, pct, src In)) with src_in 0..timeline frames - 1), Shift+F10 `ripple_overwrite` (delete_range on every
  unlocked track, then `insert`); both in the window's `EDIT_KEYS`.
- Source viewer drags: `MainWindow.source_mime(part)` = MEDIA_MIME + SOURCE_MIME (JSON in / out / part) while the
  source shows; `Viewer.drag_data` (picture, part "all") and the `DragKey`s VIDEO / AUDIO (`part_keys`, objectName
  "dragkey", shown by `_part_keys`) start it with `player.start_drag`. Timeline: `_source_of`, `edits.source_span`
  (drop box length and `place(..., source, part)`); video-only onto video tracks, audio-only onto audio.
- Clip states (`edits.py`): `props["disabled"]` (D, `toggle_enabled`: off unless all are off; build.py leaves the
  clip out of its track = a gap, `transition_span` gives 0 into / out of it), `link_clips` (Ctrl+Alt+L: one new link,
  or unlink when they're one link already), `props["clip_color"]` (`set_clip_color`, `CLIP_COLORS` = markers.COLORS'
  names; video: the name bar, sound: the body). Window: `toggle_enabled` / `link_clips` / `clip_color` on
  `_chosen_clips`; timeline `_clip` dims (0.35) and strikes out the name of a switched-off clip.
- Shift+R `MainWindow.freeze_frame`: `edits.clip_under` at `_tl_frame`, then `change_speed(id, 0, False, frame,
  ripple=False)` (no dialog; files only).
- `edits.swap_clips(p, id, ±1)`: the neighbour on the track (a gap stays put), each side's linked clips move by
  its delta, refused on any landing; `gaps` / `delete_gaps` = stretches empty on every unlocked track (sync-safe),
  closed from the end with `delete_range`. Window `swap_clip` (the picture leads), `delete_gaps`.
- `edits.trim_to_playhead(p, frame, side, ripple, ids)`: clips strictly under the playhead, one linked group at a
  time, `trims.ripple_trim` (every unlocked track moves) or `Project.trim` (a gap); `clips_from` (Y / Ctrl+Y / Alt+Y /
  Ctrl+Alt+Y). Redo is Ctrl+Shift+Z only (Ctrl+Y = Select Clips Backward). Window `_tl_frame` = the timeline's
  playhead even while the source shows.
- **Video effects**: `pr7ve/fx.py` (no Qt, no MLT): `props["fx"]` = [{kind, on, params}] run top to bottom; `EFFECTS`
  (kind -> name, params (label, lo, hi, default, step), hint), `of` fills defaults, `add` / `change` (clamped) /
  `remove` / `move` (EditError on audio / subtitles / bad indexes), `filters(clip, scale, head)` -> (MLT service, props),
  sizes scaled to the engine (build.py adds them before the transform). Window: the Effects library's EFFECTS tab
  (`effects.FX_KINDS` = "fx." + kind, FX_MIME drags, `effect` on double-click -> `add_effect` on the chosen video
  clips), `TimelineView.fx_dropped` (video clips on unlocked tracks only, a dashed outline), `fx_panel.FxPanel` in the
  inspector's video section (`_fx_change` = a drag after `_knob_begin`, `_fx_edit` for ON / ▲▼ / ✕, `_fx_color` via
  `_ask("colour")`); `edits.GROUPS["fx"]` for Paste Attributes. Tiles must keep family hues (invert's true negative
  is cyan: drawn as dark / light swapped).
- **Project Settings**: `pr7ve/project_settings.py` (no Qt, no MLT): `RESOLUTIONS`, `RATES`, `has_clips` (any track
  in the open timeline, `compounds`, `stack`), `problem` (even sizes 16..LARGEST, 1..240 fps, rate locked by clips),
  `changed(p, w, h, fps)` -> a new Project from the dict (x / y / their keys, titles' tx / ty / size scaled; with no
  clips a new rate rescales file media frames and markers). Window: `project_settings` (Shift+9, `_ask
  ("project_settings")` = `settings_dialog.ProjectSettingsDialog`) reloads through `_load_project` (Undo starts again,
  `saved_at = -1`); `Viewer.set_aspect` follows the project's shape (frames asked for at that shape).
- **Backups / Live Save**: `pr7ve/backups.py` (no Qt): <data>/Backups/<key_for(path, untitled token)>/<stamp>.pr7ve
  (Project.save = .part + os.replace; a counter for the same second), `listing` newest first (times from the names),
  `prune(keep)`, `due`. Window: `change_count` (+1 per `_rebuild`), `_backup_count` / `_saved_count`, `autosave_tick
  (now)` on a 5 s QTimer (`_autosave`; tests stop it and pass `now`), settings `live_save` / `backups` /
  `backup_minutes` / `backup_keep` (`save_options`), `project_backups` (`_ask("backup", listing)`).
- **Media management**: `pr7ve/media_manage.py` (no Qt, no MLT): `offline`, `find_in` (by name; the candidate sharing
  the most trailing path parts wins), `relink`, `used_ids` (tracks, compounds, stack), `plan` (EditError on offline
  files; " (2)" names), `run` (copy through `.part` + os.replace, a move = os.rename else copy + unlink; `stop`).
  Window: `_repath` (also rewrites the paths in Undo / Redo snapshots, closes the old producers), `relink_media`
  (`_ask("relink_folder")`), `media_management` (`_ask("media_management")` = `media_dialog.MediaDialog`); pool and
  timeline keep `offline` sets for the MEDIA OFFLINE marks.
- **Timeline interchange**: `pr7ve/interchange.py` (no Qt, no MLT): `Item` (kind, lane, start, src_in, frames, name,
  path, dissolve, group = linked) between the formats; `items_of` (the open timeline's file clips; titles, captions,
  compounds, nested timelines and switched-off clips listed as left out), `export_edl` (CMX 3600, one video lane + its
  linked sound = channel B, record from 01:00:00:00, dissolve pairs: `_cut_back` ends the outgoing event where the D
  starts; `* SOURCE FILE` notes), `parse_edl` (record base = the first event's hour; D pairs -> a centred dissolve),
  `export_fcpxml` (1.9: asset + media-rep, V1 = spine with gaps / transitions, other lanes connected to the spine item
  covering them, `srcEnable` video / audio), `parse_fcpxml` (asset src or media-rep, asset-clip, clip + video / audio,
  connected clips / storylines in the parent's own time, asset start subtracted), `_pair` re-links picture + sound of
  the same cut, `build` (a new timeline via `timelines.new`; `media_for(name, path)` else an offline Media). Window:
  `import_timeline` (probes files first, one Undo step) / `export_timeline` (closes compound clips on a copy),
  `_ask("timeline_import" / "timeline_export")`. build.py: a missing file = a black `colour` stand-in (key "offline",
  a problem), so a project with offline media always builds.
- **Composite modes / Cropping**: `project.COMPOSITE` ({"composite": "normal"}), `COMPOSITE_MODES` (cairoblend's
  names -> Resolve's); crop_l / r / t / b in TRANSFORM (project pixels). build.py `crop_filters`: MLT's `shape`
  filter with `nodes.crop_window` drawn at the project's size (`map_file(long=0)`), stretched over the clip at whatever
  size MLT hands it, before the affine (FFmpeg 9.1's drawbox painted video crops black on Windows); `composite(tractor, track, index)`: a track with no blended clip keeps one always-active affine, else
  affine transitions with in / out over the normal stretches and `frei0r.cairoblend` ("1" = mode) per blended clip
  (alpha-aware). frei0r: Linux apt `frei0r-plugins`; Windows MSYS2 `frei0r-plugins`, only cairoblend staged into
  engine/lib/frei0r-1 (and select0r for the qualifier). **Windows' MLT ignores FREI0R_PATH** (only MLT_APPDIR\lib\frei0r-1, MLT_APPDIR = the running
  program's folder): `mlt._frei0r_windows` sets MLT_APPDIR to the engine and calls the frei0r module's mlt_register again. Inspector: Cropping section, `mode` combo -> `composite`
  signal -> `MainWindow.set_composite`; `edits.GROUPS["composite"]`.
- **Adjustment clips**: a title clip of kind "adjustment" (`TITLE_KINDS`, `project.is_adjustment`; GENERATORS tile,
  no TITLE tab: `selected_title` skips it, double-click does nothing). build.py: `_track` leaves it out (a gap);
  `adjustments(tractor, track)` (after that track's `composite`) plants `filters(..., adjust=True)` (fx, transform
  with a black background, grade; no crop / opacity) with `Producer.plant_filter` on track 0 and **sets in / out after
  planting** (MLT's plant resets them to 0 = every frame); the field runs services in planting order, so they see the
  tracks below composited and the tracks above go over them.
- **Multicam**: `pr7ve/multicam.py` (no Qt, no MLT): media kind "multicam" in `compound.NESTED`, its inside in
  `project.compounds[mid]` with "angles" (names): angle n = inner video track n + audio track n (`angle_project`).
  `make(p, media_ids, sync "in" | "sound", name, envelopes)` (`offsets_by_sound` = np.correlate of per-frame peak rises;
  envelopes from the analyser's peaks or `build.envelope`), `switch(p, clip_id, angle, frame, which)` blades and sets
  `props["angle"]` (linked clips too for "both"), `clip_under`, `flatten` (plain clips of the angle's files). build.py:
  `compound_source(mid, angle)` (cache per angle), nested `Timeline(length=)` = the media's frames. Window: MULTICAM key
  -> `show_multicam` (`multicam_view.AngleGrid` beside the viewer; its own small Engine `_mc_engine`, refreshed by
  `_shown`, throttled while playing; `_mc_drop` before files are let go), `new_multicam` (`_ask("multicam")`), `cut_angle`
  (Ctrl+1..9 both, Alt+1..9 picture), `flatten_multicam`; pool menu "multicam".
- **Nodes / power windows**: `pr7ve/nodes.py` (no Qt, no MLT): node 01 = the clip's GRADE props + `props["window"]`,
  more nodes in `props["nodes"]` ({grade, window, on, label}); `chain`, `active`, `simple` (one node, no window = the
  old single lut3d), edits return props (`node_props`, `set_window`, `add_node`, `delete_node`, `toggle_node`,
  `grade_props` / `reset_props` for copy / paste / reset; `edits.GROUPS["grade"]` has "window", "qualifier" and "nodes"). `mask`
  (frame-height units), `map_file` (calibrated PGM for MLT's `shape` threshold path: LO / HI, mix < 100), `preview`
  (numpy, the same blend), `outline`. build.py `grade_filters`: lut3d per active node, windowed ones inside
  mask_start(shape) ... mask_apply(affine). Window: `color_page.NodeStrip`, the WINDOW palette (`shape_keys`,
  `invert_key`, `window_scrubs`), `ColorPage.node` (every control reads / writes `nodes.node_grade` /
  `node_props`), `show_outline` -> `Viewer.set_window` (cleared off COLOR), `Viewer.window_begin` / `window_moved` ->
  `ColorPage.window_begin` / `window_drag` (-1 = the window, n = a polygon point); `_ask("node_menu")`; keys addnode
  Alt+S, togglenode Ctrl+D, prevnode Alt+;, nextnode Alt+'.
- **Qualifier**: a node's `qualifier` ({key RGB, hue / sat / lum half-ranges, soft, invert}; node 01's in
  `props["qualifier"]`); `nodes.select0r_params` / `qualifier_matte` = frei0r select0r's maths (HCI, box, slope; pixels
  /256, key /255, alpha truncated), `node_matte` = window min qualifier. build.py: a qualifier alone is mask_start with
  filter frei0r.select0r; with a window, a second select0r with "9" = 0.5 (min) after the shape. Window: `Viewer.picking`
  / `picked` -> `ColorPage.pick_at` (3 x 3 average of the node's input), `qual_keys` / `qual_scrubs`, `highlighted`
  (Shift+H, matte over grey 128).
- **Dynamic Zoom**: `pr7ve/dynzoom.py` (no Qt, no MLT): `props["dynamic_zoom"]` = {on, ease (keys.EASES), start, end};
  a box = (centre x, centre y, size) in frame fractions. `framed(box, w, h)` = the picture's rect filling the frame
  with the box; `transformed` puts the Transform on top; `box_at` reads the box back from the linearly interpolated
  rect (what MLT interpolates). build.py `rect`: two MLT keys with the ease's op, or per frame when zoom / x / y are
  keyframed; the affine is added whenever it's on. `edits.GROUPS["dynzoom"]`. Window: `dynzoom_panel.DynZoomPanel`
  in the inspector's video section, `_dynzoom_edit` (ON / ease / SWAP), `_dynzoom_change` (a slider drag after
  `_knob_begin`).
- **Auto Color**: `grade.before_wheels` (offset, temp / tint, contrast: the steps `run` takes before lift / gain) and
  `grade.auto_color(g, rgb)` -> {lift, gain}: per channel the AUTO_CLIP % / 100 - AUTO_CLIP % percentiles of the
  node's input after `before_wheels` map to 0 / 1 (lift = -lo k, gain = lift + k, k = 1 / (hi - lo); clamped to the
  wheels' ranges; ValueError when hi - lo < 0.05). Window: `ColorPage.auto_color` (Alt+Shift+C, `node_input`,
  `_clip_edit` = one Undo step).
- Replace Clip / Reveal (0.266.0): `replaceclip.py` (no Qt, no MLT: `needs(p, mid)` -> {frames (the last source frame any use reaches, retimes through speed.source_at, subclips counted), video, audio}, `replace(p, mid, path, info)` (EditError: not a file, the same file, no picture / sound where needed, too short; name follows when it was the file name; proxy cleared, poster -1, subclip paths), `reveal_command` (explorer.exe /select, on Windows) / `reveal`). Window `replace_clip(media_id, path=None)` (`_ask(replace_clip)`, probe, the source viewer dropped when it shows that media; `_posters_follow` re-reads a thumbnail whose path changed), `reveal_media` (`_ask(reveal)`); pool menu replace / reveal. tests/test_replace_clip.py.
- Source timecode / Source Overwrite (0.270.0): `Media.tc` (the file's first frame as a frame count, -1 = none; to_dict), `build.tc_frames(text, rate)` / `source_tc(producer, rate)` (MLT's meta.attr.<n>.stream.timecode.markup, else the container's), probe adds tc; `edits.source_overwrite(p, media_id, playhead, marks, source)` (edits.clip_under, the base media's tc + sub_in; a free video track above and a free audio track; EditError: no tc, retimed, still, nothing under, no overlap). EDIT_KEYS source, Edit menu sourceoverwrite, CUT KEYS source; pool COLUMNS start_tc. tests/test_source_overwrite.py (files tagged with meta.attr.timecode.markup).
- Media pool Clip Color (0.273.0): `Media.color` (edits.CLIP_COLORS, '' = none; to_dict); `edits.set_media_color(p, ids, color | None)` (titles / captions skipped; returns how many changed), `edits.media_color(p, clip)` = the clip's own colour, else its media's (timeline_view's tint, before the track colour). Pool: ThumbDelegate band under the picture, ListDelegate bar at the row's start; pool menu CLIP COLOR -> ('color', name | None) -> `MainWindow.media_color`; smartbins FIELDS color (IS_OPS, 'none'). tests/test_media_color.py.
- Source clip markers (0.274.0): `srcmarkers.py` (no Qt: `Media.markers` = [{frame (file frame), name, note, color, frames}] (to_dict); `of`, `at`, `add` (EditError outside the file / taken), `update`, `delete`, `for_clip(m, src_in, src_out)`). `Project.place` copies `for_clip` into the first clip made (picture first) as props markers (clipmarkers' source frames). Window `add_marker` -> `add_source_marker` while the source shows (project files only; the tape says why), `edit_source_marker`, `jump_marker` uses the file's markers there, the source branch of `_sync` adds MARKER · NAME. tests/test_source_markers.py.
- COLOR clip filter (0.275.0): `clipfilter.py` (no Qt: FILTERS all / track / graded / ungraded / flagged / marked, `keep`, `shown(p, clips, mode, current)` keeps the current clip always). ColorPage `filtered_clips(here)` (the strip in `fill`, `_lightbox_items`), `clip_filter` (setting `color_clip_filter`), `set_clip_filter` (checks the actions, refills); Color > Clip Filter actions clipfilter_<key>. tests/test_clip_filter.py.
- COLOR Up / Down (0.276.0): `MainWindow.jump_edit` hands COLOR (timeline showing) to `ColorPage.step_clip(direction)` (`filtered_clips` order; no clip under the playhead: the next / previous one after / before it; the last stays). tests/test_color_step.py.
- Snap to clip markers (0.285.0): `TimelineView.snap_points` adds `clipmarkers.shown(c)` frames for every clip not in `skip` (a dragged clip's own markers left out). tests/test_snap_markers.py.
- Auto Sync by timecode (0.286.0): `audiosync.pair(p, ids, timecode)` (both need `Media.tc`; the camera needs sound only by waveform), `by_timecode(cam, rec)` = rec.tc - cam.tc, `make(..., envelopes=None, timecode=False)` (keep_camera only when the camera has sound). Window `auto_sync_audio(ids, keep_camera, timecode)`; pool menu audiosync_tc / audiosync_tc_append. A WAV rendered with meta.attr.timecode.markup carries a timecode MLT reads back (an audio-only MOV doesn't). tests/test_audio_sync_tc.py.
- FCP 7 XML (0.287.0): interchange FORMATS .xml -> fcp7 (`parse` sniffs `is_fcp7` (an xmeml root) else FCPXML); `export_fcp7` (xmeml 5: sequence duration / rate, media/video format, a track per lane, clipitem start / end / in / out with out and end exclusive, file written in full once then by id, <link> per linked partner, a dissolve = centred transitionitem before the clip), `parse_fcp7` (the first sequence; start / end -1 next to a transitionitem = its middle; links joined into groups; non-file items in `skipped`). Window import / export filters Final Cut Pro 7 XML (*.xml). tests/test_fcp7.py.
- Timeline from clips (0.289.0): `timelines.from_clips(p, items, name, at)` (items = [(media id, (In, Out))] from `subclips.resolve`; timelines dropped, EditError when none is left; `compound.check_placeable` for nested kinds; `timelines.new` then `place` end to end on v1 / a1 with `edits.source_range`). Window `timeline_from_clips(ids)` (pool order via `pool._shown()`, `_ask(timeline_name)`, one edit); pool menu "newtimeline" (payload newtimeline). tests/test_timeline_from_clips.py.
- Audio options (0.291.0): Settings `sample_rate` (SAMPLE_RATES), `bit_depth` (BIT_DEPTHS -> pcm_s16le / s24le / s32le), `audio_kbps` (AUDIO_KBPS, 0 = DEFAULT_KBPS), `audio_channels` (AUDIO_CHANNELS), all in PRESET_FIELDS; `audio_rate` (Opus = OPUS_RATE), `audio_text` (describe's audio-only line); AUDIO labels are codec names only; `consumer_props` frequency / channels / ab / acodec from them; `problem` checks each (MXF: no 32-bit). DeliverPage combos sample_rate / bit_depth / audio_kbps / audio_channels, greyed where they don't apply. tests/test_deliver_audio_options.py (WAV headers, ffprobe of AAC / Opus).
- Compare timelines (0.292.0): `timelinecompare.py` (no Qt: `tracks_of` (the open timeline through `timelines._outer`, else compounds[mid]), `lanes` (V1 / A1 / ST1 by each kind's order), `differences(p, other, current)` -> [{frame, lane, kind added / removed / changed, name, detail}] (twins = same start / media / src range, settings compared without id / link / start; then the same media overlapping = moved / slipped / length), `summary`, `mark` (one marker per frame, COLORS by kind, occupied frames skipped)). Window `compare_timeline(other=None)` (File comparetimeline; `_chosen_timeline` else `_ask(compare_with)`; `_ask(timeline_compare, (name, diffs))` -> add markers in one edit; the status line set after the edit). tests/test_timeline_compare.py.
- Noise Reduction / Voice Isolation (0.297.0): `denoise.py` (no Qt): STFT N 2048 / HOP 512, `noise_profile` = median of the quietest QUIET_SHARE windows, `clean` = soft spectral gate (OVER, floor = -Reduction dB, 3x5 smoothing) x `band_gain` for isolation, overlap-add in CHUNKs; `read` (engine.media sound at RATE), `write_wav`, `out_path`, `swap` (props["cleaned_from"], everything else kept) / `restore`. MLT's avfilter can't run afftdn / anlmdn (sample format refused) and SoX's noisered aborts the process: don't use them. Window `clean_audio(isolate)` (Timeline noisereduction / voiceisolation, `_ask("clean_audio")`, run_job, `_render_folder`), `restore_sound`, `_sound_clips`. tests/test_denoise.py.
- Phase meter (0.304.0): `phase.py` (no Qt, no MLT: `correlation(pcm, channels)` of interleaved s16 (None for silence under QUIET or non-stereo; 0 when one side is silent), `Needle` (RISE per frame, back to 0 over FALL_S)). player.py adds `meters["phase"]` from the played frame's sound when the probe returned a dict; AudioPage `phase_view` (`PhaseView`, under the loudness view; `metered` feeds it, None clears). tests/test_phase_meter.py (real played sound: same / inverted / different / one-sided).
- Wipe styles (0.306.0): `wipes.py` (no Qt: STYLES, `compose(ref, live, style, pos, invert)` on byte arrays (SLATS, DIFF_GAIN), `line` = the viewer's upright line (horizontal only), STEP). ColorPage `wipe_style` (setting wipe_style) / `wipe_pos` / `wipe_invert`, `compose` uses wipes.compose, `set_wipe_style`, `invert_wipe`, `move_wipe(delta | None)`; window Color > Wipe Style (`wipestyle_<style>`, invertwipe Alt+W, wipeback / wipeon / wipereset), `_sync_wipe`. tests/test_wipe_styles.py.
- EQ analyser (0.307.0): `spectrum.py` (no Qt, no MLT: CENTRES = ISO third octaves 20 Hz .. 20 kHz, `bands(pcm, rate, channels)` (Hann + rfft, band power by Parseval, a sine at full scale = 0 dB; bands narrower than the FFT's steps take the nearest step), `Bars` (FALL_DB a frame)). player.py adds `meters["spectrum"]` beside phase; EQGraph `bars`, `set_spectrum`, `clear_spectrum`, `_analyser` paints under the grid (TOP_DB .. BOTTOM_DB); AudioPage `metered` feeds it. tests/test_spectrum.py.
- Title shadow (0.319.0): TITLE keys `shadow_color` / `shadow_angle` (degrees anticlockwise from right, -45 = the old place) / `shadow_opacity` (66.7 = the old alpha 170); `titles.shadow_colour(v)`, `shadow_offset(v)` (`shadow` x sqrt 2 along the angle, so -45 gives (shadow, shadow)); CACHE_VERSION 7. TitlePanel knobs shadow_angle / shadow_opacity, `shadow_colour` Swatches (pick key shadow_color). tests/test_title_shadow.py.
- Title lines (0.320.0): TITLE keys `underline` / `strikeout` -> `titles.qfont` (QFont.setUnderline / setStrikeOut: QPainterPath.addText includes the lines); CACHE_VERSION 8. TitlePanel `line_keys` (checkable, `_set`). tests/test_title_underline.py.
- No sizing / blanking (0.324.0): `build.Timeline(outputs=)` (False skips `output_sizing` and `blanking`); `Settings.no_sizing` (PRESET_FIELDS) -> `render` passes `outputs=not s.no_sizing`; DeliverPage `no_sizing` checkbox. tests/test_deliver_no_sizing.py.
- Play to (0.327.0): window `play_to_out` (the side's Out after the playhead), `_play_around_span(first, last)` (PRE_ROLL / POST_ROLL, back_to the playhead), `play_around_clip` (edits.clip_under), `play_around_selection` (`_chosen_clips`' span); actions playtoout / playaroundclip / playaroundselection (no keys). tests/test_play_to.py.
- Multi-clip resets (0.329.0): ColorPage `_reset_targets()` (the chosen video clips when more than one, clip level only; else `current()`), used by `reset` (nodes.reset_props) and `reset_keep_nodes`, each one edit. tests/test_reset_chosen.py.
- Takes (0.330.0): `takes.py` (no Qt: props takes [{media, src_in}] + take; `add` (the clip as take 0 the first time; file / subclip media, long enough, picture / sound for the track), `select` (the take left keeps its src_in; linked clips of the same media follow, refused without picture / sound), `step`, `finalize`, `label`; refused on retimed clips). Window `add_take` (pool.selected) / `step_take` / `finalize_takes` on `edits.clip_under(..., tl.selected)`; actions addtake / nexttake / prevtake / finalizetakes. tests/test_takes.py.
- 10-bit (0.331.0): `deliver.TEN_BIT` (encoder -> pix_fmt; hevc_nvenc also profile main10), `TEN_BIT_VIDEO`, `can_ten_bit(s)`, `Settings.ten_bit` (PRESET_FIELDS); `consumer_props` sets it after the encoder's own options. DeliverPage `ten_bit` box. tests/test_deliver_ten_bit.py (ffprobe pix_fmt / profile; the picture against an 8-bit render).
- FLAC / MP3 (0.335.0): FORMATS flac / mp3, AUDIO flac / mp3, `deliver.AUDIO_FORMATS` (format -> its one codec; replaces the page's "wav" checks), `FLAC_DEPTHS` (24-bit = s32 + bits_per_raw_sample 24), DEFAULT_KBPS mp3 320; `consumer_props` libmp3lame / flac. DeliverPage `_set` switches the codec with the format; bit depth enabled for FLAC. tests/test_deliver_audio_formats.py (ffprobe, the tone's strength).
- Folder import (0.339.0): `folderimport.py` (no Qt: `plan(folder)` -> [(path name joined by SEP, files)] via storage.listing, depth first; EditError when unreadable / no media; `bin_name` (bins.LONGEST with the end kept, MASTER avoided, " (n)" when taken), `add(p, groups, info)` (a new bin per group, files that failed to probe left out)). Window `import_folder(folder=None)` (File menu importfolder; `_ask(media_folder_bins)`; one edit Import folder; `pool.show_bin` of the first). tests/test_folder_import.py.
- CST effect (0.342.0): fx kind cst (input 1..3 = `fx.CST_ORDER`, tone 0 / 1) -> `avfilter.lut3d` on `fx.cst_lut` (a 33^3 .cube in `grade.lut_folder`, cst1 in the key) of `cst_table` = grade.color_space with `cst_grade(e)` (the node's cst_in / cst_tone). tests/test_fx_cst.py (S-Log3 black / grey / highlight against grade.color_space).
- Punch-in (0.344.0): `recording.punch(marks)` -> (In, Out) | None, `recording.place(..., out)` keeps the take within Out (EditError when it starts past it). Window `record_punch` (class default True, setting record_punch, action recordpunch) -> `set_record_punch`; `start_recording` seeks to In and stores `_rec["out"]`; `_shown` past Out sets `_rec["ending"]` and calls `stop_recording` through QTimer.singleShot. tests/test_record_punch.py.
- Fade to playhead (0.348.0): `edits.fade_to_playhead(p, frame, side, ids)` (clips strictly under the frame on video / audio tracks, chosen ones or every rippling unlocked track; adjustment clips skipped; the other fade clamped to length - this one; EditError when none). Window `fade_to_playhead(side)`, actions fadeinplayhead / fadeoutplayhead (no keys). tests/test_fade_to_playhead.py (a render: black at the clip's start).
- Spin (0.353.0): transitions.KINDS spin, `SPINS`, `SPIN_START` (B's first scale), `SPIN_TURN`, `spin_turn(reverse)` (MLT degrees at the first frame, 0 at the last); in NO_ANGLE. build.py `mix_transition`: one `affine` transition with rect keyed `_scaled(SPIN_START)` -> full and `fix_rotate_x` keyed with the same ease op (MLT animates both). The panel's REVERSE shows for SPINS; effects.transition_picture draws it. tests/test_transition_spin.py.
- Split (0.354.0): transitions.KINDS split, `SPLITS`, `split_dir(angle)` (the second half's way, x right / y down), `split_reach` (px each half travels to leave the frame), `split_progress(ease, fps, n)` (geq 0..1 from T: **inside a playlist mix FFmpeg's T counts from 0 at the transition's first frame on both clips**; `EASE_EXPR` = keys.eased's formulas), `split_moved` (the same rule in Python). build.py `split_filters(c, first, n, opening)`: an RGB geq with in / out over the transition (A: each half sampled back by +-progress x reach along the direction; B: alpha 0 outside the opening); `mix_transition` = a plain affine (B over A). The panel shows Angle for SPLITS; effects.transition_picture draws it. tests/test_transition_split.py.
- Enable Deinterlacing (0.358.0): clipattrs DEFAULT deinterlace (bool) -> `producer_props` force_progressive 0 (MLT avformat marks the file interlaced); `mlt.Producer._frame` sets every frame's `consumer.progressive` 1 (what a render's consumer asks), so MLT's deinterlacer runs in the viewer and stills too and leaves progressive files alone. `set_attrs(deinterlace=)`; ClipAttributesDialog ENABLE DEINTERLACING (tristate when mixed). FFmpeg's yadif / bwdif fail through MLT 7.22 (Unexpected return format). tests/test_deinterlace.py (a woven two-field file: comb measured).
- Motion Blur (0.357.0): fx kind motion_blur (shutter 1..BLUR_SHUTTER) is no filter: `fx.blur_offsets(clip)` -> source frame offsets (-s // 2 .. s - s // 2; [] = off) and build.py `motion_blurred` = one lane per offset (the file's first / last frame held past its ends: `root.frames`, a subclip's parent) laid with frei0r.cairoblend normal at 1 / (k + 1) for the k-th lane (a running average); EngineMissing -> plain + a problem. Chosen in `_clip`'s `fill` after Motion Trails (Trails wins when both are on). FFmpeg's tmix keeps the frames it saw last, so a seek would mix wrong ones. effects tile motion_blur. tests/test_fx_motion_blur.py (a moving box: each frame = the mean of the plain neighbours, out of order, ends held, a trimmed clip's handle used).
- Project Manager (0.362.0): `projects.py` (no Qt: `listing(folder, recent)` -> Entry (details read through Project.from_dict; `broken`), `name_problem` (Windows' rules), `free_name`, `create` / `rename` / `duplicate` / `delete(path, trash)`; `send_to_trash` = QFile.moveToTrash or **PR7VE_TRASH**). `project_manager.py` ProjectManager dialog (keys NEW PROJECT / OPEN / RENAME / DUPLICATE / DELETE / FOLDER…; setting projects_folder, default Documents/PR7-VE Projects); `MainWindow.project_manager(show=)` (Shift+1); questions project_name, delete_project, projects_folder. tests/test_project_manager.py.
- Pixel Aspect Ratio (0.363.0): `clipattrs.PARS` (key: (name, aspect)), attribute "par", `par(m)`; `producer_props` sets force_aspect_ratio (skipped in build when scaling's `stretch` already holds it; `stretch_for` multiplies by it); `oriented` widens the width. tests/test_clip_attributes.py `squeezed`.
- ADR (0.364.0): `adr.py` (no Qt): `project.adr` cues {id, timeline, start, end (first frame after), character, line, takes [{media, stars}], chosen}; `cues(p)` = the open timeline's; add / edit / delete, `add_take`, `rate`, `best`, `use_take` (p.place on an audio track, no longer than the cue), CSV (`parse_csv` / `import_csv` / `export_csv`, Fairlight's columns, starttc). `adr_panel.py` AdrPanel; `MainWindow.adr_panel(show=)`, `adr_next` = the cue the next take is for (start_recording forces the punch-in then; stop_recording's job calls add_take in the same Undo step); questions adr_csv_open / adr_csv_save. tests/test_adr.py.
- Super Scale (0.365.0): clip attributes "superscale" (`SUPERSCALES`: off / 2x / 3x / 4x -> unsharp kernel 5 / 7 / 9) and "sharpness" (`SHARPNESS` amounts); `clipattrs.superscale(m)` -> avfilter.unsharp props, attached to the video source producer in `Timeline.source` (MLT scales before the producer's filters, so it sharpens the enlarged picture); part of `key`. No trained model.
- Solo Safe (0.366.0): MIX key "solo_safe"; `Project.audible` lets such a track play while others are soloed (never when muted); track menu choice "solo_safe"; `bounce.job` drops it on its copy. tests/test_solo_safe.py.
- Elastic Wave (0.367.0): `elastic.py` (no Qt): our WSOLA `stretch` (GRAIN 1024, HOP 512, SEEK 384; pitch kept, no delay), anchors in props["elastic"] = [[source sample, clip sample]] from the clip's ORIGINAL sound (`original` via denoise's cleaned_from), `add_anchor` (an anchor at the In is moved, not doubled; order and 5 %..20x checked), `render`, `apply` (denoise.restore then swap), `reset`, `clip_at`. Window `elastic_wave` / `reset_elastic_wave` (run_job). **MLT's pitch-kept timewarp (rubberband) plays 0.08-0.14 s late**: don't use it where timing matters. tests/test_elastic_wave.py.
- VCA masters (0.368.0): `vca.py` (no Qt): track props["vca"] in MASTERS "1".."4", `project.vcas` {master: dB} (0 dB not stored); `Timeline` adds a volume filter after the fader / automation (`vca.gain_db`). Track menu choices `vca_<n>` / `vca_none`; `vca_panel.py` VcaPanel (live while dragging, `commit` on release = one Undo step); `MainWindow.vca_masters(show=)`. tests/test_vca.py.
- Detect Transients (0.369.0): `transients.py` (no Qt): `onsets` (10 ms windows, RISE 9 dB over the quietest of the last 50 ms, FLOOR -45 dBFS, GAP 0.1 s), `frames`, `mark` (replaces the clip's orange "Transient" clip markers, keeps others). `MainWindow.detect_transients` (run_job; chosen audio clips else the one under the playhead). tests/test_transients.py.
- Input Color Space (0.370.0): clip attribute "input_space" (`clipattrs.INPUT_SPACES`: rec709 / slog3 / vlog / logc3); `clipattrs.input_lut(m)` = `fx.cst_lut` (grade.color_space, simple tone mapping) attached as avfilter.lut3d to the video source producer in `Timeline.source`, after Super Scale; part of `key`. tests/test_clip_attributes.py `slog_grey`.
- Dialogue Matcher (0.371.0): `matcher.py` (no Qt): `profile` (third-octave band dB + speaking RMS, windows within ACTIVE 30 dB of the loudest), `gains` (tone only, smoothed, +-MAX_DB 12), `match` (sqrt-Hann STFT EQ, then level, never clipping). Window `learn_dialogue` (`dialogue_ref`, this session only) / `match_dialogue` (run_job; denoise.write_wav + swap, so Restore Original Sound works). tests/test_dialogue_matcher.py.
- Clip timecode (0.372.0): `clipattrs.set_attrs(timecode="HH:MM:SS:FF" | "")` sets `Media.tc` (not attrs) through `parse_timecode` (interchange.frames_of); `common` adds "timecode"; the dialog's TIMECODE field returns None unless edited.
- Oscillator (0.373.0): `oscillator.py` (no Qt): `signal(kind, seconds, freq, level)` tone / white / pink (1/sqrt(f) shaped) / beep (BEEP_ON s each second), RMS level in dBFS, stereo; `name`. `MainWindow.oscillator` writes it under proxies.fallback_dir().parent / "Oscillator", add_media + place on the armed (else first unlocked) audio track; `_ask("oscillator")`. tests/test_oscillator.py.
- Effect favorites (0.374.0): `effects.FAVORITES` tab (after TABS' keys), `favorites()` (setting effect_favorites, unknown kinds dropped) / `set_favorite`; `EffectsLibrary.toggle_favorite`, `_tile_menu` (right-click), `EffectsModel.favorites` -> TileDelegate's orange dot. tests/test_effect_favorites.py.
- Bin colours (0.375.0): `project.bin_colors` {bin: markers.COLORS name} (to_dict; from_dict drops gone bins); `bins.color_of` / `set_color` (EditError), rename / remove carry it. Pool button property bin_color + border-bottom; `_keys_wanted` / `_keys_shown` compare it so a change rebuilds the row. `bin_menu`'s BIN COLOR -> ("color", name | None). tests/test_bin_colors.py.
- Channel mapping (0.376.0): attribute "channels" (`clipattrs.CHANNELS` key -> (name, aeval exprs)), `channel_exprs`, `set_channels(p, ids, mapping)` (files / subclips with sound); build.py `Timeline._channels` attaches avfilter.aeval to sound producers in `source` and the timewarp path; part of `key`. Window `clip_attributes` takes sound-only files (shared has_video / has_audio; picture values -> set_attrs on video ids, channels -> set_channels). tests/test_channel_mapping.py.
- CIE scope (0.377.0): `grade.cie_xy` (2.4 gamma undone, XYZ_709, near-black (Y < CIE_DARK) left out), CIE_709 / CIE_2020 / CIE_D65 / CIE_RANGE; `Scopes` mode "cie" (`cie_px` maps x / y to the plot; paintEvent draws the triangles and D65); keys in color_page and scopes_window.MODES. tests/test_cie_scope.py.
- Resize Filter (0.378.0): `project.resize_filter` (to_dict; old files bilinear), `project_settings.RESIZE_FILTERS` / `resize_mlt`; `build.Timeline.__init__` sets `engine.rescale`, which `mlt.Producer._frame` puts on each frame as consumer.rescale and `render` passes as the consumer's rescale. **Each track's affine does the scaling and knows only nearest / bilinear / bicubic** (lanczos / gauss fall back to bilinear): only Sharper = bicubic and Bilinear are offered. ProjectSettingsDialog RESIZE FILTER -> values resize -> `project_settings` (one edit). tests/test_resize_filter.py.
- Remote grades (0.379.0): `remotegrade.py` (no Qt: props remote_grade; `clips_everywhere` = the open timeline's video clips + `_Stored` wrappers of compounds' / stack's clip dicts; `others`, `follow` (copies `nodes.grade_props`), `set_remote(p, ids, on)` (on takes the first other remote clip's grade; EditError for titles / non-files)). `Project.set_props` calls `follow` when a remote clip's GRADE_KEYS change (after shared.propagate). ColorPage `use_remote_grade(on)` (`_reset_targets`); Color menu remotegrade / localgrade. tests/test_remote_grade.py.
- Graphic EQ (0.380.0): audio fx kind graphic_eq (params `fx.geq_key(f)` for GEQ_BANDS, +-GEQ_RANGE dB) -> one SoX `equalizer f 1o gain` per band that isn't 0; effects tile graphic_eq. Tests measure RMS (a seek's click spoils peaks). tests/test_audio_graphic_eq.py.
- Detail Zoom (0.381.0): `TimelineView.detail_zoom()` (DETAIL_SECONDS either side of the playhead; `_before_detail` = the way back, cleared by `zoom` / `fit`); action detailzoom (no key). tests/test_detail_zoom.py.
- Dust Buster (0.382.0): `dustbuster.py` (no Qt: `Media.dust` = [{frame (file frame), box, from, file}], `best_source` (the neighbour whose ring round the box matches), `patch` (a full-size RGBA, see-through but the box, FEATHER), `write` (overlays' cache folder, named by content), `check` (video files only, not turned), `add` / `clear` / `at` / `key`). build.py `Timeline.source` attaches a `watermark` per repair to the file's video producer with in = out = the frame (a watermark's picture is read at position - in = 0: one picture is enough); `dust_for` (subclips use their file's; never on a proxy); part of the producer key. Window `dust_buster(box, auto)` (no box: `_dust_drawing` turns the viewer's annotation drag into the box; auto = dirt.clean on this frame), `clear_dust`; Timeline actions dustbuster / dustauto / dustclear. tests/test_dust_buster.py.
- 5.1 upmix (0.383.0): `deliver.AUDIO_CHANNELS` 6, `SURROUND_EXPRS` (FL FR FC LFE BL BR from the stereo mix), `SURROUND_AUDIO` (aac / pcm / flac; `problem` refuses others); `render` passes `build.Timeline(surround=)` -> `main` attaches avfilter.aeval (channel_layout 5.1) last; it works because the consumer asks six channels. avfilter.pan isn't in MLT's list. tests/test_deliver_surround.py (ffmpeg reads the six channels).
- Sky Replacement (0.384.0): fx kind sky_replace (threshold / softness / horizon %, top / bottom colours, mix) -> `fx.sky_replace` = one geq in RGB mode: weight `sky_weight` (luma ramp over Softness x above-the-horizon ramp x Mix), colour `sky_colour` (top -> bottom down to the horizon); [] at Mix 0. No model: brightness + place. effects tile sky_replace. tests/test_fx_sky_replace.py.
- Remote Versions (0.385.0): `remotegrade.VERSION_KEYS` (versions / version) copied by `_copy` (removed when the source has none); `FOLLOW_KEYS` = GRADE_KEYS + them, which `Project.set_props` checks before `follow`. tests/test_remote_grade.py::test_remote_versions_follow.
- Expander (0.386.0): audio fx kind expander (threshold / ratio / range / release <= EXP_RELEASE_MAX) -> `avfilter.compand` with `expander_points` (the curve of `expander_out`: -90, the Range floor's start, the threshold, 0), attacks 1 ms, volume -90 (each MLT frame starts the envelope afresh: from 0 dB it never fell in time); avfilter.agate took the whole Range at any ratio. tests/test_audio_expander.py (RMS against expander_out, 2.5 dB: peak detection + knee).
- Preferences (0.387.0): `prefs_dialog.PreferencesDialog(parent, now)` (`values()`); window `preferences_now()` (hw_decode, proxy_handling, proxy / record folders, audio_scrub, ripple_markers, record_punch, whisper_model) and `preferences()` (File, Ctrl+,; `_ask(preferences)`; only changed keys, each through its menu's setter: set_audio_scrub, set_ripple_markers, set_record_punch, proxy.set_mode, set_hw_decode). A new user setting with a menu belongs here too. tests/test_preferences.py.
- Title glow (0.388.0): TITLE glow (radius, project px; 0 = off), glow_color, glow_strength; `titles.glow_pass` (the letters in the glow colour, `_blurred`, laid GLOW_PASSES times x strength between shadow and text); CACHE_VERSION 9; TITLE panel GLOW switch (12) / Radius / Strength / Color. tests/test_title_glow.py.
- Audio stream (0.389.0): `build.audio_streams(producer)` (FFmpeg stream numbers of type audio from meta.media.*), probe `streams`, `Media.streams` (default 1: old files); attribute "stream" (1-based), `clipattrs.stream` / `streams_of` (a subclip's file) / `set_stream` (EditError past the count); `Timeline._channels` sets audio_index **before any frame is read** (a problem when the file lacks it). MLT's audio_index=all gives only the first stream's channels: not offered. Dialog AUDIO STREAM (shared streams = the most). tests/test_audio_stream.py.
- HDR delivery (0.390.0): `hdr.py` (no Qt: MODES, `convert` = 2.4 decode, M709_2020, x REFERENCE_NITS 203 -> `pq`, or x HLG_SCALE -> `hlg` (white 0.75; no OOTF), `table` / `lut_file` (33^3 .cube in grade.lut_folder), `tags(mode, encoder)`). Settings.hdr (PRESET_FIELDS), `deliver.hdr_on` (needs can_ten_bit + ten_bit; `problem` says so); `render`'s `built()` attaches avfilter.lut3d to the tractor; consumer_props adds the tags. **MLT 7.22's `colorspace` consumer prop is its own number (601 / 709 only)**: the BT.2020 matrix goes in through libx265's x265-params (VUI), and `colorspace` 2020 too (0.418.0: Windows' 7.42 tagged the file smpte170m from MLT's own matrix otherwise). DeliverPage combo hdr. tests/test_deliver_hdr.py (ffprobe tags; the 10-bit Y plane of a grey against the table).
- Timeline Scroll Mode (0.391.0): `TimelineView.SCROLL_MODES` / `scroll_mode` (class default page) used by `follow` (smooth: first = frame - visible // 2, clamped at 0); window `set_scroll_mode` (EDIT + AUDIO timelines; CUT keeps its own; setting timeline_scroll, View actions scroll_<mode> in a QActionGroup). tests/test_scroll_mode.py.
- Smart render cache (0.392.0): `rendercache.MODES` none / smart / user, `heavy(p, c)` (file / subclip with an fx on, or HEAVY_KEYS nodes / window / qualifier / grade_keys / retime), `marked(p, smart)` / `missing(p, smart)`; window `render_cache` any of MODES (the setting keeps smart too), `_cached_project` / `_cache_next` pass smart. tests/test_render_cache.py::test_smart_mode_caches_heavy_clips_on_its_own.
- Embedded captions (0.393.0): SUBTITLE_MODES embed, `EMBED_CODECS` (mp4 / mov mov_text, mkv srt, webm webvtt; `problem` refuses others), `ffmpeg_program()` (engine bin ffmpeg.exe, staged by tools/stage_engine.sh, else PATH), `embed_captions(project, final, fmt, first, end)` after os.replace: SRTs in a temp folder, `-map 0:v -map 0:a?` (**MLT's MP4 has a data stream FFmpeg won't copy into an MP4**) + -map_metadata 0 (the timecode track comes back), -c copy, title + handler_name per stream (MP4 shows handler_name), `<name>.part<ext>` then os.replace. tests/test_deliver_embed_captions.py.
- Aux sends (0.394.0): `auxsends.py` (no Qt: `project.auxes` [{id auxN, name, level, mute, fx}] (to_dict), track props sends {aux id: dB}; add / change / remove (sends cleared everywhere via busses._all_tracks) / set_send / sends_of / `effect_filters` (fx.audio_filters on a `_Holder`) / add_effect / change_effect / remove_effect / AUX_EFFECTS / effect_kind / `replace` (Aux Format's rows) / `active` (unmuted auxes fed by audible tracks)). build.py: the outermost build appends one more audio track per send (`_track` with `Timeline._sending` = (aux, dB), so `mixer` ends with send volume + aux fx + aux level instead of the meter and bus); the mix transitions cover them. Sources are shared with the dry track and play right. Window `track_send` (track menu Sends: send_<id> / send_new; _ask send_level -> dB | remove, aux_name), `aux_format` (Timeline auxformat; `bus_dialog.BusDialog(aux=True)` adds EFFECT). tests/test_aux_sends.py (RMS: in-phase copies add).
- Auto Pan (0.395.0): audio fx kind autopan (rate Hz / depth %) -> `avfilter.aeval` `fx.autopan_exprs` (the stereo sum, equal-power pan to `autopan_position` = depth x sin(2 pi rate t); channel_layout stereo); left out at depth 0. effects tile autopan. tests/test_audio_autopan.py (left / right RMS per 0.1 s against the rule).
- Countdown (0.396.0): TITLE_KINDS countdown (pattern countdown; effects GENERATORS); `titles.countdown_steps(frames, fps)` -> ((seconds left rounded up, sweep step of COUNT_STEPS), frames) runs; `countdown` draws (COUNT_DARK ground, COUNT_SWEEP pie from 12 clockwise, rings, cross, the number in the title's font, Bold) from `v["countdown"]`; CACHE_VERSION 10. build.py `_clip` branch: a picture per run (head frames show the first). tests/test_countdown.py.
- DCTL (0.397.0): `dctl.py` (no Qt: our tokenizer + parser + numpy evaluator, never exec / eval; `Program(text).run(rgb)`; DEFINE_UI_PARAMS at defaults (combo names = indexes), #define, __CONSTANT__, __DEVICE__ helpers, if / else as per-pixel masks, ?:, casts, make_float3, `MATHS` (_powf ...); refused (DctlError): p_X / p_Y / p_Width / p_Height, loops, _tex2D, arrays, structs, unknown names; `load` caches by size + mtime). `grade.check_lut` / `_user_lut` route .dctl there (DctlError -> CubeError, so a bad one is a build problem); LUT combo / file filter take *.dctl. tests/test_dctl.py.
- Dialogue Processor (0.398.0): audio fx kind dialogue (rumble Hz / deess / expand / compress / makeup) -> `fx.dialogue_parts(e)` = filter + deesser + expander + compressor effect dicts (DIALOGUE_* settings; each left out at 0), built by `audio_filters(_One(clip, part))`. effects tile dialogue. tests/test_audio_dialogue.py.
- Halftone (0.399.0): fx kind halftone (size % of height / angle / color 0|1 / mix) -> `fx.halftone` = one geq in RGB mode (st 1..7: turned cell coords, the cell's middle in pixels, the distance in cells); `halftone_cell` / `halftone_ink` (radius HALF_REACH x sqrt(1 - value)) are the same rule in Python; [] at Mix 0. effects tile halftone. tests/test_fx_halftone.py.
- Source resolution (0.400.0): `Settings.source_size` (PRESET_FIELDS); `deliver.source_size(project, clip)` (file / a subclip's file, even, None for others) sets each `clip_jobs` job's width / height (video renders only); DeliverPage `source_size` box (individual only). tests/test_deliver_source_size.py.
- Input Sizing (0.401.0): `sizing.INPUT` = props input_sizing (Output Sizing's DEFAULTS / RANGES / `normal`; project px, Y up); `input_values` / `input_active` / `set_input(p, ids, **v)` (video tracks; EditError) / `reset_input` / `input_filters(clip, w, h)` (hflip / vflip + fx.transform_fx with edges 0). build.py `filters` attaches them first (before fx and the transform's flips). Window `input_sizing(values=None)` (`_input_targets`: COLOR's `_reset_targets`, else chosen video clips, else edits.clip_under; `_ask(input_sizing)` = the Output Sizing dialog), `reset_input_sizing`; Color actions inputsizing / resetinputsizing. tests/test_input_sizing.py.
- Despill (0.402.0): fx kind despill (screen 0 green / 1 blue, method 0..2 = `fx.DESPILL_LIMITS`, amount, keep) -> `fx.despill` = one geq in RGB mode (the screen channel minus max(s - limit, 0) x amount; keep adds that x its Rec. 709 weight to all three); `despill_rgb` is the rule in Python; [] at amount 0. effects tile despill. tests/test_fx_despill.py.
- CineForm (0.403.0): VIDEO cineform / cineform_rgb (FFmpeg cfhd) in INTERMEDIATE ((CINEFORM_QUALITY, pix_fmt) yuv422p10le / gbrp12le), `CINEFORM` in TAKES mov / mkv, no alpha since 0.461 (Windows FFmpeg crashes decoding 12-bit CineForm with alpha); `consumer_props` cfhd branch sets quality + pix_fmt. tests/test_deliver_cineform.py (ffprobe, pictures, alpha <= 2: lossy).
- Warper (0.404.0): fx kind warper (x / y / dx / dy per pin in WARP_PINS, % from the middle, Y up; reach % of height) -> `fx.warper` = one geq in RGB mode sampling at `warper_point` (each moved pin pulls back by its move x a Gaussian of the distance in frame heights over Reach); [] when no pin moves. effects tile warper. tests/test_fx_warper.py.
- Output color space (0.405.0): `outspace.py` (no Qt: SPACES, `convert` (2.4 decode, D65 gamut matrices, sRGB / gamma encode), `table`, `lut_file` (None for rec709)); `Project.output_space` (to_dict; from_dict `normal`); build.py `output_space(tractor)` after blanking (always, also with outputs=False). Project Settings OUTPUT COLOR SPACE (values `space`) -> one edit. tests/test_output_space.py.
- Animated captions (0.406.0): subtitles STYLE animate (ANIMATIONS: '' / highlight) + word_color (set_style checks both), passed on by `title_values`; TITLE keys animate / word_color; `titles.word_spans` / `word_steps(text, frames)` (letters + 1 per word); `_text` refills `v["word"]`'s letters in word_color; build.py `_clip` branch for subtitle media with animate highlight (a picture per word run); CACHE_VERSION 11. Caption Style box ANIMATION + SPOKEN WORD COLOUR. tests/test_subtitle_animate.py.
- Neutral Lift / Gain (0.407.0): `grade.neutral_wheel(g, rgb, wheel)` (lift: (target - v gain) / (1 - v); gain: (target - lift (1 - v)) / v; target = the luma after lift / gain; gamma -> neutral_gamma; ValueError past WHEELS ranges). ColorPage `neutral_wheel` + `start_neutral_pick(wheel)`; Color actions pickneutrallift / pickneutralgain. tests/test_neutral_lift_gain.py.
- Letter colours (0.408.0): TITLE spans ((first, end, colour), ...) over the whole text ("\n" = 1); `titles.spans_of` (bad ones dropped), `add_span` (ValueError: no letters / not #RRGGBB), `line_styles` -> per-line runs refilled on top in `_text` with the animated-caption word (not in `_follow` / `_circle`); CACHE_VERSION 12. TitlePanel LETTERS Swatches -> `style_letters` (the text box's selection; `said` signal -> window _say), pick key "span", CLEAR LETTER COLOURS. tests/test_title_letter_colours.py.
- Saved render queue (0.409.0): `renderqueue.py` (no Qt: <data>/RenderQueue/<backups.key_for(path)>.json, KEPT waiting / failed / stopped (not quick), `dump` / `restore` (Settings rebuilt field by field) / `save` (.part + os.replace; removed when empty) / `load`). Window `_keep_render_queue` after a save, `_restore_render_queue(path)` after open_project (other jobs not rendering leave). tests/test_render_queue_saved.py.
- Speech-timed captions (0.410.0): `transcribe.timed_captions` -> (cues, per-cue word starts in s); `subtitles.import_srt(word_starts=)` stores props word_at (frames into the caption's source, only when the word count matches); TITLE key word_at (in titles.TIMING: not in the picture's name), `title_values` passes it; `titles.word_steps(text, frames, at, src_in)` lights a word until the next starts. tests/test_subtitle_animate.py.
- Subtitle languages (0.411.0): `subtitles.LANGUAGES` (ISO 639-1) / `LANGUAGE_3` (639-2 for stream tags), `language(t)`, `set_language` (track prop language; EditError); `deliver.subtitle_files` names "<stem>.<code><ext>" (a repeat: "<stem> - <track>.<code><ext>"); `embed_captions` adds language= per stream. Track menu Language… -> track_action language (`_ask(subtitle_language)`). tests/test_subtitle_language.py.
- Drop-frame (0.412.0): `dropframe.py` (no Qt: `applies(rate)` 29.97 / 59.94, module flag ON set by `use(project)` from `_rebuild`; `text` (SMPTE 12M labels, `;`), `frames_of` (ValueError on a skipped label)); `timeline_view.timecode` and `starttc.text` / `frames_of` go through it when `active`; `Project.drop_frame` (to_dict); Project Settings checkbox (values drop; enabled only for those rates) -> one edit. `interchange.tc` / `frames_of(drop=)` (EDL FCM line read and written), `burnin.tc_text` (the labels as a drawtext expression). conftest `straight_timecode` resets ON. tests/test_drop_frame.py.
- Video Frame Rate (0.413.0): clipattrs `FRAME_RATES`, attributes fps / fps_from (recorded length) / native (recorded rate) / fps_audio; `set_fps(p, ids, key, native)` (EditError: on a timeline (poolclean.usage), subclips, unknown rate); frames = recorded x native / rate, sound off meanwhile; `producer_props` force_fps; build.py sets the producer's length / out to m.frames (MLT keeps the recorded length). `build.native_rate(engine, path)` (meta.media.frame_rate after frame 0). Window `clip_attributes` pops fps; dialog VIDEO FRAME RATE. tests/test_clip_frame_rate.py.
- Object Removal (0.414.0): fx kind object_removal (x / y / width / height / softness, Shape Mask's units) -> (`fx.REMOVAL`, params); `objremove.py` (no Qt: `sample_frames` (SAMPLES over the clip's source frames), `plate` = per-pixel median, `box_alpha` (feather SOFT x height), `patch`, `file` (PNG in overlays' folder, keyed by path / stamps / frames / box / engine size)). build.py `removal_filter` = watermark of `overlays.sequence(png)` (composite, distort 1); files / subclips with video. No model: a still camera only. tests/test_fx_object_removal.py (its own engine at the file's size: conftest's `eng` is 320 x 180).
- ColorTrace (0.415.0): `colortrace.py` (no Qt: `pairs(p, source)` -> ([(clip, remotegrade._Stored)], unmatched) by the same media with the largest source-frame overlap (ties: the nearer start), files / subclips on video tracks; `trace` copies with `remotegrade._copy` (grade, nodes, versions); EditError for the open timeline / no match). Window `color_trace(source=None)` (`_chosen_timeline` else `_ask(colortrace_from)`; one edit ColorTrace; the result said). Color menu colortrace. tests/test_colortrace.py.
- Offline reference (0.416.0): `offline.py` (no Qt: `project.offline_refs` {timeline id: {media, offset}} (to_dict), `of`, `link` (video files / subclips; EditError), `unlink`, `frame_for` (offset + frame, None outside the media)). Window `link_offline` / `unlink_offline` (edits), `set_show_offline` (class default False; Timeline showoffline checkable; turns dual viewers on, `load_source` turns it off), `_offline_follow` from `_shown`'s timeline branch (only while stopped: `_still` on `_offline_producer`, the engine's own producer, kept per engine + path; black where the reference has no frame; unlinked -> mode off), `_source_title` OFFLINE · NAME. tests/test_offline_reference.py.
- All tracks (0.417.0): `edits.set_all_tracks(p, kind, flag locked | hidden, on)` -> changed count (EditError). `TimelineView._head_click(pos, alt)` (mousePress passes Alt; audio_page's override takes it too): Alt on the lock / eye = every track of that kind to the clicked one's new state. Track menu submenu All <Kind> Tracks -> track_action all_lock / all_unlock / all_hide / all_show. tests/test_all_tracks.py.
- Audio classification (0.418.0): `audioclass.py` (no Qt: `features` (25 ms windows: `pause_share` under the loud level - PAUSE_DB, `syllable_share` = 2-8 Hz of the envelope's 0.5-20 Hz swing, median spectral `flatness` of loud windows; None under SILENT_DB; EditError under MIN_SECONDS), `classify` (pitched + pauses + syllables = dialogue, pitched = music, else effects), `candidates`, `store` -> meta audio_class). Window `classify_audio(ids)` (run_job, transcribe.read_sound per file / subclip range, one edit; `audio_classes` for tests); pool menu CLASSIFY AUDIO (payload classify), pool COLUMNS audio_class (off by default), smartbins FIELDS audio_class (none = not classified). No trained model. tests/test_audio_class.py (stand-in sounds as WAVs).
- IntelliScript (0.419.0): `intelliscript.py` (no Qt: `lines` (script lines split at sentence ends), `find(p, line)` -> [(score, media, first word, last word)] (difflib ratio on transcripts._norm words over windows len +-2, >= MIN_SCORE, best first), `plan` -> (rows [(line, [(media, (In, Out))])], missing) (EditError: no transcripts / empty / nothing found; PAD s round the words; subclips offset), `build` (timelines.from_clips for the best takes, then up to ALTERNATES takes per line on added tracks at the same start, props disabled)). Window `script_timeline(script=None)` (`_ask(intelliscript)` multi-line text; File intelliscript; one edit, `_timeline_changed(0)`). tests/test_intelliscript.py.
- Smart Switch (0.420.0): `smartswitch.py` (no Qt: `angle_levels(p, mid, envelopes)` = (angles, frames) dB from each angle's audio track clips (FLOOR_DB where none), `plan(levels, fps, first, last)` (power-smoothed over SMOOTH_S; a change needs MARGIN_DB and the new angle loudest for MAJORITY of the next MIN_SECONDS; the cut moved back to the crossover; then held MIN_SECONDS) -> [(multicam frame, angle)], `apply(p, clip_id, envelopes)` (multicam.switch picture only), `files`). Window `smart_switch` (chosen multicam video clip else multicam.clip_under; run_job build.envelope per angle file; one edit; `smart_cuts`); Clip menu smartswitch. Sound only, no faces. tests/test_smart_switch.py (two lavfi cameras).
- Temporal NR (0.421.0): `tempnr.py` (no Qt: `clean(cur, others, thresh, blend)` = each neighbour moved by optflow.flow / sample, weight exp(-(d / threshold)^2) on the mean |difference| box-averaged over (2 BOX + 1)^2 (grain alone isn't change), cur weight 1; `render(read, first, last, top, write, {frames, threshold, blend})` (neighbours past the file's ends left out); `out_path` "<name> Noise Reduced"). Window `temporal_nr` = `remove_dirt(nr=True)` (dirt.plan / swap / restore shared: props dirt_from, Restore Original Footage undoes both; `_ask(temporal_nr)` {frames 1..3, threshold, blend}, settings nr_*); Timeline temporalnr. FFmpeg's hqdn3d / nlmeans / atadenoise do nothing or fail through MLT 7.22. tests/test_temporal_nr.py.
- Audio Assistant (0.422.0): `mixassist.py` (no Qt: STANDARDS youtube / podcast / ebu / atsc (LUFS), `target(standard, class)` (effects EFFECTS_BELOW, music MUSIC_BELOW under dialogue), `clips` (sound file / subclip clips on unlocked audio tracks; EditError), `unclassified`, `plan(p, loudness, standard)` -> {clip: volume} (target - the file range's LUFS, CLIP_DB), `tracks_by_class`, `ducking_plan` (music tracks -> ducking.check with DUCK under the dialogue track with most frames), `apply`). Window `audio_assistant(standard=None)` (`_ask(audio_assistant)`, setting assistant_standard; run_job: audioclass.classify the unclassified, audio.loudness_db per clip range; one edit Audio Assistant storing classes + volumes (audio.normalized) + ducking; `assistant_result`); Timeline audioassistant. tests/test_audio_assistant.py (each track measured through audio.measure).
- Delta Keyer (0.423.0): fx kind delta_key (color / gain / balance / clean_black / clean_white / despill / invert) -> `fx.delta_key` = one geq in RGB mode (`_delta_parts`: the screen colour's largest channel vs balance x one other + (1 - balance) x the other; alpha 1 - clip(gain x d / the screen's own d); clean black / white = levels on the matte (each up to 0.5); despill pulls the screen channel down to the others' mix). `delta_alpha` / `delta_colour` are the rule in Python. effects tile delta_key. tests/test_fx_delta_key.py.
- ACES Transform (0.424.0): fx kind aces (input 1..4 = `fx.ACES_ORDER`, exposure stops) -> avfilter.lut3d on `fx.aces_lut` (33^3 .cube in grade.lut_folder, aces1 in the key) of `aces_table` = `aces_decode` (ACEScct / ACEScc formulas, AP0_TO_AP1 for 2065-1) then `aces_render` (x 2^exposure, Hill's ACES_FIT, AP1_TO_709, clip, 1 / 2.4). Not the reference RRT / ODT. effects tile aces. tests/test_fx_aces.py.
- Multi-edit trim (0.425.0): a trim choice {mode multi, sels [plain choices]}; `trims.parts`, `with_edit` (Ctrl+click toggles; one left = plain), `apply` -> `_apply_multi` (the smallest move every part allows, tried on a copy, then all by it), `edit_frame` (the first), `still_there` (all), `toggle_side` (each). TimelineView mousePress in trim: Ctrl = with_edit; a plain press on a part of a multi choice keeps it (the drag moves all); `_trim_marks` paints each part (`_trim_mark`). tests/test_trim_multi.py.
- Layout presets (0.426.0): `uilayout.presets` (setting layout_presets: JSON {name: layout}; bad entries dropped, sorted), `name_problem` (LONGEST), `save_preset` (same name any case replaced), `delete_preset`. Window Workspace > Layout Presets (`layout_menu`, filled by `_fill_layouts` on aboutToShow: save / load actions / Delete Preset submenu), `save_layout_preset(name=None)` (`_ask(layout_name)`), `load_layout_preset` (sizes + `_layout_moved`), `delete_layout_preset`. tests/test_layout_presets.py.
- Monitor DIM / MUTE (0.427.0): `Player.dim` / `mute` / `dim_db` (DIM_DB -20, DIM_LOWEST), `monitor_volume()` (mute 0, dim 10^(dB/20), else 1) set on the QAudioSink by `set_monitor`; never in the mix / meters / renders. Window Playback dimmonitor / mutemonitor (checkable, not saved) -> `set_monitor`, `monitor_note` on the AUDIO status line. tests/test_monitor_dim.py.
- Find in Timeline (0.428.0): window `find_in_timeline(media_ids)` (the media + subclips whose `parent` is one of them; every track of the open timeline; time order; selection on `shown_tl()`, `_timeline_seek` to the next start after `_tl_frame`, else the first; status N USES). Pool menu FIND IN TIMELINE (proxy_ui info findtimeline). tests/test_find_in_timeline.py.
- Select by colour / track (0.429.0): `edits.same_color(p, ids)` (colours shown by `media_color`; EditError when none), `edits.on_track`. Window `select_same_color` (Edit selectcolor), `select_track` (track menu select_all -> track_action), `_choose(ids)` sets `shown_tl().selected`. tests/test_select_color_track.py.
- Edit overlay (0.431.0): player.py `DROP_ZONES` ((how, label) rows), `DROP_MIME` / `DROP_SOURCE_MIME` (= timeline_view's MEDIA_MIME / SOURCE_MIME, not imported; a test checks), Viewer `drop_zones` (a callable or None; setAcceptDrops), `zone_rects`, `zone_at`, drag enter / move / leave / drop (`_drop_hover`: zone, '' = off the zones, None = no drag), `_paint_zones` after `_paint_viewer`, signal `edit_dropped(how, from_source)`. Window `_overlay_wanted` (EDIT / CUT and dual or viewing timeline), `viewer_edit` -> `edit_key(how, pool_only=)` / `append_selected(pool_only=)` (pool_only skips the source viewer). tests/test_edit_overlay.py.
- Project Notes (0.432.0): `Project.notes` (to_dict / from_dict, old files ''), `projects.Entry.notes` (`_details`), ProjectManager details' first line (NOTE_LONGEST) + tooltip. Window `project_notes(text=None)` (File projectnotes; `_ask(project_notes)` multi-line; CRLF -> LF, trailing space off; unchanged = no edit). tests/test_project_notes.py.
- Layer Mixer (0.433.0): extra node key `mixer` (a grade.LAYER_MODES key; '' = parallel) on a group's parallel members; `nodes.mixer(clip, i)` (the group's), `set_mixer(clip, i, mode)` (EditError: not grouped / unknown), `add_layer` (add_parallel + the group's mode, else normal). `stages` keeps on members of a layer group even when neutral (a neutral top layer = the input) and gives {mix, layer}; `grade.layer_blend(a, b, mode)` (b = the later member), `group_run(grades, rgb, layer)` (also lutexport's), `mix_table(..., layer=)`, `mix_lut_file(grades, layer)` (mode in the hash); preview / build pass it. NodeStrip item[3] = 'PARALLEL' / 'LAYER' / False. ColorPage `add_layer`, `set_mixer(mode=None)` (`_ask(layer_mode)`); Color actions addlayer / layermode (no keys: Alt+L is Play Again); node menu layer / layermode. tests/test_layer_mixer.py.
- Splitter / Combiner (0.434.0): `grade.SPLIT` mixer ('split', in `grade.MIXERS` = LAYER_MODES + it); `group_run` split: member n runs on channel n repeated to grey and gives channel n (None = untouched). `nodes.add_splitter(clip, i)` (a lone node: add_parallel + one more, both mixer split, labels G / B; returns the green's index), `set_mixer` refuses split unless the group has three; `stages` / `preview` keep slots (off / neutral = None) so channels stay put; `mix_lut_file` hashes None as '-'. ColorPage `add_splitter`, `MIXER_LABELS` (strip word PARALLEL / SPLIT / else LAYER); Color addsplitter; node menu splitter; layer_mode lists it. tests/test_splitter.py.
- Track type (0.435.0): MIX key `format` stereo / mono; build.py `mixer` adds avfilter.aeval `MONO_SUM` (half of each, both channels) right after the polarity, before EQ, so the panner places the one voice. Track menu Track Type -> track_action format_mono / format_stereo (an edit only when it changes); the AUDIO head shows it. tests/test_track_type.py.
- TTML (0.436.0): subtitles `TTML_EXTS` (.ttml .dfxp .xml), `is_ttml`, `parse_ttml` (xml.etree; begin / end / dur, `_ttml_seconds` clock HH:MM:SS(.f | :FF) and offsets h / m / s / ms / f / t with ttp:frameRate (+ multiplier) / tickRate; parents' begin added; `_ttml_runs` gathers text with BREAK for <br/>, white space collapsed; EditError on bad XML), `to_ttml(cues, lang)` (TTML 1, xml:lang = the track's language else en), `export_ttml`; `write_file` by suffix. deliver `SUBTITLE_MODES` ttml + `SUBTITLE_EXTS` (mode -> ext). Window import_subtitle reads TTML; open / save dialogs list it. tests/test_ttml.py.
- Qualifier modes (0.437.0): QUALIFIER keys `mode` (`QUALIFIER_MODES` hsl / rgb / lum) and `red` / `green` / `blue` (`RGB_RANGES`, 0..1); `nodes._ranges(q)` -> select0r's three half-ranges + its space ("6": 0 = RGB box, measured identical; 1 = HCI); lum = (0.5, 1.0, lum) in HCI. `qualifier_matte` follows it. ColorPage `mode_keys` (a click -> set_qualifier_value("mode") = one edit Qualifier mode), RGB scrubs; `_fill_qualifier` shows only the mode's scrubs. tests/test_qualifier_modes.py.
- A second (0.438.0): window `step_second(direction)` = step by round(project.rate); Playback prevsecond Shift+Left / nextsecond Shift+Right. tests/test_step_second.py.
- Aspect guides (0.439.0): guides.ASPECTS (key -> (name, width / height)), `aspect_box(kind, aspect)`, `mattes` (the dimmed boxes, DIM), `lines` / `normal` / `text` include them, `toggle` keeps one aspect at a time. Viewer fills the mattes before the lines; View > Guides actions guide_<key> (same viewer_guides setting). tests/test_aspect_guides.py.
- Duplicate Clip (0.440.0): `edits.duplicate_media(p, ids)` (DUPLICABLE file / subclip; deepcopy with a new id, "<name> Copy[ n]", transcript copied; EditError when none) -> window `duplicate_media` (one edit, `pool.reveal` chooses them); pool menu DUPLICATE CLIP (payload duplicate). tests/test_duplicate_media.py.
- Node labels (0.441.0): node 01's in props node_label (chain reads it), others in their node's label; `nodes.set_label(clip, i, text)` (spaces squeezed, LABEL_LONGEST, EditError), `grade_props` carries node_label, edits.GROUPS grade too. NodeStrip item[6] = the label, painted under the box; ColorPage `label_node(index, text=None)` (`_ask(node_label)`, unchanged = no step); node menu NODE LABEL…. tests/test_node_label.py.
- Copy / Paste Timecode (0.442.0): `MainWindow._tc_press` (right-click -> `_ask(tc_menu, pasteable)`), `copy_timecode` (the readout's text), `_clipboard_timecode` (tcentry.parse checks it), `paste_timecode` -> goto_timecode. tests/test_copy_timecode.py.
- Relight (0.443.0): fx kind relight (x / y % from the middle Y up, radius = Spread % of height, intensity %, surface, color) -> `fx.relight` = one geq in RGB mode: c x (1 + gain x colour / 255), gain = `relight_gain` (intensity x exp(-(d / spread)^2) x clip(1 + surface x RELIGHT_GAIN x the luma slope (RELIGHT_STEP either side) along the way to the light, 0, 2)); [] at intensity 0. No depth model. effects tile relight. tests/test_fx_relight.py.
- Magic Mask (0.444.0): fx kind magic_mask (x / y Object Removal's units, tolerance, softness, track, invert) -> (`fx.MAGIC`, params); `magicmask.py` (no Qt: frames read at LONG px, `grow` = 4-neighbour region of colours within tolerance x TOL_MAX of the point's 3 x 3 mean, `feather` (two box passes), `follow` = the point moved by optflow.flow, `mattes`, `maps` = a PGM sequence (nodes.write_matte, the calibrated map writer) with the first / last matte held over head / tail, cached by `key` (stamp = the real file: a sequence's resource isn't one)). build.py `magic_filter` = MLT `shape` on it (imgseq.open_path for sequences). By colour, no model. tests/test_fx_magic_mask.py.
- Mini Timeline (0.445.0): color_page `MiniTimeline` (lanes per visible video track top first (start, end, graded, id), adjustment clips out; `x_of` / `frame_at`; press / drag -> `seek` -> ColorPage `mini_seek` -> win._timeline_seek); above the strips, setting color_mini_timeline (default off), `set_mini_timeline` (keeps the action's check); `fill` sets it, `shown` moves its playhead. Color action minitimeline. The COLOR page's stand-in node (no clip) carries label ''. tests/test_mini_timeline.py.
- EDIT meters (0.446.0): `edit_meters.py` (`channels(p)` = audible audio tracks + main; `EditMeters(meters_of, project_of)` paints audio_page.meter_bar pairs from the AUDIO page's `Meters`, `wanted_width`, `refresh`, `bars`). Beside `self.tl` in `_timeline_panel` (a row); `player.metered` -> `_edit_metered` (EDIT / CUT, visible); `set_edit_meters` (setting edit_meters, View action editmeters). tests/test_edit_meters.py.
- Mismatched resolution (0.447.0): `Project.mismatch` (scaling.MISMATCH key, default fit; to_dict, old files fit); `scaling.project_mode(p)`, `scaling.mode(clip, project)` uses it for a clip's "" (so `active` and everything through it follow). Project Settings MISMATCHED RESOLUTION (values mismatch) -> one edit. tests/test_mismatch_scaling.py.
- Video Clean Feed (0.448.0): `cinema.CleanFeed(aspect, screen)` (CinemaViewer with no actions; `open` = setScreen + geometry + full screen). Window `clean_feed`, `screens()` (QGuiApplication.screens; tests may replace), `set_clean_feed(index)` (-1 off; not saved), `_fill_clean_feed` (Workspace submenu on aboutToShow, returns the actions); `_shown` feeds it beside the cinema viewer; closeEvent closes it. tests/test_clean_feed.py.
- Fit Music to Length (0.449.0): `musicedit.py` (no Qt: `best_cut(beats, length, target)` -> (first, remove): starts on a beat, end nearest a beat, KEEP share at both ends untouched, ties nearest the middle; EditError; `apply(p, clip_id, first, remove, fade)` blades the clip's linked tracks at both ends, `delete(ripple=True)`, audio cross fade kind +3). Window `fit_music(seconds=None)` (Timeline fitmusic; `_ask(music_length)` default In..Out; run_job beats.detect on the clip's file range; `music_cut` for tests). tests/test_music_edit.py.
- Hold keys (0.450.0): `keys.KEY_EASES` = EASES + hold (keyframes only; transitions / dynzoom keep EASES), MLT_OP hold = '|' (MLT's discrete), `eased` 0 until t = 1; `set_ease` checks KEY_EASES; the key menu lists them. tests/test_hold_keys.py (a render: held, then the jump).
- Lift / Extract (0.451.0): `MainWindow.delete` last branch: no clip chosen, timeline In and Out set, viewing the timeline -> lift_range / delete_range(In, Out + 1, project.ripple_ids()) (Extract seeks to In), marks cleared. tests/test_lift_extract.py.
- Vectorscope options (0.453.0): `Scopes.vector_zoom` / `skin_line` (settings vector_zoom 1|2, vector_skin), `set_vector_zoom` / `set_skin_line`, `vector_menu` (right-click in vector mode); zoom doubles `vector_xy` and drops points past the rim, hides the 75 % targets; `grade.skin_direction` = the YIQ I axis through `vector_xy`. tests/test_vector_options.py.
- Playhead shadow (0.454.0): `TimelineView.shadow` (frame | None; a dashed ORANGE line at alpha 90 before the playhead in `_markers_and_playhead`); window `playhead_shadow` (setting playhead_shadow, read when the View menu is made), `set_playhead_shadow`, `_timeline_views()`; `_play_state` sets every timeline's shadow to `player.started[0]` when playing the timeline. tests/test_playhead_shadow.py.
- Two passes (0.455.0): `Settings.two_pass` (PRESET_FIELDS), `deliver.can_two_pass` (h264 + `restricted`); `render`: software encoder, pass 1 (an 1, pass 1, passlogfile in a mkdtemp folder) into a throwaway file, a fresh `built()`, pass 2 with the same log; the folder removed after; `job.done` halves over both. x265 through MLT ignores `pass` (no stats file), so H.265 isn't offered. **Pass 2 without its stats file kills the process**: never start it unless pass 1 wrote them. DeliverPage `two_pass`. tests/test_deliver_two_pass.py.
- Waveform zoom (0.456.0): `TimelineView.wave_zoom` (both `_wave`s multiply the peak, clipped at the lane), signal `wave_zoomed(±1)` from Alt+Shift+wheel (nothing else happens on that wheel); window `WAVE_ZOOMS`, `set_wave_zoom(zoom, save)` (setting wave_zoom; every `_timeline_views()`), `step_wave_zoom`; View > Waveform Zoom wavezoomin / wavezoomout / wavezoomreset. tests/test_wave_zoom.py.
- Loop Jog (0.457.0): `Player.loop_jog`; `show_current(scrub)` passes the frame's sound through `_jog_loop` (LOOP_FRAMES frames from the playhead read with sound, LOOP_FADE samples faded at each end, tiled LOOP_REPEATS times) before the sink and `scrubbed`. Window `set_loop_jog` (setting loop_jog, action loopjog next to scrub), Preferences loop_jog. tests/test_loop_jog.py.
- Rectified waveforms (0.458.0): `timeline_view.wave_top` / `wave_foot(mid, half, v, rectified)` used by both `_wave`s; `TimelineView.rectified`; window `set_rectified(on, save)` (setting wave_rectified; View action rectified; applied in __init__ before the menus exist). tests/test_wave_zoom.py::test_rectified.
- Color Palette (0.459.0): fx kind color_palette (colors / position 0..3 = `colorpalette.POSITIONS` / size % / every) -> (`fx.PALETTE`, params); `colorpalette.py` (no Qt: `dominant` = k-means from luma quantiles, dark to light; `palettes` (every-th analysed, held), `boxes` / `strip` (RGBA, GAP), `frames` = a PNG per wrapper frame (head held; repeats hard-linked) in a .part folder, keyed by file / sources / settings / size / head; magicmask.read at LONG). build.py `palette_filter` = watermark (composite, distort 1) on it. effects tile color_palette. tests/test_fx_color_palette.py.
- Pre / post-roll (0.460.0): window `roll("pre" | "post")` = settings pre_roll / post_roll (default PRE_ROLL / POST_ROLL 2 s, 0..ROLL_LONGEST), used by `play_around` and `_play_around_span`; Preferences pre_roll / post_roll (QDoubleSpinBox). tests/test_pre_roll.py.
- Zoom to Selection (0.461.0): `TimelineView.zoom_to(first, last)` (5 % room each side); window `selection_span()` (the shown timeline's chosen clips, else In..Out, else None) and `zoom_to_selection` (View zoomselection, no key). tests/test_zoom_selection.py.
- Meter Reference (0.462.0): `audio_page.REFERENCES` / module `REFERENCE` (None = no mark) drawn by `meter_bar` (a PINK line; every meter goes through it). Window `set_meter_reference(db, save)` (nearest offered; setting meter_reference '' = none; Playback > Meter Reference meterref_none / meterref_<n> in a QActionGroup; applied at the end of __init__, reset to None first). tests/test_meter_reference.py.
- Key Input (0.463.0): an extra node's `key_from` (an earlier chain index) / `key_invert`; `nodes.chain` replaces its window / qualifier with the source's (or `outside_key` of it), so build / preview / mattes follow. `key_sources`, `set_key_input(clip, i, source | None, invert)` (EditError: node 01, keyless / later source, outside node, inverted window + qualifier). Insertions call `_keys_moved`, `delete_node` calls `_keys_kept` (a deleted source's key becomes the node's own). ColorPage `key_input(index, answer)` (`_ask(key_input)` -> (source, invert) | 'off'); node menu KEY INPUT…. tests/test_key_input.py.
- 360° Reframe (0.464.0): fx kind `reframe_360` (yaw / pitch / roll / fov) -> `fx.REFRAME` sentinel; build.py calls `fx.reframe_360(props, eng.width / eng.height)` = avfilter.v360 input e, output flat, v_fov from h_fov and the frame's aspect. tests/test_fx_reframe_360.py renders a made-up four-band panorama.
- AAF (0.465.0): `aafio.py` (no Qt, pyaaf2 imported lazily; spec hiddenimports aaf2): `export_aaf(p, path, name)` = interchange.items_of -> a file SourceMob per path (CDCI / PCM / Multiple descriptor + NetworkLocator URL, slots 1 picture / 2 sound) + MasterMob, a TopLevel CompositionMob with one picture / sound sequence slot per lane (Filler / SourceClip; a dissolve = Transition with VideoDissolve_2 / MonoAudioDissolve, CutPoint = frames before, the outgoing clip lengthened by the frames after), `.part` + os.replace; `parse_aaf` reverses it (`_path_of` walks master -> source mob -> locator; edit rates scaled). interchange FORMATS .aaf, parse / export route to it; dialogs list AAF. tests/test_aaf.py.
- Stylize (0.361.0): fx kind stylize (levels / smooth / outline) -> `fx.stylize` = `avfilter.median` (smooth x scale) + one geq in RGB mode: `stylize_band` per channel, times 1 - `stylize_line` (3 x 3 Sobel of Rec. 709 luma from r / g / b, STYLE_SOFT .. STYLE_LINE). effects tile stylize. tests/test_fx_stylize.py.
- Record Countdown (0.360.0): `MainWindow.record_countdown` (COUNTDOWNS 0 / 3 / 5 / 10; setting record_countdown; actions countdown<n>), `toggle_record` -> `start_countdown` (recording.check first; `_counting`, `_count_timer` 1 s) / `cancel_countdown` (Record again); `_countdown_tick` starts the take at 0. tests/test_record_countdown.py.
- Pick Neutral (0.359.0): `grade.neutral_gamma(g, rgb)` -> {gamma} (after before_wheels + rgb_mixer + lift / gain, each channel's gamma brings the pick to its Rec. 709 luma; NEUTRAL_EDGE, the Gamma wheel's range -> ValueError). ColorPage `neutral_picking`, `start_neutral_pick` (viewer.picking), `pick_at` routes to `_neutral_click` (3 x 3 of node_input, one edit Pick neutral); Color menu pickneutral. Reset Node Grade: one `reset_node(index=None)` (the node menu passes its node). tests/test_neutral_pick.py, test_grade_shortcuts.py (no name defined twice).
- Lens Correction (0.356.0): fx kind lens_correction (distortion / edges -100..100, x / y % Y up) -> `fx.lens_correction` = `avfilter.lenscorrection` (k1 = -distortion / 100 x LENS_K1, k2 = -edges / 100 x LENS_K2, cx / cy, i bilinear; [] at 0 / 0). Each pixel shows the picture at r (1 + k1 r^2 + k2 r^4): negative k1 reaches further out (undoes barrel). effects tile lens_correction (bowed lines). tests/test_fx_lens_correction.py (a picture given a barrel fault in numpy: some Distortion straightens it, more bows it the other way; the best setting isn't the fault's own number, FFmpeg scales r its own way).
- Resizable panels (0.355.0): `uilayout.py` (no Qt: POOL_W / INSPECTOR_W defaults, POOL_MIN / INSPECTOR_MIN / VIEWER_MIN, `normal` / `dump` for the `edit_layout` setting {top [pool, viewer, inspector], main [top, timeline]}, `default_top`, `default_main`). Window: `edit_top` is a QSplitter (objectName layout; the viewer slot in a QWidget), `edit_main` a vertical QSplitter (top row, `tl_frame`); minimum widths replace the old fixed ones; `_layout_moved` saves; `reset_layout` (Workspace resetlayout). `show_page` CUT fixes the pool at POOL_W there and keeps the EDIT sizes in `_edit_sizes`, EDIT re-inserts it and restores them. tests/test_ui_layout.py.
- Pool thumbnail size (0.352.0): pool.py `THUMB_SIZES` (scale per name), `TILE_W` / `BAND_H` / `NAME_H`, `tile(size)` -> (w, h, picture band), `step_size`; `MediaPool.thumb_size` (setting `pool_thumb_size`), `set_thumb_size` (uniform item sizes toggled so QListView forgets the cached size; `sized` signal), Ctrl+wheel in `eventFilter` (consumed); ThumbDelegate and `scrub_at` use the band. Window View > Media Pool Thumbnail Size `poolthumb_<size>` (checkable) and `_pool_sized`. tests/test_pool_thumb_size.py.
- Metadata CSV (0.351.0): `metacsv.py` (no Qt: NAME / FOLDER columns + metadata.FIELDS labels; `text` (BOM, CRLF; files only; EditError when none), `write` (.part + os.replace), `parse` (columns by name, any case; Good Take yes / true / 1 / x; EditError without File Name), `apply(p, rows)` -> (changed, unmatched names): name + folder (normalised, either slash), else name alone; `metadata.set_values`). Window `export_metadata(path=None)` (`_ask(metadata_csv_save, name)`; pool choice else every media), `import_metadata(path=None)` (`_ask(metadata_csv_open)`; UTF-8 else cp1252; one edit Import metadata). tests/test_metadata_csv.py.
- Boring Detector (0.350.0): `boring.py` (no Qt: LONG_SECONDS 10, SHORT_SECONDS 1, LIMITS, `check` (ValueError: out of range, short >= long), `find(p, long_s, short_s)` -> {clip id: boring | jump} on visible video tracks; disabled / adjustment clips skipped). TimelineView `boring_limits` / `boring` (refreshed with `refresh_dups`), `_boring` (hatched body / ACCENT outline). Window `boring_detector(values=None)` (`_ask(boring)` {on, long, short}; settings boring_on / boring_long / boring_short), `_apply_boring` (EDIT + CUT timelines), action boringdetector in Timeline View Options. tests/test_boring.py.
- Image sequences (0.349.0): `imgseq.py` (no Qt: `split`, `find(path)` -> {pattern (%0Nd, % doubled), start, count, digits} for the unbroken run through it (same prefix / suffix / padding; None alone), `group(paths)` (each run once, as its first file), `name` (plate.[1001-1240].png), `resource(path, seq, fps)` = avformat:<folder>/<pattern>\?start_number=S&framerate=N/D (FFmpeg's image2 needs both: without start_number it only looks at 0..4, without framerate it plays at 25), `open_path`, `probe`). `Media.seq` (to_dict); `add_media` takes info seq / name. build.py `source` / timewarp open the resource (not for a proxy path), `hw_for` skips sequences; pool `_read` uses `open_path`. Window `_probe_media(paths)` (import_media, import_folder). tests/test_image_sequences.py (a render: each frame's picture).
- Fast Review (0.347.0): `fastreview.py` (no Qt: REVIEW_SECONDS, MAX_SPEED, `speed(frames, fps)` (1 up to REVIEW_SECONDS, then seconds / REVIEW_SECONDS, capped), `span(length, marks, position)` (In..Out, either end defaulting to the start / end; None when empty)). Window `fast_review` (`player.play(speed, until=last)` from the span's start; Playback action fastreview, CUT KEYS review -> `cut_edit`). tests/test_fast_review.py.
- Recent projects (0.346.0): `recent.py` (no Qt: LIMIT 10, `add` (to the top, once), `remove`, `shown` -> (path, name, folder, exists)); setting `recent_projects` (a list). Window `_remember_project` after `_load_project` in `open_project` and after a save, `recent_menu` (File > Open Recent Project, filled on aboutToShow by `_fill_recent`, which returns the actions; a missing file disabled; Clear Recent Projects -> `clear_recent`). tests/test_recent_projects.py.
- Fader groups (0.345.0): `gangs.py` (no Qt: track prop `gang` (project.MIX, GROUPS 1..4); `of`, `members` (other audio tracks of the open timeline in the group), `set_group` (EditError: not audio, unknown), `follow_fader(p, id, old, new)` (the same dB on each member, LOW..HIGH, automated members skipped), `follow_switch(p, id, mute | solo)`). AudioPage `set_value` (fader, before storing) and `toggle` (mute / solo) follow the group; the strip's head shows GROUP n. Track menu Fader Group -> `track_action(id, gang_<n>)`. tests/test_fader_groups.py.
- Sync Bin (0.343.0): `syncbin.py` (no Qt: `moment(p, frame, chosen)` -> (edits.clip_under, its file's tc + source frame (subclip sub_in added)); EditError: nothing under, no tc, retimed; `matches` -> [(media id, frame at the moment)] for other files (kind file, tc set, not still) rolling then, by name). Window `sync_bin` (Timeline menu syncbin): pool.reveal, then load_source on the first with source pos at its frame. tests/test_sync_bin.py.
- Pool columns (0.341.0): pool.COLUMNS adds end_tc / frames / file_name / file_path / size / modified; `SHOWN` (the default set), `shown_columns(setting)`, `MediaPool.columns` (setting pool_columns) used by `column_rects`, ListDelegate and ListHeader; `set_column(key, on)` (the name always; hiding the sorted column stops the sort), `column_menu` (the header's right-click); `file_info` (os.stat), `size_text` (decimal units). tests/test_pool_columns.py.
- Pitch FX (0.340.0): audio fx kind pitch (semitones -24..24 / cents) -> MLT `rbpitch` pitchscale = `fx.pitch_fx_scale` (left out at 1.0), the rubberband module as the clip Pitch. tests/test_audio_pitch_fx.py (FFT peak on a clip and on a track).
- Fast Noise (0.338.0): TITLE_KINDS fast_noise (pattern noise; card = dark, card_end = light), TITLE keys noise_detail (project px) / noise_seed; `titles.noise_field` (NOISE_OCTAVES layers of smoothstep value noise on a grid from the top-left, stretched to 0..1) and `fast_noise(v, w, h, scale)`; `pattern` takes the layout's scale. TitlePanel knobs noise_detail / noise_seed, labels DARK / LIGHT. tests/test_fast_noise.py.
- AIFF (0.337.0): FORMATS aiff, AUDIO_FORMATS aiff -> pcm, `deliver.BIG_ENDIAN_FORMATS` (`consumer_props` writes pcm_s<n>be there). tests/test_deliver_aiff.py (ffprobe: aiff, pcm_s16be / s24be / s32be, the tone). DeliverPage._set keeps a format / video / audio given in the same change when leaving an audio-only format.
- Normalize by loudness (0.336.0): `audio.NORMALIZE_STANDARDS` (key -> name, starting target, unit), `loudness_db(engine, path, first, last, ...)` (MLT loudness_meter on the file, integrated `program`; shaped like `peak_db`); `normalize_audio` picks the measure by `a[standard]` (default peak); the box's NORMALIZATION MODE combo (setting `normalize_standard`; the peak target alone is remembered). tests/test_normalize_loudness.py (measured again on the built timeline).
- Radial gradient (0.334.0): TITLE_KINDS radial (pattern radial; card = middle, card_end = corners); `titles.radial_brush` (QRadialGradient, radius half the diagonal); TitlePanel shows the card / end rows (label MIDDLE), no angle. tests/test_radial_gradient.py.
- Lum Mix (0.333.0): GRADE `lum_mix` 0..1 (default 0); `grade.lgg(g, v)` splits each of lift / gamma / gain into its master (mean) and a colour push (`WHEELS` neutral), runs the pushes on R, G, B and the masters on Rec. 709 luma only, mixed with the old all-channel result by `lum_mix`. ColorPage scrub lum_mix on the primaries bar. tests/test_lum_mix.py.
- Title gradient (0.332.0): TITLE keys `fill_end` ("" = plain) / `fill_angle` (degrees anticlockwise, -90 = top to bottom); `titles.fill_ends(rect, angle)` (the gradient just covers the block), `fill_brush(lay, v, start, dy)` used by every letter fill (`_text`, `_follow`, `_circle`); the shadow pass keeps its flat colour. TitlePanel `gradient_switch` (GRADIENT_END), `fill_end` Swatches (pick key fill_end), knob fill_angle. tests/test_title_gradient.py.
- Grab All Stills (0.328.0): `gallery.grab_frame(clip, first|middle)`; ColorPage `grab_all_stills(where)` (`video_clips()`, frames read from `win.timeline.producer.frame` at the project size with the player stopped, one edit of gallery.grab + albums.keep); window `_color_page()` (shows COLOR first), actions graballfirst / graballmiddle. tests/test_grab_all_stills.py.
- Texture Pop (0.326.0): fx kind texture_pop (amount / size) -> `avfilter.unsharp` luma only, matrix `fx.texture_size` (TEX_MIN..TEX_MAX project px x scale, capped at grade.UNSHARP_MAX), amount x TEX_AMOUNT; left out at 0. tests/test_fx_texture_pop.py (a faint 2 px weave).
- Gamma tag (0.325.0): `deliver.GAMMA_TAGS`, `Settings.gamma_tag` (PRESET_FIELDS) -> `consumer_props` sets color_trc only (FFmpeg gamma22 / iec61966-2-1; ffprobe reports gamma22 as bt470m); DeliverPage combo gamma_tag. tests/test_deliver_gamma_tag.py.
- Flat pass (0.323.0): `Settings.flat_pass` (in PRESET_FIELDS) -> `render` builds with `ungraded=build.ALL`; DeliverPage `flat_pass` checkbox (off for audio-only). tests/test_deliver_flat_pass.py.
- Split edits (0.322.0): `self.source["amarks"]` (source viewer only, not the tape); `mark_audio(which)`, `clear_audio_marks`, Mark > Split Edit actions markaudioin / markaudioout / clearaudiomarks (no keys); `edit_key` runs `edits.split_sound(p, made, amarks)` after insert / overwrite / place on top (`SPLIT_KEYS`): each made audio clip linked to a made video clip gets the audio range, placed so source frames stay in sync, overwriting its track (EditError before frame 0 or In after Out). tests/test_split_edit.py.
- Lo-Fi (0.321.0): audio fx kind lofi (bits / rate) -> `fx.lofi_filters`: `avfilter.acrusher` with bits 64, aa 0, samples `lofi_hold` (LOFI_RATE / rate; acrusher's own bits did nothing through MLT 7.22) then `avfilter.aeval` round(val(ch) x 2^(bits - 1)); each left out when neutral. tests/test_audio_lofi.py.
- Curve window (0.318.0): nodes.SHAPES curve, `POINTED` (polygon, curve), `curve_points(points, CURVE_STEPS)` (closed Catmull-Rom, through every point) used by `mask` and `outline`; color_page / tracker treat POINTED shapes as the polygon (handles, centre moves, no w / h / angle). tests/test_window_curve.py.
- Render name variables (0.317.0): `deliver.NAME_TOKENS`, `unknown_tokens` (problem refuses them), `token_values` (file-safe), `expand_name(name, project, now)` (any case; unknown left), `named(s, project)` (DeliverPage.add_job after `problem`), `names_timeline` (timeline_jobs drops its "_<timeline>" suffix then). tests/test_render_name_tokens.py.
- Stereo Fixer (0.316.0): audio fx kind stereo_fixer (mapping 0..4 = `fx.STEREO_MAPS`, invert_left / invert_right) -> `avfilter.aeval` exprs `stereo_fixer_exprs` ("left|right", channel_layout stereo; "" = left out). tests/test_audio_stereo_fixer.py (440 Hz left, 1 kHz right).
- False Color effect (0.315.0): fx kind false_color (mix) -> `fx.false_color`: one geq in RGB mode, st(0) = Rec. 709 luma 0..1 (geq's Y is the row), nested ifs over `falsecolor.BANDS`, grey x GREY_DIM, mixed with the picture by Mix; [] at 0. effects tile false_color. tests/test_fx_false_color.py.
- Gallery albums (0.314.0): `albums.py` (no Qt: `project.albums` = [{id, name}] ([] = FIRST "Stills 1"; to_dict), a still's `album` key (missing / gone = the first), `listing`, `of`, `stills_in`, `add` (unique names), `rename`, `delete` (its stills too; the last stays), `put`, `keep`). ColorPage `still_album`, `album_box` (gallery only), `album_stills` filters by it, `set_still_album`, `new_album`, `rename_album` (`_ask(album_name)`), `delete_album` (`_ask(delete_album)` when it holds stills), `move_still` (`_ask(album_choice)`); grab and import go through `albums.keep`. Color > Gallery Albums newalbum / renamealbum / deletealbum; still menu move. tests/test_still_albums.py.
- Pool USAGE (0.313.0): `poolclean.usage(p)` -> {media id: clips} (tracks, compounds, stack); pool COLUMNS "usage", `column_text(..., usage)` / `sort_value(..., usage)`, `MediaPool.usage` refreshed in `set_project` and `follow`. tests/test_pool_usage.py.
- Individual clip names (0.312.0): `Settings.clip_naming` (in PRESET_FIELDS; `deliver.CLIP_NAMING` custom / source / number), `deliver.clip_name(s, label, number)` before `_unique` in `clip_jobs`; DeliverPage `clip_naming` combo in the handles row (greyed for a single clip). tests/test_clip_naming.py.
- Brightness Flash (0.311.0): transitions.KINDS "flash" (NO_ANGLE), FLASH = the `brightness` level at the cut; build.py `out_filters` A: brightness 1 -> FLASH over the first half plus a white dip (`_affine("color:#FFFFFF")` opacity 1 -> 0), `in_filters` B the reverse over its second half; the mix is luma's plain dissolve. effects tile "flash". tests/test_transition_flash.py.
- OpenEXR (0.310.0): FORMATS / SEQUENCES "exr"; `deliver.SEQUENCE_PIX` (dpx rgb24, exr gbrpf32le: FFmpeg's exr encoder takes float planes only) and `EXR_OPTIONS` (compression zip16, format half) in `consumer_props`; ALPHA_SEQUENCES exr gbrapf32le. tests/test_deliver_exr.py reads the pictures back through MLT and the header's channel types / compression by hand.
- Transform effect (0.309.0): fx kind "transform_fx" (zoom % / x / y % of the frame, Tilt up / angle anticlockwise / edges 0..3 = `fx.EDGES`) -> `fx.transform_fx` = one geq in RGB mode sampling at the move undone (`transform_point` is the same rule in Python), `_edge` folds coordinates for repeat / mirror (geq itself holds samples at the edge = stretch), see-through multiplies alpha by the inside test; [] when neutral. effects tile "transform_fx". tests/test_fx_transform.py.
- 3D Keyer (0.308.0): fx kind "keyer_3d" (color / range / softness / luma / invert) -> `fx.keyer_3d` = one geq in RGB mode, colours kept, `av.a` = `keyer_3d_expr`: Euclidean distance in (luma x Luma weight, Cb, Cr) (`ycc`, Rec. 709) against range / 200, faded over softness x KEY3D_SOFT; `keyer_3d_distance` is the same rule in Python. effects tile "keyer_3d". tests/test_fx_keyer3d.py (over a pearl track).
- Color Match (0.305.0): `colormatch.py` (no Qt, no MLT: REFERENCE = X-Rite ColorChecker Classic sRGB (2014), `centres(first, last)` 6 x 4 grid, `sample` (CELL of the spacing either side; ValueError when too close / outside), `fit` (least squares reference ~ A measured + b), `match(g, rgb, first, last)` -> {lift = b, gain = 1 + lift, gamma 1, saturation 1, mix_* = A, mono / preserve off} after `grade.before_wheels`; ValueError: grey patches alike, error > MAX_ERROR, A outside MIX), `error`). ColorPage `matching` ([] .. 2 clicks), `start_color_match` (viewer.picking), `pick_at` routes clicks to `_color_match_click` (one `_clip_edit` Color match), the qualifier's PICK cancels it. Color menu colormatch. tests/test_color_match.py.
- Pan with Picture (0.303.0): `panfollow.py` (no Qt, no MLT: `screen_x(p, clip, rel)` = onscreen.box's centre plus node 01's tracked window x offset x zoom, -1..1; `plan` every STEP frames, `thin` (THIN), `apply(p, video_id, width)` -> the linked audio clips' `pan` keys (linear), or a plain pan when constant; EditError for non-video / no linked sound). Window `pan_follow` (Timeline panfollow; `_ask("pan_follow", width)`, setting pan_follow_width). tests/test_pan_follow.py (left / right RMS from real renders).
- De-Hummer (0.302.0): `hum.py` (no Qt, no MLT: N 16384 STFT (~2.9 Hz steps), `_bins` = each harmonic +- WIDTH steps, `detect` (50 vs 60: harmonic power against its neighbours' median), `remove` (gain 10^(-dB/20) on those bins, overlap-add in CHUNKs, padded by N each side), `remove_stereo`, `out_path` "(hum removed)"). Window `remove_hum` (Timeline dehummer; `_ask("dehum")` {base auto / 50 / 60, harmonics, amount}; settings hum_base / hum_harmonics / hum_amount) reuses denoise.read / write_wav / swap, so restoresound undoes it. SoX equalizer notches through MLT were unreliable (0.159.0's note). tests/test_dehum.py.
- Digital Glitch (0.301.0): fx kind "glitch" (amount / strength / size / speed / split) -> `fx.glitch` = one geq in RGB mode reading each channel (and alpha) at X + `glitch_parts` (a band = floor(Y / (H x size %)), per floor(T x speed) step torn when `_hash` < amount, by (hash - 0.5) x 2 x W x strength x GLITCH_MAX; red + split, blue - split); [] at amount 0 or nothing to move. effects tile "glitch". tests/test_fx_glitch.py (a ramp read back row by row).
- Automatic Dirt Removal (0.300.0): `dirt.py` (no Qt, no MLT: `threshold(strength)`, `clean(prev, cur, nxt, strength)` (neighbours warped onto cur with optflow.flow / sample; dirt = differs from both by the threshold where they agree within AGREE, grown by GROW; replaced by their mean), `check` (file video, not retimed), `plan` (+- HANDLE), `render(read, first, last, top, write)` (the file's own first / last frames untouched), `out_path`, `swap` (props["dirt_from"] = media / first) / `restore`). Window `remove_dirt` (Timeline dirtremoval; `_ask("dirt_removal", strength)`, setting dirt_strength; PNGs read back through "avformat:" + pattern), `restore_footage` (restorefootage). tests/test_dirt.py.
- Smooth Cut (0.299.0): transitions.KINDS "smooth" (NO_ANGLE; the tile is the dissolve's); `smoothcut.py` (no Qt: `key` (clip reprs, media stamps, size, length, head), `file` -> "avformat:<cache>/smooth-<key>/f_%05d.png" drawn through a .part folder, `draw` = optflow.between per frame at `share` (eased), alpha 255). build.py `_track` keeps `prev` (clip, wrapper, head); `smooth_filters` reads both wrappers' pictures (graded, at the engine's size) and lays the sequence over B's first n frames with `watermark` (composite.distort 1, in 0 / out n - 1: the watermark's producer runs at the wrapper's frame); `mix_transition` then shows B whole (affine) when `_smoothed` has it, else luma. FFmpeg image2 through avformat: frame n = file n on every engine. tests/test_smooth_cut.py (a jump cut of a moving square).
- Optical Flow (0.298.0): `optflow.py` (no Qt, no MLT: `flow` = pyramidal Lucas-Kanade on grey frames at up to FLOW_WIDTH, `between(a, b, t, f_ab, f_ba)` (both warped part of the way, the nearer one wins where they disagree: DISAGREE), `check` / `plan` (the clip's retimed frames +- HANDLE, `speed.source_at` clamped), `render(read, sources, write)` (flows once per source pair), `out_path`, `swap` (props["flow_from"] = media / src_in / src_out / retime / retime_process / first; the retime goes) / `restore`). Window `render_optical_flow` (Timeline opticalflow; run_job, an Engine at the media's size, PNG sequence via QImage then MLT `set_range` + render crf CRF an 1, `.part` + replace), `restore_retime` (restoreretime). FFmpeg's minterpolate can't seek, so it can't run inside MLT. tests/test_optflow.py (a 40 px square slowed to 25 %).
- Smart Reframe (0.296.0): `reframe.py` (no Qt / MLT: `interest` = motion x3 + detail, top quarter squared, centre pull when weak; `smooth` = centred Gaussian SMOOTH_S, odd-reflected ends so steady pans keep their speed, axes moving < HOLD held; `analyse(read, frames, fps)` every STEP frames; `position` clamps to the picture's overflow; `keys_from` every KEY_STEP; `picture_box` (scaling.box x zoom), `check`). Window `smart_reframe` (Clip smartreframe): reads the clip alone in a project of the media's own shape (the whole source), run_job, replaces x / y keys in one edit. tests/test_reframe.py renders its own moving-square video.
- Timecode Window (0.295.0): `tc_window.py` `TimecodeWindow` (QDialog; `show_time(text, side, name)`; the digits' size goes through the label's own style sheet, since the app's style sheet beats setFont); window `toggle_tc_window` (Workspace tcwindow, checkable), `_tc_follow` after each `self.tc.setText` in `_shown` (only while visible). tests/test_tc_window.py.
- Output Sizing (0.294.0): `sizing.py` (no Qt: DEFAULTS / RANGES, `normal`, `values`, `active`, `change`, `reset`, `clip` = a stand-in Clip for `rect`); `Project.output_sizing` (to_dict / from_dict, per timeline via timelines' "sizing"); build's `output_sizing` after timeline_grade, before blanking. Window `output_sizing` (`_ask("output_sizing")`, None = cancelled), `reset_output_sizing`. tests/test_output_sizing.py.
- Play Again (0.293.0): `Player.started` = (position, speed, until, back_to, loop_from) set by `play` (shuttle's faster branch sets `_keep_start`: same start, new speed); `Player.play_again()` (False when nothing played). Window `play_again` (Alt+L, Playback playagain; a plain play when nothing played). tests/test_play_again.py.
- Bins (0.290.0): `bins.py` (no Qt: `project.bins` names, `Media.bin`; MASTER shows all and can't be renamed / deleted; `new_name` "Bin n", `check_name` (empty, LONGEST, MASTER, taken by a bin or smart bin), `add`, `movable` (pool items only), `move`, `with_clips`, `rename` (items and smart-bin "bin" rules follow), `remove` (items back to MASTER)). Pool signal `bin_menu` on plain bin buttons -> window `bin_menu` (`_ask(bin_menu)` new / rename / delete); `new_bin` (File newbin Ctrl+Shift+N), `rename_bin` / `delete_bin` (`_plain_bin`: the pool's plain bin), `bin_with_clips`, `move_to_bin`; `_ask(bin_name)`; pool menu "binwith" and MOVE TO BIN ("bin", name) (payload bins = bins not every chosen item is in). tests/test_bins.py.
- Fade curves (0.288.0): SOUND `fade_in_curve` / `fade_out_curve` (-1..1, 0 = straight; inspector NO_KEYS); `audio.fade_shape(x, c)` = x ** (FADE_BEND ** -c) used by `fade_factor`; build.py `fade_filter(frames, head, fi, fo, ci, co)` writes a key per frame when bent (fade out min'd with what's there). Inspector `curve_text`, Fades section in VIDEO and AUDIO; edits.GROUPS video_fades / fades carry the curves. tests/test_fade_curves.py (sound and picture against fade_shape).
- Detect Beats (0.284.0): `beats.py` (no Qt, no MLT: `onsets` (16 kHz mono, HOP 256, log-magnitude spectral flux minus its local mean), `tempo` (autocorrelation between MIN_BPM and MAX_BPM weighted by a log-normal round PREFERRED_BPM, parabola-refined), `track` (Ellis's dynamic programme, TIGHTNESS), `detect` (EditError: under MIN_SECONDS, silent), `frames`, `music_clip` (silence.sound_clips: the chosen clip's sound; files / subclips, no retime), `file_range`, `mark` (clip markers COLOR amber named Beat n on the clip and its linked clips; earlier Beat markers of that colour replaced)). Window `detect_beats` (Timeline menu detectbeats) on `run_job` (transcribe.read_sound of the clip's file range, video_index -1), one edit Detect beats; `beats_found` = (bpm, n) for tests. tests/test_beats.py.
- Source waveform (0.283.0): `waveview.py` (no Qt: `bars(peaks, columns)` = the loudest per-frame peak under each column, `x_of`). `Viewer.wave` / `set_wave({peaks, pos, length, marks} | None)` -> `_draw_wave` instead of the picture. Window `_source_wave(position)` from `_shown`'s source branch (`_wave_media`: a sound-only source, not the tape; peaks from `analyser.peaks`, asked for once per id (`_wave_asked`) when missing), `_wave_follow` from `analyser.changed`; the timeline branch clears it. tests/test_source_wave.py (the viewer's painted pixels).
- Record (0.282.0): `recording.py` (no Qt, no MLT: RATE 48000 / CHANNELS 2 / 16-bit, `folder(project path, record_folder setting)` (Recordings beside the project, else <data>/Recordings), `take_path` (<track> Take <n>.wav, first free n), `to_int16` (Qt's int16 / int32 / float32 / uint8), `Writer` (whole frames only, .part then os.replace; None when empty), `check` (an unlocked audio track of the open timeline; EditError), `place` (overwrite on that track)). `mic.MicInput` (QAudioSource on the default input; the device's preferred format when 48 kHz 16-bit stereo isn't offered; rate / channels / start(on_data) / stop()). Window `armed` (never saved; track menu Arm for Recording -> track_action arm -> `arm_track`), `recording_input` (tests: a stand-in), `toggle_record` (Playback > Record, Alt+Shift+R, checkable), `start_recording` (plays the timeline), `stop_recording` (probe, add_media + place in one edit Record). tests/test_recording.py (a stand-in feeding a 440 Hz tone; the take read back through MLT).
- Key Output (0.281.0): qualifier keys `key_gain` (0..2, 1) / `key_offset` (-1..1, 0) (`nodes.KEY_OUT`, clamped in `qualifier_of`); `key_out_on`; `finesse_on` includes them, so build.py's Matte Finesse geq carries them: `finesse_expr` wraps the finished matte in clip(m x gain + offset x 255, 0, 255), `finesse_matte` ends with `_key_out`. COLOR `qual_scrubs` key_gain / key_offset. tests/test_key_output.py.
- De-Esser (0.280.0): audio fx kind deesser (frequency Hz / threshold dB / ratio) -> `avfilter.mcompand` with `fx.deesser_args` (two bands split at Frequency: the low one -90/-90,0/0, the high one compressed above Threshold up to MB_TOP; the Multiband Compressor's MB_ATTACK / MB_DECAY / MB_KNEE); left out at ratio 1 or threshold 0. FFmpeg's own deesser does nothing through MLT 7.22. tests/test_audio_deesser.py (RMS, as the multiband test).
- Gap selection (0.279.0): `edits.gap_at(p, track_id, frame)` -> (end of the clip before or 0, next start) | None, `close_gap(p, track_id, a, b)` (`delete_range` on `ripple_ids(track)`; EditError when gone, locked, or another rippling track has a clip in [a, b)). Timeline `gap` (track id, a, b), set by a select-tool click on empty lane space, dropped on a clip click and in `set_project` when it no longer matches; `_gap_band` paints it. Window `delete` closes it before clips when nothing is chosen. tests/test_gap_select.py.
- Matte Finesse (0.278.0): qualifier keys clean_black / clean_white / blur (0..1, `nodes.FINESSE`; clean_white kept under 0.95 - clean_black); `finesse_on`, `finesse_points` (middle + two rings of 8 out to blur x FINESSE_REACH frame heights), `finesse_expr` (geq alpha: each tap through the levels, then averaged) and `finesse_matte` (numpy, the same; edges held) on the node's matte (window min qualifier) in `node_matte`; build.py `grade_filters` adds the geq after select0r. ColorPage qual_scrubs clean_black / clean_white / blur. tests/test_matte_finesse.py.
- Retime Curve (0.277.0): `speed.curve(clip)` -> (clip frame, source frame) at the start, each point, the last frame; `set_point_source(clip, rel, value, last)` (the segment before reaches `value`, the one after leaves it for its old end; `check` both, ~0 = a freeze; length kept) = `Project.RETIME_OPS[source_point]` (returns 0 like move_point). Timeline `curve_ids`, `curve_rect` (under the name / speed bar), `curve_range` (the clip's source frames padded 25 %), `curve_y` / `curve_value`, `curve_hit`, drag kind curvepoint (whole source frames, range fixed during the drag), `_retime_curve` paints it. Window `toggle_retime_curve` (Clip menu retimecurve; no points yet = the retime controls too). tests/test_retime_curve.py.
- Duplicate Track (0.272.0): `edits.duplicate_track(p, track_id)` (add_track_next_to above for video / subtitles, below for audio; props copied without patch; new clip ids; links shared inside the track get new ids, links to other tracks dropped; a renamed track -> '<name> Copy'); track menu duplicate -> `track_action`. tests/test_duplicate_track.py.
- Ripple Node Changes (0.271.0): `ripplenode.py` (no Qt: `ripple(p, source_id, index, ids)` -> (changed, skipped): node `index`'s grade plus its window / qualifier (not for outside nodes) onto the same node of each other chosen video clip; fewer nodes = skipped, never added; EditError when no other clip or none has the node). ColorPage `ripple_node` (clip level only), Color menu ripplenode (no key). tests/test_ripple_node.py.
- Grade memories (0.269.0): `memories.py` (no Qt: `project.memories` = {letter: nodes.grade_props} (to_dict / from_dict), LETTERS A..H, `letter_of`, `save`, `load` (gallery.apply_grade; EditError when empty), `filled`). ColorPage `save_memory` / `load_memory` (the current clip, or the chosen video clips). Ctrl / Alt + 1..9 stay ONE QAction each (angle<n> / angle<n>v) -> `MainWindow.number_key(n, ctrl|alt)`: COLOR -> memories, else `cut_angle`; Color > Memories (loadmemory<x> / savememory<x>, no shortcut of their own: the key is shown after a tab). tests/test_memories.py.
- Remove Silence (0.268.0): `silence.py` (no Qt, no MLT: `sound_clips` (chosen audio clips and the audio linked to chosen video), `check` (EditError: none, not a sound file / subclip, retimed), `spans(p, ids, envelopes, threshold_db, min_frames, pad)` (per timeline frame: loud if any chosen sound's file peak there is at or over the threshold; quiet runs >= min_frames shrunk by pad each side; uncovered frames end a run), `remove` (delete_range latest first on `ripple_ids` + the clips' tracks)). Window `remove_silence(values=None)` (Timeline menu removesilence; `_ask(remove_silence)` -> {threshold, min, pad}; settings silence_threshold / silence_min / silence_pad; envelopes from the analyser's peaks else build.envelope). The test file's AAC sound runs about a frame past each word. tests/test_remove_silence.py.
- Dual viewer (0.267.0): `MainWindow.dual_viewer` (class default False; setting single_viewer, action singleviewer checkable) -> `set_dual_viewer(on)`: `source_box` (`source_label` + `source_viewer`, a second Viewer, safe off, its own drag_data) left of `viewer`. One player: `_shown` gives source frames to `source_viewer` while dual; the other side keeps its last QImage. `Viewer.pressed` (first thing in mousePressEvent) -> show_viewer of the clicked side. `_still(producer, at, length)` (only while the player is stopped: MLT one thread at a time) via `_timeline_still` / `_source_still` when switching modes, after `_rebuild` and after edit_key moves `_tl_pos` while the source is live; `_viewer_titles`. The timeline viewer starts no source drags while dual. tests/test_dual_viewer.py (set_dual_viewer explicitly: the setting carries over between tests).
- Source Tape (0.265.0): `sourcetape.py` (no Qt: `files` (kind file), `layout` -> (media id, tape start, frames) (stills STILL_SECONDS), `project` (copies on v1 / a1; EditError when empty), `at`, `pick(lay, marks, position)` -> (media id, (In, Out) in its frames; the In mark's file, else the playhead's; marks on other files dropped), `tape_frame`). Window `load_tape` (`pool._shown()` files that exist; `self.source` gets media TAPE and `tape` = the layout), `_source_pick` (used by append_selected, edit_key, source_mime), `_source_title` (SOURCE TAPE), match_frame and `_remove` know the tape; CUT page KEYS tape -> `cut_edit(tape)`. tests/test_source_tape.py.
- Invert Polarity (0.264.0): track prop `invert` (project.MIX); build.py `mixer` adds SoX `INVERT` (vol -1) first. Strip parts m / s / inv (thirds), `AudioPage.toggle(id, invert)`; window `track_action(id, invert)` (track menu, checkable). SoX delay (too few input channels) and avfilter.adelay (Unexpected return format) fail in MLT 7.22: no track delay. tests/test_polarity.py (two tracks cancel).
- Sound Library (0.263.0): `soundlib.py` (no Qt: `Library` = <data>/soundlibrary.json (powerbins.data_dir; .part + os.replace) {folders, sounds [{path, name, folder, size}]}; `scan` (os.walk, audio by storage.kind_of, hidden out, natural order; OSError), `add_folder`, `remove_folder`, `rescan` (an unreadable library keeps its list), `search(text, folder)` (every word of `words_of`, LIMIT)). StoragePanel: FOLDERS / SOUNDS keys over a QStackedWidget (`set_mode`), the sound page (search, `libraries` combo, `SoundModel`, `library_wanted` signal, `add_library`, `remove_library`, `rescan`, `choose_sounds`, `add_sounds` -> the `add` signal; a double-click -> `preview`, i.e. MEDIA STORAGE's source viewer path). Window `add_sound_library(folder=None)` (`_ask(sound_folder)`). tests/test_soundlib.py.
- Film Look Creator (0.262.0): fx kind film_look (fade / halation / bloom / grain / vignette / weave); `fx.film_look(clip, e, scale)` = colorlevels r / g / b omin (fade x FILM_FADE) then each of `film_look_parts(e)` (halation, glow as bloom, grain, vignette, shake as weave: FILM_WEAVE, no rotation; left out at 0) through `_static_filters(_One(clip, part))`, so their special services (mask pairs, SHAKE) reach build.py as ever. effects tile film_look. tests/test_fx_film_look.py.
- Latch automation (0.261.0): automation.MODES read / touch / latch; AudioPage `next_auto_mode` (the AUTO key), `fader_end` marks a playing touch `latched` instead of ending it, `latch_follow(position, playing)` (from `shown`; appends the last value per frame played, `_write_touch`; stopped = the write ends and the track rebuilds), `fader_begin` on a latched control carries the same touch on (no new Undo step), `set_auto_mode` ends latched writes when the mode changes. tests/test_latch_automation.py.
- Pan automation (0.260.0): automation.py `KEYS` (fader -> auto_fader, pan -> auto_pan; project.MIX), `RANGES`, `THIN`; `keys` / `active` / `value_at` / `record` take `param`, `any_active`; `pan_spans(track, end)` -> panner stretches (first key held from 0, the last to `end`). build.py `mixer`: one panner per stretch (start / end / in / out; MLT 7.22's panner doesn't animate `start`), to PAN_END. AudioPage `fader_begin(..., param)`, `_touch[target][param]`, `get` / `set_value` for both; Strip pan press / double-click go through it; track menu clear_pan_automation. tests/test_pan_automation.py (the track meter's left / right).
- Automation curves (0.259.0): AudioPage `show_curves` (CURVES key `curves_key`, `set_show_curves`, not saved), `set_auto_keys(track, keys)` ([] = none; after `begin`). AudioTimeline `auto_hit(pos, alt)` -> (point, track, index) | (add, track, frame) (checked before the clips' sound hits), `_auto_drag` (frame clamped between the neighbours, dB from `line_db` on the lane), double-click removes; `paintEvent` draws the curves after the lanes (PINK line, ORANGE squares; dashed TEXT_DIM without keys), the head shows `page.get` + AUTO. tests/test_automation_curves.py.
- Local imports (0.258.0): a function must never import a name its module already imports at the top (Python then treats the name as local to the whole function: other branches fail with UnboundLocalError). `_ask` had QMessageBox (from 0.125.0's Clone Tool) and QLabel / QComboBox / QLineEdit ...: every real question box failed while the tests, which answer through `answers`, passed. tests/test_local_imports.py checks every module and opens the real unsaved / delete_cache boxes (QMessageBox.exec patched).
- Fader automation (0.257.0): `automation.py` (no Qt: track prop `auto_fader` = [[timeline frame, dB]] (in project.MIX, default ()); `keys`, `active`, `value_at` (straight lines, ends held; the static fader without keys), `thin` (THIN_DB), `record(old, base, take, guard)` (the take replaces the keys between its first and last frame; guards keep the old level one frame either side), `level` (MLT volume keys from 0)). build.py `mixer`: the keys replace the static fader's volume filter. AudioPage `auto_mode` (read / touch, never saved; `auto_key`, `set_auto_mode`), `get` (fader = the touched value, else the keys at `win._tl_frame()`), `fader_begin(target, playing=None)` (READ refuses an automated fader; TOUCH stopped without keys = the plain fader; else `_touch[target]` with the old keys), `set_value` records the take (throttled rebuilds), `fader_end` rebuilds; Strip press / release / double-click go through them; `shown` repaints automated strips. Track menu Clear Fader Automation (track_action what clear_automation). tests/test_automation.py (levels on the track meter), tests/test_automation_window.py.
- Text+ Circle (0.256.0): TITLE keys `circle` (project px, 0 = straight) / `circle_angle` (degrees anticlockwise, 90 = top); `titles.circled`, `circle_place(radius, angle, offset)` -> (x, y, clockwise turn; reading runs clockwise round the top), `_circle` (per letter on its line's circle, later lines a line height further in; Write On `chars` and Follower `follow_at` honoured; `dy` = the shadow pass); `layout` gives a circled title the square round it as its block. TITLE_KINDS circle_title (effects TITLES). TitlePanel knobs circle / circle_angle (angle hidden while off). tests/test_title_circle.py.
- Grade keyframes (0.255.0): `gradekeys.py` (no Qt: `props[grade_keys]` = [{at = source frame in src_in units, dynamic, grade = nodes.grade_props}] sorted, `props[grade_key]` = the focus whose grade is the live one (versions.py's scheme); `active` (2+ keys), `in_force(clip, rel)`, `add` (the first also keys frame 0), `remove` (one left = none), `clear`, `follow` (focus to the key in force; output unchanged), `frames`, `describe`, `lanes(clip, head)` -> (grade or None = live, brightness alpha keys in wrapper frames)). build.py `_clip` -> `grade_keyed`: one lane per key (`fill` = the clip's content, `filters(..., lane=True)` = all but opacity / fades / matte, on a copy whose props carry the key's grade), affine transitions over lane 0, then `lane_finish` (opacity, fades, matte) on the wrapper. ColorPage `key_label`, `add_grade_key`, `delete_grade_key`, `clear_grade_keys`, `jump_grade_key`, `follow_grade_key` (from `shown`, no Undo step); Color > Keyframes actions addstatickey Ctrl+[ / adddynamickey Ctrl+] / deletegradekey / prevgradekey / nextgradekey / cleargradekeys. tests/test_grade_keys.py, tests/test_grade_keys_window.py.
- Gamut Mapping (0.254.0): fx kind gamut_map (limit % HSV saturation, knee % of the limit) -> avfilter.lut3d on `fx.gamut_lut` (a 33^3 .cube, gm1 in the key); `gamut_saturation` (unchanged to the knee, then an exponential shoulder towards the limit), `gamut_table` (HSV saturation changed, hue kept, scaled back to Rec. 709 luma); left out at 100 / 100. tests/test_fx_gamut_map.py.
- Letter animation (0.253.0): TITLE keys `follow` (titles.FOLLOW_KINDS) / `follow_frames` / `follow_delay`; `titles.follow_span`, `follow_progress` (eased out, (at + 1 - i x delay) / frames), `follow_steps` -> (frame | None, frames) runs; `_text` hands a `follow_at` look to `_follow` (letter by letter at QFontMetricsF advances on the whole line's layout; opacity, FOLLOW_TRAVEL x line height for rise / drop, scale about the letter's middle for grow). build.py `_clip`: a picture per frame of the arrival, then the whole title (before Write On). TitlePanel LETTERS combo (`follow_box`) + knobs, hidden while off. tests/test_title_follow.py.
- Shape Mask keyframes (0.252.0): `fx.OWN_ANIMATION` (shape_mask's x / y / width / height / angle / softness: `animatable` True); `fx.filters` hands their keys to build.py as the MASK props' `keys` ({setting: [[frame, value, ease]]}), `fx.mask_at(e, rel)`; build.py `mask_filter` writes a window per wrapper frame (`nodes.at_frame` adds tracking) through `nodes.frame_maps` (a numbered PGM sequence, cached by content). tests/test_mask_keys.py.
- Matte modes (0.251.0): COMPOSITE_MODES alpha / inv_alpha / lum / inv_lum (`project.MATTE_MODES`); build.py `matte_filter(mode)` last of the clip's filters (one geq: r = g = b = Rec. 709 luma x alpha / 255, or alpha, or 255 minus either; a 255) and `composite` lays such a clip with cairoblend multiply. tests/test_matte_modes.py.
- Effect keyframes (0.250.0): an effect setting's keys live in the clip's `keys` as `fx<index>.<setting>` (`keys.effect_key` / `effect_name` / `effect_keys` / `all_params`; `value_at` falls back to the effect's value, the last key removed sets it). `fx.animatable(kind, setting)` (cached: numbers only on real MLT / FFmpeg filters, the same filters at every value, not whole-number options, not NOT_ANIMATED (measured)); `fx.filters(clip, scale, head)` runs keyed effects through `_animated` (MLT keyframe strings from the wrapper's head: one key per stretch with the ease's op when the numbers follow the setting in a straight line, else per frame) and the rest through `_static_filters` on a one-effect `_One` view; `remove` / `move` renumber the keys (`_renumber_keys`). FxPanel: Knob keys on animatable settings, signals key / key_step, `show_at(clip, rel)` from Inspector.update_values; window `fx_key`, `_fx_change` keys an animated setting at the playhead (`project.set_value`), `jump_key` uses `all_params`; timeline `key_rows` adds a row per keyed setting; edits `_group_params` gives Effects its keyed settings in Paste / Remove Attributes. tests/test_fx_keys.py (every keyable setting rendered against the value set by hand), tests/test_fx_keys_window.py.
- Track Shape Mask (0.249.0): a shape_mask effect's `track` = [[clip frame, dx, dy], ...] (`fx.mask_track` normalises, `mask_window` carries it, `first_mask`, `set_mask_track(p, id, index, points, replace)`, `clear_mask_track`; EditError). build.py `mask_filter(e, clip, head)`: tracked = `nodes.track_maps` at the project size from the wrapper's head (TRACK_TAIL). Window Timeline > Track Shape Mask (trackmask) -> `track_mask` (`_mask_clip`: the first chosen video clip with one; run_job on a copy holding only that clip with only retime / scaling props, ungraded; tracker.track forward and back from the playhead, base nodes.track_offset), Clear Shape Mask Tracking (clearmasktrack). tests/test_mask_tracking.py (the moving square).
- Shape Mask (0.248.0): fx kind shape_mask (shape 0 ellipse / 1 rectangle, x / y % from the middle with Y up, width / height % of the frame height, angle anticlockwise, softness, invert) -> (`fx.MASK`, params); `fx.mask_window(e, aspect)` = a nodes window (circle / linear, soft = softness x MASK_SOFT frame heights); build.py `mask_filter` = MLT `shape` on `nodes.map_file` at the project's shape, before the transform. tests/test_fx_shape_mask.py.
- Shapes (0.247.0): TITLE keys `shape` (empty | rect | ellipse; `titles.SHAPES`), `shape_w` / `shape_h` (project px); TITLE_KINDS rectangle (corner 0) / ellipse in effects GENERATORS. `titles.shape_rect` (size and tx / ty scaled like text), `titles.shape` (fill = color, a QPen stroke centred on the edge, drawRoundedRect by corner or drawEllipse), drawn in render after the pattern / card unless a scroll. TitlePanel SHAPE label + shape_w / shape_h knobs, shown only for shapes. tests/test_shapes.py.
- Match Move (0.246.0): `matchmove.py` (no Qt, no MLT: `pick(p, ids, frame)` -> (follower = the chosen clip on the highest video track, tracked = a chosen clip under it at the playhead, else the topmost visible enabled video clip below; EditError), `overlap`, `spot` (the follower's middle in frame fractions, y down), `window` (a PATCH-sized rectangle for tracker.track), `keys_from(follower, {timeline frame: (dx, dy)}, at, W, H)` (x / y keys per tracked frame from the value at the playhead, Y up; keys outside the span kept)). Window Timeline > Match Move (matchmove) -> `match_move`: run_job, its own Engine at tracker.WIDTH, the snapshot with the follower disabled, built ungraded (build.ALL), tracker.track forward to the overlap's end and back to its start, one edit Match move. tests/test_match_move.py (test_window_tracking's moving square).
- Animated titles (0.245.0): `titleanim.py` (no Qt, no MLT: TITLE keys anim_in / anim_out (KINDS, directions of travel; Out carries on the In's way) and anim_in_frames / anim_out_frames; `frames_of` (In first, Out in what is left, a resting frame kept), `offset` (dx, dy frame shares, scale, opacity at the far end), `keys` = the affine rect keys (IN_OP ease out, OUT_OP ease in; None when nothing moves), `alpha` = brightness alpha keys on the same frames (the affine rect's opacity does nothing to a see-through picture), `at` for tests). build.py `title_filters` adds both after the fades. titles.`_name` leaves TIMING keys out (one picture whatever the timing). TITLE_KINDS slide_lower / rise_title / pop_title (effects TITLES tab); blade pops anim_in on the right half and anim_out on the left. TitlePanel ANIMATION (`anim_boxes` combos, length knobs hidden while none). tests/test_title_anim.py.
- Cut page (0.244.0): `cut_page.py` (window attribute `cut_page`: `cut` is the Ctrl+X method; `CutTimeline(TimelineView)` kind overview (fit to the whole length) / detail (DETAIL_PPF, `centre` keeps the playhead in the middle), selection shared through `edit_tl` as AudioTimeline; `CutPage` (pool_slot, viewer_slot, KEYS row -> `win.cut_edit(how)`, overview, detail; `timelines()`, `rebuilt()`, `shown(position)`)); PAGES (cut, CUT, Shift+3) first, stack index 4; `show_page` moves the pool_frame into `cut.pool_slot` (back with `edit_top.insertWidget(0, ...)`) and lets the source viewer show on CUT. `edits.nearest_edit(p, frame)` (0 and the cuts on unlocked video / audio tracks; a tie goes earlier); window `cut_edit` (smart = playhead to the nearest edit, then edit_key insert; append = append_selected). The import key is in `MediaPool.tools` (no longer in the tab row). tests/test_cut_page.py.
- Text-based editing (0.243.0): `transcripts.py` (no Qt: `project.transcripts` = {media id: {model, language, words [[start s, end s, text]]}} in to_dict (Undo, the file; poolclean drops it), `store` from transcribe Segments, `paragraphs` (PARAGRAPH_GAP / PARAGRAPH_WORDS), `layout` -> text + per-word character spans, `word_at`, `words_in`, `frames` (floor start, ceil end - 1, inside the file), `word_at_frame`, `search` (casefold, punctuation off, last word a prefix)). `transcript_panel.TranscriptPanel` (left tab TRANSCRIPT, labelled TEXT so five fit; QPlainTextEdit objectName transcript = Inter; signals seek / chosen / transcribe / insert / append; `select_words`, `click_word`, `follow` underline, ExtraSelections for hits). Window `_transcript_media` (source file, else the pool's first), `show_transcript`, `_transcript_seek` / `_transcript_chosen` (load_source, then the source's marks), `transcribe_media(ids)` (`_ask(transcribe)` = SubtitlesDialog(subtitles=False); `eng.media(path)` + read_sound per file on run_job; one edit Transcribe), `clear_transcripts`; `_shown` follows the spoken word; pool menu AUDIO TRANSCRIPTION (transcribe / show_transcript / clear_transcript). tests/test_transcripts.py.
- Create Subtitles from Audio (0.242.0): `transcribe.py` (no Qt): `read_sound` (a producer's frames as 16 kHz mono float32 through MLT), `load` (faster-whisper's WhisperModel, cuda float16 then cpu int8, download_root `model_folder()` = PR7VE_WHISPER else <data>/Whisper; cached per run), `transcribe(samples, model, language, backend=)` (word_timestamps, vad_filter; `backend` = a stand-in in tests), `captions` (words grouped until a line limit, a pause over 1 s or a sentence end; MIN_CAPTION, gap, offset), `downloaded`. Window `create_subtitles` (Timeline menu subtitlesfromaudio; `_ask(create_subtitles)` = `transcribe_dialog.SubtitlesDialog`; settings whisper_model / transcribe_language / subtitle_chars / _lines / _gap; `run_job`, then `subtitles.import_srt` in one edit; `MainWindow.transcriber` stands in for the model). Spec: collect_data_files(faster_whisper) (Silero VAD), collect_dynamic_libs(ctranslate2). Hugging Face is blocked in the cloud session: tests/test_transcribe.py uses a stand-in, Windows CI (PR7VE_LIVE_WHISPER) downloads and runs tiny.
- Hardware decoding (0.241.0): `hwdecode.py` (no Qt): `resource(path, method)` = MLT avformat's escaped query string <path> backslash ?hwaccel=cuda (only read when the producer is made; setting the property later does nothing), `candidates` (auto: cuda, then d3d11va on Windows), `works` (a probe process `--probe-decoder NAME` / `python -m pr7ve.hwdecode NAME`; yes only with exit 0 AND MLT's info line SUCCESS, since a failed device decodes in software anyway; PR7VE_NO_HW_PROBE in conftest), `method`. `mlt.Engine.hwaccel` -> build.py `hw_for` (video files' picture producers, source and timewarp; key + (hw, method)); deliver `Queue.hwaccel` -> `Job.hwaccel` -> the render's Engine. Window: Playback > Hardware Decoding `hwdecode_<mode>` -> `set_hw_decode` (setting `hw_decode`; the probe on a thread, `_hw_news` -> `_hw_found` releases files and rebuilds when the method changes). tests/test_hw_decode.py.
- Mirrors (0.240.0): fx kind "mirrors" (angle / x / y) -> `fx.mirrors`: one geq in RGB mode, r / g / b and alpha sampled at the reflection of pixels behind the line (`mirrors_point` is the same rule in Python: line through the middle + Position (% , Y up), normal at Angle anticlockwise from pointing right). tests/test_fx_mirrors.py.
- HSL Keyer (0.239.0): fx kind "hsl_key" (hue / width / sat_low / lum_low / lum_high / softness / invert) -> `fx.hsl_key`: one geq in RGB mode, colours kept, `av.a` = `hsl_key_expr` (hue from atan2(sqrt 3 (g - b), 2r - g - b) in degrees, distance round the wheel, HSV saturation, Rec. 709 luma; each edge faded over Softness x HSL_SOFT; inside = alpha 0, Invert the other way). tests/test_fx_hsl_key.py (over a pearl track).
- Color Stabilizer (0.238.0): fx kind "color_stab" (strength / smooth / brightness 0|1) -> (`fx.COLOR_STAB`, params); `colorstab.py` (no Qt: `colours` = mean R / G / B per frame at deflicker.SIZE through MLT, `cached` per path + size + mtime + fps, `gains` (each channel's running mean / own, clamped to GAIN, DARK left; brightness off = scaled back to the frame's luma), `keys`); build.py `color_stab_filter` = MLT's `lift_gamma_gain` (plus module; its gain is a plain multiply) with gain_r / _g / _b keyed per frame, `deflicker.source_frames` for retimed clips. tests/test_fx_color_stab.py.
- Video Collage (0.237.0): fx kind "collage" (columns / rows / column / row / gap %) -> (`fx.COLLAGE`, params) when `fx.collage` isn't [] (one cell, no gap); `collage_cell` = (x, y, w, h) % of the frame; build.py `collage_filters` = affine (see-through background, distort 0, fill 1: MLT covers the rect keeping the aspect, spilling past a tall cell) + `shape` with `nodes.crop_window` of the cell (map at the project's size) cutting the spill. tests/test_fx_collage.py.
- Chromatic Aberration Removal (0.236.0): fx kind "ca_removal" (red / blue, -5..5 %) -> `fx.ca_removal`: one geq in RGB mode, r / b sampled at W/2 + (X - W/2) k (k = 1 + value / 100: positive pulls a too-large channel in), g and alpha kept; [] when both are 0. tests/test_fx_ca_removal.py (a picture drawn with the fault).
- Motion Trails (0.235.0): fx kind "motion_trails" (length / strength) is no filter: `fx.trails(clip)` -> [(frames back, opacity)] (up to TRAIL_COPIES, oldest first; [] = off) and build.py `trailed` = black + one lane per copy (the source shifted back, frame 0 held before its start) + the clip, each laid with frei0r.cairoblend lighten at its opacity (EngineMissing -> plain + a problem). FFmpeg's lagfun keeps its last frames, so a seek showed a wrong trail. Files / subclips, not stills. tests/test_fx_motion_trails.py.
- Dehaze (0.234.0): fx kind "dehaze" (strength / haze) -> `fx.dehaze`: one geq in RGB mode (`av.r` / `av.g` /
  `av.b` read r() / g() / b()): the dark channel prior per pixel, A = haze x 255, t = max(DEHAZE_T, 1 - strength x
  DEHAZE_MAX x min(r, g, b) / A), out = (I - A (1 - t)) / t; alpha kept. A dull dark grey also darkens (its dark
  channel isn't 0): the method's nature. tests/test_fx_dehaze.py.
- Edge Detect (0.233.0): fx kind "edge_detect" (strength / threshold / blend) -> `fx.edge_detect`: one geq with
  `edge_expr` (3 x 3 Sobel of the luma / 4, minus threshold x EDGE_FLOOR, x strength x EDGE_GAIN, video range),
  cb / cr "128" (lum_expr alone runs on the chroma planes too), `av.a` alpha(X,Y); Blend = (`fx.MIX`, amount 1 -
  blend). FFmpeg's edgedetect / sobel stay unused (wrong planes through MLT 7.22). tests/test_fx_edge_detect.py.
- JPEG Damage (0.232.0): fx kind "jpeg_damage" (quality / block) -> `fx.jpeg_damage`: damage = 1 - quality / 100;
  (`fx.MIX`, {pixelize block x scale}, amount damage) then `avfilter.lutyuv` y / u / v quantised in steps of
  1 + damage x JPEG_STEPS (lutyuv forces YUV, so the planes are known; pixelize's `planes` acts on whatever MLT hands
  it: not used). tests/test_fx_jpeg_damage.py (steps only on the block grid).
- Watercolor (0.231.0): fx kind "watercolor" (brush / wash / pale / paper) -> `fx.watercolor`: `avfilter.median`
  (radius brush x scale), `avfilter.bilateral` (sigmaS wash x scale, sigmaR WATER_RANGE), `avfilter.colorlevels`
  (r / g / b omin = pale x WATER_PALE), `avfilter.noise` alls paper x WATER_PAPER with allf "u" only (no "t": one
  pattern on every frame); each left out at 0. tests/test_fx_watercolor.py.
- Four Color Gradient (0.230.0): TITLE_KINDS "four_color" (pattern "four_color"; corners card = top left, card_end =
  top right, card_bl / card_br below); `titles.four_color` = a numpy bilinear mix per pixel (corner pixels exact; not
  a scaled 2 x 2 picture, which pins the colours a quarter in), `pattern` draws it; CACHE_VERSION 6. TitlePanel
  `corners_row` (card_bl / card_br Swatches, pick keys), `card_label` / `end_label` renamed TOP LEFT / TOP RIGHT, the
  Angle knob hidden. tests/test_generators.py.
- Dead Pixel Fixer (0.229.0): fx kind "dead_pixel" (threshold % of full scale) -> one `avfilter.geq`
  (`fx.dead_pixel_expr`: outside the 8 neighbours' max / min by the threshold -> their mean, else p(X,Y); the same on
  every plane; `av.a` via alpha_of). tests/test_fx_dead_pixel.py (a gradient, an edge and a 1 px line kept).
- Aperture Diffraction (0.228.0): fx kind "aperture" (threshold / brightness / length / blades / rotation) ->
  (`fx.APERTURE`, params); build.py calls `fx.aperture(props, engine height)` = one mask pair: bright pass (glow_levels),
  geq `aperture_expr` (max over `aperture_arms` (n even: n / 2 lines, odd: n) of APERTURE_STEPS samples both ways out
  to length x APERTURE_REACH frame heights, faded (1 - i / (steps + 1))^2; offsets x H (x SW / SH)), gblur
  `aperture_sigma` (APERTURE_JOIN of the gap between samples: joins them into a streak), colorlevels, cairoblend
  screen. tests/test_fx_aperture.py.
- Lens Reflections (0.227.0): fx kind "lens_reflections" (threshold / brightness / softness) -> `fx.lens_reflections`:
  ONE mask pair (mask_start colorlevels `glow_levels(threshold, 100)`; geq lum = max over REFLECT_GHOSTS of the bright
  pass mirrored through the centre at that scale, `av.a` 255; gblur REFLECT_SIGMA x softness; colorlevels for
  Brightness; mask_apply cairoblend screen). max(), never sums (geq runs on every plane). tests/test_fx_lens_reflections.py.
- Beauty (0.226.0): fx kind "beauty" (amount / smoothing / threshold) -> (`fx.MIX`, {filters, amount}); build.py
  `mix_filters` = a mask pair whose inner filters (`avfilter.bilateral` sigmaS smoothing x scale, sigmaR threshold /
  100, planes 7) are then given alpha = Amount by a geq (lum p(X,Y)), mask_apply affine: the filtered picture laid over
  the kept one at Amount. `fx.MIX` is the general "filters mixed in at an amount" wrapper. tests/test_fx_beauty.py.
- Stacked mask pairs (0.225.0): MLT's mask_apply returns its picture through `mlt_frame_set_image` without the frame's
  format and defaults `mlt_image_format` to "rgba", so a second pair on one producer read the first's result wrongly (a
  cairoblend Screen laid the plain picture over itself). `mlt.Producer.attach` counts mask_apply filters (`masks`) and
  sets STACKED_MASK_FORMAT "yuv422" from the second on (rgb gave white; the first pair keeps "rgba", bit-identical).
  tests/test_fx_stacked_masks.py.
- Soften & Sharpen (0.224.0): fx kind "soften_sharpen" (small / medium / large, -100..100) -> `fx.soften_sharpen`:
  one `avfilter.unsharp` per non-zero size, largest first, matrix SS_SIZES project px x scale (odd, 3..UNSHARP_MAX),
  amount SS_AMOUNT x v / 100 (negative = unsharp's blur). tests/test_fx_soften_sharpen.py.
- Chromatic Adaptation (0.223.0): fx kind "chromatic" (source / target K, strength %) -> `avfilter.lut3d` on
  `fx.adaptation_lut` (a 33^3 .cube in `grade.lut_folder`, "ca1" in the key): `kelvin_xy` (Kim et al.'s Planckian fit),
  `adaptation` (Rec. 709 -> XYZ, Bradford between the two whites (Y = 1), back; mixed with the identity by Strength),
  `adaptation_table` (CA_GAMMA 2.4 undone, matrix, clipped, re-encoded); left out at equal temperatures or Strength 0.
  tests/test_fx_chromatic.py.
- Ring Modulator (0.222.0): audio fx kind "ring" (frequency Hz / mix %) -> `avfilter.aeval` exprs
  `val(ch)*(dry + wet*sin(2*PI*f*t))`, channel_layout same (t runs on across frames and seeks); left out at mix 0.
  A prototype that wraps `fx.audio_filters` must add its trial filter to clips only: the track's mixer calls it too.
  tests/test_audio_ring.py.
- Multiband Compressor (0.221.0): audio fx kind "multiband" (low / mid / high threshold dB, ratio, low_cross /
  high_cross Hz) -> `avfilter.mcompand` with `fx.multiband_args` (per band "attack,decay knee -90/-90,T/T,0/top
  crossover", " | " between; MB_ATTACK 1 ms as Vocal Channel; the last band's crossover MB_TOP); left out at ratio 1 or
  every threshold 0. Tests measure RMS (each MLT frame's first moments pass before the attack). tests/test_audio_multiband.py.
- Patch Replacer (0.220.0): fx kind "patch" (x / y target, size, src_x / src_y, softness; % of the frame, Y up) ->
  one geq `fx.patch_expr` (inside the disc the sample moved by source - target, weight clipped over Softness x the
  radius; plane-relative via SW / SH) with `fx.alpha_of` (regex: only p( samples become alpha(; use it for every geq
  alpha). tests/test_fx_patch_replacer.py.
- Vibrato (0.219.0): audio fx kind "vibrato" (rate Hz / depth %) -> `avfilter.vibrato` f / d = depth / 100; left
  out at depth 0. tests/test_audio_vibrato.py (energy leaves the narrow band round a 440 Hz tone, loudness kept).
- Soft Clipper (0.218.0): audio fx kind "soft_clip" (threshold / output dB) -> `avfilter.asoftclip` type tanh,
  threshold 10^(dB / 20) (low levels pass), then MLT `volume` level = output when not 0 (asoftclip's own `output` also
  changes how hard it clips). tests/test_audio_soft_clip.py (peaks, the 3rd harmonic, a quiet tone).
- Deflicker (0.217.0): fx kind "deflicker" (strength / smooth) -> (`fx.DEFLICKER`, params); `deflicker.py` (no Qt:
  `brightness` = mean Rec. 709 luma per frame read at SIZE through MLT, `cached` per path + size + mtime + fps,
  `clip_means` (retimed clips read their source frames), `gains` (running mean / own, clamped to GAIN, Strength of the
  way, DARK frames left), `level` keys); build.py `deflicker_filter` = MLT `brightness` level keyed per frame (files /
  subclips with video; None for stills). FFmpeg's deflicker fails through MLT 7.22. tests/test_fx_deflicker.py.
- Film Damage (0.216.0): fx kind "film_damage" (scratches / dust / age / softness) -> gblur (DAMAGE_SIGMA x scale),
  `avfilter.colorchannelmixer` (`fx.aged`: mixed towards SEPIA), then (`fx.DAMAGE`, params) -> build.py
  `damage_filters`: per kind a mask pair (colorlevels omin 1 = white for scratches, omax 0 = black for dust; geq `av.a`
  = `fx.damage_alpha`: hashes of floor(T x DAMAGE_RATE) so a frame repeats on a seek; never geq colour sums, which
  differ between RGB and YUV frames). tests/test_fx_film_damage.py.
- Sharpen Edges (0.215.0): fx kind "sharpen_edges" (amount / radius / threshold) -> (`fx.EDGES`, params); build.py
  `edge_filters` = mask_start (brightness 1: the picture kept) + `avfilter.unsharp` (`fx.unsharp`, Sharpen's) + geq
  (lum p(X,Y), `av.a` = `fx.edge_alpha`: the sharpened luma's slope EDGE_STEP px each way (at 540 lines) minus
  Threshold x EDGE_LEVELS, x EDGE_RAMP) + mask_apply (`Timeline.mask_apply(clip)`). tests/test_fx_sharpen_edges.py.
- Alpha Matte Shrink and Grow (0.214.0): fx kind "matte" (amount -100..100) -> `avfilter.geq` with lum p(X,Y) and
  `av.a` = `fx.matte_alpha` (min (shrink) / max (grow) of alpha over 17 taps out to MATTE_REACH x |amount| / 100 frame
  heights; the alpha plane is full size). A keyer's alpha reaches the next geq through MLT. tests/test_fx_matte.py.
- Lens Blur (0.213.0): fx kind "lens_blur" (radius) -> (`fx.LENS`, params); build.py `lens_filters` = a small
  `avfilter.gblur` (sigma LENS_FILL x the disc's radius: fills between the samples) then geq `fx.lens_expr` (the mean
  over `lens_points`: the middle + LENS_RINGS rings out to LENS_REACH x Radius / 100 frame heights; offsets x H x SW /
  SH so the smaller colour planes move alike; alpha averaged too). tests/test_fx_lens_blur.py (a point's flat disc
  against the Gaussian Blur's peak).
- Drop Shadow (0.212.0): fx kind "drop_shadow" (strength / distance / angle / softness) -> (`fx.SHADOW`, params);
  build.py keeps it aside in the fx loop and `shadow_filters` runs it after the transform's affine (before opacity
  and fades): mask_start (brightness 1 = the picture kept) + one geq (black; alpha = `fx.shadow_alpha`: the picture's
  alpha moved by `shadow_offset` (frame heights, SHADOW_REACH) and averaged over `shadow_points` (the middle + two
  rings, SHADOW_SOFT), x Strength, x (1 - its own alpha)) + mask_apply: the shadow over the kept picture shows only
  round it. No gblur: it would blur the cut-out too. tests/test_fx_drop_shadow.py.
- Blanking Fill (0.211.0): fx kind "blanking_fill" (blur / brightness) -> (`fx.BLANK_FILL`, params) on a Fit file /
  subclip with bars (`fx.fill_bars`, `Timeline.blank_fill`); `stretch_for` then gives it the stretched producer and
  `blank_fill_filters` = one geq (inside the box: the fit sample; outside: the cover sample) + a mask pair (gblur,
  colorlevels, a 1 px-inset inverted `shape`). Mask pairs on a stretched producer need `transition.distort` 1 on
  mask_apply (`Timeline.mask_apply(clip)`; not for Fill: wrong there). tests/test_fx_blanking_fill.py,
  test_fx_tilt_shift.py::test_blurs_in_every_scaling_mode.
- Kaleidoscope (0.210.0): fx kind "kaleidoscope" (segments / angle / x / y) in `fx.WARPS`; `fx.kaleidoscope_angle`
  (folded into the first wedge, mirrored about its middle) is the rule, `_kaleidoscope` the same sum as a geq
  expression (atan2 kept positive for floor). Effects tiles: `preview` draws through `_draw_preview` and shows a
  plain tile on any error (an open QPainter on a dropped image segfaults); never name a local `r` (the tile's rect) or
  import inside `fx_picture` (a local import makes the name local to the whole function).
  tests/test_fx_kaleidoscope.py, tests/test_effect_tiles.py (every tile draws).
- Bounce Mix to Track (0.209.0): `bounce.py` (no Qt: `candidates` (audio tracks with playing clips), `job` (a copy
  with only the chosen tracks soloed, wav / pcm, In..Out when both set, as `deliver.stem_jobs`; refused with a compound
  open), `name_for` "<timeline> Bounce <n>", `place` (new audio track at the render's first frame, mutes = hidden)).
  Window `bounce_mix` (`_ask("bounce", {tracks [(id, name, ticked)], folder, mute})`, settings bounce_mute /
  bounce_folder) on `run_job`; an edit to the audio tracks meanwhile -> media pool only. tests/test_bounce.py.
- Color Compressor (0.208.0): fx kind "color_compressor" (hue / range / strength) -> `avfilter.lut3d` (tetrahedral)
  on `fx.compressor_lut(e)` (a 33^3 .cube in `grade.lut_folder`, kept by the settings, "cc2" in the key);
  `compressor_table`: HSV hue distance in turns, weight 1 in the inner half of Range then a raised cosine,
  `grade.rotate_hue` (luma kept), greys skipped. tests/test_fx_color_compressor.py.
- Pencil Sketch (0.207.0): fx kind "pencil" (lines / smooth) -> `avfilter.colorchannelmixer` to grey, `avfilter.gblur`
  (smooth / 100 x PENCIL_SIGMA x scale), `avfilter.kirsch` (scale from PENCIL_SCALE, planes 7), `avfilter.negate`.
  Grey first, as Emboss: Kirsch on MLT's colour planes gives tinted lines. tests/test_fx_pencil.py.
- Abstraction (0.206.0): fx kind "abstraction" (smooth / colors) -> `avfilter.median` (radius = smooth x scale,
  MEDIAN_MAX; left out under 1) then `avfilter.elbg` (codebook_length, **seed 1**: elbg's random start made a still
  shot shimmer otherwise; pal8 0). tests/test_fx_abstraction.py.
- Vocal Channel (0.205.0): audio fx kind "vocal" (low_cut / warmth / presence / compress) -> SoX `highpass`, two
  `equalizer` bells (VOCAL_WARMTH_HZ / VOCAL_PRESENCE_HZ, 1q) and `avfilter.acompressor` (VOCAL_THRESHOLD, ratio up to
  VOCAL_RATIO, **attack 1 ms: slower attacks barely act through MLT** (the compressor seems to start afresh each frame));
  each left out at its neutral value. tests/test_audio_vocal.py.
- Dialogue Leveler (0.204.0): audio fx kind "leveler" (target / boost / cut / floor / smooth) -> (`fx.LEVELER`,
  params); `leveler.py` (no Qt: `loudness` per clip frame from the file's peaks x `audio.level_at`, `gains` (WINDOW_S
  average, clamped, 0 under the floor, smoothed), `level` keys from the clip's playlist start, `curve`); build.py
  `leveler_level` (peaks / `cached_envelope`) -> a `volume` in the clip's Fairlight FX; track FX refuse it (fx
  `_video_clip`) and build.py skips it there. dynaudnorm / speechnorm fail through MLT 7.22. tests/test_audio_leveler.py.
- Highlight modes (0.203.0): `color_page.HIGHLIGHT_MODES` (color / bw / difference, setting `highlight_mode`),
  `highlight_mode()`, `set_highlight_mode` (switches Highlight on), `highlighted(img, before)` (difference = |after -
  before| x DIFF_GAIN, needs no key; before from `compose` or `before_image()`); Color > Highlight Mode actions
  `highlightmode_<key>` checked in `_sync`. tests/test_highlight_modes.py.
- Outside Node (0.202.0): an extra node's `"outside": True`; `nodes.chain` gives it `outside_key(the node before)`
  (window or qualifier with invert flipped; a source with both keeps its window only); `add_outside` (refused with no
  key, with both, on parallel nodes), `is_outside` (set_window / set_qualifier refuse it), `delete_node(0)` keeps the
  key an outside node 02 showed. NodeStrip items[5] -> OUTSIDE; ColorPage `add_outside`; window `alt_o` (one QAction
  "clearout": COLOR -> outside node, else Clear Out), Color menu "addoutside", node menu "outside".
  tests/test_outside_node.py.
- Lens Flare (0.201.0): fx kind "lens_flare" (x / y as `_spin_zoom`, size, brightness) -> (`fx.OVERLAY`, params);
  `overlays.lens_flare` (numpy RGBA: core FLARE_CORE + halo FLARE_HALO round the light, FLARE_GHOSTS discs on the line
  light -> centre -> beyond), `overlays.DRAW` by `e["kind"]` (grid / lens_flare; VERSION 2); the tile is the real
  drawing. tests/test_fx_lens_flare.py.
- WebM (0.200.0): FORMATS "webm", VIDEO "vp9" (`libvpx-vp9`: crf quality + 13 with b 0, deadline good, cpu-used 4,
  row-mt; in RATE_ENCODERS), AUDIO "opus" (`libopus` 192k; MLT's own frame_duration makes libopus warn and keep 20 ms);
  TAKES webm = vp9 / av1 + opus / none, mkv takes them too. tests/test_deliver_webm.py (frames against the timeline's).
- Analog Damage (0.199.0): fx kind "analog" (noise / bleed / soften / lines) -> `fx.analog`: avgblur sizeX (sizeY 1),
  rgbashift rh, noise (ANALOG_NOISE), drawgrid via `scanlines` (ANALOG_LINE_GAP / _STRENGTH); each left out at 0.
  tests/test_fx_analog.py.
- Gamut Limiter (0.198.0): fx kind "gamut_limit" (low / high / saturation %) -> `avfilter.lutyuv` with
  `fx.gamut_exprs` (Y clipped in 16 + 219 x %, U / V within 128 +- 112 x %). tests/test_fx_gamut_limit.py.
- Limiter (0.197.0): audio fx kind "limiter" (ceiling / gain / release) -> `avfilter.alimiter` (limit, level_in,
  level 0 as MAIN's); tile in effects.audio_picture. tests/test_audio_limiter.py (peaks of a -6 dBFS tone).
- Shared Nodes (0.196.0): `shared.py` (no Qt): an extra node's `"shared": sid` ("sn<n>"); `make` (not node 01),
  `add` (a copy after a node; once per clip), `unshare`, `listing` / `users` (open timeline, compounds, stack);
  `Project.set_props` with "nodes" calls `propagate` (SYNC_KEYS grade / window / qualifier / label; "on" and
  "parallel" stay per clip). `nodes.chain` carries "shared"; NodeStrip items[4] -> SHARED. ColorPage `share_node` /
  `unshare_node` / `add_shared_node` (`_ask("shared_node", [(sid, label)])`); actions addshared / sharenode, node
  menu share / unshare. tests/test_shared_nodes.py.
- Prism Blur (0.195.0): fx kind "prism_blur" (blur / spread / angle) -> `fx.prism_blur` = `avfilter.rgbashift` (red
  +(dx, dy), blue -(dx, dy) along the angle, Y down) then `avfilter.gblur` (PRISM_SIGMA). tests/test_fx_prism_blur.py.
- False Color (0.194.0): `falsecolor.py` (no Qt: BANDS of Rec. 709 luma in family colours, `apply`, `band_of`);
  window `false_color` (class default False; View "falsecolor"), `set_false_color` (re-shows the frame),
  `_viewer_picture` in both `_shown` branches **after** `_scopes_follow` (the scopes see the picture). tests/test_false_color.py.
- Video Scopes (0.193.0): `scopes_window.ScopesWindow` (color_page.Scopes, MODES keys, setting `video_scopes_mode`,
  PLAYING_GAP throttle); window `toggle_scopes` (Workspace "videoscopes", Ctrl+Shift+W, checkable), `_scopes_follow` from
  both branches of `_shown` (after COLOR's `shown`). tests/test_video_scopes.py.
- Grid (0.192.0): fx kind "grid" -> (`fx.OVERLAY`, params); `overlays.py` (no Qt: numpy-drawn RGBA at the engine's
  size, `write_png` with zlib, cached by content in PR7VE_LUMAS / temp) and build.py lays it on with MLT's `watermark`
  (`composite.distort` 1). MLT composites in 4:2:2: thin lines' colour smears across pixel pairs (tests use 4 px lines).
  tests/test_fx_grid.py.
- Contrast Pop (0.191.0): fx kind "contrast_pop" (amount / size) = `avfilter.unsharp` (`pop_size`, POP_AMOUNT).
  **FFmpeg's unsharp refuses (x / 2 + y / 2) * 2 > 25 (a square over 13) and MLT then plays the clip without the
  filter**: every unsharp size is capped at `grade.UNSHARP_MAX` (Midtone Detail had 23 and did nothing above ~430 lines
  until then). tests/test_fx_contrast_pop.py renders at 1080p.
- Light Rays (0.190.0): fx kind "light_rays" (threshold / length / brightness / x / y); `fx.light_rays` = Glow's mask
  pair: mask_start (glow_levels bright pass), geq `_spin_zoom(reach=length x RAYS_REACH)` (each pixel averages towards
  the centre), **brightness through colorlevels, never inside geq** (geq's expression runs on every plane: scaling U / V
  turned grey magenta), mask_apply Screen. tests/test_fx_light_rays.py.
- Zoom / Radial Blur (0.189.0): fx kinds "zoom_blur" (amount / x / y) and "radial_blur" (angle / x / y) in `fx.WARPS`;
  `_spin_zoom` = the mean of BLUR_SAMPLES p() points scaled towards the centre (up to ZOOM_REACH x amount) or turned
  +-angle about it; the geq pair averages alpha alike. tests/test_fx_warp.py (`soft` counts part-grey pixels).
- Insert Gap (0.188.0): `edits.insert_gap(p, at, length)` = `make_room` on `ripple_ids()` (EditError: length < 1, no
  track ripples); window `insert_gap` (Timeline menu "insertgap", no key; `_ask("gap_duration", {frames, fps})` ->
  frames; setting `gap_frames`). tests/test_insert_gap.py.
- Vortex / Dent (0.187.0): fx kinds "vortex" (angle / size / x / y) and "dent" (amount / size / x / y); `fx.WARPS`,
  `_circle_warp` (inside radius Size (height share): Vortex turns by angle (1 - r / R)^2, Dent samples r_src = R (r /
  R)^(2^(amount / 100)); outside untouched) through `warp_expr` -> the same geq pair. tests/test_fx_warp.py.
- Keyframe curve editor (0.186.0): `keys.CURVE_LIMITS` (the inspector's ranges), `dragged_value(param, start, dy,
  fine)` (1/CURVE_STEPS of the range a px, up = more), `set_key_value`; `Project.set_key_value` (EditError). Timeline key
  drag dict has `axis` (None until KEY_AXIS_PX, then "value" for one-value rows else "frame"), `start` / `value` /
  `pointer`; release "value" -> edit "Keyframe value"; `_key_lane` draws the held key at the pointer with `key_text`.
  tests/test_keys_window.py::test_curve_editor_drags_a_key_up_and_down.
- Waviness / Ripples (0.185.0): fx kinds "waviness" (amount / wavelength / speed / angle) and "ripples" (amount /
  wavelength / speed / x / y); `fx.warp_expr(e)` = an FFmpeg `geq` expression in frame shares (SW / SH give the picture's
  size from any plane, T = seconds, WAVE_MOVE / RIPPLE_MOVE); filters `avfilter.geq` with `av.lum_expr` and **`av.a`
  (alpha) moved alike: without it the timeline gets a see-through (black) clip**. geq's options are r / g / b / a or
  red_expr ..., never r_expr / a_expr. tests/test_fx_warp.py (a straight edge bent).
- Submix busses (0.184.0): `busses.py` (no Qt: `project.busses` = [{id "bus<n>", name, level dB, mute}], an audio
  track's `props["bus"]`; `add` / `change` / `remove` (routing cleared in the open timeline, compounds and stack) /
  `route` / `of` ("" = MAIN) / `members` / `replace` (Bus Format's answer)). build.py `bus_filters(track)` in `mixer`
  after the track's audiolevel (not nested): a volume per member track (planting one on a bus track had no effect in
  MLT 7.22). Window: track head menu Bus submenu (`bus_main` / `bus_<id>` / `bus_new` -> `route_to_bus`), Timeline >
  Bus Format… ("busformat") -> `_ask("bus_format")` = `bus_dialog.BusDialog`. tests/test_busses.py.
- Halation (0.183.0): fx kind "halation" (threshold / spread / amount / hue 0..60); `fx.halation_levels` = Glow's bright
  pass with per-channel omax (red 1, green hue / 60, blue 0), `fx.halation` = the same mask_start / gblur / cairoblend
  Screen pair as Glow. tests/test_fx_halation.py (white light, red fringe).
- Zoom transition (0.182.0): transitions.KINDS "zoom", `ZOOMS`, `zoom_scales(reverse)` (A 1 -> ZOOM_OUT, B ZOOM_IN -> 1;
  reversed A -> ZOOM_IN, B from ZOOM_OUT); build.py `_scaled(s)`, `mix_transition` = a dissolve (eased like "dissolve"),
  `out_filters` / `in_filters` affines over black keyed between the scales; the panel's REVERSE shows for ZOOMS.
  tests/test_transition_zoom.py.
- Color Warper (0.181.0): GRADE `warper` = ((hue column, ring 1..WARP_RINGS, turn, sat change), ...) (`grade.
  warp_points` tidies it: wrap, clamp, unmoved dropped; `normal` uses it; project.from_dict makes tuples);
  `warp_field` / `warp_at` (bilinear over the WARP_HUES x WARP_RINGS polar mesh, ring 0 = the fixed centre),
  `color_warper` runs after `color_slice` in `run` (HSV turn + saturation, luma kept as `rotate_hue`, unmoved pixels
  exact). ColorPage wheel tab "warper" (`_warper_page`: `WarperMesh` (where / at / moved_to; drag = `begin` then
  `change("warper", points)`, double-click resets a point), `warper_reset` -> `reset_warper`). tests/test_color_warper.py.
- Append Node Graph (0.180.0): `nodes.graph_nodes(graph)` (a `grade_props` dict -> node dicts, node 01 first),
  `append_graph(clip, graph)` -> {"nodes": own + the still's} (the first appended node loses "parallel"; EditError past
  MAX_NODES); `gallery.append_grade(p, grade, ids)`; ColorPage `apply_still(sid, append=True)`, still menu "append".
  tests/test_append_node_graph.py.
- Export Alpha (0.179.0): `Settings.alpha` (in PRESET_FIELDS); `deliver.ALPHA_VIDEO` (prores_4444 -> yuva444p10le, MOV /
  MKV) / `ALPHA_SEQUENCES` (png / tiff -> rgba), `can_alpha`, `alpha_on`; `consumer_props` adds `mlt_image_format`
  rgba (MLT's default 4:2:2 has no alpha plane) and the alpha pix_fmt; `build.Timeline(alpha=)` makes the base
  "#00000000" (nested builds inherit it). DeliverPage `alpha` box (greyed unless `can_alpha`). tests/test_deliver_alpha.py
  (ffmpeg's RGBA of the MOV; QImage for the pictures; the fixture asks for qapp first: a title render would otherwise
  start a bare QGuiApplication and the window test aborts).
- Window tracker (0.178.0): a window's `track` = ((clip frame, dx, dy), ...) frame fractions (`nodes.track_of`,
  `track_offset` (lines between, held at the ends), `at_frame(w, at)` (moved, points too, track dropped), `tracked`,
  `set_track(clip, index, points, replace=(first, last))`, `clear_track`); `map_file` ignores track. build.py
  `grade_filters(clip, span=(head, count))` (only the clip's own grade passes it; TRACK_TAIL) uses `nodes.track_maps` =
  a numbered PGM sequence (TRACK_LONG) as the `shape` resource: **shape reads its resource as a producer at the
  filter's own position = the clip wrapper's frame (head first)**. `tracker.py` (no Qt, no MLT: `grey`, `step` = SSD of
  the mean-removed patch over +-SEARCH px + a parabola, `track(read, window, start, end, base, stop, progress)`).
  ColorPage `track_keys` / `track_label`, `clip_frame()`, `track_window(way)` (win.run_job; its own
  mlt.Engine(tracker.WIDTH, ..., project fps), `build.Timeline(ungraded=build.ALL)`), `clear_track`; previews,
  Highlight and the outline use `at=clip_frame()`; `shown` redraws a tracked outline. tests/test_window_tracking.py.
- Join Clip (0.177.0): `edits.join_at(p, frame, track_ids)` = `Project.glue(linked=False)` on each track's clip ending
  at the frame when `_glue_partner` allows (EditError when none); window `join_clip` (Alt+\\, "joinclip", the chosen
  clips' tracks like `split`). tests/test_join_clip.py.
- HDR palette (0.176.0): GRADE `hdr_<zone>_<exp|sat>` (zones global + `grade.HDR_ZONES` centres 0 .. 1 by HDR_STEP);
  `grade.hdr_weights(y)` raised cosines adding up to 1, `hdr_zones` (exposure 2^(global + sum w exp), saturation about
  luma) runs in `run` right after `log_wheels`. ColorPage wheel tab "hdr" (`_hdr_page`, `hdr_keys` / `hdr_pages`,
  `show_hdr`, `_mark_hdr` dots in `fill`). tests/test_hdr_palette.py.
- Annotations (0.175.0): a marker's `strokes` = [{pts [[x, y] frame fractions], color}] (`markers.normal` keeps
  them only when there are some; `strokes_of`, `add_stroke` (onto `at_or_over`, else a new marker), `clear_strokes`).
  `Viewer.annotating` (a left drag on the picture, checked before every other drag) -> `stroke_done` ->
  `MainWindow.add_annotation` (timeline only, `marker_color`); `_shown` -> `Viewer.set_strokes` (cleared on the
  source side); View actions "annotations" / "clearannotations". tests/test_annotations.py.
- Stop Motion (0.174.0): fx kind "stop_motion" (frames 2..24) is no filter: `fx.stop_motion(clip)` (1 = off) and
  `fx.stop_runs(first, last, hold, anchor = src_in)` -> build.py `_clip` appends each held source frame once and
  `repeat`s it (video files / subclips, not retimed or still). tests/test_fx_stop_motion.py (the colour bands).
- Clip Pitch (0.173.0): SOUND `pitch_semi` / `pitch_cents` (not "pitch": SPEED's Pitch Correction);
  `audio.pitch_scale(clip)` (whole semitones, PITCH_SEMI clamp, 1.0 = no filter) -> build.py MLT `rbpitch`
  `pitchscale` first in the audio branch (the rubberband module; Windows stages it for timewarp). Inspector AUDIO
  "Pitch" (NO_KEYS); `edits.GROUPS["pitch_shift"]`. tests/test_clip_pitch.py (FFT peak of a 440 Hz tone).
- Ripple Timeline Markers (0.172.0): `markers.note_ripple(p, at, shift, floor)` from `edits.make_room`,
  `Project.delete_range` (floor = a) and `trims.ripple_trim` (the old end) appends to `p.ripple_log` only while it's a
  list; `MainWindow.edit` sets it ([] when `ripple_markers`, setting `ripple_markers`, action "ripplemarkers") and
  runs `markers.ripple` (never onto another marker). A new ripple-like edit must call `note_ripple`.
  tests/test_ripple_markers.py.
- Viewer modes (0.171.0): `VIEWER_MODES`, `MainWindow.viewer_mode` (class default "normal"), `toggle_viewer_mode` /
  `set_viewer_mode` hide `pool_frame` + `insp_frame` (enhanced) and `tl_frame` too (full); actions "enhancedviewer"
  (no key: Alt+F is Find in Media Pool) / "fullviewer" (Shift+F), checkable. tests/test_viewer_modes.py.
- Poster frame (0.170.0): `Media.poster` (file frame, -1 = auto); `pool.Analyser` reads the thumbnail there and keeps
  `posters` (what each thumbnail was read for); `edits.set_poster(p, ids, frame | None)` (video files / subclips,
  clamped; EditError); window `poster_frame` (pool.hover's fraction, else the source viewer's playhead), `set_poster`,
  `clear_poster`, `_posters_follow` in `_rebuild` (Undo re-reads); pool menu "poster" / "clear_poster".
  tests/test_poster_frame.py.
- Clip EQ (0.169.0): SOUND `ceq_hp` + `ceq<b>_freq` / `ceq<b>_gain` (widths `project.CLIP_EQ_Q`); `audio.eq_effects` /
  `eq_filters` / `eq_response(..., prefix="ceq")` (a clip's EQ is always on; `_band`); build.py adds the SoX filters
  after the clip's volume, before its Fairlight FX. Inspector AUDIO section "EQ" (knobs in NO_KEYS); `edits.GROUPS
  ["clip_eq"]`. tests/test_clip_eq.py (measured sound).
- Blur Dissolve / Radial Wipe (0.168.0): transitions.KINDS "blur" (not a wipe; NO_ANGLE; `BLUR` = the strongest
  radius as a share of the height) -> build.py `mix_transition` a dissolve (eased like "dissolve"), `out_filters` MLT
  `box_blur` hradius / vradius keyed 0 -> BLUR x height on A, `in_filters` the reverse on B; "radial" in WIPES (`_shape`:
  the angle from the top-left corner / 90, ANGLE 90 / 270 reversed). effects tile "blur" = dissolve through a shrink.
  tests/test_transitions_blur.py, tests/test_transitions_more.py.
- Printer Lights (0.167.0): `grade.PRINTER_POINT` (0.005 = 0.5 on the Offset's 25.00 scale), `PRINTER_CHANNELS`,
  `printer_light(offset, channel, points)` (clamped to WHEELS["offset"]); `ColorPage.printer_light` (current node,
  `_clip_edit`); Color > Printer Lights actions `printer_<red|green|blue|master>_<up|down>` on Ctrl+Num 7/4, 8/5, 9/6,
  +/- (COLOR page only). tests/test_printer_lights.py.
- Iris shapes (0.166.0): transitions.KINDS / WIPES arrow, cross, eye, hexagon, oval, pentagon, square, triangle;
  `_shape`: oval / square in picture units (the frame's shape), `POLYGONS` (n sides, a corner up: r cos(off) /
  apothem, no halving), cross = the nearer of two bars, eye / arrow through `_inside` + `_grow` (arrow turned by the
  angle; the rest are in NO_ANGLE). Tiles come from the luma map. tests/test_transitions_more.py.
- Zoom X / Y (0.165.0): TRANSFORM `zoom_y` + `zoom_unlinked`; `keys.zoom_xy(clip, f)` (Y = zoom while linked: a stored
  zoom_y is ignored) and `zoom_key` (a Zoom Y control writes `zoom` while linked); build.py `rect.at` / `anchor_shift`
  use both, `distort` 1 when unlinked; `onscreen.box` / `dragged` (both grow alike). `edits.set_zoom_link` (unlink
  copies zoom + its keys into zoom_y; link pops them; GROUPS["zoom"] carries all three). Inspector `link_key` ->
  `zoom_link` -> `MainWindow.set_zoom_link`. tests/test_zoom_xy.py.
- Additive / Non-Additive Dissolve (0.164.0): transitions.KINDS additive / nonadditive, `BLENDS` (kind -> cairoblend
  mode add / lighten), `blend_levels(t)`; build.py `mix_transition` = frei0r.cairoblend in that mode (luma + a problem
  without it), `out_filters` A full then to black from n // 2, `in_filters` B up from black to n // 2 (affine over
  "color:#000000"). effects.transition_picture draws them with Plus / Lighten. tests/test_transitions_blend.py.
- Network Optimization (0.163.0): `Settings.network` (default True: every MP4 / MOV render had `movflags +faststart`
  since 0.1.0; in PRESET_FIELDS), `NETWORK_FORMATS`; `consumer_props` sets it only then. DeliverPage `network` box
  (off for other formats / sequences). tests/test_deliver_network.py reads the top-level atoms (moov before mdat).
- Soft Clip (0.162.0): GRADE `soft_low` / `soft_high` (levels 0..1) / `soft_low_soft` / `soft_high_soft` (knee
  widths, 0 = hard); `grade.soft_clip` runs in `run` after `color_slice`, before the final clip (so in the LUT): above
  HIGH - soft, knee + soft (1 - e^(-(v - knee) / soft)) (LOW mirrored). ColorPage `soft_row` (Scrubs in `scrubs`), shown
  only for CUSTOM curves (`set_curve_mode`). tests/test_soft_clip.py.
- On-screen Crop (0.161.0): `onscreen.crop_box` (the cropped rectangle placed like `box`), `edge_handles`,
  `crop_hit` (an edge's handle or line), `crop_dragged(start, edge, delta, zoom, rotation, w, h)` (screen move turned
  back by the rotation, / zoom; clamped so it never passes the opposite edge); `Viewer.xform_kind` ("transform" |
  "crop": corner or edge-middle handles); window `crop_overlay` (setting `onscreen_crop`, action "onscreen_crop";
  exclusive with Transform), `_xform_moved` sets crops with `set_props` (crops aren't keyframed).
- On-screen Transform (0.160.0): `onscreen.py` (no Qt: `box(clip, frame, w, h)` = corners + centre in project px,
  Y down, the frame box after zoom / x / y / rotation as build.py's `rect` (anchor and scaling boxes ignored);
  `hit` (corner<n> / move), `dragged` -> {x, y} or {zoom} (ZOOM_MIN..MAX)); `Viewer.xform` / `set_xform`,
  `to_project` / `from_project`, signals `xform_begin(part, x, y)` / `xform_moved(dx, dy)`; window
  `transform_overlay` (class default False, setting `onscreen_transform`, View action "onscreen"), `_xform_clip`
  (EDIT, timeline showing, chosen video clip under the playhead, not titles / adjustment / Dynamic Zoom),
  `_xform_box` (from `_selection_changed`, `_shown`, `show_page`), `_xform_begin` (`_knob_begin("Transform")`) /
  `_xform_moved` (`project.set_value` at the playhead). Undo swaps in a new Project: tests re-find clips after it.
  tests/test_onscreen.py.
- Stereo Width (0.159.0): audio fx kind "width" (0..200 %) -> `avfilter.extrastereo` m = width / 100 (left out at
  100). FFmpeg's stereotools / SoX's remix don't work through MLT 7.22 (remix: "too few input channels"); SoX
  equalizer notches at hum frequencies are unreliable (a De-Hummer was tried and dropped). tests/test_audio_width.py.
- Embedded timecode (0.158.0): `deliver.timecode_props(s, project, first)` = {"meta.attr.timecode.markup":
  `starttc.at(project, first)`} for TIMECODE_FORMATS (mov / mp4 / mxf; video only, not sequences): MLT hands it to
  FFmpeg as file metadata and the muxer writes its timecode (MOV / MP4 a tmcd track). The plain `timecode` consumer
  prop does nothing. tests/test_deliver_timecode.py (ffprobe).
- Crop Softness (0.157.0): TRANSFORM `crop_soft` (project px, inspector NO_KEYS, `edits.GROUPS["crop"]`);
  `nodes.crop_window(..., soft, aspect)` shrinks the rectangle by soft / 2 a side and spreads the mask's fade soft / 2
  either side (clear at the crop line, whole `soft` inside); build.py `crop_filters` runs for softness alone too.
  tests/test_crop_softness.py.
- GOP settings (0.156.0): `Settings.keyframes` (0 = Automatic), `reorder`, `profile` (`deliver.PROFILES`, H.264 only), all in PRESET_FIELDS; `consumer_props` for GOP_ENCODERS: g + keyint_min (+ sc_threshold 0 for x264 / x265), bf 0, profile; `problem` checks 0..KEYFRAMES_MAX. DeliverPage `key_every` + `keyframes` spin, `reorder` box, combo "profile" (greyed outside H.264 / H.265). tests/test_deliver_gop.py (ffprobe's key frames, picture types, profile). Tests must not import Pillow: CI's Linux runner has none (0.120.0's failure); read pictures with QImage or MLT.
- Scanlines (0.155.0): fx kind "scanlines" (spacing / thickness / strength) -> `fx.scanlines(e, scale)` = `avfilter.drawgrid` (w 0 = no upright lines, h = spacing, t = thickness < spacing, color black@strength). tests/test_fx_scanlines.py.
- Anchor Point (0.154.0): TRANSFORM `anchor_x` / `anchor_y` (project px from the picture's middle, Y up; inspector NO_KEYS); build.py `rect`'s `at` adds `anchor_shift(ax, ay, zoom, rotation)` = A - turn(zoom A) (screen px, Y down; positive rotation anticlockwise as fix_rotate_x = -v shows it) and keys per frame when rotation is animated; Dynamic Zoom ignores it. `edits.GROUPS["anchor"]`. tests/test_anchor_point.py.
- Box Blur (0.153.0): fx kind "box_blur" (strength / iterations / ratio) -> `fx.box_blur(e, scale)` = Iterations x `avfilter.avgblur` (sizeX / sizeY from strength x scale, the ratio taking from one side; avgblur's sizes start at 1). Tile in effects.fx_picture. tests/test_fx_box_blur.py.
- Audio level keys (0.152.0): `edits.change_level(p, ids, db)` (audio clips chosen or linked to a chosen clip; points all move, else volume; LEVEL_MIN / LEVEL_MAX; EditError when none has sound); window Timeline > Audio Level `levelup1` / `leveldown1` (Ctrl+Alt+= / -), `levelup3` / `leveldown3` (with Shift) -> `change_level`. tests/test_audio_level_keys.py.
- Safe Area (0.151.0): `guides.py` (no Qt: KINDS action / title / center / thirds, SAFE 0.93 / 0.90, `lines(shown, aspect)` in picture fractions, `normal` / `text` for the `viewer_guides` setting); `Viewer.guides` drawn in paintEvent over `picture_rect` (the corner marks only when none); window View > Safe Area `guide_<kind>` -> `toggle_guide` / `set_guides` (the Cinema Viewer copies them). tests/test_guides.py.
- Pitch / Yaw (0.150.0): TRANSFORM `pitch_3d` / `yaw_3d` (degrees; **not `pitch`: SPEED's Pitch Correction**, -60..60; inspector NO_KEYS: not keyframed); `fx.view_corners(pitch, yaw, w, h)` (yaw about the up axis, then pitch, camera VIEW_DISTANCE widths away) -> build.py `corner_filters` (Corner Pin's perspective + polygon shape; `pin_filters` uses it) before `crop_filters`; `edits.GROUPS["pitch_yaw"]`. Clip.get falls back through every default dict: new prop names must not repeat one. tests/test_pitch_yaw.py.
- Despill (0.149.0): chroma_key param `despill` (0..100, default 0) -> `avfilter.despill` after the chromakey (type green, or blue when the key colour's blue > green; `av.<screen>` = -despill / 100 scales the removal, mix 0.5, expand 0). tests/test_fx.py.
- Corner Pin (0.148.0): fx kind "corner_pin" (tl / tr / bl / br _x / _y, -100..100 % of the frame) -> (`fx.PIN`, params) when any is non-zero; `fx.pin_corners` (FFmpeg perspective's order), `pin_window` (a hard polygon); build.py `pin_filters` = `avfilter.perspective` (sense destination, x/y as W* / H* expressions) + `shape` with `nodes.map_file(pin_window, project size, long=0)` (perspective smears edge pixels outside; the shape makes them see-through, as crops). tests/test_fx.py.
- Write On (0.147.0): TITLE key `write_on` (frames, 0 = off; not for scrolls); `titles.letters` (characters without line breaks), `write_on_steps(v, frames)` -> (letters shown, frames) runs; `_text` draws only `v["chars"]` letters on the whole text's layout; CACHE_VERSION 5. build.py `_clip` appends one picture per run (`image_file(dict(v, chars=n))`; a transition's head frames show 0). TitlePanel knob "write_on". tests/test_title_write_on.py.
- Luma Keyer (0.146.0): fx kind "luma_key" (level / range / softness 0..100) -> `avfilter.lumakey` (threshold / tolerance / softness as fractions); tile in effects.fx_picture. tests/test_fx.py.
- Close Up (0.145.0): `edits.close_up` = `place_on_top` then the video clip's zoom = `CLOSE_UP_ZOOM` (1.5; Studio's face framing not copied); EDIT_KEYS "closeup", Edit menu action "closeup" with no default key. tests/test_close_up.py.
- Restrict to (0.144.0): `Settings.bitrate` (kb/s, 0 = Automatic; in PRESET_FIELDS), `deliver.restricted(s)` (0 for audio only, INTERMEDIATE, sequences), `RATE_ENCODERS`, `BITRATE_MAX`; `consumer_props` sets vb / maxrate 1.5x / bufsize 2x and **crf None** (else `Producer.render`'s default CRF 20 wins over vb); `problem` checks 100..BITRATE_MAX. DeliverPage `restrict` box + `bitrate` spin (the quality knob greys while it's on). tests/test_deliver_bitrate.py (ffprobe's bit rate on a noisy source).
- Grade commands (0.143.0): `ColorPage.grade_from_previous(back)` ("=" previousgrade, "-" twopriorgrade; says why when there's no such clip), `reset_keep_nodes` (`nodes.reset_keep_nodes`: GRADE defaults + every extra node's grade {}), `reset_node` (`nodes.reset_node(clip, index)`); actions resetkeepnodes / resetnode. tests/test_grade_shortcuts.py.
- Clip Attributes (0.142.0): `Media.attrs` (only non-defaults: levels "video" | "full", rotate 90 / 180 / 270); `clipattrs.py` (no Qt: `of`, `producer_props` = MLT avformat `force_full_range` 0 / 1 and `rotate`, `key` (in build.py's source / warped cache keys), `oriented` (sides swapped for quarter turns; scaling.active / box / stretch use it), `common`, `set_attrs` (a file and its subclips together; EditError)). Window: pool menu "attributes" -> `clip_attributes(ids)` (`_ask("clip_attributes", (names, shared))` = `clipattrs_dialog.ClipAttributesDialog`). tests/test_clip_attributes.py.
- Data Levels (0.141.0): `Settings.levels` ("auto" | "video" | "full", in PRESET_FIELDS, `deliver.LEVELS`), `full_range(s)` -> `consumer_props` color_range "pc" (else "tv"); MLT then writes full-range YUV (yuvj420p for x264). DeliverPage combo "levels" (off for audio only / sequences). tests/test_deliver_levels.py reads the raw luma back.
- Tilt-Shift Blur (0.140.0): fx kind "tilt_shift" -> (`fx.TILT`, params); build.py `tilt_filters` = mask_start(filter avfilter.gblur) + `shape` (resource `nodes.map_file(fx.tilt_window(e))`: a long "linear" window, inverted, soft = softness / 200) + mask_apply(affine). **gblur blurs the alpha plane too**: the shape comes after the blur, never as mask_start's filter. tests/test_fx_tilt_shift.py.
- Glow (0.139.0): fx kind "glow" (threshold / spread / gain); `fx.glow` = mask_start (filter avfilter.colorlevels from `glow_levels`: below the threshold black, gain via imax / omax) + avfilter.gblur (sigma spread x GLOW_SIGMA x scale) + mask_apply (transition frei0r.cairoblend "1" screen: only lighter). Needs cairoblend (staged). tests/test_fx_glow.py.
- Midtone Detail (0.138.0): GRADE `midtone_detail` (-1..1, MD_MAX); grade.SPATIAL; build.spatial_filters appends an `avfilter.unsharp` (size `md_size(height)`, odd 3..23; amount md) after blur / sharpen; `apply_spatial` mirrors it on the preview; lutexport.left_out names it. Tests measure softening by the steepest step (a blur keeps the total detail).
- Live Media Preview (0.137.0): `pool.Analyser.strips[mid]` = SCRUB_FRAMES pictures at SCRUB size (`scrub_frame`:
  the middle of each share; files with video, not stills) read with the thumbnail (`done` carries it);
  `MediaPool.hover_scrub` (setting `live_preview`, default on; Playback > Live Media Preview "livepreview"), `hover` =
  (media id, fraction) from the viewport's event filter (`scrub_at`; thumbnail mode only, the 72 px picture band),
  `ThumbDelegate.paint` draws `strip[scrub_index]` and a gradient line. tests/test_live_preview.py.
- Audio stems (0.136.0): `Settings.stems` (in PRESET_FIELDS); `deliver.stem_jobs(project, s, marks)` = per audio
  track with clips in the range and not muted, a project copy with only that track soloed (props "solo"), Settings
  wav / pcm / no video / no loudness, `_unique` "<name>_<track>"; DeliverPage `stems` box (greyed for individual
  clips, sequences, no audio), `add_job` queues them after the main job. tests/test_deliver_stems.py (440 / 2000 Hz
  tones read back by frequency).
- Title stroke (0.135.0): TITLE keys `stroke` (project px, 0 = none) / `stroke_color`; `titles._text` strokes each
  line's path with a pen 2 x stroke x scale wide (round joins) before filling, so `stroke` px show outside the letter
  (the shadow pass, coloured, includes it); CACHE_VERSION 4. TitlePanel STROKE section (`stroke_switch`,
  `knobs["stroke"]`, `stroke_colour` Swatches, pick key "stroke_color"). tests/test_title_stroke.py.
- Flicker / Emboss (0.134.0): fx kind "flicker" (amount / speed) -> (`fx.FLICKER`, params), build.py `flicker_filter` =
  `brightness` level keyed per frame from `fx.flicker_levels` (cosine-joined random targets FLICKER_HZ apart, depth
  FLICKER_DEPTH, seeded by `shake_seed`); "emboss" (strength) = `avfilter.colorchannelmixer` to luma, then
  `avfilter.convolution` with `EMBOSS` on all three planes, rdiv = strength / 100, bias 128. **MLT hands FFmpeg's
  convolution planar G / B / R (from a picture) or Y / U / V**: grey first so every plane gives the same result.
  tests/test_fx_flicker_emboss.py.
- More wipes (0.133.0): transitions.KINDS / WIPES add center, venetian, band (BLINDS slats / bands), spiral, x,
  diamond, box, star, heart; `_shape` gives each its luma ramp (star / heart: `_grow` halves for the scale at which
  `_inside` reaches a pixel), `NO_ANGLE` hides the angle in the panel. effects.transition_picture draws the new tiles
  from `luma_map` itself. tests/test_transitions_more.py (MLT's frame half way against the map).
- Camera Shake (0.132.0): fx kind "shake" (amount / speed / rotation); `fx.filters` gives (`fx.SHAKE`, params) and
  build.py `shake_filter` makes an affine keyed on every frame (head + frames + 4 s): `fx.shake_path(e, shake_seed(clip),
  seconds)` (three sines per axis, rates from SHAKE_HZ, seeded by the clip id) moves it by up to SHAKE_MOVE of the
  height and turns it up to SHAKE_TURN degrees, `shake_zoom` covers the corners. Tile drawn in effects.py.
  tests/test_camera_shake.py (a square's centre read back).
- **The scaler fix** (0.131.0): MLT 7.42's swscale filter (Windows) calls `mlt_set_luma_transfer` for RGB pictures
  too (range 1 from avcolour_space), and swscale, which scales RGB through its own YUV, returns video-range RGB: red
  253 -> 231 whenever a clip or a frame is resized (frame properties can't help: clips inside a tractor are scaled
  too). `engine_patch/pr7ve_scale.c` = that filter with RGB skipping it, registered as "pr7ve_swscale";
  `tools/build_scaler.sh ENGINE [so]` compiles it into lib/mlt-7 and puts it first in loader.ini /
  chain_normalizers.ini's `rescaler=` (stage_engine.sh calls it; MSYS2 gcc + pkgconf). Linux's 7.22 is unaffected;
  tests/test_engine.py's scaling tests catch it on Windows CI. To test here: build MLT 7.42 (avformat + core + plus +
  normalize), run build_scaler.sh on a copy with `so`, PR7VE_MLT at it.
- Render Cache (0.131.0): `rendercache.py` (no Qt: clip prop `cache_output` (`PROP`), `marked`, `set_marked`, `key`
  (the clip without start / id / dissolve / LEFT_LIVE props, its media (all media + compounds when nested) with file
  size + mtime, its colour group, size, fps; VERSION), `folder()` = PR7VE_CACHE else <data>/RenderCache, `cached` /
  `missing`, `isolated` (render_place's, no timeline grade / blanking), `render` (render_place.CACHE: qtrle rgb24 with MLT's rgb frames, lossless; a YUV cache read back off on Windows; "<key>.mov"), `has_transition` (played live), `swapped(p, files)` (a project copy; media id "cache:<key>"), `clear`).
  Window: `render_cache` ("none" | "user", setting `render_cache`; Playback > Render Cache `rendercache_<mode>`,
  `deletecache` -> `_ask("delete_cache")`), Timeline > `cacheclip` -> `toggle_cache_output`; `_rebuild` builds the viewer
  from `_cached_project()` and sets `tl.cache_state` ({id: done | wait}: `_cache_line`), then `_cache_next` writes one
  missing file on its own thread (`_cache_job`; inline when `sync`; a failure is said once per key) and rebuilds.
  tests/test_render_cache.py.
- Parallel nodes (0.130.0): an extra node's `"parallel": True` joins the run before it (`nodes.groups`, `in_parallel`);
  `stages(clip)` = what plays: serial nodes, or a group's live members as {"mix": [grades]} (one live member = itself);
  `add_parallel(clip, index)` (refused when a member has a window / qualifier), `make_serial`; `set_window` /
  `set_qualifier` refuse a parallel member. `grade.mix_table` = in + sum(clip(run(colour_only(g))) - in), clamped;
  `mix_lut_file` ("mix-<hash>.cube"). build.py `grade_filters`, `nodes.preview` and `lutexport.table` walk the stages
  (blur on a mixed member is left out). NodeStrip items carry the parallel flag (dashed link, PARALLEL); window
  Color > Add Parallel Node (Alt+P, "addparallel"), node menu "parallel" / "serial". tests/test_parallel_nodes.py.
- Marker EDL (0.129.0): `markeredl.py` (no Qt: `export(p, title)` (an event per marker, record = `starttc.at`, comment
  ` |C:ResolveColor<name> |M:<name> |D:<frames>`, a note as "* " line), `parse(text, p)` -> {frame: marker} (base =
  start_tc when every event is at or after it, else the first event's hour), `import_into`; TO_RESOLVE / FROM_RESOLVE
  colour maps). Window File menu export_markers_edl (`export_markers("edl")`, `_ask("markers_path", "edl")`) and
  import_markers_edl (`import_markers_edl(path=None)`, `_ask("markers_edl_open")`). tests/test_marker_edl.py.
- Track FX (0.128.0): an audio track's `props["fx"]` (same dicts as a clip's). fx.py's edits take a track id too
  (`_video_clip` returns the Track: audio tracks and audio kinds only); `set_all(p, target, effects)` replaces a list
  (kinds checked, settings clamped, unknown keys dropped). build.py `mixer`: `fx.audio_filters(track)` after ducking,
  before the fader. Track menu "Track FX…" (audio) -> `track_action(id, "track_fx")` -> `_ask("track_fx", (name,
  fx.of(t)))` = `fx_panel.TrackFxDialog` (FxPanel on a `_Holder` copy + ADD) -> one edit. tests/test_track_fx.py.
- Auto Sync Audio (0.127.0): `audiosync.py` (no Qt, no MLT: `pair` (one file with picture + sound, one sound-only
  file; EditError), `offset` (multicam.offsets_by_sound: recording start on the camera clip), `make(p, ids, envelopes,
  keep_camera, name)` -> a compound.KIND media (camera's frames; inside v1 picture, a1 the recording trimmed to the
  camera's span, linked "l1"; keep_camera adds a2 = the camera's sound, hidden; compounds[mid]["synced"] = [cam, rec,
  offset])). Pool menu AUTO SYNC AUDIO (`audiosync` / `audiosync_append`, info "audiosync") -> window
  `auto_sync_audio(ids, keep_camera)`. Read a producer's sound in frame order in tests (a seek back hands over the last
  frame's). `MediaPool.reveal` sets the current row with NoUpdate (the view's setCurrentIndex cleared the rest).
  tests/test_audio_sync.py.
- Timeline Proxy Resolution (0.126.0): `PLAY_RES` / `PLAY_DIVISOR`, `MainWindow.play_res` (class default "full";
  setting `play_res`), `set_play_res` (actions `playres_<key>`, re-emits the viewer's / cinema's size), `_frame_size`
  (caps width at project width / divisor, shape kept) used by `_viewer_resized` and `_cinema_resized`. DELIVER builds
  its own. tests/test_play_res.py.
- Clone Tool (0.125.0): `clonetool.py` (no Qt, no MLT: `plan(source, destinations)` -> Plan (files relative, targets =
  <dest>/<source name>; refuses a missing source, none / inside-the-source destinations, an empty folder), `run(plan,
  progress, stop)` (each file read once in CHUNKs to every target's ".part", MD5 while copying, os.replace, then every
  copy re-hashed: `Result` copied / verified / mismatched / stopped; a stop removes the .part files), `report`).
  Window File > Clone Tool… ("clonetool") -> `clone_tool(source=None, destinations=None)` (`_ask("clone")` ->
  {source, destinations}) on `run_job`. tests/test_clone_tool.py.
- Still export / import (0.124.0): gallery.py `GRADE_SUFFIX` ".pr7grade" (JSON {format "pr7ve-grade", version,
  label, grade}), `grade_path`, `write_grade` (.part), `read_grade` (EditError), `picture_beside`, `add_imported`.
  ColorPage `export_still(sid, path)` (QImage.save by suffix through a .part name, then the grade file),
  `import_stills(paths)` (a picture -> its grade beside it; no picture = a PANEL tile; into `album`); still menu
  "export" / "import", Color menu exportstill / importstill, `_ask("still_export" / "still_import")` (setting
  `still_folder`). tests/test_still_export.py.
- PowerGrades (0.123.0): `powergrades.py` (no Qt: <data>/powergrades.json, `Store` load / save (.part) / find / add
  (a copy, id "pg" + 12 hex) / rename / delete, `is_power`); `gallery.apply_grade(p, grade, ids)` (`apply` uses it).
  ColorPage strip key "powergrade", `album` ("gallery" | "powergrade"), `album_stills`, `_still(sid)` (album or project),
  `copy_to_powergrade` (still menu "powergrade"); album renames / deletes skip Undo. tests/test_powergrade.py.
- Generate LUT (0.122.0): `lutexport.py` (no Qt: SIZES, `table` = each `nodes.active` node's `grade.colour_only`
  through `grade.run`, clamped between nodes; `text` (TITLE, LUT_3D_SIZE, DOMAIN), `write` (.part + os.replace;
  EditError when neutral) -> `left_out` (window / qualifier / blur per node)). Window Color > Generate LUT
  (`genlut17` / 33 / 65) -> `generate_lut(size, path=None)` (`_ask("lut_path")`, setting `lut_export_folder`; the
  file goes first in the `luts` list). tests/test_generate_lut.py (the .cube as a clip's only grade plays like it).
- Starting Timecode (0.121.0): `starttc.py` (no Qt: `frames_of` (EditError), `text`, `at(p, frame)`, `set_start`);
  `project.start_tc` (frames; to_dict; per timeline in timelines `_leave` / `_enter` / `duplicate`;
  project_settings `_same_tc` on a rate change). Shown positions add it (viewer tc, ruler, marks label, Edit Index
  record columns, marker CSV / dialogs, COLOR strip, burn-in `record_tc`); `goto_timecode` parses with it. Durations
  and source timecodes never. Window Timeline > "starttimecode" -> `starting_timecode(value=None)`
  (`_ask("start_timecode", text)`). EDL / FCPXML / OTIO export still record from 01:00:00:00. tests/test_start_timecode.py.
- Image sequences (0.120.0): FORMATS tiff / png / dpx ("image2"), `SEQUENCES` (format -> encoder), `DIGITS`;
  `Settings.sequence`, `ext` "" so `path` = the folder, `frame_name`; `consumer_props` (start_number 0, an, DPX
  pix_fmt rgb24: left to MLT it writes grey). `render` writes into "<name>.part/" then `_settle_sequence` (count =
  job.frames, os.replace each into "<name>/", other files kept); loudness / chapters / subtitle files skipped.
  DeliverPage greys video / audio / subtitles / chapters / quality / hardware; `open_file` opens a folder, not PR7-M.
  tests/test_deliver_sequences.py (DPX read back through MLT: Pillow can't).
- Sat vs Lum (0.119.0): grade key `curve_sat_lum` (in FLAT, project.GRADE, the from_dict tuple list), run last in
  `flat_curves` (RGB x 2^stops by HSV saturation, LUM_STOPS); Curves mode "SL" (GREY ... FULL axis).
- Intermediate codecs (0.118.0): `deliver.INTERMEDIATE` (key -> FFmpeg profile, pix_fmt; "prores" stays 422 HQ for
  old settings), `PRORES` / `DNXHR` sets; `consumer_props` reads the profile for prores_ks and dnxhd; FORMATS "mxf"
  (TAKES: DNxHR + pcm / none). FFprobe reports ProRes 4444 as yuv444p12le. tests/test_deliver_codecs.py (ffprobe).
- Remove Clips (0.117.0): `poolclean.py` (no Qt): `check` (REMOVABLE kinds; timelines refused; adds a file's
  subclips), `clips_using` (tracks, compounds, stack), `remove` (clips everywhere, lone links cleared, media and
  compounds[mid] popped), `unused` (`smartbins.used`; a file with a used subclip stays). Window `remove_media`
  (`_ask("remove_used", (names, n))` only when used), `remove_unused` (`_ask("remove_unused", names)`; File menu
  "removeunused"), `_remove` drops the source viewer first; `delete` routes Delete to it while the pool list has focus;
  pool menu "remove" / "remove_unused". tests/test_remove_clips.py.
- More fx (0.116.0): "directional" = `avfilter.dblur` (radius = length x scale, angle % 360), "aberration" =
  `avfilter.rgbashift` (rh +n, bh -n, edge smear). **FFmpeg's edgedetect / sobel / prewitt give black or wrong planes
  through MLT 7.22**: don't offer Edge Detect that way. The aberration tile is drawn (a real RGB split shows cyan).
  tests/test_fx_lens.py.
- Generators (0.115.0): TITLE keys `pattern` ("" | "grey_scale" | "steps" | "gradient"), `card_end`, `angle`;
  TITLE_KINDS grey_scale / ten_step / gradient; `titles.pattern` paints it before anything else (STEPS bars; the
  gradient's ends land on the frame's corners for any angle); `titles.CACHE_VERSION` 3. TitlePanel `gradient_row`
  (END COLOR swatches, ANGLE knob) shows only for "gradient"; the card row hides for the grey patterns.
  tests/test_generators.py.
- Normalize Audio (0.114.0): `deliver.LOUDNESS` (key -> name, target LUFS, true-peak ceiling), `Settings.loudness`
  (in PRESET_FIELDS), `loudness_gain(measured, key)` -> (dB, note; lowered to keep max true peak under the ceiling).
  `render`: `audio.measure(project, first=, last=)` over the job's range (None = stopped), then `Job.loudness_gain`
  -> `build.Timeline(output_gain=)` = a `volume` filter after MAIN's fader, before its limiter (the fader's +12 dB
  range would stop a quiet mix short). DeliverPage combo "loudness" (off when audio is "none").
  tests/test_deliver_loudness.py (a -30 dBFS tone: YouTube and EBU files 9 dB apart).
- Color Slice (0.113.0): grade keys `slice_<range>_<hue|sat|den>` (-1..1, `grade.SLICES` = name + HSV hue centre,
  `SLICE_KEYS`); `grade.color_slice` runs after `flat_curves` in `run` (in the LUT): `slice_weights` = a raised cosine
  between the two centres a hue lies between (shares add up to 1), HUE turns SLICE_TURN, SAT gains 1 + x about luma,
  DENSITY scales by 1 - SLICE_DENSITY x saturation. ColorPage wheel tab "slice" (`_slice_page`: `slice_keys` +
  `slice_pages`, scrubs in `scrubs`; `show_slice`, `_mark_slices` dots changed ranges in `fill`). Range names only:
  no colour swatches (family colours). tests/test_color_slice.py.
- Retime Process (0.112.0): `retime.py` (no Qt, no MLT): clip prop `retime_process` ("" Nearest / "blend"; in
  project.SPEED), `blends(clip, kind, still)`, `plan` (i, i + 1, share per retimed frame from `speed.source_at`), `runs`
  (playlist cuts), `alpha_keys` (keys only where the slope changes). build.py `blended`: two lanes of the plain source
  (frame i / i + 1) in a small tractor, `brightness` alpha keys on the upper, affine always_active; files and subclips
  only (compound / multicam keep Nearest). Optical Flow isn't offered (minterpolate can't seek). Inspector SpeedPanel
  `process_box` -> `MainWindow.set_retime_process` (the link's video clips); `edits.GROUPS["retime_process"]`.
  tests/test_retime_process.py (a steep grey ramp; expectations mix the source's own frames).
- Ducking (0.111.0): `ducking.py` (no Qt, no MLT): track props duck_source ("" = off) / duck_threshold / duck_depth /
  duck_attack / duck_hold / duck_release (in project.MIX; `check` clamps, refuses itself / non-audio); `key_signal`
  (the source track's clips: file peak at the source frame x `audio.level_at`, loudest wins; hidden / disabled = none),
  `gains` (dB per frame: down over attack, held, back over release), `level` (volume keys where the slope changes),
  `curve`. build.py `duck_level` in `mixer` (before the fader; so the track's meter shows it); key files from
  `Timeline(peaks=)` (the window passes `analyser.peaks.get`) else `cached_envelope` (`ENVELOPES` by path + fps).
  Window track menu "Ducking…" (audio) -> `track_action(id, "ducking")` -> `_ask("ducking", (name, others, settings))`
  = `ducking_dialog.DuckingDialog`. tests/test_ducking.py reads the track's meter (stereo test files: MLT plays mono
  3 dB lower per channel).
- Data Burn-In (0.110.0): `burnin.py` (no Qt, no MLT): `project.burnin` = {on, items {item: position}, custom, size %,
  opacity} (`normal`, `active`, ITEMS / POSITIONS / DEFAULTS), `specs(p)` -> (drawtext props, (first, last) | None);
  build.py `Timeline(burnin=)` (False by default: only the viewer's build and DELIVER's (`Settings.burnin`, "same as
  project") pass it) -> `burn_in(tractor)` after blanking: one `avfilter.drawtext` per field, a clip field per visible
  stretch (`_clips` / `_uncovered`) with the filter's in / out set after attaching. **drawtext's `n` counts frames
  through the filter (wrong after a seek); `t` is the timeline position**, so numbers are `eif` expressions of `t`
  (`tc_text`, `frame_text`); sizes / places are expressions of `h` (MLT filters frames at the size asked for: the
  viewer's); colons in `av.text` are not escaped (MLT sets the option directly), literal text goes through `escape`.
  Window Workspace > Data Burn-In… ("databurnin", `_ask("data_burnin")` = `burnin_dialog.BurninDialog`).
  tests/test_burnin.py compares each burned number with a render of the literal text.
- Split Screen (0.109.0): `splitscreen.py` (no Qt: `grid`, `cells` (aspect kept), `clip_ids` (two or more chosen video
  clips, else the current + FOLLOWING on its track), `frame_for`). ColorPage `split_mode` / `split_on` / `tiled`,
  `set_split_screen(mode | None)`, `split_tiles` (clips: `win.timeline` frames; versions: `before_image` through each
  version's grade on a stand-in Clip), `split_screen_image`, used first in `compose` when not playing. Window Color >
  Split Screen (Ctrl+Alt+W, "splitscreen") and Split Screen Mode (`splitmode_clips` / `splitmode_versions`),
  `_sync_split_screen`. tests/test_split_screen.py.
- OpenTimelineIO (0.108.0): `interchange.export_otio` / `parse_otio` (FORMATS ".otio"; `_rt`, `_range`, `_frames`
  rescales RationalTime; a dissolve = Transition.1 centred on the cut); `parse` / `export` dispatch by suffix; the
  window's file dialogs offer it. tests/test_otio.py (`test_the_official_library_agrees` runs only where the
  `opentimelineio` wheel is installed: a test-only check, never shipped), tests/test_interchange_window.py both ways.
- Output Blanking (0.107.0): `blanking.py` (no Qt: RATIOS, `bars` (whole pixels; within 0.01 of the frame's shape =
  none, so "1.77" is 16 : 9), `window` = `nodes.crop_window` inverted, `normal`). `project.blanking` (in to_dict; per
  timeline: `timelines._leave` / `_enter` / `duplicate` keep compounds[mid]["blanking"]). build.py `blanking(tractor)`
  after `timeline_grade` (outermost only): mask_start(shape, map long=0) + `brightness` level 0 + mask_apply(affine).
  Window Timeline > Output Blanking (`blanking_off`, `blanking_<ratio>` checkable, set in `_sync`), `set_blanking`.
  tests/test_blanking.py.
- Quick Export (0.106.0): `deliver.QUICK` (recipes) / `quick_settings(preset, path, marks)` (a known render suffix is
  dropped from the name; In / Out only when both are set); `Job.quick`; `Queue.start(retry=False)` starts only waiting
  jobs; `DeliverPage.render_now(job)`, `_news` says "Quick Export finished". Window `quick_export` (File menu,
  "quickexport"; `_ask("quick_export", {presets, preset, path})` -> {preset, path}; settings quick_preset / quick_folder).
  tests/test_quick_export.py.
- Media Storage (0.105.0): `storage.py` (no Qt: `listing` (folders then MEDIA files, `natural` order, hidden = dot /
  Windows HIDDEN|SYSTEM), `media_in`, `parent`, `places`, ids `item_id` = "storage:" + path hash, `media_for`);
  `storage_panel.StoragePanel` (left tab "STORAGE"; `StorageModel` plain list; signals preview / add / folder_changed,
  setting `storage_folder`). Window `storage_media` (previewed files' Media), `preview_storage` (probe -> `load_source`),
  `_source_media` / `take_power` handle storage ids (import on first edit, `powerbins.in_project` first),
  `add_from_storage`. tests/test_media_storage.py.
- Blur palette (0.104.0): grade key `blur_radius` (0.5 neutral) is in `grade.SPATIAL`: not in the LUT (`colour_only` for
  `key` / `lut_file`, so a blur alone makes no LUT) but it makes the grade non-neutral. `grade.spatial` -> (sigma as a
  fraction of the frame height, unsharp amount); build.py `spatial_filters` (avfilter.gblur / unsharp, scaled to the
  engine's height) go before the node's lut3d inside its mask_start ... mask_apply; `nodes.preview` runs
  `grade.apply_spatial` (numpy separable Gaussian) first. ColorPage BLUR tab (`_blur_page`). tests/test_blur_palette.py
  (a striped PNG: the "bands" sample is one colour per frame, no edges).
- Primaries bar (0.103.0): grade keys `color_boost`, `shadows`, `highlights` (-1..1) and `hue` (turns, -0.5..0.5;
  shown 50 + x * 100); `grade.adjustments` runs after saturation in `run`: boost = saturation gain 1 + b (1 - HSV
  sat) about luma, shadows / highlights = TONE_REACH offsets weighted by 1 - smoothstep(0, TONE_SPLIT) / smoothstep(
  TONE_SPLIT, 1) of luma, hue = `rotate_hue`. Scrubs under the PRIMARY_WHEELS page (in `scrubs`).
  tests/test_primaries_bar.py.
- RGB Mixer (0.102.0): grade keys `mix_rr` ... `mix_bb` (`grade.MIX_KEYS`, rows = output), `mix_mono`, `mix_preserve`
  (floats 0 / 1); `grade.rgb_mixer` runs right after `before_wheels` in `run` (mono = the red row for every channel;
  preserve = scaled back to the input's Rec. 709 luma, an offset only where the mix left no light). ColorPage
  `wheel_tabs["mixer"]` / `_mixer_page` (Scrubs in `scrubs`, `mix_keys` -> `set_mix_option`, one Undo step).
  tests/test_rgb_mixer.py.
- Colour groups (0.101.0): `groups.py` (no Qt): `project.groups` = {gid: {name, pre, post}} (in to_dict), a clip's
  `props["group"]`; `create` / `assign` / `remove` / `rename` / `delete` (clears props["group"] in compounds and stack
  too) / `members` / `of`. `Project.group_clip(gid, "pre" | "post")` = a stand-in whose props ARE the part's dict (ids
  `GROUP_GRADE` + "pre:" / "post:" + gid; `find` accepts them) so nodes / versions / gallery work unchanged. build.py:
  pre filters, the clip's grade, post filters, each skipped by its own id in `ungraded`. ColorPage `level` "pre" |
  "clip" | "post" | "timeline", `clip_here()` = the clip under the playhead (current() = the stand-in on other levels);
  window Color > Groups (`group_action`, `_ask("group_name" / "group_choice")`). tests/test_color_groups.py.
- Several timelines (0.100.0): `deliver.timeline_jobs(project, s, ids)` -> (jobs, empty names): each from its own
  `from_dict` copy `timelines.switch`ed to the timeline (closes compound clips there), range "all", `_unique`
  "<name>_<timeline>". DeliverPage `timelines_key` -> `add_timelines` (`_ask("render_timelines", [(id, name, frames,
  open)])` -> ids; the window's dialog ticks every non-empty one). tests/test_render_timelines.py.
- Speed ramps (0.99.0): `speed.ramp(clip, rel, "in" | "out")` = the segment's footage in RAMP_STEPS pieces, each
  aimed at a smoothstepped speed between the neighbour's and its own, then given the speed that shows exactly its
  share in whole frames (so steps join and the last never runs past the source's end); s0 per step explicit.
  `Project.RETIME_OPS["ramp"]` (grows like "segment"); window speed menu SPEED RAMP (`ramp_in` / `ramp_out`, payload
  keys say when they're possible), label "Speed ramp". Timewarp floors fractional source frames: tests allow 2.
  tests/test_speed_ramp.py.
- Undo History (0.98.0): `History.before(label)`; each snapshot carries `History.LABEL` ("_label") = the step that
  left it, moved with it between the stacks on undo / redo (from_dict ignores it); `steps()` ([(FIRST, True)] + done +
  undone), `position()`, `go(row)`. `MainWindow.edit(fn, label)` passes its label, `_knob_begin(label="Adjust")`, the
  AUDIO page "Mixer". `history_window.HistoryWindow` (non-modal; `chosen(row)`), window `show_history` (Edit > Undo
  History…, "history"), `_history_shown` (from `_rebuild`), `go_history`. tests/test_history.py.
- Timeline grade (0.97.0): `project.timeline_grade` (props shaped like a clip's: GRADE keys, window, nodes,
  versions ...; in to_dict) is the open timeline's; `timelines._leave` / `_enter` / `duplicate` keep each one's in
  compounds[mid]["grade"]. `Project.timeline_clip()` = a stand-in Clip with id `TIMELINE_GRADE` whose props ARE that
  dict; `find` / `set_props` accept the id, so nodes.py / versions / gallery work on it unchanged. build.py
  `timeline_grade(tractor)` attaches `grade_filters` to the outermost tractor (skipped when `TIMELINE_GRADE` is in
  `ungraded`, so ALL bypasses it). ColorPage `level` ("clip" | "timeline"), `level_keys`, `set_level`; `current()`
  returns the stand-in on "timeline"; window `toggle_timeline_grade` (Color > Timeline Grade, "timelinegrade").
  tests/test_timeline_grade.py.
- Lightbox (0.96.0): `lightbox.py` (`layout` / `content_height` plain arithmetic, `Grid` painted tiles: wheel scroll,
  `at`, `chosen` / `opened`; `Lightbox` = header (count, SIZES keys, setting `lightbox_size`, CLOSE) + grid, painted in
  `theme.PANEL`). ColorPage `box` (made on first open, `setGeometry(self.rect())` in `resizeEvent`), `toggle_lightbox`,
  `lightbox_open`, `_lightbox_items` (the strip's items + version name), `fill` refreshes it while open, `lightbox_key`;
  window `toggle_lightbox` (Color > Lightbox, "lightbox", checkable; from another page opens COLOR). tests/test_lightbox.py.
- Local grade versions (0.95.0): `versions.py` (no Qt): `props["versions"]` = [{name, grade}] + `props["version"]`;
  the shown one's grade is the clip's live grade (`nodes.grade_props`), stored when switching away (`listing`);
  `create(copy_grade)`, `switch`, `step`, `rename`, `delete` return props. ColorPage `version_key` (text "NAME ·
  n/N", `_ask("version_menu", (names, shown))` -> index / new / clean / rename / delete), `new_version`,
  `show_version`, `step_version`, `rename_version` (`_ask("version_name")`), `delete_version`; Color > Local Versions
  actions newversion ... deleteversion. tests/test_versions.py.
- Pool list view (0.94.0): pool.py `COLUMNS`, `column_text`, `sort_value` (natural names), `search_matches` (every
  word in name / file name / meta); `MediaPool.mode` ("thumbs" | "list", setting `pool_view`; `set_mode` swaps the
  delegate: `ThumbDelegate` / `ListDelegate`), `ListHeader` (click -> `click_column`: asc, desc, off), `sort_by`,
  `search` (QLineEdit) -> `set_search`; `_shown` filters then sorts; `_refill` keeps the selection; `column_rects`
  drops columns that don't fit. tests/test_pool_list.py.
- Keyboard Customization (0.93.0): `shortcuts.py` (no Qt: `load` / `dump` the `shortcuts` setting = {command: [keys]}
  only where different from the default, `effective`, `taken_by`, `change` (takes the keys from other commands));
  window `default_keys` (every `acts` entry's keys right after `_menus`), `apply_shortcuts` (start-up and after each
  change), `commands()` (menu path + name; nameless actions like tcnum left out), `set_shortcut` (`_ask
  ("shortcut_taken", (key, other name))`), `reset_shortcuts(command=None)`, Workspace > `keyboard` (Ctrl+Alt+K) ->
  `_ask("keyboard")` = `keyboard_dialog.KeyboardDialog`. New `_act`s are customisable by themselves.
  tests/test_shortcuts.py.
- Duplicate frames (0.92.0): `edits.duplicate_frames(p)` -> {clip id: [(first, last, colour)]} (video tracks, file
  / subclip media by the parent file's frames; switched off / retimed / stills skipped; merged per clip; a colour per
  file in markers.COLORS order); `TimelineView.show_dups` / `dups` / `refresh_dups` (from `set_project`) / `_dups`
  (a 4 px bar under the name bar); window action "tldups" -> `set_timeline_view(dups=)` (setting `timeline_dups`).
  tests/test_duplicate_frames.py.
- Clip metadata (0.91.0): `Media.meta` ({field: value}, empty fields not stored), `metadata.py` (no Qt: FIELDS, TEXT,
  `keywords`, `common` (None = mixed), `set_values(p, ids, values)` (None = leave alone; titles / captions refused;
  returns how many changed), `describe` = the pool's tooltip); smartbins FIELDS keywords (has / lacks a whole
  keyword), scene ... description, good_take; pool ★ for Good Take; window `edit_metadata` (`_ask("clip_metadata",
  (names, shared))` = `metadata_dialog.MetadataDialog`), pool menu "metadata". tests/test_metadata.py.
- Render presets (0.90.0): `deliver.PRESET_FIELDS` / `preset_values` / `user_presets(json text)` (unknown fields and
  formats dropped) / `preset_name_problem` / `apply_preset(s, name, user)` / `preset_of(s, user)`; the user's in the
  `render_presets` setting (JSON). DeliverPage `_fill_presets` (keys objectName "userpreset", rebuilt hidden first),
  `save_preset` (`_ask("render_preset_name")`), `preset_menu` (`_ask("render_preset_menu")` -> update / rename /
  delete). tests/test_render_presets.py.
- More audio FX (0.89.0): "filter" (SoX highpass / lowpass, left out at 20 Hz / 20 kHz), "compressor"
  (`avfilter.acompressor`), "chorus" / "flanger" / "phaser" (SoX), "distortion" (SoX overdrive + gain). FFmpeg's
  afftdn / anlmdn fail in MLT 7.22 ("Unexpected return format"), deesser does nothing: don't offer them.
  tests/test_audio_fx_more.py. An effect's params are stored flat in its dict (`fx.new`).
- Viewer zoom: `Viewer.zoom` (None = fit; else project px per device px), `pan`, ZOOMS, `set_zoom(z, about)` (keeps
  the point under `about`), `step_zoom`, `_clamp_pan`, `fit_zoom`; `picture_rect` places the zoomed picture (every
  overlay goes through it); `_emit_size` caps frames at the project's width; Ctrl+wheel, middle drag. Window
  `zoom_combo` (`zoom_changed` keeps it in step); `_load_project` sets `viewer.project_size`. tests/test_viewer_zoom.py.
- Individual clips: `Settings.individual` / `handles`; `deliver.clip_jobs(project, s, marks)` -> a Job per linked
  group (video tracks first, then audio when audio only; captions / adjustment / disabled / outside the range left
  out) on a project copy holding only that group, everything moved `handles` later then `Project.trim` in / out
  (source permitting; none when retimed), named by `_unique`; chapters off, subtitle files off. DeliverPage `single` /
  `individual` radios, `handles` spin; `add_job` queues them all. tests/test_individual_clips.py.
- Export frame: `MainWindow.export_frame(path=None)` (FRAME_FORMATS; `_ask("frame_path", suggested name)`, setting
  `frame_folder`): the shown producer's `picture(at, project w, h)` (the source viewer's when it shows; `at` clamped
  to length - 1) -> QImage, `.part<ext>` then os.replace. tests/test_export_frame.py.
- **Project archive**: `pr7ve/archive.py` (no Qt, no MLT): `plan(p, parent, name)` -> `Plan` (folder "<name>
  Archive", project file, media Steps into Media/ (used ids + used subclips' files), LUT Steps into LUTs/ (`luts_used`
  walks clip props, compounds, stack, stills for "lut")); `run` copies with `media_manage.run`, saves a relinked copy,
  removes the folder when stopped or failing; `relink_beside(p, project_path)` (Media / LUTs next to the project, any
  path style). Window `export_archive` (`_ask("archive_folder")`), `restore_archive` (`_ask("archive_open")`, one .pr7ve
  in the folder), `open_project` relinks beside every time. tests/test_archive.py, tests/test_archive_window.py.
- Stacked timelines: `timeline_tabs.TimelineTabs` (tabs + ✕ `close_keys` + `plus`; `show_tabs` rebuilds only when
  the list changed) above the timeline bar; `MainWindow.open_tabs` (window only, reset in `_load_project`),
  `_sync_tabs` (from `_sync`: deleted timelines dropped, the open one added, names refreshed), `set_stacked` (setting
  `stacked_timelines`, action "stacked"), `add_timeline_tab` (`_ask("timeline_tab", [(id, name)])`),
  `close_timeline_tab`. tests/test_stacked_timelines.py.
- Audio FX: `fx.AUDIO_EFFECTS` (echo / reverb / tremolo = SoX lines for MLT's `sox` filter; gate = FFmpeg's
  `avfilter.agate`: SoX's compand does nothing in MLT, its `pitch` plays silence, the rubberband filter isn't in
  Linux's engine) in the same `props["fx"]` list; `ALL`, `is_audio`; `_video_clip(p, id, kind)` keeps each kind on its
  own clip kind; `audio_filters(clip)` -> (service, resource, props), added after the clip's volume in build.py;
  `filters` skips them. Library tab "AUDIO FX", `effects.audio_picture`; timeline FX drops check the kind;
  `Inspector.afx` (a second `FxPanel(title, empty)`), window `_fx_clip(side)` / `_fx_edit(..., side)`;
  `edits.GROUPS["audio_fx"]`. tests/test_audio_fx.py (measured sound), tests/test_audio_fx_window.py.
- WebVTT: `subtitles.is_vtt`, `parse_vtt` (blocks WEBVTT / NOTE / STYLE / REGION skipped, short times given hours,
  then `parse_srt`), `to_vtt` / `export_vtt`, `write_file(p, tid, path)` (by suffix: .vtt LF, else SubRip CRLF);
  window import converts VTT to SRT text for `import_srt`; DELIVER `Settings.subtitles` "vtt" ->
  `subtitle_files(..., ext)`. tests/test_webvtt.py.
- Caption style: `subtitles.set_style(p, track_id, **values)` (STYLE_RANGES clamped, hex colours, a default value
  is popped); window `track_action(id, "caption_style")` -> `_ask("caption_style", (name, style))` -> the full style
  dict. tests/test_caption_style.py (burned-in frames).
- Track menu: `edits.screen_order` (= TimelineView.lanes), `move_track_order` (swap with the same-kind neighbour in
  `p.tracks`, then `_renumber`), `rename_track`, `set_track_color` (`Track.props["track_color"]`, CLIP_COLORS; the
  timeline paints clips with `clip_color or track_color`, a strip on the head), `add_track_next_to`. Window
  `track_action(id, what)` (also what `_ask("track_menu")` returns; `_ask("track_name")`). tests/test_track_menu.py.
- Track heights: `TimelineView.track_heights` ({kind: "small" | "medium" | "large"}, TRACK_HEIGHTS px) ->
  `lane_hs()` (per lane, scaled together to fit, >= LANE_MIN); `lane_h()` = their average (drag track counts),
  `lane_top` / `lane_rect` / `lane_index` walk the list; `AudioTimeline.lane_hs` = even. Window: View Options submenus
  `tlheight_<kind>_<size>` -> `set_timeline_view(video= | audio=size)` (settings `track_height_video` / `_audio`).
- Volume overlay: `TimelineView.VOLUME_LINE` (False on `AudioTimeline`, which has its own), `volume_body` (under the
  name bar; VOL_TOP / VOL_BOTTOM = the AUDIO page's dB range), `volume_y`, `volume_hit` (audio tracks, part "body",
  VOL_GRAB px; checked after fade handles), drag kind "volume" (`delta` dB, Shift / 10), `volume_moved` (volume, or
  every point shifted; -60..+12) -> `set_props` on release; `_volume` paints the line (`audio.base_db`).
  tests/test_volume_overlay.py.
- Audio Scrubbing: `Player.scrub` (Shift+S, `MainWindow.set_audio_scrub`, setting `audio_scrub`, on by default):
  `seek` calls `show_current(scrub=True)`, which reads the frame with its sound and writes it to the sink
  (`scrubbed` signal for tests); plain `show_current()` (redraws after edits) stays silent. tests/test_audio_scrub.py.
- Video fades: a video clip's `fade_in` / `fade_out` (the sound's props, so `fit_sound` / glue / Undo keep them) ->
  `Timeline.fade_filter` (brightness alpha keys, shared with titles), not on adjustment clips; `edits.GROUPS
  ["video_fades"]`. Timeline: `fade_handle` / `fade_hit` (FADE_HANDLE under the name bar, FADE_INSET clear of the trim
  edge), drag kind "fade" -> `set_props` on release, `_fades` paints wedges + handles (`_hover` or chosen).
- Ctrl+M `add_marker(modify=True)` -> `edit_marker` / `edit_clip_marker(..., fresh=True)`: Cancel or Delete undoes the add.
- `edits.move_track(p, ids, up)` (Alt+Up / Alt+Down, `MainWindow.move_track`): only the chosen clips, up the screen =
  V index + 1 / A index - 1, landing cleared like a drag, dissolve dropped; captions refused. tests/test_move_track.py.
- Edit Index: EDIT_COLUMNS end with CLIP COLOR and FLAGS (`flags.of`, upper case), so `Row.text` search finds them.
- Timeline View Options: `TimelineView.video_view` ("filmstrip" / "thumbnail" / "none") and `show_waves` (`_wave`
  draws nothing when off); `MainWindow.set_timeline_view(video=, waves=)` (settings `timeline_video` /
  `timeline_waves`, both timelines, the menu's checks; called after `_load_project`), `VIDEO_VIEWS`.
- Rename Clip: `edits.rename_media(p, mid, name)` (`Media.name` only; timelines through `timelines.rename`; titles /
  captions refused); pool menu "rename" (one item) -> `MainWindow.rename_media` (`_ask("clip_name")`).
  `media_manage.relink` renames only a media still called by its old file's name. tests/test_rename_media.py.
- Remove Attributes: `edits.remove_attributes(p, ids, groups)` (GROUPS' props popped, their `keys` params dropped;
  returns clips changed); `MainWindow.remove_attributes` -> `_ask("remove_attributes")` = `PasteAttributesDialog(...,
  remove=True)` (nothing ticked, no keyframe radios). tests/test_remove_attributes.py.
- Selection Follows Playhead: `MainWindow.follow_playhead` (class default False; setting `follow_playhead`, restored
  after `_load_project`), `set_follow_playhead`, `_shown` -> `_follow_selection` (`edits.clip_under` without a choice;
  acts only when the clip under the playhead changes: `_followed`, so a hand-made choice on that clip stays).
- Shuffle insert: `edits.shuffle_insert(p, ids, delta)` = copy_clips, `delete_range` on `ripple_ids` (+ the group's
  tracks), then the nearest edit on the picture's track (0, starts, ends) and `paste(insert=True)` (new ids). Timeline:
  a press with Ctrl+Shift doesn't toggle the choice; a move released with both -> shuffle, then `selected` = the new ids.
- Alt+drag: `edits.duplicate_move(p, ids, delta, track_delta)` (linked copies, new ids / links, appended then
  `Project.move`d; refused on no movement or a start before 0, checked first); `TimelineView.mouseReleaseEvent` uses it
  for a move drag released with Alt. tests/test_duplicate_move.py.
- **Clip flags**: `pr7ve/flags.py` (no Qt): `props["flags"]` = colour names in `COLORS` order (edits.CLIP_COLORS), on
  the whole linked group; `toggle` (on unless all have it), `clear(color | None)`, `flagged(p, color | None)` (locked
  tracks skipped). Window: Mark > Add Flag (G, setting `flag_color`; no choice = `edits.clip_under`), Flag Color /
  Clear Flags / Select Clips with Flag submenus -> `flag_clips` / `clear_flags` / `select_flagged`; timeline `_flags`
  (squares at the name bar's right end). tests/test_flags.py, tests/test_clip_state_window.py.
- `edits.clips_with_color(p, color)` (None = no colour; locked tracks skipped): Timeline > Select Clips with Clip
  Color (`selectcolor_<name>` / `selectcolor_none` -> `MainWindow.select_color`).
- **Clip markers**: `pr7ve/clipmarkers.py` (no Qt): `props["markers"]` = [{frame (the clip's SOURCE frame), name,
  note, color, frames}] so every edit carries them; `shown(clip)` -> (timeline frame, marker) inside src_in..src_out,
  `at`, `add(p, ids, frame)` (EditError when none is under it), `update`, `delete`, `all_frames`. Window `add_marker`
  (chosen clips under the playhead -> clip markers; M on one -> `edit_clip_marker`, `_ask("marker")` with "clip": True),
  `jump_marker` merges both kinds; timeline `_clip_markers` (flag in the name bar); `edit_index.marker_rows` lists them
  (one row per link group, `Row.clip` set). tests/test_clip_markers.py.
- **Position Lock**: `MainWindow.position_lock` (class default False; Timeline menu "poslock", `set_position_lock`);
  `edit` compares `_placements()` (id -> track, start, src In / Out of the open timeline) before and after and raises
  EditError when an existing clip moved, changed range or went (new clips and property edits pass). Any edit that
  skips `MainWindow.edit` skips the lock. tests/test_position_lock.py.
- **Find in Media Pool**: `MediaPool.reveal(media_ids)` (the media's own bin when they share one, else MASTER unless
  the bin on show holds them; chooses and scrolls); `MainWindow.find_in_pool` (Alt+F, Timeline menu): `_chosen_clips`
  else `edits.clip_under`, then `show_left("MEDIA POOL")`. tests/test_find_in_pool.py.
- **Flip**: clip props `flip_h` / `flip_v` (in project.COMPOSITE); build.py adds `avfilter.hflip` / `vflip` after the
  clip's fx and before `crop_filters` and the affine. Inspector `flip_keys` (Transform section) -> `MainWindow.set_flip`;
  `edits.GROUPS["flip"]`. tests/test_flip.py (a quartered PNG).
- **Audio channels**: clip prop `channels` (in project.SOUND; `project.CHANNELS`: "" / left / right / swap / mix).
  build.py's audio branch adds MLT's `channelcopy` (from / to, swap 1) or `mono` (channels 2) before the volume;
  FFmpeg's sound filters don't run in MLT 7.22. Inspector `channel_mode` (AUDIO section) -> `MainWindow.set_channels`;
  `edits.GROUPS["channels"]`. tests/test_channels.py (a left-only WAV).
- **Scaling**: `pr7ve/scaling.py` (no Qt): clip prop `scaling` (in project.COMPOSITE; "" = Fit), `active` (None
  when it changes nothing: same shape, not a file / subclip), `stretch_factor`, `box`. **MLT letterboxes a picture to the
  frame's shape before our filters see it**, so build.py's `stretch_for` gives a scaled clip its own producer (`source` /
  `warped` key + "stretch") with `force_aspect_ratio` (the picture then fills the frame = Stretch), and Fill / Crop add
  the affine with `distort` 1 and a box of the picture's real shape (`rect`'s bw / bh; zoom / x / y on top).
  Inspector `scale_mode` -> `MainWindow.set_scaling`; `edits.GROUPS["scaling"]`. Dynamic Zoom ignores it (frame boxes).
- **Auto Track Selector**: `Track.props["auto"] = "off"` (absent = on); `Project.ripples(t)` (unlocked and on) and
  `ripple_ids(*extra)` (+ the tracks being edited) decide what moves in `trims.ripple_trim` (the group's own tracks
  always), `edits.make_room(also=)` (insert / paste insert: destinations / targets), replace / ripple overwrite,
  `gaps` / `delete_gaps`, `trim_to_playhead` without chosen clips and `clips_from` across all tracks. `edits.set_auto`
  (subtitles refused); timeline `auto_rect` / `_auto` in the head (between name and eye), `_head_click`.
  Any new ripple-like edit must use `ripple_ids`, not "every unlocked track".
- **Clean-up effects** (fx.py): "denoise" = `avfilter.bilateral` (spatial; hqdn3d's spatial part hardly changes one
  frame) + `avfilter.hqdn3d` with spatial 0 (temporal), "lens" = `avfilter.lenscorrection` k1 = amount / 100 * 0.3
  (larger pushes the picture out of frame), "deband" = `avfilter.deband`. tests/test_fx_cleanup.py.
- **Timecode entry**: `pr7ve/tcentry.py` (no Qt) `parse(text, rate, current)` -> ("seek", frame) / ("move", n)
  (pairs from the right, "." = "00", untyped fields from the current timecode). Window: `_TcEntry` (a QLineEdit over
  `tc`; takes Esc via ShortcutOverride), actions `tcnum0`..`tcnum9`, `tcnum+`, `tcnum-`, `tcnum.` on "Num+…" keys
  (the top-row digits stay the tool keys), `start_tc_entry`, `goto_timecode` (move = the chosen clips on EDIT).
- **Range playback**: `Player.play(speed, until, back_to)` (`until` = the last frame; Loop restarts at
  `loop_from`), `play_range(first, last, back_to)`; a `back_to` play never loops and returns the playhead when it ends
  (`_show_played`). Window `play_in_to_out` (Alt+/, `_side_marks`), `play_around` (/, PRE_ROLL / POST_ROLL seconds).
- **Tracks**: `edits.delete_tracks` (one video + one audio stay; links left with one clip cleared; `_renumber` V1 /
  A1 / ST1 for names still in that form), `empty_tracks`, `selection_marks` (Shift+A). Window: `tl.track_menu` (right
  click on a head) -> `MainWindow.track_menu` (`_ask("track_menu")` -> "delete" / "delete_empty"), `delete_empty_tracks`,
  `mark_selection`.
- **Subclips**: `pr7ve/subclips.py` (no Qt): Media kind "subclip" (`Media.parent`, `sub_in`, `frames`; path = the
  parent's, kept in step by `_repath`), `make` (Alt+B `make_subclip` from the source viewer's marks), `resolve(p, id,
  source)` -> (parent, (In, Out)) for every way in: `pool_open` (source viewer with marks), `append_selected`, `edit_key`,
  the timeline drop (`tl.sub_range`). Never on a timeline itself; `pool_items` lists it, the pool badge says SUBCLIP.
- **Render in Place**: `pr7ve/render_place.py` (no Qt): `isolated` (a project copy with only the clip; opacity /
  composite / opacity keys left out: kept live), `render` (own Engine at the project size, `.part` + os.replace, `an`),
  `out_path` ("<name> Render in Place.<ext>", numbered), `swap` (props cleared but KEPT; the old media / src / props in
  `props["rendered_from"]`), `decompose` (src_in + the head trimmed since). Window `render_in_place` (`_ask
  ("render_in_place")` -> {format, folder}; settings render_place_format / render_place_folder; `_render_folder`) on
  `run_job` from a snapshot, `_clip_state` skips clips edited meanwhile; `decompose_original`.
- **Change Clip Duration**: `edits.change_duration(p, ids, frames, ripple)` (once per linked group; ripple =
  `trims.ripple_trim` "out", else `Project.trim` "out"; returns the lengths reached). Ctrl+D is one QAction
  (`togglenode` -> `MainWindow.ctrl_d`: COLOR toggles the node, EDIT `change_duration`); the menu item "clipduration"
  shows the key with a tab and has no shortcut of its own. `_ask("clip_duration")`, setting `duration_ripple`.
- **Normalize Audio Levels**: `audio.peak_db` (its own Engine, s16 through a volume filter at -MEASURE_HEADROOM:
  decoded floats go past full scale and s16 would clip them), `normalize_gains` (independent / relative, CLIP_DB),
  `normalized` (volume + points shifted). Window `normalize_audio` (`_ask("normalize_audio")` -> {target, mode},
  settings normalize_target / normalize_mode) on `run_job(label, work(eng, progress, stop), done)`: the generic
  background job (own small Engine, inline when `sync`).
- **Detect Scene Cuts**: `pr7ve/scenecuts.py` (no Qt): `read` (frames at SIZE through its own Engine), `score`
  (half histogram change, half pixel change), `find` (>= THRESHOLD and the highest within MIN_SHOT), `detect` -> source
  frames, `check` (file video clips, no retime, unlocked), `blade_at` (`Project.blade` on the clip's + linked tracks).
  Window `detect_scene_cuts`: a thread with `_SceneBridge` queued signals (inline when `sync`), `_scene_found` skips a
  clip whose `repr` changed meanwhile. `MainWindow.sync` is a class attribute (False): never read `self.sync` of
  something only tests set (Media Management crashed for real from 0.27.0 to 0.47.0).
- **Bypass Color Grades**: `MainWindow.bypass_grades` (Shift+D, `toggle_bypass`); `timeline_ungraded()` gives
  `build.ALL` (contains every id; nested builds share it) to the viewer's build only (DELIVER builds its own);
  `ColorPage.show_preview` keeps the before frame while it's on.
- **Auto Align Clips**: `edits.auto_align(p, ids, envelopes)` (envelopes = {media id: peak per media frame}, the
  pool's `analyser.peaks` or `build.envelope`): `align_groups` (each chosen clip + its linked ones; the reference first =
  a group with a picture, else the earliest), `sound_clip` (the group's audio clip), lag from `multicam.offsets_by_sound`,
  new start = ref.start - ref.src_in + lag + src_in, `Project.move` (overwrites). Refuses retimed clips. Window
  `auto_align` (Timeline menu, no key, as Resolve).
- **Color Space Transform**: grade keys `cst_in` ("" = off, `grade.CST_INPUTS`) and `cst_tone` (`CST_TONES` simple /
  none); `grade.color_space` runs first in `before_wheels`: `log_to_linear` (each maker's published curve), `_GAMUT`
  (camera gamut -> Rec.709, from the primaries with D65), `tone_map` (extended Reinhard, 0.18 kept, TONE_WHITE -> 1),
  then ^(1 / 2.4). Window: `ColorPage.cst_combo` / `tone_combo` under LUT -> `set_cst` (`_clip_edit`).
- **Dynamic Trim**: `MainWindow.dynamic_trim` (W, `toggle_dynamic_trim`); J / K / L go through `jkl(direction)`: with
  the mode on and `trim_sel()` set, the first J / L seeks to `trims.edit_frame` (the playhead for slip / slide) and
  keeps it in `_dyn_from`, K stops and `trim_by(sel, position - _dyn_from)` (one Undo step), then seeks to the new
  edit. Tests spin `conftest.wait` (QTest.qWait keeps the player thread from running).
- **Shot Match**: `grade.shot_match(g, rgb, reference)` -> {lift, gain}: per channel the AUTO_CLIP percentiles of
  `before_wheels(rgb)` onto the reference's (k = ref range / own range; clamped to the wheels). `ColorPage.shot_match`:
  reference = `current()` (its graded frame from `win.timeline`, MATCH_WIDTH wide), targets = `_chosen_clips()` video
  clips but the reference, each read ungraded at its middle frame from one `build.Timeline(ungraded=ids)`, node 01
  changed, one `win.edit`.
- **Edit Index**: `pr7ve/edit_index.py` (no Qt, no MLT): `rows(project, "edits" | "markers", timecode, search)` ->
  `Row` (cells in EDIT_COLUMNS / MARKER_COLUMNS, frame, clip, track, off, color); edits sorted by start then track
  (subtitle, video top-down, audio), `clip_name` (file, title kind, caption words). `index_panel.IndexPanel`
  (`IndexModel`, a plain list model) is the left panel's third page ("INDEX", `show_left`); `_rebuild` refreshes it
  while shown; `MainWindow.index_chosen` = `_timeline_seek` + choose the clip (linked too).
- **Log wheels**: grade keys `log_shadow` / `log_midtone` / `log_highlight` (RGB offsets, in `grade.WHEELS`;
  `LOG_WHEELS` / `PRIMARY_WHEELS`) and `log_low` / `log_high`; `log_wheels` runs in `run` after saturation:
  `log_weights` (shadow below LOW, highlight above HIGH, each smoothstepped over LOG_SOFT, midtone the rest; they add
  up to 1). Window: `ColorPage.wheel_tabs` / `wheel_pages` / `show_wheels("primaries" | "log")`; the range scrubs sit
  in `scrubs` (so `fill` and `controls_enabled` know them).
- **Cinema Viewer**: `pr7ve/cinema.py` `CinemaViewer` (frameless full screen, its own `Viewer` with `safe` off) holds
  the window's actions (WindowShortcut fires in any window holding them; Esc actions left out, its own Esc closes).
  `MainWindow.cinema` (None when shut), `toggle_cinema` (P / Ctrl+F), `_shown` feeds it, `_cinema_resized` sets the
  player's frame size and `_viewer_resized` yields while it's open; closing re-emits the viewer's size. Shift+V
  `select_at_playhead` = `edits.clips_at` (unlocked, visible tracks).
- **Parade**: `grade.parade` = counts [channel, level, column]; `Scopes` mode "parade" draws three panes (theme.ACCENT,
  PEACH, ORANGE: the family's stand-ins for R / G / B) with the waveform's 0-1023 lines.
- **Flat curves**: grade keys `curve_hue_hue` / `_hue_sat` / `_hue_lum` / `_lum_sat` / `_sat_sat` (`grade.FLAT`; y 0.5 =
  no change, `is_flat`; `PERIODIC` hue curves wrap, `flat_table`). `flat_curves` runs after the R / G / B curves in
  `run` (so in the LUT): HSV hue / saturation (`hsv_parts`), Hue vs Hue = `rotate_hue` (HSV turn, then scaled back to
  its Rec. 709 luma: an add-and-clip moved the hue), sat gains = 2 * y about luma, Hue vs Lum weighted by saturation
  (greys untouched). Window: `Curves.MODES` / `FLAT` (channels HH ... SS), `ColorPage.curve_mode` /
  `set_curve_mode` (Y / R / G / B keys only on CUSTOM); a flat curve's new point starts on the curve; axis names in
  `theme.TEXT_DIM`, letters instead of a hue strip (family colours).
- **Gallery**: `pr7ve/gallery.py` (no Qt, no MLT): `project.stills` = [{id "g…", label ("<timeline>.<n>.1"), grade
  (`nodes.grade_props`), image (base64 JPEG, <= KEEP_WIDTH), clip, frame, timeline}] (in to_dict, so Undo and the file
  carry it; `new_id` skips still ids); `grab`, `apply` (video clips), `rename`, `delete`, `move`. Window:
  `color_page.GalleryStrip` in `strips` (a QStackedWidget with the ClipStrip; `show_strip`), `grab_still` (the frame
  is `preview` / `last_after`, taken before Highlight), `apply_still` (double / middle click; the timeline's chosen
  clips when several), `compose`'s reference wipe (`wipe_key`, Ctrl+W; `Viewer.split_label`), `_ask("still_menu")`,
  `_ask("still_label")`.
- **Files held open (Windows)**: `MainWindow._release_files` closes the build, sources, source viewer and COLOR's
  before frame; `_load_project` calls it for the old project and Media Management before a move (then `_repath` or
  `_rebuild` opens them again). Tests move media folders only while the project is closed (`move_shoot`).
- `pr7ve/main_window.py`: Resolve's page keys (Shift+4 EDIT, Shift+6 COLOR, Shift+7 AUDIO, Shift+8 DELIVER) over a QStackedWidget; the one viewer panel
  moves between pages. Every question through `_ask(kind)` (tests: `answers`; `_say` / `said`); `sync` inline in tests.
- `pr7ve/app.py`: one window per user (QLocalSocket hand-off, PR7-R's Windows fix); command-line modes never let an
  error escape; `--probe-encoder NAME`, `--selftest OUT.json` (a clip written by the engine, imported, cut, dissolved,
  rendered through the DELIVER queue, read back frame by frame; CI runs it on the installed exe).
- `pr7ve/sample.py`: test media written with MLT itself (colour bands, a new colour every 10 frames, a tone).
- Installer `installer/pr7ve.iss` (per user, AppId {81B0A48F-F199-4B8E-879D-41691F6BD453} permanent; the .pr7ve file
  type in HKCU; desktopicon); CI installs it, `tools/verify_install.py installed|uninstalled`. Spec: file details, no
  UPX, PyInstaller's bootloader built in CI, Defender scan. CI's Windows tests run with the staged engine and MSYS2
  removed from PATH (so the bundle is complete); `tools/engine_check.py` explains a failure.
- Updates: `pr7ve/updates.py` / `update_ui.py` (the family's files, keep them in step); `family.py`: the family's AppIds.
  `pr7ve/finish.py`: the family's finish, the same file in every app.

## The look (family rules)

- Theme is PR7-TM's (OBSIDIAN + AURORA). Colours: the family's only (clips, waveforms, markers, queue rows; the
  colour wheels stay grey, the owner's choice); Inter; labels UPPER CASE; file names keep their case.
- The PR7-VE mark: PR7 `Logo.cpp` geometry plus V and E; icon "7VE" by `tools/make_icon.py`, wizard art by
  `tools/make_installer_art.py`. Mock-up: `tools/mockup.py`. Check visuals with
  `QT_SCALE_FACTOR=2 python tools/screenshots.py OUT`.

## Rules

- Behaviour questions: do what DaVinci Resolve does (pages, keys, edits, render settings).
- Tests: `python -m pytest` (offscreen) with the real MLT on generated media; every render is read back and its frames
  checked. Never the real settings (conftest).
- CI runs the suite through `tools/run_tests.py --chunks 6` (one pytest process per sixth of the files): one process
  for the whole suite ran a runner out of memory (0.156.0's first CI run). Pass pytest options after `--chunks N`.
- Releases: bump `__version__` in `pr7ve/__init__.py` and add a `## x.y.z` section to CHANGELOG.md, then push: CI
  publishes that version by itself once every check has passed. 0.0.x versions never publish.
