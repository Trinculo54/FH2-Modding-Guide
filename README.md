# The FH2 Modding Guide

A developer's guide to modding **Forza Horizon 2 on PC**: the Xbox One build of the game, run through the Azimuth
loader. It collects what the FH2 modding community has learned so far: how the game runs, how mods load, how to
change its data safely, where to hook its code and what each hook does, the structures behind it, online play, and
the crashes and conflicts already met and fixed.

It's written for programmers who know C or C++ and a little reverse engineering, whichever way they load their mod:

- **FH2 Mod Platform** mods (`fh2-mods\*.dll`), with an in-game MODS page, chained hooks and crash reports;
- **Extra Options** plugins and mod packages;
- **data-only** mods: replaced files, database rows, string tables and car packs.

Platform examples are given as pointers wherever the platform has an API for the job, and the chapters say what an
Extra Options plugin has to do instead.

## Chapters

| | Chapter | Read it when |
|---|---|---|
| 1 | [Getting started](01-getting-started.md) | always first: the game build, Azimuth, folders, the three routes, tools, testing |
| 2 | [The FH2 Mod Platform](02-platform.md) | you're writing a platform mod |
| 3 | [Extra Options](03-extra-options.md) | you're writing an EO plugin or package, or your mod must live alongside EO |
| 4 | [Game files and data](04-game-data.md) | you want to change cars, events, text, UI pages, audio or the database |
| 5 | [Hooking the game safely](05-hooking.md) | before your first hook |
| 6 | [Hook reference: the world](06-hooks-world.md) | tracks, streaming, switching worlds, collision, breakable objects |
| 7 | [Hook reference: races, AI and cars](07-hooks-races-cars.md) | AI and drivatars, events, the player's car, physics, pedestrians |
| 8 | [Hook reference: camera, UI and input](08-hooks-ui-camera-input.md) | cameras, the HUD, pages and menus, the controller |
| 9 | [Hook reference: audio, weather and liveries](09-hooks-audio-weather-liveries.md) | the radio, sounds, weather and time, liveries, game events |
| 10 | [File formats](10-file-formats.md) | you're reading or writing the game's own files |
| 11 | [Game structures](11-structures.md) | you need an object's layout: game manager, cars, cameras, input, the STL |
| 12 | [Online play and FH2MP](12-online.md) | your mod might run online, or you work on multiplayer |
| 13 | [Troubleshooting, fixes and lessons](13-troubleshooting.md) | something broke, or before you release |
| 14 | [Cars in depth](14-cars.md) | you're adding or converting a car: the rules, files, materials, lights, animation, driver and sound |
| 15 | [Debugging and finding your own hooks](15-debugging.md) | you need a hook this guide doesn't list, or one misbehaves |
| 16 | [The game loop, threads and timing](16-game-loop.md) | you need to know what runs where and when: before calling game code from a hook |
| 17 | [Hook reference: rendering, lights and post-processing](17-rendering.md) | the picture itself: post-processing and shaders, the whole chain from scene to screen, how a car is lit and its reflections, lights and their shadows, colour grading, motion blur, photo mode's shutter, very large pictures, reading a picture back |
| 18 | [Particle effects](18-particles.md) | you want to change, add or place smoke, dust, rain, sparks and the like, or the spray and marks behind wheels |
| 19 | [Cinematics](19-cinematics.md) | cutscenes: the XML, cameras, curves and spaces, recorded cars, replacing a stock scene without a mod, playing one from a mod |
| 20 | [Making UI pages: XAML in depth](20-ui-pages.md) | you're writing or changing a page: what the XAML reader accepts, which mistakes crash, layout, text, drawing presets, pad focus, what each page can be bound to |
| 21 | [Car physics, parts and PI](21-car-physics.md) | you change how a car drives: physics columns and units, parts, PI and ratings, engine and tires, live numbers, rebuilding a car while it drives |
| 22 | [Editing the map and building your own](22-world-editing.md) | hiding, moving, swapping and copying the map's objects, new textures, collision, night lights, streaming rules, and what a map of your own needs |
| 23 | [Sound banks and the audio files](23-sound-banks.md) | you want to replace or add a sound, change an event, add a spoken line, or give a car an engine sound of its own |
| 24 | [Developer switches, live changes and reloading](24-live-changes.md) | you want changes to show without a restart: the game's command-line switches, the database in memory, rebuilding a car live, and the thread traps |

New to FH2 modding? Read 1, then 2 or 3, then 5 and 16. Use 6 to 11, 14 and 17 as a reference, 18 to 24 when
you work on that part of the game, 15 to find what isn't listed, and 13 when things go wrong.

