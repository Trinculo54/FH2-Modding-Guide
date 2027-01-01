# 24. Developer switches, live changes and reloading

Most changes to Forza Horizon 2 show from the next start, and a restart for every try is slow work. This chapter is
about what can change while the game runs: the developers' command-line switches that the finished game still reads,
the game database in memory, which files the game reads again and when, and the thread traps that crash a mod that
does this carelessly. Read [chapter 5](05-hooking.md) and [chapter 16](16-game-loop.md) first if you plan to do any
of it from code. If you only want to know whether your edited file needs a restart, go straight to
[24.2](#242-what-shows-without-a-restart).

All addresses are for `forza_durango_release_final.exe` of 24 Nov 2015 (TimeDateStamp `0x565501ED`, SizeOfImage
`0x3A18000`), image base `0x140000000`, written as `game+0xRVA`. Marks are the guide's own: **proven in game**,
**offline only**, **unconfirmed**.

## Contents

- [24.1 What do you want to do?](#241-what-do-you-want-to-do)
- [24.2 What shows without a restart](#242-what-shows-without-a-restart)
- [24.3 The developer switches](#243-the-developer-switches)
- [24.4 Which switches to leave alone](#244-which-switches-to-leave-alone)
- [24.5 What picks where a session starts](#245-what-picks-where-a-session-starts)
- [24.6 Other developer leftovers](#246-other-developer-leftovers)
- [24.7 The database in memory](#247-the-database-in-memory)
- [24.8 Getting the car you drive to take a change](#248-getting-the-car-you-drive-to-take-a-change)
- [24.9 How the game keeps files, and replacing one in place](#249-how-the-game-keeps-files-and-replacing-one-in-place)
- [24.10 Thread traps](#2410-thread-traps)
- [24.11 Master address table](#2411-master-address-table)
- [24.12 Open questions](#2412-open-questions)

## 24.1 What do you want to do?

| Goal | Way | Where |
|---|---|---|
| Try a car's texture, material or engine bank again and again | keep it loose in a car pack, overwrite it in place, change car and come back | [24.2](#242-what-shows-without-a-restart) |
| Tune gearing, mass, springs or tires while driving | write the row in the database in memory, then rebuild the car | [24.7](#247-the-database-in-memory), [24.8](#248-getting-the-car-you-drive-to-take-a-change) |
| Try a UI page again | overwrite the page, leave it and open it again | [24.2](#242-what-shows-without-a-restart) |
| Hold the hour or the weather for a test | the time and weather switches, or the calls in [chapter 9](09-hooks-audio-weather-liveries.md#95-change-the-weather) | [24.3](#243-the-developer-switches) |
| Turn off shadows, the sky, the radio or the HUD for a test | a switch | [24.3](#243-the-developer-switches) |
| Start in another world, or skip the car meet at start | `stateflow\boot.xml` or a switch | [24.5](#245-what-picks-where-a-session-starts) |
| Ship a change to players | `add_sql`, `set_file` or a car pack, which count from the start ([chapter 2](02-platform.md)) | |

Everything live is a tool for making mods, or for a setting the player changes in play. What a mod ships should also
be in place at the start, because a live change is gone when the game closes.

## 24.2 What shows without a restart

| Change | When the game reads it | To see it | Mark |
|---|---|---|---|
| **Database: a car's parts and physics** (`List_Upgrade*`, `List_SpringDamperPhysics`, `List_TireCompound`, `List_TorqueCurve`...) | each time a car loads | change car and come back, or rebuild the car ([24.8](#248-getting-the-car-you-drive-to-take-a-change)) | proven in game for final drive, mass, springs and tire grip; the rest offline only |
| Database: prices, categories, upgrade shop, paint shop lists | mostly each time the menu or page opens | leave the page and open it again | offline only |
| Database: a race's drivers and lent car (`AnthemEventParticipants`, `EventCars`) | as each race is set up | start the race again | offline only |
| Database: the AI driving tables, split points, graffiti boards | when a world loads | travel to the other world and back | offline only |
| Database: **races** (`AnthemEventRaces`: track, laps, mode, hour, weather, AI count) | once, at start | restart | offline only |
| Database: career lists, championships, Wheelspin prizes | once, when the profile loads | restart | offline only |
| String tables ([4.6](04-game-data.md#46-string-tables)) | once, at start | restart | offline only |
| A UI page (`.xaml`) | each time the page opens | leave the page and open it again | proven in game |
| A car texture, loose in a car pack | when a car that uses it loads and nothing else holds it | change to another car and back | proven in game |
| A car material, loose in a car pack | the same | the same | proven in game |
| A car's own engine bank | the same, if no other car near you uses that bank | the same | proven in game |
| A car model, or anything in a **car zip** | the zip is opened once at start and kept open | restart | offline only |
| A world's texture or material | when nothing uses it any more, so every zone that needs it must have streamed out | restart, in practice | unconfirmed |
| A particle bank (`.fxb`) | once, at start | restart. Loading it again while the game runs changes nothing on screen: [18.16](18-particles.md#1816-from-code-threads-and-live-changes) | proven in game |
| The time-of-day and weather banks | when a simulation starts, through a cache that keeps the loaded copy | restart | unconfirmed |
| Other sound banks | when the last user of the bank has let go | restart, or unload and load by name ([24.9](#249-how-the-game-keeps-files-and-replacing-one-in-place)) | unconfirmed |
| `media\GlobalRegistry.xml` (tunables by path, such as `AI/...`, `Activity/...`, `UI/UICamera/Tweak/...`) | at start | restart | offline only |
| A new file, zip, world folder or car | the game's list of files and zips is made at start | restart ([6.7](06-hooks-world.md#what-still-needs-a-restart)) | proven in game |

The full list of when each database table is read is in [4.5.13](04-game-data.md#4513-when-the-game-reads-each-table).

Three rules for editing a file while the game runs:

1. **The file must have been there at the start.** The game answers "does it exist" from a list made at start-up. Put a
   copy of the stock file in your pack first, start the game, then edit that copy.
2. **Write into the existing file** (open it, write, set its end). The platform hard-links each pack's `media` folder
   into `T:\fh2-platform\packs\<pack>` at every start, so writing in place changes what the game sees. An editor that
   saves by making a new file and renaming it breaks that link, and the game keeps reading the old one. Offline only.
3. **Keep the loose file out of the pack's zip.** When a pack has the car's whole zip and the same material loose, the
   zip wins ([4.4](04-game-data.md#which-copy-wins-with-car-packs)).

## 24.3 The developer switches

### What they are

The game parses a command line into one static object, `CForzaCommandLineParameters`, at `game+0x34AF7D0`. The parsers
know 589 names. Of the 511 that are a flag, a whole number or a decimal number, 255 have code that reads them; for the
other 256 no reader was found. Stock Azimuth passes no arguments, so every switch has its default until a
mod writes the field.

A switch is a field at a fixed offset in that object:

| Type | Size | Written as |
|---|---|---|
| flag | 1 byte | 0 or 1 |
| int | 4 bytes | a whole number |
| float | 4 bytes | a float |

The object itself is offline only (read from the code); writing its fields from a mod is proven in game.

### How a mod sets one

1. From your own thread, wait for the game (`wait_for_game`). No hook is needed: you only write data.
2. Wait until the object has been built: its first 8 bytes point to its vtable, `game+0x2C5CAD8`. The game builds it
   the first time something asks for it. In three starts that was 4.5 to 4.9 seconds after the exe was mapped.
3. Read the field's value first and keep it, so you can put it back. **The default is often not 0**:
   `rendercollisionmesh`, `zoomoutminimap` and `boottocarmeet` start at 1, the time and weather switches at -1.
4. Write the field.

```cpp
#include <windows.h>
#include <atomic>
#include "fh2mod.h"

constexpr size_t kOptions     = 0x34AF7D0;   // CForzaCommandLineParameters, a static object
constexpr size_t kOptionsVt   = 0x2C5CAD8;
constexpr size_t kTimeSpeed   = 0x2DB0;      // float, game seconds in a real second; -1 = not set
constexpr size_t kNoDriverLabels = 0x3B30;   // flag

static char* g_options;                      // null until it can be written

static bool wait_for_options(char* game, DWORD ms) {
    auto vt = reinterpret_cast<void* volatile*>(game + kOptions);
    for (ULONGLONG end = GetTickCount64() + ms; GetTickCount64() < end; Sleep(1))
        if (*vt == game + kOptionsVt) { g_options = game + kOptions; return true; }
    return false;
}

template <class T> static T swap_switch(size_t offset, T value) {   // returns the old value: keep it
    auto at = reinterpret_cast<T volatile*>(g_options + offset);
    T old = *at;
    *at = value;
    return old;
}

static DWORD WINAPI start(LPVOID p) {
    auto api = static_cast<const FH2ModApi*>(p);
    char* game = static_cast<char*>(api->wait_for_game(0xFFFFFFFFu));
    if (!game || !wait_for_options(game, 60000)) return 0;
    swap_switch<unsigned char>(kNoDriverLabels, 1);
    return 0;
}
```

`wait_for_game` returns NULL for another game or another build, so the offsets are safe after it. The sketch has not
been compiled for this guide.

**When a write counts.** A switch does nothing until the code that reads it runs again:

- Some are read every time they matter (traffic numbers, driver labels). A write counts at once.
- Some are read when a page, a race or a simulation starts.
- **The picture and sound switches are copied.** The render set-up (`game+0x342740`) and the sound set-up
  (`game+0xF66560`) copy their fields into other objects as the game starts. A write after that very likely changes
  nothing (unconfirmed).
- A few are read so early that even the wait above may be too late. A hook on the constructor (`game+0x283480`) that
  writes after the original would be in time (unconfirmed).

### Switches worth knowing

What each does is read from its name and from the code that reads it: **offline only**, except where the last column
says otherwise. "Read by" is the function that reads it.

| Switch | Offset | Type | Read by | For |
|---|---|---|---|---|
| `currtime` | `+0x2DAC` | float | `game+0x197AA70` | the clock: the second of the day, 0 to 86,400. -1 = not set |
| `timespeed` | `+0x2DB0` | float | `game+0x197AA70` | game seconds in a real second; the game's own is 48. **Proven in game** |
| `timestopped` | `+0x2DB4` | int | `game+0x197AA70` | 1 = the clock stands still |
| `weatheratmosphereintensity` | `+0x3BA0` | float | `game+0x2E4190` | the sky, 0 clear to 1 storm. -1 = not set |
| `weatherprecipitationintensity` | `+0x3BA4` | float | `game+0x2E4190` | the rain, 0 to 1. Tried in game, with one doubt (below) |
| `weatherenvironmentintensity` | `+0x3BA8` | float | `game+0x2E4190` | the wet ground, 0 to 1 |
| `pauseweather` | `+0x3B7D` | flag | `game+0x2E4190`, `game+0x8E9A70`, `game+0x92F750` | the weather holds |
| `forcetimeofdayoverride` | `+0x2EC0` | int | `game+0x2E4190` | only which light bank is used: 1 island, 2 Autoshow, 3 garage, 4 hub, 5 homespace |
| `nohud` | `+0x2FED` | flag | `game+0xD38DD0`, `game+0xD41C70`, `game+0xD81E80` | hides the HUD. **Proven in game, and one way**: it sets the page's opacity to 0 as the HUD starts, and setting the switch back to 0 doesn't bring it back. Use [8.5](08-hooks-ui-camera-input.md#85-hide-the-hud) for anything a player can undo |
| `nodriverlabels` | `+0x3B30` | flag | `game+0x487600` | no names over other drivers' cars |
| `zoomoutminimap` | `+0x31C8` | flag | `game+0x340AF0` | already 1 |
| `skiptutorials` | `+0x3948` | flag | `game+0xD096F0` | hides the menus' first-time messages, before anything is looked up or saved |
| `NoHandOfGodReset` | `+0x3207` | flag | `game+0x2A8B50` | the car isn't put back on the road ([7.5](07-hooks-races-cars.md#75-resets-the-hand-of-god)) |
| `disablephotomodecollisiondetection` | `+0x31FE` | flag | `game+0x397850`, `game+0xAA0020` | photo mode's camera limits ([8.3](08-hooks-ui-camera-input.md#83-photo-mode)) |
| `nobigshotwatermark` | `+0x25F0` | flag | `game+0x343780` | the photo watermark ([17.9](17-rendering.md#179-big-shot-very-large-pictures)) |
| `NumTrafficCars` | `+0x2570` | int | `game+0x720960` | traffic |
| `MinParkedCars` | `+0x257C` | int | `game+0x721100` | parked cars |
| `EnableCarSpawnModule` | `+0x3951` | flag | `game+0x70D160` | the free-roam car spawner |
| `OverrideCarLightState`, `CarHeadlightsOn`, `CarFogLightsOn`, `CarDRLOn` | `+0x29B4` to `+0x29B7` | flags | `game+0x9A5A60` | cars' lamps |
| `unlockframerate` | `+0x25F2` | flag | `game+0xF74AF0` (the game loop) | frame pacing |
| `framesperrender` | `+0x25F4` | int | `game+0xF74AF0` | frame pacing |
| `lockupdatetimeto60fps` | `+0x25F1` | flag | `game+0xF58770` | a fixed time step ([16.5](16-game-loop.md#165-game-time-and-real-time)) |
| `aaSampleCount`, `aaQuality` | `+0x2608`, `+0x260C` | int | `game+0x221170` | anti-aliasing |
| `defaultverticalresolution` | `+0x25F8` | int | `game+0x221170` | resolution |
| `innerdeadzoneleftstick`, `outerdeadzoneleftstick` | `+0x3108`, `+0x310C` | float | `game+0x2FBED0` | stick dead zones |
| `innerdeadzonerightstick`, `outerdeadzonerightstick` | `+0x3110`, `+0x3114` | float | `game+0x2FBED0` | |
| `innerdeadzonelefttrigger`, `outerdeadzonelefttrigger` | `+0x3118`, `+0x311C` | float | `game+0x2FBED0` | trigger dead zones |
| `innerdeadzonerighttrigger`, `outerdeadzonerighttrigger` | `+0x3120`, `+0x3124` | float | `game+0x2FBED0` | |
| `nocontrollerrumble`, `nocontrollerhaptics` | `+0x3128`, `+0x3129` | flag | `game+0x2F8EB0` | rumble |
| `disablesplashintro` | `+0x319B` | flag | `game+0x21D414`, `game+0x221220` | the intro at start; read very early |
| `disablebucketlistcar` | `+0x3B47` | flag | `game+0x414BA0`, `game+0x43E2A0` | bucket list cars |
| `preloadallmeshes` | `+0x2EC6` | flag | `game+0x2E2090` | loading |

Copied by the render set-up `game+0x342740`, all flags:

| Switch | Offset | Switch | Offset |
|---|---|---|---|
| `postproc` | `+0x312C` | `enablemotionblur` | `+0x3198` |
| `cubemap` | `+0x312D` | `enabledof` | `+0x3199` |
| `renderfur` | `+0x3134` | `enablelensflare` | `+0x319A` |
| `rendershadows` | `+0x3135` | `renderworld` | `+0x31BA` |
| `renderlightmap` | `+0x3137` | `rendersky` | `+0x31BB` |
| `DontDrawCars` | `+0x317F` | `loadentiretrack` | `+0x313C` |
| `DontRenderMirror` | `+0x3180` | `disabletrackunload` | `+0x313B` |
| `perfmode` | `+0x3145` | `disabletrackloadtimeout` | `+0x313A` |
| `fastdropshadows`, `fastcastshadows` | `+0x3146`, `+0x3147` | `fastcarrender`, `fasttrackrender` | `+0x3148`, `+0x3149` |
| `fastgrassrender`, `fastenvmaprender` | `+0x314A`, `+0x314B` | `fastcrowdrender`, `fastparticlerender` | `+0x314C`, `+0x314D` |
| `fastuirender` | `+0x314E` | `fastposteffects` | `+0x3151` |

Copied by the sound set-up `game+0xF66560`, all flags:

| Switch | Offset | Switch | Offset |
|---|---|---|---|
| `nouiaudio` | `+0x273D` | `noengineaudio` | `+0x2743` |
| `noreverb` | `+0x2742` | `noturboaudio` | `+0x2744` |
| `nocarwindaudio` | `+0x2746` | `nosuperchargeraudio` | `+0x2745` |
| `notireaudio` | `+0x2748` | `notransmissionaudio` | `+0x274A` |
| `noaiaudio` | `+0x2749` | `nocollisionaudio` | `+0x274B` |
| `noradio` | `+0x274E` | `noweatheraudio` | `+0x276E` |

### Time and weather through the switches

The hour switches are read by `game+0x197AA70`, and the weather ones in `ForzaSimulation` slot 5 (`game+0x2E4190`),
which runs as a simulation starts. So a write waits for the next such moment. In one game run with the three weather
switches set to 1 while paused, the rain rose from 0 to full in 30 seconds of ordinary driving, without a race or a
menu in between. It can't be ruled out that the shower was the game's own.

- With `currtime` taken, the game's own time setter leaves the clock alone until you undo it (`ToD+0x25`,
  [9.11](09-hooks-audio-weather-liveries.md#time-of-day-manager)).
- -1 gives the field back: the next simulation start takes nothing from it. Rain already falling goes on for a while:
  it was still full 28 seconds later.

For weather and time that change at once, call the game's own functions instead
([9.5](09-hooks-audio-weather-liveries.md#95-change-the-weather),
[9.6](09-hooks-audio-weather-liveries.md#96-change-the-time-of-day-and-the-clock-rate)).

### Switches that do nothing

The names promise a lot, but the code behind these isn't in the finished game. Writing them has no effect (offline
only: no code that reads them was found in four different searches):

- **Debug menus:** `forceEnableDebugMenus`, `debugmenudescriptions`, `usebackfordebugcontrolmod`, `DisableDebugUI`,
  `uiscenegraphdebug`.
- **Overlays:** `showframerate`, `showmemoverlay`.
- **Cameras:** `freecamtoggle`, `DebugCamEnable` and the other `DebugCam*`, `enablecameraeditingwhilepaused`,
  `EnableReplayCameraEditingButtons`. The developer free camera's code does exist and can be used another way
  ([8.2](08-hooks-ui-camera-input.md#the-developer-free-camera--ccamfreeupdate-game0x103cda0)).
- **Career:** `campaignid`, `unlockcareerevent`, `allowDebugFastTravelAnywhere`.

`rendercollisionmesh` is read, but it isn't a debug view: it only forces a call that is otherwise skipped
(`game+0x2E8E30`), and it is already 1.

## 24.4 Which switches to leave alone

Offline only: read from the code around each read.

**These touch the save.** Don't set them in anything a player runs; for a test, back up the saves first.

| Switch | Offset | What it does |
|---|---|---|
| `skipie` | `+0x3B45` | passes the checks that hold career events back during the game's opening, changes how the game starts, and marks tutorials as seen |
| `skipislandie` | `+0x3B46` | counts Storm Island's opening as done |
| `skipgameplaytutorials` | `+0x3949` | writes "seen" on tutorials |
| `forcegameplaytutorials` | `+0x394A` | plays seen tutorials again |
| `initialcameraangle` | `+0x31D4` | writes the camera choice into the profile as it loads |
| `forcetokenson`, `forcetokensoff` | `+0x3B7B`, `+0x3B7C` | show or hide the token shop, whose own option is saved |
| `track` | `+0x24E0` | starts in another world and skips the saved place ([24.5](#245-what-picks-where-a-session-starts)) |
| `EngageAIOnStart` | `+0x25C5` | lets a car the AI drives pass a check used by bucket lists and speed zones |
| `initcmdlinedlc` | `+0x31B8` | sets up add-ons from the command line |

**These touch online play:** `DisableDrivatarTraining` (`+0x2EAA`), `disableAFKKick` (`+0x3B79`, the kick for sitting
still in a network race), `RichPresenceEnabled` (`+0x320D`), `maxaicars` (`+0x2EA4`, the lobby's number of AI cars), and
the network switches in [12.5](12-online.md#sessions-invites-and-matchmaking). A mod that sets any of these, or of the
race switches below, should mark itself `offline_only` ([chapter 2](02-platform.md#online-play-and-offline_only)).

**These change a race that pays** credits and XP, and the save keeps what was paid: `AIDifficulty`, `NumAICars`,
`maxcars`, `NumQuickRaceAICars`, `ForceStockAI`, `startpos`, `GenerateStart`, `NoHumans`, `realplayerai`,
`keepcarsonrails`, `keepcarsevenlyspaced`, `improvedlinefollowing`, `aidisableabs`, `aidisablestm`, `aidisabletcs`,
`DisableDrivatarTendencies`, `EnableBlockingBehavior`, `aisololine`, `PredictiveControllerMaxSpeed_MPH`, `noghosts`,
`enablerewindforcmdlinelaunch`.

**These change how the game starts, loads files or draws at all.** They have nothing for a mod: `launch`, `trial`,
`kiosk`, `defaultProfile`, `findzips`, `zipprioritybias`, `checkzipcrc`, `UseRCDatabase`, `noaudioengine`,
`forcedebuggraphicsdevice`, `EnablePix`, `uselegacydurangodriver`, `backbuffercount`, `presentpercent`, `worldfence`,
`syncwait`, `testnowindow`. `mins` (`+0x2E8C`) and `gamesperreboot` (`+0x2E88`) end the session after a while.

## 24.5 What picks where a session starts

After the title screen the state `DetermineBootType` (`game+0x87C650`) decides, in this order (offline only):

| | It asks | The game goes to |
|---|---|---|
| 1 | the switch `e3bcd` (`+0x2DFC`) | a show-floor demo |
| 2 | the career is still in its opening, and `skipie` is off | the opening |
| 3 | the switch `ReplayMode` (`+0x25BE`) | a replay |
| 4 | online play is allowed, and a second test (`game+0x87D600`) agrees | online free roam |
| 5 | `game+0x87ABE0` says "meet", the switch `splitscreenlaunch` is off, and a saved value doesn't stand in the way | **a car meet**: the usual start |
| 6 | everything else | **free roam** |

- Step 5's function is the only reader of the switch `boottocarmeet` (`+0x2E94`), which starts at 1. At 0 it answers
  no, and the start falls through to free roam. A save that isn't far enough into the career starts in free roam by
  itself.
- **The same with a file:** in `stateflow\boot.xml`, the state `determine_boot_type_for_mainland` has
  `<exit id="car_meet" target=".car_meet" />`. With the target changed to `.free_roam`, every mainland start goes to
  free roam. The same change in the island's branch is proven in game; the mainland's is offline only.
- **Where the car stands.** A start through a meet ignores the saved position; a start in free roam puts the car at
  the save's `PlayerState` position (`game+0x8FDFF0`).
- **`track`** (`+0x24E0`, read at `game+0xD4AB2B`) names the row of `Tracks` to load, and skips looking up the saved
  place. Tried in game with a world a mod had added: the track loaded and drew at about 60 fps, but behind a loading
  screen that never went away. The start still ran a mainland car meet, and stopped in its `load_cutscenes` step. Very
  likely that step waits for the meet's crowd, whose cutscene needs zones only the mainland has (unconfirmed). So for
  a world of your own, start on the mainland and travel
  ([6.6](06-hooks-world.md#66-switch-worlds-travel-boot-world-and-maps)).

What a car meet of a custom world's own needs is in [7.8](07-hooks-races-cars.md#a-car-meet-of-your-own).

## 24.6 Other developer leftovers

So you don't spend an evening on them. Offline only.

| Leftover | What's left of it |
|---|---|
| `media\stateflowdebug.zip`, `media\entitymodeldebug.zip` | The developers' test scripts. Nothing in the exe names either zip, and the `Dev*` behaviors they use are gone: of 20, only `DevLogMessage` is left. Good to read as examples of stateflow; loading them does nothing useful |
| `thumbnail_editor.xml` in it | The scene half works (a car posed for its thumbnail, `game:\media\ThumbnailCamSettings.xml`), but the editor page's code is gone, and with it both ways out |
| `media\webserver\` | The pages of a debug web server. The server isn't in the exe |
| `media\DebugStatView.xml`, `media\DemoConfigs.xml` | Statistics for test builds; show-floor setups picked by the option `democonfig` |
| `DebugOptions.ini` | Network timeouts and log levels (`defaultTimeoutMs`, `errorMode`, `forceLogger`...), read at `game+0xEF16C0`. Not a debug menu. Where the file would have to be isn't known |
| "Reload shaders" | A command on the render thread (`RenderThreadBase` slot 36, `game+0xFA92A0`) that sets a byte at `+0x190`. Nothing in the exe reads that byte. A watch on it for 60 seconds in game saw no read either |

Scripts of your own do load: a state group from `stateflow\<name>.xml` in an override folder, started by an entity with
a `GameStateMachineComponent` whose `TargetFlow` names it, with `Autostart` if it should run as the entity loads.
Proven in game: [FH2-TrackLoader](https://github.com/Trinculo54/FH2-TrackLoader) travels this way. From code, the same
component's launch is `game+0x5641B0`, `bool (component, const char* flow)`, on the game's thread.

## 24.7 The database in memory

### How it works

At start the game opens `game:\Media\Stripped\gamedbRC.slt` and copies it into an SQLite database in memory. From then
on every query goes to that copy, and the file isn't looked at again. In game, `PRAGMA database_list` on the game's
connection gives `main` with the file name `memorydb:\1`, where `memorydb:\` is the game's own memory store. So:

- **A row changed in the copy counts as soon as the game runs its next query on that table.** Nothing else has to be
  reloaded. Proven in game: a 2000GT's final drive changed from 4.38 to 7 in
  `List_UpgradeDrivetrainTransmission` was in the car after changing to another car and back.
- What the game read earlier and kept isn't changed. That is why it matters [when each table is
  read](04-game-data.md#4513-when-the-game-reads-each-table).
- The game doesn't keep results between queries in normal play, so a query never gives an old answer (offline only).
- It lasts until the game closes. Put the same change in `add_sql` to keep it.

### The save is in there too

**The player's tables are in the same database**, under the prefix `Profile0_`: `Profile0_Career_Garage`,
`Profile0_Career_EventUnlock` and so on. At a save the game copies every table whose name starts with `Profile0_` into a
second database and writes that out. So one careless `UPDATE` can change a player's garage for good.

- Refuse any statement that names a table starting with `Profile`, in any case, anywhere in it.
- Compare whole words, not text with spaces round it. `DELETE from Profile0_X WHERE Id IN (SELECT Id FROM Data_Car)`
  slipped past a check that looked for `" FROM "` and took the table after it.
- The game file has no triggers and no views, so a write to one of its own tables can't reach a save table sideways.
- Credits earned while a payout or price was changed are real credits, and the save keeps them.

### Running a statement while the game runs

**Extra Options plugins** get the game's merged database, with the game's own SQLite functions, in
`FH2PluginDatabaseUpdate`: see [chapter 3](03-extra-options.md#the-context-and-the-exports).

**Platform mods** can't use `add_sql` for this: it changes the file for the next start. The way that is proven in game
is to hook the game's `sqlite3_prepare_v2` and run your statement just before the game's own:

```cpp
#include <atomic>
#include <mutex>
#include <string>

using Prepare  = int (*)(void* db, const char* sql, int bytes, void** stmt, const char** tail);
using Step     = int (*)(void* stmt);
using Finalize = int (*)(void* stmt);
static Prepare o_prepare;                    // from hook_function at game+0x3D710
static char*   g_game;
static std::mutex g_sql_lock;
static std::string g_sql;                    // one statement; checked for "Profile" before it gets here
static std::atomic<int> g_state{0};          // 0 idle, 1 waiting, 2 running, 3 done, 4 failed

static int run(void* db, const char* sql) {  // returns SQLite's last code: 100 = a row, 101 = done
    void* stmt = nullptr; const char* tail = nullptr;
    int rc = o_prepare(db, sql, -1, &stmt, &tail);
    if (rc != 0 || !stmt) return rc ? rc : 1;
    auto step = reinterpret_cast<Step>(g_game + 0x1EEE0);
    auto finalize = reinterpret_cast<Finalize>(g_game + 0x1AB40);
    rc = step(stmt);
    finalize(stmt);
    return rc;
}

static int d_prepare(void* db, const char* sql, int bytes, void** stmt, const char** tail) {
    int waiting = 1;
    if (g_state.compare_exchange_strong(waiting, 2)) {            // one thread takes it
        if (run(db, "SELECT Id FROM main.Data_Car LIMIT 1") == 100) {   // the game's own database
            std::string mine;
            { std::lock_guard<std::mutex> l(g_sql_lock); mine = g_sql; }
            g_state = run(db, mine.c_str()) == 101 ? 3 : 4;
        } else {
            g_state = 1;                                          // another connection: try the next one
        }
    }
    return o_prepare(db, sql, bytes, stmt, tail);
}
```

Before you allow a write, also check `PRAGMA database_list`: `main` must be in memory (an empty name, or one that starts
with `memorydb:\`). The sketch has not been compiled for this guide; the method is the proven part.

- **Byte-check** `game+0x3D710`, `game+0x1EEE0` and `game+0x1AB40` against the exe on disk first
  ([5.4](05-hooking.md#54-byte-checks)).
- **Why here is safe.** The game's one query function (`game+0x108F720`, slot 8 of `Database::CDatabase`) holds the
  database's lock from before the prepare until every row has been copied out. Your statement runs inside that lock,
  so it can't overlap another query. For the same reason, never wait for anything in there, and never call the game.
- **When it runs.** While driving the game queries often, so a statement runs within about a second. **Paused, or with
  the window in the background, the game runs no queries**: the statement waits. Let your tool ask again until it has
  run, rather than report success when it is queued.
- **Order holds.** A write followed by a car rebuild works even when both were asked for while paused, because building
  the car's setup starts with a query, and the write goes in before it. Proven in game.

Other entry points, for reading rows back: `sqlite3_column_count` `game+0x203B0`, `sqlite3_column_name` `game+0x20840`,
`sqlite3_column_text` `game+0x206E0`.

To send statements from a tool outside the game, give your mod a command
([chapter 2](02-platform.md#hotkeys-and-commands)). Two things to know about the command pipe: it is made anew after each
call, so a call in between gets "file not found" and should simply ask again; and it serves one call at a time, so a
command that waits holds up every other mod's.

## 24.8 Getting the car you drive to take a change

Changing to another car and back loads the car again, and that is enough for its rows and its loose files. To keep
driving, there are two other ways.

**Rebuild the physics.** Rows changed in the database can be put into the car on the road: build a new setup from the
database with the game's builder (`game+0xF670D0`, into `car+0x1200`), then apply it with `RuntimeReInit` (slot `0x238`
of the car's physics, `game+0x12DA500`). Proven in game for the final drive, the mass (10 kg to 10,000 kg), the springs
and the tires' sideways grip: the car keeps its speed, and no jolt was felt. How to do it, field by field, is in
[21.12](21-car-physics.md#rebuilding-from-the-database). What to know from here:

- The game's own live rebuild, `game+0x2A2B10`, **skips the player's car** (proven in game, twice), so call the two
  steps yourself.
- The class and PI the car carries don't follow
  ([why, and how to work them out](21-car-physics.md#pi-and-class-after-a-rebuild)).
- The game holds the live final drive between 2.2 and 6.1, whatever the row says.
- It rebuilds physics only. Models, textures and sounds stay as they are.
- Do it from the step of the world your car is in, and nowhere else. This is where careless code crashes:
  [24.10](#2410-thread-traps).

**Run the game's own reload script.** `stateflow.zip` has two scripts that store the car's place, show an empty scene,
unload the car, load it again and put it back: `car_reload.xml` and `debug_car_select_flow.xml`. The second also blocks
the pause menu and clears the rewind history. Nothing in the finished game starts either, but every step in them is used
by the garage and the Autoshow. They can be started like any script ([24.6](#246-other-developer-leftovers)). Neither
has been tried, so all of this is unconfirmed: whether unloading and loading the same car really lets go of its files,
and what it does in a race or at speed. Try it offline, in free roam, standing still, on a backed-up save. It can't show
an edited model: car zips are opened once.

## 24.9 How the game keeps files, and replacing one in place

### The resource object

Offline only. Every texture, material, model and shader the game has loaded is a resource object, found by its path in a
cache for its type. While it is there, **the file on disk isn't looked at again**; when its last user lets go, the cache
drops it, and the next request reads the file. That is why a car change picks up an edited texture, and why something
still on screen never does.

| Offset | What |
|---|---|
| `+0x30` | how many use it |
| `+0x34` | state: 0 empty, 3 loading, 4 loaded, 5 unloading, 6 failed |
| `+0x35` | wanted state (4 = loaded) |
| `+0x40`, `+0x44` | locks: never unloaded while either is above 0 |
| `+0x50` | its key |
| vtable `+0x98` | load `(this, file system)` |
| vtable `+0xA0` | unload |

| Type | Vtable | Load | Unload | Path at |
|---|---|---|---|---|
| texture, `TextureResource11` | `game+0x2E81C98` | `game+0x1104A60` | `game+0x1105FA0` | `+0xC8` |
| material, `MaterialResource` | `game+0x2E7E3B8` | `game+0x10DB3C0` | `game+0x10F53A0` | `+0x168` |
| model, `CommonModel::ModelResource` | `game+0x2EC53E0` | `game+0x13F2770` | `game+0x13F52C0` | `+0xB8` |
| collision template, `CollisionTemplateResource` | `game+0x2EB43C0` | `game+0x12D4D20` | `game+0x12EAF90` | |

The engine can unload and load an object again in place when its wanted state drops below 2, but nothing in the exe asks
it to. There is no stock "reload this file" to call.

### Ideas for a live editor

None of these has run in the game: **unconfirmed**.

- **A texture: put new pixels into the one that is there.** The D3D texture is at resource `+0x198` and its view at
  `+0x1A0`. Update each mip on the render thread, at the start of its frame (`game+0x12986F0` runs there once a frame).
  Everything that uses the texture shows it at once. The size, format and mip count must be the same, and the pixels
  untiled first. The game's own "load from bytes" (`game+0x10DC080`) isn't enough: it makes a new texture and a new
  view, and materials already built keep the old view.
- **A material: change its numbers, not the object.** Building a material again in place leaves the map's draw lists
  with pointers to freed memory, so don't do that to a world's material.
- **A sound bank: unload, wait, load.** `AudioManagerDeferred` slots 49 and 50 (`game+0xF6B5A0`, `game+0xF7B010`)
  queue a load and an unload by name (a game string, which they free); stateflow has the same two as `AudioBankLoad`
  and `AudioBankUnload`. Leave about a second between them: FMOD lets go of the old bank on its own thread. Keep the
  event ids: a bank made from another car's has other ids, and the game was told the names only once, at start, so it
  stays silent.

### Seeing which files the game asks for

To learn whether a file is read again, hook the game's own file imports with `hook_pointer`. The slot sees the path as
the game wrote it (`game:\...`), before Azimuth maps it. Offline only, from the import table:

| Import | Slot |
|---|---|
| `CreateFileW` | `game+0x1DD10C8` |
| `CreateFile2` | `game+0x1DD1148` |
| `CreateFileA` | `game+0x1DD11B0` |
| `ReadFile` | `game+0x1DD11A8` |
| `GetFileAttributesExW` | `game+0x1DD0FD8` |

## 24.10 Thread traps

Each of these has crashed or misled a mod that changed things live.

### The physics step runs for worlds you never see

`CPhysicsWorld::StepWorld` (`game+0x12EB450`, slot 22) looks like a once-a-frame hook for the world you drive in. It
isn't only that. To work out other cars' figures the game steps **private worlds on worker threads**
(`CAICarStatsImp::UpdateAllDataAndState`, `game+0x12EC800`), thousands of steps a second. A hook there sees them all, at
the same time. Proven in game.

Act only on the world that holds your car. A world keeps a list of pointers to its cars, and each is the car's physics
interface less `0x3A0`:

```cpp
// world = StepWorld's first argument; car = the player's ForzaCar (7.2).
static bool is_players_world(const char* world, const char* car) {
    const char* iface = *reinterpret_cast<char* const*>(car + 0x4C08);
    if (!iface) return false;
    auto at  = *reinterpret_cast<char* const* const*>(world + 0x200F8);
    auto end = *reinterpret_cast<char* const* const*>(world + 0x20100);
    for (; at && at < end; ++at)
        if (*at == iface - 0x3A0) return true;
    return false;
}
```

This also goes for anything you count there, such as "steps since the pause ended". With this test, 17 live car
rebuilds in one run had no fault; without it, 4 of 28 did.

### One request, two takers

Two worker threads saw the same waiting request and both ran it. A plain flag isn't enough: let one thread take it with
an atomic exchange, as `d_prepare` does above. The crash was a write to address `0x8` at `game+0x12DCDA3`: two builds of
one car shared its one scratch area, and the second got nothing.

### A car's setup builder has no lock

`game+0xF670D0` starts by emptying a scratch area that belongs to the car (`car+0x4C48`). The game calls it too, when it
loads a car (`game+0xF75610`) and when it starts a car's physics (`game+0xF67270`). Two builds of one car at once wreck
each other. Count the game's own builds with a hook on those, build only when none is running, and give the game about 30
steps after a pause before you start. Offline only; that this happened in game is unconfirmed.

### The drawing queue is closed between frames

The `...Deferred` proxies ([16.4](16-game-loop.md#the-games-own-cross-thread-proxies)) put commands on a queue that
has no list for a moment between two frames, and the code that adds a command (`game+0x107FD70`, which calls
`game+0x107FA00`) doesn't look. From the wrong thread that is a read of address `0x8` at **`game+0x107FC92`** (proven
in game). It isn't only calls you make yourself: the setup builder above ends by telling the car's drawing where the
car is, through the same queue.

- `queue+0x50` is the open list: null between frames. Checking it first isn't enough, because it can close while your
  code runs, and there is no lock.
- The cure is the thread: post only from a thread that normally posts. For a car that is very likely the one that steps
  its world (unconfirmed, but no fault was seen from there).

### Particle workers and floats

The particle manager updates its systems on four worker threads (`game+0x12A17A0` on each, and `game+0x129B250` for each
system): in one short run about 600,000 calls on each thread. A hook there must be very light, and the second argument is
a float in `xmm1`, so a detour declared without it loses the time step. The manager's frame start, `game+0x12986F0`, runs
once a frame on the render thread. Proven in game for the threads and counts.

### Paused means stopped

With the game paused or its window in the background there is no physics step and no database query, so work queued for
either waits. Say so in your tool's answer. The controller update and the module tick go on
([16.6](16-game-loop.md#166-pausing)).

## 24.11 Master address table

Status: P = proven in game, O = offline only.

| RVA | Full address | What | Status |
|---|---|---|---|
| `0x1AB40` | `0x14001AB40` | `sqlite3_finalize` | P |
| `0x1EEE0` | `0x14001EEE0` | `sqlite3_step` | P |
| `0x203B0` | `0x1400203B0` | `sqlite3_column_count` | P |
| `0x206E0` | `0x1400206E0` | `sqlite3_column_text` | P |
| `0x20840` | `0x140020840` | `sqlite3_column_name` | P |
| `0x3D710` | `0x14003D710` | `sqlite3_prepare_v2`; its one caller is `game+0x108FA20` | P |
| `0x283480` | `0x140283480` | the switches' constructor | O |
| `0x295940`, `0x2959A0` | `0x140295940`, `0x1402959A0` | get the switches (cached pointer at `game+0x34AF590`) | O |
| `0x2A2B10` | `0x1402A2B10` | the game's live car rebuild; skips the player's car | P |
| `0x2E4190` | `0x1402E4190` | `ForzaSimulation` slot 5: reads the weather switches | O |
| `0x342740` | `0x140342740` | render set-up: copies switches | O |
| `0x5641B0` | `0x1405641B0` | `GameStateMachineComponent`: start a flow by name | P |
| `0x87ABE0` | `0x14087ABE0` | start at a car meet? reads `boottocarmeet` | O |
| `0x87C650` | `0x14087C650` | `DetermineBootType`: where a session starts | O |
| `0xD4A7C0` | `0x140D4A7C0` | the state that loads the first world; reads `track` at `game+0xD4AB2B` | P |
| `0xF66560` | `0x140F66560` | sound set-up: copies switches | O |
| `0xF670D0` | `0x140F670D0` | builds a car's setup from the database | P |
| `0xF67270` | `0x140F67270` | `CCar::InitCarDynamics` | O |
| `0xF75610` | `0x140F75610` | `ForzaCar` slot 9: load a car | O |
| `0xFA92A0` | `0x140FA92A0` | "reload shaders": sets a byte nobody reads | O |
| `0x107FA00` | `0x14107FA00` | append to a deferred queue, without a lock | O |
| `0x107FC92` | `0x14107FC92` | inside it: the crash when the queue has no list | P |
| `0x107FD70` | `0x14107FD70` | `CDeferred::AddCommand_Base` | O |
| `0x108DB30` | `0x14108DB30` | `CDatabase::CopyTables` | O |
| `0x108F720` | `0x14108F720` | `CDatabase` slot 8: every query, under the lock at `CDatabase+0x18` | O |
| `0x12986F0` | `0x1412986F0` | particle manager: frame start, on the render thread | P |
| `0x129B250` | `0x14129B250` | particle system update, on four workers | P |
| `0x12DA500` | `0x1412DA500` | `RuntimeReInit` through the interface (slot `0x238`) | P |
| `0x12DCDA3` | `0x1412DCDA3` | the crash there when two threads build one car | P |
| `0x12EB450` | `0x1412EB450` | `CPhysicsWorld::StepWorld` | P |
| `0x12EC800` | `0x1412EC800` | `CAICarStatsImp::UpdateAllDataAndState`: private worlds | O |
| `0x197AA70` | `0x14197AA70` | reads the time switches | O |
| `0x2C5CAD8` | `0x142C5CAD8` | `CForzaCommandLineParameters` vtable | P |
| `0x2E7AF18` | `0x142E7AF18` | `CDatabase` vtable; `+0x10` is the `sqlite3*`, `+0x18` the lock | O |
| `0x34AF7D0` | `0x1434AF7D0` | the switches | P |
| `0x354F4F8` | `0x14354F4F8` | pointer; `+0x40` of what it points at is the database object | P |

## 24.12 Open questions

- Which of the picture and sound switches still count after the game has started.
- What the game checks before it skips its own live rebuild for the player's car.
- Whether `car_reload` works when started from a mod, and whether it reads the car's files again.
- Whether a zip can be mounted after the start, which is what live model edits would need.
