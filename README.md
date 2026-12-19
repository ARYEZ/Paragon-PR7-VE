# Paragon PR7-VE

A video editor that works the way DaVinci Resolve works, in the Paragon family look. Windows 10/11 x64.

- **EDIT**: media pool with bins, the timeline viewer (J / K / L, In / Out), the inspector (transform, opacity,
  volume, pan), a timeline with video and audio tracks (move, trim, blade, range, glue, snapping, linked
  selection, dissolves, markers; the tools on PR7-S's keys 1 to 4), Undo, projects (`.pr7ve`).
- **DELIVER**: Resolve's quick presets (YouTube 1080p / 4K, ProRes master, H.265, audio only) or your own settings,
  the whole timeline or the In / Out range, a render queue that runs while you keep editing; NVENC when the PC has it.
- **COLOR**: Resolve's primaries for each clip: LIFT / GAMMA / GAIN / OFFSET wheels with master sliders, temperature,
  tint, contrast and pivot, saturation, luma and R / G / B curves, a .cube LUT; scopes (waveform, histogram,
  vectorscope), split before / after, the clip strip, copy / paste a grade (Ctrl+C / Ctrl+V, = for the clip before).
- **AUDIO**: Fairlight's page: tall audio lanes with each clip's waveform, volume line, volume points and fades; a
  mixer with a strip per track (EQ, dynamics, pan, fader, meters, mute / solo) and MAIN (fader, limiter); a 4-band
  EQ with a high-pass you drag on its curve; a compressor; loudness (integrated, short-term, momentary, true peak,
  range) against YouTube / EBU R128 / podcast targets, and NORMALIZE to the target.
- **PROJECT SETTINGS** (Shift+9): timeline resolution and frame rate (locked once clips are placed, as in Resolve),
  Live Save and Project Backups (File > Project Backups… opens one).
- **MEDIA MANAGEMENT**: missing files marked MEDIA OFFLINE, Relink Media (search a folder by name), and copy or move
  the used media (or all of it) to one folder, as in Resolve.
- **ADJUSTMENT CLIPS**: GENERATORS > Adjustment clip; its effects, grade and transform change every track below it
- **MULTICAM**: pool right-click > Create New Multicam Clip (synced by In point or by sound); the MULTICAM angle
  viewer cuts live (click = both, Alt = picture, Shift = sound; Ctrl+1..9 / Alt+1..9); Flatten Multicam Clip
  for its frames, as in Resolve.
- **COMPOSITE MODES AND CROPPING**: the inspector's COMPOSITE MODE (Normal, Add, Multiply, Screen, Overlay, Darken,
  Lighten, Color Dodge / Burn, Hard / Soft light, Difference, Exclusion, Hue, Saturation, Color, Luminosity) and
  CROPPING (left, right, top, bottom), as in Resolve.
- **TIMELINE INTERCHANGE**: File > Export / Import Timeline as FCPXML (every track) or EDL (CMX 3600), so an edit
  goes to and from Resolve, Premiere, Final Cut Pro or Avid; missing files come in offline for Relink Media.
- **EFFECTS**: the Effects library's EFFECTS tab (blur, sharpen, mosaic, vignette, film grain, mirror, invert,
  stabilizer, chroma key): drag one onto a clip or double-click it for the chosen clips; the inspector's EFFECTS
  section changes, reorders, switches off or removes them; Paste Attributes carries them.
- **TITLES**: the Effects library beside the media pool (TRANSITIONS, TITLES, GENERATORS): drag a title (text,
  scrolling credits, lower thirds left / middle / right, a title card) or a solid colour onto a video track. The
  inspector's TITLE tab sets its text, font, style, colour, size, tracking, line spacing, alignment, position,
  background box and drop shadow; drag its box in the viewer to move it; double-click it on the timeline to edit
  its text.
- **KEYFRAMES**: ◀ ◆ ▶ on every inspector value (zoom, position, rotation, opacity, volume, pan): ◆ adds or removes
  a key at the playhead, a change between keys makes a key there, right-click ◆ for linear / ease in / ease out /
  ease in and out. The viewer draws the clip's motion path; the ◆ on a clip opens its KEYFRAMES lane on the timeline
  (click a key to go to it, drag it to move it); [ / ] go to the previous / next keyframe.
- **SPEED**: Change Clip Speed (R) as a speed, frames per second or a duration, reversed or a freeze frame, with
  Ripple Sequence and Pitch Correction; retime controls (Ctrl+R): speed points on the clip, each segment's own speed
  from its ▾ menu (presets 10 % to 400 %, reverse, freeze frame), drag a point to move it; the inspector's SPEED
  section for the segment under the playhead.
