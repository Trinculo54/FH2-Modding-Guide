# 17. Hook reference: rendering, lights and post-processing

This chapter lists the game code behind the picture itself: the post-processing that turns the rendered scene into
the final picture, the shaders built into the exe, the car's shader constants, the lights and their shadows, colour
grading, motion blur, photo mode's shutter and the Big Shot renderer. It is organised by what you want to do, and
under each task it gives the hooks and game calls with their status. Read [chapter 5](05-hooking.md) first for how to
hook safely, and [chapter 16](16-game-loop.md) for which thread runs what: almost everything here runs on the render
side, one frame behind the game.

All addresses are for `forza_durango_release_final.exe` of 24 Nov 2015 (TimeDateStamp `0x565501ED`, SizeOfImage
`0x3A18000`), image base `0x140000000`. `game+0xRVA` is an offset from the base; the full address is
`0x140000000 + RVA`. Status words: **proven in game** (seen working in a logged run or on screen), **offline only**
(static reverse engineering, file decoding or an offline harness that maps the real exe), **unconfirmed** (a reasoned
guess, not yet tested). Each entry says which it is.

The platform has no rendering API yet, so everything here is a hook or a direct call of your own. Byte-check every
site, and turn the feature off with a log line when one doesn't match.

## Contents

- [17.1 What do you want to do?](#171-what-do-you-want-to-do)
- [17.2 Post-processing: the image processor and the final picture](#172-post-processing-the-image-processor-and-the-final-picture)
- [17.3 The car's shader constants](#173-the-cars-shader-constants)
- [17.4 Lights](#174-lights)
- [17.5 Shadows from lights](#175-shadows-from-lights)
- [17.6 The look: picture settings, colour grading and focus](#176-the-look-picture-settings-colour-grading-and-focus)
- [17.7 Motion blur](#177-motion-blur)
- [17.8 Photo mode's shutter](#178-photo-modes-shutter)
- [17.9 Big Shot: very large pictures](#179-big-shot-very-large-pictures)
- [17.10 Master address table](#1710-master-address-table)
- [17.11 Structures and offsets for this system](#1711-structures-and-offsets-for-this-system)

## 17.1 What do you want to do?

| You want to | Start at |
|---|---|
| Add an effect to the whole picture (occlusion, sharpening, drops on the lens) | 17.2: replace the final-picture shader and feed it through spare constants |
| Read the camera's view or projection matrix on the render side | 17.2: the post-processing constants |
| Know whether the game's depth of field is on this frame | 17.2: two bytes of the image processor |
| Run a shader of your own | 17.2: making a pixel shader |
| Draw a full-screen pass of your own before the final picture | 17.2: the final-picture pass (offline only) |
| Change how the car's paint or glass shades, per car | 17.3: a spare row of the car's constants |
| Tell how wet a car is, or where it is and how fast it goes, on the render side | 17.3 |
| Place lights in the world | 17.4 |
| Make placed lights cast shadows in free roam | 17.5 |
| Change exposure, contrast, saturation and the like for one camera | 17.6: a camera's picture settings |
| Regrade the picture's colours | 17.6: the colour cube |
| Set focus and aperture | [8.2](08-hooks-ui-camera-input.md#depth-of-field-without-a-hook-crenderthread), and 17.6 for how it reaches the image processor |
| Blur a car that isn't moving, or stop one blurring | 17.7 |
| Change what photo mode's shutter does | 17.8 |
| Take a picture larger than the screen | 17.9 |

## 17.2 Post-processing: the image processor and the final picture

The game draws the scene into render targets, then an object this guide calls the **image processor** runs the
post-processing passes over them: depth of field, motion blur, bloom and the rest, ending with one pass that puts the
final picture together. Its class has no RTTI name. It is built at `game+0x10B11A0` (`0x1410B11A0`), before any mod's
hooks can be on.

### Finding the image processor

**Status:** proven in game.

There is no global pointer to it in this guide yet. Two places hand it to you:

- In its constants' fill (below), `rdi` is the image processor.
- In the routine that draws a view's final picture, `r14` is that routine's `this` from start to end, the image
  processor is `[r14+0x6A0]` and the pool of render targets is `[r14+0x178]`.

The graphics context it draws through is `[[processor]+0x30]`.

### The post-processing constants — game+0x10F34B0

- **Address:** the fill is `game+0x10F34B0` (`0x1410F34B0`); it sends the block at `game+0x10F3B8A`
  (`0x1410F3B8A`, `mov rcx, [rdi+0x2570]`). **Kind:** instruction hook (`hook_instruction`) on the send.
  **Byte check (fill):** `48 8B C4 57 41 54 41 55 41 56 41 57 48 81 EC 40 01 00 00`.
  **Byte check (send):** `48 8B 8F 70 25 00 00 48 8B 01 4C 8D 87 40 02 00 00 48 8B 17 FF 50 08`.
  **Status:** proven in game.
- **Does:** once for each view each frame, on the render side, fills the constant buffer all the post-processing
  shaders share: their `cb1`, named `ImageProcPostProcessConstBuffer` in the shaders, 0x2330 bytes (563 rows of four
  floats). The block is at `processor+0x240`, and the buffer it is sent through at `processor+0x2570`. The fill ends
  by sending the block whole.
- **Lets a mod:** read what the game worked out for this view, and pass numbers of its own to a shader, by writing
  them into the block at the send, just before it goes.

| In the block | In the processor | `cb1` row | What |
|---|---|---|---|
| `+0x120` | `+0x360` | 18-21, `ViewMtx` | the camera's view matrix, stored as rows of (axis, -axis . place), then (0, 0, 0, 1); built at `game+0x10F3545` with the "look to" routine `game+0x9A8280` |
| `+0x160` | `+0x3A0` | 22-25, `ProjMtx` | the camera's projection: a left-handed perspective matrix made by `game+0x278CD0` from the field of view, the picture's shape and the near and far planes, stored turned on its side |
| `+0x1D0` | `+0x410` | 29.x, `SunOcclusionInfluence` | the game's |
| `+0x1D4` | `+0x414` | 29.yzw | **spare**: padding in the shaders' layout, never written by the fill |
| `+0x21E0` | `+0x2420` | 542-543, `VelocityParams1` and `2` | the motion blur's numbers, written every time |
| `+0x2210` | `+0x2450` | 545-547, `DOFParams1` to `3` | the depth of field's numbers (below) |
| `+0x2290` | `+0x24D0` | 553.x, `BlendAlphaBuffers` | a whole number: the game's switch for spray and smoke |
| `+0x2294` | `+0x24D4` | 553.y, `CockpitStencilValue` | the number the game marks the pixels of the car's inside with in its stencil picture |
| `+0x2298` | `+0x24D8` | 553.zw | **spare**: padding, never written by the fill |

- **Gotcha:** the two spare places are zeroed once, when the image processor is built (`game+0x10B154E` zeroes the
  whole block), and nothing writes them again. That makes them safe to use, and it also means they are the only free
  floats known: two mods that both pick `cb1[553].zw` will overwrite each other. Publish which ones you use.
- **Gotcha:** the final-picture shader declares only the first 554 rows of the block.

### Is the game's depth of field on?

**Status:** proven in game.

The fill calls `game+0x10C18B0` `(processor, view, width, height)` from `game+0x10F3904` to work out the depth of
field's three rows: the lens's opening, where its picture forms, one over its focal length and the pixels to a metre
of film; then the most blur; then what turns the depth picture into metres. That routine returns at once, writing
nothing, unless one of two bytes of the image processor is set:

| Offset | Meaning |
|---|---|
| `processor+0x2714` | depth of field is on |
| `processor+0x2732` | ... with the distance in focus and the f-number given by hand, at `+0x2734` and `+0x2738` (photo mode) |

With both clear, rows 545-547 hold whatever the last picture with depth of field left there. A shader that reads
them must be told whether to believe them: read the two bytes at the send and pass the answer on.

**Byte check (`game+0x10C18B0`):** `48 89 5C 24 18 48 89 74 24 20 57 48 83 EC 40 80 B9 14 27 00 00 00`.

### The shaders built into the exe — game+0x2E80CA0

**Status:** proven in game.

Most of the game's shaders come from files ([chapter 10](10-file-formats.md)), but the image processor's own are
compiled into the exe. `PixelShaderResource11` (vtable `game+0x2DB4378`) hands them out from its vtable slot 28,
`game+0x11047E0`:

```text
48 63 C2 48 8D 0D B6 C4 D7 01 48 C1 E0 04 48 03 C1 C3     ; return &table[number], 16 bytes an entry
```

The table is at `game+0x2E80CA0`: for each number, a pointer to the compiled shader (a `DXBC` blob) and, 8 bytes on,
its length. A resource that holds a built-in shader has that number at `+0xB8` (-1 for a shader from a file).

**Number 55 is the final-picture shader**: `game+0x204DB90`, 12,872 bytes (its length is the 8 bytes at
`game+0x2E81018`). It tone-maps each pixel and looks its colour up in the colour cube (17.6). The list of numbers
the image processor loads has 55 at `game+0x202F090`.

- **Lets a mod:** replace what a built-in shader is, by hooking the getter and answering with its own blob and
  length for one number. A sky mod does this for the cloud layers' shaders
  ([9.7](09-hooks-audio-weather-liveries.md#97-skies-cloud-sets-and-the-look)).
- **Gotcha:** the getter is only asked when a resource loads. The image processor's shaders are loaded before a
  mod's hooks can be on, so a getter hook comes too late for them: swap the shader in afterwards (below).

### Making a pixel shader — game+0x1105480 and game+0x10C8690

- **Address:** `game+0x1105480` (`0x141105480`) `bool Create(this, const void* bytes, uint32_t size)`, slot 27 of
  `PixelShaderResource11`. **Kind:** inline detour, or a direct call to the wrapper it calls.
  **Byte check:** `40 57 48 83 EC 40 48 C7 44 24 30 FE FF FF FF 48 89 5C 24 58 48 89 74 24`.
  **Status:** proven in game. Any thread.
- **Does:** the one place a pixel shader's bytes become a shader. Shaders from files and shaders built into the exe
  both come through it. It calls the graphics device's wrapper, `game+0x10C8690`, and keeps the result at
  `this+0xF8`, letting go of the one that was there.
- The wrapper: `holder* wrapper(device, holder* out, const void* bytes, size, 0)`, with the device at
  `[game+0x3660140]` and no class linkage. It empties the holder it is given, calls the device's
  `CreatePixelShader` (`FF 50 78` at `game+0x10C871C`) and answers with the holder.
  **Byte check (wrapper):** `48 89 54 24 10 56 57 41 56 48 83 EC 40 48 C7 44 24 38 FE FF FF FF 48 89`.
- **Lets a mod:** see every pixel shader the game makes and change its bytes on the way (a detour on Create), or make
  a shader of its own by calling the wrapper as Create does.

### Replacing the final-picture shader after start-up

**Status:** proven in game (ambient occlusion and sharpening over the whole picture; drops of rain on the camera).

The image processor keeps its built-in pixel shaders in a `std::map` from number to a small holder, at
`processor+0x28` (the game's lookup is `game+0x10BBEE0`). Walk it yourself:

| Where | What |
|---|---|
| `[processor+0x28]` | the map's head node |
| `node+0x00`, `+0x08`, `+0x10` | left, parent and right nodes; the tree's root is the head's parent |
| `node+0x19` | 1 on the head node |
| `node+0x20` | the shader's number |
| `[node+0x50]` | the shader's `PixelShaderResource11` |
| `resource+0xB8` | its built-in number |
| `resource+0xF8` | the graphics card's shader |

1. Take the game's blob for number 55 from the table, and patch it or put your own compiled shader in its place. A
   patched shader must keep the game's inputs: the same constant buffers and the same pictures in the same slots.
2. Call the wrapper with your bytes to make the shader.
3. Swap the result into `resource+0xF8`.
4. Keep the old shader alive for a while instead of releasing it: a frame already being drawn may still use it.

A convenient place is the hook on the constants' send, where the image processor is in `rdi`. Do it once, after
checking that the head node's byte at `+0x19` is set and the resource you found has 55 at `+0xB8`.

- **Gotcha: one shader, one owner.** There is one final-picture shader, so two mods that each swap in their own
  cannot both win. Mods that want to share it need one shader that does both jobs, with each mod feeding its own
  spare constants. Publish an interface ([chapter 2](02-platform.md)) so the second mod can find the first.
- **Gotcha:** make the shader's bytes offline and ship them. A patched copy of the game's own blob is the safest
  start, because it already has the right inputs.

### The final-picture pass — game+0x10D1930

- **Address:** `game+0x10D1930` (`0x1410D1930`), called once a frame for each view from `game+0xF97CEB`.
  **Status:** the layout is offline only; a pass drawn from here has not yet been seen working in game.
- **Does:** draws the final picture with pixel shader 55. Its arguments are the image processor, then 13 handles of
  pictures for the shader's slots 0 to 12, then the screen's rectangle.

| Slot | Passed in | What |
|---|---|---|
| 0-2 | `rdx`, `r8`, `r9` | |
| 3 | `[rsp+0x20]` | the motion blur's velocity picture |
| 4-6 | `[rsp+0x28..0x38]` | |
| 7 | not passed | the image processor's own, `processor+0x2580` |
| 8-10 | `[rsp+0x40..0x50]` | |
| 11 | `[rsp+0x58]` | the depth picture (the pool's target of kind 6, fetched at `game+0xF9789E`) |
| 12 | `[rsp+0x60]` | |

The pass binds its constants as `cb1` and the depth picture to slot 11 itself, every time
(`BA 0B 00 00 00 48 8B CB E8 5A 0C 02 00` at `game+0x10D1ED9`), so a replacement shader can count on both.

- **Lets a mod (unconfirmed):** draw a pass of its own just before the final picture and hand the result to its
  replacement shader in slot 13, which the game's shader doesn't use. The handles are on the stack at
  `game+0xF97CE4`, the instruction that loads the image processor for the call
  (`49 8B 8E A0 06 00 00 E8 40 9C 13 00 80 BD 78 0B 00 00 00`); `game+0xF97CF0` is just after the call, where slot
  13 should be emptied again. The pool's target of kind 35 is the depth of field's own working picture, which
  nothing needs again once the depth of field has drawn, so it can be borrowed for the pass.

### What a pass is made of

**Status:** offline only (read from the exe and traced in game; not used to draw).

Every one of the image processor's passes is put together from the same few calls:

| Address | Call | Does |
|---|---|---|
| `game+0x10D6F20` | `(pool, out, kind, n)` | fetches the nth render target of a kind from the pool, as a handle: 0x30 bytes, with the target at `+0x28` |
| `game+0x10EEC30` | `(processor, handle)` | draws into that target from now on, and keeps its size (width, height and one over each) at `processor+0x230` |
| `game+0x10F2B40` | `(processor, slot, handle)` | gives the pixel shader that picture in that slot |
| `game+0x10E4C60` | `(processor, vs, ps, ...)` | draws one pass over the whole target with those two of the image processor's shaders |
| `game+0x10D4F90` | `(target, out)` | describes a target: kind at `out+0` (3 is a flat picture), width `+4`, height `+8`, DXGI format `+0x18`, samples a pixel `+0x1C` |

A target's picture as a shader reads it is the pointer at `target+0x38`. The graphics context keeps its functions in
itself: the pixel shader's pictures at `+0x418` (start, count, list), the targets drawn into at `+0x4D8` (count,
list, depth), and constant buffers at `+0x458` and `+0x410` (start, count, list; the final picture binds its `cb1`
through both). The constants' buffer at `processor+0x2570` hands out its list of one at `+0x10`
(`game+0x11348D0`).

## 17.3 The car's shader constants

### CarScene::Renderer's fill — game+0x11C1390

- **Address:** `game+0x11C1390` (`0x1411C1390`); its end, just before the block is sent, is `game+0x11C1883`
  (`0x1411C1883`, `movzx eax, byte ptr [rsi+0x500]`). **Kind:** instruction hook on the end.
  **Byte check (start):** `48 89 5C 24 08 48 89 6C 24 10 48 89 74 24 18 57 41 56 41 57 48 83 EC 30`.
  **Byte check (end):** `0F B6 86 00 05 00 00 89 86 D4 07 00 00`. **Status:** proven in game (beads of rain that
  slide over the car's glass and paint with its speed).
- **Does:** fills the constants every shader on a car reads: their `cb4`, 49 rows of four floats, 0x310 bytes at
  `renderer+0x560`, sent to the graphics card whole at the end. `rsi` is the renderer. It runs for each car, for
  each view that draws it.

| In the block | In the renderer | Row | What |
|---|---|---|---|
| `+0x140` | `+0x6A0` | 20-23 | the car's world-to-car transform, **relative to the camera of the view being drawn** |
| `+0x278` | `+0x7D8` | 39.z | how wet the car is |
| `+0x300` | `+0x860` | 48 | **spare**: the game never writes it after zeroing the block when the renderer is built |

- **Lets a mod:** pass four numbers of its own to the car's shaders in row 48, for each car separately. The shaders
  have to be changed to read the row: patch the car's pixel shaders as they are made (Create, 17.2).
- **Which car is it?** The fill is called from one place, the car's vtable slot 134 (`game+0x1394A40`), which keeps
  the car's `Presentation11::CarPresentation` in `rbx`. The fill's first instruction saves that `rbx` on the stack,
  so at the end hook it sits at `[rsp+0x50]`, just above the return address at `[rsp+0x48]`. Check that the return
  address is `game+0x1394A9C` before you believe it.
- **Gotcha:** the transform in row 20 is no use for working out the car's speed, because it moves with the camera.
  Use the car's own place and velocity (below).

### Where a car is, on the render side

**Status:** proven in game.

`Presentation11::CarPresentation` (vtable `game+0x2EC1450`) is the render side's car. What a mod needs from it:

| Offset | Meaning |
|---|---|
| `+0x1A0` | its transform; the fourth row, at `+0x1D0`, is where it is in the world (slot 16, `game+0x1389700`, hands the transform out) |
| `+0x300` | its velocity in the world, metres a second, three floats. `game+0x13AEAF0` sets it (`C5 F8 28 02 C5 F8 29 81 00 03 00 00 C3`); in game it matches the speed worked out from the place |
| `+0x1288` | its `CarScene::Renderer` |

The game side reaches it through `Car+0x4D38`, a `CCarPresentationDeferred` interface whose calls are queued for
the render side ([16.9](16-game-loop.md#169-moving-work-between-threads)). The velocity is not what the motion
blur uses (17.7); it is what photo mode's shutter uses (17.8).

## 17.4 Lights

The game keeps every car's headlights, brake lights and their glows in one `LightManager` (vtable
`game+0x2E7E600`). A mod can add lights of its own to it, and the game draws them like a car's: per pixel, on the
world and on car paint.

### The LightManager — vtable game+0x2E7E600

- **Where:** `CPresentation` makes it and keeps it at `+0x380` (stored at `game+0x12FB182`,
  `48 89 9F 80 03 00 00`). From a render-side view, `[view+0x8]` is the `CPresentation`. **Kind:** direct calls.
  **Status:** proven in game (lights placed round the car in free roam).
- **Does:** a light is made from a **preset**. `LoadPresets` reads preset data in the format of a car's
  `LightPresets.bin` ([14](14-cars.md#lightpresetsbin-ldfb)) and gives the group a number; `CreateLight` makes a
  light from one entry of a group; `SetPosition`, `SetRotation` and `SetIntensity` move it, every frame, as the car
  lights update (`game+0x13B6A90`) does for a car's own.

| Slot | Address | Call | Byte check |
|---|---|---|---|
| 1 | `game+0x10DD750` | `int* LoadPresets(lm, int* group_out, const void* ldfb)` | `48 8B C4 56 57 41 56 48 83 EC 60 48 C7 40 A8 FE` |
| 2 | `game+0x10F5510` | `void UnloadGroup(lm, const int* group)` | `40 55 56 57 48 83 EC 30 48 C7 44 24 20 FE FF FF` |
| 3 | `game+0x10C7E00` | `int* CreateLight(lm, int* handle_out, uint32_t group, uint32_t index)` | `48 89 5C 24 20 44 89 44 24 18 55 56 57 48 83 EC` |
| 4 | `game+0x10E3680` | `void DeleteLight(lm, int* handle)` | `48 89 74 24 10 48 89 7C 24 18 41 56 48 83 EC 20` |
| 5 | `game+0x10F0550` | `void SetIntensity(lm, int handle, float amount)` | `48 83 EC 28 44 8B C2 4C 8B D1 83 FA FF 74 5A 4C` |
| 6 | `game+0x10F1C30` | `void SetPosition(lm, int handle, const float* xyzw)` | `40 53 48 83 EC 10 49 8B D8 44 8B CA 4C 8B D9 83` |
| 7 | `game+0x10F0DA0` | `void SetRotation(lm, int handle, const float* quaternion)` | the same 16 bytes as slot 6 |

Slots 6 and 7 start alike, so check the vtable slots as well as the bytes. Both read 16 aligned bytes.

- **Gotcha: slot 7 takes a quaternion, not a direction.** It makes all four numbers one unit length
  (`C4 E3 69 40 C2 FF` at `game+0x10F0E21`) and keeps them at the light's `+0x20`. A light shines along its own +z,
  turned by that rotation; the car lights update hands it the car's rotation times the lamp's
  (`game+0x13B6E9A`). Give it a direction and the light points somewhere else, with no error.
- **Gotcha: the manager has no lock.** Work on it only where the game does: on the render side. The view update
  ([8.2](08-hooks-ui-camera-input.md#which-render-pass-draws-with-which-camera--game0x1340022), a `hook_call` at
  `game+0x1340022`) runs once per view per frame and has been used for all of it in game. The car lights update is
  called from `game+0x13B78AC` (`E8 DF F1 FF FF`); a call hook there lets you check the two run on one thread.
- **Gotcha: one frame behind.** The render side draws the frame before the newest game frame most of the time
  ([16.4](16-game-loop.md#one-frame-behind)). A light that follows the car must be placed from the game frame whose
  camera the view is using, or it trembles against the car: keep the last few frames' camera and car on the game
  thread, and pick the one whose camera matches the view's (cull view 18).
- **Gotcha:** lights don't outlive the world. Look the manager up afresh, and make your groups and lights again,
  each time a world loads.

### A preset of your own

**Status:** proven in game.

`LoadPresets` takes the `LDFB` data described in
[14](14-cars.md#lightpresetsbin-ldfb): a header, then entries of tagged fields. One entry with all 17 fields is 160
bytes with its headers. What the fields do on screen, read out of the game's own shaders:

- **Type** (`Light_Type`): 0 point, 1 spot, 2 point ambient, 3 simple spot. The game's cars only use 1.
- **Cone** (`Light_ConeAngle`) is the whole cone's full angle in degrees. **Penumbra** (`Light_PenumbraAngle`) is
  how many of those degrees, counted in from the edge, are the soft band: the light is full inside
  (cone - penumbra) and fades with a smoothstep on the cosine out to the cone's edge.
- **Gotcha:** the game keeps the two cosines as 16-bit floats, which are 0.0005 apart near 1. A soft band thinner
  than a few of those steps comes out as a jagged or missing edge.
- **Fall-off** (`Light_AttenuationProfile`, 0 to 7) picks one of eight curves the `LightManager`'s constructor
  builds (`game+0x10B5510`). With x the distance as a share of the range, the light is
  (1 - x) / (a + b x + c x²):

| Profile | a, b, c | Shape |
|---|---|---|
| 0 | 1, -0.95, 0 | stays level, drops at the very end |
| 1 | 1, -0.7, 0 | stays level, drops at the end |
| 2 | 1, 0, 0.3 | gentle |
| 3 | 1, 1, 1 | |
| 4 | 1, 3, 3 | the game's cars use 4 and 5 |
| 5 | 1, 10, 10 | close to the inverse square of a real lamp |
| 6 | 1, 100, 100 | |
| 7 | 1, 1000, 1000 | |

- **Shadow type** (`Light_ShadowType`): 0 none, which is what every light of the game's cars has; 2 a shadow map of
  its own (17.5).
- **Projected texture** (`Light_ProjectedTexture`): every material's shader supports a picture in the beam, but the
  file format it wants is not worked out.

### The car's own lights

**Status:** offline only.

Five bytes of `ForzaCar` that only the car's reset writes (`game+0xF74050`), and that the car reads when it hands
its lights to the picture (`game+0xF5C900`):

| Offset | Meaning | Read at |
|---|---|---|
| `car+0x51A1` | "the switch below decides, not the time of day" | `game+0xF5C916` (`80 B9 A1 51 00 00 00`) |
| `car+0x51A2` | headlights on | `game+0xF5C937` (`0F B6 99 A2 51 00 00`) |
| `car+0x51BB` | hazard lights | `game+0xF5CA4B` (`0F B6 87 BB 51 00 00`) |
| `car+0x51BC`, `+0x51BD` | left and right indicators | `game+0xF5CA70` |

Writing them should switch a car's lamps without touching the time of day. Extra Options already drives hazards
through its own hook ([8.1](08-hooks-ui-camera-input.md#sites-you-must-leave-alone)), so leave that code alone and
write the bytes.

## 17.5 Shadows from lights

**Status:** proven in game: a placed spot light threw the car's shadow on the road in free roam.

The game can give four spot lights a shadow map each, and does so in its garages. In free roam it is switched off in
two places, and a mod can switch both on.

### The light set-up's switch — game+0x130837C

- **Address:** `game+0x130837C` (`0x14130837C`), in `CPresentation`'s light set-up (`game+0x1308210`).
  **Kind:** instruction hook. **Byte check:** `0F B6 D3 E8 4C A4 DE FF` (`movzx edx, bl`, then the call).
  **Status:** proven in game.
- **Does:** each frame the set-up reads `CPresentation`'s "Homespace" byte (`+0x2164`, set in the garage and the
  front end) into `bl` and hands it to the light manager, in `rcx` here. With the byte set, the manager keeps four
  shadow maps (`game+0x10F27D0` makes them or lets them go), picks the nearest lights whose preset has shadow
  type 2 (`game+0x10F565E`; the test is `83 79 70 02` at `game+0x10F576F`), and queues them for the shadow pass
  (`game+0x10EA670`, through `ShadowMapGeneratorAnthem11` slot 49, `game+0x1143B00`).
- **Lets a mod:** set `bl` to 1 at the hook while one of its lights wants a shadow, and only then.
- The maps' size is a power of two at `manager+0x3D8`, built as 10 (1,024 pixels:
  `41 C7 86 D8 03 00 00 0A 00 00` at `game+0x10B54EC`). 11 gives 2,048.

### The shadow pass's switch — game+0x11324DF

- **Address:** `game+0x11324DF` (`0x1411324DF`), in the shadow pass (`ShadowMapGeneratorAnthem11`,
  `game+0x1131950`; vtable `game+0x2E82B88`, the object's pointer at `game+0x36609A0`).
  **Kind:** instruction hook. **Byte check:** `80 BD 58 03 00 00 00 0F 84 BD 01 00 00 41 8B FC`
  (`cmp byte ptr [rbp+0x358], 0`). **Status:** proven in game.
- **Does:** the pass draws the queued lights' maps after the sun's when its fourth argument, kept at `[rbp+0x358]`,
  says so. At this instruction `r12` must be 0 and `r13` the pass's second argument.
- **Lets a mod:** make the test pass while it has lights queued. In logged runs the game's own flag was already on
  for many frames in free roam, and the hook supplied the rest.

### What gets a shadow

Read from the exe and the game's pixel shaders (offline only, apart from the car's shadow on the road):

- Only spot lights can have a shadow map. A round (point) light shines through everything: one under the car lights
  the cabin through the floor.
- Only cars are drawn into a light's shadow map by default (a slot is built to draw cars only,
  `game+0x111F5B0`). Trees and buildings throw no shadow from a placed light.
- World materials read the light's shadow map. Car paint in free roam does not, so a car doesn't shade itself or
  another car.
- The generator has four light-shadow slots (`+0x1E70`). With more than four lights asking, the nearest four win.
- **Soft shadows:** one shadow map gives a hard edge. Four lights close together in a cross, each with a shadow,
  should give a softer one, at the cost of all four slots (built, not yet judged in game).

## 17.6 The look: picture settings, colour grading and focus

### A camera's picture settings — camera+0x84

- **Where:** five floats at `camera+0x84` to `+0x98` of the active camera: **saturation, exposure, brightness,
  contrast, sepia**. **Kind:** data writes, from a hook on `CMultiCam::PostUpdate`
  ([8.2](08-hooks-ui-camera-input.md#cmulticampostupdate--game0xfe61c0)). **Status:** proven in game.
- **Does:** each frame the view asks the camera director for the picture's settings (its slot 47, called at
  `game+0xFDC47B`). The director (`game+0xFE3590`, slot 47 of `CMultiCam` and `ForzaMultiCam`) asks its active
  camera, `[director+0x208]`. A camera's version (`game+0x1034F90`, and five camera classes' own at
  `game+0x1034B30`, `+0x1034BF0`, `+0x1034CB0`, `+0x1034D70` and `+0x1034E30`, which all call it first) hands over
  these five values in place of its class's own when the camera's byte at `+0x111` is 1 (`game+0x1035075`). The
  renderer takes them at `game+0x112B420` and applies them at `game+0x114F8D0`.
- The game builds the five as zero, which leaves the picture as the time of day has it.
- **Gotcha: add, every frame.** The game clears the five and adds its own camera effects up into them on every
  camera update (`game+0x103E814`). Write once and the effect flickers; write over them and you lose the game's
  own. Add your amounts to what is there, after the game's camera update, each frame, and stop when another camera
  becomes the active one.
- **Byte check (`game+0xFDC47B`):** `48 8B 4F 40 48 8B 01 48 8D 54 24 50 FF 90 78 01 00 00`.
- **Not found yet:** the vignette. The camera has a sixth value that isn't used where the other five are. The
  final-picture shader has two vignettes (`VignetteTransform`, `ScaleOffsetPower`, `Color`), and what writes them
  is still to find.

### The colour cube — game+0x11941D0

- **Address:** `game+0x11941D0` (`0x1411941D0`), called once a frame for each view from `game+0xF975E3`
  (`0x140F975E3`; the colour-grade manager is `[r14+0x6C0]`). **Kind:** call site (`hook_call`).
  **Byte check (from `game+0xF975D8`):** `48 8D 55 C0 49 8B 8E C0 06 00 00 E8 E8 CB 1F 00`.
  **Status:** offline only (built and checked against the exe; not yet seen in game).
- **Does:** gives the view the cube of colours the final-picture shader looks every pixel up in
  (`txColourGrading`), after tone mapping and before the vignette and the camera's colour matrix. The answer holds a
  handle to the 3D texture, a "there is one" byte at `+0x38`, and the scale and offset the shader reads it with at
  `+0x30` and `+0x34` (15/16 and 1/32 for a cube of 16).
- The cube is the game's blend of **eight 16 x 16 x 16 maps** from `media\PostEffects.zip` (its `ColourGradingMaps`
  folder, `.swatchbin` files), picked by where you are, the weather and the time of day. The manager keeps the
  maps' names (the first two at `+0x68` and `+0x88`) and three weights: zone `+0x168`, weather `+0x16C`, night
  `+0x170`. The blend itself is a compute shader in the exe.
- **Lets a mod:** regrade the picture by colour. Let the game answer first, then swap the answer's texture for a
  cube of your own: the game's blend for this moment with your changes applied to every colour of it. A cube can
  hold any change that depends on a pixel's colour alone: keeping one colour and greying the rest, tuning one
  colour, a tint. Nothing in the manager is written, so with the hook off the view simply gets the game's cube.
- **Making the texture:** `game+0x1103A60` `(handle, name, width, height, depth, texels)` makes a handle's 3D
  texture from memory; the game makes its own `DebugIdentityColorCube`, 16 a side, with it (`game+0x10D8603`).
  `game+0x5D2900` `(to, from)` copies one texture handle over another. Make the cube again only when your settings
  or the game's blend change.

### Focus and aperture

The override block in [8.2](08-hooks-ui-camera-input.md#depth-of-field-without-a-hook-crenderthread) is read on the
render thread each frame, between `game+0xFA5E3A` and `game+0xFA5E80`: the post effects' photo-mode gate
(`rt+0x5F7`), the override flag (`rt+0x5AE`) and the forced enable (`rt+0x590`). The block is then copied for the
image processor (`game+0xFA5EEE`), with the override's focus and aperture (`game+0xFA5F0A`), and ends up as the two
bytes and three rows in 17.2. **Status:** proven in game.

## 17.7 Motion blur

The game's motion blur is **per object**. Each frame the renderer makes a list of up to 128 objects, each with two
4x4 matrices (where it was and where it is), and the blur pass smears each object's pixels by the move between its
two. Entry 0 is the camera, entries 1 to 32 are cars, and 97 world objects follow from entry 33. A mod can force the
blur on, and can make a car look as if it is moving by changing its entry.

### Is this frame blurred? — game+0xFA5E33

- **Address:** `game+0xFA5E33` (`0x140FA5E33`), in the render function for a view (`game+0xFA5CB0`; `r14` is the
  render thread, `rbp` its frame). **Kind:** instruction hook.
  **Byte check (from `game+0xFA5E2B`):** `40 B6 01 EB 03 40 32 F6 40 88 B5 28 52 00 00`. The hook sits on the last
  instruction, `mov [rbp+0x5228], sil`. **Status:** proven in game.
- **Does:** `sil` is the frame's answer. The game says yes when the render thread's byte `+0x5F7` is 0 (it is set in
  photo mode), when the byte at `rt+0x828` or the render settings say blur is on, and when the frame time is inside
  its limits. The 24 bytes at `rt+0x828` (the on/off byte, then the amount as a float at `+4`) become the image
  processor's blur settings.
- **Lets a mod:** set `sil` to 1 to force blur on for the frame, or to 0 to stop it.
- The frame's own copy of the view (`rbp+0xB80`, made by `game+0xF8A390`) holds two numbers the choice and the
  amount use: `view+0x464` (`rbp+0xFE4`) has to be above 0, and the amount is `rt+0x82C` times `view+0x194`
  (`rbp+0xD14`). `view+0x464` is a timer that starts again after menus, not a speed. The copy lives for this frame
  only.

### The blur list — game+0xFA6113

- **Address:** `game+0xFA6113` (`0x140FA6113`), in the same function. **Kind:** instruction hook.
  **Byte check (from `game+0xFA60EF`):**
  `48 8B 0D 82 0F F1 01 48 8B 01 41 B9 61 00 00 00 4C 8D 85 C0 19 00 00 48 8D 95 C0 39 00 00 FF 90 08 03 00 00 89 BD 80 51 00 00`.
  The hook sits on the last instruction, `mov [rbp+0x5180], edi`: the list is full and nothing has read it yet.
  **Status:** proven in game.
- **Does:** when the frame is blurred, the function fills two tables on its frame, 0x40 bytes an entry (row 3 of a
  matrix is the position in the world):

| Table | Holds | A car's entry comes from |
|---|---|---|
| `rbp+0x1180` | the **older** matrix | `CarPresentation+0x20` (car slot 0x4A0, `game+0x1304830`) |
| `rbp+0x3180` | the **newer** matrix | `CarPresentation+0x1A0` (car slot 0x80, `game+0x1389700`) |

- `CPresentation` (`[game+0x2EB7078]`) fills entries 1 to 32 from its car list (its slots 0x300 and 0x2F0), and 97
  world objects from entry 33 (slot 0x308). `game+0x10C1D10` then blurs each object.
- **Which entry is a car's:** the int at `CarPresentation+0x31C`. The game hands the numbers out afresh every frame
  in car-list order (`SetBlurId`, car slot 0x4F0, `game+0x130C180`: `89 91 1C 03 00 00 C3`), so every car in the
  list has an entry, parked or not, and its number changes as cars come and go. Read it each frame.
- **Lets a mod:** blur a car that is standing still. At the hook, move the car's entry in the **older** table back
  along the car's forwards axis by speed times frame time; the blur pass sees a move and smears the car as if it
  were driving. A parked car at a made-up 150 km/h smeared front to back in free roam. Check first that the entry's
  two positions equal `CarPresentation+0x50` and `+0x1D0`, and that they are within a centimetre of each other, so a
  car that really moves is left alone.
- **Gotcha:** searching the list by position finds the wrong object: some of the 97 world objects sit close to a
  car. Go by the car's own entry number.

### The render-side car — Presentation11::CarPresentation

`Car+0x4D38` is the car's presentation **interface** (`CCarPresentationDeferred`): every call on it is queued for
the render thread. The render-side object is `[interface+0x8]`.

- **Gotcha: two vtables.** The plain `Presentation11::CarPresentation` vtable is `game+0x2EC1450`, but the objects
  the game makes are a ref-counted wrapper whose vtable is `game+0x2EC2B70`, with the same functions in the same
  slots. A check that accepts only the first never accepts a real car.

| Offset | Meaning |
|---|---|
| `+0x20` | the older matrix (position at `+0x50`) |
| `+0x1A0` | the newer matrix (position at `+0x1D0`); `SetTransform` moves it to `+0x20` before writing a new one |
| `+0x300` | velocity (17.3); `SetVelocity` is car slot 0x1E8, `game+0x13AEAF0` |
| `+0x31C` | blur list entry |
| `+0x10C0` | `int[4]`, -1 where there is no wheel |
| `+0x10E0` | `float[4]`, each wheel's spin in radians a second (`SetTireRPM`, car slot 0x1C0, `game+0x13AE630`, stores rpm x 2π/60) |

- **Gotcha:** writing the velocity at `+0x300` does nothing on screen outside photo mode. Every reader scales it by
  the sub-frame time in 17.8, which is 0 unless photo mode is blending.
- **Where the velocity comes from:** a per-frame car update (`ForzaCar` slot 0x88, `game+0x2A7700`, the slot after
  `ForzaCar::Update` in [7.2](07-hooks-races-cars.md#forzacarupdate--game0x2a9400); `r14` = the car) asks the car's dynamics
  (`Car+0x4C08`, slot 0x288) and calls `SetVelocity` on the interface at `game+0x2A7E55`. An instruction hook at
  `game+0x2A7E4E` (`48 8D 55 10`, `lea rdx, [rbp+0x10]`) has the velocity at `[rbp+0x10]` and the interface in
  `rbx`. While the game is paused, cars run a lighter update instead (`ForzaCar` slot 0xA0, `game+0x291800`,
  `rsi` = the car), which sends the velocity at `game+0x291A2E`; a hook at `game+0x291A1E` (`48 8B CB`) sees it.
  The lighter update also runs outside photo mode, in the pause menu and on the map.
- **Which car the camera is on:** `game+0xF7B411` (`48 85 C0`, `test rax, rax`; `rdi` = the car) is where the car
  learns whether the camera is looking at it. It follows the camera, not the player: with other cars about it can
  flip between them. A mod that has a car of its own should hold it by pointer.
- **The car's axes:** the dynamics' slot 0x970 (`game+0x12CBED0`) hands out axis i from the row at
  `dynamics - 0x380 + i * 0x10`: 0 is the car's side, 1 up, 2 forwards.

## 17.8 Photo mode's shutter

Photo mode's shutter speed doesn't use the blur list. The game draws the scene several times a frame, each time
with every car moved along its velocity by part of the exposure, and blends the frames ("passive accumulation").
The live view blends this way too, not just the saved photo. An effect that is drawn once a frame therefore comes
out sharp over a blurred car in photo mode, which is worth knowing before you add one.

### The accumulation state — game+0x3661070

- **Where:** a static object at `game+0x3661070` (`0x143661070`); the game's getter is `game+0x11923E0`
  (`40 53 48 83 EC 30 48 C7 44 24 20 FE FF FF FF`). **Kind:** data reads. **Status:** proven in game.

| Offset | Meaning |
|---|---|
| `+0x00` | byte: a Big Shot picture is being taken (17.9) |
| `+0x70`, `+0x74` | the screen's width and height in pixels |
| `+0x84` | the mode: -1 none, 1 a Big Shot picture drawn in pieces, 2 photo mode's blend |
| `+0x88`, `+0x90` | the sample in hand, and how many there are |
| `+0x98`, `+0x9C` | the Big Shot piece in hand, and how many there are |
| `+0x1E8` | set when photo mode has asked for the blend |
| `+0x1EC` | the sub-frame count |
| `+0x20C` | byte: a sub-frame is being drawn |
| `+0x210` | this sub-frame's time in seconds |

- The shutter itself is a float from 0 to 1 at `game+0x3660B3C`, written by photo mode's camera effects (setter
  `game+0x32D6D0`).

### A sub-frame's time — game+0x10E09F3

- **Address:** `game+0x10E09F3` (`0x1410E09F3`), in the frame renderer's slot 0x2F0 (`game+0x10E0550`).
  **Kind:** instruction hook. **Byte check (from `game+0x10E09E3`):**
  `C5 FA 59 0D 51 01 58 02 C5 F2 59 15 4D 77 DC 01 C5 FA 11 97 10 02 00 00`. The hook sits on the last instruction,
  `vmovss [rdi+0x210], xmm2` (`rdi` = the state). **Status:** logged in game (the values were taken in every
  sub-frame); the pictures themselves not yet judged.
- **Does:** sets `+0x210` to sample x shutter x 1/60 for the sub-frame about to be drawn. The cars are drawn after
  it. Every reader of a car's velocity draws the car at position + velocity x that time, and
  `game+0x13AEB00` turns each wheel by its spin (`+0x10E0`) x that time, the right-hand wheels the other way.
- **Lets a mod:** give a parked car a speed in photos. On the render thread, at this hook, write the velocity you
  want to `CarPresentation+0x300` and the wheels' spin to `+0x10E0`, and put the game's own values back afterwards.
  Nothing else writes them while the game is paused.

## 17.9 Big Shot: very large pictures

**Status:** offline only. All of this is read from the exe and checked against it; none of it has been seen working
in game yet.

The game still carries Forza's old **Big Shot** renderer: asked for a picture so many screens wide and high, the
render thread draws it a piece at a time, smooths each piece over the same samples photo mode uses, and writes the
pieces into one picture file. Nothing in this build asks for one any more; the menu that did is gone.

### Asking for a picture — game+0xFA9F70

- **Address:** `game+0xFA9F70` (`0x140FA9F70`), `RequestLargeShot(iface, x, y, name, flag)`: slot 38 of the render
  thread's game-side interface (vtable `game+0x2E6CCA8`). **Kind:** direct call, on the game's thread.
  **Byte check:** `4C 89 4C 24 20 55 56 57 41 56 41 57 48 83 EC 60 48 C7 44 24`.
- **Finding the interface:** `CForza` is `[game+0x34ABA60]`; its render thread is at `+0x28`; the render thread's
  `+0x140` points at an object whose `+0x10` is the interface (the game's own route is `game+0xFAB090`).
- `x` and `y` are how many screens wide and high. `name` is a `std::string` handed over by address, which the call
  lets go of: it frees the text when it is 16 characters or longer, so keep the name shorter than that. `flag` is
  read as one byte.
- **Gotcha: the busy byte.** `CForza::Update` asks for each finished piece to be written only while the state's
  first byte is set (`game+0x226C06`: `E8 D5 B7 F6 00 80 38 00 74 7D`). Nothing in this build sets it, so the mod
  must, with the request; the renderer clears it itself when the picture is done (`game+0x1191819`: `C6 03 00`).
- **Where to ask from:** `PhotoModeScene::Update` (`game+0xDCF3E0`, slot 153 of vtable `game+0x2E16E20`) runs on
  the game's thread each frame of photo mode.
- **Afterwards:** photo mode's own blend has to be started again, `game+0x34DCF0` `(rt, n, step, flag)`.

### The picture file

| Address | What | Byte check |
|---|---|---|
| `game+0x1199060` | the file opened `(writer, name, width, height)` | `40 57 48 83 EC 60 48 C7 44 24 38 FE FF FF FF 48 89 5C 24 70` |
| `game+0x1191F10` | one finished piece written into it | `4C 89 4C 24 20 55 41 56 41 57 B8 70 20 00 00 E8 3C 5F D8 FF` |
| `game+0x118E330` | the file closed `(writer)` | `40 53 48 83 EC 20 48 8B D9 48 8B 09 48 85 C9 74 24 48 8B 01` |
| `game+0x11938E0` | how many samples a piece is smoothed over | `40 53 48 83 EC 20 48 8B D9 E8 E2 97 01 00` |

- The writer object, as the tile writer reads it: the file at `+0x00`, the picture's width `+0x1C` and height
  `+0x20`, bytes per pixel `+0x40`, where the pixels start in the file `+0x44`, bytes per row `+0x48`. Of the file
  object it calls slot 7 (move to a place) and slot 19 (write).
- **Lets a mod:** stand in for the file. Hook the three, hand the tile writer a file object of your own, and every
  piece lands in your memory, converted by the game's own code, to be saved in whatever format you like. The game's
  file is then never made.
- The three run on the render thread; the request is made on the game's thread. Keep one owner at a time.

### The photo watermark — game+0xDBCDF0 and game+0xDBCE70

- **Address:** `PhotoModeScene`'s `WatermarkLeft` (`game+0xDBCDF0`) and `WatermarkTop` (`game+0xDBCE70`), each
  `float f(scene)`. **Kind:** inline detours.
  **Byte check (both):** `40 53 48 83 EC 40 48 C7 44 24 20 FE FF FF FF C5 F8 29 74 24 30 48 8B D9`.
- **Does:** the photo page puts its watermark at (left, top) in the corner chosen at `scene+0x11D0`.
- **Lets a mod:** return a place far off the screen, and the game's own photos have no watermark.

## 17.10 Master address table

All for `forza_durango_release_final.exe` of 24 Nov 2015, image base `0x140000000`. Kinds: P pointer or data, C call
site, F function, I instruction, D direct call, R reference only.

| RVA | Address | Kind | What | Status |
|---|---|---|---|---|
| **Post-processing** | | | | |
| `game+0x10B11A0` | `0x1410B11A0` | R | the image processor built | offline only |
| `game+0x10F34B0` | `0x1410F34B0` | R | the post-processing constants' fill | proven in game |
| `game+0x10F3B8A` | `0x1410F3B8A` | I | the constants sent (`rdi` = the image processor) | proven in game |
| `game+0x10C18B0` | `0x1410C18B0` | R | the depth of field's three rows worked out | proven in game |
| `game+0x2DB4378` | `0x142DB4378` | P | `PixelShaderResource11` vtable | proven in game |
| `game+0x11047E0` | `0x1411047E0` | F | built-in shader getter (slot 28) | proven in game |
| `game+0x2E80CA0` | `0x142E80CA0` | P | table of built-in shaders, 16 bytes each | proven in game |
| `game+0x204DB90` | `0x14204DB90` | P | shader 55, the final picture, 12,872 bytes | proven in game |
| `game+0x1105480` | `0x141105480` | F | `PixelShaderResource11::Create` (slot 27) | proven in game |
| `game+0x10C8690` | `0x1410C8690` | D | the device's pixel shader wrapper | proven in game |
| `game+0x3660140` | `0x143660140` | P | the graphics device | proven in game |
| `game+0x10BBEE0` | `0x1410BBEE0` | R | lookup in the image processor's shader map | offline only |
| `game+0x10D1930` | `0x1410D1930` | R | the final-picture pass | offline only |
| `game+0xF97CE4` | `0x140F97CE4` | I | just before the final-picture pass is called | offline only |
| `game+0xF97CF0` | `0x140F97CF0` | I | just after it | offline only |
| `game+0x10D6F20` | `0x1410D6F20` | D | fetch a render target from the pool | offline only |
| `game+0x10EEC30` | `0x1410EEC30` | D | draw into a target | offline only |
| `game+0x10F2B40` | `0x1410F2B40` | D | give the pixel shader a picture | offline only |
| `game+0x10E4C60` | `0x1410E4C60` | D | draw one full-screen pass | offline only |
| `game+0x10D4F90` | `0x1410D4F90` | D | describe a target | offline only |
| **The car's constants** | | | | |
| `game+0x11C1390` | `0x1411C1390` | R | `CarScene::Renderer`'s constants' fill | proven in game |
| `game+0x11C1883` | `0x1411C1883` | I | its end, before the block is sent | proven in game |
| `game+0x1394A40` | `0x141394A40` | R | the car's slot 134, the fill's only caller | proven in game |
| `game+0x2EC1450` | `0x142EC1450` | P | `Presentation11::CarPresentation` vtable | proven in game |
| `game+0x2EC2B70` | `0x142EC2B70` | P | its ref-counted wrapper's vtable, which real cars have | proven in game |
| **Lights** | | | | |
| `game+0x2E7E600` | `0x142E7E600` | P | `LightManager` vtable | proven in game |
| `game+0x12FB182` | `0x1412FB182` | R | `CPresentation` keeping the manager at `+0x380` | proven in game |
| `game+0x10DD750` | `0x1410DD750` | D | `LoadPresets` (slot 1) | proven in game |
| `game+0x10F5510` | `0x1410F5510` | D | `UnloadGroup` (slot 2) | proven in game |
| `game+0x10C7E00` | `0x1410C7E00` | D | `CreateLight` (slot 3) | proven in game |
| `game+0x10E3680` | `0x1410E3680` | D | `DeleteLight` (slot 4) | proven in game |
| `game+0x10F0550` | `0x1410F0550` | D | `SetIntensity` (slot 5) | proven in game |
| `game+0x10F1C30` | `0x1410F1C30` | D | `SetPosition` (slot 6) | proven in game |
| `game+0x10F0DA0` | `0x1410F0DA0` | D | `SetRotation` (slot 7), a quaternion | proven in game |
| `game+0x10B5510` | `0x1410B5510` | R | the manager's constructor, with the eight fall-off curves | offline only |
| `game+0x13B6A90` | `0x1413B6A90` | R | the car lights update | proven in game |
| `game+0x13B78AC` | `0x1413B78AC` | C | its call | proven in game |
| `game+0xF74050` | `0x140F74050` | R | the car's reset, the only writer of its light switches | offline only |
| `game+0xF5C900` | `0x140F5C900` | R | the car handing its lights to the picture | offline only |
| **Shadows from lights** | | | | |
| `game+0x1308210` | `0x141308210` | R | `CPresentation`'s light set-up | proven in game |
| `game+0x130837C` | `0x14130837C` | I | the "Homespace" byte handed to the manager (`bl`) | proven in game |
| `game+0x10F27D0` | `0x1410F27D0` | R | the manager making or dropping its shadow maps | offline only |
| `game+0x10F565E` | `0x1410F565E` | R | the pick of lights with shadow type 2 | offline only |
| `game+0x10EA670` | `0x1410EA670` | R | the picked lights queued for the shadow pass | offline only |
| `game+0x2E82B88` | `0x142E82B88` | P | `ShadowMapGeneratorAnthem11` vtable | proven in game |
| `game+0x36609A0` | `0x1436609A0` | P | pointer to the generator | proven in game |
| `game+0x1131950` | `0x141131950` | R | the shadow pass | proven in game |
| `game+0x11324DF` | `0x1411324DF` | I | the pass's test of its "light shadows" flag | proven in game |
| **The look** | | | | |
| `game+0xFDC47B` | `0x140FDC47B` | R | the view asking the camera director for the picture's settings | proven in game |
| `game+0xFE3590` | `0x140FE3590` | R | the director's slot 47 | proven in game |
| `game+0x1034F90` | `0x141034F90` | R | a camera's slot 47 | proven in game |
| `game+0x103E814` | `0x14103E814` | R | the camera update clearing and re-summing the five values | proven in game |
| `game+0x11941D0` | `0x1411941D0` | R | the colour-grade manager giving a view its colour cube | offline only |
| `game+0xF975E3` | `0x140F975E3` | C | its call, once a frame for each view | offline only |
| `game+0x1103A60` | `0x141103A60` | D | make a 3D texture from memory | offline only |
| `game+0x5D2900` | `0x1405D2900` | D | copy one texture handle over another | offline only |
| **Motion blur** | | | | |
| `game+0xFA5CB0` | `0x140FA5CB0` | R | the render function for a view | proven in game |
| `game+0xFA5E33` | `0x140FA5E33` | I | "is this frame blurred" stored (`sil`) | proven in game |
| `game+0xFA6113` | `0x140FA6113` | I | the blur list just filled | proven in game |
| `game+0x2EB7078` | `0x142EB7078` | P | pointer to `CPresentation` | proven in game |
| `game+0x10C1D10` | `0x1410C1D10` | R | the blur of each object | offline only |
| `game+0x130C180` | `0x14130C180` | R | `SetBlurId` (car slot 0x4F0) | proven in game |
| `game+0x1304830` | `0x141304830` | R | a car's older matrix for the list (slot 0x4A0) | proven in game |
| `game+0x1389700` | `0x141389700` | R | a car's newer matrix (slot 0x80) | proven in game |
| `game+0x13AEAF0` | `0x1413AEAF0` | R | `SetVelocity`, render side (slot 0x1E8) | proven in game |
| `game+0x13AE630` | `0x1413AE630` | R | `SetTireRPM`, render side (slot 0x1C0) | proven in game |
| `game+0x2A7E4E` | `0x1402A7E4E` | I | the car's update about to send its velocity | proven in game |
| `game+0x291A1E` | `0x140291A1E` | I | the paused car update about to send its velocity | proven in game |
| `game+0xF7B411` | `0x140F7B411` | I | "is the camera on this car" answered | proven in game |
| `game+0x12CBED0` | `0x1412CBED0` | R | the car dynamics' axes (slot 0x970) | proven in game |
| **Photo mode's shutter** | | | | |
| `game+0x3661070` | `0x143661070` | P | the accumulation state | proven in game |
| `game+0x11923E0` | `0x1411923E0` | D | its getter | proven in game |
| `game+0x3660B3C` | `0x143660B3C` | P | the shutter, a float from 0 to 1 | proven in game |
| `game+0x32D6D0` | `0x14032D6D0` | R | the shutter's setter | offline only |
| `game+0x10E0550` | `0x1410E0550` | R | a sub-frame set up (frame renderer slot 0x2F0) | proven in game |
| `game+0x10E09F3` | `0x1410E09F3` | I | the sub-frame's time stored | proven in game |
| `game+0x13AEB00` | `0x1413AEB00` | R | wheels turned for a sub-frame | offline only |
| **Big Shot** | | | | |
| `game+0x34ABA60` | `0x1434ABA60` | P | pointer to `CForza` | offline only |
| `game+0x2E6CCA8` | `0x142E6CCA8` | P | the render thread's game-side interface, vtable | offline only |
| `game+0xFA9F70` | `0x140FA9F70` | D | `RequestLargeShot` (slot 38) | offline only |
| `game+0x226C06` | `0x140226C06` | R | `CForza::Update` reading the busy byte | offline only |
| `game+0xDCF3E0` | `0x140DCF3E0` | F | `PhotoModeScene::Update` (slot 153) | offline only |
| `game+0x34DCF0` | `0x14034DCF0` | D | photo mode's blend started again | offline only |
| `game+0x1199060` | `0x141199060` | F | the picture file opened | offline only |
| `game+0x1191F10` | `0x141191F10` | F | one piece written | offline only |
| `game+0x118E330` | `0x14118E330` | F | the picture file closed | offline only |
| `game+0x11938E0` | `0x1411938E0` | R | the sample count | offline only |
| `game+0xDBCDF0` | `0x140DBCDF0` | F | `PhotoModeScene` `WatermarkLeft` | offline only |
| `game+0xDBCE70` | `0x140DBCE70` | F | `PhotoModeScene` `WatermarkTop` | offline only |

## 17.11 Structures and offsets for this system

More shared layouts are in [11-structures.md](11-structures.md); the render thread's own fields are in
[8.2](08-hooks-ui-camera-input.md#depth-of-field-without-a-hook-crenderthread).

### The image processor

| Object | Offset | What |
|---|---|---|
| Image processor (no RTTI name) | `[+0x00]+0x30` | the graphics context |
| | `+0x28` | `std::map` of its built-in pixel shaders, by number |
| | `+0x230` | the size of the target being drawn into |
| | `+0x240` | the post-processing constants, 0x2330 bytes (the table in 17.2) |
| | `+0x2570` | the buffer the constants are sent through |
| | `+0x2580` | its own picture for slot 7 of the final pass |
| | `+0x2714` | byte: depth of field is on |
| | `+0x2732` | byte: focus and f-number given by hand, at `+0x2734` and `+0x2738` |
| `PixelShaderResource11` (`0x142DB4378`) | `+0xB8` | built-in shader number, -1 for one from a file |
| | `+0xF8` | the graphics card's shader |
| The view's final-picture routine (`r14`) | `+0x178` | the pool of render targets |
| | `+0x6A0` | the image processor |
| | `+0x6C0` | the colour-grade manager |

### Cars on the render side

| Object | Offset | What |
|---|---|---|
| `Presentation11::CarPresentation` (`0x142EC1450`, wrapper `0x142EC2B70`) | `+0x20` | older matrix (position at `+0x50`) |
| | `+0x1A0` | newer matrix (position at `+0x1D0`) |
| | `+0x300` | velocity |
| | `+0x31C` | blur list entry, handed out every frame |
| | `+0x10C0` | `int[4]`, -1 where there is no wheel |
| | `+0x10E0` | `float[4]`, wheel spin, radians a second |
| | `+0x1288` | its `CarScene::Renderer` |
| `CarScene::Renderer` | `+0x560` | the car's constants (`cb4`), 0x310 bytes |
| | `+0x6A0` | row 20-23: world-to-car, relative to the view's camera |
| | `+0x7D8` | row 39.z: how wet the car is |
| | `+0x860` | row 48: spare |
| `ForzaCar` | `+0x110` | its `CarInit` ([7.11](07-hooks-races-cars.md#making-a-car-createcar--game0x2cb550)) |
| | `+0x11D0` | the simulation |
| | `+0x4C08` | its dynamics |
| | `+0x4D38` | presentation interface; the render-side car is `[interface+0x8]` |
| | `+0x51A1` | byte: the headlight switch decides, not the time of day |
| | `+0x51A2` | byte: headlights on |
| | `+0x51BB` | byte: hazard lights |
| | `+0x51BC`, `+0x51BD` | bytes: left and right indicators |

### Lights and shadows

| Object | Offset | What |
|---|---|---|
| `CPresentation` | `+0x380` | the `LightManager` |
| | `+0x2164` | byte: "Homespace" (garage and front end) |
| `LightManager` (`0x142E7E600`) | `+0x3D8` | shadow map size as a power of two (10) |
| A light | `+0x20` | its rotation, a quaternion |
| `ShadowMapGeneratorAnthem11` (`0x142E82B88`) | `+0xC8` | a slot built to draw cars only |
| | `+0x1E70` | four light-shadow slots |

### The look

| Object | Offset | What |
|---|---|---|
| Camera director (`CMultiCam`) | `+0x208` | the active camera |
| A camera | `+0x84` | five floats: saturation, exposure, brightness, contrast, sepia |
| | `+0x111` | byte: 1 hands these over in place of the class's own |
| Colour-grade manager | `+0x68`, `+0x88` | names of colour maps |
| | `+0x168`, `+0x16C`, `+0x170` | weights: zone, weather, night |
| The cube's answer | `+0x30`, `+0x34` | scale and offset |
| | `+0x38` | byte: there is a cube |

### Motion blur and the shutter

| Object | Offset | What |
|---|---|---|
| Render thread | `+0x5F7` | byte: no blur and photo-mode post effects |
| | `+0x828` | byte: blur on; float at `+0x82C`: amount |
| The view render function's frame (`rbp`) | `+0x1180` | blur list, older matrices, 128 x 0x40 |
| | `+0x3180` | blur list, newer matrices |
| | `+0x5180` | the list's count |
| | `+0x5228` | byte: this frame is blurred |
| Accumulation state (`0x143661070`) | | the table in 17.8 |
