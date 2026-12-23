# Changelog

## 0.465.0

**AAF timelines**, as in Resolve: File > Export Timeline and Import Timeline now read and write .aaf, the format Avid Media Composer and Pro Tools exchange edits in. Every video and audio track goes out with its cuts on the same frames, pointing at your files (linked media, nothing is copied), and dissolves go out as AAF dissolves. Importing an AAF builds a new timeline, as the other formats do. Titles, captions, compound clips and other things AAF can't hold are listed as left out. The files are written with pyaaf2, an open-source AAF library.

## 0.464.0

**360° Reframe** (Effects library): look around inside 360° footage from a 360 camera (the equirectangular kind, twice as wide as it is tall). Pan turns left and right, Tilt looks up and down, Roll tips the horizon, and Field of view sets how wide the view is, in degrees; the height follows your timeline's shape, so the picture isn't stretched in a vertical or square timeline. All four can be keyframed to move the view during a shot. It runs FFmpeg's v360 filter, so nothing is downloaded.

## 0.463.0

**Key Input** on COLOR nodes (right-click a node > KEY INPUT…), Resolve's key connection: a node can take an earlier node's window and qualifier as its own key, as it is or inverted (everything that key leaves out). It follows that node: move its window or change its qualifier and this node's correction moves too. Adding nodes before it keeps the link; deleting the source node leaves the key in place as the node's own. Choose "Its own key" to disconnect. An inverted key can't come from a node with both a window and a qualifier, since PR7-VE's mask can hold only one of those turned over.

## 0.462.0

