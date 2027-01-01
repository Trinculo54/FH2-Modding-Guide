# 18. Particle effects

Smoke, dust, rain, sparks, confetti, birds, balloons, lasers and camp fires are all particle effects, and nearly
all of them live in one file: a bank of 273 effects that you can change, add to and place around the world with
data alone. This chapter covers the bank's format, how to edit it without breaking the game, what each setting
does, where effects are placed, what starts them, the spray and the marks behind wheels, and the weather and
time-of-day banks, which are the same kind of file. To replace files at all, read
[4.4](04-game-data.md#44-override-folders-and-zipmanifestxml) first.

Addresses are for the one game build ([README](README.md#the-one-game-build)). Status words are the guide's:
**proven in game**, **offline only** (read in the exe or true of every stock file), **unconfirmed**. Distances are
in meters unless it says otherwise (1 m is about 3.3 ft).

## Contents

- [18.1 What do you want to do?](#181-what-do-you-want-to-do)
- [18.2 The files](#182-the-files)
- [18.3 The bank format (`.fxb`)](#183-the-bank-format-fxb)
- [18.4 Editing a bank safely](#184-editing-a-bank-safely)
- [18.5 Settings: emitting particles](#185-settings-emitting-particles)
- [18.6 Settings: how a particle looks](#186-settings-how-a-particle-looks)
- [18.7 Forces](#187-forces)
- [18.8 Trails](#188-trails)
- [18.9 Triggers, loops and restarts](#189-triggers-loops-and-restarts)
- [18.10 Where effects are placed](#1810-where-effects-are-placed)
- [18.11 What starts the other effects](#1811-what-starts-the-other-effects)
- [18.12 Tire smoke, spray and marks, per surface](#1812-tire-smoke-spray-and-marks-per-surface)
- [18.13 The weather and time-of-day banks](#1813-the-weather-and-time-of-day-banks)
- [18.14 Getting an effect into the game](#1814-getting-an-effect-into-the-game)
- [18.15 When something goes wrong](#1815-when-something-goes-wrong)
- [18.16 From code: threads and live changes](#1816-from-code-threads-and-live-changes)
- [18.17 Master address table](#1817-master-address-table)
- [18.18 Open questions](#1818-open-questions)

## 18.1 What do you want to do?

| You want to | Do this |
|---|---|
| Recolor, thicken, enlarge or lengthen an effect | change its color, size or lifespan curves in place ([18.4](#184-editing-a-bank-safely), [18.6](#186-settings-how-a-particle-looks)) |
| Make an effect run at other hours | change its `TODTrigger` interval ([18.9](#189-triggers-loops-and-restarts)) |
| Put an effect somewhere new | add a placement ([18.10](#1810-where-effects-are-placed)) |
| Make an effect of your own | copy a stock one under a new name ([18.4](#184-editing-a-bank-safely)), then place it or let a surface name it |
| Use your own picture | a material and texture under new names ([18.6](#186-settings-how-a-particle-looks), [18.14](#1814-getting-an-effect-into-the-game)) |
| Give a surface its own spray | an effect called `Surface_<kind>` and a switch in `surfaceTypes.xml` ([18.12](#1812-tire-smoke-spray-and-marks-per-surface)) |
| Change the marks wheels leave | four fields of a surface's `SkidData` ([18.12](#1812-tire-smoke-spray-and-marks-per-surface)) |
| Change what breaks into what | `BreakEffects.xml` and the `SMASHABLE_` effects ([18.11](#1811-what-starts-the-other-effects)) |
| Change how the rain looks at each strength | the weather bank ([18.13](#1813-the-weather-and-time-of-day-banks)) |

## 18.2 The files

| File under `media\` | What |
|---|---|
| `fxparticles\xboxone\ParticlesLibrary.fxb` | the library: 273 effects, 807,740 bytes. Read once, at game start |
| `Particles.zip`, `Materials\` | 218 `.materialbin` files the effects are drawn with (format: [10.9](10-file-formats.md#109-materials-materialbin-mati-mtpr)) |
| `Particles.zip`, `Textures\` and `Shaders\` | 367 `.swatchbin` pictures, 103 shaders |
| `tracks\<track>\ribbon_00\ParticleInstances.particlebin` | where effects are placed on a map |
| `physics\surfaceTypes.xml` | which spray and which marks each surface gives a wheel |
| `physics\BreakEffects.xml` | the effects of things that break |
| `weather\xboxone\WeatherManager.fxb`, `WeatherManager_island.fxb` | how rain, wetness and wind follow the weather. 3.7 KB each, one effect each |
| `timeofday\xboxone\` `TimeOfDay`, `TimeOfDay_island`, `AutoShow`, `Garage`, `Homespace`, `Hub` (`.fxb`) | the light through the day. 16 to 83 KB, one effect each |

`Particles.zip` also holds 81 older effects as XML (`Systems\`) and 19 lists of them (`Compositions\`). Their loader,
`game+0x1288910`, returns at once unless a development switch (`EnableMediaParticles`) is on, so **changing the XML
effects most likely does nothing** (the switch is offline only; that they never draw is unconfirmed).

## 18.3 The bank format (`.fxb`)

A bank comes from the FxStudio effects tool, whose runtime is linked into the exe. Everything in this section is
**offline only** and holds for every byte of the nine stock banks. All numbers are little-endian, and every offset
counts from the start of the file. The game uses the file where it lies in memory, with no fix-ups.

The way down is: bank, effect, component, setting. An **effect** has a length in seconds and a list of
**components**, each with a start time, an end time and a track number. A component is a particle system, a force
or a trigger. The same **type definitions** serve every component of a kind, and a component only stores the
settings that differ from the type's defaults.

### Header (24 x u32)

| Offset | What |
|---|---|
| 0x00 | `FxBk` |
| 0x04 | version, 21000 |
| 0x08 | `XOne` |
| 0x0C | file size |
| 0x10 | the bank's name (a text offset) |
| 0x14 | texts start (always 0x60, and the byte there is 0, the empty text) |
| 0x18 | vectors, 3 floats each |
| 0x1C | an unused pool, 16 zero bytes |
| 0x20 / 0x24 | float ranges (2 floats each) / whole-number ranges (2 ints each) |
| 0x28 | an unused pool, empty |
| 0x2C / 0x30 | color curves / float curves |
| 0x34 | multi-curve table: lists of 2 or 3 curve offsets |
| 0x38, 0x3C | type definitions, and how many |
| 0x40 | the end of the region names may lie in (the same as 0x38 in stock files) |
| 0x44 | number of globals |
| 0x48, 0x4C | globals start and end |
| 0x50 | effects by name: (name, effect offset), **sorted ignoring case** |
| 0x54 | effects by id: (id, effect offset) |
| 0x58 | effect count |
| 0x5C | first effect |

The name table is searched with a binary search that ignores case (`game+0x195B910`), so a table out of order loses
effects.

### Type definitions and globals

A type is `u32 name, u32 n`, then n settings of 16 bytes: `u32 name, u32 type, u32 flags, u32 default value`. The
library has 13 types: ParticleSystem (109 settings), GravityForce, TurbulenceForce, RadialForce, VortexForce,
DragForce, SpinForce, WindForce, WindGustsForce, TireModifiers, RainModifier, DistanceTrigger and TODTrigger. The
weather banks have one (WeatherManager, 46 settings), the time-of-day banks two (TimeOfDay and WeatherOverride,
about 230 and 190).

A global is 12 bytes, `u32 name, u32 type, u32 default`: a value the game feeds in while the effect runs. Only the
library has them: `Tire Radius`, `Tire Width`, `Owner Velocity` (a vector), `Left Tire`, `Normalized Speed` and
`TintColor`.

### Setting types

| Type | Kind | The stored word is |
|---|---|---|
| 0 | whole number, or on/off | the number itself |
| 1 | whole-number range | offset of 2 ints |
| 3 | color curve | offset of a color curve |
| 4 | float | the float's bits |
| 5 | float range | offset of 2 floats |
| 7 | float curve | flags 0 or 128: offset of one curve. Flags 1: offset of a multi-curve entry with 2. Flags 2: with 3 (x, y, z) |
| 8 | text | a text offset |
| 10 | vector | offset of 3 floats |

### Curves

- **Color curve:** `u32 n`, then n x (`float` time, `u32` color as 0xAARRGGBB). Straight lines between keys.
- **Float curve, kind 0:** `u32 0, u32 n`, then n x (time, value). Straight lines between keys.
- **Float curve, kind 1:** `u32 1, u32 n`, then n x (end time, a, b, c, d). In each stretch the value is
  `((a*u + b)*u + c)*u + d`, with u the time since the previous stretch's end.
- Times run from 0 to 1. Before the first key and after the last, a kind 0 or color curve holds its end value.
- **The game turns every curve into 64 samples** when it makes the effect, and reads those. Detail finer than 1/63
  of the curve is lost.
- **Colors are written in sRGB.** The game converts red, green and blue to linear; alpha is used as it is.

### Effects

A 44-byte header, then its list of globals, its markers, its components, then the next effect.

| Offset | What |
|---|---|
| +0x00 / +0x04 | name / id (the key in the id table) |
| +0x08 | length in seconds (float) |
| +0x0C | phases: 0xFFFFFFFF in every stock effect |
| +0x10, +0x14 | count and offset of a list of global offsets, one for each use |
| +0x18 | **memory size in bytes for the globals it uses.** Too small and the game hangs: [18.4](#the-memory-size-at-0x18-or-why-the-game-hangs) |
| +0x1C, +0x20 | count and offset of the markers, 12 bytes each: name, length in seconds, how many times (0xFFFFFFFF = forever) |
| +0x24, +0x28 | component count, first component |

### Components

| Offset | What |
|---|---|
| +0x00 | its type definition (offset) |
| +0x04, +0x08 | start and end time in seconds (floats) |
| +0x0C | track number. A force pushes only the particle systems on its own track |
| +0x10, +0x14 | count and offset of the values: pairs of (setting definition offset, value) |
| +0x18, +0x1C | count and offset of the bindings: pairs of (setting definition offset, global offset) |
| +0x20, +0x24 | count and offset of 12-byte triples; none in any stock file |

The values follow the 40-byte header, then the bindings. The next component isn't pointed at: the game steps to it by
size, `4 * (10 + 2 * (values + bindings) + 3 * triples)` bytes. So these arrays must stay inline and packed, and the
counts must be right.

### How a value is looked up

`game+0x195CC40` takes a setting's definition and:

1. walks the component's **values** and takes the first pair that names the definition. Order doesn't matter;
2. otherwise walks the **bindings** the same way and takes the global's value;
3. otherwise takes the definition's **default**.

So giving a component its own value for a setting it left at the default means adding one pair, and a pair that
repeats the default is harmless. That addition is **proven in game**.

### Reading a bank: a short script

Lists every effect with its components and checks the sizes that matter. It reads only.

```python
import struct, sys

b = open(sys.argv[1], "rb").read()
h = struct.unpack_from("<24I", b, 0)

def u(o, n):
    return struct.unpack_from("<%dI" % n, b, o)

def text(o):
    return b[o:b.index(0, o)].decode("latin-1")

assert b[:4] == b"FxBk" and h[1] == 21000 and b[8:12] == b"XOne"
assert h[3] == len(b), "the size word isn't the file's length"
assert h[21] == h[20] + 8 * h[22] and h[23] == h[21] + 8 * h[22], "tables not side by side"

names = [text(u(h[20] + 8 * i, 1)[0]) for i in range(h[22])]
assert names == sorted(names, key=str.lower), "name table out of order"

ROOM = {10: 12, 8: 8, 14: 16}                    # bytes per global, by its type; the others need none
for i in range(h[22]):
    e = u(u(h[20] + 8 * i, 2)[1], 11)
    need = sum(ROOM.get(u(g + 4, 1)[0], 0) for g in u(e[5], e[4]))
    if e[6] < need:
        print("WILL HANG:", names[i], "has", e[6], "bytes, needs", need)
    print(names[i], "%.2f s" % struct.unpack("<f", struct.pack("<I", e[2])))
    c = e[10]
    for _ in range(e[9]):
        kind, start, end, track, nv, ov, nb, ob, nt, ot = struct.unpack_from("<I2f7I", b, c)
        print("   track %d  %.2f-%.2f  %s" % (track, start, end, text(u(kind, 1)[0])))
        for k in range(nv):
            definition, value = u(c + 40 + 8 * k, 2)
            print("       ", text(u(definition, 1)[0]), hex(value))
        c += 4 * (10 + 2 * (nv + nb) + 3 * nt)
```

## 18.4 Editing a bank safely

From the easiest to the hardest. Keep the stock file, and compare every other effect with it after an edit: a change
should touch what you meant and nothing else.

| Edit | How | Status |
|---|---|---|
| Change a number, color or key in place | overwrite it. But a curve or vector in a pool can be **shared** by several settings and effects, and then all of them change | proven in game |
| Give one setting its own curve, range, vector or text value | append it after the last effect, aligned to 4 bytes, point the value's word at it, and set the size word (0x0C) to the new length. It may have any number of keys | proven in game (curves, colors with another key count, texts, vectors, float ranges) |
| Give a setting left at its default a value | insert one 8-byte pair in the component, raise its count, and move every later offset by 8 | proven in game |
| Add a component to an effect | the same, and work out the memory size at +0x18 again | proven in game |
| Add an effect under a new name | grow both effect tables, insert the name, move everything behind it | proven in game |

Rules the game holds you to (offline only):

- **The load check** (`game+0x1960C40`): `FxBk`, 21000 and `XOne`; the size word no more than the file; the id
  table straight after the name table; the first effect straight after the id table. Nothing checks where the
  effects or the pools end, which is why appending works.
- **Names must lie between 0x60 and the offset in header word 0x40.** That covers the names of effects, types,
  settings, globals and markers; outside it the game logs an error and uses an empty name. Text *values*, such as a
  material, have no such test and may be appended.
- **The cheapest place for a new name** is right after the multi-curve table, in front of the type definitions: raise
  header words 0x38 and 0x40 past it, pad to 4 bytes, and move everything behind it. No pool moves.
- **When offsets move,** the fields to fix are: header words 0x38, 0x40, 0x48, 0x4C, 0x50, 0x54 and 0x5C; both effect
  tables; each effect's three list offsets; each component's type, value and binding offsets, and the definition and
  global offsets in the pairs and lists. Placements find effects by name, so they aren't affected.
- **Keep the name table sorted** ignoring case, and don't touch the type definitions.

### The memory size at +0x18, or why the game hangs

The game sets aside `+0x18` bytes for each effect and copies the bigger globals it uses there: **12 bytes for each
use of a vector**, 8 for a text, 16 for type 14, nothing for whole numbers and floats. Nothing tests the size. In
the stock library the only vector is `Owner Velocity`, which each particle system of a tire spray, a breaking
object or car debris uses once (93 effects).

Add such a system to an effect and leave the number alone, and the game writes past the end. **Proven in game:** a
tire spray with four systems added said 72 bytes and needed 120, and the game stayed on its first loading picture,
every time, with no crash file and no log line. Nothing had shown the effect: the game makes every effect at
start-up. With only that number put right, the same file ran.

So after any edit that changes which globals an effect uses, set `+0x18` to the sum over its list of globals. The
script in 18.3 prints the effects that are short.

### Good first edits

`SMOKE_Chimney_Smoke` has 716 placements on the mainland, so a change is easy to find. All of these were seen in
game:

- its color's alpha times four, and the color red: thick red smoke;
- `Lifespan` from 2-4 to 8-12 seconds: a plume many times taller;
- its first `TODTrigger` from 21-24 to 0-24: smoke all day;
- its material changed to `FIRE_Pyro_Burst.material`, with a yellow to red color curve: bursts of fire.

## 18.5 Settings: emitting particles

A `ParticleSystem` has 109 settings. The game binds them by their full name; 83 are bound, and the rest do nothing
([below](#settings-that-do-nothing)). This section is **offline only** unless marked, read in the spawn code
(`game+0x12852A0`) and the per-frame update (`game+0x129C6F0`).

**What a curve runs over:**

- **Emitter settings** (this section) run over the component's own span: 0 at its start time, 1 at its end time.
- **Appearance settings** ([18.6](#186-settings-how-a-particle-looks)) run over each particle's life: 0 at birth, 1
  at death.

**Two-curve settings are a range.** At each spawn the game reads both curves and picks a random value between them,
as long as the first is the smaller one; if it isn't, it uses the first. So write them low, then high. The cone
angle below is the other way round.

| Setting (`Emitter.Behavior.` unless given) | Default | What it does |
|---|---|---|
| `Emit Rate` | 20 | particles a second, times scales of the game's own |
| `Emit Stutter` | 0 | percent: the chance that a spawn is skipped |
| `Maximum Particle Count` | 100 | no more are spawned while this many live |
| `Initial Particle Count` | 0, 0 | a burst at the start: a random whole number between the two. Still held by the maximum |
| `Lifespan` | 2, 2 | seconds a particle lives (range). Seconds are proven in game |
| `Initial Velocity` | 2, 0 | starting speed, meters a second (the unit is unconfirmed) |
| `Emit Velocity Axis` | (0, 1, 0) | the direction particles set off in: up by default |
| `Emit Velocity Axis Rotation` | 0, 0, 0 | degrees about x, y and z: turns that axis |
| `Emit Velocity Angles` | 180, 0 | degrees: the cone's **outer, then inner** angle. 4 and 0 is a narrow filled cone, 30 and 20 a hollow ring |
| `Offset` (no prefix) | (0, 0, 0) | moves the emitter in the effect's own space |
| `Warm Up Time` (no prefix) | 0 | seconds run ahead before the first picture, in steps of 1/15 s, so smoke is already up when you arrive. All the steps run in one frame, so long warm-ups can hitch |
| `Maximum distance` (no prefix) | 500 | beyond it the effect isn't run or drawn (meters; unconfirmed) |

The game also sizes each system's storage from its highest lifespan x its highest emit rate x 0.25.

### Shapes

`Emitter.Type` picks where particles start. The shape is in the effect's own space; the offset and the placement come
after.

| `Emitter.Type` | Shape | `Emit On Surface` off | `Emit On Surface` on |
|---|---|---|---|
| 0 | Box | anywhere in a box around the origin; `Box Dimensions` is its full size | on a random face. Each face is equally likely, whatever its size |
| 1 | Sphere, `Radius` | inside, denser near the center | on the sphere |
| 2 | Cylinder about the y axis, `Radius`, `Height`, `Start Arc`, `Arc Length` (degrees) | inside, denser near the axis | on the curved side, never the caps |
| 3 | Point (the default) | at the origin | no difference |
| 4 | Line, `Fixed Line.Axis`, `Length`, `Emit Position Count` | with a count of 0 anywhere along it, otherwise on that many even steps | no difference |

- **The shape doesn't set the direction.** A sphere's particles don't fly outward. For that, use a point with
  `Emit Velocity Angles` 180 and 0.
- On a wheel, the cylinder's radius and height are multiplied by the tire's own, which is how smoke fits every tire.

### Settings that do nothing

These 25 names don't occur in the exe at all, so nothing can read them:

- `Render Options - Axis Aligned`: `Use Random Orientation`, `Orientation`, `Use Random Yaw`
- `Render Options - Flipbook`: `Frame Rate`, `Image Controller`, `Use Image Controller`
- `Render Options - Attached Fx.Align To Velocity`, `Render Options - Mesh.Apply Lighting`
- `Particle.Appearance`: `Mesh`, `Fx`, `Velocity Offset`, `UV Offset`
- `Particle Death`: `Spawn Chance`, `Spawn Fx`
- `Emitter.Fixed Circle`: `Up Axis`, `Radius`, `Emit Position Count`
- `Emitter.Cylinder`: `Tire Radius`, `Tire Height`, `Left Tire`
- `Emitter.Behavior`: `Render Order`, `Owner Velocity`
- `Keyframed Offset`, `Coordinate Space`, `Render Channel`

## 18.6 Settings: how a particle looks

**Offline only** unless marked. All of these are `Particle.Appearance.` settings unless given otherwise.

| Setting | Default | What it does |
|---|---|---|
| `Color` | white | the tint (RGB) and the opacity (alpha) over the particle's life. Proven in game |
| `Use Random Color` | off | on: the RGB stays as picked at birth, and only the alpha follows the curve |
| `Uniform Scale` | 1, 0 | size over life. Each particle keeps its own place between the two curves for its whole life |
| `Axis Scale` | 1, 1, 1 | width and height times this; the third curve isn't used |
| `Local Origin` | 0, 0 | its two curves are x and y: the point of the picture that sits on the particle, and that it grows and turns about. y = -0.5 puts it on an edge (balloons on a string), y = +0.5 on the other (lasers) |
| `Random Initial Rotation`, `Start Arc`, `Arc Length` | off, 0, 360 | a random starting angle in that arc, in **degrees** |
| `Rotation Speed` | 0, 0 | a steady turn, picked at birth, in **radians a second** |
| `Rotation` | 0 | added to the angle over the life. The code uses it as radians, yet stock values (0 to 165) look like degrees: unconfirmed until tried |
| `Render Style` | 0 | 1 = a flat piece turning in 3D (leaves, confetti), which starts at random angles and uses `WorldRotation Speed` (radians a second about x, y, z). `Rotation` is then ignored |
| `Blend Mode` | 0 | 0 = ordinary transparency, 1 = additive (fire, sparks, glows). Use no other value |
| `Material` | empty | the material by name (below) |
| `AreaCull` | 0, 0 | fades a particle out as it fills more of the screen: starts at the first share, gone at the second. Both at 0 can mean 5% to 15% (unconfirmed) |

Every particle also fades out between 1.5 and 0.7 m from the camera.

**Which way the picture stands.** The first that applies wins:

| Setting | The picture |
|---|---|
| `Render Options - Axis Aligned.WorldScreenAligned` | stands along a line in the effect's space and turns about it toward the screen: beams, shafts, star glows. `Camera Angle Fade` fades it by the viewing angle |
| `Render Style` 1 | is a flat plane turned by its own three angles |
| `Render Options - Axis Aligned.Align To Velocity` | has its height along the particle's direction of travel: sparks, rain streaks |
| none of these | faces the camera |

### Flipbooks

A flipbook is one texture with a grid of frames. Its settings are under `Render Options - Flipbook.`:

- `Horizontal Image Count` x `Vertical Image Count` is the number of frames. They belong to the texture: **change the
  material and you must change these too**, or you see pieces of several frames.
- `Initial Frame`, and `Use Random Start Frame`.
- **`Frame Rate Ramp` is the speed, in frames a second,** as a curve over the particle's life. Its default is 0, so
  a flipbook without it stays on its first frame. `Frame Rate` (default 24) looks like the setting to use, and does
  nothing.
- Past the last frame it starts again. The smoke material blends from each frame to the next, so slow speeds stay
  smooth; whether every material does is unconfirmed.

### Materials by name

`Material` is a text such as `Smoke_Flipbook.material`. The game cuts the ending off and reads
`game:\media\particles\materials\<name>.materialbin`, which is `Materials\<name>.materialbin` in `Particles.zip`
(`game+0x1297470`).

- **Any material that exists works, in any effect.** It's loaded the first time something asks for it. Proven in
  game.
- **New names work too:** a material and a texture the game never had, both from a car pack. Proven in game
  ([18.14](#1814-getting-an-effect-into-the-game)).
- A misspelled or empty name most likely draws nothing, without a crash, while the effect still costs its time
  (unconfirmed). One stock effect, `SMOKE_Flow_Maps`, names a material that isn't in the zip.
- From one picture, sunlit particles get about the strength the cars get (`Sun.CarIntensity`,
  [17.11](17-rendering.md#1711-how-a-car-is-lit)), not the world's (unconfirmed).

### Lights

A particle system can carry one light at the effect's place, with the ten `Light.` settings: `Enabled`, `Type` (1 =
spot), `Color`, `Intensity`, `Range`, `Cone angle`, `Penumbra angle` and three more. By the code, only a spot with
living particles gets its `Intensity` curve after the first update; a point light (type 0, the default) is set to
0, so it would go dark. Not checked in game.

### Settings the game reads, not yet traced

`Collision Active`, `Die On Collide`, `Bounce Value`, `Enable kill zone`, `Owner Velocity Influence`, `IsAudio` and
`AudioName`, `RenderPriority`, `Resolution`, `HiRes Stage`, `SortPerParticle`, `Update when invisible`, and
`Lerp Orientation` with its factor and fade angle.

## 18.7 Forces

A force is a component of its own. Each has `Behavior.Strength` and `Behavior.Influence Radius` (curves over the
force's own span) and an `Offset`. **Offline only.**

Three rules decide whether a force does anything:

1. It pushes only particle systems **on the same track** ([18.3](#components)).
2. It acts only between its own start and end times.
3. It acts only on particles **within the influence radius** of its point. The edge is sharp: a chimney puff that
   climbs past 10 m stops speeding up. For a taller plume, raise the radius along with the strength.

| Force | Each frame | `Strength` is |
|---|---|---|
| `GravityForce` | adds `Direction` x strength to the velocity. Default down; the chimney uses up | meters a second, every second |
| `WindForce` | moves particles along `Direction`, without building up | meters a second |
| `DragForce` | slows particles by 10 x strength x time | a share of the speed: 0.1 takes it away at a rate of 100% a second |
| `RadialForce` | pushes away from its point, fading to nothing at the radius. Negative pulls in | meters a second, every second, at the center |
| `TurbulenceForce` | a new random push on each axis every frame. Particles spread about 1.4 times as wide at 30 frames a second as at 60 | meters a second, every second, at most |
| `VortexForce` | carries particles round `Rotation Axis` through the effect's origin | turns a second: the birds' 0.1 is a circle every 10 s. Negative turns the other way |
| `WindGustsForce` | like gravity, but along the game's own wind, swelling and dropping between `Noise Range` values over a `Cycles Length Range` | meters a second, every second. The wind's own speed doesn't count |
| `SpinForce` | no code for it was found in the exe | most likely unused |

- Keep a `VortexForce`'s `Offset` at (0, 0, 0). The code subtracts it and never adds it back, so the particles would
  shift every frame.
- The force's point moves with the effect, except when the particle system has `Axis Aligned.Local Space` on: then
  particles and forces both live in the effect's own space.

## 18.8 Trails

A `ParticleSystem` with the top-level setting `Type` at 1 is a **trail**: a ribbon through its particles instead of
separate pictures. The game has 30, in `VEH_Contrails`, `Surface_Water`, `Surface_Water_AI` and the `Surface_*_Wet`
effects. Its own settings are under `Particle.Appearance.Render Options - Trail.`. **Offline only.**

- Particles are made by **distance moved**, one every `Quad Length`, not by `Emit Rate`. An effect that stands
  still has no trail. A jump of more than 3 m starts the trail afresh.
- Its length is the `Trail Length` range of a `TireModifiers` component on the same track, which most trails have,
  and otherwise most likely the trail's own `Length`.
- The ribbon's width is the particle's size times `Axis Scale`'s first curve. It's turned about its own direction by
  `Align Angle`: 0 or 180 lies flat, 90 stands up. The ordinary rotation settings do nothing.
- Along the trail the picture is laid once per piece (`Flipbook per quad`), stretched over the whole trail
  (`Stretch mapping`), or over `Mapping distance`.
- `Angle Fade` with `Angle Fade Range` makes it show only when looked along.

## 18.9 Triggers, loops and restarts

### Triggers: when a placed effect runs

An effect with no trigger starts as soon as it's made. Otherwise, each frame (**offline only** unless marked):

- **`TODTrigger`** has an `Interval` in hours of the day. The effect runs when **any** of its TODTriggers holds the
  time. An interval can't pass midnight: 21 to 2.5 never matches, which is why the chimneys have two, 21 to 24 and
  0 to 2.5. Widening one to 0 to 24 is proven in game.
- **`DistanceTrigger`** has an `Offset`, a `Distance` in meters and a `Count`. It matches while that point is
  nearer than `Distance` to (most likely) the camera. **One for each effect:** a second replaces the first. `Count`
  0 means no limit; the type's default is 1. By the code, a count of n allows n + 1 starts.
- With both kinds, both must match.
- When they stop matching, the effect stops emitting and its particles live out their time. If the clock jumps to
  more than an hour from every interval, the effect is cleared at once.

### Length and loop

An effect's **markers** cut its time into spans laid end to end, each with a length and a number of times to play.
Most placed effects have one, `Loop`, that repeats forever. **Offline only:**

- **The marker's length decides when the effect starts over, not the effect's own length.** With a loop of 11.9 s
  in an effect of 13.5 s, the last 1.6 s are never reached. To lengthen a looping effect, change both.
- With no marker, or when the repeats are used up, the effect runs to its length and is finished.
- When a loop comes round, only the time goes back. Nothing found in the code starts the particle systems again, so
  `Initial Particle Count` and `Warm Up Time` most likely don't repeat (unconfirmed in game).

### What does restart a system

A particle system starts afresh, with its burst and its warm-up, only when the game asks for it: for cars' effects,
for rain, and when an effect's systems are set up. Particles already in the air stay. The request is a byte in the
effect's set of systems at `+0x5F1`, set by `game+0x12980D0`; `game+0x1284790` is the stop request (`+0x5F2`). The
next update acts on them. Offline only.

## 18.10 Where effects are placed

A map's effects are listed in `tracks\<track>\ribbon_00\ParticleInstances.particlebin`. The layout is in
[10.16](10-file-formats.md#particleinstancesparticlebin-placed-effects); this section is about changing it. The
mainland's has 1,203 placements of 46 effects. The stock file under the main game's Storm Island folder is a stub:
the island comes in a package of its own.

**What works, proven in game** (a loose file in `mediaoverride\tracks\anthem\ribbon_00\`):

- naming another effect in a placement, one you added to the bank included;
- **adding placements**: three more, 1,206 in all. The reader has no limit; it takes the count from the file;
- a bigger scale: 3 on all axes made a fire clearly bigger.

Moving, turning or removing one should work the same way; nobody has reported trying it.

**To add a placement:**

1. Write a record of 0x68 bytes: kind 1 at +0x10 (anything else makes no effect), 1.0 at +0x20, position, rotation
   as a unit quaternion, scale, -1 at +0x4C, zeros elsewhere.
2. Give it an instance name of its own, and the effect's name as it is in the library. The game looks both up by
   CRC-32 of the lower-case text.
3. Add the names behind the records, raise the count, and **rebuild the pointer chain**: each pointer field holds its
   target and the offset of the next pointer field. Every record has four (+0x00, +0x08, +0x58, +0x60).
4. Write the count, records, names and chain together. The game trusts the count, so one too high reads past the
   records.

`Maximum distance` and `Maximum Particle Count` still apply to each effect. For scale: the mainland's placements
fall in 62 cells of 1,200 m, and the fullest holds 129.

**Switching placements by name** (offline only): `ParticleInstanceManager::Impl::OnEvent` (`game+0x128BEA0`) takes
event 0x17 with a text of commands separated by `;`, each `ActivateParticleInstance <instance name>` or
`DeactivateParticleInstance <instance name>`. What sends that event in the game isn't known.

## 18.11 What starts the other effects

Only 46 of the 273 effects are placed on the mainland. Others are started by code, by name, all through one routine
(`game+0x1283310`). **Offline only**; when each one shows is read from its name.

| Effects | Started by |
|---|---|
| `car_sparks`, `car_debris`, `car_smoke`, `car_dust`, `car_glass` | made with every car (`game+0x136FD00`) |
| `car_backfire` | one for each exhaust (`game+0x13B0D70`) |
| `WATER_Rain_Impact_Single` and its `_Island` copy, `WATER_Rain_Mist`, `WATER_Rain_Splash` | the weather manager (`game+0x197F060`) |
| `tire_smokespeed0`, `1`, `2`, and `Surface_<kind>` | a tire on a surface ([18.12](#1812-tire-smoke-spray-and-marks-per-surface)) |
| `SMASHABLE_<name>` | an object breaking (below) |
| `SMASHABLE_S2S_Sparks`, `SMASHABLE_S2S_<name>` | loose objects scraping and hitting; a surface's `CollisionEffects` lists (`MinorImpact`, `ObjectToGround`, `CarCollisionGround`) give the name and a rate. Stock uses Dirt, Smoke, Dust and Grass, on eight surfaces |

What starts the rest (aircraft and train smoke, balloons, most festival lights) wasn't found.

**Things that break.** An object's definition holds a number at `+0xC9`, its place in `physics\BreakEffects.xml`
counted from 0 (255 = none). The effect is `SMASHABLE_` and the name there, started by `game+0x377DF0`. To change
what a kind of object bursts into, change that effect, or the name in the list. The list in order:

```text
 0 Break_Dirt           11 Break_Wood                22 Break_TableAndChairs_White
 1 Break_Dust           12 Break_WoodDust            23 Break_TableAndChairs_Green
 2 Break_Foliage        13 Break_WoodBench           24 Break_Foliage_Modern
 3 Break_Foliage_Vine   14 Break_WoodFence           25 Break_Foliage_Planter_Large
 4 Break_Glass          15 Break_HayBales            26 Break_Scooter
 5 Break_Litter_Metal   16 Break_Plastic             27 Break_Postbox
 6 Break_Newspaper      17 Break_Foliage_Apple       28 Break_TableAndChairs_MetalWood
 7 Break_Smoke          18 Break_Foliage_Olive       29 Break_TableAndChairs_Modern
 8 Break_Sparks         19 Break_WoodBenchWhite      30 Break_TableAndChairs_Wooden
 9 Break_Vehicle        20 Break_Litter_WheelieBin   31 Break_TableAndChairs_GreenLight
10 Break_Water          21 Break_Glass_BusShelter    32 Break_Foliage_PricklyPear
```

`Break_Sparks` is by far the most used: 167 of the mainland's definitions. Making objects breakable, and a call that
spawns a `SMASHABLE_` effect from a mod, are in
[6.4](06-hooks-world.md#64-make-objects-breakable-procedurals-trees-fences-and-props).

## 18.12 Tire smoke, spray and marks, per surface

Everything here hangs on `media\physics\surfaceTypes.xml`, **one file for the whole game**. It has a list of 26
particle kinds (`ParticleTypes`) and 245 surfaces. A triangle's surface byte is the surface's place in the list
([10.11](10-file-formats.md#packed-normals-winding-and-surfaces)). Changed values, and a surface added at the end
of the file, both worked in game.

### Spray and smoke

Each surface's `SmokeType` switches kinds on, such as `Dust="1"`. For each kind that is on, the wheel gets the effect
called **`Surface_` + the kind's name**. Found by name, so it can be yours. For the kind Smoke it's the three
`tire_smokespeed` effects instead.

Conditions, read in `game+0x2AAB00` (offline only):

- **The kind must have `TriggerAsSmoke="1"`.** `TriggerAsSkid` isn't looked at for this. Stock Snow, Glass,
  GravelBits and TireMarbles only have the second, so they throw nothing, and the library has no effect of their
  name either.
- The kind must be in the `ParticleTypes` list. The surface `Dirt_Road` switches on a kind of its own name that isn't
  there, so `Surface_Dirt_Road` never starts.
- The wheel's smoke amount must reach `MinSmokeToActivate`, and the wheel must be within 150 m of the camera.
- For cars that are most likely not the player's, `<name>_AI` is tried first, then the plain name.
- **A missing effect gives no crash and no log line,** just nothing.

What the effect is fed:

- **A speed in mph**, as 0 to 1 between two ends: 0 to 30, 30 to 60 and 60 to 160 for the three `tire_smokespeed`
  effects, 0 to 160 for every `Surface_` one. It is the length of a velocity the car gives for that wheel, for
  smoke most likely the tire's slip (unconfirmed).
- **The surface's `SkidData` color as a tint.** Black counts as no tint. The tint multiplies the effect's own
  colors, so it can darken a spray but not lighten it: with a pale tint, the stock dust stayed plainly brown.
  Proven in game.

**A worked example: white snow spray.** Proven in game.

1. Copy the effect `Surface_Dust` under the name `Surface_Snow`.
2. Change its colors from brown (`655C49` to `6F6253`) to white. Its pictures are already white or gray.
3. In `surfaceTypes.xml`, give the kind Snow `TriggerAsSmoke="1"`, and give the surface `Snow="1"`.
4. For thrown lumps as well as haze, add systems from `Surface_Dirt`, and fix the memory size
   ([18.4](#the-memory-size-at-0x18-or-why-the-game-hangs)).

To tell "not found" from "not visible", make a second surface the same but with a bright red `SkidData` color: red
marks and no spray means the effect isn't found or its kind isn't on (not tried in game).

### Marks on the ground

One system (`SkidMarks11`) draws every mark: a flat, lit ribbon behind each wheel. A surface's `SkidData` sets its
look:

| Field | What it does |
|---|---|
| `TextureIndex` | which of the four columns of the picture sheet, 0 to 3. Never higher: nothing checks it |
| `MinIntensity` | the least strength while the wheel rolls. **0 = marks only while sliding** (asphalt, stock Snow); dirt, grass, sand and gravel have 0.4 |
| `ColorRed` and the other two colors | the tint, which also tints the spray |
| `ColorAlpha` | the opacity, times the strength |

| Column | Color | Shape | Used by |
|---|---|---|---|
| 0 | white, so it takes the surface's color | tread lines | 215 surfaces, asphalt among them |
| 1 | brown | wide, solid, gravelly edges | 30: dirt, grass, sand, gravel |
| 2 | white | smooth, soft edges | none |
| 3 | brown | solid, narrower | none |

**Column 2 is free for a mod.** With `MinIntensity` 1 and a color it gives a wide, smooth track behind each wheel
without a new picture. Proven in game on snow: a pale blue-gray (150, 165, 185) still looked brighter than the
snow, and a darker color gave dark tracks.

More about the ribbon (offline only):

- Its width comes from the car's tire; no data sets it. It lies 1 mm above the **collision** ground, so marks sink
  out of sight where the drawn ground is higher.
- The picture is laid by distance in a way that grows with speed. Use pictures that look the same all along, not
  tread blocks.
- There is no timer. All cars share 18,000 points and 8,000 pieces, and the oldest fade when those run out. Points
  are added once for every pass of the game's loop, most likely once a drawn frame, so **a higher frame rate makes
  marks shorter-lived**: for one car, about 64 s at 30 frames a second, 32 s at 60 and 21 s at 90.
- The material is `_library\materials\skidmarks.materialbin`, with `treadmark_diff`, `_glos` and `_opac` textures
  of 512 x 128. It has no normal map. Its name is taken from `Tracks\AnthemTrackSettings.xml` for every world, so a
  custom map can't bring one of its own through its own settings file.

Other things in a surface's row are not effects: grip (`FrictionScale`), bumps, rumble, the tire's sound
(`TireAudioID`), and `VelDepFriction`, a real drag on rolling wheels that grows between two speeds (in meters a
second) and doesn't depend on the grip. That last one is how the stock slow-down surfaces work, and how to make
deep snow or mud hold a car back. Offline only.

## 18.13 The weather and time-of-day banks

These have the format of [18.3](#183-the-bank-format-fxb) with one effect each, so everything in
[18.4](#184-editing-a-bank-safely) applies. What they control, and the hooks around them, is in
[9.5](09-hooks-audio-weather-liveries.md#95-change-the-weather) to
[9.7](09-hooks-audio-weather-liveries.md#97-skies-cloud-sets-and-the-look). What follows is what their **curves run
over**, because it isn't seconds.

**Time of day:** 0 to 1 is midnight to midnight, in the hours the look is evaluated at ([the bent
day](09-hooks-audio-weather-liveries.md#the-bent-day-timescale)). With 64 samples a day, nothing finer than about
23 minutes survives. A `WeatherOverride` component replaces only the settings it holds. An edited copy changed the
look in game.

**Weather** (`WeatherManager.fxb`): each curve runs over one of three numbers of the weather manager
([9.11](09-hooks-audio-weather-liveries.md#weathermanager)), from 0 to 1. Offline only:

- the **sky**, `+0x08`: 0 clear, 1 storm;
- the **ground**, `+0x18`: how wet it is;
- the **rain**, `+0x5C`: how hard it falls.

| Settings | Run over |
|---|---|
| `Precipitation.Intensity`, `.ChangeDelay` (two curves: least and most) | sky |
| `EnvironmentWetness.WettenSpeed` / `.DryingSpeed` | rain / sky |
| `RoadWetten.` `Dampness`, `Wetness`, `Puddles`, `RealTimeReflection` (while it gets wetter) | ground |
| `RoadDrying.`, the same four (while it dries) | ground |
| `Road.Raindrops` | rain |
| `Track.DiffuseScale`, `DiffuseScaleHighGloss`, `GlossScale` | ground |
| `Windscreen.Intensity`, `SweepDuration`, `SweepDelay` | rain |
| `Windscreen.DryingSpeed`, `ReflectionIntensity` | sky |
| `Rain.ParticleEmissionRate`, `ParticleOpacity`, `MistOpacity`, `ParticleLength`, `ParticleWidth` | rain |
| `Car.BeadingIntensity` | rain |
| `Wind.Intensity`, `PostProcess.DryWetBlend` | sky |

So to make heavy rain heavier without touching light rain, raise the right-hand end of `Rain.ParticleEmissionRate`.
What each setting does on screen is read from its name.

## 18.14 Getting an effect into the game

| Route | What to put where | Status |
|---|---|---|
| Override folder | `mediaoverride\fxparticles\xboxone\ParticlesLibrary.fxb`, and a track's `.particlebin` at its own path | proven in game |
| Car pack, no car needed | the same paths under the pack's `media\` ([car packs](02-platform.md#car-packs)), with a `pack.ini` | proven in game for the bank, a new material and a new texture; not tried for placements or the time-of-day banks |
| Platform mod | `set_file` with the same path, inside `fh2mod_init` | proven for the time-of-day banks; not tried for the library, which the game reads at its start |

- **Files from `Particles.zip` go loose:** `media\Particles\Materials\X.materialbin` in a pack stands for
  `Materials\X.materialbin` in the zip, and `Textures\` works the same way. New names are found too.
- **One library for everyone.** Your file replaces all 273 effects, so two mods that each bring a
  `ParticlesLibrary.fxb` can't both work. Between two packs, the first by folder name wins. Say in your README that
  you replace it, and add effects under new names rather than changing stock ones where you can.
- **With Extra Options, a pack that shares even one file with `mediaoverride` or `mediapc` is left out whole.**
  Offline only.
- **Restart the game to see a changed bank** ([18.16](#1816-from-code-threads-and-live-changes)).

## 18.15 When something goes wrong

| What you see | Most likely |
|---|---|
| The game stays on its first loading picture, no crash, no log line | an effect's memory size at `+0x18` is too small ([18.4](#the-memory-size-at-0x18-or-why-the-game-hangs)). Put the stock bank back: if it starts, the bank is the cause |
| Your effect never shows | its name isn't found: the name table isn't sorted, or the name is outside the allowed region |
| It was edited, and nothing changed | the setting is one of the [25 that do nothing](#settings-that-do-nothing); or another copy of the file wins; or the game wasn't restarted |
| Other effects changed too | the curve you overwrote is shared. Give yours a copy of its own |
| The picture shows several little pictures | the flipbook counts don't fit the new material |
| The flipbook doesn't move | `Frame Rate Ramp` is 0 |
| An evening effect never runs | its hours pass midnight in one interval. Use two triggers |
| A force does nothing | wrong track, or the particles are beyond the influence radius |
| No spray on your surface | the kind lacks `TriggerAsSmoke`, or no effect is called `Surface_<kind>` |
| A crash as a world loads, after changing placements | a broken pointer chain, a count that's too high, or another Forza's file ([10.16](10-file-formats.md#particleinstancesparticlebin-placed-effects)) |

## 18.16 From code: threads and live changes

**Threads, proven in game by counting calls:**

- `game+0x12986F0` and `game+0x128EC80` run once a frame each, on the render thread. The first is the start of the
  particle frame.
- `game+0x129B250` updates one set of systems. It runs on **four worker threads** at once, hundreds of thousands of
  calls in a short drive. A hook there must be very short and safe on several threads, and must keep the xmm
  registers: the second argument is the time step, in `xmm1`.

**Reloading a bank while the game runs doesn't work by itself.** The FxStudio manager (`*(game+0x36EA598)`) loads a
bank from memory through its vtable slot 1, `game+0x195E0B0`, with (manager, data, size). Given a bank of the same
name and the same types, it swaps the data under the running effects. In game it accepted new banks four times
without a crash, and **the smoke didn't change**: each effect is made once at start-up, and its curves are sampled
into their 64-entry tables there and then. The swap moves the pointers and never samples again. If you build on
this:

- Call the game's samplers again for the settings that changed: `game+0x195E3A0` (color), `game+0x195E850`
  (number), then `game+0x1959300`, which combines pairs of tables. Offline, this gave the same tables as a fresh
  start. Not seen in game.
- Call it on the render thread at the start of `game+0x12986F0`, before passing on; the workers should be idle there
  (unconfirmed). The call took about 0.15 s.
- Keep the new data, and the old, for good. The game uses the bank where it lies.
- Values copied when an effect is made, such as trigger hours and materials, don't change this way.

To spawn an effect yourself, the game's own routine is `game+0x1283310`, with the manager at `game+0x367A7B0`, an
instance name, the effect's name and a matrix. Its exact signature isn't worked out here, so read it before you
call it.

## 18.17 Master address table

All for `forza_durango_release_final.exe` of 24 Nov 2015, image base `0x140000000`. Kinds: P pointer or data, F
function. Byte-check before use ([5.4](05-hooking.md#54-byte-checks)).

| RVA | Address | Kind | What | Status |
|---|---|---|---|---|
| **Banks (FxStudio)** | | | | |
| `game+0x36EA598` | `0x1436EA598` | P | the FxStudio manager (vtable `game+0x2F63BC0`) | proven in game |
| `game+0x195E0B0` | `0x14195E0B0` | F | load a bank from memory (manager slot 1) | proven in game |
| `game+0x1960C40` | `0x141960C40` | F | the load check | offline only |
| `game+0x195A610` | `0x14195A610` | F | swap a loaded bank of the same name | offline only |
| `game+0x195B910` | `0x14195B910` | F | find an effect by name | offline only |
| `game+0x195CE00` | `0x14195CE00` | F | name offset to text, with the range test | offline only |
| `game+0x195D570` | `0x14195D570` | F | make an effect (uses the size at `+0x18`) | offline only |
| `game+0x195CC40` | `0x14195CC40` | F | look up a setting's value | offline only |
| `game+0x195CBC0` | `0x14195CBC0` | F | read a sampled curve (setting, which curve, time) | offline only |
| `game+0x195E850` | `0x14195E850` | F | sample a float curve into 64 | offline only |
| `game+0x195E3A0` | `0x14195E3A0` | F | sample a color curve into 64, sRGB to linear | offline only |
| `game+0x1959300` | `0x141959300` | F | combine two curve tables (size and axis scale) | offline only |
| `game+0x195DE40` | `0x14195DE40` | F | the library's loader: unloads, reads the file, loads | offline only |
| `game+0x195FE80` | `0x14195FE80` | F | cached load by path (weather and time of day) | offline only |
| `game+0x1960570` | `0x141960570` | F | an effect's time, spans and loop, per frame | offline only |
| `game+0x195E200` | `0x14195E200` | F | start a span over | offline only |
| **Particle systems** | | | | |
| `game+0x128A170` | `0x14128A170` | F | load the library and make its effects | offline only |
| `game+0x12986F0` | `0x1412986F0` | F | start of the particle frame, render thread | proven in game |
| `game+0x128EC80` | `0x14128EC80` | F | once a frame, render thread; leads to the draw | proven in game |
| `game+0x129B250` | `0x14129B250` | F | update one set of systems; triggers; four workers | proven in game |
| `game+0x129C6F0` | `0x14129C6F0` | F | update a system's particles | offline only |
| `game+0x12852A0` | `0x1412852A0` | F | spawn particles: shape, direction, start values | offline only |
| `game+0x12871A0` | `0x1412871A0` | F | make a trail's particles | offline only |
| `game+0x127F930` | `0x14127F930` | F | start a system afresh (burst, warm-up) | offline only |
| `game+0x12980D0` | `0x1412980D0` | F | ask for a start | offline only |
| `game+0x1284790` | `0x141284790` | F | ask for a stop | offline only |
| `game+0x1297F10` | `0x141297F10` | F | the distance trigger's count test | offline only |
| `game+0x1284BA0` | `0x141284BA0` | F | clear an effect at once | offline only |
| `game+0x1297470` | `0x141297470` | F | load a system's material by name | offline only |
| `game+0x1292A00` | `0x141292A00` | F | material cache, by path | offline only |
| `game+0x1291EB0` | `0x141291EB0` | F | prepare a system's draw; skips one with no material | offline only |
| `game+0x1281CC0` | `0x141281CC0` | F | fill a system's shader constants | offline only |
| `game+0x1288910` | `0x141288910` | F | the older XML effects' loader | offline only |
| **Forces** | | | | |
| `game+0x129C5A0` | `0x14129C5A0` | F | gather the forces for a frame | offline only |
| `game+0x1282620` | `0x141282620` | F | gravity, gathered | offline only |
| `game+0x1282810` | `0x141282810` | F | wind, gathered | offline only |
| `game+0x1282890` | `0x141282890` | F | wind gusts, gathered | offline only |
| `game+0x12826A0` | `0x1412826A0` | F | vortex, gathered (on a particle: `game+0x12817F0`) | offline only |
| `game+0x12815F0` | `0x1412815F0` | F | drag, on a particle | offline only |
| `game+0x1281660` | `0x141281660` | F | radial, on a particle | offline only |
| `game+0x1281700` | `0x141281700` | F | turbulence, on a particle | offline only |
| **Placements and starts** | | | | |
| `game+0x128A5A0` | `0x14128A5A0` | F | read a track's `.particlebin` | offline only |
| `game+0x128B090` | `0x14128B090` | F | its parser for version 2.2 | proven in game (added records) |
| `game+0x128BEA0` | `0x14128BEA0` | F | switch placements on and off by name | offline only |
| `game+0x126D5E0` | `0x14126D5E0` | F | CRC-32 of a lower-cased name | offline only |
| `game+0x1283310` | `0x141283310` | F | start an effect by name (manager `game+0x367A7B0`) | offline only |
| `game+0x2AAB00` | `0x1402AAB00` | F | a car's tire effects | offline only |
| `game+0x377DF0` | `0x140377DF0` | F | the effect of a breaking object | offline only |
| `game+0x36EAC0` | `0x14036EAC0` | F | the effects of a loose object's contact | offline only |
| **Marks on the ground** | | | | |
| `game+0x365AD78` | `0x14365AD78` | P | the `SkidMarks11` object | offline only |
| `game+0xFDBF80` | `0x140FDBF80` | F | decide each wheel's mark | offline only |
| `game+0xFD8AD0` | `0x140FD8AD0` | F | a mark's strength | offline only |
| `game+0xFDD6C0` | `0x140FDD6C0` | F | add points to the ribbon | offline only |
| `game+0xFDACE0` | `0x140FDACE0` | F | the picture's column | offline only |
| `game+0xFD9E50` | `0x140FD9E50` | F | fade the oldest when the pool runs low | offline only |
| **Weather bank** | | | | |
| `game+0x19848B0` | `0x1419848B0` | F | `WeatherManager::Update`, which reads the bank's curves | offline only |
| `game+0x197FB10` | `0x14197FB10` | F | the weather component's constructor: setting names and places | offline only |

## 18.18 Open questions

1. **Do particle systems start afresh when a loop comes round?** The code says no. `AMB_Fireworks` would show it:
   after its first 16 s, shells of a color burst together if they do.
2. **Is `Rotation` in degrees or radians?** Set the chimney smoke's end value to 6.28 and see whether a puff turns
   once.
3. **Storm Island's placements:** nobody has looked in the island's package for a placement file.
4. **The placement record's `+0x20` and `+0x4C`:** the second looks like a group that an event or a region switches
   on.
5. **What sends the event that switches placements** by name.
6. **Point lights** on particle systems: whether they really go dark after the first update.
7. **Whether anything limits how many placements run at once** after loading.
8. **Which clock `TODTrigger` uses:** the raw one or the bent day's
   ([9.6](09-hooks-audio-weather-liveries.md#the-bent-day-timescale)).
9. **The settings listed as not traced** in [18.6](#settings-the-game-reads-not-yet-traced), and most of
   `TireModifiers`.
