# 19. Cinematics

FH2's cutscenes are data. Each one is an XML file holding a scene (cameras, cars, people, sounds) and a timeline of
keys, played by one piece of game code. You can replace a stock scene with a file of your own and no mod at all, or
play a new one from a mod. This chapter covers the files, how the game reads and works them out, how cameras,
recorded cars and animated people behave, how a cinematic is started, and what goes wrong. The calls that drive the
player from a mod are in
[8.2](08-hooks-ui-camera-input.md#playing-the-games-cinematic-engine--cutscenecomponent-game0x4dbfa0); this chapter
doesn't repeat them.

All addresses are for `forza_durango_release_final.exe` of 24 Nov 2015, image base `0x140000000`. Status words:
**proven in game** (seen working in a run), **offline only** (read from the exe or held against the game's files),
**unconfirmed** (the best reading so far). Each section or entry says which it is.

## Contents

- [19.1 What do you want to do?](#191-what-do-you-want-to-do)
- [19.2 The files](#192-the-files)
- [19.3 The XML, and how the game reads it](#193-the-xml-and-how-the-game-reads-it)
- [19.4 Objects and their properties](#194-objects-and-their-properties)
- [19.5 Spaces: where an object stands](#195-spaces-where-an-object-stands)
- [19.6 Keys and curves](#196-keys-and-curves)
- [19.7 The camera](#197-the-camera)
- [19.8 Focus, exposure, fade and time of day](#198-focus-exposure-fade-and-time-of-day)
- [19.9 Recorded cars](#199-recorded-cars)
- [19.10 Animated people and props](#1910-animated-people-and-props)
- [19.11 Sounds, subtitles, messages and UI panels](#1911-sounds-subtitles-messages-and-ui-panels)
- [19.12 How the game starts a cinematic](#1912-how-the-game-starts-a-cinematic)
- [19.13 Replace a stock cinematic without a mod](#1913-replace-a-stock-cinematic-without-a-mod)
- [19.14 Play one from a mod](#1914-play-one-from-a-mod)
- [19.15 The game's opening](#1915-the-games-opening)
- [19.16 What goes wrong](#1916-what-goes-wrong)
- [19.17 Master address table](#1917-master-address-table)
- [19.18 Open questions](#1918-open-questions)

## 19.1 What do you want to do?

| You want to | Start at |
|---|---|
| Change a stock scene's cameras, with no mod | [19.13](#1913-replace-a-stock-cinematic-without-a-mod) |
| Play a scene of your own when you choose | [19.14](#1914-play-one-from-a-mod), then [8.2](08-hooks-ui-camera-input.md#playing-the-games-cinematic-engine--cutscenecomponent-game0x4dbfa0) |
| Write a first scene file | the example in [19.3](#193-the-xml-and-how-the-game-reads-it) |
| Put a camera on or round the player's car | `space="car:player1:root"`, [19.5](#195-spaces-where-an-object-stands) |
| Put something on the starting grid or at the finish | `space="route:..."`, [19.5](#places-on-a-route-route) |
| Make a smooth move instead of a jerky one | tangents, [19.6](#196-keys-and-curves) |
| Turn a field of view into a focal length | [19.7](#focal-length-and-field-of-view) |
| Find out why everything is blurred | [19.8](#depth-of-field) |
| Have a car drive a recorded path | [19.9](#199-recorded-cars) |
| Find out why a script waits forever | [19.12](#waits-that-never-end) |
| Use the game's own free camera or replay cameras instead | [chapter 8](08-hooks-ui-camera-input.md#82-take-over-the-camera) |

## 19.2 The files

**Status:** offline only (all 2,172 entries read), except where marked.

Everything is in `media\Cinematics.zip`:

| Kind | Count | What |
|---|---|---|
| `.xml` | 1,262 | 851 cinematics, 408 subtitle files, 3 camera shake files |
| `.gr2` | 499 | animation clips for people and props, mostly in `Animations\` |
| `.fcx` | 199 | car recordings, in `CarRecordings\` ([19.9](#199-recorded-cars)) |
| `.fcr` | 176 | what the recordings were made from. No loader names them, so they look unused (unconfirmed) |
| `.req` | 36 | the extra cars a cinematic brings |

| Folder | Holds |
|---|---|
| `Global\` | almost everything the game plays: race intros, countdowns, finishes, rewards, barn finds, car meets, the opening |
| `Global\RouteSpecific\<route>\` | a copy for one route, looked for before the one in `Global\` ([7.9](07-hooks-races-cars.md#79-the-post-race-rewards-scene)) |
| `CarRecordings\`, `Animations\`, `Subtitles\`, `CameraPhysics\` | what the scenes name |
| the top folder, `321\`, `PreRace\`, `PostRace\`, `Tours\`, `Anthem\` and others | Forzavista clips (doors, hood, roof, tours), and older scenes that look left over |

`CinematicsExample.xml`, `Global\CinematicsExampleInGame.xml` and `Global\CinematicsExamplePlayVo.xml` are the
developers' own examples, and good to read.

A file is replaced like any other file in a zip: a loose file at `mediaoverride\Cinematics\<path>`, or `set_file`
with `Cinematics/<path>` ([4.4](04-game-data.md#44-override-folders-and-zipmanifestxml), [chapter
2](02-platform.md#files-and-the-media-override)).

**Car lists (`.req`).** A cinematic can bring cars that aren't in the event. Its list has the cinematic's own name
with the ending changed (`IE_rolling_start_01.req`):

```xml
<CarRequirements>
  <Proxy index="1" car="MIN_XRaidCountryman_13" colourIndex="0" persist="true" />
  <Proxy index="2" car="DOD_RamRunner_13" colourIndex="0" persist="true" />
</CarRequirements>
```

- Car N of the list is `carid="RequiredN"` in the cinematic. `car` is a `Data_Car.MediaName`; the game asks the
  database for its number, so a car from a car pack should work too (unconfirmed).
- No `.req` file is fine: the step is skipped. A `RequiredN` with no entry most likely means no car (unconfirmed).
- `persist`, and whether `colourIndex` is a place in the color list or a color's number, aren't known.

## 19.3 The XML, and how the game reads it

### A file that plays

Five seconds: fade in, a slow push towards the player's car from behind and to one side, fade out, back to the
player's camera. **Status:** every element and attribute here is one a test file used in game; this exact file is
an example.

```xml
<?xml version="1.0" encoding="utf-8"?>
<Cinematic name="PushIn">
  <Scene name="Scene" PosY="0" Pitch="0.0" Roll="0.0" Yaw="0.0">
    <TargetObject name="Aim" space="car:player1:root" PosX="0.0" PosY="0.6" PosZ="0.0" />
    <Camera name="Cam" LensName="Ubber_Lens" FocalLength="35.0" FocalDistance="6.5" Aperture="8.0"
            Target="Aim" space="car:player1:root" PosX="2.5" PosY="1.3" PosZ="-7.0" Roll="0.0" />
    <Director name="Director" CurrentCamera="Cam" FadeR="0.0" FadeG="0.0" FadeB="0.0" FadeA="1.0" />
  </Scene>
  <Timeline duration="5.0" looping="false">
    <Track path="Cam.PosZ">
      <Key time="0.0" value="-7.0" OutTanVal="0.0" OutTanLen="0.3333" OutTanType="user" />
      <Key time="4.5" value="-5.0" InTanVal="0.0" InTanLen="0.3333" InTanType="user" />
    </Track>
    <Track path="Director.CurrentCamera">
      <Key time="0.0" value="Cam" />
      <Key time="4.8" value="game:player" />
    </Track>
    <Track path="Director.FadeA">
      <Key time="0.0" value="1.0" />
      <Key time="0.75" value="0.0" />
      <Key time="4.0" value="0.0" />
      <Key time="4.75" value="1.0" />
    </Track>
  </Timeline>
</Cinematic>
```

### The parts

| Element under `<Cinematic>` | Holds |
|---|---|
| `<Scene>` | the objects, which may be nested: only `Group` and `Cinematics3DObject` hold others in the stock files |
| `<Timeline duration= looping=>` | `<Track path="Object.Property" timeOffset=>` elements, each with its `<Key>`s |
| `<Bookmarks>` | `<Bookmark name= time=>`: named times |
| `<Loops>` | `<Loop name= bookmark= time=>`: at `time`, go back to the bookmark. Race scenes hold their last moment this way while a menu is up |

**Track paths.** The path is split at its **last** dot into an object and a property. The object part is followed
from the Scene one name at a time, and each name must be a **direct child** of the one before; the first match
wins. So a camera inside `<Group name="SceneRoot">` is `SceneRoot.Cam.PosX`, a camera straight under the Scene is
`Cam.PosX`, and `Scene.Cam.PosX` is nothing (the first two proven in game). A path that finds nothing is silently
dead: 80 stock tracks are. `Target` is written the same way.

### The reader is not an XML library

**Status:** offline only (a copy of its rules reads all 1,298 stock `.xml` and `.req` files).

The game's own tokenizer is looser than XML. Nine stock files aren't well-formed and a strict parser refuses them,
so **a tool that edits cinematics needs a reader with the game's rules**:

- Between elements it skips whitespace, `<?...?>` and `<!...->`, as often as they come. A second `<?xml?>` line, or
  a commented-out document before the real one, is fine.
- A tag name ends at whitespace, `/` or `>`. An attribute name ends at whitespace, `=`, `>` or `/`.
- A value is in `"` or `'`, or bare. Nothing has to separate it from the next name: `PosY="0.0"PosZ="1"` reads.
- **No entities are decoded.** `&amp;` stays as it is written (unconfirmed).
- Text between elements is ignored. **A closing tag ends the open element whatever its name**, so one stray
  `</Track>` closes something you didn't mean.

Names of elements, attributes, objects and properties aren't case-sensitive (stock files write both `Key` and
`key`). An unknown element in the Scene is skipped with everything inside it; an unknown attribute is ignored.
Under `Timeline` every child is read as a track and under a track every child as a key, whatever its tag.

| Kind of value | How it is read |
|---|---|
| bool | `true t yes y on 1` or `false f no n off 0`; anything else keeps the default |
| float, double | `sscanf("%lg")`: the leading number counts, the rest is ignored |
| angle | as float, in **radians** |
| string | as written |
| event | a string that is *fired* when playback passes its key, not held |

## 19.4 Objects and their properties

**Status:** offline only: read from each class's registration in the exe. A property works as an attribute, and as
a track unless noted.

Every object that has a place shares the first row:

| Element | Properties |
|---|---|
| all below with a place | `Name`, `Space`, `SpecificRouteID`, `OptionalTrackRouteIDs`, `PosX/Y/Z` (double), `Pitch`, `Yaw`, `Roll`, `ScaleX/Y/Z`, `PivotX/Y/Z` |
| `Scene`, `Group`, `TargetObject`, `Cinematics3DObject` | nothing more |
| `Camera` | `Target`, `LensName`, `FocalLength`, `FocalDistance`, `Aperture`, `IsInCockpit`, `PhysicsFile`, `NearClip`, `FarClip` |
| `Director` (no place) | `CurrentCamera`, `BlendCamera`, `BlendAmount`, `ViewId`, `FadeR/G/B/A`, `Exposure`, `Saturation`, `Brightness`, `Contrast`, `Sepia`, `Vignette`, `MotionBlur`, `OverrideTimeOfDay`, `TimeOfDayHours`, `TimeOfDayMinutes`, `OverridePrecipitation`, `WeatherPrecipitation`, `OverrideAtmosphere`, `WeatherAtmosphere`, `OverrideEnvironment`, `WeatherEnvironment`, `EnableShadows`, `shadowFocusDistance`, `shadowBoundsSize0..2`, `EnableCarCubemap`, `CarCubemapOncePerFrame`, `EnableTrackCubemap` |
| `CarProxy`, `CarRecording` (both) | `CarID`, `NoCarPositioning`, `ShowDriver`, `AnimEvent`, `DriverAnimEvent`, `GaugeEvent`, `EngineEvent`, `HeadLightEvent`, `DayTimeRLEvent`, `HighBeamEvent`, `FogLightEvent`, `HazardLightEvent`, `NoBackfire`, `UseLOD0`, `UseAutoVistaMode`, `ForceHeadlightsOn`, `ForceHeadlightsOff`, `ClearSystemUseFlag`, `ClearSystemUseFlagOnTerminate` |
| `CarProxy` only | `HandBrake`, `Throttle`, `Steering`, `OverrideSteering`, `SetCarControls`, `ResetPosition`, `NoCarRollUp` |
| `CarRecording` only | `RecordingFile`, `IsPlaying`, `StartTime`, `IgnoreHeightDifferences`, `BrakeTorque`, `UseAssists`, `AddZeroStartPrediction` |
| `AnimatedModel` | `ModelID`, `AnimPath`, `Time`, `Looping`, `IgnoreLoopPoints`, `Hide`, `SnapToGround`, `GroundOffset`, `RumbleIndex` |
| `AudioEvent` | `EventName`, `SubtitleFile`, `CurrentSubtitle` |
| `BroadcastEvent` (no place) | `EventName` |
| `UIPanel` | `UIScene`, `UIEvent`, `UseExisting`, `CacheWorldView`, `UserId` |
| `Game` (no place) | `GameSpeed`, `DrawCrowds` |
| `Cinematic321` | `HudEvent`, `GameEvent` |
| `Events`, `Platform` | `FireEvent`; `XHalfWidth`, `ZHalfWidth` |

- The kinds matter for the keys: numbers and angles are curves, bools and strings step, and `EventName`, `UIEvent`,
  `ShowDriver`, `ResetPosition` and the other car `...Event`s fire.
- **Cars by `CarID`:** `player1` to `player12`, `gridpos1` to `gridpos12`, `RequiredN` (from the `.req`), `ui1`
  (the menus' car), and `gridpos+N`, `gridpos-N` and `finishpos+N`, which by their names count from the player
  (unconfirmed). `gridposN`'s place on the grid is `start_location_(N-1)`.
- Stock files carry attributes that do nothing: a place on `BroadcastEvent`, `VignettePower` and friends on
  `Director`, and `NearClip` and `FarClip` ([19.7](#197-the-camera)).

**Turning and scaling.** A point goes through: minus the pivot, scale, rotate, plus the pivot, plus the position.
So an object turns about its pivot. The rotation is roll about Z, then pitch about X, then yaw about Y,
left-handed, with X right, Y up and Z forward (DirectXMath's `XMQuaternionRotationRollPitchYaw`). Offline only,
checked by calling the game's function outside the game.

## 19.5 Spaces: where an object stands

`space=` says what `PosX/Y/Z` and the angles are relative to. The reader is `game+0x174A4C0`. **Status:** `car:`
and plain world places are proven in game; the rest is offline only.

| Space | The place | Stock examples |
|---|---|---|
| none | the parent object; the Scene itself, with none, is the world's origin | |
| `car:<car>:<locator>` | a point on a car | `car:player1:root`, `car:player1:carLocator_bumperF`, `car:ui1:root` |
| `route:<name>` | a named place of the event's route file | `route:end_position_000`, `route:start_location_001`, `route:{PlayerGridPosition}` |
| `object:<id>:<locator>` | a gameplay object of the map | `object:{ObjectId}:LOC_Origin` |
| `track:<name>` | a place in the track's `Locators.xml` | `track:ForzaSceneRoot001` |
| `dynamic:CarStartPos:<car>` | where that car started, turned level | `dynamic:CarStartPos:Player1` |
| `camera:<name>` | a camera, by name | `camera:OnboardCam_01` |

There is no `world:`. **For world places, leave `space` out**, on the object and on everything it is inside: the
numbers are then the same as the car's position in memory, in meters (proven in game: a scene written in world
coordinates followed a drive to within 2 mm).

The game fills in the names in braces: `{PlayerGridPosition}` is `start_location_NNN` for the player's place on the
grid (counted from 000), and `{ObjectId}` the object the scene was started for.

### On a car: `car:`

- **`root` turns fully with the car**, pitch and roll included, with no lag (proven in game at up to 84 mph). A
  camera in this space therefore tips with the car on a slope. To stay level you have to key that out, or use world
  places.
- **`root` is the origin of the car's model, not the car's position.** The position the physics keeps (and
  recordings hold) is the center of mass. The gap is each car's own: 282.5 mm straight down on a BMW Z4, 337.7 mm
  down and 27.6 mm back on another car. Both were measured in game and agree with this sum from the database to
  within 0.1 mm:

```text
down  = BottomCenterWheelbasePosy + CMHeight - ride height
back  = (front share - 0.5) x ModelWheelbase - BottomCenterWheelbasePosZ      (minus = forward)
ride height = the rear's and the front's (Data_Car.RearStockRideHeight, FrontStockRideHeight), weighted by the
              car's front share of weight
front share = CMBackFront + the fitted parts' WeightDistDiff
CMHeight, CMBackFront: the fitted List_UpgradeCarBodyWeight row
```

- The other locators are the `<Locator>` entries of the car zip's `Locators.xml`: bumpers, lights, wheels, doors,
  steering wheel, engine, hood. 352 of the 354 stock cars have the `carLocator_...` set. `carLocator_bumperR`, the
  taillights and the steering wheel **face backwards**, and wheels, doors and skirts face outwards. Hood, door
  handle and some wing points hang from a moving bone and go with it.

### Places on a route: `route:`

A race's places are in `tracks\<world>\trackroutes\Route<route>.nt`
([10.14](10-file-formats.md#route-locators-nt)). The mainland has 227 such files with 13,531 places. Each place's
matrix is used as it is: rows right, up, forward and position, in world meters.

| Name | What |
|---|---|
| `start_location_000` on | the grid: 8, 12 or 16 places, 000 at the front |
| `end_position_000` on | where the cars stand after the finish: the podium and rewards scenes |
| `finish_line` | the finish |
| `car_meet_loc` | the car meet's place |

- **The name is case-sensitive here**, unlike everywhere else. **A name the route doesn't have gives the last route
  place the game found**, for any scene, so a typo looks like a scene in the wrong town.
- Some stock `.nt` files aren't well-formed either (`Route0.nt`, and a stray quote after 45 numbers). Read them
  with the rules of 19.3.
- **When the file is loaded:** at world load on the mainland and Storm Island only
  ([7.8](07-hooks-races-cars.md#route-preload--game0x5d8200-hooks-at-game0x5d832a-game0x5d833d)). On any other
  world a route file is loaded when something asks for it: the script step `SetRoutePresentation`, or a
  `LocatorsComponent` or `LocatorRefComponent` in an entity file.

### On a gameplay object: `object:`

Used for barn finds and finish lines, always as `object:{ObjectId}:LOC_Origin`. The game adds `LOC_Origin` to
**every** gameplay object: it is the object's own origin, facing the object's **-Z**. The object's name is
case-sensitive, the locator's name isn't.

### In the track: `track:`

Names a place in `tracks\<world>\ribbon_00\Locators.xml`. A missing name is the world's origin, and in the stock
game that is every one of them: the mainland's file is empty. So `track:ForzaSceneRoot001` on a stock Scene means
"the origin", and its children's own spaces do the work.

### Streaming zones: `SpecificRouteID`

People and props live in numbered streaming zones of the world's `.pvs` ([6.3](06-hooks-world.md#cinematic-zones)).
`SpecificRouteID` on the Scene asks for one and **the cinematic isn't ready until it is loaded**. A number the
world doesn't have is never loaded, so the scene never starts. The mainland has 38: 3333, 4000, 8001-8006, 9012,
10000-10010, 10051-10055, 10060-10070, 10333 and 11000 (10000 is skipped, never waited for). **On a world of your
own, write `SpecificRouteID=""`.** In the `.pvs` the list is a u32 count, then pairs of (i32 id, u32 zone).

## 19.6 Keys and curves

**Status:** proven in game for bools, strings, curves, angles, equal-time keys and looping (980 frames of two test
scenes matched the rules below to a millimeter and 0.001 degrees). The solver, run outside the game, gives the same
bits on all 112,430 stock key pairs. What isn't covered by that is marked.

### Tangents

Between two keys a number follows a cubic Bezier in (time, value). With `d` the time between the keys:

```text
P0 = (t0, v0)
P1 = (t0 + d * OutTanLen0,  v0 + d * OutTanLen0 * OutTanVal0)
P2 = (t1 - d * InTanLen1,   v1 + d * InTanLen1  * InTanVal1)
P3 = (t1, v1)
```

- `OutTanVal` is the slope leaving the key, in value per second. **`InTanVal` is minus the slope arriving.**
  `...Len` is a share of the segment; stock files use 0.3333.
- **For a smooth move through a key with slope `s`:**
  `InTanVal="-s" InTanLen="0.3333" OutTanVal="s" OutTanLen="0.3333"`, with `s` = (next value - previous value) /
  (next time - previous time). First and last keys: slope 0 eases in and out.
- **Without tangent numbers a segment is a straight line.** An orbit made of plain keys is a polygon, and you see
  it wobble.
- `InTanType` and `OutTanType` are `user`, `fast`, `slow`, `step`, `smooth` or `flat`. **Only `step` on the earlier
  key's `OutTanType` does anything:** it holds the value until the next key. The others are notes from the
  developers' editor; the shape is in the numbers. A step on an `InTanType` does nothing.
- A negative length drops that tangent.

The solver halves the parameter ten times and finishes with a straight-line step, all in single precision. Copy
that if your tool has to match the game exactly (`game+0x1256BB0`).

### The rules round the curve

| Case | What happens |
|---|---|
| Keys out of time order | sorted on load. `timeOffset` on the track is added to every key's time |
| Two keys at one time | the track arrives at the first and leaves from the second: a jump |
| At a key's exact time | that key, and the segment after it (offline only) |
| Before the first key | a curve holds the first value; a bool or string writes nothing, so the attribute stands (the bool and string half offline only) |
| After the last key | the last value stays |
| Angles | the short way round: 3.0 to -3.0 passes through 180 degrees, not through 0 |
| Positions | worked out relative to the earlier key, so they stay smooth far from the world's origin |
| Events | every key since the last frame fires once, in order. One at 0 fires on the first frame after 0 (offline only) |

### Looping timelines

With `looping="true"` the time wraps to the start at the duration (proven in game). Events near the wrap are broken
in the game (offline only, the evaluator run outside it):

| Events between the last frame and the end | Events just after the start | What fires |
|---|---|---|
| none | any | all of those after the start: right |
| one or more | one or more | those at the end, then only the **last** after the start |
| one or more | none | those at the end, then the game reads past the key list: most likely a crash (unconfirmed) |

Keep events out of the last 0.1 s of a looping scene, and put them at 0 instead. None of the 37 looping stock files
has one there.

## 19.7 The camera

### Cuts

`Director.CurrentCamera` is a string track that names a camera object; each key is a cut. `game:player` gives the
view back to the player's own camera, and stock files also use `game:FadedOutCam`, `game:autovista` and
`game:UICarTarget`. **Status:** proven in game.

- A cut between two cameras lands on the first frame after its key. It also resets the post effects by itself
  (offline only).
- **Nothing gives the camera back for you.** A scene that is stopped early, or ends without `game:player`, leaves
  the view on its last camera (offline only). End with that key, and reset the view yourself if you stop a scene.
- The HUD stays up. Hide it yourself ([8.5](08-hooks-ui-camera-input.md#85-hide-the-hud)).

### Aiming and roll

With a `Target`, the camera looks from its place to the target's place. Its up direction is **the up of its own
space**, so in `car:` space it leans with the car. `Roll` turns the view about its own axis, last. Target and
camera can be in different spaces. Without a `Target` the camera uses its own `Pitch`, `Yaw` and `Roll` (both ways
proven in game).

Stock cameras nearly always use a `Target` and animate the target, the place and the focal length: 2,720 of them,
and only one stock track turns a camera by `Yaw`. To move a camera along an exported path, angles are simpler.

To get angles from a direction `f` (normalized): `Yaw = atan2(f.x, f.z)`, `Pitch = asin(-f.y)`, in radians.

### Focal length and field of view

```text
vertical FOV   = 2 * atan(10.125 / FocalLength)        FocalLength in mm
horizontal FOV = 2 * atan(18 / FocalLength)            at 16:9 (a 36 mm wide frame)
FocalLength    = 10.125 / tan(vertical FOV / 2)
```

**Status:** proven in game.

| FocalLength (mm) | 10 | 18 | 24 | 35 | 50 | 85 | 135 | 200 |
|---|---|---|---|---|---|---|---|---|
| Vertical FOV | 90.7° | 58.7° | 45.7° | 32.3° | 22.9° | 13.6° | 8.6° | 5.8° |
| Horizontal FOV at 16:9 | 121.9° | 90.0° | 73.7° | 54.4° | 39.6° | 23.9° | 15.2° | 10.3° |

- **The lens limits it.** `LensName` is an entry of `Camera.zip`'s `CameraLenses.xml`, and both `FocalLength` and
  `Aperture` are held to its range, keyed values included: on `Ubber_Lens` a keyed 5 mm shows as 10 mm and 2000 mm
  as 1200 mm (proven in game). `Ubber_Lens` covers 10-1200 mm and f/0.2-40; use it unless you want a limit. The
  `Prime_...` lenses are fixed. With no `LensName`, or a name the file doesn't have, the lens is 18-400 mm and
  f/1-22 (offline only).
- **Near clip is always 0.2 m and far clip 50 km.** `NearClip` and `FarClip` are read and never used (offline
  only).
- **Aspect ratio: the game frames for 16:9.** The 10.125 is one number in the exe, not tied to the screen. With
  Azimuth's aspect setting at 21:9 on a 16:9 monitor the camera's field of view didn't change at any focal length,
  and the whole game looked stretched sideways, not wider (proven in game). A real 21:9 monitor wasn't tried.
  Compose for 16:9.
- Director Mode counts millimeters on a 24 mm *high* frame. To carry a shot over from it:
  `FocalLength = 0.84375 * mm` (proven in game).

### Blends and slow motion

**Status:** offline only.

- `BlendCamera` and `BlendAmount` mix the shot with one of **the game's** cameras, not another camera of the scene
  (stock: `Autovista`): place, focal length, focus, aperture and exposure in a straight line, the turn the short
  way. 0 is the shot, 1 the game's camera.
- `Game.GameSpeed` sets the game's speed: half speed from 3 s to 4.8 s in three stock finish scenes. **It isn't put
  back for you.** Key it back to 1.

### Hand-held shake: `PhysicsFile`

**Status:** offline only (the game's own sums run outside it; not looked at in game).

`PhysicsFile="HandHeld_Stationary_001.xml"` names a file in `Cinematics\CameraPhysics\`. 852 stock cameras use this
one; it turns the camera by up to about half a degree. The name must be whole, with `.xml`: a name that doesn't
exist gives no shake, as on a few dozen misspelt stock cameras.

The file is a list of `<Layer>`s, added up and applied after the aim. Each is noise, through an optional spring,
onto the camera's turn or place. It is the same system as the driving cameras'
([8.2](08-hooks-ui-camera-input.md#the-driving-cameras-are-data-too)).

| Attribute (default) | Meaning |
|---|---|
| `Enabled` | layer on |
| `InputType` | what drives it: speed, G-forces, suspension and so on, or `ConstantOne`. **On a camera with no car every input counts as 1** |
| `InputTakeDerivative`, `InputClampMin` (-1), `InputClampMax` (1) | use how fast the input changes; its limits |
| `InputMagAttackDecay`, `InputAttack` (1), `InputDecay` (1) | smooth the input, and how fast it rises and falls |
| `NoiseType`, `NoiseFreq` (1), `NoiseSeed` (0.5) | Perlin noise, its speed and its seed. Give two layers different seeds |
| `NoiseOutputRangeMin` (-1), `NoiseOutputRangeMax` (1) | the noise's range |
| `OutputType`, `Param.x` to `Param.w` | what it moves and how far: degrees for a `...YPROffset` |
| `Sprung`, `SpringK` (10), `SpringDPercent` (1) | put the result through a spring |

## 19.8 Focus, exposure, fade and time of day

### Depth of field

**Status:** proven in game (measured on a wall 44 m away at nine settings, within 0.25 pixels).

- **Depth of field is on in every cinematic, and a camera that doesn't say is focused 1 m away at f/2.** Everything
  past arm's length is then a blur. **Always set `FocalDistance`** (meters, to what you aim at) **and `Aperture`**.
  The middle stock camera focuses at 5.2 m at f/4. To keep a whole car sharp, f/5.6 does at 35 mm and 8.5 m; for as
  little blur as possible use f/40, the smallest opening `Ubber_Lens` has (both offline only).
- Blur radius in pixels, for a point `z` meters away along the line of sight:

```text
f = 0.012 / tan(vertical FOV / 2)              meters; 1.185 x the FocalLength
A = f / Aperture,   s = FocalDistance,   h = the picture's height in pixels
radius = 0.5 * clamp((A * (1/f - 1/z) / (1/f - 1/s) - A) * h / 0.024, -30, 30)
```

- What the screen gets is a Gaussian of 0.48 times that radius, with the radius held to 10, so **the blur stops
  growing at about 4.8 pixels**. Opening the lens further changes nothing, and the same shot looks sharper at 2160
  lines than at 1080.
- **There is no motion blur in a cinematic**, whatever `MotionBlur` says (proven in game).

How the renderer gets there is in [17.2](17-rendering.md#is-the-games-depth-of-field-on) and
[17.6](17-rendering.md#focus-and-aperture).

### Exposure, grading and fade

**Status:** offline only.

- `Director.Exposure` runs from -1 to 1 and is held there: **1 is 6 stops brighter, -1 is 2 stops darker**, in
  proportion. It adds to the exposure the game picks by itself ([17.10](17-rendering.md#exposure)). The race
  restart's intro opens at 0.7 and falls to 0 in half a second, for a flash.
- `Saturation`, `Brightness`, `Contrast` and `Sepia` go into the color matrix of
  [17.10](17-rendering.md#tone-curve-grading-vignette-and-the-colour-matrix). 0 is no change. Brightness and
  contrast are cubed first, so small values do very little.
- **The fade is `picture * (1 - FadeA) + (FadeR, FadeG, FadeB) * FadeA`, in linear light.** Half a fade to black
  still shows about three quarters of a color's brightness, so most of a fade to black seems to happen at its end.
- The fade belongs to the cinematic's cameras. Once `CurrentCamera` is `game:player` it no longer shows
  (unconfirmed).

### Time of day and weather

**Status:** offline only.

With `OverrideTimeOfDay="true"` the Director sets the clock to `TimeOfDayHours` and `TimeOfDayMinutes`. Seven stock
scenes use it: 20:25 for the arrival at the festival, 8:30 for leaving it. Whether the clock then stands still
isn't known. The weather properties follow the same pattern (`Override...`, then a value); no one has tried them.

## 19.9 Recorded cars

**Status:** proven in game for a recording of the player's drive; the rest offline only, except where marked.

Two elements put a car in a scene:

| Element | What it does |
|---|---|
| `CarProxy` | stands a car at the object's place, or leaves it where it is, and works its handbrake, steering, lights, driver and animations |
| `CarRecording` | drives a car along a `.fcx` recording |

```xml
<CarRecording carid="player1" RecordingFile="my_drive.fcx" StartTime="0.0" IgnoreHeightDifferences="true"
    NoCarPositioning="false" ClearSystemUseFlag="true" ShowDriver="true" UseLOD0="true" UseAutoVistaMode="false"
    BrakeTorque="0.05" UseAssists="false" name="Car"
    PosX="..." PosY="..." PosZ="..." Pitch="0.0" Roll="0.0" Yaw="0.0" />
...
<Track path="SceneRoot.Car.IsPlaying">
  <Key time="0.0" value="true" />
  <Key time="21.0" value="false" />
</Track>
```

- `RecordingFile` is a name in `Cinematics\CarRecordings\`. Give `PosX/Y/Z` the recording's first position.
- **`IsPlaying` starts it.** Put `StartTime` at the same time: they agree in 840 of the 841 stock recordings, and
  which one wins when they don't isn't known. Key it to false about a second after the last sample: that ended
  cleanly in game.
- A mod's own recording has been seen to drive the player's car (`player1`) only. The `.fcx` layout, and the ghost
  packet that stops the car ramming traffic, are in [10.18](10-file-formats.md#fcx-car-recording-version-2); what
  the game does to the car meanwhile is in [7.3](07-hooks-races-cars.md#driving-a-car-from-a-recording).

### Relative and absolute recordings

170 stock recordings are relative and 29 absolute (the header's relative flag).

- An **absolute** one holds world positions.
- A **relative** one is driven in the object's own frame, so one drive up to the grid serves every race: 321 of the
  354 cars that roll up in the stock race intros stop within 2 m of their own `start_location` (offline only; the
  other 33 are set further back in their files). Its keyframe stands at the origin and the first update doesn't, so
  leave the keyframe out when you draw the path.

### Where the car is between samples

**Status:** proven in game (2,380 frames of a played recording).

The game doesn't slide the car along a curve: it **simulates** the car and has it chase the samples. The line it
chases is a uniform Catmull-Rom curve through them (each sample's slope taken from its two neighbors). With samples
0.2 s apart the car stays within 28 mm of that curve typically and 76 mm at worst; what is left is the body on its
springs, which sinks up to 69 mm and leans into hard corners. Frame tight shots with that much room, and use that
curve, not straight lines, when a tool places a camera beside a recorded car.

### Placing and heights: `NoCarPositioning`, `IgnoreHeightDifferences`

**Status:** offline only.

- With `NoCarPositioning="false"` the car is moved to its object's place and its speed set to zero. With `true` it
  stays where the game had it, which is what you want for a `CarProxy` that only works the handbrake or the driver.
- `IgnoreHeightDifferences="true"` (828 of 829 stock uses) most likely means the recording steers the car over the
  ground and its wheels decide the height (unconfirmed). Recorded heights of relative recordings don't fit most
  roads exactly: they drift by 0.35 m or more within one drive in half of the stock cases.
- At the start of a recording the car is placed twice, the second time snapped to the road, if `NoCarPositioning`
  is false and the recording is relative or ignores heights.

## 19.10 Animated people and props

**Status:** offline only.

An `AnimatedModel` is a model and a clip:

- **`ModelID` is not a file name.** It is the `FORZA_ObjectID` of an object in the track's `extras\Anthem.track`
  that has `FORZA_IsAnimatedCinematicsModel="1"`. That object's GUID is an `<Instance>` in `AssetManifest.xml`
  ([10.5](10-file-formats.md#assetmanifestxml)), under the model it draws. The mainland lists 96 such models.
- The model is GeoChunk entry `0x04000000 | number` and its Granny skeleton `0x07000000 | number`, with the same
  model number ([key types](10-file-formats.md#packed-resource-keys)). People are built at five times their size
  and scaled by 0.2 through the skeleton's initial placement, so a viewer that skips it shows giants.
- **`AnimPath`** such as `Cinematics\Animations\X.gr2` is `Animations\X.gr2` in `Cinematics.zip`. A bone with no
  track stays at rest.
- **`Time` plays the clip.** Key it from 0 to the clip's length over the time it should take. It is held to the
  clip's length, or wraps round with `Looping`. `Hide` hides the model.
- `SnapToGround` puts it on the road. The people on the podiums do without it.
- 390 of the 2,526 stock uses name a clip that isn't in the zip, and 11 a model the mainland doesn't have: more
  left-overs.

These models are only loaded with their streaming zone, so a scene with people needs the right
[`SpecificRouteID`](#streaming-zones-specificrouteid). On a world without those zones, leave people out.

## 19.11 Sounds, subtitles, messages and UI panels

**Status:** offline only.

**Sounds.** The `EventName` keys of an `AudioEvent`:

| Key value | Does |
|---|---|
| `Play:<event>[:autostop][:sync][:localised]` | starts an FMOD event, written as its path without `event:` (`/Master/Cutscenes/Race/...`), as in `MasterBank.strings.bank` |
| `Stop:<event>` | stops it |
| `Snapshot:<name>:On` or `:Off`, `[:autostop]` | a mixer setting of `media\audio\AudioSnapshotInfo.xml` |

Two keys at one time are fine: a sound and its mixer setting. 66 stock keys name a sound that isn't in the game, so
check a name before you copy it.

**Subtitles.** An `AudioEvent`'s `SubtitleFile` names a file in `Cinematics\Subtitles\`. The game looks for
`<name>_<language>.xml`, then for `<name>.xml`, which is English in the stock files. The languages are BR, CHT, DE,
ES, FR, GB, IT, JP, MX, PL and RU. Keys hold the words themselves, not string ids; an empty value takes the line
down:

```xml
<SubtitlesTrack>
  <Key time="1.0" value="Welcome to the festival." />
  <Key time="3.5" value="" />
</SubtitlesTrack>
```

**Messages.** A `BroadcastEvent`'s `EventName` keys tell the rest of the game something. The stock files send 57
different ones. The useful ones to know:

| Message | Effect |
|---|---|
| `PreRaceRollupLoopStarted` | the race flow waits for this before it shows the starting grid |
| `PlayVO:<trigger>` | speaks a line of `media\audio\vo\DialogueScript.xml` |
| `show_go_hud`, `trigger_startlight_sequence` | part of the countdown (by name) |
| `RumbleEnableActive` and the other `Rumble...` | the controller's rumble |
| `StartForceShowLabels`, `StopForceShowLabels` | the cars' name labels |

**If you edit a scene the game's flow waits on, keep its messages, bookmarks and loops.**

**UI panels.** A `UIPanel` shows `Scenes\Anthem\A_<UIScene>.xaml` of `UI.zip` standing in the world. Each `UIEvent`
key fires the page's `<local:EventFireTrigger Event="...">`. A panel that faces the camera has the camera's own
right, up and forward; stock panels stand 1 to 7.6 m in front of it, 4.1 m in the middle.

## 19.12 How the game starts a cinematic

**Status:** offline only, except where marked.

A cinematic is played by a **`CutsceneComponent`** on an entity, and the component is driven by a **stateflow
script** ([4.7](04-game-data.md#stateflowzip-which-page-opens-when)). The entity files in `media\EntityModel.zip`
say which file each component plays; the scripts in `media\stateflow.zip` say when.

### The component

| Property | Offset | Meaning |
|---|---|---|
| `FileName` | `+0x130` | the file, relative to `Cinematics\Global\`, with `.xml` |
| `FullyPathed` | `+0x168` | take `FileName` as a whole path |
| `RouteId` | `+0x188` | if set, `Global\RouteSpecific\<route>\` is tried first |
| `CarMediaName` | `+0x1C0` | if set, a file for that car is tried first |
| `InGame` | `+0x290` | 1: runs on game time; 0: on real time |
| | `+0x300` | the loaded scene, null until it is asked for |
| | `+0x314` | stage: 0 nothing loaded, 1 the `.req` cars, 2 starting, 3 loading, 4 done |
| | `+0x338`, `+0x358` | the path in use, and its `.req` |

**`InGame` decides the clock.** On game time the scene follows the game's speed and freezes in the pause menu
(proven in game) and while a rewind or replay is watched. On real time it runs on. The stock in-game scenes use 1.

### The script steps

| Step in a script | What it does |
|---|---|
| `LoadCutscene`, then `WaitForCutsceneLoaded`, `WaitForCutsceneCinematicReady` | load, and wait until everything it names is there |
| `PlayCutscene`, then `WaitForCutscene` | play, and wait for the end |
| `StopCutscene`, `UnloadCutscene` | stop; let go of it |
| `ResetCameraToPlayer` | the view back to the player |
| `JumpToCutsceneBookmark`, `SetCutsceneLooping`, `IsCutsceneLoaded`, `ChangeCutsceneBasedOnCarDriveSide`, `EnableCutsceneRenderMode` | as named |

The ready-made states for these are in `global.xml`. The order a stock scene uses: take control of the car away,
hide the HUD, load, wait, play, wait for the end, reset the camera, unload, give control back.
`cutscene_testing.xml` holds a complete one, `load_and_play_cutscene`, that nothing in the game calls: a good
pattern to copy.

### Waits that never end

None of the wait steps has a time limit:

| What the script waits for | When it waits forever |
|---|---|
| `WaitForCutsceneLoaded`, `WaitForCutsceneCinematicReady` | a `SpecificRouteID` the world doesn't have (the consequence proven in game); a file that failed to load |
| `WaitForCutsceneCinematicReady` | no cutscene component was found |
| `WaitForCutscene` | **a looping timeline**: its time never passes the end. Stock scripts turn looping off first (`global.set_cutscene_looping`) |

- For a time limit in data, give one state both the wait and a `WaitForTime`, each with its own exit, and skip the
  play step after a timeout. `ui_screens.network_placeholder_event_flyer` is the stock pattern.
- `LoadCutscene` looks its component up **once**. If the script loaded the entity group that holds it a moment
  before, it may not be there yet: an entity group that replaces one with the same id arrives up to two frames
  later. Loop on `global.does_entity_exist` and `global.wait_for_next_frame` first.

### Race scenes, and the files they play

| Moment | File | Notes |
|---|---|---|
| Driving up to an event | `Global\RaceActivation.xml` | 3.3 s |
| Race intro: the cars roll up to the grid | `PreRace_Intro_Complete.xml` | 112 copies, one in `Global\` and most races with their own in `RouteSpecific\<route>\` |
| The same after a restart | `Global\prerace_intro_SHORT.xml` | **the only copy, for every race**. Camera on the front bumper; sends `PreRaceRollupLoopStarted` at 6.66 s, then loops on its last moment while the grid menu is up |
| Countdown | `Global\prerace_countdown_01.xml` | anchored to the player's car |
| Finish line | `PostRace_Finishline_Complete.xml`, or `..._Fallback.xml` when the map has no finish object | |
| Rewards, podium | `PostRace_Rewards_Complete_01.xml`, `PostRace_Rewards_Championship_01.xml` | cars at `end_position_000` on; needs its streaming zone ([7.9](07-hooks-races-cars.md#79-the-post-race-rewards-scene)) |
| Fast travel | `Global\fasttravel_camera_01.xml` | 3.5 s |

Since a race's own copy wins, a changed `Global\PreRace_Intro_Complete.xml` isn't what most races play.

## 19.13 Replace a stock cinematic without a mod

**Status:** proven in game: a changed `prerace_intro_SHORT.xml` in `mediaoverride` played round the player's car on
a race restart, with no mod involved.

1. Take the stock file out of `Cinematics.zip` and keep its name. `prerace_intro_SHORT.xml` is the one to start
   with: one camera, one copy, and you see it by restarting any race.
2. Change only the picture: remove the stock cameras and the `TargetObject`s only they used, put yours in the same
   place in the scene, and replace the `Director`'s `CurrentCamera` track (and `BlendCamera` and `BlendAmount`).
3. **Leave the rest:** car proxies, sounds, panels, `BroadcastEvent` keys, `Bookmarks` and `Loops`. The race flow
   waits for some of them.
4. If yours is longer, move the events, bookmarks and loops later by the difference and raise `duration` to match,
   so what the game waits for at the end still comes at the end.
5. Use `car:player1:...` spaces. The scene then works at every race.
6. Save it as `mediaoverride\Cinematics\Global\prerace_intro_SHORT.xml`. Something has to mount `mediaoverride`:
   Extra Options with `EnableMediaOverrides=1`, or the platform
   ([4.4](04-game-data.md#44-override-folders-and-zipmanifestxml)). A platform mod uses
   `set_file(mod, "Cinematics/Global/prerace_intro_SHORT.xml", ...)` instead.

To change one race only, put the file in `Cinematics\Global\RouteSpecific\<route>\`. Files are looked up when a
scene loads, but **a file that didn't exist when the game started is never found**, so put new files there before
you start it.

## 19.14 Play one from a mod

The game has an entity for this: `global/cinematic_test_scene`, there in free roam with an empty
`CutsceneComponent`. Finding it, the calls and their addresses are in
[8.2](08-hooks-ui-camera-input.md#playing-the-games-cinematic-engine--cutscenecomponent-game0x4dbfa0), and Director
Mode is open-source code that does it. The order, all on the game thread, one step a frame:

1. In `fh2mod_init`, `set_file(mod, "Cinematics/Global/MyMod/shot.xml", ...)`, and any recording as
   `Cinematics/CarRecordings/my_drive.fcx`. Serve **every** name you will ever need here. You may rewrite a served
   file later: the next Load after an Unload reads it afresh (proven in game).
2. Find the component again each frame. Travel and races rebuild the world, and the old pointer is then dead.
3. If `IsUnloaded`, check the file with `CFileSys::Exists`, then set `FileName` to `MyMod\shot.xml`, `FullyPathed`
   to 0 and `InGame` to 1. `SetFileName` frees the string you pass, so it must come from the game's allocator;
   assigning into the field with `game+0x22C300` `(string, text, length)` avoids that.
4. `Load(component, 0x60000)`. Wait for `IsCinematicReady`. A small file takes 0.02 to 0.03 s.
5. `Play`. The scene has the camera within about a frame.
6. When `IsFinished`, `Stop`, give the camera back if it isn't the player's, and `Unload`. The scene stops itself
   at its end, but doesn't unload.

- **Until the scene is ready, call only `IsUnloaded`, `IsReady`, `IsCinematicReady`, `GetTime`, `Stop` and
  `Unload`.** `Play`, `IsPlaying`, `IsFinished` and `GetCinematic` before the scene is ready stall the game while
  the file loads, or read a null pointer (offline only; the `Play` crash is known in game).
- The car can still be driven while a scene with no recording plays (proven in game). Take control away if you
  don't want that ([8.7](08-hooks-ui-camera-input.md#release-taken-controls--game0x10768d0-platform-owned)).
- Don't ship a `.req` with your scene without testing rewind: loading one can wipe the rewind buffer and leave it
  stopped (offline only, `game+0x4DAB1E`).

## 19.15 The game's opening

**Status:** offline only: read from the scripts and the exe, nothing here was run.

The opening (the "Initial Experience") shows how scenes, films and driving fit together. It isn't built into the
exe. It is a script, `stateflow.zip`'s `free_roam_start_ie.xml`, and its objects, `EntityModel.zip`'s
`initial_experience.xml`. Each step is a ready-made behavior; their order, places, cars, songs, times and texts are
data.

| # | What the player sees | Made with |
|---|---|---|
| 1 | The ferry film | `IE_opening.bk2`, with its own subtitle lines. The ferry cinematics in the zip aren't played |
| 2 | Cars roll off at the pier | `Global\IE\IE_PierSequence_02.xml` |
| 3 | The drive to the festival | a set car (2164) on route 11000, a chosen song, festival cars on the road, the clock going from 2 pm to 8:45 pm with the distance driven |
| 4 | The arrival, the festival film, the first car | a trigger plane at `ie_festival_arrive`, two cinematics, `Festival_Montage.bk2`, the car choice |
| 5 | Radio, morning, the first race | later states of the same script |

**Which script runs** is decided at start-up by `boot.xml` and `FreeRoamSetupComponent::Added` (`game+0x55B830`),
from a stage number in the save:

| Stage | Script state |
|---|---|
| 0 | `free_roam_start_ie.root` |
| 1 | `root_post_autoshow_pre_radio` |
| 2 | `root_post_radio_pre_heats` |
| 3 | `root_post_heats_pre_road_trip` |
| 4 | none: the normal free-roam start |

`AdvanceIE` only counts up, and the `skipie` switch only skips. Nothing found starts the opening again on a
finished save. Don't jump into `free_roam_start_ie.root` from a script of your own: it hands out a first car, locks
features and saves.

**Storm Island's opening is the one to copy** for a world of your own (`free_roam_start_ie_island.xml` and
`entities_initial_experience_island.xml`). It starts from the travel, not from the career: a film, a set car
(2145), a three-second rolling start (`Global\Island\IE_rolling_start_01.xml`: one camera and three recorded cars,
after which the player takes over at speed), a 2.5 mile guided drive on route 2646, and a short arrival scene. It
warns the player 330 ft off the route and puts them back on the nearest road at 575 ft.

- **Write a cut-down script of your own; don't call the stock `setup_free_roam`.** `SwitchOnActiveTrack` knows the
  island and calls everything else the mainland, so it would load mainland traffic on your world.
- The guide line, the put-back and anything that goes by distance driven most likely need roads in the world's
  `.nav` (unconfirmed).
- The opening's files are also the best place to see a cinematic handed over to the player at speed.

## 19.16 What goes wrong

| What you see | Cause | Do this | Status |
|---|---|---|---|
| Crash at `game+0x107FC92`, reading address 8 | a cinematic that held the player's car in a recording was unloaded and another loaded in the next frame | never unload and reload a car-holding scene frame to frame. Keep one scene and let it run on with `Cinematic::SetSpeed` (`game+0x17482D0`). Whether a pause in between is enough isn't known | proven in game |
| `SetTime` is ignored and the camera stays on its first frame | **speed 0 doesn't hold a time**: the game doesn't work out the camera at speed 0, though `GetTime` reports your time | don't pause a scene by its speed to check one frame. Play it at speed 1, and make a still from two equal keys | proven in game |
| Everything but the nearest meter is blurred | no `FocalDistance` | set it, and `Aperture` | proven in game |
| The camera moves in straight lines with corners | keys without tangents | [19.6](#tangents) | proven in game |
| A track does nothing | its path isn't exact, or the object is inside a group | write the whole path from the Scene | proven in game |
| The scene never starts; the race sits there | a `SpecificRouteID` this world doesn't have | `SpecificRouteID=""` and no people | proven in game |
| The script never gets past the scene | the timeline loops | `looping="false"`, or turn looping off in the script | offline only |
| The scene plays in the wrong place | a `route:` name that isn't on the route gives the last place found | check the spelling and the case | offline only |
| The view stays on the cinematic's camera | stopped early, or no `game:player` key | reset the view ([8.2](08-hooks-ui-camera-input.md#playing-the-games-cinematic-engine--cutscenecomponent-game0x4dbfa0)) | offline only |
| The game runs slow after the scene | `GameSpeed` isn't put back | key it to 1 before the end, and set it yourself if you stop early | proven in game |
| The file isn't found although it is there | it was created after the game started | have it there from the start | proven in game |
| The load fails | a missing or unreadable file. Two readings of the code disagree: a crash, or waits that never end | check `CFileSys::Exists` before every Load | unconfirmed |
| The recorded car rams traffic | no ghost packet | [10.18](10-file-formats.md#fcx-car-recording-version-2) | proven in game |
| The car sits a few inches off in a tight shot | recorded cars are simulated, and `root` isn't the car's position | [19.5](#on-a-car-car), [19.9](#where-the-car-is-between-samples) | proven in game |
| An event on a looping scene doesn't fire, or the game crashes at the wrap | events in the last frames of the loop | [19.6](#looping-timelines) | offline only |

## 19.17 Master address table

The `CutsceneComponent` calls (Load, Play, Stop and the rest) are in the table of
[8.2](08-hooks-ui-camera-input.md#playing-the-games-cinematic-engine--cutscenecomponent-game0x4dbfa0). These are
all functions; none needs a hook for anything in this chapter.

| RVA | Full address | What | Status |
|---|---|---|---|
| `game+0x174E110` | `0x14174E110` | `Cinematic::Load`, then the scene tree (`game+0x174F490`), timeline (`game+0x174ED70`), track (`game+0x174E610`), key (`game+0x174F330`) and loop (`game+0x174E250`) readers | offline only |
| `game+0x12038D0` | `0x1412038D0` | XML: skips whitespace, declarations and comments | offline only |
| `game+0x126DC20` | `0x14126DC20` | lower-casing name hash for elements and properties | offline only |
| `game+0x126E0D0` | `0x14126E0D0` | case-sensitive name hash, for route places and object ids | offline only |
| `game+0x11F2020` | `0x1411F2020` | reads a bool | offline only |
| `game+0x1741480` | `0x141741480` | finds an object by its path from the Scene | offline only |
| `game+0x125A120` | `0x14125A120` | reads one key's attributes | offline only |
| `game+0x1256BB0` | `0x141256BB0` | **the key solver**: `(left key, right key, time)`. Key: `+0` time, `+4` value, `+8` in type, `+0xC` in value, `+0x10` in length, `+0x14` out type, `+0x18` out value, `+0x1C` out length | proven in game |
| `game+0x1752450` | `0x141752450` | picks each track's keys and fires events | offline only |
| `game+0x1752340` | `0x141752340` | timeline step: adds the time, wraps a loop | offline only |
| `game+0x1751EE0` | `0x141751EE0` | `Cinematic::Update` | offline only |
| `game+0x17482D0` | `0x1417482D0` | `Cinematic::SetSpeed` | proven in game |
| `game+0x1741180` | `0x141741180` | `Cinematic::Start`; `Play` calls it after Rewind, SetTime 0 and SetSpeed 1 | offline only |
| `game+0x1751380` | `0x141751380` | `Cinematic::Rewind`: what the scene does to itself at its end | offline only |
| `game+0x17468F0` | `0x1417468F0` | ready: every object and every zone of `SpecificRouteID` | offline only |
| `game+0x17467D0` | `0x1417467D0` | finished: the time is past the duration | offline only |
| `game+0x174A4C0` | `0x14174A4C0` | reads `space=` | offline only |
| `game+0x17508F0` | `0x1417508F0` | finds a `route:` place | offline only |
| `game+0x17509D0` | `0x1417509D0` | finds a `track:` place | offline only |
| `game+0x17506F0` | `0x1417506F0` | finds an `object:` place | offline only |
| `game+0xF9AEA0` | `0x140F9AEA0` | works out `dynamic:CarStartPos` | offline only |
| `game+0x10DD8C0` | `0x1410DD8C0` | loads a route's `.nt` file | offline only |
| `game+0x10DC710` | `0x1410DC710` | gives every gameplay object its `LOC_Origin` | offline only |
| `game+0x4D93A0` | `0x1404D93A0` | fills in `{PlayerGridPosition}` | offline only |
| `game+0x4D6610` | `0x1404D6610` | fills in `{ObjectId}` and the other names in braces | offline only |
| `game+0x1741F10` | `0x141741F10` | an object's local matrix (pivot, scale, rotation, place) | offline only |
| `game+0x1743290` | `0x141743290` | the camera's world matrix: target, up, roll | offline only |
| `game+0x1736860` | `0x141736860` | `CinematicCamera` constructor: the defaults of 19.8 | offline only |
| `game+0x173C7F0` | `0x14173C7F0` | writes the cinematic's camera into the game's camera | offline only |
| `game+0x173C910` | `0x14173C910` | holds focal length and aperture to the lens | offline only |
| `game+0x1034170` | `0x141034170` | focal length to field of view | offline only |
| `game+0x1034290` | `0x141034290` | finds a lens by name; the built-in one is at `game+0x2E77630` | offline only |
| `game+0x173AAB0` | `0x14173AAB0` | the Director puts its camera into the game's camera list, as `cutscene_camera_01` and `_02` in turn | offline only |
| `game+0x173D9E0` | `0x14173D9E0` | the Director's blend | offline only |
| `game+0x1743880` | `0x141743880` | puts the shake on a shot | offline only |
| `game+0x103E720` | `0x14103E720` | adds up the shake layers | offline only |
| `game+0x10CCEE0` | `0x1410CCEE0` | the depth of field pass | proven in game |
| `game+0x1166C40` | `0x141166C40` | turns `Director.Exposure` into stops | offline only |
| `game+0x4DA6B0` | `0x1404DA6B0` | reads a `.req` car list | offline only |
| `game+0x174D9A0` | `0x14174D9A0` | moves a cinematic's car to a place, with or without the ground snap | offline only |
| `game+0x1748390` | `0x141748390` | starts a car recording | proven in game |
| `game+0x1751770` | `0x141751770` | stops a car recording | offline only |
| `game+0x26CEF0` | `0x14026CEF0` | builds the 21-byte car position packet; the packer is `game+0x1047CD0` | offline only |
| `game+0xEBA7D0` | `0x140EBA7D0` | finds a subtitle file | offline only |
| `game+0x17441D0` | `0x1417441D0` | reads an `AudioEvent` key | offline only |
| `game+0x978BC0` | `0x140978BC0` | `WaitForCutscene`, each frame | offline only |
| `game+0x978DA0` | `0x140978DA0` | `WaitForCutsceneLoaded`, each frame | offline only |
| `game+0x978D10` | `0x140978D10` | `WaitForCutsceneCinematicReady`, each frame ([7.9](07-hooks-races-cars.md#waitforcutscenecinematicready-per-frame-test--game0x978d10)) | offline only |
| `game+0x55B830` | `0x14055B830` | `FreeRoamSetupComponent::Added`: picks the opening's script | offline only |
| `game+0xA61930` | `0x140A61930` | `AdvanceIE`: counts the opening's stage up | offline only

Objects while a scene plays:
 |
| Object | Offset | What |
|---|---|---|
| `Cinematic` | `+0xD0` | speed |
| Its timeline | `+0x48`, `+0x50`, `+0x54` | duration, last frame's time, time now |
| | `+0x5C`, `+0x64` | speed, looping |
| 3D object | `+0x130` | `PosX/Y/Z` (doubles); `+0x150` pitch, yaw, roll; `+0x160` scale; `+0x170` pivot |
| `CinematicCamera` | `+0x260`, `+0x264`, `+0x268` | `FocalDistance`, `FocalLength`, `Aperture` |
| `CinematicGameCamera` (vtable `game+0x2F3BAD0`) | `+0x1E8` | focal length in mm |
| | `+0x1F4`, `+0x1F8` | near and far clip, 0.2 and 50,000 |
| | `+0x230` | the fade color (four floats) |
| | `+0x240`, `+0x244` | focus distance, f-number |
| Car recording (vtable `game+0x2F3B1B8`) | `+0x3C3` | `NoCarPositioning` |
| | `+0x420`, `+0x424`, `+0x425` | `StartTime`, `IsPlaying`, `IgnoreHeightDifferences` |

## 19.18 Open questions

- **Places:** what `{BucketListLocation}` stands for, and which cameras a `camera:` space can name.
- **`persist` and `colourIndex`** in a `.req`, and whether a car pack's car can be named in one.
- **The sound words** `autostop`, `sync` and `localised`, and what most of the 57 broadcast messages do.
- **What a recorded car feeds the shake layers.** It matters only for the two `HandHeld_Onboard` files.
- **How heights are followed** in a recording with `IgnoreHeightDifferences`.
- **Which of `StartTime` and the `IsPlaying` key wins** when they differ.
- **A true ultrawide monitor:** whether anything is drawn wider than 16:9.
- **The Director's weather properties,** and whether the clock stands still under `OverrideTimeOfDay`.