- **TRANSITIONS**: cross dissolve, dip to colour, edge / clock wipe, iris, barn door, push, slide, and audio cross fades
  (+3 / 0 / -3 dB). Drag one from the Effects library onto a cut, or Ctrl+T (the standard transition, ★) on the cut
  nearest the playhead (Alt+T picture only, Shift+T sound only). Drag a transition's end on the timeline to change its
  length; the inspector sets its type, duration, alignment (start / center / end on the edit), ease, angle, feather,
  colour and reverse; right-click it for duration, alignment, standard, copy / paste, delete.
- **PROXIES**: right-click clips in the media pool: Generate Proxy Media (DNxHR LB, ProRes 422 Proxy or H.264, at half,
  quarter ... of the size, in a Proxy folder beside the media), Link / Unlink / Delete Proxy Media. Editing plays the
  proxies; DELIVER renders the camera originals unless Use proxy media is ticked. Playback > Proxy Handling: prefer
  proxies, camera originals (proxies only while an original is offline) or off. The pool shows PROXY, the progress
  while one is made, and PROXY OFFLINE; the viewer says when it plays a proxy.
- **CLIPBOARD AND EDIT KEYS**: Ctrl+C / Ctrl+X / Ctrl+V copy, cut and paste clips at the playhead (Ctrl+Shift+X ripple
  cut, Ctrl+Shift+V paste insert); Alt+V Paste Attributes (zoom, position, rotation, cropping, opacity, grade, volume,
  pan, fades; keyframes kept in time or stretched). With a clip chosen in the media pool: F9 Insert, F10 Overwrite,
  F11 Replace, F12 Place on Top, Shift+F12 Append, at the playhead or between the timeline's In and Out.
- **TRIM EDIT MODE** (T): drag a cut to roll it, beside it to ripple one clip's edge (everything after moves with it),
  inside a clip to slip its source, on its name bar to slide it between its neighbours; the result shows while you
  drag. , and . nudge the chosen edit a frame (Shift: five), V chooses the edit nearest the playhead, U its side, E
  extends it to the playhead. With no edit chosen, , and . nudge the chosen clips.
- **MARKERS**: M adds a marker at the playhead (M on one opens it: name, notes, colour, duration); flags on the ruler
  drag to move, double-click to edit, right-click for colours and Delete; Shift+Up / Shift+Down jump between them.
  File > Export Markers as YouTube Chapters (a list for the video's description) or as CSV; DELIVER can write the
  chapters beside the render.
- **SUBTITLES**: subtitle tracks (ST1 ...) above the video tracks. Timeline > Add Subtitle puts a caption at the
  playhead; double-click one to change its words. File > Import Subtitle reads an .srt, Export Subtitle writes one.
  Captions are drawn in the viewer, and DELIVER can leave them out, write them as an .srt beside the file or burn them
  into the picture.
- **SOURCE VIEWER**: double-click a file in the media pool to see it on its own; I / O mark the part you want, and
  F9 / F10 / F12 / Shift+F12 edit it in at the timeline's playhead. Q switches between the source and the timeline;
  F (Match Frame) opens a timeline clip's file at the frame shown; X marks a whole clip. Drag the picture onto the
  timeline, or the VIDEO / AUDIO keys for only the picture or only the sound.
- **TRIM TO PLAYHEAD / SELECT FORWARD**: Shift+[ / Shift+] trim a clip's start / end to the playhead (Ctrl+Shift+
  ripples); Y / Ctrl+Y choose every clip after / before the playhead (Alt+ for one track).
- **SWAP / DELETE GAPS**: Ctrl+Shift+, and Ctrl+Shift+. swap a clip with its neighbour; Edit > Delete Gaps closes
  empty stretches on every track at once.
