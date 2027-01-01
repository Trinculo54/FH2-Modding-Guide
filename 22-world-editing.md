# 22. Editing the map and building your own

This chapter is for two jobs: changing the game's own map (hide, move, swap or add an object, put a new picture on
a wall, recolor the street lights) and building a map of your own that loads, streams and can be raced on. The file
formats are in [chapter 10](10-file-formats.md), and hooks for breakable objects, collision queries and travel
between worlds are in [chapter 6](06-hooks-world.md); this chapter says how the pieces fit together and what goes
wrong.

Every claim carries one of three marks. **Proven in game** means it was seen working in the running game. **Offline
only** means it was read from the exe or the shipped files and never tried. **Unconfirmed** means a good guess.
Addresses are for the one supported build; byte-check each one before you hook it
([5.4](05-hooking.md#54-byte-checks)).

## Contents

- [22.1 What do you want to do?](#221-what-do-you-want-to-do)
- [22.2 What a track is made of, and who reads each file](#222-what-a-track-is-made-of-and-who-reads-each-file)
- [22.3 Objects, levels, collision pieces and zones](#223-objects-levels-collision-pieces-and-zones)
- [22.4 Hide or move an object](#224-hide-or-move-an-object)
- [22.5 Swap a model](#225-swap-a-model)
- [22.6 Add new copies of an object](#226-add-new-copies-of-an-object)
- [22.7 Map textures, and why new ones go black](#227-map-textures-and-why-new-ones-go-black)
- [22.8 Collision templates](#228-collision-templates)
- [22.9 Night lights](#229-night-lights)
- [22.10 The least a map of your own needs](#2210-the-least-a-map-of-your-own-needs)
- [22.11 Streaming rules and the lost-picture fault](#2211-streaming-rules-and-the-lost-picture-fault)
- [22.12 Ground, roads, grass and surfaces](#2212-ground-roads-grass-and-surfaces)
- [22.13 Map edge, races, AI, traffic and the minimap](#2213-map-edge-races-ai-traffic-and-the-minimap)
- [22.14 Master table of addresses](#2214-master-table-of-addresses)
- [22.15 Open questions](#2215-open-questions)

## 22.1 What do you want to do?

| I want to | How | Code needed | Status | Section |
|---|---|---|---|---|
| Hide or move an object for a moment | call the game's own hide and move functions | yes | proven in game | [22.4](#224-hide-or-move-an-object) |
| Hide or move it for good, collision included | edit the map's tables while it loads | yes | proven in game | [22.4](#224-hide-or-move-an-object) |
| Make an object look different | a `.pvspatch` file and a model in `patch_bin` | one byte patch | proven in game | [22.5](#225-swap-a-model) |
| Put a new object on the map | add rows to the tables and to each zone | yes | offline only | [22.6](#226-add-new-copies-of-an-object) |
| Put a new picture on a wall | the texture hooks | yes | proven in game | [22.7](#227-map-textures-and-why-new-ones-go-black) |
| Change a picture the map already has | replace it in its GeoChunks | no | see chapter 10 | [10.8](10-file-formats.md#108-textures-swatchbin) |
| Recolor or dim the night lights | one loose file, `Lights_Presets.lightdb` | no | proven in game | [22.9](#229-night-lights) |
| Make objects breakable | the breakables system | yes | proven in game | [6.4](06-hooks-world.md#64-make-objects-breakable-procedurals-trees-fences-and-props) |
| Build a whole map | your own track folder and database rows | a loader | proven in game | [22.10](#2210-the-least-a-map-of-your-own-needs) |
| Race on it | route files and rows | small hooks | proven in game | [22.13](#2213-map-edge-races-ai-traffic-and-the-minimap) |

Files made from the game's own (an edited `.pvs`, a swapped model, a changed light file) are game data. Ship the
code that makes the change on the player's PC, not the result.

## 22.2 What a track is made of, and who reads each file

A track is a folder, `media\Tracks\<T>\`. What each file holds is in
[10.5](10-file-formats.md#105-what-a-track-folder-holds). The table below says which function asks for it, which is
where to look or log when yours doesn't load. **Offline only** (each path string was followed to the code that uses
it).

| File | Read by | Notes |
|---|---|---|
| `Ribbon_00\<T>_00.pvs` | track load `game+0x133DE30`, `FileDepotTrackPresentation::vf0` `game+0x1330720` | the root: placements, collision pieces, model and texture records |
| `Ribbon_00\<T>_00.pvspatch`, `patch_bin\` | `game+0x133DE30`, reader `game+0x114CCF0` | optional; the patch file is only looked for when `patch_bin` exists. Nothing ships one |
| `Ribbon_00\<T>out_00.hex` | `game+0x13394E0` | which zone covers which place |
| `Ribbon_00\ChunkAssign.dat`, `ChunkMap%d`, `GeoChunk%d` | streaming `game+0x133C740` | the streamed world |
| `PVSZLookup.dat` | `game+0x13366A0` | where each zone is; also sizes the track's tables |
| `bin.zip` | `game+0x292CA0` | always-loaded materials, shaders and small textures |
| `InstanceTemplates\` (`.plib`) | `game+0x186BDF0` | trees, bushes, fences, grass: `objects\*.plib` first, then `placement\*.plib` |
| `Lights_Models`, `_Presets`, `_Routes`, `_GameplayIDs`, `_PVSModelInstanceData` | `StreamedLightsManager::vf0` `game+0x1130C40`, five files by `game+0x1139FC0` | [22.9](#229-night-lights) |
| `Lights_Animated_Presets` | `game+0x119E600` | |
| `tdaosettings.bin` | `game+0x1137E20` | top-down shading map settings |
| `colorgradinglookup%02d.dds` | `game+0x1336C20` | |
| `TrackSettings*.xml` | `game+0x1330AC0` | the mainland's is always read first |
| `PhysicsDefinitions.bin` | `game+0x2D3320` | breakables |
| `CollObjs.xml`, `TrackSegCams`, `PreRaceCams` | declared at `game+0x2D8710` | `CollObjs.xml` is named in this list but never parsed; an empty one does |
| `GameObjs.xml` | `game+0x551510` | |
| `Locators.xml` | `game+0x10D0310`, `game+0x10DDDE0` | start points |
| `.nav` | `game+0x5DCFE0` | road graph, also drawn as the minimap |
| `.oww` | `game+0x407390` | AI lane tiles |
| `AITracks\Route%d.owt` | `game+0x720C70` | a race's AI line |
| `trackroutes\Route%d.nt` | `game+0x5E77C0`, `game+0x5E7E00`, `game+0x10DD8C0` | grid, checkpoints, finish |
| `TriggerZones\*.tz` | `game+0x3FB700` and others | |
| `ParticleInstances*.particlebin` | `game+0x1287E40`, `game+0x128A5A0` | placed effects |
| `.crowd` | `game+0x1394790` | |

**In the folder but never named in the exe:** `Lights_AllModelInstances`, `Lights_GuidToModelInstanceID`,
`Lights_ModelPathToModelID`, `Lights_PresetsIntermediateData`, `Lights_PointLightPresets`,
`Lights_SpotLightPresets`, `PVSSamplePoints.bin`, `anthem_00.imap`, `Anthem_ribbon00.sh`, `BuildSettingsInfo.txt`,
`buildNumber.txt` and `tdaosettings.txt`. They look like leftovers from the tool chain, and editing them should do
nothing. A wildcard open is not ruled out.

**Useful for finding things:** `extras\Anthem.track` is an 18 MB XML list of 30,015 objects, each with its name,
source file, 4x4 matrix and draw distances, plus 1,203 effect instances. The game draws from the `.pvs`, but this
is the easiest way to learn what an object is called and where it stands. The asset manifest in `bin.zip` gives
mesh names.

## 22.3 Objects, levels, collision pieces and zones

**Offline only** unless a line says otherwise. Four ideas explain most of what follows:

1. **A placement** is one model at one place. One object you see is up to five placements, one per level of detail,
   linked to each other by small relative numbers.
2. **A collision piece** is one solid shape at one place. It is a separate list, with no link to the placements:
   hiding a wall leaves an invisible wall.
3. **A zone** is a shopping list, not a container. It says which placements, models, textures, pieces and lights
   must be loaded while the camera is in that 100 m hexagon. An object is drawn only while the camera is in a zone
   that lists it, so moving an object doesn't change from where it can be seen.
4. **The ground is ordinary models.** Terrain squares, road, verge and road markings are separate models lying on
   top of each other.

### The mainland in numbers

| | |
|---|---|
| Placements | 88,240, of 17,221 models, making 30,927 objects |
| Placements at 0,0,0 | 13,498 (terrain and other models whose vertices hold real map positions) |
| Placements with a route list | 36,821 (shown or hidden by route) |
| Collision pieces | 29,957, of which 322 have no shape |
| Pieces at 0,0,0 | 25,576 (the shape already holds map positions); 4,059 stand at a place of their own |
| Collision shapes (`.phys`) | 26,414; 312 are used more than once, one of them 548 times |
| Zones | 2,834, of which 2,796 on the 100 m hex grid |
| GeoChunks | 20 files, 26.9 GB; 342,376 records, 100,194 different ones (3.4 copies of each) |

GeoChunks 0 to 3 are four big areas, 4 holds the off-grid zones, 5 holds 11 textures, and 6 to 19 hold 1,160
ready-made steps from one zone to the next. Nothing exists only in those last ones.

Model names start with what they are: `TERR_` terrain, `pg_rom_road_` road, `DECAL` markings, `BLDG_` buildings,
`OBJ_` props, and `_LOD0` to `_LOD3` say the level. Ground models are 512 m squares named like `_x9_y-16`; the name
is not always right about where the square is, so use its box. Models with `UberLOD` materials are stand-ins for
whole towns seen from afar, and `Occluder_` materials only hide what is behind them.

`homespace02`, the garage, is the small example to learn from: 40 files, 203 zones, 1,088 placements.

### The tables in memory

The track object (`TrackPresentation11`, "TP" below) holds the root `.pvs` at `TP+0xFB10`:

| Offset | From the root | Table |
|---|---|---|
| `TP+0xFB30` | `+0x20` | zones, `0xA8` each. **Empty on the shipped tracks:** their zones stream in |
| `TP+0xFB60` | `+0x50` | textures |
| `TP+0xFB78` | `+0x68` | placements, `0x70` each |
| `TP+0xFB90` | `+0x80` | collision pieces, `0x70` each |
| `TP+0xFBA8` | `+0x98` | model records, `0x90` each |
| `TP+0xFD08` | `+0x1F8` | one list per zone: a u16 draw distance for each thing it shows |
| `TP+0xF630` | | live objects, one pointer per placement, null while not streamed in |

A placement:

| Offset | Type | What |
|---|---|---|
| `+0x10` | u32 | model number |
| `+0x18` | u64 | flags: bit 39 = hidden (`0x80` of the file's `f8`, [10.6](10-file-formats.md#106-world-layout-pvs-pvsz-cells-and-hex)), bits 50 to 53 = level of detail |
| `+0x20`, `+0x22` | 2 x u16 | links (`+0x22` is the animation binding) |
| `+0x24` | u8 | how many loaded zones list it, written by the game |
| `+0x28` | pointer | route list, or null |
| `+0x30` | 4 half floats | draw distances of the levels |
| `+0x38` | 3 floats | position |
| `+0x44` | 9 half floats | rotation times scale, three row vectors |
| `+0x58` | 4 floats | up vector and ground height; nothing was found that reads it |
| `+0x68` | 4 x i8 | steps to the object's other levels, relative to this placement's number |

A collision piece:

| Offset | Type | What |
|---|---|---|
| `+0x00` | 4x4 floats | place, with the position in the last row |
| `+0x40` | 8 floats | box: lowest x, y, z, 0, highest x, y, z, 1 |
| `+0x60` | i32 | shape number, -1 = nothing solid |
| `+0x68` | pointer | route list, or null |

A zone, `0xA8` bytes in memory:

| Offset | What |
|---|---|
| `+0x00` | model numbers, u32, sorted |
| `+0x18` | texture numbers, sorted |
| `+0x30` | for each texture, two bytes: fewest and most pieces to load, 1 to 5 |
| `+0x48` | 8-byte records `{slot, type << 24 \| id}`: shapes, lights, AI lanes, neighbor zones and more |
| `+0x60` | collision piece numbers |
| `+0x78` | the `final` list (grass cells) |
| `+0x90` | placement numbers; bit 30 = also in mirrors, bit 31 = also in the car's reflections |

**Order of a map load:** `game+0x133DE30` reads the `.pvs`, then any `.pvspatch`, and then calls `game+0x13366A0`
(the call at `game+0x133E9DF`), which makes room for everything from the tables' sizes. No object exists before
that call. After it, the game reads a placement's flags (`game+0x137BD50`) and place (`game+0x137A2F0`), and a
piece (`game+0x132D540`), from the tables again each time they stream in. That is why an edit made there lasts.

### Level of detail

- The game measures from the camera to the nearest point of the model's turned box (`game+0x1138F60`) and picks the
  level from the four distances. Past the last one the object isn't drawn.
- Common sets of distances are 100/200/350/500 m, and 150/250/400 m with no end.
- 1,453 placements have no level bits. They skip the test and are always drawn while their zone is loaded.

## 22.4 Hide or move an object

### For a moment: the game's own calls

**Proven in game.** The game can hide or move one placed object itself. Both calls copy what you pass and queue the
work, so any game thread can make them.

| Call | Where | Arguments |
|---|---|---|
| `SetModelInstanceHidden` | presentation vtable slot `+0x178` (`game+0xFACE90`, work done in `game+0x134DDA0`) | `(presentation, const int* placement, bool hidden, bool with_levels)` |
| `SetModelInstanceTransform` | slot `+0x180` (`game+0xFACF30`, work done in `game+0x134DF60`) | `(presentation, const int* placement, const float* matrix)`, a 4x4 with the position in `m[12..14]`, 16-byte aligned |

The presentation to call is the pointer at `+0x10` of the world manager (`CWorldCollObjMan`, `rcx` of its update
`game+0x384C00`); its vtable is `game+0x2E6D948`. Call it from that update:

```cpp
using HideFn = void (*)(void* self, const int* placement, bool hidden, bool with_levels);

void* pres = *reinterpret_cast<void**>(static_cast<char*>(manager) + 0x10);
void** vt = *reinterpret_cast<void***>(pres);
if (reinterpret_cast<char*>(vt) == game + 0x2E6D948)
    reinterpret_cast<HideFn>(vt[0x178 / 8])(pres, &placement, true, true);
```

What to expect:

- **Hiding** sets bit 39 in the table and in the live object, and also turns off the lights that belong to the same
  object. With `with_levels` it covers the object's other levels too.
- **Moving** writes the live object's matrix (`[TP+0xF630][placement]`, matrix at `+0x20`). It does nothing while
  the object isn't streamed in, and a move is lost when the object streams out. Send it again when it comes back,
  and move each level yourself.
- **The collision doesn't follow** in either case. See below, or hide the collision through the query hooks in
  [6.5](06-hooks-world.md#65-change-collision).
- To read the tables you need the track object. From the presentation above, the real `CPresentation` was found in
  game at `+0x20` (check for vtable `game+0x2EBC148` or `game+0x2EB7BA0`), and its `+0x38` is the track object
  (vtable `game+0x2EC30C0`).

### For good: edit the tables while the map loads

**Proven in game:** a hidden building stayed gone, and a moved truck stood at its new place, solid, also after
driving a mile away and back. (Whether the hidden building's own collision was gone was not tested.)

Hook the call at `game+0x133E9DF` and edit before you let it run:

```cpp
// game+0x133E9D4: 48 8B CE E8 04 AB FF FF 48 8B CE E8 BC 7C FF FF
static bool d_size(char* track) {
    edit_tables(track);          // placements at track+0xFB78, pieces at track+0xFB90
    return o_size(track);        // the game now sizes everything
}
g_api->hook_call(g_mod, "track load", game + 0x133E9DF, (void*)&d_size, (void**)&o_size);
```

| To | Do this |
|---|---|
| Hide an object | set bit 39 in the flags of **every** level's placement, **and** lower it 3,000 m |
| Move an object | write position (and rotation) in every level's placement |
| Remove collision | set the piece's shape number to -1 |
| Move collision | change the piece's matrix and its box |

Things that go wrong:

- **Bit 39 alone isn't enough.** The game shows objects with a route list again by itself (`game+0x1308980`,
  `game+0x1302E60`; offline only). Hence the second half: put it far under the map as well.
- **A baked piece turns about the middle of the map.** Most pieces stand at 0,0,0 and their shape holds map
  positions, so a small rotation moves it a long way. Work out the matrix from "to origin, turn, back to the new
  place", and write seven digits.
- **Finding the piece that belongs to an object is a search by position.** 3,680 pieces share place and turn with
  exactly one object. For a baked one, compare boxes; a shape can hold parts of several objects.
- **Keep what you know per track object.** At start the game loads the garage, then the mainland, then the garage
  again, and the mainland stays loaded under it. "The last map that loaded" is the wrong map. Key your notes on the
  track object (`rcx` above). This mistake made a whole test fail silently.
- **Moved far, seen from nowhere:** the object still belongs to the zones around its old place. For more than some
  tens of meters, give the new zones the object as in [22.6](#226-add-new-copies-of-an-object).
- **Lamp light stays behind** ([22.9](#229-night-lights)).
- **Breakable props aren't in this table.** Numbers from 88,240 up on the mainland are breakables; see
  [6.4](06-hooks-world.md#64-make-objects-breakable-procedurals-trees-fences-and-props).

## 22.5 Swap a model

The game can load a track model from a loose file instead of its GeoChunks. It has a patch system for this,
probably meant for console updates, that no shipped file uses. **Proven in game:** another shape with other
materials showed in place of the original, right at every distance.

### What to put where

1. `mediaoverride\Tracks\anthem\Ribbon_00\anthem_00.pvspatch`: a small file that lists the model numbers to take
   from loose files.
2. `mediaoverride\Tracks\anthem\patch_bin\anthemout.NNNNN.modelbin`: one file per model, `NNNNN` being the model
   number in five digits. A plain folder works; it needs no zip.
3. **The crash patch below**, in every install that shares the game folder.

List each level's model, or the old shape comes back at a distance.

The smallest patch file is version, an empty set, your set, and empty tables: 52 bytes plus 4 for each model.

```python
import struct
def pvspatch(models):
    models = sorted(models)
    return (struct.pack("<II", 1, 0)                         # version (not checked), nothing removed
            + struct.pack("<I", len(models))                 # models to take from patch_bin
            + struct.pack(f"<{len(models)}I", *models)
            + bytes(40))                                     # ten empty tables
```

### Why any .pvspatch crashes the stock mainland, and the fix

With a patch file in place the mainland crashes while loading, with a read of address `0x90` at `game+0x113D580`.
After applying the patch, the game merges draw distances: it goes through the root's draw distance lists, one per
zone, and reads the same zone from the root's zone table. On the shipped tracks that table is empty, because zones
stream in. No patch content avoids it. **Proven in game.**

The fix is to skip that step, which streamed tracks can't use anyway. **Proven in game:**

```cpp
// game+0x112BE17: call game+0x113D490  ->  xor eax, eax ; nop
static const unsigned char expect[5] = {0xE8, 0x74, 0x16, 0x01, 0x00};
static const unsigned char skip[5]   = {0x31, 0xC0, 0x0F, 0x1F, 0x00};
g_api->patch_bytes(g_mod, "track patch: skip the draw distance merge", game + 0x112BE17, expect, skip, 5);
g_api->enable_hooks(g_mod, nullptr);
```

Gotchas:

- Remove the `.pvspatch` when your mod is taken out or its byte check fails, or the next start crashes.
- **Collision stays the original model's.** A caravan in place of a coach is still as long as the coach when you
  hit it. Turn the old piece off or stretch it in the tables ([22.4](#224-hide-or-move-an-object)); there is no
  collision route in `patch_bin`.
- **The model can wear black or someone else's pictures.** See
  [22.7](#when-a-swapped-model-wears-the-wrong-pictures).
- The soft shadow on the ground is baked for the old model. The new one gets none of its own.
- The file loads when its zone first streams in, not at start, so a mistake shows only when you drive there.

### The .pvspatch layout

**Offline only**, except the second set. Every table is a u32 count followed by its entries.

| Order | In memory | What | Use |
|---|---|---|---|
| 1 | | u32 version | not checked |
| 2 | `+0x00` | set of models to remove | |
| 3 | `+0x10` | **set of models to load from `patch_bin`** | proven in game |
| 4 | `+0x20` | set of textures to remove | |
| 5 | `+0x30` | set of textures from `patch_bin` | does nothing on PC: the loader drops it |
| 6 | `+0x60` | map, u32 to u16 | no use found |
| 7 | `+0x40` | set of draw keys to remove | nothing on a streamed track |
| 8 | `+0x50` | set | no use found |
| 9 | `+0xA0` | texture records, 56 bytes each | appended to the map's |
| 10 | `+0xB8` | model records | appended |
| 11 | `+0xD0` | placements | appended, as numbers 88,240 and up |
| 12 | `+0x88` | per-zone changes | nothing on a streamed track |
| 13 | `+0x70` | zones | nothing on a streamed track |

Appended placements are drawn only when a zone names them, and no patch table can add to a streamed zone. So the
patch can't place new objects by itself. A patch file and table edits can be used together (proven in game).

The chain, if yours doesn't load: apply `game+0x112BD80` > mark the model (`game+0x13387B0`, flag at
`TrackRenderModel11+0x10`) > choose the source (`game+0x1333410`) > build the name (`game+0x1334350`, prefix from
`TP+0xFC80`) > load (`game+0x13907C0`, by path at `game+0x13F32F0`).

## 22.6 Add new copies of an object

**Offline only.** The steps come from the code and were replayed on the real map's tables. A first version showed
nothing in game (it forgot its notes when the garage loaded, see above); the corrected version has not been seen.

A new object needs rows in the tables and a mention in every zone that should show it.

**Step 1, in the `game+0x133E9DF` hook:** append a placement for each level and a collision piece, with the game's
own vector resizes, each `(list, new count)`:

| List | Resize |
|---|---|
| placements | `game+0x1165550` |
| collision pieces | `game+0x1164F80` |
| 8-byte zone records | `game+0x1164D20` |
| u32 lists (models, textures, pieces, placements of a zone) | `game+0x1164A90` |
| u16 lists (piece counts) | `game+0x1163E70` |

Copy all levels, in their order, because the links are relative. 186 placements have links that don't survive
copying.

**Step 2, as each zone loads:** hook the instruction at `game+0x139ADB0` (`48 8B 8C 24 A0 00 00 00`, in the zone
load `game+0x139AC40`). The reader `game+0x114D230` has just filled the zone, and the objects are made right after.
There `rsi` is the zone, `rbp` its number and `r15` the track. Add what the zone lacks, keeping each list sorted:

- the placement numbers, with bits 30 and 31 set for near objects (about 650 m), only bit 30 for farther ones;
- the model, its textures and their piece counts;
- the collision piece number, **and** the shape's record `{slot, 0x01000000 + shape}`. Every piece a shipped zone
  lists has its shape in that zone's records, without exception. The slot is one fixed number per shape: copy it.

**Which zones:** those whose center is within the level's end distance plus about 110 m.

**The limit that decides everything:** a zone loads all it needs from the **one** GeoChunk it is assigned to.
Before adding an object to a zone, check in the chunk's `ChunkMap` that the model, every texture piece and the
shape are in that same chunk. A typical object is only available in 5 to 45% of the zones, so most things can be
copied only within their own part of the map.

A copied lamp post stays dark at night.

**The other way** is files instead of hooks: an edited `.pvs`, a small extra GeoChunk and a changed `ChunkAssign`.
It removes the limit, but the result is game data and can't be shared. Adding record groups at the end of a chunk
works; inserting in the middle crashes ([10.4](10-file-formats.md#104-archives-and-mounting)).

## 22.7 Map textures, and why new ones go black

A map model doesn't load its textures by path. The chain is:

1. When a model is built, each texture parameter asks a **lookup** (`game+0x13A8D80`) for its picture, by the
   CRC-32 of the lower-case path (`game+0x1143D60`).
2. The lookup knows only the textures in the `.pvs`. For an unknown path the answer is empty, with no fallback.
   Cars and characters have no lookup, so theirs load by path (`game+0x1151C60`).
3. When the map draws, it goes by **number**, not by material: `game+0x1386160` passes only the texture's number in
   the map's table. A texture loaded by path has number -1, so even a picture that did load draws as the default:
   black.

So a new picture needs both halves mended. This was seen in game, and the code agrees.

### The cure by hooks

**Proven in game:** a new picture showed on a building, also after driving away and back. A 64 x 64 uncompressed
picture and a 2048 x 1024 BC1 with 12 mips both worked, and so did four new textures on one model.

| Step | Hook | Do |
|---|---|---|
| 1. Load it | function `game+0x1143D60` (`40 57 48 83 EC 50`), `(param, handler)` | call the original. If `param+0x58` is still 0 and you have a loose file for the path at `param+0x18` (a `std::string`), call `game+0x1151C60(param)` and wait until it is loaded |
| 2. Draw it | instructions `game+0x138692B` and `game+0x13869A8` | `rbx` is the texture's entry: view at `+0`, number at `+8`. If the number is -1, the view isn't null and it is your texture, write `rbx` to `[rsp+0x20]` |
| 3. More than one | instructions `game+0x1386982` and `game+0x139A4B9` | all number -1 textures in one batch share a key, so the first would win. Give each its own: at the first site change the copy at `[rbp-0x1C]`, at the second `ecx`. Use both or neither |

- The hooks must be on before the first map model loads.
- The path must start `Game:\Media\`, be plain ASCII and shorter than 260 characters, and its CRC must not already
  be in the map's table.
- A batch of 26 meshes can hold 512 textures.
- "Is it loaded" is what the game itself checks: the resource at handle `+0x28`, with `+0x34` and `+0x35` both 4.

### The cure by files

For your own map, or if you rebuild the map's files, make the texture native: a record in the `.pvs`, pieces in the
GeoChunk, and its number in every zone that shows it. The steps are in
[10.8](10-file-formats.md#108-textures-swatchbin).

### When a swapped model wears the wrong pictures

A swapped model's textures often exist on the map, and it still comes out black, or wearing a picture from
something drawn just before. Seen in game; the cause is offline only. Each model is tied to its textures when the
map loads, from the model records, so the swapped one isn't tied to its own. When no loaded zone lists one of them,
the game drops it, and an empty slot keeps whatever the last draw left there.

Cure (**proven in game**): give each texture that the old model didn't use a new path of the same length (change
its GUID) and a new CRC, so it goes through the hooks above as a new loose file. Shaders can come from anywhere on
the track.

### Finding out why one is black

The texture's record is `[presentation+0x1AA68] + number * 0x2B8`:

| Offset | What |
|---|---|
| `+0xB` | loaded zones that want it; `0xFF` = dropped |
| `+0x68` | the view that gets bound; null = nothing to draw |
| `+0xFB`, `+0xF8`, `+0xF9` | detail wanted, loaded, visible |
| `+0x2B4` | not 0 = no memory for it |

The numbers an object draws with are in the table at `+0xD0` of the live object (`[TP+0xF630][placement]`).

## 22.8 Collision templates

A `.phys` entry is the collision shape that a piece of [22.3](#223-objects-levels-collision-pieces-and-zones)
points to. What a hit does is in [6.5](06-hooks-world.md#65-change-collision), and the container is in
[10.11](10-file-formats.md#1011-collision). **Offline only** (all 26,414 mainland templates read to their last
byte); a test map with shapes written this way was driven in game.

| Part | Layout |
|---|---|
| Name | string |
| Bounds | 8 floats; x and z are cut to the square |
| Square | x0, z0, x1, z1, 100 m a side; then 12, 12; the same square grown by 8 m; then 10, 10, 0.1, 0.1 |
| Corners | 20 bytes each: x, y, z, 1.0, packed normal |
| Triangles | 30 bytes each: u8 flags (12 or 8; cameras only meet triangles with `0x04` in it, so 12), u8 surface, 3 x u32 corner, 3 floats normal, one 0 |
| Grid | 144 u32 offsets (12 x 12 cells) in units of 2 bytes, `0xFFFFFFFF` = empty; then for each used cell a count and u16 triangle numbers |

- A triangle is listed in every cell whose grown square it touches.
- Its normal is `(b - a) x (c - a)`. Get the order wrong and the ground is solid from below.
- **The packed corner normal is signed:** x times 1022 in bits 0 to 10, z times 1022 in bits 11 to 21, y times 510
  in bits 22 to 31. Flat ground is `0x7F800000`. Written as unsigned, the wheels sank into the road and the car
  rolled off by itself (proven in game).
- Limits: 256 surfaces, and 65,535 triangles in one square.
- About 540 templates are in their own space and get their place from the piece's matrix. Read the `.phys` alone
  and they all lie in a heap at 0,0.
- Collision is cut apart from the models: one square can hold bits of many objects. Tree trunks are in there too
  (surface 157, `TREE_Green_Lrg`).
- A parked car's logged position is 0.11 to 0.17 m above the collision under it, which helps when you compare your
  ground with a log.

## 22.9 Night lights

Street lamps, floodlights and lit windows are streamed lights, separate from the lamp models. **Offline only**
unless marked.

**The easiest edit is the kinds of light.** `Lights_Presets.lightdb` (49 KB, 220 kinds) says how each kind looks.
Put a changed copy at `mediaoverride\Tracks\anthem\Lights_Presets.lightdb` and restart. **Proven in game:**
floodlights turned red this way, in the lamp's glow, on the ground and on the car. The file is game data, so make
the change on the player's PC.

File: `PVSL`, 2, `LDFB`, size, 1, 220, then for each kind a u32 size (a multiple of 4), a u32 field count and the
fields, each `{u8 number, u8 bytes, value}`. The names below come from a list in the exe (`game+0x2022790`) in the
same order; the match is likely, and colors fit it in game.

| Fields | What |
|---|---|
| 0, 1 | on; type (0 point, 1 spot, 3 spot with a picture) |
| 2 | **color, 3 floats** |
| 3, 4 | range in meters, intensity |
| 5, 6 | soft edge angle, cone angle |
| 7 | falloff |
| 8, 9 | when it turns on, and over how long |
| 10, 11 | shadow type, projected picture |
| 12 to 37 | glow at the lamp (17 = its color) |
| 38 to 46 | flare |
| 47 to 56 | streak |
| 57 to 60 | hidden behind things |
| 61 to 63 | fade with distance: start, end, amount |

The light on the ground and the glow at the lamp are often **two kinds**. Change both.

The rest:

| File or block | What |
|---|---|
| `Lights_Models` | `PVSL`, 2, 4886; for each lamp model a count and that many `{4x4, u32 kind}`. Only 80 models have lights, 6,582 lights in all |
| `Lights_Routes` | `PVSL`, 2, 508; `{u32 number, u8 count, u16 routes}` |
| `Lights_GameplayIDs` | 468 x `{u32, string}` |
| `Lights_PVSModelInstanceData` | which object each placement belongs to, -1 = none. Only used to turn lights off when an object is hidden |
| Streamed block, GeoChunk type `0x0B` | one per 256 m square: `PVSL`, 2, i16 z, i16 x, count; then 80 bytes per lamp `{4x4, u32 object, u32 light model, i32 gameplay, i32 route}` |

A light's place is its own matrix times the lamp's (`game+0x1154EB0`). Since the lamp's matrix is in the streamed
block, moving, copying or swapping a lamp post leaves the light where it was. Hiding one with the game's call does
turn it off (`game+0x114FC40`).

## 22.10 The least a map of your own needs

The names and travel between worlds are in [6.7](06-hooks-world.md#67-add-a-custom-world) and the database rows in
[4.9](04-game-data.md#49-tracks-and-the-world). [FH2-TrackLoader](https://github.com/Trinculo54/FH2-TrackLoader) is
a public loader that hosts tracks with their own id (10000 and up). Start from `homespace02`'s file set, not the
mainland's.

| Piece | Needed | Notes |
|---|---|---|
| `Tracks` and `Environments` rows | yes | |
| `<T>_00.pvs`, `<T>out_00.hex` | yes | a root written from nothing, with the stock models' own records in it, works (proven in game) |
| `PVSZLookup.dat`, `ChunkAssign.dat`, `ChunkMap0`, `GeoChunk0` | yes | one chunk is enough (proven in game) |
| At least one zone, listing a model with its textures and the collision under the start | yes | |
| `bin.zip` | yes | the materials and shaders you use, and the smallest pieces of each texture as `<name>.stx.bin` |
| `TrackSettings.xml`, `smoke.dds`, `staticcarcubemap` | yes | copies do |
| `.nav`, `.oww`, `Locators.xml` | yes | the start points are in `Locators.xml` |
| `CollObjs.xml` | yes | may be empty |
| `PhysicsDefinitions.bin` | yes | a test map with 8 zero bytes here loaded and was driven on (proven in game) |
| A light probe row with its two streamed pictures | yes | loading waits for them |
| `Lights_*`, sound files | no | |

Materials, shaders and pictures come only from the map's **own** files. To use the mainland's, copy them from the
player's own game on the player's PC.

What worked on a test map, all proven in game: the game's stock materials on new shapes, new collision, house
models with four levels, zones changing at about 150 mph, the game's own trees through a `.plib`, a cinematic, and
a full lap race.

A small map can list everything in every zone. That is the simplest thing that works; split it when the counts
below get too high.

## 22.11 Streaming rules and the lost-picture fault

How the game knows where the camera is and which zones to load is in
[6.3](06-hooks-world.md#63-know-when-a-world-loads-streams-and-goes). These are the rules for your own zones. Marks
are on each.

| Rule | Why | Status |
|---|---|---|
| Hexagons of 100 m, center to corner | a picture's count can take at most 7 new zones in one step (`game+0x1328070`), and a coarser overlap breaks that | offline only |
| Every place the camera can be has a zone | an empty hexagon under the car is a dark screen for up to 60 s | proven in game |
| Each zone names itself and its direct neighbors as `0x0C` records | see the lost-picture fault below | proven in game (both rings together) |
| And a wider ring as `0x8C` records | fetches the zone lists ahead. Shipped zones name 20 to 34, up to 917 m away; 465 m, up to 31 zones, was enough | proven in game (both rings together) |
| List each level out to its end distance plus about 200 m | or it pops in late | offline only (9 of 10 shipped listings do) |
| List every texture of every level you list | a missing one is black | offline only |
| Clump far trees and ground into few models | keeps the counts down | offline only |

**A shipped zone in the middle of the mainland,** to compare yours with: 844 to 872 placements (the most anywhere
is 3,239), about 1,330 models, about 1,332 textures, and 480 to 914 MB of pictures, usually about 690. Storm
Island: 267 to 897 MB.

### The lost-picture fault

**What you see:** you drive away from a house and come back, and it is pure black, for good. Its texture was
dropped when the last zone that listed it went, and never came back.

**What cures it:** the two rings of zone records above. All 3,191 shipped zones have them. A test map without them
lost pictures on every drive; with both rings, none were lost, and the log showed pictures being dropped and loaded
again (proven in game). Listing pictures 150 m farther out did not help. Which of the two rings does it, and the
exact cause, are open. If a picture still gets lost, list it in every zone.

### The load list has a fixed size

**Offline only for the code; the crash and its cure were seen in game on a test map.** When you cross from one zone
to another, all entries of the leaving and arriving zones go in one list. Its room is set at load
(`game+0x133705A`) from two numbers in the `.pvs` header: the smaller of 22 times the u32 at `0x20`, and the u32 at
`0x14`. Entries past the end are dropped without a word (`game+0x132E545`). A dropped texture is a black object; a
dropped collision square crashed the game. **Keep the header's `0x14` at 8,192 or more.**

### How a crossing goes

1. The state machine `game+0x1358F20` (state at `TP+0x1A934`) notices a new place and fills the zone list
   (`game+0x132C3B0`), up to 11 zones for one place and 22 for two.
2. It counts them (`game+0x1358BE0`). The first pass drops what is no longer listed; a second, about 10 ms later,
   loads what is new (`game+0x1357880`).
3. `game+0x133F0B0` checks that the lists are in, and the flag at `TP+0x1A931` says so.

A car reset after a roll goes to the nearest road point and waits for the same loading, up to 60 s.

## 22.12 Ground, roads, grass and surfaces

### Blend between grounds, don't cut

One material per triangle gives hard edges at every change from grass to rock. The game's own ground blends four
grounds in one material, `diff1norm1vblend3`. **Proven in game on a test map.**

- The vertex color's r, g and b say how much of the second, third and fourth ground there is.
- Each ground's height picture decides where it shows first:
  `t = saturate((amount * (1 + 1/BlendScale) - height) * BlendScale)`. The game uses a `BlendScale` of 3 to 4.
  Spread the height picture over the whole 0 to 1 range, and keep it level, or one ground wins everywhere.
- `TEXCOORD3.x` is how soft the edge is (0 crisp, 1 soft). `TEXCOORD3.y` is a brightness and **must be 1**.
- The alpha of a ground picture is its shine.
- The `_modulate` version adds one shade picture for the whole map, on the fifth UV set, which breaks up
  repetition.

More that shows:

- Put the ground's corners on the road's edge, or the two surfaces cut through each other.
- Two neighboring ground squares at different levels don't meet; gaps were up to 18 ft. Hang a skirt down from each
  square's edge.
- **Keep ground pictures at an average of about 177 of 255 or less.** Brighter ones wash out in full sun: the
  game's auto exposure doesn't go low enough, and its dry-day color map turns gray 237 and up pure white.
- A map can have its own look: a trigger zone named `dynamicpost_<name>` in
  `triggerzones\tz_dynamicpost\tz_dynamicpost.tz` and a `<Preset Name="<name>">` in `media\dynamicpost\Presets.xml`
  ([17.10](17-rendering.md#1710-from-scene-to-screen-the-whole-chain)). Proven in game. `Presets.xml` is one file
  for the whole game, so two mods that both replace it clash.

### Grass

Grass is a placement cell whose template is `GRASSTEMPLATE` (`.pgeo`, kind 1; containers in
[chapter 10](10-file-formats.md)). Each cell is a mesh of points over the ground, and the game scatters plants on
its triangles (`game+0x1862A90`). **Offline only**, except the gotcha.

| Part | Layout |
|---|---|
| Head | name, u32 1, u32 5, box (4 floats low, 4 floats high), float 0.1, `GRASSTEMPLATE`, a float, an event list, u32 0 |
| Mixes | the names of the plant mixes used, from `placement\GRASSTEMPLATE.plib` (217 of them) |
| Points, 24 bytes | x, y, z; u32 mix; u16 start of its amounts; **u8 plant size at `+0x12`**; **u8 how many at `+0x13`**; 3 x u8 ground color (linear), which the grass fades into at its foot; u8 number of plants in the mix |
| Amounts | floats |
| Triangles | corners in the order 0, 2, 1, and a u32 random seed |

- **Size 0 or count 0 means no grass, with no error** (proven in game: a test map had its grass in the files all
  along). On the mainland most sizes are 51 to 185 (the middle one 124) and most counts 2 to 138 (the middle one
  122).
- List the cells in the zone's `final` list out to about 260 m, and fetch them from about 600 m.

### Surfaces: how the ground drives

Each collision triangle has one surface byte, its place in `surfaceTypes.xml`. The game ships 245, so **245 to 255
are free**. A new surface 245 drove and left its own marks on a test map (proven in game).

- Add new ones at the end; the order is the number. Copy `Dirt`, `Grass` or `Asphalt` as the start.
- **Don't start from `Snow` (119).** Its grip is 0.20, which drives like ice, and it makes no spray or skid marks
  to speak of. A grip of 0.70 felt right for packed snow in game.
- One file serves every map, so two mods that change it clash. The mainland uses 98 of the 245; 119, 132, 237 and
  238 to 244 are unused there.

| Field | What |
|---|---|
| `FrictionScale` | grip multiplier |
| `OffRoadDryPeakSA`, `OffRoadWetPeakSA` | slide angle with the most grip |
| `OnTrackness`, `OffRoadness` | counts as road or not; more than 0 off-road muddies the tires |
| `SkidData` `TextureIndex`, `MinIntensity`, `SmokeType` | tire marks and spray |
| `Bumpiness`, `Rumble` | bumps, controller rumble |
| `VelDepFriction` `LongCoeff` | drag that grows with speed, for deep snow or sand |
| `TireAudioID` | tire sound: 12 grass, 13 dirt, 14 gravel and sand; -1 none |

`VelDepFriction` is a force against the car of tire load times tire grip times the value, between `LongCoeff0` at
`VelPeak0` and `LongCoeff` at `VelPeak` (m/s). It doesn't depend on `FrictionScale`, so keep it well under the grip
or a car gets stuck. Offline only.

Surface 55, `InvisibleTeleportingBorder`, resets a car that touches it (offline only,
[6.5](06-hooks-world.md#falling-out-of-the-world)).

## 22.13 Map edge, races, AI, traffic and the minimap

Races, lanes and the spawner are in [7.7](07-hooks-races-cars.md#77-traffic-and-free-roam-drivatars) and
[7.8](07-hooks-races-cars.md#78-add-or-change-an-event), the formats in
[10.14](10-file-formats.md#1014-ai-navigation-and-races). This is what differs on a map with its own id.

**The edge of the map.** The mainland's "turn back" border doesn't work on your own id: its zones come from one
fixed file, `tracks\anthem\TriggerZones\tz_world_constraints\triggers.tz` (`game+0x721D00`), and the check
(`game+0x7173A0`) wants the current track's id to match. Use walls, cliffs or a strip of surface 55. Offline only.

**A race** needs these. A full lap race with seven Drivatars ran on a map of its own (proven in game):

| Piece | Notes |
|---|---|
| `Tracks` row for the route | `Route`, `MediaTrack` = your map's id, `RibbonConfiguration` 0 for laps and 2 for point to point, `UseCrossCountryAI` 0 |
| `AnthemEvents` and `AnthemEventRaces` rows | a race without its rows crashes at `game+0x93F2A5` |
| `trackroutes\Route<n>.nt` | start places, `route_waypoint`, checkpoint gates with a left and right post (shipped races have 4 to 27, 66 to 105 ft wide), the finish line, three end places |
| `OpenWorld\<map>\AITracks\Route<n>.owt` | a point about every 2 m; the side vector's length is half the road's width. Cross-country AI follows it too |
| Trigger zone `race_trigger_zone_rt<n>` | where you drive in |
| A rewards scene | route-specific, [7.9](07-hooks-races-cars.md#79-the-post-race-rewards-scene) |

`AITimes.xml` is optional. Limits on leaving the track (`StrayWarningDistance` 150 m, `StrayTeleportDistance` 200
m) come from the `Tracks` row.

**Traffic and free-roam Drivatars** need all of these, or nothing spawns and nothing is logged. Offline only for
the list; Drivatars on a test map's own lanes are proven in game. Traffic on one is unconfirmed.

- a `.nav` and an `.oww` with at least one tile, and lane tiles (GeoChunk type `0x03`) with the same hash;
- a lane for each edge of the road graph, and node numbers of 32,767 or less;
- **every node in a road.** One that isn't crashes the game (`game+0x84D924`);
- a density that has cars:

| Density id | Gives |
|---|---|
| 1, 6 | nothing |
| 4 | freeway |
| 5 | dirt: Drivatars, no traffic |
| 8 | festival |
| 12 | open world |

At most 18 traffic cars of 8 kinds and 11 Drivatars are out at once, 300 to 375 m away. Traffic is turned off only
for Storm Island's id, so your own id counts as mainland.

**The minimap** has no picture. It is drawn from the `.nav`, with the styles in `MapProfileHud*.xml` and
`MapProfilePauseMenu*.xml`, so a map with a road graph has a minimap (proven in game). Give your `.nav` a hash of
its own. Start with no road marked as discoverable.

## 22.14 Master table of addresses

"Use" says what a mod does with it. Sites without one are for reading and logging.

| Address | Absolute | What | Use | Status |
|---|---|---|---|---|
| `game+0x133DE30` | `0x14133DE30` | track load | | offline only |
| `game+0x133E9DF` | `0x14133E9DF` | its call to `game+0x13366A0`, which sizes the tables | `hook_call`: edit the tables | proven in game |
| `game+0x112BD80` | `0x14112BD80` | applies a `.pvspatch` | | proven in game |
| `game+0x112BE17` | `0x14112BE17` | call to the draw distance merge `game+0x113D490` | `patch_bytes`: skip it | proven in game |
| `game+0x113D580` | `0x14113D580` | where a `.pvspatch` crashes without that patch | | proven in game |
| `game+0x114CCF0` | `0x14114CCF0` | `.pvspatch` reader | | offline only |
| `game+0x1333410` | `0x141333410` | chooses a model's source (GeoChunk or `patch_bin`) | | offline only |
| `game+0x13907C0` | `0x1413907C0` | `TrackRenderModel11` load | | offline only |
| `game+0x139AC40` | `0x14139AC40` | zone load | | offline only |
| `game+0x114D230` | `0x14114D230` | zone reader | | offline only |
| `game+0x139ADB0` | `0x14139ADB0` | in the zone load, after the reader | `hook_instruction`: add objects to a zone | offline only |
| `game+0xFACE90` | `0x140FACE90` | `SetModelInstanceHidden`, queued | call | proven in game |
| `game+0xFACF30` | `0x140FACF30` | `SetModelInstanceTransform`, queued | call | proven in game |
| `game+0x134DDA0` | `0x14134DDA0` | does the hiding | | offline only |
| `game+0x134DF60` | `0x14134DF60` | does the moving | | offline only |
| `game+0x114FC40` | `0x14114FC40` | turns a hidden object's lights off | | offline only |
| `game+0x1138F60` | `0x141138F60` | distance for the level of detail | | offline only |
| `game+0x1143D60` | `0x141143D60` | binds a texture parameter | `hook_function`: load by path | proven in game |
| `game+0x1151C60` | `0x141151C60` | loads a texture parameter by path | call | proven in game |
| `game+0x13A8D80` | `0x1413A8D80` | map texture lookup by CRC | | offline only |
| `game+0x1386160` | `0x141386160` | builds a model's texture lists | | offline only |
| `game+0x138692B`, `game+0x13869A8` | `0x14138692B`, `0x1413869A8` | its two calls with no fallback picture | `hook_instruction`: pass yours | proven in game |
| `game+0x1386982`, `game+0x139A4B9` | `0x141386982`, `0x14139A4B9` | texture keys | `hook_instruction`: one key each | proven in game |
| `game+0x139A9F0` | `0x14139A9F0` | adds a texture to a list by number | | offline only |
| `game+0x1380260` | `0x141380260` | unloads a map texture | | offline only |
| `game+0x1358F20` | `0x141358F20` | streaming state machine | | offline only |
| `game+0x1358BE0` | `0x141358BE0` | counts what the zones list | | offline only |
| `game+0x1357880` | `0x141357880` | asks for what is missing | | offline only |
| `game+0x132C3B0` | `0x14132C3B0` | fills the zone list | | offline only |
| `game+0x133705A` | `0x14133705A` | sizes the load list | | offline only |
| `game+0x132E545` | `0x14132E545` | drops what doesn't fit | | offline only |
| `game+0x1130C40` | `0x141130C40` | `StreamedLightsManager::vf0` | | offline only |
| `game+0x1139FC0` | `0x141139FC0` | reads the five light files | | offline only |
| `game+0x1154EB0` | `0x141154EB0` | places a light in the world | | offline only |
| `game+0x1164A90` | `0x141164A90` | resize, u32 list | call | offline only |
| `game+0x1163E70` | `0x141163E70` | resize, u16 list | call | offline only |
| `game+0x1164D20` | `0x141164D20` | resize, 8-byte records | call | offline only |
| `game+0x1164F80` | `0x141164F80` | resize, collision pieces | call | offline only |
| `game+0x1165550` | `0x141165550` | resize, placements | call | offline only |
| `game+0x18681A0` | `0x1418681A0` | grass cell loader | | offline only |
| `game+0x1862A90` | `0x141862A90` | scatters the plants | | offline only |
| `game+0x186BDF0` | `0x14186BDF0` | reads the `.plib` folders | | offline only |
| `game+0x1058920` | `0x141058920` | reads `surfaceTypes.xml` | | offline only |
| `game+0x721D00` | `0x140721D00` | loads the mainland's border zones | | offline only |

## 22.15 Open questions

- New copies of an object have not been seen in game.
- Which of the two rings of zone records cures the lost-picture fault, and why.
- Whether a hidden building's collision is really gone when its shape number is -1.
- How the far stand-ins for towns get out of the way when you are inside the town; zones there list both.
- What the placement's four floats at `+0x58` are for.
- Whether traffic cars drive on a map with its own id.
- How to draw a lake's outline on the minimap.