**Meter Reference** (Playback menu, Fairlight's meter alignment): a pink mark at -12, -14, -18, -20 or -23 dBFS on every level meter (the AUDIO page's meters and mixer strips, and the EDIT page's meters), so you can set levels against your house reference at a glance. It only draws the mark; the sound is unchanged. Remembered.

## 0.461.0

**Zoom to Selection** (View menu, as in Fairlight): the chosen clips fill the timeline's width, with a little room either side. With no clip chosen it zooms to the In and Out marks instead. Zoom to Fit (Shift+Z) still shows the whole timeline.

## 0.460.0

**Pre-roll and Post-roll** in Preferences (Ctrl+,), as Resolve's User > Editing settings: how many seconds Play Around Current Frame (/) and Play Around Clip / Selection start before and run after. 2 seconds each by default, up to 30.

**Changed:** GoPro CineForm RGB no longer offers a see-through (alpha) render. FFmpeg's CineForm decoder in the Windows engine crashes reading 12-bit CineForm with alpha, so such a file couldn't even be brought back into PR7-VE. For see-through renders use ProRes 4444, PNG, TIFF or OpenEXR.

## 0.459.0

**Color Palette** (Effects, Resolve FX's): a strip of swatches showing the picture's main colours, dark to light, along the bottom, top, left or right edge. COLORS sets how many (2 to 8), SIZE how thick the strip is, and UPDATE how often it looks again (every so many frames; in between it holds, so it doesn't flicker). Handy for building a look or showing a client a scene's palette. The colours are found by grouping the frame's pixels, so the same frame always gives the same swatches.

## 0.458.0

**Rectified Waveforms** (View menu), as Resolve's timeline option: waveforms on every timeline are drawn up from the bottom of the clip over its whole height instead of centred, so quiet sound shows twice as tall and the start of each word is easy to spot. Drawing only; the setting is remembered and works together with Waveform Zoom.

## 0.457.0

**Loop Jog** (Timeline menu, also in Preferences), as in Resolve: with Audio Scrubbing on, stepping or clicking the playhead plays a short loop of the sound starting there (about a sixth of a second, four times over) instead of a single frame's click, so you can hear which word or beat you're on before cutting. Remembered.

## 0.456.0

**Waveform zoom**, as on Fairlight: Alt+Shift+mouse wheel over any timeline (or View > Waveform Zoom) draws the waveforms 2, 4, 8 or 16 times taller, so quiet dialogue, room tone and fades are easy to see and cut. Only the drawing changes, never the sound. Reset brings it back; the zoom is remembered.

## 0.455.0

**Two passes** on DELIVER (beside Restrict to), as Resolve's Multi-pass encode: for H.264 held to a bit rate, a first pass measures the whole picture and the second spends the bits where they're needed, so the file lands on the size you asked for and busy scenes look better. It takes about twice as long; the progress bar covers both passes. It always uses the software encoder. H.265 isn't offered: its encoder ignores the first pass here.

## 0.454.0

**Show Playhead Shadow** (View menu), as in Resolve: when you play the timeline, a faint dashed line stays where playback started, so you can see how far you've come and find the spot again. Remembered between sessions.

## 0.453.0

**Vectorscope options**, as in Resolve: right-click the vectorscope (COLOR page or the Scopes window) for **2X ZOOM**, which spreads faint colours twice as far from the middle so small casts are easier to see, and **SKIN TONE LINE**, a dashed line where skin of every complexion falls, to check faces against. Both are remembered.

## 0.451.0

**Lift and Extract with In and Out**, as in Resolve: with no clip chosen and the timeline's In and Out marked, Delete (Backspace) empties that stretch on every track that ripples and leaves a gap, and Ripple Delete (Delete) takes the time out so everything after it moves up, picture and sound together. The marks are cleared, and each is one Undo step. A chosen clip still comes first.

## 0.450.0

**Hold keyframes**, Resolve's static keys: right-click a keyframe and choose HOLD. The value stays where it is until the next keyframe, then jumps to it in one frame, for cuts in a move, blinking text or a sudden zoom. It works on every keyframed setting, including effects' settings; transitions and Dynamic Zoom keep their four eases.

## 0.449.0

**Fit Music to Length** (Timeline menu), like Resolve 20's Music Editor: choose a music clip and give the length you want (In to Out when both are set). PR7-VE finds the beats, takes out a stretch that starts on a beat and ends on one, and puts a short cross fade on the joint, so the music keeps its intro and its ending and the cut falls in time. The first and last tenth of the clip are never cut. It's one Undo step. Resolve uses a trained model for this; PR7-VE uses the same beat finding as Detect Beats, so it works best on music with a clear beat.

## 0.448.0

**Video Clean Feed** (Workspace > Video Clean Feed), as in Resolve: show the timeline's picture full screen on a second display, such as a TV or client monitor, while you keep editing in the main window. The menu lists Off and each connected display with its size. Press Esc on that display, or choose Off, to close it. It isn't remembered, because the display may not be there next time.

## 0.447.0

**Mismatched resolution files** in Project Settings, as in Resolve: choose what a clip of another shape or size does when its Scaling is set to Project Settings, which is every clip unless you changed it. The choices are Scale entire image to fit (black bars, the default and what PR7-VE did before), Scale full frame with crop (the frame covered, the overflow cut off), Center crop with no resizing, and Stretch frame to all corners. A clip's own Scaling choice in the Inspector still wins. It's saved with the project, older projects keep Fit, and changing it is one Undo step.

## 0.446.0

**Audio meters on the EDIT page** (View > Audio Meters), as in Resolve: a pair of bars for each audio track you can hear and for MAIN, beside the timeline, so you can watch levels while editing without going to the AUDIO page. They show the same levels, peak holds and scale as the AUDIO page's meters. A muted track drops out of them. They start hidden, and PR7-VE remembers whether you turned them on.

## 0.445.0

**Mini Timeline** on the COLOR page (Color > Mini Timeline), as in Resolve: a thin timeline above the clip thumbnails with every visible video track's clips drawn to scale, the top track first. Graded clips show orange, the clip you're grading is outlined, and the playhead is a red line. Click or drag on it to move the playhead, which takes you straight to another part of a long timeline. It starts hidden, and PR7-VE remembers whether you turned it on. Also fixed: since 0.441.0 the COLOR page failed to fill in when no clip sat under the playhead, because the stand-in node it shows then had no label.

## 0.444.0

**Magic Mask** (Effects), Resolve's tracking matte. Put the point on the thing you want (Center X / Y) and PR7-VE keeps the patch of its colour that's joined to the point; everything else becomes see-through, so the tracks below show round it, or the other way round with Invert. With Track on, the point follows the thing through the shot, so the matte moves with it. Tolerance sets how far the colour may wander, and Softness feathers the edge. Resolve recognises people and objects with a trained model; PR7-VE finds the thing by its colour instead, so it works for something that stands out from what's round it, such as a red coat against a grey wall, and not for a face against a wall of the same tone. Image sequences work too.

## 0.443.0

**Relight** (Effects), Resolve 19's virtual light. Place a light on the picture with Light X / Y, set its Spread, Intensity and colour, and whatever is near it gets brighter, falling off with distance. Blacks stay black, as real surfaces do. Surface makes edges that face the light catch a little more of it. Resolve works out the shape of things with a trained depth model; PR7-VE uses the picture's own brightness slopes instead, so it reads edges, not true depth.

## 0.442.0

**Copy Timecode / Paste Timecode**, as in Resolve. Right-click the timecode above the viewer to put it on the clipboard, for example to paste into notes or an email. PASTE TIMECODE moves the playhead to a timecode on the clipboard, such as one a colleague sent you. It's greyed out when the clipboard holds no timecode. Left-click still lets you type a timecode.

## 0.441.0

**Node Label**, as in Resolve. Right-click a node on the COLOR page and choose NODE LABEL… to give it a short name, such as SKIN, SKY or LOOK. The name shows under the node, so a graph with many nodes is easy to read. Labels are copied with the grade (Copy / Paste Grade, stills, memories), each change is one Undo step, and an empty name clears it.

## 0.440.0

**Duplicate Clip** in the media pool's right-click menu, as in Resolve. It makes a second pool item for the same file or subclip, named "<name> Copy", in the same bin. The copy keeps the original's metadata, colour, markers, clip attributes, proxy link and transcript. You can then give the two items different settings, such as clip attributes or a different name, without touching the file. Nothing on the timeline changes, the copies are chosen in the pool afterwards, and it's one Undo step.

## 0.439.0

**View > Guides**, as in Resolve, show how the picture will look cut to another shape. Choose 4:3, 1.66:1, 1.85:1, 2.35:1, 2.39:1, 1:1, 4:5 or 9:16. The viewer outlines that frame in the middle of the picture and dims the rest, so you can keep the action inside it, for example for a vertical social video cut from a widescreen timeline. Only one shape shows at a time, and it can be shown together with the safe areas. The choice is remembered, and it's never rendered.

## 0.438.0

**Shift+Left and Shift+Right** move the playhead a second back or forward, as in Resolve. They work in the timeline and the source viewer and stop at the start and the end. They're in the Playback menu as Previous Second and Next Second.

## 0.437.0

**Qualifier modes: HSL, RGB and LUM**, as on Resolve's COLOR page. A node's qualifier now has three keys under its heading:
- **HSL** works as before: it chooses by hue, saturation and brightness.
- **RGB** chooses colours whose red, green and blue are each within their own range of the picked colour. It's useful when a colour sits close to others in hue.
- **LUM** chooses by brightness alone, whatever the colour, for example to change only the highlights or shadows.

The scrubs change with the mode: RED, GREEN and BLUE for RGB, LUM alone for LUM. Changing the mode is one Undo step. The COLOR page's preview and HIGHLIGHT show the same choice as the render.

## 0.436.0

**TTML subtitles**, beside SubRip and WebVTT, as in Resolve. File > Export Subtitle can save a subtitle track as TTML (.ttml), the XML caption format that streaming services ask for. It includes the track's language. DELIVER's subtitle choice adds **Export as a separate file (.ttml)**. File > Import Subtitle also reads TTML and DFXP files from other programs. It understands clock and frame times, offsets, durations, times inherited from a section, styled words, and line breaks.

## 0.435.0

**Track Type: Mono or Stereo** for audio tracks, as in Fairlight. Right-click a track's name and choose Track Type. A Mono track plays the left and right channels summed into one voice, the same in both speakers, and its pan then places that voice left or right. Stereo, the default, plays the file as recorded. This helps with a microphone recorded on only one side of a stereo file. The AUDIO page's track heads show MONO or STEREO. Changing it is one Undo step.

## 0.434.0

**Splitter / Combiner nodes** on the COLOR page, as in Resolve: **Add Splitter / Combiner Nodes** (Color menu, or right-click a node) makes the current node grade the red channel and adds two nodes beside it for green and blue. Each node sees its channel as a grey picture, and the combiner puts each one's own channel back together. That lets you fix one channel, for example a weak blue, without touching the others. The node graph labels the new nodes G and B and marks them SPLIT. Layer Mixer Mode… can also turn any three parallel nodes into a Splitter / Combiner.

## 0.433.0

**Layer Mixer** on the COLOR page, as in Resolve. **Add Layer Node** (Color menu, or right-click a node) puts a node beside the current one, and both are fed the same picture, like parallel nodes. Instead of adding their changes up, the later node is laid over the earlier one. With the Normal mode, the later node simply wins. **Layer Mixer Mode…** picks how the layers combine: Add, Subtract, Multiply, Screen, Overlay, Lighten, Darken or Difference. Choosing Parallel Mixer turns the group back into parallel nodes. The node graph labels these nodes LAYER, and exported LUTs include the mix. Like parallel nodes, layer nodes mix colour only: windows and qualifiers aren't used inside the group.

## 0.432.0

**Project Notes** (File menu), as in Resolve: free text kept inside the project file, for things like a client's requests, what's left to do, or where the music came from. Editing them is one Undo step. The Project Manager shows the first line under a project's details, and all of it when you point at them.

## 0.431.0

**Edit overlay on the viewer**, as in Resolve: drag a clip from the media pool, or from the source viewer, onto the timeline's viewer, and the picture shows seven zones: INSERT, OVERWRITE, REPLACE, FIT TO FILL, PLACE ON TOP, APPEND AT END and RIPPLE OVERWRITE. Drop on one to make that edit at the playhead, or by the timeline's In and Out. Dropping anywhere else on the picture overwrites. A clip dragged from the media pool is used even while the source viewer holds another one. The overlay appears on the EDIT and CUT pages while the viewer shows the timeline, or always on the timeline side with dual viewers.

## 0.429.0

**Select All Clips on Track** (a track's right-click menu), as in Resolve: chooses every clip on that track. **Timeline > Select Clips with Clip Color** now also counts a clip's media pool colour, which is the colour the clip shows when it has none of its own, as Resolve does.

## 0.428.0

**Find in Timeline** (media pool right-click), as in Resolve: every place the open timeline uses the chosen clip (its picture and sound, and its subclips) is chosen on the timeline, and the playhead jumps to the next use after it. Choosing it again steps on, and after the last use it goes back to the first. The status line counts the uses. The item is greyed out when the timeline doesn't use the clip.

## 0.427.0

**Dim Monitor / Mute Monitor** (Playback menu), as Fairlight's Control Room DIM and MUTE: Dim turns what you hear down 20 dB, for example to talk over playback, and Mute silences it. Only the speakers change: the mix, the meters, renders and bounces stay exactly as they are, and nothing is added to Undo. The AUDIO page's status line shows MONITOR DIM or MONITOR MUTED while either is on. They start off in each session.

## 0.426.0

**Layout Presets** (Workspace > Layout Presets), as in Resolve: **Save Layout as Preset…** keeps the sizes of the media pool, viewer, inspector and timeline under a name, and choosing the name puts them back. Saving with a name already used replaces it. **Delete Preset** removes one. Reset UI Layout still restores the default sizes.

## 0.425.0

**Trim several edit points at once**, as in Resolve: in Trim Edit mode (T), Ctrl+click more edit points (on any tracks) to add them to the choice, and Ctrl+click one again to take it out. Nudging (, and .), dragging any one of them, E and Dynamic Trim then move all of them by the same number of frames, in one Undo step. When one of them runs out of frames, the others stop at the same point, so they stay in step. U switches the side of each.

## 0.424.0

**ACES Transform** (Effects > Color), as in Resolve: shows ACES footage as Rec.709. Choose the input (ACEScct, ACEScc, ACEScg or ACES2065-1) and an Exposure in stops. The picture goes through a filmic tone curve: mid grey sits where ACES puts it and highlights roll off towards white instead of clipping. The curve is Stephen Hill's well-known fit of ACES's own rendering (RRT + Rec.709 output), not the full reference transform, so very saturated colours can differ slightly from Resolve's.

## 0.423.0

**Delta Keyer** (Effects > Key), as Fusion's: pick the screen's colour and a green or blue screen is keyed out by how far its colour stands above the other two. That keeps darker, unevenly lit parts of the screen going with it. **Gain** sets how hard it keys and **Balance** which of the other two colours counts more. **Clean Black** clears grey specks left in the keyed-out screen and **Clean White** fills thin spots in the subject. **Spill removal** takes the screen's colour cast off whatever stays, such as hair and edges. **Invert** keeps only the screen.

## 0.422.0

**Audio Assistant** (Timeline menu), as in Resolve 20: a first mix of the open timeline in one step. Choose what you deliver for: YouTube / streaming (-14 LUFS), podcast (-16), EBU R128 broadcast (-23) or ATSC A/85 (-24). Every sound clip is classified as dialogue, music or effects (where it isn't already) and measured. Dialogue is set to the target loudness, effects 6 dB under it and music 10 dB under it. Music tracks also duck under the main dialogue track while someone speaks. Clips that are silent or locked are left alone. One Undo step.

## 0.421.0

**Temporal Noise Reduction** (Timeline menu), as on Resolve's COLOR page: grain and sensor noise change every frame while the picture doesn't, so each frame of the chosen clips is averaged with 1 to 3 frames either side, moved onto it along the measured motion. A neighbour only counts where it agrees with the frame, so moving edges stay sharp and nothing smears. THRESHOLD sets how much difference still counts as noise; BLEND mixes the original back in. Like Dirt Removal, it renders the clip once beside the media and the clip plays that; Restore Original Footage goes back. Spatial noise reduction is the Beauty effect's edge-keeping smoothing.

## 0.420.0

**Smart Switch** (Clip > Multicam), as in Resolve 20: the chosen multicam clip, or the one under the playhead, is cut to whichever angle is talking. Each angle needs its own microphone, as two-person interviews and podcasts have. A switch needs the new angle about 3 dB louder for most of the next 1.5 seconds, so a cough or a laugh doesn't cut. Only the picture is cut; the sound stays as it was. Resolve also looks at faces and lips; PR7-VE listens only. One Undo step.

## 0.419.0

**Create Timeline from Script** (File menu), as Resolve 20's IntelliScript: type or paste a script, and PR7-VE finds each line (or sentence) in what the transcribed clips say, then builds a new timeline in the script's order. The best take of each line goes on V1 / A1. Other takes that also say it go on the tracks above at the same place, switched off, so you can swap one in. Lines no clip says are listed. Clips must be transcribed first (media pool > Audio Transcription). One Undo step.

## 0.418.0

**Classify Audio** (media pool right-click), as in Resolve 20: the chosen clips with sound are sorted into dialogue, music or effects. The result shows in the pool's new AUDIO TYPE column (right-click the list header to show it), and a smart bin can gather them with the new Audio Type rule. PR7-VE measures the sound instead of using Resolve's trained model: speech pauses between words and rises and falls at the rate of syllables, voices and instruments are pitched, and rain, crowds, hits and engines are noise-like. A mix is called by its main part, so dialogue over music counts as dialogue. Silent clips get no type. One Undo step.

- Fix: HDR renders on Windows were tagged with the BT.601 colour matrix instead of BT.2020 (players could show the wrong colours). MLT is now told the BT.2020 matrix too.

## 0.417.0

**Every track of a kind at once**: Alt+click a track's lock or eye (mute on sound tracks) to lock, hide or mute every track of that kind, and Alt+click again to undo it. The track menu's **All Video / Audio / Subtitle Tracks** submenu does the same (Lock All, Unlock All, Hide / Mute All, Show / Unmute All). One Undo step each.

## 0.416.0

**Offline reference clip** (Timeline > Link Offline Reference Clip / Unlink / Show Offline Reference), as in Resolve: choose the finished movie you're matching (an offline edit, a client's cut) in the media pool and link it to the timeline. It shows in the left viewer at the same frame as the timeline, so a conform can be checked shot by shot. It follows the playhead whenever playback stops and while you step or scrub; while the timeline plays it waits, because MLT reads one thing at a time (Resolve plays both). Each timeline keeps its own reference. Opening a clip in the source viewer gives the left viewer back to it.

## 0.415.0

**ColorTrace** (Color > ColorTrace from Timeline…), as in Resolve: after a re-cut, copy the grades from the old timeline (the one chosen in the media pool, else you're asked) onto the same shots in the open one. Each clip is matched with the clip of the other timeline that shows the same file over the most of the same frames, so clips that moved, were trimmed or split keep their grade, with every node, window and qualifier. Clips with no match keep their own grade and are named. One Undo step.

## 0.414.0

**Object Removal** joins the EFFECTS library (ResolveFX Revival's): put a box over where something passes through the shot (a person walking by, a car, a bird) and it's painted out with the background the rest of the clip shows there. Resolve finds the object with its Magic Mask model; PR7-VE has no trained model, so the box is yours (Center, Width, Height and Softness, as Shape Mask's), and the fill is the middle value of 25 frames spread over the clip at each pixel. It needs a camera that holds still, and an object that doesn't stay in the box for most of the clip.

## 0.413.0

**Video Frame Rate** in Clip Attributes, as in Resolve: read a file as if it was shot at another rate. 50 or 60 fps footage set to the timeline's rate plays every recorded frame, as smooth slow motion, and the clip gets longer to match. As recorded puts it back. Set it before the file is on a timeline (its cuts count the old frames, so PR7-VE says so). The file's sound is left out while it's set, since it would no longer line up; Resolve does the same.

## 0.412.0

**Drop-frame timecode**, Resolve's Project Settings > Use drop frame timecode, for 29.97 and 59.94 fps projects. Without it, timecode counting 30 frames a second falls 3.6 seconds behind the clock every hour. With it, the timecode skips a few frame numbers at the start of most minutes so it keeps up, and timecodes are written with a semicolon (01:00:00;00). No frames are dropped, only the numbering changes. The viewer, ruler, markers, timecodes you type, the data burn-in, exported and imported EDLs (FCM: DROP FRAME), and the timecode written into rendered files all follow the setting. It's greyed out at other frame rates.

## 0.411.0

**Subtitle track languages**, as in Resolve: right-click a subtitle track's name > Language… and choose one. DELIVER then names its caption file like `film.en.srt`, the form YouTube and players read the language from. Embedded captions are tagged with the language, so players list them by it. A second track in the same language keeps its track name in the file name too.

## 0.410.0

**Animated captions follow the speech.** Captions made with Create Subtitles from Audio now remember when each word is spoken, so Highlight each word lights every word as it's said, not by its length. Imported or typed captions still spread the words by length. Trimming a caption keeps the words in time.

## 0.409.0

**The render queue is saved with the project**, as in Resolve: when you save, the DELIVER jobs that haven't rendered yet are kept, and when you open the project again they're back in the queue, waiting. Each job still renders the project as it was when you queued it. Opening another project takes the previous project's waiting jobs off the queue. The jobs are stored in PR7-VE's own data folder, not in the project file.

## 0.408.0

**Letter colours in titles** (Resolve's Text+ Character Level Styling): select letters in the TITLE tab's text, then pick a chip in the new LETTERS row (or … for any colour) to colour just those letters. Each choice is one Undo step, and CLEAR LETTER COLOURS takes them all off. Letter colours aren't shown while letters animate in or on a circle.

## 0.407.0

**Pick Neutral (Lift) and Pick Neutral (Gain)** on the Color menu, as Resolve's neutral pickers on the Lift and Gain wheels: click a shadow or highlight that should be grey, and that wheel takes the colour cast out. Lift keeps white where it was and Gain keeps black, and the picked point keeps its brightness. Pick Neutral (Gamma) works as before.

## 0.406.0

**Animated captions** (Resolve 19's animated subtitles): a subtitle track's Caption Style has a new ANIMATION choice, Highlight each word. Each word then lights up in the SPOKEN WORD COLOUR (orange by default) for its share of the caption's time, by its length, in the viewer and in burned-in renders. Resolve can time words from the speech; PR7-VE spreads them over the caption.

## 0.405.0

**Output color space** (Project Settings, Resolve's Color Management): the timeline keeps working in Rec.709 Gamma 2.4, and at the very end the picture is turned into Rec.709 Gamma 2.2, sRGB, P3-D65 (Gamma 2.6) or Rec.2020, in the viewer and in every render. It's saved with the project and is one Undo step. This is a display transform only: it doesn't tag the file's colour metadata.

## 0.404.0

**Warper** (Effects, Resolve FX Warp): three pins that pull the picture. Each pin has a place and a move, and the picture round it follows within Reach, fading off smoothly so the rest of the frame stays put. Good for nudging a jawline, a horizon or a logo into shape.

## 0.403.0

**GoPro CineForm** on DELIVER, as Resolve offers it: CineForm YUV 10-bit and CineForm RGB 12-bit in MOV and MKV, at the Film Scan 2 quality. The RGB one can carry a see-through background with Export Alpha. CineForm is a lossy wavelet codec, so a fully clear background can come back with an alpha of 1 or 2 out of 255 rather than exactly 0.

## 0.402.0

**Despill** (Effects): takes a green or blue screen's colour cast off what a key leaves, the way Resolve's despill does. The screen's channel is held down to a limit made from the other two (their average, double the average, or the larger), by an Amount, and Keep brightness adds back the light it takes away so faces don't darken.

## 0.401.0

**Input Sizing** (Color > Input Sizing…, as the COLOR page's Sizing palette in Resolve): zoom, position, rotation and flips for each chosen clip's own picture, applied before its effects and the EDIT page's transform. A flipped and zoomed clip can still be placed and scaled on the timeline as before, and wherever the picture leaves its frame the track below shows. Reset Input Sizing clears it; each change is one Undo step.

## 0.400.0

**Render at source resolution** on DELIVER (Resolve's option for Individual clips): each clip's file is written at its own file's frame size (rounded to even numbers, as encoders need), so a 4:3 clip in a 16:9 timeline comes out 4:3 with no bars. Titles, generators and compound clips keep the timeline's size. The box sits beside FILENAME, greyed for a single clip, and presets keep it.

## 0.399.0

**Halftone** in the EFFECTS tab (Resolve FX Stylize): the picture as printed dots on paper. Darker places get bigger dots on a grid turned by **Angle**, and **Dot size** sets the grid. **Color** 0 prints black ink; 1 prints each colour channel's own dots, so colours survive. **Mix** lays the result over the picture.

## 0.398.0

**Dialogue Processor** in the AUDIO FX tab, as in Fairlight: one effect for a voice that does what four would. **De-rumble** cuts the low hum and handling noise under the chosen frequency. **De-ess** turns down harsh s and sh sounds. **Expand** softens room noise between words, by up to 12 dB. **Compress** evens loud and soft lines, and **Make-up** lifts the result. Each part is built exactly like the effect of the same name (Filter, De-Esser, Expander, Compressor), so they sound the same, and each is left out at 0.

## 0.397.0

**DCTL files** (Resolve's DaVinci CTL colour transforms). A node's LUT list now also takes .dctl files: choose one with "Choose a .cube or .dctl file…" and it grades like a LUT. PR7-VE reads the program with its own reader (never running it as Python) and computes it on the grade's 33 x 33 x 33 grid. It understands sliders, check boxes and combo boxes (at their default values), #define and constant values, helper functions, if / else, ?:, float3 and the _powf family of maths functions. DCTLs that read the pixel's place or the frame size, use loops or textures, or call anything unknown are refused with the reason; a refused one in a project plays that node ungraded and says why.

## 0.396.0

- **Countdown generator**, as Resolve's: Effects > GENERATORS > Countdown is a film leader that counts down the clip's own seconds (an 8-second clip shows 8, 7 ... 1). An orange sweep moves round from 12 o'clock every second, over two rings and cross lines. Trim the clip to change where it starts counting. It plays and renders like any generator: fades, opacity, transforms and blend modes all work.

## 0.395.0

- **Auto Pan**, Fairlight's audio effect: the sound swings from left to right and back with a sine. RATE sets how many swings a second (0.05 to 10 Hz) and DEPTH how far out it goes. The pan is equal power, so the level stays the same as it moves. Drag it from Effects > AUDIO FX onto a sound clip, or put it on a track as Track FX.

## 0.394.0

- **Aux sends**, as Fairlight's aux busses: Timeline > Aux Format… lists the aux busses (name, level, mute and an EFFECT: reverb, echo, chorus, flanger, phaser, modulation or pitch). An audio track's head menu > Sends feeds one: choose the aux and a send level in dB (-60 removes the send), or New Aux…, which makes one with a reverb and sends to it at 0 dB. A send is a copy of the track's sound after its own fader, so it follows the fader. The copy goes through the aux's effect and level and is mixed in beside the track, whose own sound plays as before: one reverb for several voices, say. Muting the aux silences every send to it, and removing an aux removes its sends. Saved with the project and in Undo.

## 0.393.0

- **Embedded captions** (DELIVER > Subtitles > Embed as captions, Resolve's Export as embedded captions): each subtitle track with captions in the render's range goes into the video file as its own caption stream, named after the track. Players and YouTube can switch these on and off. They're timed from the render's start, as the .srt files are. MP4 and MOV carry them as mov_text, MKV as SubRip and WebM as WebVTT; other formats say why they can't. The picture and sound aren't encoded again: FFmpeg copies them into a new file next to the render, which then replaces it, and the file's timecode is kept. The Windows engine now ships FFmpeg's own program for this.

## 0.392.0

- **Smart render cache** (Playback > Render Cache > Smart, as in Resolve): clips that are heavy to play are cached on their own, without marking them: any file clip with an effect switched on, more than one colour node, a window or qualifier, grade keyframes or a speed change. Plain clips, titles and nested clips stay live. User still caches only the clips you mark with Render Cache Clip Output, and Smart includes those too. Any change makes a new cache file, and a clip that stops being heavy goes back to playing live.

## 0.391.0

- **Timeline Scroll Mode** (View > Timeline Scroll Mode, as in Resolve): how the EDIT and AUDIO timelines follow the playhead while playing. Page Scroll turns a page when the playhead leaves the view (the old behaviour, still the default). Smooth Scroll keeps the playhead in the middle and slides the timeline under it. No Scroll leaves the view alone. Your choice is remembered.

## 0.390.0

- **HDR delivery** (DELIVER > HDR: HDR10 (PQ) or HLG, Rec.2020): the finished Rec.709 picture is mapped into HDR with SDR white at 203 nits, as BT.2408 recommends, and the file is tagged so HDR TVs and players read it as HDR. It needs 10-bit H.265, AV1 or VP9 (tick 10-BIT). Limits: PR7-VE grades in SDR, so this delivers SDR material in an HDR file, not an HDR grade. PR7-VE's pictures are 8-bit inside, so smooth gradients keep 8-bit steps. Only H.265 gets the BT.2020 matrix tag.

## 0.389.0

- **Audio stream** (Clip Attributes > AUDIO STREAM, as in Resolve's Audio tab): for files with several sound streams, such as camera or screen recordings, choose which one plays. Every clip of that file follows, and the choice is saved with the project. Before this, only the first stream ever played.

## 0.388.0

- **Title glow** (Inspector > TITLE > GLOW, Text+'s glow): a soft halo round the letters in its own colour, with Radius and Strength. The letters keep their own colour on top.

## 0.387.0

- **Preferences** (File > Preferences…, Ctrl+, as in Resolve): your own settings for every project in one window. Hardware Decoding, Proxy Handling, the proxy and recordings folders, Audio Scrubbing, Ripple Timeline Markers, Record Punch-In and the speech model for transcription. Each change takes effect the same way as its menu item.

## 0.386.0

- **Expander** (AUDIO FX, Fairlight's Dynamics): sound under the threshold is turned down further (Ratio), but never by more than Range, so room noise between words gets quieter without being cut off as a gate would. Release goes up to 20 ms: PR7-VE's audio engine restarts the effect at every frame, so a slower release would never settle.

## 0.385.0

- **Remote Versions**, as in Resolve: clips using the remote grade now share their grade versions too. A version made, renamed or chosen on one remote clip is the same on every remote clip of that file, in every timeline. Clips on a local grade keep their own versions.

## 0.384.0

- **Sky Replacement** (Effects, as Resolve FX): the bright sky above a horizon you set is replaced by a gradient sky, from a top colour to a horizon colour (a sunset in the family's colours by default; both can be changed). Sky Brightness, Softness and Mix set how much is taken. Resolve finds the sky with a trained model; PR7-VE goes by brightness and position, so a bright wall above the horizon is taken for sky too, and the ground and bright things below the horizon are left alone.

## 0.383.0

- **5.1 surround renders**: DELIVER's Channels list adds 5.1 (upmixed). The stereo mix is written as six channels: the fronts as mixed, a centre made from both sides at -3 dB, the rears the sides at -6 dB, and nothing on the LFE (subwoofer) channel. AAC, PCM (WAV / MOV / AIFF) and FLAC hold it; MP3 and Opus are refused with a reason. PR7-VE's mixer itself stays stereo, so this is an upmix, not a true surround mix.

## 0.382.0

- **Dust Buster**, as in Resolve's Revival tools: Timeline > Dust Buster asks you to drag round a speck in the viewer. The speck is covered with the same patch from the frame before or after, whichever matches the picture round it better, on that one frame only. Dust Buster (Auto) finds one-frame specks on the frame by itself. Clear Dust Buster on This Frame removes the repairs. The repair belongs to the file, so every clip that shows that frame is fixed, and the original file is never changed. It isn't available on clips with their own speed or turned clips.

## 0.381.0

- **Detail Zoom**, View > Detail Zoom, as in Resolve: zooms the timeline in so about two seconds either side of the playhead fill it, with the playhead in the middle. Choosing it again goes back to the zoom you had before.

## 0.380.0

- **Graphic EQ**, Fairlight's ten-band equaliser, among the audio effects: ten octave-wide bands from 31 Hz to 16 kHz, each turned up or down by up to 12 dB. It works on clips and on tracks. Measured on what really plays, a band set to +9 dB lifts a tone in its octave by 9 dB, and a tone three octaves away doesn't change.

## 0.379.0

- **Remote grades**, as in Resolve: Color > Use Remote Grade sets the current clip, or every chosen clip, to share one grade with every other remote clip of the same file. That works across all the project's timelines, including stored ones and compound clip insides. A clip switched to remote takes the grade the file's remote clips already have. Color > Use Local Grade gives a clip back its own grade, keeping what it shows. Clips left local, as all clips have been until now, are unaffected. Each switch is one Undo step.

## 0.378.0

- **Resize Filter** in Project Settings, Resolve's Image Scaling setting: choose how pictures are scaled to the timeline's size, in the viewer and in renders. The choices are **Sharper**, which keeps edges crisper, and **Bilinear**, the default, which leaves earlier projects exactly as they were. Resolve's Smoother isn't offered: MLT's scaler only knows bilinear and bicubic, so Sharper is bicubic here rather than Resolve's own. It's saved with the project and is one Undo step.

## 0.377.0

- **CIE scope**, Resolve's CIE Chromaticity: a fifth scope (CIE key on the COLOR page and in Workspace > Video Scopes) plots every pixel's colour on the CIE 1931 xy chart, with the Rec. 709 and Rec. 2020 triangles and the D65 white point drawn in. Colours outside the 709 triangle can't be shown on a normal screen. Unlike Resolve, the curved outline of all visible colours isn't drawn.

## 0.376.0

- **Audio channels** in Clip Attributes, Resolve's channel mapping: choose how a file's two sound channels reach the timeline. The options are as recorded, the left channel on both sides, the right on both, both mixed to mono, or left and right swapped. This is useful for a camera that put its lapel mic on one channel only. Clip Attributes now opens for sound-only files too. Subclips follow their file, and it's one Undo step.

## 0.375.0

- **Bin Color**, as in Resolve: right-click a bin in the media pool and choose one of the family's eight colours (or none) under BIN COLOR. The bin's button gets a coloured bar. The colour stays through a rename, goes with the bin, is saved with the project and is one Undo step.

## 0.374.0

- **FAVORITES** in the Effects library, as in Resolve: right-click any tile (a transition, title, generator, effect or audio effect) and choose Add to Favorites. It shows an orange dot and joins the new FAVORITES tab, in the order you add them, where it drags and double-clicks as it does in its own tab. Right-click again to remove it. Favorites are kept for the next time PR7-VE starts.

## 0.373.0

- **Oscillator…** (Timeline menu), Fairlight's test-signal generator: a 1 kHz line-up tone at -18 dBFS (both changeable), white or pink noise at the same level, or a beep once a second. It goes on the armed audio track, else the first unlocked one, from In to Out when both are set, otherwise 10 seconds from the playhead. The signal is written as a WAV and joins the media pool. One Undo step.

## 0.372.0

- **Timecode** in Clip Attributes, as in Resolve: type a file's source start timecode (HH:MM:SS:FF), or leave it empty for none. It's for footage whose camera wrote the wrong one or none at all. The media pool's start and end timecode columns, timecode syncing and the Match Frame's timecode edits all use it, and it's one Undo step.

## 0.371.0

- **Dialogue Matcher** (Timeline menu), as in Fairlight: choose a clip that sounds right and use **Dialogue Matcher: Learn Reference**, then choose the lines that should sound like it (another day, another mic, another room) and use **Match to Reference**. Their tone (the average spectrum, matched band by band within 12 dB) and their speaking level follow the reference. Only the parts where someone speaks are measured, so pauses and room noise don't pull the match. As with Noise Reduction, the matched sound is written as a WAV beside the media, Undo goes back, and Restore Original Sound returns the recording. The learned reference lasts until PR7-VE closes.

## 0.370.0

- **Input Color Space** in Clip Attributes (Resolve Color Management's): mark footage as Sony S-Log3, Panasonic V-Log or ARRI LogC3 and it's turned into normal Rec.709 contrast and colour wherever it's used, on every timeline, before any grade. It uses the COLOR page's own Color Space Transform with simple tone mapping, so highlights roll off instead of clipping. Rec.709 Gamma 2.4 (the default) leaves the picture alone.

## 0.369.0

- **Detect Transients** (Timeline menu), Fairlight's transient detection: PR7-VE finds where sounds start in the chosen audio clips (or the one under the playhead), such as drum hits, words and doors, and marks each with an orange clip marker named Transient. Shift+Up and Shift+Down jump between them, and they move with the clip. A steady hum or quiet noise isn't marked. Running it again replaces the clip's Transient markers; your own markers stay.

## 0.368.0

- **VCA masters**, as in Fairlight: right-click an audio track > VCA Master assigns it to VCA 1-4, and **Timeline > VCA Masters…** has the four master faders with the tracks each one controls. A master turns its tracks up or down on top of their own faders and their automation, without moving them, so the balance inside the group stays as you set it (a fader group moves the faders themselves). Each fader move is one Undo step; 0 dB puts a master back to no change.

## 0.367.0

- **Elastic Wave** (Timeline > Elastic Wave (In to Playhead)), as in Fairlight: put the In on a sound in an audio clip (a word, a hit) and the playhead where it should be, and the sound slides there while the clip's start and end stay put. The audio before it stretches and the audio after it squeezes, with the pitch kept. Doing it again on the same moment moves it again, and other moments can be moved too. PR7-VE writes the stretched sound as a WAV beside the media, as Noise Reduction does, always from the original recording; **Reset Elastic Wave** plays the recording again. The linked picture keeps its timing. A part can shrink to 5 % or grow to 20 times its length. It uses PR7-VE's own stretch rather than MLT's Rubber Band, which plays stretched sound 0.08-0.14 s late.

## 0.366.0

- **Solo Safe** (right-click an audio track > Solo Safe), as in Fairlight: that track keeps playing while other tracks are soloed, for a reference mix, a click track or a guide voice. Muting still silences it, Bounce Mix to Track still holds only the tracks you chose, and the AUDIO page's lane says SOLO SAFE.

## 0.365.0

- **Super Scale** in Clip Attributes (Resolve's, for footage smaller than the timeline): 2x, 3x or 4x with Low, Medium or High sharpness. The enlarged picture is sharpened, with a wider kernel the bigger the factor, so edges stay crisp instead of going soft. Unlike Resolve's, there's no trained model behind it: it sharpens what's there and can't invent detail the file doesn't hold.

## 0.364.0

- **ADR** (Timeline > ADR…), Fairlight's dialogue replacement panel: a cue list for the open timeline (ADD CUE takes the In and Out, or two seconds from the playhead; character and line for each), RECORD TAKE (the In and Out are set to the cue and the take is recorded on the armed track from the cue's In, with the Record Countdown if one is chosen; Record again stops), every take kept under its cue with star ratings, USE TAKE (or a double-click) puts a take back in the cue's place, as one Undo step. Cue lists import and export as CSV with Fairlight's columns (Cue In, Cue Out, Character, Dialogue), timecodes counted from the timeline's starting timecode. Each timeline keeps its own cues, saved with the project.

## 0.363.0

- **Pixel Aspect Ratio** in Clip Attributes (Resolve's): anamorphic footage recorded squeezed sideways is widened back. Choose Square, 4:3 or 16:9 Standard Definition, Anamorphic 1.33x, 1.5x or 1.8x, or Cinemascope 2x; the clip then fills the frame as it was shot, wherever it's used.

## 0.362.0

- **Project Manager** (File > Project Manager…, Shift+1), as in Resolve: every project in the Project Manager's folder (Documents\PR7-VE Projects at first; FOLDER… changes it), newest first, with the recent projects kept elsewhere after them. Choosing one shows its timelines, clips, length and when it last changed. NEW PROJECT asks for a name, makes the project there with the current project's resolution and frame rate, and opens it. OPEN (or double-click), RENAME, DUPLICATE ("<name> Copy") and DELETE work on the chosen project. Delete moves the file to the Recycle Bin and never touches its media; the open project can't be deleted. Names Windows would refuse are caught before anything changes. Renaming the open project keeps working on it under the new name.

## 0.361.0

- **Stylize** (Effects), Resolve FX Stylize: a cartoon look. Colours are flattened into a few bands (Colour bands, 2 to 12), Smoothing first evens out the detail inside shapes while keeping their edges, and Outlines draws dark lines along the edges. Outlines at 0 gives flat colour alone. Each setting can be keyframed like other effects where the filter allows it.

## 0.360.0

- **Record Countdown** (Playback > Record Countdown: Off, 3, 5 or 10 seconds), Fairlight's count-in before a take. With it on, Record counts down in the status line (RECORDING IN 3, 2, 1) and then starts the take as usual, so you have time to get to the microphone. Press Record again during the count to cancel it; nothing is recorded. If no track is armed, it says so straight away instead of after the count. Your choice is remembered.

## 0.359.0

- **Pick Neutral (Gamma)** (Color menu), Resolve's neutral picker: click something in the viewer that should be grey, and the current node's Gamma is balanced so it is. The mid-tones lose their colour cast while blacks and whites stay exactly where they were, and the picked colour keeps its brightness. It works on what that node receives, after the node's own Offset, Temperature, Contrast, Lift and Gain. It says why when the colour is too close to black or white, or too far from grey for the Gamma wheel.
- **Fix: Reset Node Grade from a node's right-click menu works again.** Since 0.143.0 it raised an error instead of resetting: a newer command with the same name, which takes no node, had replaced the one the menu called. Now one command does both: from the menu it resets the node you right-clicked, from Color > Reset Selected Node Grade the node shown. Its colour goes back to neutral; its window and qualifier stay. A new test fails if any name is ever defined twice in one place, so this can't come back unnoticed.

## 0.358.0

- **Enable Deinterlacing** (media pool > Clip Attributes), as in Resolve: for interlaced footage that shows combs on anything that moves, because every other line was recorded a moment later. Ticked, the two halves are put back together, in the viewer, in exported frames and in renders. Files without it are read exactly as before.
- **Fix:** when a render writes nothing and is tried again, the second try now starts from a freshly built timeline (retrying the same one hung on GitHub's Linux runner), and a render that stops moving for two minutes ends with an error instead of waiting forever.

## 0.357.0

- **Motion Blur** (Effects library), Resolve's Motion Effects blur: each frame is mixed evenly with the frames around it, as a longer camera shutter would record it. Still parts stay sharp and moving parts smear. **Shutter** sets how many frames are mixed (1 to 8). It looks the same however you reach a frame, including after a jump, and at the file's first and last frames the end frame is reused. Each extra frame is read from the file again, so long shutters play more slowly.

## 0.356.0

- **Lens Correction** (Effects library), Resolve's Inspector Distortion: straightens lines a lens bends. Positive Distortion undoes a wide lens's barrel (straight edges bulging outwards near the sides), negative a long lens's pincushion. Edge distortion acts mostly near the corners, and Centre X / Y move the lens's middle. It runs FFmpeg's own lens correction, so PR7-VE adds no picture code of its own.

## 0.355.0

- **Resizable panels** on the EDIT page, as in Resolve: drag the gap between the media pool, viewer and inspector to make one wider, or the gap above the timeline to give it more height. PR7-VE remembers the layout. **Workspace > Reset UI Layout** puts every panel back at its default size.

## 0.354.0

- **Split transition** (Effects library > TRANSITIONS), Resolve's Motion transition: the outgoing shot is cut in two through the middle and the halves slide apart, showing the incoming shot in the opening. **Angle** sets the way they part (0: left and right, 90: up and down); ease and length work as on every transition.

## 0.353.0

- **Spin transition** (Effects library > TRANSITIONS), Resolve's Motion transition: the incoming shot turns in over the outgoing one, growing from a speck in the middle to full size while it makes a full turn. **REVERSE** turns it the other way. Ease and length work as on every transition.

## 0.352.0

- **View > Media Pool Thumbnail Size** (Small, Medium, Large, Larger), as Resolve's pool size slider: every thumbnail in the media pool grows or shrinks, and the size is remembered. **Ctrl + mouse wheel** over the pool steps it too. Live Media Preview scrubs across the whole picture at any size.

## 0.351.0

- **File > Export Metadata from Media Pool Clips… / Import Metadata to Media Pool…**, as Resolve's: the chosen clips' metadata (every file's when none is chosen) as a CSV with File Name, Clip Directory and a column per field (Scene, Shot, Take, Keywords, Good Take ...), which spreadsheets and Resolve read. Importing matches rows to clips by file name and folder; an empty cell clears that field, a column that isn't there is left alone, and rows that match no clip are named. One Undo step.

## 0.350.0

- **Timeline > Timeline View Options > Boring Detector…**, as Resolve's: marks picture clips that stay on screen longer than a limit you set (boring: hatched) and ones shorter than another (jump cuts: outlined), on the EDIT and CUT timelines, so a long edit is easy to tighten. Switched-off clips, hidden tracks and adjustment clips are left out; the limits are remembered.

## 0.349.0

- **Image sequences**, as Resolve's media pool: numbered pictures in an unbroken run (plate.1001.png ... plate.1240.png, PNG, JPEG, TIFF, DPX, EXR, BMP, TGA) import as one clip named plate.[1001-1240].png, a picture per frame at the project's rate. Picking any one of them, or several, imports the run once; Import Folders and Subfolders into Bins does the same. A lone numbered picture, or one after a gap in the numbers, stays a still.

## 0.348.0

- **Timeline > Fade In to Playhead / Fade Out from Playhead**, as Resolve's: the clips under the playhead (the chosen ones, else every unlocked video and audio track's) fade in from their start to the playhead, or out from the playhead to their end, picture and sound. If the two fades would overlap, the other one is shortened. One Undo step.

## 0.347.0

- **Fast Review** on the CUT page (and Playback > Fast Review), as Resolve's: plays what the viewer shows, In to Out when marked, else all of it, faster the longer it is. Anything up to 10 seconds plays at its own pace; a longer clip is played through in about 10 seconds (at most 32x), then it stops at its end.

## 0.346.0

- **File > Open Recent Project**, as Resolve's recent projects: the last ten projects opened or saved, newest first, each once. A project that has been moved or deleted is greyed out. **Clear Recent Projects** empties the list.

## 0.345.0

- **Fader groups** on the AUDIO page, as Fairlight's: right-click an audio track's head > **Fader Group** > Group 1 to 4. Moving one member's fader moves the others by the same number of dB, so their balance is kept; muting or soloing one mutes or solos them all. A track whose fader is automated follows its automation instead. The strip shows GROUP n.

## 0.344.0

- **Record Between In and Out** (Playback menu, on by default), Fairlight's punch-in: with the timeline's In and Out both set, Record (Alt+Shift+R) starts at In, and when the playhead passes Out it **stops by itself**, so a retake drops exactly into the marked gap. The take only covers In to Out. Without both marks it records from the playhead as before; untick the option to ignore the marks.

## 0.343.0

- **Sync Bin** (Timeline menu), as in Resolve: finds the other files that were recording at the moment under the timeline's playhead, matched by their source timecode, so a second camera's angle or a separate sound recording turns up without searching. PR7-VE chooses them in the media pool and opens the first in the source viewer **on that same moment**, ready for F9 / F10 or Source Overwrite. Files without a timecode, and clips with a speed change, are left out (it says why).

## 0.342.0

- **Color Space Transform effect** (Effects > EFFECTS), as Resolve FX's: turns a camera's log picture (Sony S-Log3, Panasonic V-Log or ARRI LogC3) into normal Rec.709 contrast and colour on any clip, or on an adjustment clip over several. **Tone mapping** rolls the highlights off gently; set it to 0 to clip them. It uses the same transform as the COLOR page's node, so both give the same picture.

## 0.341.0

- **More media pool columns**, as in Resolve's list view: END TC, FRAMES, FILE NAME, FILE PATH, SIZE and DATE MODIFIED. **Right-click the list's header** to tick which columns show; PR7-VE remembers the choice. The clip name always shows.

## 0.340.0

- **Pitch** in AUDIO FX, as Fairlight's: Semitones and Cents move the pitch and keep the length, on a clip or on a whole track as Track FX (the Inspector's clip Pitch does it for one clip only).

## 0.339.0

- **File > Import Folders and Subfolders into Bins…**, as in Resolve: every media file under a folder comes in, each folder's files in a bin named after its path ("Shoot", "Shoot / Day 2", "Shoot / Day 2 / Cam A"), in natural order. Hidden files and folders with no media are left out, and the pool then shows the first new bin. One Undo takes it all back.

## 0.338.0

- **Fast Noise** in the Effects library's GENERATORS, as Fusion's: soft clouds between a dark and a light colour, with DETAIL (how big the clouds are) and SEED (another pattern). The clouds keep their look at any render size. Unlike Fusion's, they stand still.

## 0.337.0

- **AIFF** on DELIVER, beside WAVE, FLAC and MP3: Apple's uncompressed audio file at 16, 24 or 32 bits. Choosing it switches the audio codec to PCM. Fixed: choosing a video codec and a container together while an audio-only format was selected (for example a preset) always gave MP4 with H.264 and AAC; the choices are now kept.

## 0.336.0

- **Normalize Audio Levels by loudness**, as Resolve's Normalization Mode: besides Sample Peak Program it now offers ITU-R BS.1770-4 and EBU R128 (-23 LUFS) and ATSC A/85 (-24 LKFS). Each chosen clip's integrated loudness is measured and its volume set so it plays at the target. One Undo step, as before.

## 0.335.0

- **FLAC and MP3** on DELIVER, beside WAVE, for sound-only renders: FLAC is lossless at 16 or 24 bits, MP3 takes the usual data rates (320 kb/s unless you choose). Choosing either format switches the audio codec to it; choosing a video codec again goes back to MP4 with AAC.

## 0.334.0

- **Radial gradient** generator, as Fusion's Background: one colour in the middle of the frame fading round to another at the corners. It's in the Effects library's GENERATORS; the TITLE tab sets the middle and end colours.

## 0.333.0

- **LUM MIX** on the COLOR page's primaries bar, as Resolve's: how much the wheels' master rings move only the brightness (100) rather than red, green and blue alike (0). At 100 a brighter Gain no longer makes colours stronger too. It starts at 0, so grades made before look exactly the same.

## 0.332.0

- **Gradient fill for title text**, as Text+'s gradient: the inspector's TITLE tab has a GRADIENT switch, an end colour and an angle. The letters run from their own colour to the end colour across the whole title, so several lines share one gradient. Off, titles look exactly as before.

## 0.331.0

- **10-bit** box on DELIVER, as Resolve's Main10 / 10-bit encoding: H.265, AV1 and VP9 files are written 10-bit (smoother gradients, what HDR deliveries ask for); NVIDIA's encoders too. H.264 and the intermediate codecs keep their own depth, so the box is greyed for them.

## 0.330.0

- **Take Selector** (Timeline > Take Selector), as Resolve's: a timeline clip can hold other takes. Choose a file in the media pool and Add Take from Media Pool, then Next / Previous Take switches what the clip shows, keeping its place and length (its linked sound switches too); each take remembers where it started. Finalize Take keeps the one shown. A take shorter than the clip, or one without sound for a clip with linked sound, is refused with the reason.

## 0.329.0

- **Reset Grade** and **Reset Grades and Keep Nodes** now act on every chosen clip, as Resolve resets each clip chosen in its clip strip; one Undo step. With one clip chosen (or none) they still reset the clip under the playhead.

## 0.328.0

- **Grab All Stills** (Color > Grab All Stills > From First Frame / From Middle Frame), as Resolve's: a still of every video clip on the timeline in one go, graded as it plays and keeping each clip's grade, into the gallery. One Undo step; the playhead stays put.

## 0.327.0

- **Play to Out**, **Play Around Current Clip** and **Play Around Current Selection** in the Playback menu, as Resolve's: from the playhead to the Out; the clip under the playhead, or the chosen clips, with the same pre- and post-roll as Play Around Current Frame, then back to where the playhead was. No keys yet (Workspace > Keyboard Customization gives them one).

## 0.326.0

- **Texture Pop** effect, as Resolve's: fine detail (a weave, skin, leaves) gets more contrast while flat areas and the picture's broad shapes stay as they were. AMOUNT and DETAIL SIZE (finer than Contrast Pop's).

## 0.325.0

- **Gamma tag** on DELIVER, as Resolve's: Gamma 2.2 or sRGB labels the file's transfer differently without touching a pixel, the usual fix for players (QuickTime) that show Rec.709 washed out. Same as standard keeps Rec.709 / Rec.601.

## 0.324.0

- **No sizing / blanking** on DELIVER, as Resolve's Disable sizing and blanking output: the render leaves out the timeline's Output Sizing and Output Blanking, so you can deliver the full frame while the viewer keeps showing them. Saved with your render presets.

## 0.323.0

- **Flat pass** on DELIVER, as Resolve's Enable Flat Pass: tick FLAT PASS and the render leaves out every colour grade (clips, colour groups and the timeline grade), so you can hand the footage on ungraded or compare it with the grade. Saved with your render presets.

## 0.322.0

- **Split edits**, as Resolve's. In the source viewer, Mark > Split Edit > Mark Audio In / Mark Audio Out set the sound's own In and Out beside the picture's. The next insert, overwrite or place on top puts the picture by its In / Out and the sound by these, still in sync: an Audio In before the In starts the sound early (a J cut), an Audio Out after the Out lets it run on (an L cut). Clear Audio In and Out takes them away.

## 0.321.0

- **Lo-Fi** audio effect, as Fairlight's: BIT DEPTH (1 to 16 bits) rounds the sound to a few levels and SAMPLE RATE (down to 1 kHz) holds each sample for several, for the grit of early samplers, games and phone lines. In the Effects library's AUDIO FX, on clips and on tracks.

## 0.320.0

- **Title underline and strikeout**, as Resolve's Text options. The TITLE tab has a LINES row with UNDERLINE and STRIKEOUT keys; the lines are the font's own, in the text's colour, and take the stroke and drop shadow like the letters.

## 0.319.0

- **Title drop shadow colour, angle and opacity**, as Resolve's Text drop shadow. The TITLE tab's Drop shadow section now has ANGLE (which way the shadow falls), OPACITY and a COLOR row beside Distance and Softness. Existing titles look exactly as before: black, 67 %, down and to the right.

## 0.318.0

- **Curve power window** on the COLOR page, as Resolve's: a smooth closed shape drawn through points, for following a face or an object's outline where a polygon would leave corners. Choose CURVE in the Window palette (from a polygon it keeps the polygon's points), then drag each point on the viewer. It softens, inverts, tracks, copies and renders like every other window.

## 0.317.0

- **Variables in the render file name** (DELIVER page), as in Resolve's render settings: type %{Timeline Name}, %{Project Name}, %{Date}, %{Time}, %{Resolution}, %{Frame Rate} or %{Start TC} in FILE NAME and each is filled in when the job is added to the queue (the name field keeps the variables for next time). With ADD TIMELINES…, %{Timeline Name} gives each timeline's file its own name. A misspelt variable is refused before anything is queued, and the field's tooltip lists them.

## 0.316.0

- **Stereo Fixer** (Effects library > AUDIO FX), as Fairlight's: CHANNELS chooses what each side plays (as recorded, swapped, the left on both, the right on both, or both folded to mono), and INVERT LEFT / INVERT RIGHT flip a side upside down, which fixes a microphone wired out of phase. It works on clips and as a track effect.

## 0.315.0

- **False Color effect** (Effects library > EFFECTS), as Resolve FX False Color: the clip's brightness painted in bands, the same bands as the viewer's False Color: crushed blacks, shadows, middle grey, a stop over (skin), highlights and clipping in the family's colours, everything else in dimmed grey. MIX lays it over the picture. Unlike the viewer aid it renders, so it can go on one clip or into a delivered file.

## 0.314.0

- **Gallery albums** on the COLOR page, as in Resolve: the project's stills can be sorted into albums (Stills 1, Stills 2 ...). A list beside GALLERY picks the album shown, and a still you grab or import lands in that album. **Color > Gallery Albums** has New Album, Rename Album… and Delete Album (which takes its stills with it, after asking; the last album stays), and a still's right-click menu has MOVE TO ALBUM…. Every change is one Undo step and the albums are saved in the project.

## 0.313.0

- **USAGE column** in the media pool's list view, as in Resolve: how many timeline clips use each item, counting every timeline and compound clip in the project (a clip's picture and its sound count as two). It updates with every edit and Undo, and a click on its heading sorts by it, so unused media sort to the end.

## 0.312.0

- **File names for individual clips** on DELIVER, as Resolve's "Filename uses": with Individual clips chosen, FILENAME picks CUSTOM NAME + CLIP NAME (as before: "Reel_Interview.mp4"), SOURCE NAME (the clip's own file name: "Interview.mp4") or CUSTOM NAME + NUMBER ("Reel_0001.mp4", "Reel_0002.mp4" ... in timeline order). A name already taken still gets "_2" added. Render presets keep the choice.

## 0.311.0

- **Brightness Flash** transition (Effects > TRANSITIONS, one of Resolve's Fusion transitions): the outgoing shot brightens and burns out to white by the cut, and the incoming shot comes out of the white and settles back to itself. Drag it onto a cut like any transition; its length and ease work as usual.

## 0.310.0

- **OpenEXR sequences** on DELIVER: Format > OpenEXR sequence renders one .exr picture per frame into a folder, as the TIFF, PNG and DPX sequences do. They're written as Resolve writes them by default: half floats (16 bits a channel) with ZIP compression. Export Alpha works with them too and adds an alpha channel.

## 0.309.0

- **Transform** (Effects > EFFECTS, Resolve FX's): a second zoom, pan, tilt and turn that sits among the clip's effects, so it can come before or after any of them (the inspector's Transform always comes after). EDGES sets what fills the frame outside the moved picture: 0 see-through (the tracks below show), 1 the edge pixels stretched, 2 the picture repeated, 3 the picture mirrored. Its settings aren't keyframed; use the inspector's Transform for movement.

## 0.308.0

- **3D Keyer** (Effects > EFFECTS, Resolve FX's): keys out every colour near a KEY COLOUR, measured in colour space rather than by hue alone. RANGE sets how near a colour must be, SOFTNESS fades the edge, and LUMA WEIGHT sets how much brightness counts: low values also take out the shadows and highlights of an unevenly lit screen, 100 keeps them. INVERT keeps only the near colours. Pick the key colour with the swatch, as for Chroma Key.

## 0.307.0

- **EQ analyser** (AUDIO page, as Fairlight's): while the timeline plays, the EQ graph shows the main output's level in 31 third-octave bands behind the curve, so you can see where a boom or a hiss sits before you cut it. The bars fall away when playback stops.

## 0.306.0

- **Wipe styles** (Color > Wipe Style, Resolve's): the reference wipe against a gallery still can now be Horizontal (as before), Vertical, Mix (the two laid over each other), Box (the still in a box in the middle), Venetian Blind or Difference (only what differs shows, brightened; a perfect match is black). **Invert Wipe** (Alt+W) swaps the sides, and Move Wipe Left / Right and Reset move the line, the box's size or the mix. The style is remembered.

## 0.305.0

- **Color Match** (Color > Color Match (ColorChecker)…, Resolve's Color Match palette): film a ColorChecker Classic chart under the shot's light, choose the clip on the COLOR page, then click the middle of the chart's dark skin patch and of its black patch. The current node is set so all 24 patches come out as their published colours: a colour mix in the RGB Mixer plus a black level per channel in Lift (Gamma and Saturation go back to neutral). The chart may be upside down or mirrored, but not turned at an angle. Copy the grade to the other clips shot under the same light. If the clicks miss the chart, it says so and changes nothing.

## 0.304.0

- **Phase meter** (AUDIO page, under LOUDNESS, as in Fairlight): a needle shows how alike the left and right channels of what's playing are. +1 is mono, 0 is wide or one-sided stereo, and anything left of the middle (shown in pink) means one side is upside down and the sound will cancel when a phone or TV plays it in mono, usually a polarity fault on a microphone or an inverted track.

## 0.303.0

- **Pan Sound with Picture** (Timeline menu, like Resolve 19's IntelliTrack panning): the chosen video clips' sound gets Pan keyframes that follow where the picture is across the frame, from its Position keys, or from a tracked power window when node 01 has one. A clip sliding from left to right is heard moving from the left speaker to the right. WIDTH (0-100 %) sets how far the sound may travel; a picture that never moves just gets a fixed pan. One Undo step.

## 0.302.0

- **De-Hummer** (Timeline menu, Fairlight's): mains hum from cables and cheap gear (50 Hz in Europe, 60 Hz in the Americas, and its multiples) is notched out of the chosen audio clips. FREQUENCY AUTO measures which one the sound has; HARMONICS sets how many multiples go (6 covers most buzz), AMOUNT how far down. The notches are a few hertz wide, so a voice's own notes right beside them stay. As with Noise Reduction, the result is written as a new WAV beside the media ("take (hum removed).wav") and the clip plays it; **Restore Original Sound** goes back.

## 0.301.0

- **Digital Glitch** (Effects > EFFECTS, Resolve FX's): bands of the picture torn sideways with red and blue split apart, like a broken digital signal. AMOUNT sets how many bands tear, STRENGTH how far, BLOCK SIZE how tall the bands are, CHANGES A SECOND how often a new set tears, and COLOR SPLIT how far red and blue separate. A frame always tears the same way, so playback, scrubbing and the render agree. Its settings aren't keyframed (each is part of one expression, as Mirrors' are).

## 0.300.0

- **Automatic Dirt Removal** (Timeline menu, Resolve FX Revival's): dust, hairs and specks that last one frame (scanned film, a sensor spot that comes and goes) are replaced from the frames either side. Each frame is compared with its neighbours moved onto it along the measured motion, so moving things don't count as dirt, and only spots that differ from both neighbours while the neighbours agree are changed; everything else stays exactly as it was. STRENGTH sets how faint a speck may be and still be removed. The cleaned footage is written beside the media ("clip Dirt Removed.mp4") and the clip plays it with its grade and effects still live; one Undo step, and **Restore Original Footage** goes back later. Like Optical Flow it's a processing step, not live while playing.

## 0.299.0

- **Smooth Cut** (Effects > TRANSITIONS, Resolve's): put it on a jump cut (a pause or a stumble taken out of one long shot) and, instead of the picture jumping, each frame of the transition is drawn between the two sides with the motion measured between them (0.298.0's Optical Flow), so a head that moved slides to its new place. The frames are drawn from what each side shows (its grade, effects and transform included) the first time the transition plays, then kept, so later plays are immediate; changing either clip draws them again. Six to ten frames suit most jump cuts; it works best when the two sides are from the same shot. From a gap it plays as a cross dissolve.

## 0.298.0

- **Optical Flow retiming** (Timeline > Render Optical Flow, Resolve's Retime Process > Optical Flow): a slowed-down clip no longer stutters (Nearest) or ghosts (Frame Blend). PR7-VE measures how every part of the picture moves between two source frames and draws each in-between frame with things part of the way along, then encodes the slowed clip to a new file beside the media ("clip Optical Flow.mp4", a few frames of handle each side for trims and transitions) and the clip plays it. Its grade, effects and transform stay live. One Undo step, and **Restore Original Retime** goes back later, keeping trims made since. Unlike Resolve it isn't live while playing: it's a processing step, like Render in Place. The linked sound keeps its own speed change.

## 0.297.0

- **Noise Reduction and Voice Isolation** (Timeline menu, as on Resolve's Fairlight page): the chosen audio clips' steady noise (hum, hiss, fans, traffic) is learned from their quietest moments and turned down across the spectrum by REDUCTION; Voice Isolation also turns down everything outside a voice's range (rumble, whine) by AMOUNT. The cleaned sound is written as a new WAV beside the media ("take (noise reduced).wav" / "take (voice).wav") and the clip plays it, keeping its volume, EQ and effects; the original file is never changed. One Undo step, and **Restore Original Sound** goes back later. Unlike Resolve, it isn't live while playing: it's a processing step, like Render in Place (about 4 s per minute of stereo). Resolve's Voice Isolation uses a trained model; this one is spectral noise reduction plus a voice band, so it won't separate two people talking at once.

## 0.296.0

- **Smart Reframe** (Clip menu, as in Resolve): when a clip's picture is bigger than the frame, such as a widescreen clip set to Fill in a vertical timeline, PR7-VE follows what matters in it and pans with Position X / Y keyframes through the whole clip, so the subject stays in view. Resolve finds the subject with its Neural Engine; PR7-VE measures motion and detail in each frame instead (no download, no graphics card needed), smooths the path like a calm camera operator, and never pans past the picture's edge. One Undo step; the keys can be edited afterwards like any others. It says what to do when the whole picture already shows (set Scaling to Fill or zoom in) or the Zoom is keyframed.

## 0.295.0

- **Timecode Window** (Workspace > Timecode Window, as in Resolve): the playhead's timecode in large orange digits in a window of its own, to read from a distance or keep on a second screen. It follows the timeline (with its start timecode) or the source viewer, says which and its name, and the digits grow with the window. Choosing it again closes it.

## 0.294.0

- **Output Sizing** (Color > Output Sizing…, as in Resolve's Sizing palette): one zoom, position, rotation and flip for the whole timeline, after every clip's own transform and before Output Blanking, so a whole cut can be reframed at once. Each timeline keeps its own; Color > Reset Output Sizing puts it back. One Undo step; saved in the project.

## 0.293.0

- **Play Again** (Alt+L, Playback menu, as in Resolve): goes back to where the last playback started and plays it again the same way: at the same speed, and over the same In to Out range when that's what was played. Pressing L again to go faster doesn't count as a new start. If nothing has played yet, it simply plays.

## 0.292.0

- **Compare with Current Timeline** (File menu, as in Resolve): compares the open timeline with the one chosen in the media pool, or asks which one when there are several. Tracks are compared in order (V1 with V1, A1 with A1). Every clip that was added, removed or changed is listed: changed means its settings differ, or it was moved, trimmed or slipped. ADD MARKERS puts a marker on each difference, red for removed, orange for added and pink for changed, with the details in its note. Markers already there are left alone, and adding them is one Undo step.

## 0.291.0

- **DELIVER's audio options**, as in Resolve's Deliver > Audio: Sample Rate (44.1, 48 or 96 kHz), Bit Depth for PCM (16, 24 or 32-bit), Data Rate for AAC and Opus (Automatic, 128 to 320 kb/s) and Channels (stereo, or mono: the mix folded down). Rows that don't apply are greyed (Opus is always 48 kHz), MXF refuses 32-bit PCM, render presets keep them, and the queue shows them for audio-only renders. Until now every render was 48 kHz stereo, AAC at 320 kb/s and PCM at 24-bit; those are still the defaults.

## 0.290.0

- **Bins of your own** in the media pool, as in Resolve: File > New Bin (Ctrl+Shift+N), and in the pool's right-click menu Create Bin With Selected Clips and Move to Bin. Right-click a bin's button to make a new one, rename it or delete it. MASTER still shows everything. Deleting a bin never deletes media: what it held goes back to MASTER. Renaming a bin also updates smart bins whose rules name it. Each change is one Undo step and is saved with the project.

## 0.289.0

- **Create New Timeline Using Selected Clips** (the media pool's right-click menu, as in Resolve): the chosen clips go end to end into a new timeline, in the order the pool shows them, picture and sound linked, and the new timeline opens. It asks for a name ("Timeline 2" and so on). A subclip brings only its own part. It is one Undo step.

## 0.288.0

- **Fade curves**: a clip's fade in and fade out can now bend, as Resolve's fade handles do when you drag their curve. In the inspector's new Fades section (VIDEO and AUDIO), FADE IN CURVE and FADE OUT CURVE go from SLOW (the level stays low and rises late) through STRAIGHT to FAST (it rises early and eases in). Picture and sound fades both follow it, and Paste Attributes carries it with the fades.

## 0.287.0

- **Final Cut Pro 7 XML** (File > Import Timeline / Export Timeline, .xml), the format Resolve writes for Premiere Pro and older Final Cut: every file clip on every video and audio track, at the same frames of the same files, picture and sound linked, dissolves as Cross Dissolves. Import also reads Premiere-style files (clips next to a transition with no start or end of their own, files written once and referred to after). A .xml holding FCPXML is still read as FCPXML; what can't come in (generators, nested sequences) is listed.

## 0.286.0

- **Auto Sync Audio > Based on Timecode** (media pool right-click), as in Resolve: a camera clip and a sound recorder's file (a BWF WAV, which carries the time it started) are joined into a synced clip by their start timecodes instead of by their sound, so it works when the camera recorded no sound at all. BASED ON TIMECODE AND APPEND TRACKS also keeps the camera's own sound, hidden, when it has some. Files without timecode, and recordings that don't overlap the camera clip, are refused with the reason.

## 0.285.0

- **Snapping to clip markers**: with snapping on (N), clips, the playhead and trims now also snap to markers on clips, as Resolve does, so a cut can be dropped straight onto a beat found by Detect Beats. A dragged clip is never pulled by its own markers, and markers trimmed out of view are not targets.

## 0.284.0

- **Detect Beats** (Timeline menu), like Resolve 19's beat markers: choose a music clip and PR7-VE listens to it, works out its tempo and puts an amber marker named Beat 1, Beat 2 ... on every beat, on the clip itself (and its linked picture), so the markers move with it and cuts can be lined up with the music. Running it again replaces its own markers. Tested on click tracks at 90, 120 and 140 beats a minute: every beat within 30 ms.

## 0.283.0

- **A sound file shows its waveform in the source viewer**, as in Resolve: open a WAV, MP3 or other sound-only file from the media pool, Media Storage or a power bin and the viewer draws its waveform, the part already played in orange, In to Out shaded and the playhead as a pink line, so you can see where to mark before editing it in.

## 0.282.0

- **Record sound onto the timeline**, as on Fairlight: right-click an audio track's name and choose Arm for Recording, put the playhead where the take should start and press Alt+Shift+R (Playback > Record). The timeline plays so you can record against it; press Alt+Shift+R again to stop. The take is saved as a WAV (Track Take 1, Take 2 ... never overwriting) in a Recordings folder beside the project, added to the media pool and placed on the armed track from where you started, as one Undo step. It records from Windows' default microphone.

## 0.281.0

- **KEY GAIN and KEY OFFSET** on the COLOR page's qualifier, Resolve's Key Output: Gain scales how strongly the picked colour is selected (0.5 = the node's correction at half strength there) and Offset adds to or takes from the whole selection. They act after Matte Finesse and show in Highlight. Both are one Undo step and are copied with the grade.

## 0.280.0

- **De-Esser** in the AUDIO FX tab, as Fairlight's: it turns down harsh s and sh sounds by compressing only the sound above a Frequency (default 6 kHz), so the rest of the voice keeps its level. Threshold says how loud the hiss must be before it is turned down, Ratio how hard. Measured: a loud 8 kHz tone drops to a seventh, a 300 Hz tone beside it is untouched.

## 0.279.0

- **Choose a gap and delete it**, as in Resolve: click the empty space between two clips and it is outlined; Backspace or Delete closes it, and everything after moves up on every track that ripples, so picture and sound stay in sync. If another track has a clip in that stretch, PR7-VE says so instead of cutting into it (turn that track's Auto Track Selector off, or use Delete Gaps). One Undo step.

## 0.278.0

- **Matte Finesse** for the COLOR page's qualifier, as in Resolve: CLEAN BLACK removes the weak, half-selected parts of the matte, CLEAN WHITE fills in the nearly selected parts, and BLUR RADIUS softens the matte's edge so the grade fades in. The COLOR preview and the render use the same rule.

## 0.277.0

- **Retime Curve** (Clip > Retime Curve, Ctrl+Shift+C, as in Resolve): a curve over the chosen clip shows which source frame each frame of the clip plays, with a dot at every speed point. Drag a dot up or down to choose the frame that point shows: the speeds on either side change to reach it, the clip keeps its length and nothing after it moves. With no speed points yet, the retime controls (Ctrl+R) open as well so you can add some. One Undo step per drag.

## 0.276.0

- **Up / Down on the COLOR page** go to the previous / next clip, as in Resolve: the playhead moves to the start of the clip before or after the one you're grading, in the clip strip's order, so the Clip Filter's choice is followed. On the other pages they stay Previous / Next Edit.

## 0.275.0

- **Clip filter on the COLOR page** (Color > Clip Filter, Resolve's thumbnail timeline filter): show all clips, only the current clip's track, graded or ungraded clips, flagged clips, or clips with markers, in the clip strip and the Lightbox. The clip you're grading always stays in view, and the choice is remembered.

## 0.274.0

- **Markers on source clips** (as in Resolve): press M while the source viewer shows a media pool file and the marker goes on the file itself, not on the timeline (before, M there put a timeline marker at the source's frame by mistake). Shift+Up and Shift+Down step through a file's markers in the source viewer, and the viewer names the one under the playhead. A clip you edit in from the file afterwards carries the markers inside its In..Out as clip markers, so they appear on the timeline at the right frames. Saved with the project; one Undo step each.

## 0.273.0

- **Clip Color in the media pool** (right-click > CLIP COLOR, as in Resolve): mark pool items with one of the eight family colours. The colour shows as a band under the item's picture (a bar in list view), is saved with the project, and timeline clips of that media take it unless they have a colour of their own. Smart bins can pick clips by it (Clip Color is / is not). One Undo step.

## 0.272.0

- **Duplicate Track** (right-click a track's name, as in Resolve): a copy of the track with all its clips and settings, placed right next to it, ready for a second version of an edit or a layered effect. A copy that was linked to sound on another track plays on its own; the original keeps its link. A renamed track's copy is called '<name> Copy'. One Undo step.

## 0.271.0

- **Ripple Node Changes to Selected Clips** (Color menu, as in Resolve): choose several clips, grade one of them, and this copies the node you're working on (its correction, window and qualifier) onto the same node of every other chosen clip, so a whole scene follows one change. Clips with fewer nodes are left alone and the note says how many. It's one Undo step.

## 0.270.0

- **Source timecode and Source Overwrite** (Resolve's): PR7-VE now reads the timecode a camera writes into its files, shown in the media pool's new START TC column. Edit > Source Overwrite (also on the CUT page) puts the source viewer's clip on the track above the clip under the playhead, at the place where their timecodes meet, so a second camera's shot lands in sync with the first. It uses the source's In and Out when they're set, and says why when a file has no timecode, a clip is retimed, or the two recordings don't overlap.

## 0.269.0

- **Grade memories** on the COLOR page (Resolve's Memories A to H): Alt+1 to Alt+8 saves the current clip's whole grade (every node, window and qualifier) as memory A to H, and Ctrl+1 to Ctrl+8 loads it onto the current clip, or onto every chosen clip. They're also in Color > Memories. Memories are saved with the project, and each save and load is one Undo step. Off the COLOR page those keys still cut multicam angles, as before.

## 0.268.0

- **Remove Silence** (Timeline menu; Resolve 20's silence detection, for the timeline): cuts the pauses out of the chosen clips' sound and closes the gaps in one Undo step. A pause is a stretch quieter than the THRESHOLD (-40 dB to start) for at least the SHORTEST PAUSE (half a second), and KEEP EACH SIDE leaves a little of it either side of the cut (a tenth of a second) so words aren't clipped. Picture and sound are cut on every rippling track together, so nothing goes out of sync. With several clips chosen (two microphones, say) a stretch counts only where all of them are quiet. Clips with a speed change are refused. The three settings are remembered.

## 0.267.0

- **Dual viewer** (Resolve's): Workspace > Single Viewer Mode, when unticked, shows two viewers side by side, the source viewer on the left and the timeline's on the right. Click a viewer (or press Q) to make it the live one: it plays, scrubs and takes the transport keys and marks, while the other keeps showing the last frame it had, so you can compare the shot you're about to cut in with the timeline at the playhead. An edit from the source (F9 to F12, Shift+F12, a drag) refreshes the timeline's picture at its new playhead. Drags out of the source start from the left viewer. PR7-VE remembers which mode you used; Single Viewer Mode stays on until you untick it.

## 0.266.0

- **Replace Selected Clip** and **Reveal in File Explorer** in the media pool's right-click menu (Resolve's). Replace points a clip at another file and keeps every edit made with it: positions, trims, effects, grades and keyframes stay, and the timeline plays the new file at the same source frames. It refuses a file that is too short for the frames the timelines use (and says how many), one with no picture where the clip has one, or no sound where its sound is used. The clip's subclips follow it; a name that was the old file's name becomes the new one's. Reveal opens File Explorer with the file chosen.

## 0.265.0

- **Source Tape** on the CUT page (Resolve's): the SOURCE TAPE key lays every clip in the media pool's bin end to end in the viewer, so you scrub the whole shoot as one long tape instead of opening clips one by one. Mark In and Out anywhere on it: an edit (SMART INSERT, APPEND, the F keys, a drag onto the timeline) takes the one clip under the In mark, or under the playhead, with its own frames; an Out on a different clip is ignored. F on the tape finds that frame on the timeline. Removing a clip that is on the tape closes it.

## 0.264.0

- **Invert Polarity** (Fairlight's input Ø): each AUDIO page strip has a Ø key beside M and S, and the track menu has Invert Polarity (Ø). It turns the track's wave over before EQ and everything else, so two microphones that cancel each other add up again, and an inverted twin of a sound cancels it. Each switch is one Undo step. Fairlight's track delay is not offered: neither SoX's delay nor FFmpeg's adelay runs through this MLT.

## 0.263.0

- **Sound Library** (Fairlight's): MEDIA STORAGE has FOLDERS and SOUNDS. In SOUNDS, ADD FOLDER… indexes a folder of sound effects or music (sub folders too) once, and every project sees the same library. Type words to search by name, pick ALL LIBRARIES or one, double-click a sound to hear it in the source viewer, and edit it in or press ADD TO MEDIA POOL: only then is it imported. RESCAN finds files added since; REMOVE forgets a library and never touches its files.

## 0.262.0

- **Film Look Creator** in the Effects library, after Resolve's: one effect for a film print's look, with Fade (milky lifted blacks), Halation (the red-orange fringe round bright lights), Bloom (a soft glow), Grain, Vignette and Gate Weave (the frame drifting a little in the gate). Each setting at 0 leaves its part out, and every part runs as the effect it is.

## 0.261.0

- **Latch automation** on the AUDIO page, Fairlight's third mode: the AUTO key now steps READ, TOUCH, LATCH. In LATCH a fader or pan you let go while playing keeps writing the value you left it at until playback stops (Touch puts the old value back at once); take it again and the same write carries on. Stopped, it changes the value under the playhead as Touch does. One Undo step takes the whole write back.

## 0.260.0

- **Pan automation** on the AUDIO page, as Fairlight's: with AUTO · TOUCH chosen, moving a track's pan while playing writes it along the timeline (the old pan comes back when you let go), and stopped it changes the pan written under the playhead. AUTO · READ plays it back and won't let a drag undo it by accident; the pan knob turns with the playhead. The track's menu has Clear Pan Automation. Each touch is one Undo step.

## 0.259.0

- **Automation curves** on the AUDIO page, as Fairlight shows them: the new CURVES key above the timeline draws each track's fader automation across its lane (a dashed line at the fader's level on a track without any). Drag a point to change its level and move it in time (it stays between its neighbours), Alt+click the line for a new point, double-click a point to remove it; each is one Undo step and plays at once. The track head shows the level at the playhead and AUTO when the track is automated.

## 0.258.0

- **Fixed: question boxes failed instead of opening** (since 0.125.0). Closing PR7-VE or opening another project with unsaved changes, closing while a render runs, Delete Render Cache, removing clips that are in use, making proxies again, deleting a power bin, New Multicam Clip and several other boxes stopped with an error instead of asking, because one of the questions (the Clone Tool's) loaded the box's code in a way that hid it from all the others. Every question now opens as it should. A new test checks that no part of PR7-VE can repeat this, and opens the real Save / Don't Save box.

## 0.257.0

- **Fader automation** on the AUDIO page, as Resolve's Fairlight Touch mode: the new AUTO key above the mixer switches between READ and TOUCH. In TOUCH, move a track's fader while the timeline plays and the moves are written as keyframes on that track; when you let go, the level goes back to what it was before, so only the stretch you touched changes. Stopped, a fader move on an automated track changes the key under the playhead. In READ the track plays its written levels and its fader moves on its own with the playhead; a drag on it is refused (with a note) so nothing is overwritten by accident. A whole touch is one Undo step, the keys are saved with the project, and the track's menu has Clear Fader Automation.

## 0.256.0

- **Text on a circle** (Fusion's Text+ Circle layout): the TITLE tab's CIRCLE knob sets the letters round a circle of that radius, each letter standing upright on it, and CIRCLE ANGLE turns the line round it (90 = centred on the top, 0 = the right, -90 = the bottom). More lines go on smaller circles inside. Stroke, shadow, Write On, the letter animation and the In / Out animations all still work. The TITLES library has a ready-made Circle title.

## 0.255.0

- **Grade keyframes** on the COLOR page, as Resolve's: Color > Keyframes > Add Static Keyframe (Ctrl+[) or Add Dynamic Keyframe (Ctrl+]) keys the clip's grade at the playhead. The wheels, curves, nodes and every other control then change the keyframe in force at the playhead (the label beside VERSION says which, e.g. KEY 2/3 · STATIC). A static keyframe changes the grade at once; a dynamic one dissolves its grade into the next keyframe's over the frames between them, so a shot can warm up slowly or follow a light coming on. Previous / Next Keyframe jump between them; Delete Keyframe and Delete All Keyframes remove them, and the clip keeps the grade in force. Keyframes stay on their frames when the clip is trimmed, are saved with the project and undo like any edit.

## 0.254.0

- **Gamut Mapping** in the EFFECTS tab, as Resolve's: colours more saturated than SATURATION LIMIT are eased back inside it, starting softly at KNEE (a share of the limit), so loud reds and oranges stay legal for broadcast or simply calmer. Hue, brightness, gentle colours and greys stay exactly as they were.

## 0.253.0

Letter animation (Fusion's Text+ Follower): a title's ANIMATION section has a new LETTERS choice. With Fade in, Rise, Drop or Grow each letter arrives on its own, one after another from the first: it fades in while rising from below, dropping from above or growing from its middle, and slows as it lands exactly where it sits in the finished title. LETTER LENGTH is how long each letter takes and LETTER DELAY how many frames the next one starts after it, so a short delay ripples the word in and a long one types it out. It works with the title's In / Out animation, fades, stroke and shadow; after the last letter lands the title is one still picture again.

## 0.252.0

Shape Mask keyframes (Fusion's animated masks): a Shape Mask's Center X / Y, Width, Height, Angle and Softness now have ◀ ◆ ▶ keys in the inspector, so a mask can move across the picture, grow from nothing, turn or soften over a shot, with the same easing and KEYFRAMES lane rows as any key. The mask is drawn for every frame of the clip and held at the first and last keys outside them; a tracked mask moves by its tracking on top of the keys.

## 0.251.0

Matte composite modes (Resolve's Alpha, Inverted Alpha, Lum and Inverted Lum): the inspector's Composite Mode list now ends with four modes that turn a clip on an upper track into a matte for the picture below it. The matte clip itself isn't seen: with Lum the picture below shows where the matte is bright and goes black where it is dark (grey shows it part way), with Alpha it shows wherever the matte has a picture and not where it is see-through, and the Inverted modes do the opposite. Put a title over footage and set it to Alpha to fill the letters with the video, or use a shape, a gradient or a black-and-white clip as a moving cut-out. Like the other modes it is done by frei0r's cairoblend (the matte is laid on with Multiply), so it renders the same in the viewer and in DELIVER.

## 0.250.0

Keyframes on effect settings (Resolve's keyframes on Resolve FX): settings of the inspector's EFFECTS that can change smoothly over time now have the same ◀ ◆ ▶ keys as Transform. Press ◆ to key a setting at the playhead; once it has a key, changing it at another frame makes another key, so a blur can grow, a glow can swell or a key can open up over a shot. ◀ and ▶ jump between its keys, [ and ] include them, and the timeline's KEYFRAMES lane shows each keyed setting as its own row named after the effect, with the easing menu as for any key. The keys follow their effect when you reorder or remove effects, and Paste / Remove Attributes carry them. Settings that are switches, colours or effects that draw their own pictures can't be keyed; every setting that can was rendered with keys and checked against the same value set by hand.

## 0.249.0

Track Shape Mask (Fusion's tracker on a mask): put a Shape Mask over something that moves, for example a face or a sign, choose the clip, park the playhead on a frame where the mask sits right and use Timeline > Track Shape Mask. PR7-VE follows what is inside the mask through the whole clip, forwards to its end and back to its start, and the mask moves with it when the clip plays and renders. The tracker reads the clip's own picture, so other tracks and the clip's effects don't confuse it. Tracking again replaces the frames it covers; Timeline > Clear Shape Mask Tracking puts the mask back where you placed it. Both are one Undo step. With Invert and a blurred copy of the clip under it, this blurs a moving face or number plate.

## 0.248.0

Shape Mask (Fusion's Ellipse and Rectangle masks, as an effect): drop Shape Mask from the EFFECTS tab on a video clip and only the part inside an ellipse or a rectangle stays; the rest becomes see-through, so the tracks below show round it. Use it for a round picture-in-picture, a cut-out face, a soft spotlight or a split screen. Center X / Y place it, Width and Height size it (equal values make a circle or a square on any frame), Angle turns it, Softness feathers the edge and Invert keeps the outside instead. The mask moves with the clip when you transform it.

## 0.247.0

Shapes (Fusion's Rectangle and Ellipse, as generators): the Effects library's GENERATORS tab now has Rectangle and Ellipse. Drop one on a video track and it is a filled shape in the family's colours that you can size (the inspector's SHAPE Width and Height, in project pixels), place with Position, round with Corner (rectangles start square), outline with the title's Stroke and colour, fade, animate In / Out like a title, keyframe, track with Match Move and composite with any blend mode. Use them for lower-third bars, highlight boxes, picture frames or simple graphics without leaving PR7-VE.

## 0.246.0

Match Move (Fusion's Tracker onto a clip's position, the Fusion-lite tracker): place a title, a logo or any picture over something in your footage, choose it, put the playhead there and use Timeline > Match Move. PR7-VE follows that spot through the footage under it, from the playhead to both ends of where the two clips overlap, and gives the clip a Position X / Y keyframe on every frame, so it stays stuck to the spot as the camera or the subject moves. The tracker reads the picture with your clip switched off, so it follows the footage, not the title. It is one Undo step, and keyframes you set outside the tracked frames are kept. If the tracker loses the spot it says how far it got.

## 0.245.0

Animated titles (Resolve's animated Text+ templates, the first part of a Fusion-lite): every title now has an ANIMATION section in the inspector with an In and an Out animation and their lengths. Fade, Slide left, Slide right, Rise, Drop, Grow and Shrink each name a direction of travel, and the Out animation carries on the way the In one arrived (Rise comes up from below and leaves upwards). Arrivals slow down as they land, exits speed up as they go. Three new templates in the Effects library use them: Lower third slide, Rising title and Pop title. Cutting a title with the blade keeps one arrival and one exit. The title picture is drawn once whatever the timing, so changing an animation is instant.

## 0.244.0

The CUT page (Resolve's quick-edit page, Shift+3, first in the page bar): the media pool and the viewer on top, then a row of edit keys and two timelines. The upper timeline always shows the whole programme; the lower one is zoomed in and keeps the playhead in its middle, so you see the edit you are on in detail. SMART INSERT puts the source (or the pool's chosen clip) in at the edit point nearest the playhead, so you never cut a clip in half by accident; APPEND, RIPPLE OVERWRITE, CLOSE UP and PLACE ON TOP work as on the EDIT page. Both timelines share the EDIT page's selection, tracks and Undo. The media pool's import key now sits in the pool's own search row, so the five tabs above it always fit.

## 0.243.0

Text-based editing (Resolve 19's Audio Transcription): right-click a clip in the media pool and choose Audio Transcription, then Transcribe. Whisper reads its words (on the NVIDIA card when it can) and they are kept in the project, so it is done once per clip. The new TEXT tab beside the media pool shows them as paragraphs. Click a word and the source viewer jumps there; drag over words and they become the source's In and Out, so INSERT, APPEND or F9 to F12 edit exactly that sentence into the timeline. The search finds words (Enter goes to the next one), and while the clip plays the word being spoken is underlined. Show Transcript and Clear Transcription are in the same menu; Undo takes a transcription back.

## 0.242.0

Create Subtitles from Audio (Resolve 18.5's): Timeline > Create Subtitles from Audio… listens to the timeline as it plays (In to Out when both are set) and writes what is said as captions on a new subtitle track, one Undo step. Choose the language (or Auto), CHARACTERS PER LINE (42 as Resolve), single or double lines and a gap between subtitles; a caption ends at a sentence end or a pause. The speech engine is OpenAI's Whisper (faster-whisper), run on your NVIDIA card when it can, else on the processor. Its models aren't installed with PR7-VE: the one you choose (Tiny 75 MB ... Large 3 GB, Small by default) downloads once from Hugging Face the first time and is used from your computer afterwards; the dialog shows which still need downloading.

## 0.241.0

Hardware decoding (Resolve's Decode Options): Playback > Hardware Decoding chooses which decoder reads your video files for the viewer and for DELIVER's renders. AUTOMATIC (the default) uses the NVIDIA card when it can (NVDEC: H.264, H.265, AV1 ...), then on Windows Direct3D 11 (any graphics card), else the processor; NVIDIA uses only the NVIDIA card; OFF always uses the processor. Each decoder is tried once in a separate process when PR7-VE starts, so a driver problem can never take the window down, and if the card can't decode a file, the processor does: a frame is never lost.

## 0.240.0

Mirrors (Resolve FX): one side of the picture is reflected onto the other across a line. ANGLE turns the line (at 0 the right side is kept and mirrored onto the left; 90 keeps the top) and POSITION X / Y move it away from the middle. The older Mirror effect still flips the whole picture.

## 0.239.0

HSL Keyer (Resolve FX): keys out the colours inside a hue, saturation and luminance range, so the tracks below show through there. HUE and HUE WIDTH pick the band of colours (it wraps round red), SATURATION LOW leaves greys alone, LUMINANCE LOW / HIGH leave out shades too dark or too bright, SOFTNESS fades the edges, and INVERT keeps only the chosen colours instead.

## 0.238.0

Color Stabilizer (Resolve FX): evens out colour and brightness that drift from frame to frame, for example when a camera's white balance or exposure hunts, or the light changes as clouds pass. PR7-VE measures each frame's average colour once (kept for the file) and pulls every frame towards the average of the frames around it. SMOOTHING sets how many frames that average spans, and STRENGTH how far frames are pulled. Turn BRIGHTNESS TOO off to even out the colour only and keep the exposure changes.

## 0.237.0

Video Collage (Resolve FX): the clip shrinks into one cell of a grid. COLUMNS and ROWS set the grid (up to 8 x 8), COLUMN and ROW pick the cell counted from the top left, and GAP leaves space between the cells and round the edge. The picture fills its cell without being squashed (its sides are trimmed when the cell is narrower), and the tracks below show round it, so clips on several tracks with different cells make a collage.

## 0.236.0

Chromatic Aberration Removal (Resolve FX): when a lens draws red or blue slightly larger or smaller than green, coloured fringes grow towards the edges of the picture. RED / CYAN and BLUE / YELLOW scale those two colours back about the middle of the frame (up to 5 % each way) so they sit on green again; green and the middle of the picture are untouched.

## 0.235.0

Motion Trails (Resolve FX): moving things leave fading copies of themselves behind. TRAIL FRAMES sets how far back the trail reaches (2 to 48 frames), STRENGTH how bright it is. The trail is made from the clip's own earlier frames, so it is the same after a seek or a jump, and before the clip's first frame the first frame is held.

## 0.234.0

- **Dehaze** in the EFFECTS tab, as Resolve FX's: haze, fog and smog are lifted, so contrast and colour come back to
  the distant parts of a shot. STRENGTH sets how much of the haze is taken away, HAZE LEVEL how bright the haze is
  (lower it for a grey, dull haze). Parts of a clear picture with a deep colour are left as they were.

## 0.233.0

- **Edge Detect** in the EFFECTS tab, as Resolve FX's: the outlines of shapes drawn light on black. STRENGTH
  brightens the lines, THRESHOLD drops faint edges (texture, noise) and keeps the strong ones, and BLEND keeps the
  original picture under the lines.

## 0.232.0

- **JPEG Damage** in the EFFECTS tab, as Resolve FX's: the look of a picture saved at a very low quality. Lowering
  QUALITY flattens every square block on the frame's grid and bands the colours into coarse steps; BLOCK SIZE sets
  how big the squares are. Quality 100 leaves the shot alone.

## 0.231.0

- **Watercolor** in the EFFECTS tab, as Resolve FX's: the shot painted in watercolour. BRUSH SIZE smooths away the
  detail inside shapes while keeping their edges, WASH flattens the colours into soft areas, PALENESS lifts the darks
  towards white paper, and PAPER adds a grain that stays still from frame to frame instead of crawling.

## 0.230.0

- **Four Color Gradient** in the GENERATORS tab, as Resolve's: a full-frame picture blended between four colours,
  one in each corner. The inspector's TITLE section shows TOP LEFT, TOP RIGHT, BOTTOM LEFT and BOTTOM RIGHT swatches
  (any colour through the picker). The corner pixels are exactly those colours and the middle is the four averaged.

## 0.229.0

- **Dead Pixel Fixer** in the EFFECTS tab, as Resolve FX's: stuck (always bright) and dead (always dark) single
  pixels from a camera's sensor are filled in from the pixels round them. It finds them by itself: a pixel brighter or
  darker than every one of its neighbours by more than THRESHOLD is fixed, so detail, edges and even one-pixel lines
  are left alone.

## 0.228.0

- **Aperture Diffraction** in the EFFECTS tab, as Resolve FX's: the brightest lights grow star-shaped streaks, as a
  camera's iris blades draw them. IRIS BLADES sets the star (an even number of blades gives as many spikes, an odd
  number twice as many, as real lenses do), ROTATION turns it, RAY LENGTH sets how far the streaks reach, THRESHOLD how
  bright a light must be and BRIGHTNESS how strong the streaks are.

## 0.227.0

- **Lens Reflections** in the EFFECTS tab, as Resolve FX's: the brightest lights in the shot leave ghosts mirrored
  through the middle of the frame, as a lens' inner reflections do: a lamp at the top left lights soft spots towards
  the bottom right. THRESHOLD picks how bright a light must be, BRIGHTNESS how strong the ghosts are, SOFTNESS how
  blurred.

## 0.226.0

- **Beauty** in the EFFECTS tab, as Resolve FX's: skin and fine texture are evened out while clear edges (eyes, lips,
  outlines) stay sharp. SMOOTHING sets how far it reaches, EDGE THRESHOLD how strong an edge must be to be kept, and
  AMOUNT mixes the result with the shot.

## 0.225.0

- **Fixed: light effects stacked on one clip.** A Glow, Halation, Light Rays or Lens Reflections placed after another
  effect that works on part of the picture (Tilt-Shift Blur, Sharpen Edges, Film Damage, another Glow ...) lit the
  whole shot grey instead of adding its light: MLT handed the second effect the first one's picture in the wrong
  format. Each now adds its own light, and an effect used alone renders exactly as before.

## 0.224.0

- **Soften & Sharpen** in the EFFECTS tab, as Resolve FX's: SMALL, MEDIUM and LARGE TEXTURE each sharpen (above 0)
  or soften (below 0) detail of their own size, so fine skin texture can be eased while larger shapes get crisper.

## 0.223.0

- **Chromatic Adaptation** in the EFFECTS tab, as Resolve FX's: white balance the way the eye adapts. Light shot at
  the SOURCE colour temperature (3200 K tungsten, say) is shown as if lit at the TARGET's (6500 K daylight), worked out
  in linear light with the Bradford transform, so colours shift together instead of being tinted. STRENGTH mixes it in.

## 0.222.0

- **Ring Modulator** in the AUDIO FX tab, Fairlight's: the sound is multiplied by a tone at FREQUENCY, giving metallic,
  robotic voices and bell-like clangs (a 1 kHz tone at 300 Hz becomes 700 Hz and 1.3 kHz). MIX keeps part of the dry
  sound.

## 0.221.0

- **Multiband Compressor** in the AUDIO FX tab, Fairlight's: the sound is split into LOW, MID and HIGH bands at
  the two crossovers and each band has its own threshold, so a boomy low end or harsh top comes down without
  squashing the voice in the middle. RATIO is shared by the three bands.

## 0.220.0

- **Patch Replacer** in the EFFECTS tab, as Resolve's Resolve FX Revival: a round patch copied from a clean SOURCE
  place covers the TARGET place (a blemish, a logo, a sensor spot); SIZE sets the patch, SOFTNESS feathers its edge.
- Fixed on the way: geq's alpha expression is made from the picture's by swapping its p( samples; a plain text swap
  would also have broken clip( (no earlier effect used it, so nothing played wrongly).

## 0.219.0

- **Vibrato** in the AUDIO FX tab, Fairlight's Modulation: the pitch wavers up and down at RATE, by DEPTH, like a
  singer's vibrato or a worn tape. (Tremolo, which wavers the loudness instead, was already there.)

## 0.218.0

- **Soft Clipper** in the AUDIO FX tab, as Fairlight's: rounds loud peaks off under THRESHOLD the way tape or a
  valve amplifier does, instead of cutting them flat, so a loud mix gets warmer and safer without a hard edge. Sound
  below the threshold passes nearly as it was; OUTPUT turns the result up or down. Works on clips and in Track FX.

## 0.217.0

- **Deflicker** in the EFFECTS tab, as Resolve's: evens out brightness that jumps from frame to frame, from
  flickering lamps or time-lapses. PR7-VE measures every frame of the file once (the first time takes a moment on long
  files) and brightens or darkens each frame towards the average of its neighbours. SMOOTHING sets how many frames are
  averaged; STRENGTH how far each frame is moved.

## 0.216.0

- **Film Damage** in the EFFECTS tab, as Resolve's: makes a shot look like an old film print. SCRATCHES draws thin
  light lines that jump to a new place many times a second, DUST adds dark specks, AGE fades the colours towards a
  warm brown print, and SOFTNESS takes the edge off the picture. The marks are the same each time you play a frame
  again, so a render matches what you saw.

## 0.215.0

- **Sharpen Edges** in the EFFECTS tab, as Resolve's: sharpens only where the picture has edges, so flat areas,
  skin and noise aren't made grainier the way the plain Sharpen makes them. AMOUNT and RADIUS work as Sharpen's;
  THRESHOLD decides how strong an edge must be before it's sharpened (higher = only the clearest edges).

## 0.214.0

- **Alpha Matte Shrink and Grow** in the EFFECTS tab, as Resolve's: put it after a keyer (Luma Keyer, the chroma
  key) to move the see-through edge. Below 0 pulls the edge in, losing a coloured fringe round the subject; above 0
  pushes it out. Effects run top to bottom, so it acts on whatever the keyers above it took out.

## 0.213.0

- **Lens Blur** in the EFFECTS tab, as Resolve's: a camera's out-of-focus look. Each point spreads into a flat round
  disc (as a lens does), not the soft cloud of the ordinary Blur, so lights turn into round highlights. RADIUS sets
  the disc's size.

## 0.212.0

- **Drop Shadow** in the EFFECTS tab, as Resolve's: a clip that's been made smaller, moved, rotated or cropped casts
  a soft shadow on what's under it. STRENGTH sets how dark, DISTANCE how far it falls, ANGLE which way (0 = right,
  90 = up; it starts down and to the right) and SOFTNESS how soft its edge is. The shadow follows the clip's
  keyframed moves and fades out with it; a clip that fills the frame has nothing to cast it on.

## 0.211.0

- **Blanking Fill** in the EFFECTS tab, as Resolve's: a picture of another shape (a phone's upright video in a wide
  timeline) gets its black bars filled with its own picture, blown up to cover the frame, blurred and dimmed. BLUR and
  BRIGHTNESS set how soft and how dark the fill is; the picture itself stays sharp. It works on Fit clips; a clip
  that already fills the frame is left alone.
- **Fixed: Tilt-Shift Blur and power windows did nothing on clips set to Stretch or Crop scaling.** Their frames carry
  a squeezed pixel shape, and the effect's masked copy was fitted back into the picture's box. A test now blurs a
  picture under every scaling mode.

## 0.210.0

- **Kaleidoscope** in the EFFECTS tab, as Resolve's: the picture in mirrored slices around a point. SEGMENTS sets how
  many, ANGLE turns the mirrors and CENTRE X / Y move the point.
- **Fixed: scrolling the Effects library could close PR7-VE.** The Waviness, Ripples, Vortex, Dent and Light Rays tiles
  (since 0.185.0 to 0.190.0) failed while being drawn, and the half-drawn picture crashed the program. They draw
  again, and a tile that fails to draw now shows plain instead of crashing; a test draws every tile in the library.

## 0.209.0

- **Bounce Mix to Track** (Timeline menu), as Resolve's Fairlight command: the chosen audio tracks' mix (their clip
  levels, EQ, dynamics, Track FX, faders and pans, and MAIN's level and limiter) is rendered to a 24-bit WAV and laid on
  a new audio track where it began, so a finished mix becomes one clip. With In and Out set only that stretch is
  bounced. The bounced tracks are muted afterwards unless you untick it (playing both would double the sound). The WAV
  goes to a Bounces folder beside the saved project, or a folder you choose. One Undo step.

## 0.208.0

- **Color Compressor** in the EFFECTS tab, as Resolve's: colours near one hue are drawn together onto it, e.g. to
  even out skin tones or make a sky one blue. HUE is the colour to draw towards, RANGE how far either side it reaches,
  and COMPRESS how far they move (100 = right onto it for the nearer half of the range, fading out towards its edge).
  Greys and the light of each colour are kept.

## 0.207.0

- **Pencil Sketch** in the EFFECTS tab, as Resolve's: the shot's edges drawn as dark pencil strokes on white paper.
  LINE STRENGTH sets how dark the strokes are, and IGNORE TEXTURE softens the picture first so fine texture (grain,
  specks, leaves) draws no lines and only the shapes do.

## 0.206.0

- **Abstraction** in the EFFECTS tab, as Resolve's: detail is smoothed away and the picture is drawn in a few flat
  colours, for a painted or poster look. SMOOTHING sets how much small detail goes (edges stay sharp) and COLOURS how
  many colours each frame keeps. A still shot keeps the same colours on every frame.

## 0.205.0

- **Vocal Channel** in the AUDIO FX tab, as Fairlight's: a voice's channel strip in one effect. LOW CUT takes away
  rumble and handling noise, WARMTH lifts or thins the body of the voice (200 Hz), PRESENCE makes words clearer
  (4 kHz) and COMPRESSION holds the loud parts down so the voice sits evenly.

## 0.204.0

- **Dialogue Leveler** in the AUDIO FX tab, as Fairlight's: quiet words are brought up and loud ones down towards
  one level, so a voice that drifts away from the microphone stays even. TARGET is the level it aims for, MAX BOOST and
  MAX CUT limit how far it moves, SILENCE BELOW keeps the hiss between words from being pulled up, and SMOOTHING sets
  how gently the level changes. It goes on clips (it reads each clip's own sound), not on tracks.
- FFmpeg's own levelers can't run inside the engine, so PR7-VE works the gain out from the clip's measured sound, the
  way Ducking does, and plays it as the clip's volume.

## 0.203.0

- **Highlight modes** (Color > Highlight Mode), as in Resolve: **Highlight** shows the current node's chosen part in
  colour and the rest grey (as Shift+H did), **Highlight B/W** shows that choice as a black and white matte, and
  **Highlight Difference** shows what the clip's grade changes, brightened so small changes show (black = unchanged).
  The choice is remembered and turns Highlight on.

## 0.202.0

- **Add Outside Node** (Alt+O on the COLOR page, also in the Color menu and the node's right-click menu), as in
  Resolve: a new node that grades everything *outside* the current node's window or qualifier, e.g. brighten a face in
  node 01's circle, then darken the rest in the outside node. It follows that node's key: move or reshape the window and
  the outside moves with it. The node is marked OUTSIDE. Alt+O on the EDIT page is still Clear Out.
- An outside node takes one key: a node with both a window and a qualifier is refused, with the reason (put the
  qualifier in a node of its own first).

## 0.201.0

- **Lens Flare** in the EFFECTS tab, as Resolve's: a light's glow with its halo and reflections ("ghosts") along the
  line from the light through the middle of the frame, as a real lens makes them. LIGHT X / Y place the light, SIZE
  scales the whole flare and BRIGHTNESS sets how strong it is (0 = none). Drawn in the family's pearl, peach, orange and
  pink.

## 0.200.0

- **WebM** on the DELIVER page, as Resolve offers it: VP9 picture (AV1 also fits) with Opus sound, for the web.
  VP9 and Opus also go in MKV. The quality setting and RESTRICT TO work for VP9 as for H.264.
- Tests: closed windows are now freed after each test (they stayed in memory, about 60 MB each, and the whole
  suite in one process ran out of memory).

## 0.199.0

- **Analog Damage** in the EFFECTS tab, as Resolve's: an old videotape look. NOISE adds moving noise, COLOUR BLEED lets
  red run to the right of edges, TAPE SOFTNESS blurs sideways only, and SCAN LINES darkens every third row.

## 0.198.0

- **Gamut Limiter** in the EFFECTS tab, as Resolve's: WHITE % holds the brightest parts down, BLACK % lifts the
  darkest, and SATURATION % holds colour in, so a clip stays inside broadcast limits. At its defaults it does nothing.

## 0.197.0

- **Limiter** in the AUDIO FX tab, as Fairlight's: drop it on a clip, or add it to a track's Track FX. Peaks never
  pass the CEILING (default -1 dB); INPUT GAIN turns a quiet clip up into it, and RELEASE sets how fast it lets go.

## 0.196.0

- **Shared Nodes** (COLOR page), as in Resolve: right-click a node (02 or later) and choose SAVE AS SHARED NODE,
  or Color > Save Current Node as Shared Node. Color > Add Shared Node… puts it into another clip after the current
  node. Change the node in any clip and every clip holding it follows: its grade, window, qualifier and name. Each
  clip keeps its own on / off switch. UNLOCK NODE in the node's menu lets one clip go its own way. The strip marks
  shared nodes SHARED. Saved in the project, and every change is one Undo step for all the clips together.

## 0.195.0

- **Prism Blur**, as in Resolve: an effect that softens the picture and splits its colours apart, red one way and
  blue the other, like light through a prism. BLUR sets how soft, COLOUR SPREAD how far apart the colours go, and
  ANGLE which way.

## 0.194.0

- **False Color**, as in Resolve, in View > False Color: the viewer shows the picture's brightness as bands instead
  of the picture, so exposure is easy to judge. Crushed blacks are deep pink, middle grey pink, one stop over (light
  skin) peach, bright highlights orange and clipping red; everything else is grey. Resolve uses blue, green and purple
  here, which the family's colours don't allow. Only the viewer changes: the scopes, renders and your clips don't.

## 0.193.0

- **Video Scopes window**, as in Resolve: Workspace > Video Scopes (Ctrl+Shift+W) opens the scopes in a window of
  their own, so you can watch the waveform, parade, histogram or vectorscope on every page, not only on COLOR. They
  follow what the viewer shows, including the source viewer and the COLOR page's graded picture. While playing, the
  scopes update about ten times a second, so playback isn't held up. The window remembers which scope you chose.

## 0.192.0

- **Grid**, as in Resolve: an effect that draws lines over the picture in square cells, for framing and layout.
  CELLS ACROSS sets how many cells fit across the picture, and you can also set LINE WIDTH, OPACITY, OFFSET X / Y
  (moves the grid by part of a cell) and LINE COLOUR. The lines stay in the same places at any render size.

## 0.191.0

- **Contrast Pop**, as in Resolve: an effect that adds local contrast, so textures and shapes stand out while flat
  areas stay as they were. AMOUNT sets how strong it is, SIZE how wide an area each pixel is compared with.
- **Fixed: Midtone Detail did nothing at HD sizes.** It used a sharpening mask wider than FFmpeg accepts above about
  430 lines, and MLT then quietly played the clip without it (so 720p and 1080p projects were never affected). The
  mask is now capped at FFmpeg's limit, and a new test renders at 1080p to catch this.

## 0.190.0

- **Light Rays**, as in Resolve: an effect that sends rays of light streaming from the bright parts of the picture,
  away from a centre you choose. THRESHOLD picks how bright a part must be to shine, RAY LENGTH how far the rays reach,
  BRIGHTNESS how strong they are, and CENTRE X / Y where they come from. Dark parts and the side of a light facing the
  centre stay as they were.

## 0.189.0

- Zoom Blur and Radial Blur, from Resolve's Blur effects: Zoom Blur streaks the picture towards a point, as a fast zoom
  during the exposure (Amount, Centre X / Y); Radial Blur blurs it around a point, as a fast spin (Angle, Centre X /
  Y), so the blur grows with the distance from the centre. Both average twelve samples per pixel in FFmpeg's geq.

## 0.188.0

- Insert Gap (Timeline menu), as in Resolve: asks for a duration (a second the first time, then the last one used)
  and inserts that much empty time at the playhead on every track that ripples (unlocked, Auto Track Selector on).
  A clip under the playhead is cut there, and picture and sound move together. One Undo step.

## 0.187.0

- Vortex and Dent, from Resolve's Warp effects: Vortex twists the picture around a point (Angle, Size, Centre X / Y),
  strongest at the centre and still at the circle's edge; Dent bulges the picture out inside a circle (Amount below 0
  pinches it in). Both are in the Effects library's EFFECTS tab and run in FFmpeg's geq, like Waviness and Ripples.

## 0.186.0

- **Keyframe curve editor** (Resolve's): in a clip's KEYFRAMES lane, drag a key up or down to change its value (ZOOM,
  ROTATION, OPACITY, VOLUME, PAN); the key follows the pointer with its value beside it. Hold Shift for ten times finer
  steps. A drag keeps to the way it first moves, so moving a key in time can't nudge its value. POSITION holds two
  values in one row, so it still moves only in time. One Undo step per drag.

## 0.185.0

- **Waviness** and **Ripples** effects (Resolve's Warp group). Waviness bends the picture in waves running across it
  (Amount, Wavelength, Speed, Angle); Ripples spreads rings out from a point, as on water (Amount, Wavelength, Speed,
  Centre X / Y). A Speed of 0 holds them still; minus runs them the other way. Both keep the clip's transparency
  moving with the picture.

## 0.184.0

- **Submix busses** (Resolve's Fairlight Bus Format and Bus Assign). Timeline > Bus Format… lists the busses: name,
  level (dB) and mute, with ADD BUS and remove. Right-click an audio track's head > Bus to send it to MAIN, to a bus or
  to a New Bus…. A bus's level and mute act on every track sent to it; each track's own meter still shows the track
  before the bus, MAIN hears the result. Removing a bus sends its tracks back to MAIN. Saved in the project, one Undo
  step each.

## 0.183.0

- Halation (Effects library > EFFECTS): film's red-orange fringe around the brightest parts of the picture, as
  Resolve's ResolveFX Halation. Threshold picks what counts as bright, Spread widens the fringe, Amount sets its
  strength and Hue moves it from red towards orange. The fringe has that colour even around white light, and the
  rest of the picture is left as it was.

## 0.182.0

- Zoom transition (Resolve's Motion group): the outgoing shot grows about the middle as it fades while the
  incoming one settles to full size from smaller, as if the camera flies forward. REVERSE pulls back instead. Ease
  and duration work as for every transition; the tile is in the Effects library's TRANSITIONS.

## 0.181.0

- **Color Warper** (COLOR page, the new WARPER tab, as Resolve's Hue - Saturation warper): the colour wheel as a
  mesh of 12 spokes and 4 rings. Drag a point round the wheel to turn the colours near it, in or out to change their
  saturation; double-click puts a point back and RESET clears them all. Neighbouring colours follow smoothly, greys
  and far colours aren't touched, and brightness is kept. It goes into the node's LUT, so it plays, renders, sits
  inside windows and qualifiers, and is copied with the grade. The tab shows a dot while the node has a warp.

## 0.180.0

- **Append Node Graph** (the COLOR page's Gallery, right-click a still, as Resolve's): the still's nodes are added
  after the clip's own grade instead of replacing it, so a look can go on top of a clip that's already balanced.
  Windows, qualifiers and labels come along; it works on several chosen clips at once and is one Undo step. It says
  so when the clip would pass the 16-node limit.

## 0.179.0

- **Export Alpha** (DELIVER, as Resolve's): ProRes 4444 in MOV or MKV, and PNG or TIFF picture sequences, can keep a
  see-through background. Wherever no clip covers the picture, the render is fully transparent; clips and titles
  keep their own edges, so a title made on an empty track comes out ready to lay over other footage. The box is
  greyed for codecs that can't carry transparency, and render presets remember it.

## 0.178.0

- COLOR page: Resolve's window tracker. Under the window shapes, TRACK ▶ and ◀ TRACK follow what's inside the current
  node's window from the playhead to the end (or the start) of the clip, and the window moves with it on every frame:
  in the viewer, the scopes and the render. Tracking again over part of the clip replaces that part, CLEAR TRACK forgets
  it, and each run is one Undo step. It follows pan and tilt (not zoom or rotation), reads the ungraded picture, and
  stops where the subject leaves the picture, keeping what it found.

## 0.177.0

- Timeline > Join Clip (Alt+\\), as in Resolve: puts back a through edit at the playhead (a cut where both sides come
  from the same recording carrying straight on, with the same settings), on the chosen clips' tracks and their linked
  sound, else on every unlocked track. A real cut between two recordings is left alone and PR7-VE says why.

## 0.176.0

- COLOR page: Resolve's HDR palette. A new HDR wheel tab with GLOBAL, BLACK, DARK, SHADOW, LIGHT, HIGHLIGHT and
  SPECULAR zones, each with its own EXPOSURE (stops) and SATURATION. Each zone works on its own brightness band and the
  bands blend smoothly into each other, so lifting the shadows leaves the highlights alone. Part of the clip's grade
  (LUT, nodes, versions, copy / paste, Undo). Changed zones get a dot.

## 0.175.0

- **Annotations** on the viewer, as in DaVinci Resolve: turn on View > Annotations and drag on the timeline's picture
  to draw lines in the marker colour. They're kept with the marker over the playhead (a new marker is added when
  there's none) and show whenever that marker's frames are on screen; saved with the project and undone like any
  edit. View > Clear Annotations removes the marker's lines.

## 0.174.0

- New video effect **Stop Motion** (ResolveFX Stylize): every shown frame is held for 2 to 24 frames, the jerky look
  of animation shot on twos and fours. The steps are counted from the clip's In, so trims keep them in place, and the
  clip keeps its length.

## 0.173.0

- The inspector's AUDIO section has **Pitch**, as in DaVinci Resolve: Semitones (-24 to +24) and Cents (-100 to
  +100) raise or lower a sound clip's pitch without changing its length or speed (MLT's Rubber Band filter). Paste
  Attributes carries it as "Pitch".

## 0.172.0

- Timeline > **Ripple Timeline Markers**, as in DaVinci Resolve: with it on, timeline markers after an insert, a
  ripple delete, Delete Gaps or a ripple trim move with the clips, so they stay on the moment they mark. A marker in
  removed time goes to where the time was taken out. Undo puts them back; the choice is remembered.

## 0.171.0

- Workspace > Viewer Mode > **Enhanced Viewer** hides the media pool and the inspector so the viewer grows across the
  EDIT page, and **Full Screen Viewer (Shift+F)** hides the timeline too, leaving the viewer and its transport, as in
  DaVinci Resolve. Choosing the mode that's on goes back to the normal layout; from another page it opens EDIT.

## 0.170.0

- **Set / Clear Poster Frame** (media pool right-click), as in Resolve: a clip's thumbnail can show the frame you
  choose instead of the one a tenth of the way in. Scrub the thumbnail with the pointer to the frame (or open the clip
  in the source viewer and move there), right-click and choose SET POSTER FRAME. CLEAR POSTER FRAME goes back to the
  automatic one. Saved with the project; each is one Undo step.

## 0.169.0

- **Clip EQ** (Inspector > Audio > EQ), as in Resolve: each sound clip has its own Low Cut and four bands (Low,
  Low Mid, High Mid, High: gain and frequency), so one noisy clip can be fixed without changing its whole track. It
  plays before the track's EQ on the AUDIO page, and Paste Attributes' EQ copies it to other clips.

## 0.168.0

- **Blur Dissolve** (transitions), as in Resolve: a cross dissolve while the clip going out blurs and the one coming
  in sharpens, so the change happens through a soft picture. Ease works as for Cross Dissolve.
- **Radial Wipe**: the new shot sweeps in from the top-left corner, from the top edge round to the left edge (ANGLE
  90 sweeps the other way round).

## 0.167.0

- **Printer Lights** (COLOR page), as in Resolve: Ctrl + the numeric keypad nudge the current node's Offset one
  printer point at a time, like a film lab's printer lights. Ctrl+Num 7 / 4 = red up / down, 8 / 5 = green, 9 / 6 =
  blue, Ctrl+Num + / - = all three. A point is half a unit on the Offset's 25.00 scale; each press is one Undo step.
  They're also in Color > Printer Lights, and can be changed in Keyboard Customization.

## 0.166.0

- **Iris transitions**, Resolve's full set: Arrow, Cross, Eye, Hexagon, Oval, Pentagon, Square and Triangle Iris join
  Iris and Diamond Iris in the Effects library's TRANSITIONS tab. Each opens the new shot from the centre in its shape;
  Arrow Iris points the way its ANGLE says (0 = to the right). Ease, Reverse and Feather work as for the other wipes.

## 0.165.0

- **Zoom X / Zoom Y** (Inspector > Transform), as in Resolve: the zoom is now two values with a link key between them.
  Linked (the default) they move together, as before. Press ZOOM X / Y LINKED to unlink them and stretch the picture
  wider or taller; Zoom Y starts where Zoom X was (keyframes included), so nothing jumps. Linking again goes back to
  one zoom. Each press is one Undo step; Paste Attributes' Zoom carries both; the viewer's on-screen box shows the
  stretched shape and a corner drag grows both, keeping their ratio.

## 0.164.0

- **Additive Dissolve** and **Non-Additive Dissolve** (Effects library, TRANSITIONS), as in Resolve. The clip going
  out stays at full for the first half and the clip coming in reaches full by the middle; Additive adds them (a
  brighter middle), Non-Additive keeps the lighter of the two per pixel (the bright parts of each shot show first).

## 0.163.0

- **Network optimization** (DELIVER, beside Frame reordering): MP4 / MOV files with their index first, so a web
  player starts before the whole file has arrived, as Resolve's Network Optimization. On by default: every MP4 / MOV
  render did this already; untick it for FFmpeg's plain order. Saved in render presets.

## 0.162.0

- **Soft Clip** (COLOR page, Curves): with CUSTOM chosen, LOW / HIGH clip every channel at a level, and L.SOFT /
  H.SOFT bend the values near it smoothly towards the level instead of cutting them flat, as Resolve's Custom Curves
  Soft Clip does. Part of the node's grade (copy / paste, versions, stills, Generate LUT).

## 0.161.0

- **On-screen Crop** (View > On-Screen Crop, Resolve's other viewer overlay): the chosen clip's cropped picture is
  outlined with a handle on each edge; drag an edge to crop it. It works on a moved, scaled or turned clip (the drag
  goes along the picture's own edge), an edge never passes the opposite one, and each drag is one Undo step. One
  overlay at a time: turning Crop on turns Transform off, and the other way round.

## 0.160.0

- **On-screen Transform** (View > On-Screen Transform, as Resolve's viewer overlay): the chosen video clip's box is
  drawn over the viewer, turned with its Rotation. Drag inside it to move the clip, drag a corner handle to scale it
  about its middle. Each drag is one Undo step, the inspector follows, and on an animated value the drag sets a key at
  the playhead, as the inspector does. Titles keep their own box; the switch is remembered.

## 0.159.0

- **Stereo Width** (AUDIO FX, as Fairlight's): 0 % plays a clip in mono, 100 % as recorded, 200 % twice as wide. It
  scales the difference between left and right, so what's in the middle (a voice) stays where it is.

## 0.158.0

- **Timecode in rendered files** (DELIVER): as Resolve does, MOV, MP4 and MXF renders carry the timeline's timecode of
  their first frame (the Starting Timecode plus where the render starts), so another editor or a player that shows
  timecode lines up with PR7-VE's. MKV has no place for it; picture sequences and audio-only renders don't get one.

## 0.157.0

- **Cropping Softness** (inspector, Cropping): as Resolve, the cropped edges fade inward over the number of pixels you
  set, so a picture-in-picture or a cropped shot blends into what's under it instead of ending on a hard line. On its
  own it softens the frame's own edges. Paste Attributes' Cropping carries it.

## 0.156.0

- **H.264 / H.265 advanced settings on DELIVER**, as in Resolve: **Key frames every N frames** (else the encoder's own
  choice), **Frame reordering** (switch off B-frames, for players and editors that want each frame to refer only
  back) and the H.264 **Encoding Profile** (Auto, Baseline, Main, High). They are kept in render presets.
- DELIVER's settings column scrolls when the window is short, instead of making every page's window taller than a
  laptop screen.

## 0.155.0

- **Scanlines** effect, as in Resolve's Stylize effects: dark lines across the picture for an old screen's look, with
  Spacing, Thickness and Strength.

## 0.154.0

- **Anchor Point** in the inspector's Transform, as in Resolve: Anchor Point X / Y choose the point Zoom and Rotation
  work about (in project pixels from the picture's middle, Y up). Put it on a corner and the picture grows out of that
  corner; turn the picture and it swings round the anchor. Keyframed Rotation swings round it too. Paste Attributes
  has an Anchor Point group.

## 0.153.0

- **Box Blur** effect, as in Resolve: Strength, Iterations (one pass is a box, more passes soften more smoothly) and a
  Horizontal / Vertical ratio, so it can smear across only or down only. Drag it from Effects onto a clip.

## 0.152.0

- **Audio level keys**, as in Resolve: Ctrl+Alt+= / Ctrl+Alt+- raise or lower the chosen clips' sound by 1 dB, and
  with Shift by 3 dB (Timeline > Audio Level). Choosing only the picture changes its linked sound too; a clip with volume
  points has every point moved; the level stays within the inspector's -60..+12 dB. Each press is one Undo step.

## 0.151.0

- **View > Safe Area**, as in Resolve: Action Safe (93 %) and Title Safe (90 %) boxes, a Center cross and a Grid
  (Thirds) drawn over the viewer and the Cinema Viewer. Each is switched on and off on its own and remembered; they are
  only drawn on screen, never into a render. While any is on, the viewer's corner marks step aside.

## 0.150.0

- Inspector: **Pitch and Yaw** in Transform, as Resolve's: they turn the picture in 3D about its middle. Yaw takes
  the right edge away (negative: the left), and Pitch takes the top away (negative: the bottom). The track below shows
  round the turned picture. Paste Attributes has a Pitch / Yaw group. Unlike Zoom or Rotation, they can't be
  keyframed yet.

## 0.149.0

- Effects: the Chroma Key has **Despill**, as Resolve's keyer: it takes the screen's green (or blue, for a blue
  screen) out of what the key leaves, so edges and hair lose their coloured fringe. 0 leaves the picture as it was, so
  existing keys look the same.

## 0.148.0

- Effects: **Corner Pin**, as Resolve's: move each corner of the picture (X and Y, in percent of the frame) to
  fit it onto a screen, a sign or a page in the shot. Outside the pinned picture the track below shows through.

## 0.147.0

- Titles: **Write on**, as Resolve's text animation: the TITLE tab's WRITE ON knob makes the letters appear one
  after another over that many frames from the clip's start. Each letter lands where it sits in the finished title,
  so nothing shifts as the line fills in. OFF (0) shows the whole title at once.

## 0.146.0

- Effects: **Luma Keyer**, as Resolve's: makes one brightness see-through so the track below shows. Luma 0 keys
  out black, 100 white; Range widens it and Softness feathers the edge.

## 0.145.0

- EDIT: **Close Up**, Resolve's edit (Edit menu): the source clip goes on top at the playhead, like Place on Top,
  zoomed in 1.5 times about its centre, so the same shot cuts to a tighter framing over the wide one. It has no
  default key, as in Resolve; give it one in Workspace > Keyboard Customization.

## 0.144.0

- DELIVER: **Restrict to X Kb/s**, as Resolve's Quality setting: tick it and the video is held to an average bit
  rate (with a ceiling of 1.5 times it) instead of a quality, for upload limits or a file size you can work out. H.264,
  H.265, AV1 and NVENC; intermediate codecs and image sequences don't use it. Kept in your render presets.

## 0.143.0

- COLOR page, as in Resolve: APPLY GRADE FROM TWO CLIPS PRIOR (-), next to "=" for one clip prior; RESET GRADES AND KEEP NODES (every node back to neutral, the node graph with its windows and qualifiers kept); RESET SELECTED NODE GRADE (only the node chosen in the node strip). Each is one Undo step.

## 0.142.0

- CLIP ATTRIBUTES in the media pool's right-click menu, as in Resolve: per video file, DATA LEVELS (Auto, Video 16-235, Full 0-255: a clip that looks washed out is often full range without saying so) and IMAGE ORIENTATION (turn 90, 180 or 270 degrees, for phone clips recorded without their rotation flag). Every clip of the file follows, subclips and retimed clips included, and Fill / Stretch scaling uses the turned shape. One Undo step.

## 0.141.0

- DATA LEVELS on the DELIVER page, as in Resolve: Auto and Video keep video's usual 16-235 range, Full stores 0-255 and marks the file as full range, so players read it right. Saved with render presets. Greyed out for audio-only renders and image sequences, which are RGB.

## 0.140.0

- Tilt-Shift Blur (EFFECTS), as Resolve's: a sharp band across the picture with the rest blurred, the miniature look. BLUR, POSITION (the band's centre), FOCUS BAND (its height), SOFTNESS (how gently the blur fades in) and ANGLE. Built from MLT's mask pair: FFmpeg's blur on a copy, cut away along the band, laid back over the picture.

## 0.139.0

- Glow (EFFECTS), as Resolve's: a soft halo around the brightest parts of the picture. THRESHOLD sets how bright a part must be to glow, SPREAD how far the halo reaches, GAIN how strong it is. Parts below the threshold stay exactly as they were. Built from MLT's mask pair: a bright pass, FFmpeg's blur, laid back over the picture with Screen.

## 0.138.0

- Midtone Detail on the COLOR page's primaries bar (MID DETAIL, -100..100), as in Resolve: positive values bring out texture in the middle tones (a wide unsharp on the picture's detail), negative ones soften it (skin, haze). Rendered by FFmpeg's unsharp filter, previewed the same way; LUT export says it leaves it out.

## 0.137.0

- **Live Media Preview (hover scrub)**: move the pointer across a video clip's thumbnail in the media pool and
  the thumbnail shows that point of the file, with a thin line marking where you are, as in Resolve. The left edge is
  the start of the file and the right edge the end. Playback > Live Media Preview switches it off and on, and
  PR7-VE remembers the choice. Each file's sixteen preview pictures are read once, along with its thumbnail.

## 0.136.0

- **Audio stems (Resolve's "Export each track")**: DELIVER has an "Export each audio track (stems)" box. With it
  ticked, ADD TO RENDER QUEUE also queues a 24-bit WAV for every audio track that has clips and isn't muted, over the
  same range, named "<name>_<track name>". Each holds only that track's sound, with its EQ, dynamics, effects, fader
  and pan, so the stems add up to the mix. Normalize Audio applies only to the main file. The setting is saved in
  render presets.

## 0.135.0

- **Title outlines (Resolve's Text: Stroke)**: the inspector's TITLE tab has a STROKE section. Switch it on for a
  4-pixel outline round every letter, set its SIZE (up to 40, in the project's pixels, so it scales with the render),
  and pick its COLOR from the swatches or "…". The outline sits under the letters, so they keep their own colour and
  shape, and the drop shadow follows the outlined letters. Each change is one Undo step.

## 0.134.0

- Two more video effects from Resolve's ResolveFX, in the Effects library's EFFECTS tab:
  - **Flicker Addition**: the picture's brightness wavers like old film or a failing lamp. AMOUNT sets how far
    (up to 45 % either way), SPEED how fast. It eases between random levels rather than jumping, and the same clip
    always flickers the same way, so playback and renders agree.
  - **Emboss**: the picture becomes grey relief, flat areas mid grey and edges raised, lit from the top left.
    STRENGTH sets how deep the relief is.

## 0.133.0

- **Nine more transitions** from Resolve's Wipe, Iris and Shape groups: Center Wipe, Venetian Blind, Band Wipe,
  Spiral Wipe, X Wipe, Diamond Iris, Box, Star and Heart. They're in the Effects library's TRANSITIONS tiles and the
  inspector's transition list, and work like the other wipes: drag one onto a cut, then set its ease, softness and
  Reverse. Center Wipe, Venetian Blind, Band Wipe and Spiral Wipe also have an angle; the shapes open from the middle.

## 0.132.0

- **Camera Shake**, Resolve's ResolveFX, in the Effects library: the picture drifts and turns a little, like a
  hand-held camera. AMOUNT sets how far it moves (up to 3 % of the frame's height), SPEED how quickly, ROTATION how far
  it turns (up to 2 degrees). The picture is drawn just big enough that no edge ever shows, and the same clip always
  shakes the same way, so playback, renders and Undo agree. It comes before the clip's Transform, as Resolve's effects do.

## 0.131.0

- **Render Cache**, as in Resolve's user mode: Timeline > Render Cache Clip Output marks the chosen video clips, and
  with Playback > Render Cache set to User, PR7-VE renders each marked clip's picture once (grade, nodes, effects, speed,
  transform and crop) to a cache file in the background, then the viewer plays that file instead of working the clip
  out every frame. The timeline itself never changes, and DELIVER still renders the clips themselves.
- A line along the top of a marked clip shows its state: red while it waits, pearl once it's cached. Any change to the
  clip makes a new cache file, so an old picture is never shown; opacity and the composite mode stay live. A clip with a
  transition on either end keeps playing live (the cache file has no handles for the transition).
- Playback > Delete Render Cache… removes every cache file (they're made again when needed).
- Cache files are lossless RGB (QuickTime Animation), so a cached clip shows exactly the colours it had live. A DNxHR
  cache came back noticeably off on Windows. Render in Place files now say which colour standard they use (BT.601 below
  HD, BT.709 from 720 lines), as DELIVER's renders do.
- Fixed on Windows: a clip whose size differs from the project's, or any picture shown at the viewer's size, looked
  darker and flatter (a red of 253 showed as 231). MLT 7.42, the version Windows uses, gives its picture scaler YUV
  colour settings even for RGB pictures, and the scaler then squeezes them into video range. PR7-VE's engine now
  includes that scaler with this one line fixed (`engine_patch/pr7ve_scale.c`, built by CI) and MLT uses it first.

## 0.130.0

- **Parallel nodes** on the COLOR page, as in Resolve: Color > Add Parallel Node (Alt+P), or ADD PARALLEL NODE in a
  node's menu, adds a node beside the current one. Every node in a parallel group gets the same picture, and their
  changes are added together (Resolve's Parallel Mixer), so two corrections don't pile on each other the way serial
  nodes do. The node strip draws a parallel node with a dashed link and a PARALLEL label; MAKE NODE SERIAL puts it back
  in the chain. Playback, DELIVER, the live preview and Generate LUT all mix them the same way.
- Parallel nodes mix colour only: a node with a window or a qualifier can't join a group, and a parallel node can't be
  given one until it's made serial (PR7-VE says so). Blur on a parallel node is left out of the mix.

## 0.129.0

- **Markers to and from an EDL** (File > Export Markers as EDL… / Import Markers from EDL…), in the form Resolve's
  Timeline Markers to EDL writes: one event per marker with its colour, name and duration, timed from the timeline's
  Starting Timecode. A Resolve file made on a timeline that starts at 01:00:00:00 lands on the right frames here even
  when this timeline starts at 0. Notes travel too.
  - Resolve has sixteen marker colours and the family eight, so they're matched by nearest: Resolve's blues, greens
    and purples come in as pearl, and pearl goes out as Lavender. Importing is one Undo step; a marker already on the
    same frame is replaced.

## 0.128.0

- **Track FX** (right-click an audio track's head > Track FX…), as on Resolve's Fairlight page: audio effects on a
  whole track instead of one clip. Every clip on the track goes through them, after the track's EQ, compressor and
  ducking and before its fader. The same ten effects as on clips (echo, reverb, filter, compressor, gate, chorus,
  flanger, phaser, tremolo, distortion), each with ON, order and settings. The dialog works on a copy; OK applies the
  change as one Undo step. The menu shows how many effects a track has, and they're saved with the project.

## 0.127.0

- **Auto Sync Audio** (media pool, right-click on a camera clip and a sound recording), as in Resolve: PR7-VE lines
  the two up by their sound (a clap, or any shared sound) and puts a new synced clip in the media pool, named after
  the camera clip. It has the camera's picture and the recording's sound, linked, for the camera clip's length.
  - **Based on Waveform** replaces the camera's own sound with the recording.
  - **Based on Waveform and Append Tracks** keeps the camera's sound too, on a second, muted track inside the clip.
  - It says how far apart the two started, and refuses (saying why) anything but one camera clip with sound and one
    sound-only file. The synced clip is a compound clip: it opens, decomposes and renders like one. One Undo step.
- **Fixed: Find in Media Pool chose only the first item.** Revealing several clips at once now keeps them all chosen.

## 0.126.0

- **Playback > Timeline Proxy Resolution** (Full / Half / Quarter), as in Resolve: the viewer and the cinema viewer
  read frames at no more than half or a quarter of the project's size, so a heavy 4K timeline plays smoothly on a big
  screen. The picture is scaled up to fill the viewer. Rendering on the DELIVER page is always full size. The choice
  is remembered.

## 0.125.0

- **Clone Tool** (File > Clone Tool…), as on Resolve's Media page: copy a camera card or folder to one or more
  drives at once. Each file is read from the card once and written to every destination; then every copy is read back
  and compared with the original by MD5. PR7-VE says when every copy matches, or names the ones that don't (and tells
  you not to wipe the card). Files are written under a temporary ".part" name and only take their real name when
  complete, so a stopped clone never leaves a half-written clip; nothing on the card is ever changed.

## 0.124.0

- **Export and import stills** (Resolve's gallery Export / Import, where a still travels with its .drx grade): right-
  click a still and choose EXPORT…, or use Color > Export Still…. PR7-VE saves the picture as JPEG, PNG, TIFF or BMP
  and the grade beside it as <name>.pr7grade. IMPORT… (or Color > Import Stills…) takes those grade files back, or
  the pictures with a grade file next to them, into the gallery on show: the project's (one Undo step) or the
  PowerGrade album. A file that isn't a PR7-VE grade is named and skipped.

## 0.123.0

- **PowerGrade album** on the COLOR page, as in Resolve: right-click a gallery still and choose COPY TO POWERGRADE,
  and it's kept outside the project. The POWERGRADE key next to GALLERY shows the album in every project you open, so
  a look you made once goes on clips anywhere: double-click to apply it (one Undo step), right-click to wipe, rename
  or delete. Renaming or deleting in the album isn't part of a project's Undo, the same as Power Bins.

## 0.122.0

- **Generate LUT** on the COLOR page (Color > Generate LUT > 17, 33 or 65 Point Cube), as in Resolve: the current
  clip's grade, every switched-on node in order, saved as a .cube file you can use in other programs or on other
  clips. It goes straight into the LUT list. A LUT holds colour only, so power windows, qualifiers and the blur
  palette are left out, and PR7-VE says which nodes had them.

## 0.121.0

- **Starting Timecode** for each timeline (Timeline > Starting Timecode…), as in Resolve's Timeline Settings: type
  01:00:00:00 and the timeline's first frame shows that. The viewer, the ruler, In / Out, Go to Timecode, the Edit
  Index, markers and their export, the COLOR clip strip and the burned-in record timecode all count from it. Lengths
  and source timecodes don't change, and nothing on the timeline moves. Each timeline keeps its own, it's one Undo
  step, and a frame-rate change keeps the same hours, minutes and seconds. New timelines start at 00:00:00:00, as
  before, so your existing projects look the same.

## 0.120.0

- **Image sequences on DELIVER** (Resolve's TIFF, PNG and DPX formats): every frame of the range becomes one numbered
  picture, "<name>_00000.tif" and on, in a folder named after the render. A second render into the same folder
  replaces only its own pictures; other files there are left alone. Sequences carry no sound, chapters or subtitle
  files, so those settings are greyed out while one is chosen; burned-in captions and data burn-in still show. A stopped
  or failed render leaves no pictures behind, and Open when done opens the folder.

## 0.119.0

- **Sat vs Lum curve** on the COLOR page's Curves palette (Resolve's): brighten or darken colours by how saturated
  they are, keeping their hue and saturation (pull the right end down to tame glowing neon or a too-bright sky). The
  curve's left end reaches greys too. It's part of the clip's LUT, so it plays and renders as shown.

## 0.118.0

- **More render codecs on DELIVER** (Resolve's intermediates): ProRes 422 Proxy, 422 LT, 422, 422 HQ and 4444, and
  DNxHR LB, SQ, HQ, HQX and 444, in QuickTime and Matroska, plus a new **MXF OP1a** format for DNxHR with PCM sound
  (what broadcasters and Avid ask for). Their quality comes from the profile, so the QUALITY knob is off for them.
  Saved settings and presets that used "ProRes 422 HQ" open the same.

## 0.117.0

- **Remove Clips** and **Remove Unused Clips** in the media pool (Resolve's). Delete with the pool focused, or
  right-click > REMOVE SELECTED CLIPS, takes the chosen media out of the project; when timelines use them PR7-VE asks
  first and removes those clips too (in every timeline and compound clip), so nothing is left pointing at a missing
  media. A file's subclips go with it. REMOVE UNUSED CLIPS… (right-click or File menu) clears every clip no timeline
  uses, keeping a file whose subclip is used. The files on disk are never touched, and Undo brings everything back.
  Timelines are still removed with File > Delete Timeline.

## 0.116.0

- **Directional Blur** and **Chromatic Aberration** in the Effects library (ResolveFX Blur / Stylize). Directional
  Blur smears the picture along an ANGLE (0 = sideways, 90 = up and down) by a LENGTH; Chromatic Aberration pulls red
  and blue apart sideways like a cheap lens. Both are FFmpeg filters (dblur, rgbashift), sized to the render.

## 0.115.0

- **More generators** (Resolve's): GENERATORS in the Effects library now has **Gradient**, **Grey Scale** and
  **10 Step** next to Solid Color. Grey Scale is a smooth ramp from black at the left to white at the right; 10 Step is
  ten flat greys from 0 to 100 %; Gradient goes from its card colour to an END COLOR along an ANGLE (0° left to right,
  90° bottom to top), both in the TITLE tab. They work like any generator: drag them onto a track, trim, fade, grade.

## 0.114.0

- Normalize Audio on the DELIVER page, as in Resolve's render settings: choose a standard (YouTube -14 LUFS,
  EBU R128 -23, ATSC A/85 -24, Netflix -27, Podcast / Apple -16) and the render first measures the loudness of
  exactly what it will write, then adds the gain that brings it to the target, keeping the true peak under the
  standard's ceiling (when the ceiling stops it short, the queue row says so and where it ended). The gain is the
  render's own: the project's MAIN fader isn't touched. Saved render presets remember the choice.

## 0.113.0

- Color Slice, as in Resolve (COLOR page, the SLICE tab beside BLUR): seven colour ranges (RED, SKIN, YELLOW,
  GREEN, CYAN, BLUE, MAGENTA), each with HUE (turn it up to 30 degrees), SAT (-100 = grey) and DENSITY (darker or
  lighter, the way dense film dyes are). Only that range moves; neighbouring ranges hand over smoothly and greys
  never change, so skin can be warmed or a sky deepened without a qualifier. A dot on a range's key shows it's
  changed. It's part of the node's grade (in its LUT, so it plays at full speed, inside windows and qualifiers too).

## 0.112.0

- Retime Process, as in Resolve's Inspector (Speed section): NEAREST (as before: a slowed clip shows each source
  frame several times) or FRAME BLEND, where every slow-motion frame mixes the two source frames it falls between,
  so the picture flows instead of stuttering. It works forwards, backwards and on ramps; it's one Undo step and
  Paste Attributes carries it. Resolve's third choice, Optical Flow, needs a motion-estimation filter that FFmpeg only
  runs over a whole stream from its start (it can't jump to a frame), so it isn't offered.

## 0.111.0

- Ducking, Resolve's Ducker: right-click an audio track's head > Ducking… and choose the track it listens to (the
  dialogue, say). While that track is louder than the THRESHOLD, this one turns down by DEPTH, taking ATTACK to go
  down, staying down HOLD after the sound stops and taking RELEASE to come back. It follows every edit (move the
  dialogue and the dip moves with it), respects the dialogue clips' own levels, and is heard in the viewer, on the
  meters and in renders. One Undo step; saved with the project.

## 0.110.0

- Data Burn-In (Workspace > Data Burn-In…), as in Resolve: record timecode, record frame number, source timecode,
  source frame number, source clip name, timeline name, project name and a custom text, each at one of six positions,
  written over the picture with a see-through box. It shows in the viewer and in renders; DELIVER's new "Data burn-in
  (same as project)" box leaves it out of a render when unticked. Sizes follow the frame's height, so the viewer and
  a 4K render look the same. Saved with the project; one Undo step.
- Number boxes in dialogs (text size, gain ...) now use the family's field style instead of Qt's light default.

## 0.109.0

- Split Screen on the COLOR page (Color > Split Screen, Ctrl+Alt+W, or the SPLIT SCREEN key), as in Resolve: the
  viewer shows several graded pictures side by side to compare them. Color > Split Screen Mode chooses what: Selected
  Clips (the clips chosen on the timeline, else the current clip and the three after it) or Versions (the current
  clip's local grade versions at the playhead's frame). Each tile is named; the current clip or version is outlined.

## 0.108.0

- OpenTimelineIO: File > Export Timeline and Import Timeline also write and read .otio files (Resolve 18.5 and later,
  and other editors that use OpenTimelineIO). Every video and audio track goes out with its gaps, cuts and cross
  dissolves; picture and sound of the same cut come back linked; files at other frame rates, media that starts at a
  timecode and the older OTIO clip form are read. What a timeline holds that OTIO can't carry (titles, captions,
  compound clips, switched-off clips) is listed, as for EDL and FCPXML. Checked against the official OpenTimelineIO
  library both ways.

## 0.107.0

- Output Blanking (Resolve's Timeline > Output Blanking): black bars outside a picture shape (1.33, 1.66, 1.77, 1.85,
  2.00, 2.35, 2.39 or 2.40 : 1) over the whole timeline, after every grade and caption: letterbox bars for a wider
  shape, pillar bars for a narrower one, in whole pixels. The viewer and every render show them. Each timeline keeps
  its own (a duplicated timeline keeps it too); it is saved in the project and is one Undo step.

## 0.106.0

- Quick Export (Resolve's File > Quick Export…): choose H.264, H.265, ProRes or YouTube (1080p H.264) and a file
  name, and the open timeline renders straight away (In to Out when both are set, else the whole timeline) through the
  DELIVER queue, without leaving the page you're on; a box says when the file is ready. The last recipe and folder are
  remembered. Stopped or failed jobs already in the DELIVER queue are left as they are.

## 0.105.0

- Media Storage (Resolve's MEDIA page browser) as the EDIT page's left-panel STORAGE tab: places (home, Videos, Music,
  Pictures, Desktop, Downloads, the drives), the folder's path (type one and press Enter), UP, and the folder's sub
  folders and media files in natural order (Clip 2 before Clip 10; other files and hidden ones left out).
  Double-click a folder to open it, or a file to watch it in the source viewer WITHOUT importing it: mark In / Out
  and edit it in (F9 ... F12, Shift+F12, a drag to the timeline), and only then is it imported, once. ADD TO MEDIA
  POOL imports the chosen files (a chosen folder: the media files in it) as one Undo step. The last folder is
  remembered.

## 0.104.0

- Blur palette (Resolve's COLOR page Blur): the wheels panel's BLUR tab has RADIUS. 0.50 leaves the picture as it is,
  higher blurs it, lower sharpens it. It belongs to the node, so with a power window or a qualifier it acts only there:
  a circle can soften a face, or sharpen eyes, while the rest stays crisp. It's carried by copy / paste, stills,
  versions and groups like the rest of the grade.

## 0.103.0

- Resolve's second primaries bar, under the primaries wheels: COLOR BOOST (saturates the muted colours, leaves the
  strong ones and greys alone; negative mutes them), SHADOWS and HIGHLIGHTS (brighten or darken only the dark or only
  the light tones; the middle stays), and HUE (turns every colour around the wheel, brightness kept; 50 = unchanged,
  as in Resolve). Drag the numbers; double-click resets. They're part of the node's grade and the LUT MLT plays.

## 0.102.0

- RGB Mixer (Resolve's Primaries palette): the wheels panel has a third tab, RGB MIXER, with RED / GREEN / BLUE OUTPUT,
  each made of R / G / B gains from -2 to 2 (drag the numbers; double-click resets). MONOCHROME turns the picture black
  and white using the red output's mix; PRESERVE LUMINANCE keeps each pixel's brightness while colour moves between
  channels. It's part of the node's grade (copy / paste, stills, versions, groups and the timeline grade carry it) and
  is in the one LUT MLT plays.

## 0.101.0

- Colour groups (Resolve's Group Pre-Clip / Post-Clip grades): Color > Groups > New Group (from the chosen video clips,
  or the current one) / Add to Group / Remove from Group / Rename Group… / Delete Group. A group has a PRE-CLIP grade,
  applied to every clip in it before the clip's own grade, and a POST-CLIP grade after it: the COLOR page's level keys
  PRE-CLIP / CLIP / POST-CLIP / TIMELINE choose which one the wheels, curves, nodes and windows change (the group keys
  work only on a clip in a group). The clip strip names each clip's group. Groups are saved in the project and every
  change is one Undo step; deleting a group keeps its clips and their own grades.

## 0.100.0

- Render several timelines at once (Resolve's render queue with more than one timeline): DELIVER's ADD TIMELINES…
  lists every timeline with its length (empty ones can't be ticked) and queues one render per ticked timeline, each
  whole with the current settings, named "<name>_<timeline>" (the next free name when that file exists). The open
  timeline, and compound clips open in it, are left as they are.

## 0.99.0

- Speed ramps: a speed segment's menu (the ▾ in the retime controls, Ctrl+R) has SPEED RAMP > EASE IN FROM THE SPEED
  BEFORE / EASE OUT TO THE SPEED AFTER. The segment's footage (the same frames as before) is split into eight steps
  whose speed eases from one speed to the other, so a jump from 100 % to 200 % becomes a smooth speed-up. Each step
  keeps its own speed point, so it can still be changed or removed; the linked sound ramps alike; one Undo step.
  Freezes, and a first / last segment with nothing to ramp from / to, are refused with a reason.

## 0.98.0

- Undo History (Edit > Undo History…, as in Resolve): every Undo step by name (Blade, Paste grade, Mixer …), oldest
  first, with "Project opened" for the state before them all. Done steps are bright, undone ones dim; clicking any
  row undoes or redoes straight to it, and the window follows every edit, Undo and Redo while it's open.

## 0.97.0

- Timeline grade (Resolve's Timeline node graph): the COLOR page's NODES panel has CLIP / TIMELINE keys, and
  Color > Timeline Grade switches to it from any page. On TIMELINE every control (wheels, curves, LUT, colour space,
  nodes, windows, qualifier, local versions, copy / paste, reset) changes one grade laid over the whole picture after
  every clip's own grade, titles and adjustment clips included. Each timeline keeps its own (a new one starts
  ungraded, a duplicate keeps it); it's saved in the project, part of Undo, rendered by DELIVER, and left out by
  Bypass Color Grades and the before / after split.

## 0.96.0

- **Lightbox** (Resolve's COLOR page View > Lightbox): Color > Lightbox, or the LIGHTBOX key beside GRAB STILL, lays
  every video clip of the timeline over the COLOR page as a graded picture in a grid, numbered, with its start, name,
  version (when it has more than one) and GRADED. The header counts the clips and the graded ones; SMALL / MEDIUM /
  LARGE size the tiles (remembered). A click makes that clip the current one (the grade controls follow) and the grid
  stays; a double click, Esc or CLOSE goes back to the viewer. From another page it opens the COLOR page first.

## 0.95.0

- COLOR page: local grade versions, as in Resolve. A clip can keep several grades and show one: the VERSION key
  beside NODES lists them (click one to show it), and Color > Local Versions has Create New Version (a copy of the
  grade shown), Create New Clean Version (starts ungraded), Previous / Next Version, Rename… and Delete (one stays).
  Each version keeps its whole grade (wheels, curves, LUT, nodes, windows, qualifiers); switching is one Undo step,
  and the versions are saved with the project.

## 0.94.0

- Media pool: Resolve's list view and search. The ▦ / ☰ keys switch between thumbnails and a list with columns
  (clip name, duration, resolution, type, scene, shot, take, keywords: as many as fit the pool's width), remembered.
  Click a heading to sort by it (again: the other way round, a third time: the pool's own order); names sort
  naturally ("Clip 2" before "Clip 10"). The search box shows only items with every word you type somewhere in the
  name, the file's name or the clip metadata. Sorting and searching keep your choice of clips.

## 0.93.0

- Workspace > Keyboard Customization… (Ctrl+Alt+K), as Resolve's: every command with its menu and key(s), a search
  over commands and keys, and ASSIGN (adds the key you press), CLEAR, DEFAULT (Resolve's key for that command) and
  RESET ALL. A key belongs to one command at a time: taking one from another command asks first. Keys you changed
  show in bold, are remembered and apply at once. For example, Ctrl+Y can go back to Redo if you prefer that to
  Resolve's Select Clips Backward.

## 0.92.0

- Timeline > Timeline View Options > Show Duplicate Frames, as in Resolve: where two video clips on the timeline use
  the same frames of a file, both get a bar along the top of the picture over the repeated part, in a colour shared by
  that file's repeats (the next file's repeats take the next colour). It follows every edit and is remembered. Clips
  that are switched off, retimed, stills, titles or compound clips are left out.

## 0.91.0

- Clip metadata, as Resolve's Metadata panel: right-click media in the pool > CLIP METADATA… to fill in Description,
  Scene, Shot, Take, Angle, Camera, Keywords, Comments and Good Take. Several items at once: fields they share are
  shown, the others say "Mixed" and stay as they are unless you type in them. Keywords are tidied (commas, each once).
  The pool's tooltip lists what's filled in and a Good Take gets a ★ on its thumbnail. Smart bins can use it: has /
  lacks a keyword, Scene / Shot / Take / Comments / Description, Good Take yes / no. Saved in the project, undoable.

## 0.90.0

- DELIVER: render presets of your own, as in Resolve. SAVE AS NEW PRESET… keeps the render settings shown (format,
  codec, size, quality, audio, proxies, chapters, subtitles, single / individual clips and handles) under a name; the
  preset's key sits after PR7-VE's own, with a dashed edge, in every project. Right-click it to update it with the
  current settings, rename or delete it. A name already used, or one of PR7-VE's presets, is refused. The file name
  and the folder stay yours when a preset is chosen.

## 0.89.0

- Six more audio effects in the Effects library's AUDIO FX tab, as Resolve's Fairlight FX: Filter (low cut and high
  cut, for rumble and hiss), Compressor (threshold, ratio, attack, release, make-up), Chorus, Flanger, Phaser and
  Distortion (drive, colour, output level). Each was measured on the sound MLT really plays. Resolve's Noise
  Reduction and De-Esser aren't here yet: FFmpeg's versions of them don't run inside MLT 7.

## 0.88.0

- Viewer zoom, as Resolve: a zoom menu over the viewer (FIT, 10 % to 400 %), Ctrl+scroll in the viewer zooms in and
  out about the pointer (the part of the picture under it stays put), and dragging with the middle mouse button moves
  the zoomed picture (never past its edges). At 100 % one project pixel is one screen pixel; past it the project's
  own pixels are scaled up, so zooming never asks the engine for more than the project's size.

## 0.87.0

- DELIVER renders Individual clips, as Resolve (Render: Single clip / Individual clips): a file per clip of the
  timeline, each on its own (a clip over it on another track isn't in it), whole, with its linked sound, named
  "<name>_<clip name>" (never over a file that's there). HANDLES add that many frames of the source before and after
  each clip where the source has them. With an In / out range only the clips inside it are rendered; captions,
  adjustment clips and switched-off clips are left out, and sound clips with no picture too (unless the render is
  audio only).

## 0.86.0

- Export Current Frame as Still, as Resolve (File menu): the frame under the playhead at the project's full size
  (not the viewer's), graded as you see it (Bypass Color Grades leaves the grade out), as PNG, JPEG, TIFF or BMP by
  the name's ending. The name suggested is the timeline's and the timecode; the source viewer's file is exported when
  it shows. The folder is remembered.

## 0.85.0

- Export / Restore Project Archive, as Resolve (File menu): the project, every file it uses (inside compound clips,
  stored timelines and subclips too) and every LUT its grades use are copied into one folder, "<name> Archive"
  (Media and LUTs folders beside the project). The folder can go to another drive or PC: Restore Project Archive
  opens it there with everything online. Clashing file names are kept apart, nothing is written over an archive
  that's already there, files that are offline are listed first, and Cancel keeps nothing. The open project isn't
  changed.
- Any project opened next to a Media / LUTs folder finds its missing files there by itself.

## 0.84.0

- Stacked Timelines, as Resolve (Timeline > Timeline View Options > Stacked Timelines, remembered): a row of tabs over
  the timeline, one per opened timeline. Click a tab to switch, ✕ closes a tab (the timeline stays in the project and
  the media pool; closing the open one opens its neighbour, and the last tab stays), + opens a timeline that has no
  tab yet. Opening a timeline any other way (the media pool, New / Duplicate Timeline) gives it a tab too. Tabs belong
  to the window, not the project: they never add an Undo step or mark the project changed.

## 0.83.0

- Audio effects on sound clips, as Resolve's Fairlight FX: the Effects library has an AUDIO FX tab with Echo, Reverb,
  Modulation (tremolo) and Noise Gate. Drag one onto a sound clip, or double-click it to put it on the chosen sound
  clips; the inspector's AUDIO EFFECTS section sets them (ON, order, remove; a slider drag is one Undo step) and Paste
  Attributes carries them ("Audio effects"). They run after the clip's volume, as Fairlight's clip effects do.
- An audio effect can't go on a picture, nor a video effect on sound: the timeline refuses the drop and says so.

## 0.82.0

- WebVTT captions, as Resolve: File > Import Subtitle now reads .vtt files as well as .srt (headers, notes, cue
  settings and short mm:ss.ttt times are understood), File > Export Subtitle writes .vtt when you pick WebVTT or name
  the file .vtt, and DELIVER's Subtitles has "Export as a separate file (.vtt)" for web players that only take VTT.

## 0.81.0

- Caption style for each subtitle track, as Resolve's subtitle Track settings: right-click a subtitle track's name
  and choose Caption Style… to set the text size, text colour, background (how solid, and its colour), the position
  (how high the bottom line sits above the foot of the picture) and the line spacing. The viewer and DELIVER's
  "Burn into video" both use it. One Undo step.

## 0.80.0

- More of Resolve's track menu (right-click a track's name on the EDIT timeline):
  - Add Video / Audio / Subtitle Track Above or Below puts a new empty track right next to that one.
  - Move Track Up / Down swaps it with its neighbour, clips and all. A video track above another plays over it, so
    this changes which picture is on top. The tracks are numbered again in their new order (V1, V2 ...).
  - Change Track Name… gives the track your own name (up to 32 letters).
  - Change Track Color colours every clip on the track that has no clip colour of its own, and puts a strip of that
    colour on the track's head.
  Each is one Undo step.

## 0.79.0

- Track heights in Timeline > Timeline View Options, as in Resolve: Video Track Height and Audio Track Height, each
  Small, Medium (as before) or Large, so you can give the picture big filmstrips and keep sound tracks slim, or the
  other way round. When the tracks wouldn't fit, they all shrink together. PR7-VE remembers both choices.

## 0.78.0

- The volume overlay on sound clips in the EDIT timeline, as in Resolve: a thin line runs through each sound clip at
  its level (+12 dB at the top of the clip, -48 dB at the foot). Point at it and drag it up or down to change the
  clip's level without going to the AUDIO page; the new level shows in dB beside it while you drag, and hold Shift
  for finer steps. A clip with volume points (made on the AUDIO page) shows their line, and a drag moves them all
  by the same amount. One Undo step per drag. A press anywhere else on the clip still chooses and moves it.

## 0.77.0

- Audio Scrubbing (Shift+S, Timeline menu), as in Resolve: with it on, every move of the playhead (a click or drag on
  the ruler, the arrow keys, a jump to a marker) plays the sound of the frame it lands on, so you can find a word or a
  beat by ear. Off, moving the playhead is silent. It starts on, as in Resolve, and PR7-VE remembers your choice.
  Redraws after an edit never make a sound.

## 0.76.0

- Fade handles on the EDIT timeline, as in Resolve: point at a clip (or choose it) and a small handle shows under
  each top corner; drag it in to fade that end. Video clips fade from / to what's under them (black on the lowest
  track), sound clips fade their volume (the same fades as the AUDIO page). The faded part shows as a dark wedge.
  Blade, trims, glue, Undo and Paste Attributes (a new video FADES box) all keep them.

## 0.75.0

- Add and Modify Marker (Ctrl+M, Mark menu), as in Resolve: adds a marker at the playhead (on the chosen clips when
  they're under it) and opens its dialog straight away. Cancel takes the new marker away again.

## 0.74.0

- Move Clips Up / Down a Track (Alt+Up / Alt+Down, Timeline menu), as in Resolve: the chosen clips go one track up
  or down the screen and keep their time. Only the chosen clips move (choose the sound too to move it with the
  picture), whatever is where they land is overwritten as a drag would, and it says why when there's no track there or
  a track is locked.

## 0.73.0

- Edit Index: CLIP COLOR and FLAGS columns, as in Resolve. The search finds clips by them too (type "orange"
  to list every clip that is orange or carries an orange flag).

## 0.72.0

- Timeline > Timeline View Options (as Resolve's): video clips show a Filmstrip (as before), a Thumbnail at their
  head and tail, or their Name Only; Show Audio Waveforms switches the waveforms off for a calmer, quicker timeline.
  Both the EDIT and AUDIO timelines follow, and the choice is remembered.

## 0.71.0

- Rename Clip (as Resolve's Clip Name): right-click one item in the media pool > RENAME CLIP…. The pool and the
  timeline show the new name; the file on disk keeps its own. A timeline renamed this way keeps the rule that no two
  timelines share a name. One Undo step.
- Relink no longer replaces a name you gave a clip with the new file's name (a clip still called by its file's name
  follows the new file, as before).
- Fixed: the H.264 / NVENC check (which encoders work on this PC) could say H.264 doesn't work when Windows still held
  its two-frame test file while it was being deleted; the clean-up no longer changes the answer.

## 0.70.0

- Edit > Remove Attributes… (as Resolve): pick which settings (zoom, position, cropping, grade, effects, volume, pan
  ...) go back to their standard values on the chosen clips; their keyframes go too, everything else stays. One Undo
  step. It uses the Paste Attributes groups, so the two lists always match.

## 0.69.0

- Timeline > Selection Follows Playhead (as Resolve): while it's on, the clip under the playhead is chosen as you
  play, step or click (the top visible video track's clip, else the sound's; its linked clips too), so the inspector
  and the COLOR page always show the clip you're looking at. It's remembered between sessions.

## 0.68.0

- Shuffle insert (as Resolve): hold Ctrl+Shift while dragging a clip along its track. It leaves its place (the gap
  closes) and goes back in at the edit nearest where you let go, pushing the clips there along, so the timeline keeps its
  length and picture and sound stay in sync. It never cuts a clip in two. One Undo step; the moved clips stay chosen.

## 0.67.0

- Alt+drag on the timeline (as Resolve): hold Alt when you let go of a dragged clip and it stays where it was; a copy
  (with its linked sound, linked to each other) lands where you let go, over whatever is there. One Undo step.

## 0.66.0

- Clip flags (as Resolve): Mark > Add Flag (G) puts a flag on the chosen clips (else the clip under the playhead) in
  the colour picked last in Mark > Flag Color; G again on clips that all carry it takes it off. A clip can carry
  several flags, shown as small squares at the right of its name bar; picture and sound are flagged together.
  Mark > Select Clips with Flag and Clear Flags (one colour or all). Flags travel with every edit and the project
  file, and each change is one Undo step.

## 0.65.0

- Timeline > Select Clips with Clip Color (as Resolve): chooses every clip of the timeline wearing one of the
  eight clip colours, or No Color for the clips without one. Clips on locked tracks aren't chosen, as in Resolve.

## 0.64.0

- The Edit Index's markers view lists clip markers too, as Resolve's does: in time order with the timeline markers,
  named with their clip ("Slate · bands.mp4"); a marker on a picture and its linked sound is one row, and choosing the
  row moves the playhead there and chooses the clip.

## 0.63.0

- Clip markers, as in Resolve: M with clips chosen under the playhead marks the clips instead of the timeline. A clip
  marker belongs to the clip's source, so it moves with the clip, hides when trimmed away (and returns with Undo),
  stays on the right half after a blade and goes along with copies. It shows as a small flag in the clip's name bar;
  M on it opens the marker dialog (name, note, colour, delete). Shift+Up / Shift+Down stop at clip markers too. With
  no clip chosen, M marks the timeline as before.

## 0.62.0

- Position Lock (Timeline menu), as in Resolve: while it's on, clips already on the timeline can't be moved, trimmed,
  bladed or removed by any drag, key or menu item; the edit is refused with a note and leaves no Undo step. Adding clips
  in empty space and changing clips' properties (transform, grade, sound, effects) still work.

## 0.61.0

- Find in Media Pool (Timeline menu, Alt+F), as in Resolve: the chosen clips' media (or the clip under the playhead's)
  are chosen in the media pool, which opens the bin they live in and scrolls to them. Titles, captions and generators
  say they have no pool item.

## 0.60.0

- Flip Horizontal / Vertical in the inspector's Transform section (FLIP: HORIZONTAL, VERTICAL), as in Resolve. The
  picture turns over after the clip's effects and before cropping and the transform, so Crop Left still cuts the left of
  what you see. Every chosen video clip, one Undo step, saved, and carried by Paste Attributes ("Flip").

## 0.59.0

- Audio channels per clip, as Resolve's Clip Attributes > Audio: the inspector's AUDIO section has CHANNELS with
  AS RECORDED, MONO FROM LEFT, MONO FROM RIGHT, SWAP LEFT AND RIGHT and MONO MIX. A microphone recorded on one side
  only now plays on both. Works on every chosen audio clip in one Undo step, is saved, and Paste Attributes carries it
  ("Audio channels"). Played and rendered by MLT's own channelcopy / mono filters.

## 0.58.0

- **Scaling** (Resolve's Retime and Scaling > Scaling) in the inspector's video section, under Composite Mode: how a
  clip whose shape isn't the project's fills the frame, such as a vertical phone clip in a 16:9 timeline. **Fit** (the
  default) shows all of it with black bars; **Fill** covers the frame and cuts off what overflows, never squashed;
  **Stretch** squashes it to the frame's shape; **Crop** shows it pixel for pixel, centred. Zoom, position, rotation
  and keyframes still work on top. One Undo step, saved with the project, and in Paste Attributes.

## 0.57.0

- **Auto Track Selector**, as in Resolve: the small box in each video and audio track head, between the track's name
  and the eye. On (orange, the default) the track moves with ripple trims, inserts (F9, Ctrl+Shift+V), Replace,
  Ripple Overwrite and Delete Gaps, Trim Start / End without chosen clips act on it, and Select Clips Forward /
  Backward (Y / Ctrl+Y) include it. Off (a dim empty box) it stays exactly where it is, so a music bed or a
  voice-over isn't cut or pushed while you rearrange the picture. The track you're editing into always makes room,
  whatever its box says, so nothing ever overlaps. A click switches it (one Undo step); it's saved with the project.
- Fixed: a render's progress was read from MLT as text while MLT's render thread rewrote it, which now and then gave
  garbage and could end a render with an error (or worse). It's read as a number now.

## 0.56.0

- **Noise Reduction, Lens Distortion and Deband** join the EFFECTS library (Resolve's ResolveFX Revival / Warp
  effects). Noise Reduction has SPATIAL (FFmpeg's bilateral filter: smooths flat areas and keeps edges) and TEMPORAL
  (hqdn3d's time average, strongest where the picture is still). Lens Distortion bends straight lines: minus pulls a
  wide lens' barrel out (straightens it), plus adds it. Deband smooths the steps in skies and gradients. Drag one onto
  a clip, or double-click it for the chosen clips; every setting is in the inspector and can be pasted with Paste
  Attributes.
- Fixed: on a busy computer, Play In to Out and Play Around (and any play to the end) could stop a frame or two before
  the Out, because the player drops frames to keep time and the clock passed the Out between two of them. The last
  frame is now always shown before it stops or loops.

## 0.55.0

- **Typing a timecode**, as in Resolve: press a digit, + or - on the number pad (or click the viewer's timecode, or
  Playback > Go to Timecode…) and type; Enter goes there, Esc gives up.
  - "1000" or "00:00:10:00" goes to ten seconds; a short entry keeps the playhead's hours and minutes ("1500" from
    00:02:40:03 goes to 00:02:15:00); "." stands for "00".
  - "+15" / "-1." move the playhead 15 frames forward / one second back. With clips chosen on the timeline they move
    the clips instead (one Undo step).
  The number keys above the letters keep their tool keys; only the number pad starts a timecode.

## 0.54.0

- **Play In to Out** (Alt+/, Playback menu, as in Resolve): plays from the In to the Out of whichever side the viewer
  shows (timeline or source) and stops on the Out; with Loop on (Ctrl+/) it plays that stretch round and round.
- **Play Around Current Frame** (/): plays from two seconds before the playhead to two seconds after it, then puts the
  playhead back where it was, for checking an edit.

## 0.53.0

- **Delete Track** and **Delete Empty Tracks**, as in Resolve: right-click a track's name area for both, or use
  Timeline > Delete Empty Tracks. A deleted track's clips go with it; a clip that was linked to one of them keeps playing
  on its own. Tracks are renumbered (V1, V2 ...). One video and one audio track always stay, and locked tracks are left
  alone. One Undo step.
- **Mark Selection** (Shift+A, Mark menu): the timeline's In and Out go around the chosen clips.

## 0.52.0

- **Subclips** (Mark > Make Subclip, Alt+B, as in Resolve): in the source viewer, mark an In and Out and press Alt+B;
  that part of the file appears in the media pool as its own item (named "<file>.sub", with a SUBCLIP badge), in the
  file's bin. Double-click it to open the file in the source viewer with that In and Out set; drag it onto the
  timeline, append it (Shift+F12) or use the edit keys (F9 to F12) and only its frames go in. On the timeline it's an
  ordinary clip of the file, so every edit, grade, render and export works as before. Smart bins can match the type
  "subclip". One Undo step; saved in the project.

## 0.51.0

- **Render in Place** (Timeline menu, as in Resolve): the chosen video clips are rendered with everything done to them
  (grade and nodes, effects, speed changes, Dynamic Zoom, transform and crop) into new files, in the background, and
  the timeline then plays those files instead, so heavy clips play smoothly. Formats: DNxHR HQ (default), ProRes 422
  HQ or H.264; the files go beside the media unless you choose a folder. Opacity, the composite mode and transitions
  stay live; linked sound isn't touched. The new files appear in the media pool. One Undo step.
- **Decompose to Original** (Timeline menu) gives a rendered clip its original media and every setting back, keeping
  trims made since.

## 0.50.0

- **Change Clip Duration** (Ctrl+D on the EDIT page, Timeline menu, as in Resolve): type a new length as HH:MM:SS:FF
  for the chosen clips; their linked sound changes with them. RIPPLE SEQUENCE (remembered) moves everything after them
  on every unlocked track, so picture and sound stay in sync; without it the clip stops at the next clip on its track.
  A clip can't run past the end of its source, and PR7-VE says when one couldn't reach the length. One Undo step.
  On the COLOR page Ctrl+D still switches the current node on or off, as in Resolve.

## 0.49.0

- **Normalize Audio Levels** (Timeline menu, as in Resolve): choose audio clips, pick a target peak level (default
  -9 dBFS) and whether each clip is set on its own (INDEPENDENT) or all keep their balance (RELATIVE). PR7-VE reads each
  clip's loudest sample in the background and sets its clip volume so that peak lands on the target, as one Undo step.
  Volume points on a clip keep their shape. Clips edited while being read are left alone.
- Peaks are read 24 dB lower and added back, so sound that decodes past full scale (AAC often does) is measured
  correctly instead of being clipped at 0 dBFS.

## 0.48.0

- Detect Scene Cuts, as Resolve's, in the Timeline menu: choose video clips that hold several shots (an edited
  programme, a screen recording) and PR7-VE reads them, finds where the picture changes shot and blades the clip
  there, its linked sound too. One Undo step. It reads on its own thread with the progress in the status line; choose
  it again to stop. A clip edited while it's being read is left alone.
- Fixed: File > Media Management crashed when it started copying or moving (since 0.27.0). The progress box path
  only worked in the tests; a test now runs it the way the app does.

## 0.47.0

- Bypass Color Grades (Shift+D, Color menu), as Resolve's: the viewer shows every clip without its grade, inside
  compound clips and nested timelines too, so you can compare the whole edit before and after grading. Grading still
  works while it's on (the viewer stays ungraded); renders always carry the grade, and the project doesn't change.
  The status line says GRADES BYPASSED while it's on.

## 0.46.0

- Auto Align Clips (Based on Waveform), as Resolve's, in the Timeline menu: choose a camera clip and the sound recorded
  separately with it (or several), and the sound slides until its waveform lines up with the camera's (a clap, a word).
  The clip with a picture stays put; whatever is linked to a moving clip moves with it. One Undo step. Refused, with
  the reason, for clips without sound, a speed change, or fewer than two separate clips.

## 0.45.0

- Color Space Transform, as Resolve's: the COLOR page has an INPUT menu under LUT that turns log footage into Rec.709
  (Gamma 2.4): Sony S-Log3 / S-Gamut3.Cine, Panasonic V-Log / V-Gamut and ARRI LogC3 / Wide Gamut 3. TONE SIMPLE eases
  the highlights back into range (mid grey stays put); NONE clips them. It's per node, comes first in the node's
  grade (so the wheels work on the converted picture), and copies, pastes, saves and undoes with the rest of the grade.

## 0.44.0

Resolve's Dynamic Trim mode.

- **Timeline > Dynamic Trim Mode (W)** switches it on and off; the status line says DYNAMIC TRIM while it's on.
- With an edit point chosen (Trim Edit mode T, or V for the nearest one), **L** plays forward and **J** backward
  starting at the edit point, and **K** stops and moves the edit by exactly what was played: a roll moves the cut, a
  ripple lengthens or shortens the clip and everything after it follows. Press L or J again while playing to go
  faster, as usual. For a slip or slide, play starts where the playhead is.
- Each trim is one Undo step, and the playhead lands on the new edit so you can play again to fine-tune it. With no
  edit point chosen, or with W off, J / K / L play as they always have.

## 0.43.0

Resolve's Shot Match on the COLOR page.

- **Color > Shot Match to This Clip**: choose the clips you want to match on the timeline (Ctrl+click), put the
  playhead on the clip they should look like, and run it. Each chosen clip's node 01 gets LIFT and GAIN for red, green
  and blue so its black and white points (read at its middle frame) land on the reference's, as it looks graded. Shots
  from different cameras or times of day start out matched; you fine-tune from there.
- The reference keeps its grade; all the matched clips change in one Undo step. A clip of one flat colour is left as
  it is, and PR7-VE says how many were.

## 0.42.0

Resolve's Auto Color on the COLOR page.

- **Color > Auto Color (Alt+Shift+C)** balances the clip under the playhead from the frame you're on: it sets the
  current node's LIFT and GAIN for each of red, green and blue so the darkest pixels of each channel reach black and
  the brightest reach white (half a percent may pass either end). A dull picture gets its full range back and a colour
  cast in the blacks and whites goes, as Resolve's does.
- The node's own offset, temperature, tint and contrast are kept and taken into account; other nodes and the curves
  aren't touched. It's one Undo step, and the wheels show what it set, so you can carry on from there.
- A picture of one flat colour can't be balanced: PR7-VE says so and changes nothing. A channel that would need more
  than the wheels allow (GAIN 2.00) goes as far as they do.

## 0.41.0

Resolve's Edit Index on the EDIT page.

- **INDEX** beside MEDIA POOL and EFFECTS (also Workspace > Edit Index) lists every edit of the open timeline in record
  order: number, name, track, record in / out, source in / out and length. Titles show their kind, captions their
  words; switched-off clips are dimmed and a clip's colour shows on its number.
- **MARKERS** lists the markers instead: name, colour, start, duration and notes.
- **Search the index** keeps the rows where every word you type appears.
- **Click a row** and the playhead goes there; for an edit its clip (and its linked sound) is chosen too. The list
  follows every edit, Undo and timeline switch while it's open.

## 0.40.0

Resolve's Log wheels on the COLOR page.

- **PRIMARIES / LOG** keys above the wheels. LOG shows three wheels, **SHADOW**, **MIDTONE** and **HIGHLIGHT**, each
  with its master slider: each one shifts the colour (or, with the slider, the level) of only its own tones, so you can
  warm the shadows without touching the highlights.
- **LOW RANGE** and **HIGH RANGE** (33.3 and 55.0 at first, as in Resolve) set where the shadows end and the highlights
  start; the tones blend softly across each edge, so there's no band where they meet.
- They're part of the clip's grade like the other wheels: per node, copied and pasted, in stills, in Undo, in the
  saved project, and in what DELIVER renders.

## 0.39.0

Resolve's Cinema Viewer and Select Clips at Playhead.

- **Workspace > Viewer Mode > Cinema Viewer (P or Ctrl+F)** shows the viewer's picture alone over the whole screen,
  black around it, without the safe-area corners. Playback and every other key keep working there (Space, J / K / L,
  the arrows, marks, the edit keys); Esc or P again goes back. While it's open, frames are made at the screen's size,
  so the picture is sharp.
- **Timeline > Select Clips at Playhead (Shift+V)** chooses the clips under the playhead on every track that isn't
  locked or hidden (with their linked sound while linked selection is on).

## 0.38.0

Resolve's RGB Parade scope.

- **SCOPES > PARADE** (COLOR page): red, green and blue each drawn as its own waveform, side by side, on Resolve's
  0-1023 scale, so you can see which channel is clipping or crushed and balance them by eye (a neutral grey stands at
  the same height in all three). The panes are drawn in the family's red, peach and orange, as the R / G / B curves
  are. The scope you pick is remembered.

## 0.37.0

Resolve's Freeze Frame key.

- **Clip > Freeze Frame (Shift+R)** holds the frame under the playhead for the clip's whole length in one step, without
  the Change Clip Speed dialog. It acts on the chosen clip under the playhead, else the topmost visible one (as Match
  Frame does); the clip keeps its length, nothing after it moves, and its linked sound goes silent. Undo puts it back.
- Tidied a duplicate inside the window's code (two versions of the "chosen clips" helper; the one in use is kept).

## 0.36.0

Resolve's flat curves on the COLOR page.

- **CURVES** now has Resolve's mode menu: **CUSTOM** (the Y / R / G / B curves as before), **HUE VS HUE**,
  **HUE VS SAT**, **HUE VS LUM**, **LUM VS SAT** and **SAT VS SAT**. The flat curves start as a straight middle line
  (no change); click to put a point on the line, drag it up or down, right-click or double-click to take it out.
  - Hue vs Hue turns one colour into another (up to 180 degrees either way), keeping its brightness.
  - Hue vs Sat takes the colour out of one hue, or strengthens it (top = twice as strong).
  - Hue vs Lum brightens or darkens one hue (top = twice as bright).
  - Lum vs Sat and Sat vs Sat change saturation by brightness or by how strong the colour already is.
- Greys are never touched by the hue curves. The hue curves wrap round: red is at both ends (marked R, YL, G, CY, B,
  MG along the bottom, with letters, not a rainbow, to keep the family's colours).
- The curves go into the clip's 3D LUT with the rest of the grade, so playback, renders, nodes, copy / paste grade,
  Gallery stills and Undo all carry them.

## 0.35.0

Resolve's Dynamic Zoom, and a Paste Attributes fix.

- **DYNAMIC ZOOM** (the inspector's video section, under Composite): **ON** gives the clip a slow push in from the
  whole frame to a slightly smaller box (Resolve's default). The **START BOX** and **END BOX** are set with PAN X,
  PAN Y and SIZE (percent of the frame); **EASE** is Linear, Ease In, Ease Out or Ease In and Out; **SWAP** turns a
  push in into a pull out. It works under the clip's Transform (zoom and position still apply on top), and with
  keyframed Transform values too. Each change is one Undo step; switching it off keeps the settings.
- The render eases it with MLT's own keyframe easing, the same curve the preview uses.
- **Paste Attributes** has a **Dynamic zoom** group, and **Color grade** now carries the qualifier too (0.33.0's
  qualifier was left behind when pasting a grade that way).

## 0.34.0

Resolve's Gallery on the COLOR page.

- **GRAB STILL** (**Ctrl+Alt+G**, or the key above the clip strip) keeps the frame under the playhead as graded, and
  the clip's whole grade with it: every node, window and qualifier. Stills are labelled as Resolve labels them
  ("1.1.1", "1.2.1"...: timeline, still) and saved inside the project file, picture included.
- **GALLERY** / **CLIPS** above the strip switch between the clips and the stills.
- **Apply a still's grade**: double-click it (or middle-click, or right-click > APPLY GRADE, or Color > Apply Grade
  from Still). It goes on the current clip, or on every chosen clip when several are chosen on the timeline.
- **Reference wipe** (**Ctrl+W**, or WIPE): the chosen still on the left of the viewer and the current frame on the
  right, the left side named after the still, for matching one shot to another.
- Right-click a still to rename or delete it. Grab, apply, rename and delete are each one Undo step.

## 0.33.0

Resolve's HSL qualifier on the COLOR page.

- **QUALIFIER** (under WINDOW in the NODES column): press **PICK** and click a colour in the viewer, and the current
  node's correction only goes where the picture has that colour, as with Resolve's qualifier picker. A 3 × 3 pixel
  average is taken, so one noisy pixel doesn't decide it.
- **HUE**, **SAT**, **LUM** widen or narrow what's picked (hue in degrees around the picked colour), **SOFT** feathers
  its edge, **INVERT** grades everything except that colour. Each change is one Undo step.
- **HIGHLIGHT** (**Shift+H**) shows what's picked in its colours over grey, as Resolve's highlight mode does, so you see
  the matte while you adjust it. **OFF** removes the qualifier.
- A qualifier and a window together: only where both choose (a face inside a circle, say).
- The render uses frei0r's **select0r** keyer (HCI colour space, the same maths as the preview), through MLT's
  `mask_start` / `mask_apply`. The Windows engine now ships select0r beside cairoblend.

## 0.32.0

Resolve's COLOR page nodes and power windows.

- **NODES** (top right of the COLOR page): a clip's grade is now a chain of serial nodes, as in Resolve's node editor.
  **+ SERIAL** or **Alt+S** adds a node after the current one; click a node to grade it (the wheels, scrubbed values,
  curves and LUT show that node). Each node works on the picture the one before it made. **Ctrl+D** switches the
  current node off and on again; **Alt+;** / **Alt+'** go to the previous / next node; right-click a node to add,
  switch off, reset or delete it. A node with a grade has an orange dot, one with a window a ring.
- **WINDOW** palette: give the current node a **Circle**, **Linear** (rectangle), **Polygon** or **Gradient** window,
  and its correction only goes inside it (**INVERT**: only outside, for a vignette). PAN, TILT, WIDTH, HEIGHT, ROTATE
  and SOFT are scrubbed like the other values. The window is drawn over the viewer: drag inside it to move it, drag a
  polygon's corners to reshape it. Every drag is one Undo step.
- The preview while you drag is worked out the same way the render does it, and the render reads it back the same:
  windowed nodes use MLT's `mask_start` / `shape` / `mask_apply` with the window drawn as a soft map.
- Copy / Paste Grade, Apply Grade from One Clip Prior, Reset Grade (Shift+Home) and Paste Attributes' Color grade now
  carry every node and window. Clips graded before keep playing exactly as they did (one node, no window).
- The status line names the node: "CLIP 02 OF 06 · NODE 02 OF 02 · 3 GRADED".

## 0.31.0

Resolve's multicam editing.

- **Right-click two or more video files in the media pool > CREATE NEW MULTICAM CLIP USING SELECTED CLIPS…**: name it
  and choose how the cameras line up: **In point** (each from its In, or its start) or **Sound** (PR7-VE compares the
  cameras' sound and slides each one to match the first, as Resolve's Sound sync does). Each camera is an angle; the
  multicam clip shows up in the pool with a MULTICAM badge and goes onto the timeline like any clip.
- **MULTICAM** above the viewer opens the angle viewer beside it: every camera playing at the playhead, the angle you
  see outlined, the angle you hear underlined. Click an angle to cut to it at the playhead (picture and sound),
  **Alt+click** for the picture only, **Shift+click** for the sound only; or **Ctrl+1 … 9** / **Alt+1 … 9**
  (Timeline > Switch Multicam Clip Angle). Each cut is one Undo step and an ordinary cut you can trim or roll after.
- Double-click a multicam clip to open its cameras as tracks and adjust them; **Timeline > Flatten Multicam Clip**
  turns the chosen parts into plain clips of the camera files they show.
- Speed changes are refused on a multicam clip (as on a compound clip).
- 0.30.0 (adjustment clips) didn't publish: on Windows, cropping a video clip turned the cropped edges black instead
  of showing the track below. FFmpeg 9.1's drawbox (Windows' engine) handles a video in a format with no see-through
  part. Cropping now uses MLT's own `shape` filter with a rectangle drawn at the project's size, the same on every
  engine. So this release also brings 0.30.0's adjustment clips and its Windows fixes.

## 0.30.0

Resolve's Adjustment Clip.

- **Effects library > GENERATORS > Adjustment clip**: drag it onto a video track above your shots (or double-click it:
  the top video track, at the playhead). It has no picture of its own; whatever you put on it changes **everything on
  the tracks below it** for as long as it lasts: its effects (blur, mosaic, invert ...), its grade on the COLOR page,
  and its transform (zoom, position, rotation; a moved picture leaves black, as in Resolve). Tracks above it go over
  the changed picture untouched.
- It trims, blades, moves, copies, switches off (D) and saves like any clip; its keyframes play from its first frame.
  On the timeline it's a gradient bar marked A and ADJUSTMENT CLIP.
- 0.29.0 never published: on Windows its composite modes played as Normal and FCPXML lost file paths. Both are fixed
  here. Windows' MLT ignores FREI0R_PATH and only looks for frei0r plugins next to the running program, so PR7-VE now
  points it at its own engine folder and registers frei0r again; and a path like /media/clip.mov no longer turns into
  a broken `file://D%3A...` address when exported on Windows.

## 0.29.0

Resolve's Composite Mode and Cropping in the inspector. This is also the first published version since 0.26.0:
0.27.0 and 0.28.0 didn't pass Windows CI (fixed below), so their Relink Media, Media Management and Import / Export
Timeline arrive with this one.

- **COMPOSITE MODE** in the inspector's COMPOSITE section, as in Resolve: Normal, Add, Multiply, Screen, Overlay,
  Darken, Lighten, Color Dodge, Color Burn, Hardlight, Softlight, Difference, Exclusion, Hue, Saturation, Color and
  Luminosity. It decides how a clip mixes with the tracks under it; see-through parts (a title's background, a
  cropped edge) still show what's below. One Undo step per change; Paste Attributes carries it ("Composite mode").
- **CROPPING**: CROP LEFT / RIGHT / TOP / BOTTOM in pixels of the project; the cut-away part shows the tracks below,
  and the crop moves, zooms and turns with the clip's transform.
- The blend is frei0r's `cairoblend` (unmodified, run by MLT), now part of the bundled engine.
- **Fixed (Windows): Media Management's Move left the originals behind**, and a project closed by opening another kept
  its files open. Windows won't move or delete a file a program has open, so PR7-VE now lets go of every file before a
  move and when a project closes.

## 0.28.0

Resolve's File > Import Timeline and Export Timeline: EDL and FCPXML, to take an edit to or from another editor
(Resolve, Premiere, Final Cut Pro, Avid).

- **File > Export Timeline… (Ctrl+Shift+O)** writes the open timeline as:
  - **FCPXML 1.9**: every video and audio track, with each clip's file, its source range and where it sits; the cross
    dissolves on V1 go too.
  - **EDL (CMX 3600)**: V1 and the sound linked to it (an EDL holds one track, as in Resolve), times from 01:00:00:00,
    dissolves as CMX's D events, with each file's name and path noted so it can be found again.
  - What the file can't hold (titles, captions, compound clips, nested timelines, switched-off clips; speed changes are
    written at 100%) is left out and listed afterwards. Nothing is written wrong.
- **File > Import Timeline… (Ctrl+Shift+I)** reads an EDL or FCPXML (also Final Cut Pro's own, with connected clips,
  storylines and transitions) into a **new timeline**, opened, and one Undo takes it back. Files already in the media
  pool are used again; others are imported from where the file says they are; any that can't be found come in as
  **MEDIA OFFLINE** clips, so File > Relink Media can find them, as in Resolve. Picture and sound stay linked.
- **Fixed: a project whose file was missing when it opened couldn't be played.** It now plays black where that file's
  clips are (Resolve's Media Offline) until Relink Media finds it.

## 0.27.0

Resolve's Relink Media and Media Management.

- **Missing files are marked**: a file that was moved, renamed or deleted shows a red MEDIA OFFLINE badge in the media
  pool, and its clips say MEDIA OFFLINE on the timeline.
- **File > Relink Media…** asks for a folder and searches it (and its subfolders) for the missing files by name. When
  a name is found in several places, the one whose folders look most like the old path wins. Every timeline, compound
  clip and Undo step uses the found file, and it says how many were found and which are still missing.
- **File > Media Management…** copies or moves the project's media to one folder (for example to take a project to
  another computer or a backup drive): only the files the timelines use, or everything in the pool. It shows the total
  size first, never overwrites (a name already there gets " (2)"), copies through a temporary file, and the project then
  points at the new copies. Moving on the same drive is instant.
- The media pool's MEDIA OFFLINE badge sits at the top of the thumbnail so the length stays readable.

## 0.26.0

Resolve's Project Settings and its Live Save / Project Backups.

- **File > Project Settings… (Shift+9)**: the timeline's resolution (HD, Ultra HD, DCI 4K, QHD, 720p, vertical 1080 ×
  1920, 4:5, square, or a custom even size) and frame rate (23.976 to 60). A new resolution keeps everything where it
  was on the picture: positions (and their keyframes) and titles are scaled to the new size, in every timeline and
  compound clip. As in Resolve, the frame rate is locked once a timeline has clips in it (every cut is counted in
  frames); while nothing is placed, the media lengths and markers follow the new rate. Changing these isn't an Undo
  step (Resolve's aren't either).
- **The viewer takes the project's shape**: a vertical or square project shows a vertical or square picture (the viewer
  was always 16:9 before).
- **Project Backups** (on by default): while the project changes, a full copy is saved every 10 minutes into
  %APPDATA%\Paragon\PR7-VE\Backups, keeping the newest 20; a project with no file yet is backed up too.
  **File > Project Backups…** lists them, newest first, and opens one in place of the project (Save then writes it
  over the project's file).
- **Live Save** (off by default, as in Resolve): saves a project that has a file a few seconds after each change.
- Both are set in Project Settings' SAVE part.

## 0.25.0

Video effects, as in Resolve's Effects library (Open FX) and the inspector's Effects tab.

- **The Effects library has an EFFECTS tab**: Gaussian Blur, Sharpen, Mosaic, Vignette, Film Grain, Mirror, Invert,
  Stabilizer and Chroma Key. Drag one onto a video clip on the timeline (the clip is outlined while it can take it),
  or double-click it to put it on every chosen video clip. Each is one Undo step.
- **The inspector's EFFECTS section** (under the transform) lists the clip's effects in the order they run: each
  has ON / OFF, ▲ / ▼ to run it earlier or later, ✕ to take it off and a slider per setting (a drag is one Undo
  step). A chroma key's colour opens the colour picker.
- **Paste Attributes (Alt+V) has Effects**, so a clip's effects can be copied onto other clips.
- Effects are MLT's FFmpeg filters (gblur, unsharp, pixelize, vignette, noise, hflip / vflip, negate, deshake,
  chromakey), so the viewer, DELIVER and proxies all show the same picture; sizes are scaled to the render's size.
- The Effects library's four tabs now sit in two rows, so their names fit the panel.

## 0.24.0

Resolve's trims to the playhead and its forward / backward selection.

- **Trim Start (Shift+[) / Trim End (Shift+])** cut the chosen clips (else every clip under the playhead on the
  unlocked tracks) at the playhead and drop the part before / after it, leaving a gap. **Ripple Trim Start / End
  (Ctrl+Shift+[ / ])** close the gap instead: the clip keeps its place and everything after it moves on every
  unlocked track, so picture and sound stay in sync. Linked sound is trimmed with its picture.
- **Select Clips Forward (Y) / Backward (Ctrl+Y)** choose every clip from the playhead on, or up to it; **Alt+Y /
  Ctrl+Alt+Y** do it on one track (the chosen clip's, else the video destination).
- **Redo is Ctrl+Shift+Z only**, as in Resolve, because Ctrl+Y now selects clips backward.

## 0.23.0

Two more of Resolve's timeline commands.

- **Swap Clip Left / Right (Ctrl+Shift+, / Ctrl+Shift+.)**: the chosen clip changes places with the clip next to it
  on its track; a gap between them stays where it was, and each clip's sound comes with it. It's refused, with the
  reason, when a linked clip would land on another clip.
- **Edit > Delete Gaps** closes every stretch where nothing plays on any unlocked track (also before the first
  clip), so picture and sound stay in sync. One Undo step.

## 0.22.0

Three of Resolve's clip states.

- **Enable / Disable Clip (D)** switches the chosen clips off: the viewer and renders show what's under them (or
  black), their sound is silent, and transitions into or out of them aren't made. A switched-off clip is dimmed with
  its name struck out. D again switches them back on (a mixed choice switches every one off first).
- **Link Clips (Ctrl+Alt+L)** ties the chosen clips together, so they're chosen, moved, trimmed and split as one; on
  clips that are already one link it unlinks them, e.g. to move a clip's sound on its own.
- **Clip Color** (Timeline menu): the family's eight colours. A video clip's name bar takes it (its pictures stay), a
  sound clip's body does. Clear Color gives the clip its own colour back.

All three are saved with the project and each is one Undo step.

## 0.21.0

Drag clips out of the source viewer, as in Resolve.

- **Drag the source viewer's picture onto a track**: the clip goes there with the source's In..Out (or all of it),
  its sound onto the first unlocked audio track. The drop box on the timeline shows its real length.
- **VIDEO and AUDIO drag keys** (dashed, beside SOURCE / TIMELINE while a source is shown) drag only the picture or
  only the sound; a video-only drag goes onto video tracks, an audio-only one onto audio tracks. A file with no sound
  shows no AUDIO key.

## 0.20.0

Two more of Resolve's edit modes, on the same keys.

- **Fit to Fill (Shift+F11)**: the source's In..Out fills the timeline's In..Out exactly, sped up or slowed down
  (one speed for the clip, shown and editable like any speed change; its sound keeps its pitch). It needs In and Out on
  both sides, as in Resolve, and says so otherwise. A still simply takes the timeline's length.
- **Ripple Overwrite (Shift+F10)**: the timeline's In..Out, or the destination clip under the playhead, is replaced by
  the source clip and everything after it moves up or back by the difference, on every unlocked track.

## 0.19.0

Resolve's destination controls: say which tracks the edit keys edit into.

- **The track's name in its head is the destination control.** The video and audio destinations show their names on
  the family gradient (V1 / A1 until you choose). Click another track's name to make it the destination; F9, F10,
  F11, F12 and Shift+F12 then edit onto it.
- **Click the destination itself to unplug that kind**: its name is struck out and the edits bring only the picture
  (or only the sound). Click any track of that kind to plug it in again.
- A locked destination is said, never edited around. The choice is saved with the project and each timeline keeps its
  own; changing it is one Undo step.

## 0.18.0

Resolve's Match Frame and the rest of its In / Out keys.

- **F, Match Frame**: on the timeline, the file of the clip under the playhead opens in the source viewer at the very
  frame shown (speed changes counted; a chosen clip under the playhead wins, else the topmost visible track). In the
  source viewer, F goes to the place in the timeline that shows the frame. Titles, captions and compound clips have no
  file to match and say so.
- **X, Mark Clip**: In and Out around the clip under the playhead; in the source viewer, around the whole file.
- **Shift+I / Shift+O** go to the In / Out; **Alt+I / Alt+O** clear just the In or just the Out (Alt+X still clears
  both). All of them work on the side the viewer shows.

## 0.17.0

Resolve's source viewer: look at a clip, set its In and Out, then edit it in.

- **Double-click a file in the media pool** and the viewer shows it on its own: SOURCE VIEWER, its name and length,
  its own playhead. (Before, a double-click appended the file at the end of the timeline; Append is now Shift+F12 or
  the pool's right-click menu, as in Resolve.) Power bin files are shown without being imported.
- **I / O in the source viewer mark the file**, apart from the timeline's In / Out; each side keeps its own marks and
  playhead. **Q** (or the SOURCE / TIMELINE keys above the viewer) switches between them; a click on the timeline, or
  the COLOR, AUDIO and DELIVER pages, go back to the timeline.
- **F9 insert, F10 overwrite, F12 place on top and Shift+F12 append** take the source's In..Out at the timeline's
  playhead (Resolve's three-point editing: the timeline's In / Out still say where and how long when set; an Out alone
  backtimes the clip). F11 replace starts from the source's In. The viewer stays on the source, so the next part of
  the same file can be marked and edited in straight away; the timeline's playhead moves to the end of the edit.
- Compound clips and timelines still open in the timeline on a double-click; a file gone from the disk is said.

## 0.16.0

Resolve's power bins: bins every project shares.

- **File > New Power Bin…** makes a bin that isn't in the project: it's kept in PR7-VE's own folder
  (%APPDATA%\Paragon\PR7-VE\powerbins.json), so **every project shows it**. Its button in the bins row has a dashed
  red edge.
- **Add files to one** with File > Add to Power Bin… (asked which, when there are several), or right-click media in
  the pool > ADD TO POWER BIN. Only media files go in (compound clips and timelines belong to their project), and a
  file is in a power bin once.
- **Use them like any media**: double-click (appends at the end of the timeline), drag onto the timeline, or F9 / F10 /
  F11 / F12. The file is imported into the project the first time (its length read again at the project's frame
  rate), never twice; a file that's gone from the disk is said, not imported.
- Right-click a power bin's button to **rename or delete** it, and an item in it to **remove** it. None of these
  touch the files or the projects that use them. Power bins aren't part of a project's Undo (they belong to no
  project), as in Resolve.

## 0.15.0

Resolve's smart bins: bins that fill themselves.

- **File > New Smart Bin…** asks for a name and rules: **Name**, **Extension** (contains / is / starts with / ends
  with, or doesn't contain), **Type** (video, audio, still, compound clip, timeline), **Usage** (used in a timeline or
  not), **Duration** (longer / shorter than so many seconds), **Bin** and **Proxy** (linked or none), matching **all**
  or **any** of them. The dialog counts what matches while you type and says what's wrong (no name, a name already
  used, a duration that isn't a number) before it lets you create the bin.
- A smart bin is a button in the bins row with an orange edge; its tooltip reads the rules ("Type is video and
  Duration longer than 5 s"). It always shows what matches now: import, edit or delete and it follows.
- **Right-click a smart bin** (or File > Edit Smart Bin… / Delete Smart Bin) to change or remove it. Deleting one
  never deletes media. Smart bins are saved in the project and are part of Undo.
- Windows build: MSYS2's FFmpeg 9.1 needs libcurl, which its package doesn't pull in; the build now installs it, so
  the engine's FFmpeg module loads.
- Media pool: the bins row keeps its own list of buttons, so a bin removed a moment ago can't be counted again.

## 0.14.0

Resolve's timelines: several in one project.

- **File > New Timeline (Ctrl+N)** makes an empty timeline ("Timeline 2", or the name you type) and opens it. New
  Project no longer has a key (Resolve's).
- Timelines show in the media pool after the clips, with a **TIMELINE** badge (**TIMELINE · OPEN** on the one being
  edited). **Double-click** one to open it; each keeps its own clips, tracks, markers and playhead. The name above
  the timeline (and on the AUDIO page) is the open timeline's.
- **A timeline can go into another one** (drag it from the pool, or right-click > Append): it plays there as a
  nested timeline, as a compound clip does: double-click to open it inside, Decompose in Place to take its clips out.
  A timeline never goes inside itself (directly or through another), and a shorter one is cut in the timelines that
  hold it.
- **File > Duplicate Timeline** ("Timeline 1 copy"), **Rename Timeline…** and **Delete Timeline** act on the
  timeline chosen in the pool, else the open one. The last timeline and one used in another can't be deleted (said).
- Switching timelines is one Undo step; DELIVER renders the open timeline. Projects from earlier versions open with
  their timeline as Timeline 1.
- Media pool: an edit that only changes a length or a name keeps what's chosen in the pool.

## 0.13.0

Resolve's compound clips.

- **Timeline > New Compound Clip** turns the chosen clips (and their linked sound) into one clip, from the first chosen
  frame to the last, named "Compound Clip 1" or what you type. It plays exactly as before: gaps, layers and sound are
  kept inside. A clip left between the chosen ones, captions and locked tracks are refused, with the reason said.
- A compound clip is an ordinary clip: move, trim, blade, transitions, its own transform and grade, Undo. It shows in
  the media pool with a **COMPOUND** badge and can be placed again from there (but never inside itself).
- **Double-click** it (or Timeline > Open in Timeline) to edit its inside on the timeline; the name above the timeline
  becomes a path ("TIMELINE 1 > ARRIVAL"): click a name, or Timeline > Back to Parent Timeline, to go back out. The
  playhead stays on the same picture both ways. A longer or shorter inside changes the compound clip's length; clips
  of it that ran past the new end are cut there.
- **Timeline > Decompose in Place** puts the clips inside back on the timeline where the compound clip is, cut to the
  part it showed, on its track and the ones above (sound: below), adding tracks when needed.
- Compound clips can hold compound clips. Saving, Undo and DELIVER work with one open (DELIVER renders the whole
  timeline).
- Media pool: refilling it after an edit no longer leaves an old bin button over the list.

## 0.12.0

Resolve's subtitles.

- **Subtitle tracks** (ST1, ST2 ...) sit above the video tracks. Timeline > Add Subtitle Track adds one;
  **Timeline > Add Subtitle** puts a three-second caption at the playhead (on a new ST1 when there's none) and asks
  for its words. **Double-click** a caption to change them; a line break starts a second line.
- Captions are ordinary clips: move, trim, blade, ripple, Trim Edit mode, copy / paste and Undo work on them, and an
  insert or ripple delete keeps them in sync with the picture. The eye hides a track, the lock locks it.
- The viewer shows the captions under the playhead: Inter, white on an onyx box, centred near the bottom (two lines
  grow upwards).
- **File > Import Subtitle** reads a SubRip (.srt) file onto a new track (UTF-8 or Windows' own encoding; italics tags
  dropped). **File > Export Subtitle** writes the chosen caption's track (else the first) as .srt.
- PR7-VE says which captions are hard to read: more than two lines, a line over 42 characters, or less than 0.8 s on
  screen (said, never refused).
- **DELIVER > Subtitles**: Off, **Export as a separate file** ("film.srt" beside "film.mp4"; "film - ST2.srt" for more
  tracks, timed from the render's first frame) or **Burn into video**.

## 0.11.0

Resolve's Trim Edit mode (T, a new key on the timeline's toolbar).

- **Roll**: drag a cut; the clip before and the clip after change together (the sound's cut with them), nothing else
  moves.
- **Ripple trim**: drag just inside a clip's edge; the clip gets longer or shorter and everything after it, on every
  unlocked track, moves with it so picture and sound stay in sync. A head trim keeps the clip where it starts.
- **Slip**: drag inside a clip; it keeps its place and length and shows another part of its source.
- **Slide**: drag a clip's name bar; it moves along the track with its content and its neighbours give or take the
  frames (or the gap beside it does), so the timeline keeps its length.
- The timeline shows the result while you drag; the release is one Undo step. Every trim stops at what the media has
  (a drag past it stops there instead of failing). The chosen edit is marked in orange.
- Keys: **,** and **.** nudge the chosen edit a frame, **Shift+,** / **Shift+.** five; **V** chooses the edit point
  nearest the playhead, **U** switches between the left clip's tail, both and the right clip's head, **E** extends the
  edit to the playhead, **Esc** lets it go. With no edit point chosen, , and . nudge the chosen clips.

## 0.10.0

Resolve's markers.

- **M** adds a marker at the playhead in the colour you used last; **M on a marker** (or a double-click on its flag)
  opens it: name, notes, colour (the family's eight: pink, rose, red, orange, amber, peach, pearl, onyx) and duration.
  A marker longer than one frame shows a bar along the ruler; the viewer names the marker under the playhead.
- Flags on the ruler: drag to move (snapping, never onto another marker), right-click for colours, Edit, Delete and
  Delete All. **Shift+Up / Shift+Down** jump to the previous / next marker; Timeline > Delete Marker / Delete All Markers.
  Every change is one Undo step. Projects from earlier versions keep their markers (the name they had).
- **YouTube chapters**: File > Export Markers as YouTube Chapters writes "0:00 Intro / 1:15 Vows ..." for the video's
  description (an Intro at 0:00 when no marker is there, unnamed markers "Chapter n") and says what would stop YouTube
  showing them (fewer than three, or one under ten seconds). DELIVER's **YouTube chapters from markers** writes
  "<name> - chapters.txt" beside the render, timed from the render's start (In / Out renders included).
- File > Export Markers as CSV: Resolve's Edit Index columns (#, Name, Color, Start, Duration, Notes), opens in Excel.
- On the ruler, a marker's name takes the place of the timecode under it.

## 0.9.0

Resolve's clipboard and edit keys.

- **Copy / Cut / Paste clips** (Ctrl+C / Ctrl+X / Ctrl+V): pasted at the playhead over what's there, on the same
  tracks, with their sound when linked selection is on; the playhead moves to the end of what was pasted, so pasting
  again puts the next copy straight after. **Ripple Cut** (Ctrl+Shift+X) closes the gap; **Paste Insert**
  (Ctrl+Shift+V) pushes everything after the playhead later instead of covering it.
- **Paste Attributes** (Alt+V): choose which of the copied clip's settings go onto the selected clips (zoom, position,
  rotation, cropping, opacity, color grade; volume, pan, fades) and whether keyframes keep their timing or stretch to
  the new clip's length.
- **Edit keys** with the clip chosen in the media pool: **F9 Insert**, **F10 Overwrite**, **F11 Replace** (the clip under
  the playhead takes the new media, same place and length, its look kept), **F12 Place on Top** (on the first free
  track above, a new one when needed). With the timeline's In and Out marked, the edit goes at In and lasts to Out
  (Resolve's three-point editing); afterwards the playhead moves to the end of the edit and the marks clear.
- On the COLOR page Ctrl+C / Ctrl+V still copy and paste the grade.
- The playhead can go to the very end of the timeline, after the last frame (End, and after a paste or an append).

## 0.8.0

Proxies, as Resolve's Proxy Media.

- **Generate Proxy Media** from the media pool's right-click menu: small, easy-to-play copies made in the background
  (one at a time), in **DNxHR LB** (.mov, the default), **ProRes 422 Proxy** or **H.264**, at **auto** (halved until
  540 lines or fewer), original, half, quarter, eighth or sixteenth size. They go in a **Proxy** folder beside the
  media (Resolve's place), or a folder you choose in **Proxy Settings**; where the media's folder can't be written,
  PR7-VE's own Proxy folder.
- **Link Proxy Media** (a file you already have; it must be the same clip, the same length), **Unlink**, **Delete**.
  Proxies already in the usual places are linked by themselves on import and on opening a project.
- **Playback > Proxy Handling**: prefer proxies, prefer camera originals (proxies only while an original is offline),
  or off. A clip whose original is offline still plays from its proxy, sound included.
- **DELIVER** renders the camera originals; tick **Use proxy media** for a quick draft. Originals that are offline are
  rendered from their proxies, and the job says so.
- The pool shows **PROXY**, **PROXY 42 %** with a bar while one is made, **PROXY · WAITING** and **PROXY OFFLINE**; the
  status line counts them; the viewer says **PROXY · 960 × 540** when the picture comes from a proxy.
- Linking and unlinking proxies isn't an edit: Undo leaves the links alone.

## 0.7.0

Transitions, as Resolve's Video and Audio Transitions.

- **Video**: Cross Dissolve, Dip to Color, Edge Wipe, Clock Wipe, Iris, Barn Door, Push and Slide. **Audio**: Cross
  Fade +3 dB (equal power, the standard), 0 dB and -3 dB.
- Drag one from the Effects library's TRANSITIONS onto a cut (the cut lights up), or double-click its tile for the cut
  nearest the playhead. **Ctrl+T** puts the standard transitions (★) on picture and sound; **Alt+T** picture only,
  **Shift+T** sound only. Right-click a transition: duration, alignment, set as standard, copy / paste, delete.
- On the timeline a transition is a box over the cut: click it to choose it, drag an end to change its length,
  Delete removes it (the clips stay).
- The inspector's **TRANSITION** section: type, duration (seconds and frames), alignment (**start on edit**, **center
  on edit**, **end on edit**), ease (none, in, out, in and out), and each type's own settings: angle and feather for
  wipes, angle for push / slide, the colour for a dip, reverse.
- A transition needs spare frames past the cut on both clips (handles); it's shortened to what there is.
- Fixed: after a keyframed transform's last key the clip could swing back instead of holding still (MLT's affine filter
  repeats its keys unless told not to).
- The Timeline menu is now T**i**meline (Alt+I) so Alt+T reaches the transition key.

## 0.6.0

Speed, as Resolve's Change Clip Speed and retime controls.

- **Change Clip Speed (R)**: the whole clip at one speed, typed as a speed %, frames per second or a duration (each
  follows the others), **reversed** or a **freeze frame** (the frame at the playhead for the clip's length).
  **Ripple Sequence** moves the clips after it with its new end (off: a longer clip only grows up to the next one);
  **Pitch Correction** keeps voices and music at their pitch at other speeds (on by default). 1 % to 2000 %.
- **Retime controls (Ctrl+R)**: a speed bar on the clip with each segment's speed and ▾. Its menu: CHANGE SPEED
  (10 % to 400 %, or OTHER…), REVERSE SEGMENT, FREEZE FRAME, RESET TO 100 %, ADD / REMOVE SPEED POINT, and the
  Ripple / Pitch switches. Drag a speed point to move it (the clip keeps its length). Chevrons over the picture show
  each segment's speed (closer = faster, reversed point back, two bars = a freeze).
- The **inspector's SPEED** section: the segment under the playhead (or the whole clip with the playhead off it),
  its frames per second, the clip's duration, Reverse, Pitch Correction and Ripple Sequence.
- A retimed clip's name says its speed (or RETIMED); the status line and the viewer say the speed under the playhead.
- Linked sound changes with its picture; a freeze is silent. Trims, blade, glue, dissolves, keyframes, Undo and
  saving all work on retimed clips, and renders play exactly what the viewer shows.
- The inspector scrolls when its sections are taller than the panel, so it never squeezes the timeline.

## 0.5.0

Keyframes, as Resolve's inspector keyframes.

- Every inspector value can move over time: **zoom, position X / Y, rotation, opacity, volume and pan**. Each row ends
  in **◀ ◆ ▶**: ◆ adds a key at the playhead holding the value playing there (or takes the key there away; the last
  one leaves its value on the clip), ◀ / ▶ go to the previous / next key. A filled ◆ = a key here, hollow orange =
  keys elsewhere; the section says ANIMATED, the number turns orange.
- Change an animated value anywhere and a key is made there (Resolve's). Values between keys follow the key's
  **easing**: right-click ◆ for LINEAR, EASE IN, EASE OUT, EASE IN AND OUT (MLT's own curves, so what you see is what
  renders), or DELETE KEYFRAME. Volume keys are the AUDIO page's volume points (straight lines in dB).
- The **viewer** draws the selected clip's motion path (dashed orange, its keys as white dots, "KEY 2 OF 3" when the
  playhead is on one).
- A clip with keys shows **◆ on its name bar**: click it for its **KEYFRAMES** lane under the track: a row per
  animated value (ZOOM, POSITION, ROTATION, OPACITY; VOLUME, PAN), its course and keys. Click a key to go to it, drag it
  to move it (one Undo step), right-click it for its easing. Tracks share the timeline's height (down to a slimmer
  lane), so every track stays in view with the lane open.
- **[ / ]**: the previous / next keyframe of the selected clip. The status line counts its keyframes.
- Keys stay with the picture through blade, trims, glue, Undo and saving; renders play them exactly as the viewer.
- Fixed: on Windows a photo or a title could still show the wrong picture in the viewer at some sizes (0.4.0's fix
  wasn't enough: a picture is now only ever read at its first frame). 0.4.0 was held back by this, so this is also
  the release that brings 0.4.0's titles.

## 0.4.0

Titles, as Resolve's Effects library and Text+ titles.

- **EFFECTS** beside the media pool (MEDIA POOL | EFFECTS): TRANSITIONS, TITLES and GENERATORS as tiles, each tile
  the title itself; search looks through every tab. Drag a tile onto a video track (five seconds), or double-click it
  to put it at the playhead on the top video track. The cross dissolve's tile goes on the selected cut (Ctrl+T).
- Titles: text, scrolling credits (rising from below the frame until they've left the top), lower thirds left /
  middle / right (a box with a red rule), a title card, and a solid colour generator.
- The inspector's **TITLE** tab (and VIDEO for the transform): the text, font, style, colour (eight swatches and "…"
  for any colour), size, tracking, line spacing, alignment, position, background box (opacity, corner) and drop
  shadow (distance, softness), fade in / out. A typing spell or a slider drag is one Undo step.
- The **viewer** shows the selected title's box dashed in orange: drag it to move the title.
- On the timeline a title is a gradient bar with "T" and its first line; **double-click** it to edit the text. Blade,
  trims, moves and Undo work on titles as on clips. The status line counts titles.
- Fixed: a photo (or any picture) could show white in the viewer on Windows when the timeline started past its
  first frame.

## 0.3.2

The timeline's tools answer PR7-S's keys, and PR7-S's RANGE and GLUE tools are here.

- **1 SELECT, 2 RANGE, 3 BLADE, 4 GLUE** (Timeline menu, and four keys over the timeline). Resolve's A (selection)
  and B (blade) still work.
- **RANGE**: drag across the tracks to mark a stretch of time on the ones you cross (shaded, and marked on the ruler).
  Backspace empties it and leaves the gap; Delete (or Shift+Backspace) takes the time out and closes the gap; Esc
  clears it. It works on the AUDIO page's timeline too.
- **GLUE**: click a clip to join it to the next one, when that is the piece cut from it (the same recording carrying
  straight on, with the same settings, so nothing is lost); its linked sound is glued with it. Alt-click glues every
  piece after it. Fades and volume points of both pieces are kept.
- Fixed: after Undo or opening a project, a new cut could be given the link of another clip pair, so clicking one
  piece also selected (and moved or deleted) pieces it had nothing to do with.

## 0.3.1

- **The header shows the PR7-VE mark alone**, at the left where the word PARAGON was: PARAGON is off every family app's header (the owner's choice). The window's title, the installer and the app's name are unchanged.

## 0.3.0

The AUDIO page (Shift+7), as Resolve's Fairlight page. What you hear is what renders: every setting is an MLT / SoX /
FFmpeg filter in the timeline itself.

- TIMELINE: the audio tracks in tall lanes, each clip with its waveform (drawn at the level it plays). Drag a clip's
  volume line up or down; Alt+click the line for a volume point, drag points, double-click one away; drag the squares
  at a clip's top corners, or Alt+drag from its edge, for a fade in / out. Selection, blade and trims are the EDIT
  page's.
- MIXER: a strip per track with its EQ and DYNAMICS (click to open them above), pan (drag up / down), the fader beside
  its meters (double-click: 0 dB), M (mute) and S (solo), as keys too; MAIN with its own fader and meters.
- EQ: high-pass (12 dB/octave), band 1 low shelf, bands 2-3 bells, band 4 high shelf. Drag a band's dot for frequency
  and gain, the wheel over it for its width, double-click to flatten it; or drag the numbers below. The curve is
  worked out with the same formulas the filters use, so it's what you hear. EQ ON / OFF per track.
- DYNAMICS: a compressor per track (threshold, ratio, attack, release, make-up) with its curve and how much it's
  turning down right now; MAIN's limiter with its ceiling (off by default, as in Resolve).
- LOUDNESS: integrated, short-term and momentary loudness, true peak and range while you play (EBU R128 / ITU-R
  BS.1770), with its history against the target (YouTube -14, EBU R128 -23, podcast -16 LUFS). RESET starts measuring
  again; NORMALIZE TO measures the whole timeline as it renders and sets MAIN's fader to reach the target.
- Every drag is one Undo step; playback carries on while you change things.

## 0.2.0

The COLOR page (Shift+6), as Resolve's: every video clip gets its own grade, and what you see is what renders.

- PRIMARIES · WHEELS: LIFT (the blacks), GAMMA (the mids), GAIN (the whites) and OFFSET (everything). Drag a wheel's dot
  towards a colour to tint that range, its slider for brightness alone; double-click to reset. TEMP, TINT, CONTRAST,
  PIVOT and SAT are dragged left / right (double-click resets); the reset key sets the whole clip back.
- CURVES: luma or one of R / G / B; click to add a point, drag it, double-click or right-click to remove it.
- LUT: any .cube file (3D or 1D) as a look on top of the grade; the last eight are remembered. A LUT that's been
  moved plays ungraded and the viewer says LUT NOT FOUND.
- SCOPES: waveform, histogram and vectorscope of the viewer's frame (the vectorscope's red lines up with the wheels' R).
- The viewer's SPLIT · BEFORE / AFTER (Shift+W); the clip strip (click a clip to go to it; graded clips say GRADED).
- Copy Grade Ctrl+C, Paste Grade Ctrl+V, the clip before's grade with =, Reset Grade Shift+Home; every change is one
  Undo step.
- Drags show at once in the viewer; the timeline itself is rebuilt a quarter of a second after you stop. The grade is
  one colour table per clip, applied by FFmpeg in playback and renders alike, so renders match the viewer.

## 0.1.1

- **Check for Updates works when GitHub is asked too often.** GitHub answers its update address only 60 times an hour per internet connection, and every family app and PR7-U count against the same 60 (PR7-U asks for all of them at once), so checks stopped at "GitHub couldn’t be reached (rate limit exceeded)". When GitHub says no, the newest release is now read from GitHub's web pages instead (its page, its files list and the notes from its CHANGELOG.md), which that limit doesn't cover; after a "rate limit" answer the pages are used straight away until GitHub resets. A download whose size the pages don't give is checked against its own length, so a broken one is still never run.

## 0.1.0

The first release: the EDIT and DELIVER pages (COLOR and AUDIO come next, as updates).

- EDIT: import media (video, sound, pictures) into the media pool and its bins; the timeline viewer with sound,
  J / K / L shuttle, frame steps, In / Out, loop; the timeline: drag media in, move, trim (ripple with the trim keys),
  blade (B, Ctrl+B), dissolves (Ctrl+T), snapping, linked selection, markers, extra tracks, zoom; the inspector's
  transform, opacity, volume and pan; Undo / Redo; save and open `.pr7ve` projects (double-click one to open it).
- DELIVER: presets YouTube 1080p, YouTube 4K, ProRes Master, H.265 Small, Audio Only, or Custom (MP4 / MOV / MKV /
  WAV; H.264, H.265, ProRes 422 HQ, AV1; AAC or 24-bit PCM; any size; quality). The whole timeline or the In / Out
  range. The render queue renders in the background with progress and time left; Open, Show in Folder, and Open in
  PR7-M when done. NVENC (NVIDIA) is used when the PC has it, the software encoder otherwise.
- Renders say their colour standard (BT.709 HD, BT.601 SD), so every player shows the same colours.