## Game symbols

The [`symbols`](symbols/) folder builds a PDB for the game exe, with about 427,000 names and every function's size,
so debuggers, crash dumps and disassemblers show `CollisionWorld::GetPolys+0x70` instead of a bare address. Add the
names you work out to its `names.txt`. [Chapter 15](15-debugging.md#symbols-for-the-game-tried-on-a-platform-dump)
shows how to load it.

## The one game build

Every address in this guide is for `forza_durango_release_final.exe` of **24 Nov 2015** (PE TimeDateStamp
`0x565501ED`, SizeOfImage `0x3A18000`), preferred image base `0x140000000`. Addresses are written as an RVA,
`game+0x12CC730`, and the first time in each table as the absolute address too, `0x1412CC730`. Byte-check every
site before you use it: see [chapter 5](05-hooking.md#54-byte-checks).

## How sure is each fact?

Entries are marked:

| Mark | Meaning |
|---|---|
| **proven in game** | a released or tested mod uses it, and it was seen working |
| **offline only** | worked out from the exe, files or a test harness, not yet seen in game |
| **unconfirmed** | the best reading so far; check it before you rely on it |

Where sources disagreed, the chapters say so and give the value proven in game.

## Glossary

| Term | Meaning |
|---|---|
| Azimuth | the loader that maps the Xbox One exe into `azimuth.exe` and translates its Xbox calls |
| `game:\` | the game's view of the `Mount` folder |
| `T:\` | the game's temporary drive, `data\titles\1A96545B\tmp` in the Azimuth folder |
| media | `Mount\media`, the game's data; `mediaoverride` and `mediapc` override it |
| Anthem | the mainland map (track id 542) |
| Test03 | Storm Island (track id 549), shipped as a DLC package |
| RVA | an address relative to the image base: `game+0x...` |
| EO | Extra Options (`winmm.dll`), by Arthur (RokkuDayo) |
| the platform | the FH2 Mod Platform (`DWrite.dll` / `d3dcompiler_47.dll`) |
| detour / original | your hook function, and the pointer that leads on to the next hook or the game |
| byte check | comparing a site's bytes with what you expect before touching it |
| drivatar | an AI driver modelled on a player |
| FH2MP | the community multiplayer project for FH2 on PC |

## Projects referred to

- FH2 Mod Platform: https://github.com/Trinculo54/fh2-mod-platform
- Extra Options: https://github.com/RokkuDayo/ForzaHorizon2_ExtraOptions
- FH2MP: https://github.com/Charelene/FH2MP
- Open-source mods used as examples: [WreckingBall](https://github.com/Trinculo54/WreckingBall),
  [Achievements](https://github.com/Trinculo54/fh2-achievements),
  [FH2 Universal Radio](https://github.com/Trinculo54/FH2-Universal-Radio),
  [Radio Manager](https://github.com/Trinculo54/RadioManager),
  [Director Mode](https://github.com/Trinculo54/DirectorMode),
  [Do A Barrel Roll](https://github.com/Trinculo54/DoABarrelRoll), [CCBR](https://github.com/Trinculo54/CCBR),
  [QuickChat](https://github.com/Trinculo54/QuickChat).
- Open-source tools: [FH2 Car Converter](https://github.com/Trinculo54/FH2-Car-Converter) (cars from other Forza games as
  car packs) and [FH2-Oracle](https://github.com/Trinculo54/FH2-Oracle) (PI and ratings worked out offline, with the
  game's own code).

Reading their source next to this guide is the quickest way to see each technique in working code.

## Ground rules for every mod

- Never edit saves, and never tell players to delete `mediaoverride\Stripped\gamedbRC.slt`.
- Change the database with UPDATE and INSERT statements only, so other mods' changes survive.
- Hook only after Extra Options has finished patching; byte-check everything; turn a feature off rather than crash.
- Make every feature switchable, and log what you change in plain sentences.
- Mark mods that would be cheats online as offline-only.

## Licence

Copyright (c) 2026 Trinculo54.

- **The text** (the chapters and the READMEs) is under
  [Creative Commons Attribution 4.0](LICENSE). Copy it, translate it and build on it, as long as you credit
  "The FH2 Modding Guide" by Trinculo54 and link back to this repository.
- **The code** is under the [MIT licence](LICENSE-CODE): the code samples in the chapters, and everything in
  [`symbols`](symbols/) (the scripts and the name lists). You can paste the samples into a mod under any licence.

These licences cover only what was written for this guide. They don't cover Forza Horizon 2, which is Microsoft's,
or the names in the PDB that come from the game's own exe (its RTTI, exports and strings). The projects referred to
above keep their own licences.