- **CLIP STATES**: D switches clips off (what's under shows), Ctrl+Alt+L links or unlinks clips, Timeline > Clip
  Color marks them in one of the family's colours.
- **FIT TO FILL / RIPPLE OVERWRITE**: Shift+F11 speeds the source's In..Out to fill the timeline's; Shift+F10 replaces
  a clip and moves everything after it.
- **NODES AND POWER WINDOWS** (COLOR page): serial nodes (Alt+S adds, Ctrl+D switches one off), each with an
  optional Circle / Linear / Polygon / Gradient window (soft edge, invert) drawn over the viewer and dragged there.
- Clip Attributes: **Enable Deinterlacing**.
- **Motion Blur** effect: Shutter 1 to 8 frames.
- **Lens Correction** effect: Distortion (barrel / pincushion), Edge distortion, Centre X / Y.
- EDIT page: **drag the borders between panels**; Workspace > Reset UI Layout.
- New transition: **Split**.
- New transition: **Spin**.
- View menu: **media pool thumbnail size** (and Ctrl + wheel over the pool).
- File menu: **export / import clip metadata** as CSV.
- Timeline: **Boring Detector** (long clips and jump cuts marked).
- Media pool: **image sequences** import as one clip.
- Timeline menu: **Fade In to Playhead / Fade Out from Playhead**.
- CUT page: **FAST REVIEW** (a long clip looked over in about ten seconds).
- File menu: **Open Recent Project** (the last ten projects).
- AUDIO page: **fader groups** (fader, mute and solo move together).
- Record: **punch-in between In and Out**.
- **Sync Bin**: other angles at the playhead's moment, by source timecode.
- **Color Space Transform** as an effect (S-Log3, V-Log, LogC3 to Rec.709).
- Media pool list: **more columns** and a right-click column chooser.
- AUDIO FX: **Pitch** (clips and Track FX).
- File: **Import Folders and Subfolders into Bins** (a bin per folder).
- GENERATORS: **Fast Noise** (soft clouds between two colours).
- DELIVER: **AIFF** audio-only files.
- AUDIO: **Normalize** to LUFS (BS.1770 / EBU R128 / ATSC A/85).
- DELIVER: **FLAC / MP3** audio-only files.
- Generators: **Radial gradient**.
- COLOR: **Lum Mix** for the wheels' masters.
- Titles: **gradient fill** for the text (end colour, angle).
- DELIVER: **10-bit** H.265 / AV1 / VP9.
- Timeline: **Take Selector** (add, next / previous, finalize).
- COLOR: resets act on every chosen clip.
- COLOR: **Grab All Stills** (first or middle frame).
- Playback: **Play to Out**, **Play Around Current Clip / Selection**.
- Effects: **Texture Pop**.
- DELIVER: **Gamma tag** (Gamma 2.2, sRGB).
- DELIVER: **Disable sizing and blanking output**.
- DELIVER: **Flat pass** (render without the grades).
- EDIT: **split edits** (J and L cuts from the source viewer).
- AUDIO FX: **Lo-Fi** (bit depth, sample rate).
- Titles: **underline** and **strikeout**.
- Titles: drop shadow **colour, angle and opacity**.
- COLOR: the **Curve** power window.
- DELIVER: **%{Timeline Name}** and other variables in the file name.
- Audio effects: **Stereo Fixer**.
- Effects: **False Color**.
- COLOR gallery: **albums** (new, rename, delete, move stills between them).
- Media pool list view: a **USAGE** column.
- DELIVER: individual clips named by clip, source or number.
- **Brightness Flash** transition.
- DELIVER: **OpenEXR** image sequences (half float, ZIP).
- **Transform** effect: zoom, pan, tilt and rotate among the effects, with edge choices.
- **3D Keyer** effect: key out a colour and its light and shade.
- **EQ analyser**: the playing sound's spectrum behind the EQ curve.
- **Wipe styles**: horizontal, vertical, mix, box, venetian blind and difference, plus Invert Wipe (Alt+W).
- **Color Match**: correct a shot from a ColorChecker chart in two clicks.
- **Phase meter** on the AUDIO page: left / right correlation of the main output.
- **Pan Sound with Picture** (Timeline menu): the sound follows its picture (or a tracked window) left and right.
- **De-Hummer** (Timeline menu): removes 50 / 60 Hz mains hum and its harmonics.
- **Digital Glitch** effect: torn bands and split colours.
- **Automatic Dirt Removal** (Timeline menu): removes one-frame dust and specks.
- **Smooth Cut** transition: hides jump cuts by morphing from one side to the other.
- **Render Optical Flow** (Timeline menu): smooth slow motion for retimed clips, with in-between frames drawn from the measured motion.
- **Noise Reduction** / **Voice Isolation** (Timeline menu): clean hiss, hum and background noise out of audio clips.
- **Smart Reframe** (Clip menu): pans a widescreen clip in a vertical (or square) timeline to follow its subject.
- **Timecode Window** (Workspace menu): the playhead's timecode in large digits in its own window.
- **Output Sizing** (Color menu): zoom, move, rotate or flip the whole timeline at once.
- **Play Again** (Alt+L): replays from where the last playback started.
- **Compare with Current Timeline** in the File menu: lists what was added, removed or changed between two timelines and can mark each difference.
- DELIVER: audio **sample rate, bit depth, data rate and mono / stereo**.
- **Bins**: New Bin (Ctrl+Shift+N), Create Bin With Selected Clips, Move to Bin, Rename / Delete Bin.
- **Create New Timeline Using Selected Clips** in the media pool's right-click menu.
- **Fade curves** for clip fades (inspector Fades section).
- **Final Cut Pro 7 XML** import and export (.xml).
- **Auto Sync Audio by timecode**: camera and recorder lined up by their start times.
- **Snapping to clip markers**: cuts land on beat markers.
- **Detect Beats**: beat markers on a chosen music clip.
- **Source waveform**: sound-only files show their waveform in the source viewer.
- **Record**: arm an audio track (right-click its name), then Alt+Shift+R.
- **Key Output**: KEY GAIN and KEY OFFSET on the qualifier.
- **De-Esser**: Fairlight's, in AUDIO FX.
- **Gaps**: click one, then Delete closes it on every rippling track.
- **Matte Finesse**: Clean Black, Clean White and Blur Radius on the qualifier.
- **Retime Curve** (Ctrl+Shift+C): drag a speed point up or down to the source frame it shows.
- **COLOR Up / Down**: the previous / next clip in the clip strip.
- **COLOR clip filter**: the clip strip and Lightbox show all, graded, ungraded, flagged, marked or current-track clips.
- **Source clip markers**: M in the source viewer marks the file; clips edited in from it carry the markers.
- **Clip Color on media pool items**, shown on their timeline clips too and usable in smart bins.
- **Duplicate Track**: a copy of a track and its clips, from the track head's menu.
- **Ripple Node Changes to Selected Clips**: one node's change copied to the other chosen clips.
- **Source Overwrite**: lays a clip above the one under the playhead where their source timecodes match.
- **Grade memories**: Alt+1..8 saves a grade, Ctrl+1..8 puts it back, on the COLOR page.
- **Remove Silence**: cut the pauses out of interviews and talking-head clips in one go.
- **Dual viewer**: untick Workspace > Single Viewer Mode to see the source and the timeline side by side.
- **Replace Selected Clip** (swap a clip's file and keep the edit) and **Reveal in File Explorer** in the media pool's menu.
- **Source Tape** on the CUT page: every clip in the bin as one long tape to scrub through and edit from.
- **Invert Polarity (Ø)** on every audio track: the Ø key on the AUDIO page strip, or the track menu.
- **Sound Library**: your sound effect folders, searched by name, previewed and edited in from MEDIA STORAGE's SOUNDS.
- **Film Look Creator**: fade, halation, bloom, grain, vignette and gate weave in one effect.
- **Latch automation**: a third automation mode that holds the value you let go at until playback stops.
- **Pan automation**: write pan moves while playing, as with the fader.
- **Automation curves**: see and edit the fader automation on the AUDIO timeline.
- **Fader automation**: write fader moves while playing (AUTO · TOUCH) and play them back (READ).
- **Text on a circle**: Fusion Text+'s Circle layout for titles.
- **Grade keyframes**: static and dynamic keyframes on the COLOR page (Ctrl+[ / Ctrl+]).
- **Gamut Mapping** effect: loud colours eased back inside a saturation limit.
**Letter animation**: letters arrive one by one (fade, rise, drop, grow), Fusion's Follower.
**Shape Mask keyframes**: animate a mask's position, size, angle and softness.
**Matte composite modes**: Alpha, Inverted Alpha, Lum and Inverted Lum cut the picture below with a clip (video inside text).
**Effect keyframes**: key effect settings (blur, glow, keys, denoise ...) over a clip, with the same ◀ ◆ ▶ and KEYFRAMES lane as Transform.
**Track Shape Mask**: a Shape Mask follows a moving subject through the clip.
**Shape Mask** effect: keep a clip inside a soft ellipse or rectangle (or outside it).
**Shapes**: Rectangle and Ellipse generators (size, corner, outline, animation).
**Match Move**: a title or picture follows a spot in the footage (Timeline > Match Move), as Position keyframes.
**Animated titles**: In and Out animations (fade, slide, rise, drop, grow, shrink) on every title, and three animated templates.
**CUT page**: Resolve's quick-edit page with an overview and a detail timeline and Smart Insert at the nearest edit.
**Text-based editing**: transcribe a clip, then select its words in the TEXT tab to mark and edit that part into the timeline.
**Create Subtitles from Audio**: Whisper speech recognition (on the NVIDIA card when it can) writes captions onto a new subtitle track.
**Hardware decoding**: video files decode on your NVIDIA card (or any card through Direct3D 11) when it works, else on the processor.
**Mirrors**: reflects one side of the picture onto the other across a line you can turn and move.
**HSL Keyer**: keys out a hue / saturation / luminance range (or keeps only it).
**Color Stabilizer**: evens out colour (and, if you like, brightness) drifting from frame to frame.
**Video Collage**: each clip fills one cell of a grid, so clips on several tracks make a collage.
**Chromatic Aberration Removal**: scales red and blue back onto green to clear a lens's colour fringes.
**Motion Trails**: fading copies of whatever moves, from the clip's own earlier frames (the same after any seek).
- **Dehaze** video effect.
- **Edge Detect** video effect.
- **JPEG Damage** video effect.
- **Watercolor** video effect.
- **Four Color Gradient** generator.
- **Dead Pixel Fixer** video effect.
- **Aperture Diffraction** video effect.
- **Lens Reflections** video effect.
- **Beauty** video effect.
- **Soften & Sharpen** video effect.
- **Chromatic Adaptation** video effect.
- **Ring Modulator** audio effect.
- **Multiband Compressor** audio effect.
- **Patch Replacer** video effect.
- **Vibrato** audio effect.
- **Soft Clipper** audio effect.
- **Deflicker** effect.
- **Film Damage** effect.
- **Sharpen Edges** effect.
- **Alpha Matte Shrink and Grow** effect.
- **Lens Blur** effect.
- **Drop Shadow** effect.
- **Blanking Fill** effect (fills a picture's bars with its own blurred copy).
- **Kaleidoscope** effect.
- **Bounce Mix to Track**.
- **Color Compressor** effect.
- **Pencil Sketch** effect.
- **Abstraction** effect.
- **Vocal Channel** audio effect.
- **Dialogue Leveler** audio effect.
- **Highlight B/W and Difference** on the COLOR page.
- **Add Outside Node** (Alt+O) on the COLOR page.
- **Lens Flare** effect.
- **WebM** (VP9 + Opus) renders.
- **Analog Damage** effect.
- **Gamut Limiter** effect.
- **Limiter** audio effect.
- **Shared Nodes** on the COLOR page.
- **Prism Blur**.
- **False Color**.
- **Video Scopes window**.
- **Grid**.
- **Contrast Pop**.
- **Light Rays**.
- **Zoom Blur and Radial Blur**.
- **Insert Gap** at the playhead.
- **Vortex and Dent** warps.
- **Keyframe curve editor** (drag keys' values).
- **Waviness / Ripples** (warp effects).
- **Submix busses** (Bus Format / Bus Assign).
- **Halation** (film fringe effect).
- **Zoom transition** (Motion).
- **Color Warper** (hue / saturation mesh).
- **Append Node Graph** (a still's nodes after the clip's own).
- **Export Alpha** (ProRes 4444, PNG and TIFF with a see-through background).
- **Window tracker** (power windows follow the subject).
- **Join Clip** (Alt+\\) puts back through edits.
- **HDR palette** zones (exposure / saturation by brightness).
- **Viewer annotations** kept with markers.
- **Stop Motion** effect (frames held on twos, fours ...).
- **Clip Pitch** (semitones and cents) in the inspector.
- **Ripple Timeline Markers**: markers move with ripple edits.
- **Enhanced and Full Screen Viewer modes** (Shift+F).
- **Set / Clear Poster Frame** for media pool thumbnails.
- **Clip EQ** in the Inspector (Low Cut + four bands per sound clip).
- **Blur Dissolve** and **Radial Wipe** transitions.
- **Printer Lights**: Ctrl + numeric keypad nudges the Offset (COLOR).
- **Iris transitions**: Arrow, Cross, Eye, Hexagon, Oval, Pentagon, Square, Triangle.
- **Zoom X / Zoom Y** with a link key (Transform).
- **Additive / Non-Additive Dissolve** (transitions).
- **Network optimization** (DELIVER): MP4 / MOV ready to stream (index first).
- **Soft Clip** (COLOR, Curves): clip levels with soft knees.
- **On-screen Crop** (viewer): drag a clip's edges to crop it.
- **On-screen Transform** (viewer): drag a clip to move it, drag a corner to scale it.
- **Stereo Width** (AUDIO FX): from mono to twice as wide.
- **Timecode in rendered files** (DELIVER): MOV, MP4 and MXF carry the timecode of their first frame.
- **Cropping Softness** (inspector): cropped edges fade inward over a set number of pixels, as in Resolve.
- **Key frames, frame reordering, encoding profile** (DELIVER): H.264 / H.265's advanced settings.
- **Scanlines** (Effects): an old screen's dark lines.
- **Anchor Point** (Inspector): zoom and rotate about any point of the picture.
- **Box Blur** (Effects): strength, iterations and a horizontal / vertical ratio.
- **Audio level keys**: Ctrl+Alt+= / Ctrl+Alt+- (Shift: 3 dB) raise or lower the chosen clips' sound.
- **Safe Area** (View menu): action and title safe boxes, a centre cross and a thirds grid over the viewer.
- **Pitch / Yaw** (Inspector): turn the picture in 3D.
- **Despill** (Chroma Key): removes the screen's colour from edges.
- **Corner Pin** (Effects): move each corner to fit the picture onto a screen.
- **Write on** (Titles): letters appear one after another.
- **Luma Keyer** (Effects): key out black or white to show the track below.
- **Close Up edit** (Edit): place on top, zoomed in 1.5 times.
- **Restrict to Kb/s** (Deliver): hold a render to an average bit rate instead of a quality.
- **Grade commands** (Color): grade from two clips prior, reset grades and keep nodes, reset one node.
- **Clip Attributes** (Media pool): a file's data levels and image orientation.
- **Data Levels** (Deliver): Video (16-235) or Full (0-255) renders.
- **Tilt-Shift Blur** (Effects): a sharp band with the rest blurred, the miniature look.
- **Glow** (Effects): a soft halo around the brightest parts of the picture.
- **Midtone Detail** (COLOR primaries bar): bring out or soften texture in the middle tones.
- **Live Media Preview**: scrub a clip by moving across its thumbnail.
- **Audio stems**: a WAV per audio track beside the render.
- **Title outlines**: Resolve's Text Stroke, size and colour.
- **Flicker Addition and Emboss**: two more ResolveFX video effects.
- **More transitions**: Center / Band / Spiral / X Wipe, Venetian Blind, Diamond Iris, Box, Star, Heart.
- **Camera Shake** effect (Resolve's ResolveFX).
- **Render Cache** (user mode: marked clips play from a cached render).
- **Parallel nodes** on the COLOR page (Alt+P; Resolve's Parallel Mixer).
- **Markers to / from EDL** (Resolve's marker EDL format).
- **Track FX**: audio effects on a whole audio track.
- **Auto Sync Audio**: a camera clip and a sound recording synced by waveform.
- **Timeline Proxy Resolution** (Full / Half / Quarter) for smooth playback.
- **Clone Tool**: copy a card to several drives at once, every copy checked by MD5.
- **Export / import stills** with their grades (.pr7grade).
- **PowerGrade album**: gallery stills shared by every project.
- **Generate LUT** (17 / 33 / 65 point .cube) from a clip's grade.
- **Starting Timecode** for each timeline (01:00:00:00 and the like).
- **TIFF, PNG and DPX image sequences** on DELIVER.
- **SAT VS LUM** curve next to the other HSL curves.
- **PRORES / DNXHR / MXF** renders (every ProRes and DNxHR profile).
- **REMOVE CLIPS / REMOVE UNUSED CLIPS** in the media pool (the files stay on disk).
- **DIRECTIONAL BLUR** and **CHROMATIC ABERRATION** effects.
- **GENERATORS**: Solid Color, Gradient (two colours and an angle), Grey Scale and 10 Step, as in Resolve.
- **NORMALIZE AUDIO**: renders hit YouTube / EBU R128 / ATSC / Netflix loudness, as in Resolve's DELIVER page.
- **COLOR SLICE**: change one colour range (skin, sky ...) on the COLOR page, as in Resolve.
- **RETIME PROCESS**: Frame Blend for smooth slow motion (Inspector > Speed), as in Resolve.
- **DUCKING**: music turns itself down under dialogue (threshold, depth, attack, hold, release), following every edit.
- **DATA BURN-IN**: timecodes, frame numbers, clip, timeline and project names or your own text over the picture, in the viewer and in renders.
- **SPLIT SCREEN**: the COLOR page's viewer tiled with the chosen clips, or the current clip's grade versions, to compare them (Ctrl+Alt+W).
- **OPENTIMELINEIO**: export and import .otio timelines, next to EDL and FCPXML.
- **OUTPUT BLANKING**: 2.35 : 1 letterbox bars (or 1.33 ... 2.40) over the whole timeline.
- **QUICK EXPORT**: H.264, H.265, ProRes or YouTube in two clicks, from any page.
- **MEDIA STORAGE**: browse folders, preview a file in the source viewer, import only what you use.
- **BLUR PALETTE**: blur or sharpen per node, inside its window.
- **COLOR BOOST · SHADOWS · HIGHLIGHTS · HUE**: Resolve's primaries bar under the wheels.
- **RGB MIXER**: the COLOR page's channel mixer with Monochrome and Preserve Luminance.
- **COLOUR GROUPS**: a shared PRE-CLIP and POST-CLIP grade around each grouped clip's own grade.
- **RENDER SEVERAL TIMELINES**: DELIVER's ADD TIMELINES… queues a render per chosen timeline.
- **SPEED RAMPS**: ease a speed segment in from the speed before it or out to the speed after it.
- **UNDO HISTORY**: every step by name; click one to go back (or forward) to it.
- **TIMELINE GRADE**: one grade over the whole timeline, after every clip's own (COLOR page, CLIP / TIMELINE).
- **LIGHTBOX**: every clip's graded picture in one grid on the COLOR page, to compare a whole scene's grades; click a
  clip to grade it.
- **LOCAL GRADE VERSIONS**: several grades per clip on the COLOR page, switched in one click.
- **MEDIA POOL LIST VIEW**: sortable columns and a search over names and clip metadata.
- **KEYBOARD CUSTOMIZATION**: put any command on the key you like; Resolve's keys stay the defaults.
- **SHOW DUPLICATE FRAMES**: repeated footage marked on the timeline in matching colours.
- **CLIP METADATA**: scene, shot, take, keywords, comments and good takes, searchable through smart bins.
- **YOUR OWN RENDER PRESETS**: save the DELIVER settings under a name, shared by every project.
- **MORE AUDIO FX**: filter, compressor, chorus, flanger, phaser, distortion.
- **VIEWER ZOOM**: FIT to 400 %, Ctrl+scroll about the pointer, middle-drag to pan.
- **INDIVIDUAL CLIPS**: DELIVER renders a file per timeline clip, with handles.
- **EXPORT FRAME**: the current frame as a full-size PNG / JPEG / TIFF still.
- **PROJECT ARCHIVE**: the project with its media and LUTs in one movable folder; restored anywhere.
- **STACKED TIMELINES**: a tab per opened timeline over the timeline.
- **AUDIO FX** on sound clips: echo, reverb, modulation, noise gate.
- **WEBVTT** subtitle import and export (and DELIVER), as well as SubRip.
- **CAPTION STYLE** per subtitle track (size, colours, background, position).
- **TRACK MENU**: add tracks above / below, move, rename and colour tracks.
- **TRACK HEIGHTS** for video and audio tracks (Timeline View Options).
- **VOLUME OVERLAY**: drag the line in a sound clip on the EDIT timeline to set its level.
- **AUDIO SCRUBBING** (Shift+S): moving the playhead plays the sound under it.
- **FADE HANDLES** on video and audio clips in the EDIT timeline.
- **ADD AND MODIFY MARKER** (Ctrl+M).
- **MOVE CLIPS UP / DOWN A TRACK** (Alt+Up / Alt+Down).
- **EDIT INDEX COLOURS AND FLAGS**: the Edit Index lists each clip's colour and flags, and its search finds them.
- **TIMELINE VIEW OPTIONS**: filmstrip, head / tail thumbnails or names only; waveforms on or off.
- **RENAME CLIP**: media pool right-click; the name shown in the pool and on the timeline.
- **REMOVE ATTRIBUTES**: Edit menu; resets chosen settings (and their keyframes) on the chosen clips.
- **SELECTION FOLLOWS PLAYHEAD**: Timeline menu; the clip under the playhead is chosen as it moves.
- **SHUFFLE INSERT**: Ctrl+Shift+drag a clip to reorder it; the others close up and make room.
- **ALT+DRAG**: drag a clip with Alt held to drop a copy and keep the original.
- **CLIP FLAGS**: G flags the chosen clips; several colours per clip; select or clear them from the Mark menu.
- **SELECT CLIPS WITH CLIP COLOR**: Timeline menu; chooses every clip of one colour (or with none).
- **CLIP MARKERS**: M on chosen clips marks the clips; the markers travel with them.
- **POSITION LOCK**: clips on the timeline can't be moved or trimmed by accident.
- **FIND IN MEDIA POOL** (Alt+F): a timeline clip's media chosen in its bin.
- **FLIP** horizontal / vertical in the inspector's Transform section.
- **AUDIO CHANNELS** per clip (Clip Attributes > Audio): mono from the left or right side, swap, or a mono mix.
- **SCALING** per clip: Fit, Fill, Stretch or Crop for media of another shape.
- **AUTO TRACK SELECTOR** in every track head: switched-off tracks stay put on ripples and inserts.
- **NOISE REDUCTION, LENS DISTORTION, DEBAND** in the EFFECTS library.
- **TYPE A TIMECODE** on the number pad to jump, or +/- to move the playhead or the chosen clips.
- **PLAY IN TO OUT** (Alt+/) and **PLAY AROUND CURRENT FRAME** (/).
- **DELETE TRACK / DELETE EMPTY TRACKS / MARK SELECTION** (Shift+A).
- **SUBCLIPS** (Alt+B): keep a marked part of a file in the media pool and edit it in like any clip.
- **RENDER IN PLACE / DECOMPOSE TO ORIGINAL**: bake heavy clips into new files, and go back to the original.
- **CHANGE CLIP DURATION** (Ctrl+D): give chosen clips an exact length, with or without rippling what follows.
- **NORMALIZE AUDIO LEVELS**: set chosen clips' peaks to a target level, each on its own or keeping their balance.
- **DETECT SCENE CUTS**: blades a clip wherever its picture changes shot.
- **BYPASS COLOR GRADES** (Shift+D): the viewer without any grade; renders keep them.
- **AUTO ALIGN CLIPS**: line a separately recorded sound up with the camera by its waveform.
- **COLOR SPACE TRANSFORM**: the COLOR page's INPUT menu turns S-Log3, V-Log or LogC3 footage into Rec.709, with simple tone mapping.
- **DYNAMIC TRIM** (W): with an edit point chosen, J / L play from it and K trims by what was played.
- **SHOT MATCH** (COLOR page, Color menu): the chosen clips' black and white points matched to the clip under the playhead.
- **AUTO COLOR** (COLOR page, Alt+Shift+C): lift and gain per channel from the frame, black and white balanced.
- **EDIT INDEX** (INDEX beside the media pool): every edit or marker in a list; click one to go there.
- **LOG WHEELS** (COLOR page, LOG key): Shadow / Midtone / Highlight wheels with LOW / HIGH RANGE.
- **CINEMA VIEWER** (P / Ctrl+F): the picture full screen; **SHIFT+V** chooses the clips under the playhead.
- **RGB PARADE** (COLOR page scopes): R, G and B waveforms side by side.
- **HUE / LUM / SAT CURVES** (COLOR page): Hue vs Hue / Sat / Lum, Lum vs Sat and Sat vs Sat beside the custom
  curves, in the clip's LUT.
- **DYNAMIC ZOOM** (inspector): a push in or pull out across a clip from a start box to an end box, eased, SWAP.
- **GALLERY** (COLOR page): Grab Still (Ctrl+Alt+G) keeps a frame and its whole grade; double-click a still to apply
  its grade, Ctrl+W wipes the viewer against it.
- **QUALIFIER** (COLOR page): PICK a colour in the viewer and the node grades only that colour; HUE / SAT / LUM / SOFT
  ranges, INVERT, and HIGHLIGHT (Shift+H) to see the matte.
- **DESTINATION TRACKS**: click a track's name in its head to make it where F9 ... F12 edit; click the destination
  again to leave its picture or sound out.
- **POWER BINS**: File > New Power Bin… makes a bin every project shows (stock footage, music, logos). Add media from
  the pool's right-click menu; drag, F9 ... F12 or Shift+F12 brings a file into the project the first time.
- **SMART BINS**: File > New Smart Bin… fills a bin by rules (name, extension, type, used or not, duration, bin,
  proxy; all or any). It follows the project as it changes; right-click it to edit or delete.
- **TIMELINES**: several in one project. File > New Timeline (Ctrl+N); timelines show in the media pool, a
  double-click opens one, and one can be edited into another (it plays nested). Duplicate, Rename and Delete Timeline
  are in the File menu.
- **COMPOUND CLIPS**: Timeline > New Compound Clip makes the chosen clips one clip (it plays the same); double-click it
  to edit its inside (the path above the timeline leads back out); Decompose in Place puts its clips back.

Its engine is MLT with FFmpeg (unmodified), as in Shotcut and Kdenlive. Install with `PR7-VE-Setup-<version>.exe`
from the releases (per user, no administrator rights), or with PR7-U together with the rest of the family.
