# 17. Hook reference: rendering, lights and post-processing

This chapter lists the game code behind the picture itself: the post-processing that turns the rendered scene into
the final picture, the shaders built into the exe, the car's shader constants, the lights and their shadows, colour
grading, motion blur, photo mode's shutter and the Big Shot renderer. It is organised by what you want to do, and
under each task it gives the hooks and game calls with their status. Sections 17.10 to 17.13 are reference: what the
post-processing does to a pixel, how a car is lit, the reflection cube maps and how to read a picture back. Read
[chapter 5](05-hooking.md) first for how to hook safely, and [chapter 16](16-game-loop.md) for which thread runs
what: almost everything here runs on the render side, one frame behind the game.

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
- [17.10 From scene to screen: the whole chain](#1710-from-scene-to-screen-the-whole-chain)
- [17.11 How a car is lit](#1711-how-a-car-is-lit)
- [17.12 Reflection cube maps](#1712-reflection-cube-maps)
- [17.13 Reading a picture back](#1713-reading-a-picture-back)
- [17.14 Master address table](#1714-master-address-table)
- [17.15 Structures and offsets for this system](#1715-structures-and-offsets-for-this-system)
- [17.16 The sky's own glow and limits](#1716-the-skys-own-glow-and-limits) (before 17.14)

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

| Throw a picture with a headlight or a placed light | 17.4: a picture in the beam |
| Make a car clean, muddy or wet | 17.3: dirt, mud and rain |
| Know why a part casts no shadow, or how glass is blended | 17.11: the passes of a car |
| Know what lights the garage and the Autoshow | 17.11: the garage and the Autoshow |
| Change the glow of the night sky or around the moon | 17.16 |
| Make placed lights cast shadows in free roam | 17.5 |
| Change exposure, contrast, saturation and the like for one camera | 17.6: a camera's picture settings |
| Regrade the picture's colours | 17.6: the colour cube |
| Set focus and aperture | [8.2](08-hooks-ui-camera-input.md#depth-of-field-without-a-hook-crenderthread), and 17.6 for how it reaches the image processor |
| Blur a car that isn't moving, or stop one blurring | 17.7 |
| Change what photo mode's shutter does | 17.8 |
| Take a picture larger than the screen | 17.9 |
| See every block of constants the game sends to the graphics card | 17.3: the constant-buffer wrapper |
| Act on one car in one view (the picture, not its shadow or reflection) | 17.3: a hook in the car pass |
| Tell which car the camera follows, on the render side | 17.3 |
| Work out what a change to exposure, bloom or the tone curve will look like | 17.10 |
| Know what a car's shaders are given: sun, sky and reflections | 17.11 and 17.12 |
| Save a render target's pixels | 17.13 |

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
  **Status:** the arguments are proven in game (every picture was read at the call, as in
  [17.13](#1713-reading-a-picture-back)); a pass drawn from here has not yet been seen working in game.
- **Does:** draws the final picture with pixel shader 55. Its arguments are the image processor, then 12 handles of
  pictures for the shader's slots 0 to 12 (slot 7 is the image processor's own), then the screen's rectangle. `r14`
  at the call is the render thread.

| Slot | Passed in | What | Pool kind | As seen at 2560 x 1440 |
|---|---|---|---|---|
| 0 | `rdx` | the scene, linear and high-range | 4 | full size, DXGI format 26 |
| 1 | `r8` | the bloom | 24 | a quarter each way, 26 |
| 2 | `r9` | the light rays, one channel | 32 | a quarter each way, 41 |
| 3 | `[rsp+0x20]` | the motion blur's velocity picture | 34 | half each way, 34 (two 16-bit floats) |
| 4 | `[rsp+0x28]` | the adapted brightness | 21 | 1 x 1 |
| 5 | `[rsp+0x30]` | the lens flare | 37 | half each way, 26 |
| 6 | `[rsp+0x38]` | not identified | | full size, 60 |
| 7 | not passed | the image processor's own, `processor+0x2580` | | |
| 8, 9 | `[rsp+0x40]`, `[rsp+0x48]` | the pictures blended in when `BlendAlphaBuffers` is set (spray and smoke) | 8, 9 | full size, 26 |
| 10 | `[rsp+0x50]` | not identified | 17 | full size, 53 |
| 11 | `[rsp+0x58]` | the depth picture (fetched at `game+0xF9789E`) | 6 | full size, 39 |
| 12 | `[rsp+0x60]` | the colour cube (17.6) | | 16 x 16 x 16 |

The pass binds its constants as `cb1` and the depth picture to slot 11 itself, every time
(`BA 0B 00 00 00 48 8B CB E8 5A 0C 02 00` at `game+0x10D1ED9`), so a replacement shader can count on both.

- **Lets a mod (unconfirmed):** draw a pass of its own just before the final picture and hand the result to its
  replacement shader in slot 13, which the game's shader doesn't use. The handles are on the stack at
  `game+0xF97CE4`, the instruction that loads the image processor for the call
  (`49 8B 8E A0 06 00 00 E8 40 9C 13 00 80 BD 78 0B 00 00 00`); `game+0xF97CF0` is just after the call, where slot
  13 should be emptied again. The pool's target of kind 35 is the depth of field's own working picture, which
  nothing needs again once the depth of field has drawn, so it can be borrowed for the pass.
- **Gotcha:** this was tried in game three times and the pass never drew, because the texture was taken from the
  wrong place in the handle (corrected below). It has not been run again since.

### What a pass is made of

**Status:** the handle, the texture inside it, the pool and the describing routine are proven in game (pictures
were read back through them, [17.13](#1713-reading-a-picture-back)). Drawing a pass with these calls is offline only.

Every one of the image processor's passes is put together from the same few calls:

| Address | Call | Does |
|---|---|---|
| `game+0x10D6F20` | `(pool, out, kind, n)` | copies the nth render target of a kind out of the pool, as a handle: 0x30 bytes, with the texture resource at `+0x28`. It doesn't check `n`; `game+0x10D73F0` `(pool, kind)` gives the count |
| `game+0x10EEC30` | `(processor, handle)` | draws into that target from now on, and keeps its size (width, height and one over each) at `processor+0x230` |
| `game+0x10F2B40` | `(processor, slot, handle)` | gives the pixel shader that picture in that slot |
| `game+0x10E4C60` | `(processor, vs, ps, ...)` | draws one pass over the whole target with those two of the image processor's shaders |
| `game+0x10D4F90` | `(texture, out)` | describes a texture: `out+0` is 2, 3 or 4 (1D, flat, 3D), width `+4`, height `+8`, depth `+0xC`, array size `+0x10` (6 for a cube map), levels `+0x14`, DXGI format `+0x18`, samples a pixel `+0x1C`, and a byte at `+0x24` that is 1 for a cube map |

**The texture is `0x168` into what the handle holds.** `[handle+0x28]` is a `TextureResource11`. The texture itself,
a `Texture11`, sits inside it at `resource+0x168`: the D3D texture at `texture+0x30`, the view a shader reads it
through at `texture+0x38` and the view it is drawn into through at `texture+0x48`. The describing routine wants
that `Texture11`, and so does anything that binds the picture. An earlier version of this guide gave `+0x38` from
the handle's pointer itself; that lands in the resource's own header, and a pass built on it never drew. The whole
chain of objects is in [17.13](#the-objects).

The graphics context keeps its functions in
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

### All of the car's constants

**Status:** the layout is proven in game (the block was read from running cars, and an offline renderer fed with
those bytes and the game's own shaders drew the same car to within a few per cent). Where each field comes from is
offline only.

The block is `CarScene::Renderer::CarParametersData`, the shaders' `carParamsCBuffer`. The fill first copies the
car's own parameter block (`car+0x1B70`, built by `game+0x13B3A70` from the car's slot 133) over the renderer's
(`renderer+0x90`), then builds the constants from that. Offsets below are into the block; add `0x560` for the
renderer.

| Block | Field | From |
|---|---|---|
| `+0x000` | `g_LightValues[20]`: the lamps, 20 rows | `car+0x1100` |
| `+0x140` | `g_CarInvWorldTransform` | `renderer+0x270`, turned on its side |
| `+0x180`, `+0x190` | `g_BBMin`, `g_BBMax`: the car's box | `renderer+0x250`, `+0x260` |
| `+0x1A0`, `+0x1A4`, `+0x1A8` | `g_DirtAmount`, `g_OilAmount`, `g_RubberAmount` | `car+0x131C`, `+0x1320`, `+0x1324` |
| `+0x1AC` | `g_AlphaScalar`: how solid the car is drawn | 0.25 while the byte at `car+0x310` is set, else the float at `car+0x314` (1.0 unless the car is fading; slot 38, `game+0x130B890`, sets it) |
| `+0x1B0` | `g_UseMirror` | the byte at `car+0x13C8` |
| `+0x1C0` | `g_BlurRimGeomBlend`: 1 swaps the wheels for their blurred, spinning version | `renderer+0x1D0` |
| `+0x1D0` | `g_BlurRimTexBlendAmounts[4]` | `renderer+0x1E0` |
| `+0x210` | `g_RotorHeatAmount`: the brake discs' glow | `renderer+0x220` |
| `+0x220`, `+0x230` | `g_TireRotationCos`, `g_TireRotationSin` | `renderer+0x4A8`, `+0x498` |
| `+0x240` | `g_CarLODLessThan[2]`: eight 0-or-1 floats, "the level of detail is at most -1, 0, 1, 2, 3, 4", then two zeros | worked out in the fill from the byte at `renderer+0x4CC` |
| `+0x260`, `+0x264` | `g_HoodMorphDamageScalar`, `g_HoodScrapeDamageScalar` | `renderer+0x4B8`, `+0x4BC` |
| `+0x268`, `+0x26C`, `+0x270` | `g_WindshieldReflectionFadeStart`, `FadeEnd`, `MaxAmount` | `renderer+0x4C4` and `+0x4C0`, each halved; `+0x4C8` |
| `+0x274` | `g_IsOpenCockpit` | the byte at `renderer+0x500` |
| `+0x278`, `+0x27C` | `g_RainAmount`, `g_WetMudAmount` | `car+0x1328`, `+0x132C` |
| `+0x280` | `g_TireRotationAsScalar` | `renderer+0x4D0` |
| `+0x290`, `+0x2A0` | `g_HeightFogParams`, `g_DistanceFogParams` | `renderer+0x4E0`, `+0x4F0` |
| `+0x2B0` to `+0x2EF` | the windscreen's rain | `car+0x4F8` to `+0x537` |
| `+0x2F0` | `g_UniqueIdentifier` | a word from the car's slot 122 |
| `+0x2F4` | `g_RadiosityScale` | `car+0x1330`, written by slot 157 (`game+0x13B8280`) |
| `+0x300` | spare (above) | |

- Seen in free roam: a clean, dry car at speed had dirt 0, oil 0.12, the rim blend 1 on all four wheels and a rotor
  heat of about 0.1; a parked car 9 m from the camera had `g_CarLODLessThan` = (0, 0, 1, 1), (1, 1, 0, 0), which is
  level of detail 1.
- The buffer is bound to slot 4 by `game+0x11B2A30` `(renderer, context owner, depth only)`, called in the car pass.
- Who fills the lamps at `car+0x1100` has not been found.

### Dirt, mud and rain: who sets them

**Status:** the path is offline only; the wetness row itself is proven in game (above).

| Value | Set by | At | Reaches the shader as |
|---|---|---|---|
| dirt | `ForzaCar::Update` (`game+0x2A7700`) from `ForzaCar+0x5AE8`, through `SetDirtAmount` (presentation slot 0x268, `game+0x13A9C40`) | `car+0x131C` | `g_DirtAmount` |
| **mud** | the same, from `ForzaCar+0x5AEC`, `SetMudAmount` (0x270, `game+0x13AB9D0`) | `car+0x1320` | **`g_OilAmount`** |
| rubber | the same, from `ForzaCar+0x5AF0`, `SetRubberAmount` (0x278, `game+0x13AD8A0`) | `car+0x1324` | `g_RubberAmount` |
| rain | the weather, once a frame for every car (slot 0x4E0, `game+0x13B8750`) | `car+0x1328` | `g_RainAmount` |
| wet mud | the same | `car+0x132C` | `g_WetMudAmount` |

- All five run from 0 to 1, and a clean, dry car has 0 in each. There is no "oil" in the game: the constant of that name
  is the mud. `carpaint_2colorlerp`, the paint shader read for this, uses oil, rain and wet mud but not dirt or rubber.
- **Mud** grows while the car drives on the surface its byte `ForzaCar+0x4FFC` marks (likely mud), faster with speed, and
  rain washes it off.
- **To set dirt, mud or rubber,** write the `ForzaCar` fields: the update sends them again every frame, so a value
  written on the render side doesn't last.
- **Nothing calls `SetRainAmount` on a car.** The slot is there (0x280, `game+0x13AD430`), but rain comes from
  `WeatherManager::Update` (`game+0x19848B0`): rain is the value at `WeatherManager+0xD8`, which eases towards the weather's
  own, and wet mud the one at `+0x18`. `CPresentation::UpdateWeatherSettings` (`game+0x130D6F0`) hands both to every car. To
  keep one car dry, clear its two fields after slot 0x4E0 has run.
- **Indoors every car is dry.** `CPresentation::SetIsInterior` (slot 0x240, `game+0x130BFC0`) sets the byte at `+0x2164`, and
  while it is set the weather handed on is clear and the cars' rain and wet mud are zeroed.
- Where the dirt shows is data: the car's splatter mask, the material's mud settings, and the flags of each model
  (next).

### The blocks for each model and each mesh

**Status:** the layouts are proven in game (read for every mesh of three cars in one frame); the writers are offline
only.

A car is drawn as several models (71 for one race car at its nearest level of detail), each with meshes. Three more
constant buffers go with them.

**`carModelStaticParamsCBuffer`, slot 11:** 40 bytes at `model+0x240`, ten whole numbers. A model is a
`CarScene::CarRenderModel11` (vtable `game+0x2EA8B68`). The buffer is made once from these bytes and shared between
models that have the same ones (model slot 17, `game+0x11C0E40`; kept at `model+0x2C0`).

| Offset | Field |
|---|---|
| `model+0x240` | `g_WheelIndex`: 0 to 3 on a wheel's models, -1 on the rest |
| `+0x244` | `g_UseInteriorReflections` |
| `+0x248` | `g_ReceivesDamage` |
| `+0x24C` | `g_ReceivesTireDeformation` |
| `+0x250`, `+0x254`, `+0x258` | `g_ReceivesDirt`, `g_ReceivesOil`, `g_ReceivesRubber` |
| `+0x25C`, `+0x260` | `g_ReceivesImpactMask`, `g_ReceivesSplatterMask` |
| `+0x264` | `g_ReceivesRain` |

On that race car 44 of the 71 models took damage, dirt, oil, rubber, impact, splatter and rain; the wheels' models
took dirt, oil and rubber only. A model that should stay clean or dry is one whose flags are 0.

The flags come from the model's entry in the carbin
([its fields](10-file-formats.md#carbin-version-5-model-version-15)), so they are fixed for the car: weather, a wash or
the garage don't change them (offline only).

**`carModelDynamicParamsCBuffer`, slot 8:** 0x50 bytes at `model+0x270`: `g_InteriorReflectionMatrix`, then
`g_PartDamage` at `model+0x2B0` and `g_IsPartBroken` at `model+0x2B4` (written by the model's slot 22,
`game+0x11B3010`). Its wrapper is at `model+0x2D0`.

**`poseCBuffer`, slot 9:** 0x120 bytes for each bone of a pose, bound for each mesh that is drawn. The game keeps no
lasting copy of its own; `game+0x13EF850` `(poses, out, bone)` builds it on the stack:

| Block | Field |
|---|---|
| `+0x00` | `g_WorldMatrix` |
| `+0x40` | `g_InvWorldMatrix` |
| `+0x80` | `g_ObjectToWorldNormalMatrix` |
| `+0xC0` | `g_LocalMatrix` |
| `+0x100` | `g_WorldTranslation` and `g_UseInstancing` |
| `+0x110` | `g_GroundReflectionPlane` |

`game+0x13F5790` `(poses, context owner, bone)` sends it, and skips the send when the pose's stamp says it was
already filled this frame. One race car had 20 different poses among 261 meshes: 147 meshes rode on the body's, and
the wheels, hubs and wing parts carried their own.

### The constant-buffer wrapper

**Status:** proven in game.

Every constant buffer the game fills is a `ConstantBuffer<T, mode>` over a `BaseConstantBuffer` (vtable
`game+0x2EA83C8`). There are 104 such classes and all share one update routine: slot 1 of each is the thunk
`game+0x18B7C50`, a jump to `game+0x11B3340` `(wrapper, context owner, data)`.

| Offset | What |
|---|---|
| `+0x08` | mode: 0, 1 or 2 |
| `+0x0C` | size in bytes |
| `+0x10` | the buffer, as the list of one the bind calls take (`game+0x11348D0` returns `wrapper+0x10`) |
| `+0x18` | modes 1 and 2: the buffer's own memory |

| Class | Slot | Bytes |
|---|---|---|
| `ConstantBuffer<CarLS::CarLightScenarioCB, 0>` (`game+0x2EC0B60`) | 3 | 0x4740 |
| `ConstantBuffer<CarScene::Renderer::CarParametersData, 1>` (`game+0x2EA8E00`) | 4 | 0x310 |
| `ConstantBuffer<CarScene::CarModelDynamicRenderParameters, 1>` (`game+0x2EA8840`) | 8 | 0x50 |
| `ConstantBuffer<std::array<__m128,18>, 1>` (`game+0x2E7FC98`) | 9 | 0x120 |
| `ConstantBuffer<std::array<__m128,53>, 1>` (`game+0x2E7E518`) | 2 | 0x350 |

- **Lets a mod:** see every block the game sends through update, with its size, from one hook on `game+0x11B3340`.
  **Byte check:** `48 89 5C 24 08 48 89 74 24 10 57 48 83 EC 50 8B 41 08 49 8B F0 48 8B FA`.
- **Gotcha: the car's blocks don't come through update.** While the byte at `game+0x3660B45` is 1, which is how the
  game starts unless it is given a `worldfence` setting, the car's constants, the model's changing block and the
  poses are copied straight into the buffer's own memory at `[wrapper+0x18]`. A hook on update sees the global and
  light scenario blocks and never these three. Read them at `[wrapper+0x18]` instead: the last bytes written stay
  readable there. The car's wrapper is at `renderer+0x870`.

### Cars are drawn from lists made ahead

**Status:** proven in game.

A hook on the routine that draws a car model mesh by mesh (`game+0x11AB150`, or its sister for the body,
`game+0x11AB6F0`) never runs in ordinary play: a frame with 22 car passes met it 0 times. The game's setting
`enablecardrawbundles`, the byte at `game+0x2E834E2`, is 1 by default, and with it the car pass has the graphics
context run a list of draws made ahead of time (`game+0x1194A50` fetches it). The mesh-by-mesh routines only run
with the setting off.

What those routines would walk is still there to read, without drawing anything:

| What | Where |
|---|---|
| the car's models, `M` | `[renderer+0x28]` |
| the level of detail being drawn | the signed byte `M+0xA6` |
| the list for a kind of pass `k` (0 to 3) | `M + 0x18F8 + k*0xBE0 + (lod+1)*0x10` |
| a list | head node at `+0`, count at `+8`; a node's next at `+0`, its entry at `+0x10` |
| an entry | `+0` the model, `+0x10` the mesh, `+0x28` the part |
| the mesh's pose number | the word at `mesh+0x122` |
| the poses' owner | `[part+0x58]`; its frame number is the dword at `+0x10` |
| a pose's entry | `[owner+0xC0] + number*0x40`: `+0` the frame it was filled for, `+8` its buffer's wrapper |

Poses and model blocks are refreshed once a frame for each car by `game+0x11C0620`, from lists of what changed.

### A hook in the car pass — game+0x139BF69

- **Address:** `game+0x139BF69` (`0x14139BF69`), `movzx r8d, byte ptr [rsi+0x2D0]`, in the car pass
  (`Presentation11::CarPresentation` slot 120, `game+0x139B3A0`), just after the car's light scenario has been
  applied and before the car's constants are bound. **Kind:** instruction hook.
  **Byte check:** `44 0F B6 86 D0 02 00 00 41 C0 E8 06 41 80 E0 01`. **Status:** proven in game.
- **Does:** runs once for each car, for each pass that draws it; the picture itself and the car shadow passes were
  seen in game. Everything a car's shaders are about to be given is within reach:

| What | Where at the hook |
|---|---|
| the car | `r15` |
| the view's parameters | `rsi`: the view matrix at `+0x10`, the projection at `+0x50`, near and far at `+0x2B0` and `+0x2B4`, the kind of pass at `+0x2B8`, flag bytes at `+0x2D0` to `+0x2D5` |
| the context owner | `rbx` |
| the light scenario | `[rbp+0x28]`; it is the full car one when its vtable is `game+0x2EC0B78` ([17.11](#1711-how-a-car-is-lit)) |
| the light scenario's block | scenario`+0x1240`, 0x4740 bytes, complete at this point |
| the global block | `[game+0x3660180]+0x50`, 0x350 bytes |
| the car's constants | `[r15+0x1288]+0x560` |
| the two reflection cube maps | handles on the stack at `rbp+0xD0` (diffuse) and `rbp+0xA0` (specular) ([17.12](#1712-reflection-cube-maps)) |

- **Is it the picture itself?** The scenario is the full car one, the view (scenario `- 0x500`) has mode 3 at
  `+0x234`, and the flag byte at `rsi+0x2D0` has neither bit `0x40` (depth only) nor bit 8. In one frame at speed
  the hook ran 33 times and 6 of those were the picture itself; the rest were shadow passes.
- **Lets a mod:** read or change what one car is drawn with in one view, knowing both the car and the view. The
  fill of the car's constants (above) knows the car but no view.

### Which car the camera follows

**Status:** proven in game.

- The byte at `car+0x319` is 1 on the car the camera follows. The game's own name for its setter is
  `SetCameraFocusedOnCar` (`game+0x130B910`: `88 91 19 03 00 00 C3`).
- The cars are a list of pointers from `[CPresentation+0x40]` to `[CPresentation+0x48]`, and `game+0x13040B0`
  `(CPresentation, int* out)` gives the followed car's index in it.
- Both follow the camera, not the player: in a replay or while spectating they name another car.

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
- **Projected texture** (`Light_ProjectedTexture`): the path of a picture thrown by the light (next).

### A picture in the beam

**Status:** offline only. Read in the code, the car shaders and the presets of all 354 stock cars; a picture of your own
has not been tried.

- **The file is an ordinary `.swatchbin`** ([10.8](10-file-formats.md#108-textures-swatchbin)). The two that stock cars
  use are 512 x 512 BC7 sRGB with all their mips, in `cars\_library\Textures.zip` under
  `headlight_projections/swatches/`, beside seven that no preset names.
- **The path must end in `.swatchpre`**, start with a slash and use forward slashes, without `game:/media`:
  `/cars/_library/textures/headlight_projections/swatches/<name>_<guid>.swatchpre`. The loader (`game+0x10DDC00`) looks for
  `.swatchpre` in the text, cuts the path there, puts `game:/media` in front and `.swatchbin` behind. Without that
  ending it loads nothing and says nothing.
- **It multiplies the light's color.** Black cuts the beam, colors tint it, a white picture changes nothing. Alpha isn't
  read, and only the largest mip is used. It works inside the cone only, after the cone's soft edge.
- With z along the beam, `uv = (x / z, -y / z) * k + 0.5`, so the top of the picture is up in the light's own frame. k
  likely comes from the cone angle, so that the picture just fills the cone.
- All pictures in use share one texture array (t100, `g_ForwardPlusProjectedTexture`) of **16 places at most**. What
  happens with more, and how pictures of different sizes share it, isn't known.
- A first test costs little: name the unused stock picture `headlight_beam_projectionheighttest`, a hard-edged test
  pattern, in a preset.
- The shader code read is the spot light's. Whether a point light takes a picture isn't known.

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
- **The vignette is not a camera setting.** The final-picture shader has two, one for the top of the screen and one
  for the bottom, and their numbers come from `dynamicpost\Presets.xml`
  ([17.10](#tone-curve-grading-vignette-and-the-colour-matrix)). The camera has a sixth value that isn't used where
  the other five are.

### The colour cube — game+0x11941D0

- **Address:** `game+0x11941D0` (`0x1411941D0`), called once a frame for each view from `game+0xF975E3`
  (`0x140F975E3`; the colour-grade manager is `[r14+0x6C0]`). **Kind:** call site (`hook_call`).
  **Byte check (from `game+0xF975D8`):** `48 8D 55 C0 49 8B 8E C0 06 00 00 E8 E8 CB 1F 00`.
  **Status:** proven in game.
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

**Status:** proven in game: pictures many screens wide and high, taken and saved this way, and the game's own
photos without their watermark.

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

## 17.10 From scene to screen: the whole chain

17.2 says where to hook the post-processing. This section says what it does to a pixel, in order, with the numbers,
so that a mod can predict the picture, or work out offline what a change will look like.

**Status:** read from the exe, the shaders built into it and the game's data. It was then checked against the game
twice: one frame's scene picture and constants were captured in free roam, and the game's own two final shaders, run
offline on that scene with those constants, gave the same picture as the formulas below to within one step of 255.
Entries marked **seen in game** are values read from those frames. One gap is still open and is at the end.

### The passes, in order

For one frame of free roam with no depth of field and no motion blur:

1. **The scene** is drawn into a linear, high-range picture: DXGI format 26 (R11G11B10 float), one sample by the
   time the post-processing reads it (seen in game).
2. **Metering and the bloom's bright-pass**, compute shader 26. It writes a quarter-size copy of the scene, the
   bloom's "hot" picture at a quarter size, and the mean brightness of every tile of 32 x 32 pixels:
   `hot = E * clamp(lum - BloomCutoff, 0, LargeCap) * colour / lum`, with
   `lum = dot(colour, (0.212671, 0.71516, 0.072169))` and `E` the exposure (step 6).
3. **Adapted brightness**, compute shader 27: the plain mean of the tiles (no histogram and no log average), eased
   in once a frame with no frame-time term, `L = L_old + rate * (mean - L_old)`. The result is a picture of one
   pixel.
4. **Bloom**: a small blur (compute shader 28: 15 taps each way, about 10 screen pixels wide) and a wide glow
   (shaders 30, 29 and 31: a second threshold, six halvings, then back up, blending each level into the finer one),
   added together by shader 32.
5. Light rays, lens flare, depth of field and the velocity picture (pixel shaders 65 to 72).
6. **The final picture**: one draw over the whole screen with vertex shader 11 and pixel shader 55
   ([17.2](#the-final-picture-pass--game0x10d1930)). Inside the pixel shader, in this order:
   1. scene + bloom. The bloom is added before the exposure, and was already multiplied by it once.
   2. Light rays and lens flare, when on (`LightRayParams1.w`, row 28, above 0; row 548.x).
   3. **Exposure and tone curve:** `x = c * E`, then `c = f(x) / f(W)` (below). Not clamped: values above the white
      point come out a little above 1.
   4. **Colour grading:** the colour cube ([17.6](#the-colour-cube--game0x11941d0)), looked up with the tone-mapped
      **linear** colour.
   5. **Vignette** (below).
   6. **Colour matrix:** three rows of four, `c = M . (c, 1)` (below).
   7. **sRGB encoding, in the shader:** `c < 0.003131 ? 12.92 c : 1.13005 sqrt(c - 0.00228) - 0.13448 c + 0.005719`.
      The shader writes encoded numbers, so the target is a plain one and nothing applies gamma after it.

The anti-aliasing resolve is the pass before the final one (vertex shader 11, pixel shader 35): it tone-maps each
sample, averages, and undoes the tone map, so edges are filtered as they will look and flat areas don't change.

The compute shaders are built into the exe like the pixel shaders, in a table of their own at `game+0x2E80980`
(16 bytes an entry: the blob, then its length). The routine that runs the metering and bloom is `game+0x10BF5A0`.

### Where the constants come from

The final shaders read the block of 17.2 (`ImageProcPostProcessConstBuffer`). The fill, `game+0x10F34B0`, takes
its numbers from a per-view settings object (0x600 bytes, built by `game+0x114E510`), and three things write that:

- **The track's settings** (`media\tracks\AnthemTrackSettings.xml` on the mainland, read by
  `CTrackPresentation::Serialize`, `game+0x1144320`), copied into the view by `game+0x112B7C0`.
- **The time of day**, which overwrites parts of the track's settings first (`CTrackPresentation` slot 82,
  `game+0x135A7E0`): every bloom value and the exposure keys and f-stops, from `media\timeofday\xboxone\*.fxb`. So
  the XML's own `ToneMapAdaptiveExposure` and `bloom...` values never reach the screen.
- **DynamicPost** (`media\dynamicpost\Presets.xml`), applied to the view by `game+0x112B500`: both vignettes, the
  tone curve's numbers and the names and weights of the colour cube's maps.

| Row | Name | Clear midday on the mainland | From |
|---|---|---|---|
| 0 | `BloomValues` = (cutoff, large cutoff, 1/255, 4) | (0.74, 0.9, ..) | time of day: `PostProcess.Bloom.Cutoff`, `.LargeBlurCutoff` |
| 2 | `FilmicParams1` = (W, A, B, C) | (11, 0.301, 0.1, 0.2) | `Presets.xml`, `defaultDryDayTonemap` (seen in game) |
| 3 | `FilmicParams2` = (D, E, F, exposure) | (0.2, 0.001, 0.3, 0) | the same; photo mode's exposure slider is added to the fourth |
| 4 | `FilmicParamsE` = (C B, D F, D E, E/F) | | worked out in the fill |
| 5 | `TonemapAdaptiveLuminanceKeys` | (10, 20, 55, 400) / 255 | time of day: `PostProcess.Tonemap.Luminance0..3` |
| 6 | the f-stops at the keys | (2.8, 2.1, 1.35, 0.7) | time of day: `PostProcess.Tonemap.FStopBias0..3` |
| 7 | `TonemapAdaptiveParams` = (rate, on) | (0.035, 1) | the track's `ToneMapeDelay` and `TonemapEnabled`. The rate is 1 on a camera change and 0 while photo mode holds the picture |
| 8-10 | the vignette at the top of the screen | | `Presets.xml`, `defaultDryDayVignette`, built by `game+0x10F3150` |
| 11-13 | the vignette at the bottom | | the same |
| 14-16 | `ColorTransform` | the identity (seen in game) | built by `game+0x10EE140` (below) |
| 28 | `LightRayParams1` | | `.w` above 0 turns the light rays on |
| 552 | `ColourGrade` = (offset, scale, on) | (1/32, 15/16, 1) | |
| 554-561 | `BloomKernel` | 8 weights; the 15 taps sum to 0.4 | time of day: `PostProcess.Bloom.SmallBlurScale` |
| 562 | `BloomBlurParams` = (large scale, spread, large cap, small cap) | (0.25, 0.7, 2.5, 0.694) | time of day: `PostProcess.Bloom.LargeBlurScale`, `.LargeBlurSpread`, `.LargeCap`, `.SmallCap` |

- The track's XML has a tone curve of its own (`filmicTone`, with E = 0.01). The frames captured in game had the
  `Presets.xml` set, E = 0.001, so DynamicPost is applied last.
- `media\timeofday\TimeOfDay.xml` and each world's `ribbon_00\TimeOfDay.xml` hold a `<posteffects>` block with tone,
  brightness and contrast values. None of its element names is in the exe, so it looks unused (offline only).
- The cockpit camera has keys, bloom and a tone curve of its own; the game switches to them when the view's byte at
  `+0x60` is set.

### Exposure

The game meters and picks an exposure between four keys. With the adapted brightness `L`, the keys `k0..k3` and the
f-stops `s0..s3`: take the segment `L` falls in (below `k1`: 0 to 1; from `k2`: 2 to 3; otherwise 1 to 2),
interpolate the f-stop along it with the position clamped to 0..1, add the tone curve's exposure value (row 3.w),
and `E = 2^stops`.

| Time (Clear) | Keys, of 255 | F-stops |
|---|---|---|
| 08:00 | 3.3, 12, 48, 400 | 3.27, 2.23, 1.32, 0.9 |
| 10:00 to 14:00 | 10, 20, 55, 400 | 2.8, 2.1, 1.35, 0.7 |
| 15:00 | 7.5, 17.75, 55, 400 | 3.03, 2.2, 1.325, 0.714 |
| 17:00 | 2.5, 13.25, 55, 400 | 3.5, 2.5, 1.25, 0.742 |
| 19:00 | 0, 4, 48.6, 400 | 4.27, 3.21, 1.66, 1.06 |
| 00:00 | 0, 1, 4.5, 11 | 5.53, 4.8, 3.96, 3.69 |

- At midday that is x6.96 for a mean brightness of 0.039 or less, x4.29 at 0.078, x2.55 at 0.216 and x1.62 at 1.57
  and above. The exposure follows the scene only a little, so a brighter scene makes a brighter picture.
- It moves 3.5 % of the remaining way each frame (half way in 20 frames) and jumps at a camera cut.
- Seen in game: a road verge by trees at about 16:00 metered 0.075; a coast motorway in low sun 0.083. An open,
  sunlit view meters far lower than a guess of "mid grey" would suggest.
- The f-stops are multiplied by a per-player value on the way (`game+0xFB4A14`); it was 1 in the frames captured.
- `CameraExposureRange` in the track's settings is stored in the view and never read by the fill.

### Tone curve, grading, vignette and the colour matrix

**Tone curve.** Hable's filmic curve, `f(x) = (x (A x + C B) + D E) / (x (A x + B) + D F) - E/F`, with W 11, A 0.3,
B 0.1, C 0.2, D 0.2, E 0.001, F 0.3, divided by its value at the white point. Against the textbook numbers this has
a much stronger shoulder and a short toe: bright and flat. At an exposure of x2.3 a scene value of 0.18 lands near
172 of 255, 0.5 near 232 and 1.0 near 251, so 1.0 is "a white thing in full sun". The frames captured in game ran
at about twice that exposure, so everything sat higher still.

**Grading.** By day in dry weather every one of the eight maps blended into the colour cube is `DryDay` (wet days
use `Wet`, nights `NightGeneric`; the night blend is 0 from 06:00 to 21:00), so the cube is `DryDay` itself (seen
in game). It is a gain of about 1.07 that clips at 238 of 255, with a slight loss of saturation. The cube has 16
steps over the linear range, so its first step spans sRGB 0 to 72: it cannot hold a fine change in the darks.

**Vignette.** There are two sets of numbers, for the top and the bottom of the screen, blended by how far down the
pixel is. With `p = uv - 0.5`: `d = (dot(T.xy, p), dot(T.zw, p)) + pos`, `f = min((d.d)^power, 1) * colour.a`,
`c = lerp(c, saturate(c + colour.rgb - 1), f)`. On a 16:9 screen `f` is 0.01 at the centre, 0.05 at the middle of
the sides, 0.56 at the top edge, 0.60 at the bottom edge and 0.7 in the corners, and the stock colours take `f`
times a half off every channel. Every region's dry-day preset uses the same numbers:

| | Angle, scale | Position | Power | Colour |
|---|---|---|---|---|
| Top | 0, (0.31, 2.958) | (-0.08, 0.575) | 1.5 | (0.5, 0.5, 0.65, 0.76) |
| Bottom | 0, (0.418, 4.0) | (0.084, -1.122) | 1.8 | (0.5, 0.5, 0.5, 1.0) |

**Colour matrix.** `game+0x10EE140` builds it from the view's settings:

```text
S = saturation * I + (1 - saturation) * rows(luminosity)      saturation: view+0x1A8
M = (1 + contrast) * S;  offset = brightness - contrast / 2   contrast: view+0x1E4, brightness: view+0x1E0
M, offset *= postMod, for each output channel                 view+0x1C0
M, offset *= (1 - fade.a);  offset += fade.a * fade.rgb       a colour for screen fades
```

In free roam it is the identity (seen in game): saturation 1, contrast 0, brightness 0. These are the numbers a
camera's picture settings end up in ([17.6](#a-cameras-picture-settings--camera0x84)).

### Bloom, in numbers

- The small blur starts at a scene brightness of 0.74. The wide glow needs the exposed excess to pass 0.9 as well,
  about 1.1 in the scene at midday.
- The small blur gives back at most about 0.11, however bright the source; the wide glow at most about 1.2.
- So a small glint, such as the sun on chrome, hardly blooms: a highlight of 4 x 4 pixels adds about 0.04 at its
  centre. A blown-out area 40 pixels across gets a soft halo of about 0.1 ten pixels outside it. White paint in the
  sun adds under 0.09 to itself, which the curve's shoulder hides. (These three are from a rough model of the
  blur; the thresholds, caps and scales are read from the game.)
- At night the cutoff rises to 2.0 and the wide glow's scale falls to 0.

### Photo mode's sliders

Offline only. `game+0x32C400` applies them. Contrast and brightness are `sign(v) |v|^3` with `v = 2 (slider - 0.5)`
(`game+0x1166BA0`, `game+0x1166C40`): 0 at the default, and the "High contrast" preset comes to only +0.16.
Exposure adds up to 4 stops above the middle and takes up to 2 off below it. Colour scales the saturation,
`(v + 1) * base * (1 - sepia)` (`game+0x1166C00`).

### Still open: the screen is 1.2 times brighter

In both captured frames the window on screen was brighter than this chain makes it from the scene picture, by the
same amount: an exposure 1.2 times higher fits every brightness band to within about 2 steps of 255 (x5.55 where
the keys give x4.65; x9.2 where they give x7.53). The light rays, lens flare, bloom, spray and smoke pictures,
motion blur and Windows' HDR were each ruled out with the second frame. What is left is either an input to the
exposure that the capture read wrongly, or something that lifts the picture after the final shader (the finished
picture goes to a 10-bit target and is copied to the screen by pixel shader 57). Until that is settled, treat
absolute brightness worked out offline as good to about a quarter of a stop.

## 17.11 How a car is lit

What a car's shaders are given besides the car's own constants (17.3): a light scenario, the global block and two
reflection cube maps (17.12). The surprise in it is that **the sun on a car is about 1 and the sun on the world
about 3**, so a car is lit more by its surroundings, through the cube maps, than by the sun.

**Status:** the classes, routines and data paths are offline only; values marked **seen in game** were read from
the blocks of running cars at the hook in 17.3.

### Light scenarios

A light scenario is the object that picks which compiled variant of each shader is used
([10.10](10-file-formats.md#1010-shaders-shaderbin-and-compiled-variants)) and holds the constants that go with
it. The classes, in namespace `Presentation11`: `CarLS`, `SimpleCarLS`, `WheelBlurLS`, `TrackLS`, `CrowdLS`,
`CubemapLS`, `ProjectedShadowMapLS`, `ParticleLS`, `ShadowDepthLS`, `CarShadowDepthLS`, `DepthLS` and `BasicLS`.

- Each view (`Presentation11::PresentationView11`, 0x24DF0 bytes) owns its scenarios: the full car one, `CarLS`
  (vtable `game+0x2EC0B78`), is at `view+0x500` and a cut-down `SimpleCarLS` at `view+0x5EA0`.
- In the car pass (`game+0x139B3A0`) the car's scenario is given the two cube maps (its slot 3,
  `game+0x13AAD20`), then applied (slot 8, `game+0x13A9930`), which sends its block (slot 17, `game+0x13B3170`).
  `CarLS` picks the shader set `CarLightScenario`, or `CarLOD15LightScenario` for cars far away; both read the same
  block.
- A view's mode, the dword at `view+0x234`, is 3 for the picture itself. Other passes change it while they draw
  and put 3 back: 1 the cube map, 2 the mirror, 5 the shadow maps, 8 the windscreen's reflection, 10 the wheel
  blur.
- Garage, Autoshow and the home space are not another class. They are `CarLS` with other track settings and another
  render scenario file ([below](#the-garage-and-the-autoshow)).

### The light scenario's block

The shaders' `lightScenarioCBuffer`, slot 3: 0x4740 bytes (1,140 rows) at `CarLS+0x1240`, sent through the wrapper
at `CarLS+0x5980`. Values for clear weather at 12:00 on the mainland:

| Constant | Value | Notes |
|---|---|---|
| `LightDirection` | (0.059, 0.927, -0.370) | a unit vector **towards** the sun, world space, Y up. This is the lighting sun, which is not where the sun is drawn: one frame had the lighting sun 29 degrees up and the visible sun 50 (seen in game) |
| `LightColor` | (1.03, 0.80, 0.59) | the sun's colour times `Sun.CarIntensity` (1.62). Seen in game at about 16:00: (1.00, 0.74, 0.55) |
| the same for the world | (3.06, 2.36, 1.76) | the same colour times `Sun.Intensity` (4.8); track, crowd and cube map scenarios use this one |
| `LightAmbientAmt` | 0 | the XML's `LightAmbient` doesn't reach the block |
| `SpecularScale` | 1000 | the track's `SunCarSpecularScale`. It is 25 while `CPresentation`'s "Homespace" byte (`+0x2164`) is set |
| `MaxSpecPower` | 15,115 | `4 ln(0.1) / ln(cos(radius))`, with the track's `SunCarRadius` of 2 degrees |
| `MaxCubemapInShadow` (block `+0x680`) | 1.0 | lowered inside tunnels (below) |
| `EmissiveScale` | 0.6 | time of day, `EmissiveScales.Car` |
| `GradientSpecAmount` (block `+0x473C`) | 0.05 | seen in game |
| `SpecCubeMinMipBias` (block `+0x4734`) | 0 | `CarMinMipBias` in the render scenario files: 0 in `Global.xml`, 1.5 in photo mode, the front end and before and after a race |

- **The sun's own highlight is a very small, very bright dot** (a 2 degree sun at a scale of 1000). Broad
  highlights on paint and metal are the cube map's.
- **How the sun gets there:** the time of day writes the sun's colour, both intensities, its direction and the
  emissive scales into the track's settings (`game+0x135A7E0`); `game+0x130C020` builds one light from them, with a
  colour for cars and one for the track; `game+0x13AA370` copies it into each scenario's block, and each scenario
  picks its colour (the scenario's slot 13).
- **Tunnels:** a table at `game+0x2EC1D90` has 13 rows of a position, an inner and an outer radius, a value and
  which cube map mode the row is for. With the real-time cube map only the first counts: 0.25 within 255 m of
  (8340, 91, -4380), blending back to 1 by 280 m. With the static cube map the other twelve count, each 0.1.
- **Showrooms** have time-of-day files of their own that the game never switches to ([below](#the-garage-and-the-autoshow)).

### The global block

The shaders' `globalCBuffer`, slot 2: 0x350 bytes at `G+0x50`, where `G = [game+0x3660180]` is the renderer's
shared state. `game+0x10EF590` `(G, context owner, slot number, view matrix, projection, near, far, ...)` fills and
sends it before each pass and keeps the slot number it was filled for at `G+0x540` (0 for a view's scene pass).

| Constant | Value | Notes |
|---|---|---|
| `g_CarDesaturate`, `g_TrackDesaturate` | 1, 1 | **a saturation, not an amount to remove**: the shaders do `lerp(grey, colour, g_CarDesaturate)`, so 0 makes every car grey. From the time of day's `Misc.CarDesaturate` |
| `g_ShadowIntensity_Inv` | (1, 0, 0, 0) | (s, 1 - s) with `Misc.ShadowIntensity` |
| `g_RealSunDirection` | | built from the **visible** sun's height and bearing and pointing **away** from it, unlike `LightDirection` |
| `g_EyePos` | | the camera's place in the world |
| `g_NearClip_FarClip_UnProj` | (n, f, n f / (f - n), f / (f - n)) | |
| `g_Time` | | one float |

- **Matrices are stored turned on their side.** The engine works with row vectors (v . View . Proj); the fill
  transposes each matrix, so `g_ViewProjectionMatrix` is transpose(View x Proj) and clip.x is the dot product of
  the position with the first four floats.
- The world position a pixel shader receives is relative to the camera.
- Seen in game: the projection the car pass was given put depth at 0.4 / distance (1 at the near plane, 0.4 m,
  falling towards 0 far away).
- `G+0x50` is shared scratch: every pass refills it. Read it at the car pass hook (17.3), where it was just filled
  for that view.

### Render scenario files

`media\renderscenarios\*.xml` hold per-view settings by the kind of screen: `Global.xml`, `PhotoMode.xml`,
`FrontEnd.xml`, `PreRace_321.xml`, `PostRace.xml`, `Splitscreen.xml`, `CarMeet.xml`. Among them `CarMinMipBias`
(how sharp a car's reflections may be) and `EnvMapFrequencyScale` (how often the cube map is redrawn: 1 in free
roam and photo mode, 0 in the front end and before and after a race, 0.1 at a car meet). Offline only.

- `CarMinMipBias` is about the reflection cube map only, not about textures.
- `ForceAnisoFiltering` is 0 in `Global.xml` and 3 in the front end, photo mode, replays and before and after a race. At 3
  the engine's own linear samplers (s0, s1, s3, s4) become 8x anisotropic, so surfaces seen at a flat angle are sharper
  there than while driving.
- The distances at which cars change their detail level are in the same files
  ([14.5](14-cars.md#when-a-cars-detail-level-changes)).

### The garage and the Autoshow

**Status:** offline only: read from the exe, the database and the track's files.

- **Both are one small track, `media\tracks\homespace02`.** The database lists twenty home spaces, but no other is on
  disk.
- **They are lit by the ordinary `TimeOfDay.fxb`.** The time-of-day object loads six banks at start-up (table at
  `game+0x2F645B0` (`0x142F645B0`)) and picks one by the number at its `+0`:

  | Number | Bank | Used |
  |---|---|---|
  | 0 | `TimeOfDay` | everywhere but Storm Island |
  | 1 | `TimeOfDay_island` | when the number is 0 and the track id is 549 |
  | 2 to 5 | `Autoshow`, `Garage`, `Hub`, `Homespace` | never in the shipped game |

  The only thing in the exe that writes the number is a leftover developer switch, `forcetimeofdayoverride`, read once
  when the simulation is built. So editing `Garage.fxb` or `AutoShow.fxb` shows nothing by itself. A mod that wants one
  writes the number (an int at the start of the object at `ForzaSimulation+0x480`) and puts it back (untried).
- **What makes the look is `homespace02\TrackSettings.xml`:**

  | Setting | Value |
  |---|---|
  | `LightAmbient` | (0.142, 0.175, 0.198) |
  | `SunCarScale`, `SunCarSpecularScale`, `SunCarRadius` | 1.07, 4.10, 1.01 |
  | `Cubemap` | live: 6 faces a frame, up to 150 meshes, 250 m |
  | `cubeSkyScale` | 0.000999: the sky is all but gone from the reflections, so a car mirrors the room |
  | `imageBasedLighting` | off |
  | `skyScale`, `CameraExposureRange` | 1.4; -2 to 6 |

  How each is used is likely from its name, not traced.
- The studio has few or no placed lights of its own: its point and spot light files are empty. A car there is lit by the
  time of day, these settings and the live cube map of the room.
- **To draw a car offline as the Autoshow shows it**, use the time-of-day bank (the simulation starts at 12:00), these
  settings and a cube map of the room itself, not a sky.

### The passes of a car, and their states

**Status:** offline only, except where marked.

A car's meshes are sorted into three lists, each drawn in turn:

| List | Meshes | Blend state | Drawn |
|---|---|---|---|
| 0 | solid | opaque | first |
| 1 | alpha-tested (`ATST`) | opaque with alpha to coverage | second |
| 2 | see-through (`BLEN` byte 0) | source ONE, destination the shader's second output (`SRC1_COLOR`) | last |

- See-through wins over alpha-tested. A part that is fading out uses ordinary alpha blending instead.
- The shadow list goes by the mesh's flags, whatever its material. Window glass never casts a shadow and most lamp glass
  does (proven in game). The flags are in [14.5](14-cars.md#mesh-flags-what-is-drawn-and-what-casts-a-shadow).
- **Depth is reversed:** the normal test is GREATER, and 0 is far away.
- **The lists set no depth state themselves.** They run under the car's own (`car+0x12A8`, bound in the car pass): test
  and write on, and stencil replace with the car's number, so each car's pixels are stamped with it. So glass is depth
  tested and likely writes depth too.
- **Culling is set once for the view** (back faces; front faces in mirrored views), so no car material can be two-sided.
- Alpha to coverage follows the sample count. The exe's default is 4 samples; what runs under Azimuth wasn't read.

The game's named states, as raw state objects a pass of your own can use:

| State | Address | What |
|---|---|---|
| DepthDefault | `game+0x3660ED8` (`0x143660ED8`) | test and write |
| DepthRead | `game+0x3660DD0` (`0x143660DD0`) | test, no write |
| DepthNone | `game+0x3660DB0` (`0x143660DB0`) | off |
| DepthWriteAlways | `game+0x3660C18` (`0x143660C18`) | no test, write |
| Opaque | `game+0x3660D60` (`0x143660D60`) | no blending |
| OpaqueAlphaToCoverage | `game+0x3660BA8` (`0x143660BA8`) | the same, with alpha to coverage |
| TransparentMaterial | `game+0x3660C38` (`0x143660C38`) | the glass blend above |
| AlphaBlend | `game+0x3660CE0` (`0x143660CE0`) | premultiplied alpha |
| NonPremultiplied | `game+0x3660CB0` (`0x143660CB0`) | straight alpha |
| Additive | `game+0x3660ED0` (`0x143660ED0`) | source alpha, destination ONE |
| CullCounterClockwise, CullClockwise, CullNone | `game+0x3660D70` (`0x143660D70`), `game+0x3660CC8` (`0x143660CC8`), `game+0x3660CE8` (`0x143660CE8`) | cull back, cull front, none |

### The sun's shadow on a car

**Status:** offline only: read from an interior shader's near variant, and an offline picture drawn with it shades the
cabin under the roof.

- A car reads the world's sun shadow maps in its own pixel shaders: `CSM0` to `CSM3`, then `PSSM0` to `PSSM2`. Outside one
  map the next is asked, near an edge (5 %) two are mixed, and a point outside all of them is lit.
- **Shade darkens reflections too.** In shadow a reflection is held to `MaxCubemapInShadow`, so chrome and clear coats in
  the shade go dull.
- `g_UseInteriorReflections` has nothing to do with lighting the cabin: it is the dashboard mirrored in the windscreen.

## 17.12 Reflection cube maps

Every car shader reads two cube maps the engine binds: `DiffuseCubeMap` in texture slot 0 and `SpecularCubeMap` in
slot 1. They are the scene around the car, redrawn as you drive, and they decide how metal, glass and glossy paint
look more than any other input.

**Status:** offline only, except where marked seen in game (both cubes were read whole from two running frames).

| | Specular (slot 1) | Diffuse (slot 0) |
|---|---|---|
| Face size in the exe | 256 (16 in a "small" mode) | 32 (2) |
| Seen in game | 1024 a face, 11 levels | 32 a face, 6 levels |
| Format | DXGI 26, R11G11B10 float | the same |

- The class is `Presentation11::CubemapRenderer11` (vtable `game+0x2EA9640`, built by `game+0x117BBF0`). What makes
  the specular cube four times the size the exe's constant gives has not been traced; the frames were captured on
  an install with Extra Options.
- There are two copies of each cube because the game blends from the old one to the new one.
- **The levels are a lobe prefilter, not a chain of halvings.** The filter shaders are built into the exe: for each
  texel of a level they add up the source texels inside a cone, weighted by `pow(dot(N, dir), power)` and the
  texel's solid angle. The car shaders then pick the level from the material's gloss: level `7.5 - 6.842 x gloss`.
  So gloss is a level of the cube, and a material's sharpest reflection is what the cube's first level holds.
- **What is drawn into it:** the track's settings give `Cubemap FacesPerFrame="6" FarDistance="250" MeshLimit="150"`,
  so all six faces can be redrawn every frame with up to 150 meshes out to 250 m. World objects are drawn with
  their `CubemapLightScenario` shaders and lit by the world's sun.

- **What was in it** in the two frames read (seen in game): the whole sky with its clouds and the sun's glow, the
  terrain out to the horizon, and the road close by. No trees, buildings or other cars showed in the one on a motorway.
  **The player's own car isn't in it**, so a car never mirrors itself.
- Brightness in those frames, linear: sky faces 0.06 to 0.2 on average and up to about 1.8 round the sun; the ground
  0.05 to 0.2 in the sun and 0.01 in the car's own shadow.
- **Binding:** `CarLS` slot 3 (`game+0x13AAD20`) binds both. In the car pass their handles are on the stack
  ([17.3](#a-hook-in-the-car-pass--game0x139bf69)), and a handle leads to its texture as in
  [17.13](#1713-reading-a-picture-back).
- **The static cube map** is used when the track's `DynamicCubemap` is 0:
  `media\tracks\anthem\staticcarcubemap.xpr`, one cube of 128 a face with 8 levels, with stand-in scenes for each
  region in `media\tracks\anthemcubescenes.zip`.
- **Lets a mod (unconfirmed):** change every car's reflections at once, by changing what these two hold, or by
  swapping the handles at the car pass.

- The car is handed its pictures by commands of `CCarPresentationDeferred`: `SetAmbientCubemapTexture`,
  `SetSpecularCubemapTexture`, `SetBlurredCubemapTexture`, `SetBackGroundMapTexture`, `SetMirrorTexture` and
  `SetWindshieldReflectionTexture`. So one car's reflection could be changed on its own (offline only; who calls them
  wasn't traced).
- **Cube maps in files are another matter.** A material can name one, and a cube map written from nothing is read, each
  face the right way round (proven in game on the supercharger of a stock car whose bonnet camera has an engine model of
  its own). `glassreflection_001`, named by the shared window shaders, only shows in the cracks of broken glass
  ([14.6](14-cars.md#glass-grilles-gauges)).

## 17.13 Reading a picture back

How to get a render target's pixels into your own memory: for a capture tool, a screenshot of one buffer, or to
check what a pass of your own drew.

**Status:** proven in game. A capture tool read the scene, the bloom, the metered brightness, every picture the
final draw is handed, both cube maps with every face and level, and the colour cube, in two runs with no fault.

### The objects

| Object | How to reach it | What is in it |
|---|---|---|
| The device object | `[game+0x3660140]` | `+0x8` the D3D device; `+0x30` the immediate graphics context object |
| `GraphicsContext11` (vtable `game+0x2E7E078`) | | `+0x30` the D3D context; `+0x40` a byte, 1 when that is the device's immediate context |
| The render thread, `CRenderThread` (vtable `game+0x2C65028`) | `r14` where the final picture is drawn ([17.2](#the-final-picture-pass--game0x10d1930)) | `+0x178` the pool of render targets; `+0x698` the immediate graphics context object; `+0x6A0` the image processor; `+0x6C0` the colour-grade manager; `+0x710` a byte, set while the post-processing job is still running |
| A handle (0x30 bytes) | the pool, or the final draw's arguments | `+0x0` a critical section; `+0x28` the texture resource, with one reference held |
| `TextureResource11` (vtable `game+0x2E81C98`) | `[handle+0x28]` | `+0x34`, `+0x35` state bytes, both 4 when ready; **`+0x168` the texture** |
| `Texture11` (vtable `game+0x2E7D880`) | `resource+0x168` | `+0x30` the D3D texture; `+0x38` its shader view; `+0x48` its render-target view |

The D3D context keeps its functions in itself: `+0x448` Map, `+0x450` Unmap, `+0x540` CopySubresourceRegion,
`+0x548` CopyResource, `+0x598` ResolveSubresource.

### The game's own routine — game+0x10CFAE0

- **Address:** `game+0x10CFAE0` (`0x1410CFAE0`)
  `void Readback(GraphicsContext11* g, Handle* h, const int rect[4], void* dest, uint32_t width, uint32_t height)`.
  **Kind:** direct call. **Byte check:** `48 8B C4 48 89 50 10 48 89 48 08 55 56 57 41 54 41 55 41 56 41 57 48 8D`.
  **Status:** proven in game as the game uses it: photo mode and Big Shot (17.9) read their pictures with it.
- **Does:** makes a staging texture of the source's format, copies the rectangle of the source's first level into
  it, maps it for reading, copies `height` rows of `width` pixels to `dest`, and releases everything.
- **Gotcha: it consumes the handle.** Pass a private copy, made as the game does: initialise a critical section,
  take the resource from the source handle under the source's own critical section, add a reference, and store it
  at `copy+0x28`.
- **Gotcha:** flat pictures only. A 3D texture faults in it, and it reads only the first level and slice.

### Doing it yourself

For a cube face, a lower level or a 3D texture, make the same calls with other arguments:

1. Describe the texture with `game+0x10D4F90` `(texture, out)` ([17.2](#what-a-pass-is-made-of)) to learn its size,
   format, levels and whether it is a cube.
2. Make a staging texture through the device object's wrappers: `game+0x10CAD40` for 2D and `game+0x10CADF0` for
   3D, both `(device object, out, description, initial data, unused)`. The description is D3D's with two more
   words at the end; staging is usage 3, no bind flags and CPU access 0x20000.
3. Copy: `CopySubresourceRegion(staging, 0, 0, 0, 0, texture, sub, box)` with `sub = level + face * levels` for a
   cube, or `CopyResource(staging, texture)` for a 3D texture.
4. Map for reading (type 1, flags 0), copy rows by the mapped pitch, Unmap, release.

- **Byte checks:** `game+0x10CAD40` and `game+0x10CADF0` both start
  `48 89 54 24 10 56 57 41 56 48 83 EC 30 48 C7 44 24 28 FE FF FF FF 48 89`; `game+0x10D4F90`
  `4C 8B DC 49 89 5B 10 49 89 7B 18 55 48 8B EC 48 83 EC 60 48 8B F9 48 8B`.
- **Gotcha: only on the immediate context.** The image processor's context is switched: a job on another thread
  runs the earlier post-processing on a deferred context and its commands are run later. Before reading, check
  `g = [[r14+0x6A0]]`, `byte [g+0x40] == 1`, `g == [r14+0x698]` and `byte [r14+0x710] == 0`, and skip the frame
  otherwise. Just before the final picture is drawn (`game+0xF97CE4`) these held in every frame tried.
- **Gotcha:** check both state bytes of the resource before using it, and check Map's result. The game's own
  routine checks neither.
- **Gotcha:** a multisampled target can't be copied to a staging texture. Resolve it first, as the game does
  (ResolveSubresource into a one-sample texture).
- Just before the final draw the scene, bloom, brightness and colour cube are final; just after it
  (`game+0xF97CF0`) the screen is.

### Kinds of render target in the pool

`game+0x10D6F20` `(pool, out, kind, n)` copies the nth handle of a kind and `game+0x10D73F0` `(pool, kind)` counts
them. Kinds met so far (sizes for a 2560 x 1440 screen):

| Kind | What | Size, DXGI format |
|---|---|---|
| 4 | the scene, as the final draw is given it. The kind is read from `[render thread+0x6E8]`, not fixed | full, 26 |
| 6 | depth | full, 39 |
| 8, 9 | the pictures blended in when `BlendAlphaBuffers` is set | full, 26 |
| 19 | the finished picture, which photo mode and Big Shot read | full, 23 or 24 |
| 21 | the adapted brightness | 1 x 1, one float |
| 24 | the bloom | a quarter each way, 26 |
| 32 | the light rays | a quarter each way, 41 |
| 34 | the velocity picture | half each way, 34 |
| 35 | the depth of field's working picture | |
| 37 | the lens flare | half each way, 26 |

## 17.16 The sky's own glow and limits

What the sky's shader adds to the scattered sunlight: a faint air glow, the halo round the moon and a limit on
brightness. None of the numbers is in `TimeOfDay.fxb` or any other loose file. They are set once when the atmosphere object
is built (`game+0x18AB3D0`), so a mod changes them by writing the object's fields. Cloud sets, moons and the time of day are in
[9.7](09-hooks-audio-weather-liveries.md#97-skies-cloud-sets-and-the-look).

**Status:** offline only: read from the shader and the code that fills its constants (`game+0x18B4210`).

| Field | Shader constant (`AtmosphereParams`, b1) | Value | What it does |
|---|---|---|---|
| `+0xD0` | `AirGlowTopColour`, byte 48 | (0, 0.002, 0.005) | a faint blue overhead |
| `+0xE0`, `+0x104` | `AirGlowBottomColourAndPower`, 64 | (0.002, 0.001, 0), 1.4 | a faint orange at the horizon |
| `+0xF0` | `MoonGlowColour`, 96 | (0.00015, 0.00015, 0.00015) | the halo round the moon |
| `+0x100` | `MoonPhaseConstants`, 112 | 0.96 | how tight that halo is |
| `+0xA0`, `+0xB0` | `AtmosphereSunDirection`, 0; `MoonDirection`, 80 | | |
| `+0x10C`, `+0x108` | `AtmosphereAlphaScale`, 16 | 15, 0.2 | the sky's opacity from its brightness |
| `+0x13C`, flag `+0x140` | `BrightnessMax`, 156 | 500, on | the limit |
| `+0x134`, `+0x130` | `CubemapClamp`, 148 | 2.0, 10000 | the limit while the sky is drawn into a cube map |

What the shader does, with `d` the direction looked in and `s` the scattered light:

```text
t     = saturate((d.y + 1) / 2) ^ 1.4
s    += bottom + t x (top - bottom)                       the air glow, also below the horizon
alpha = saturate(|s| x 15) ^ 0.2
s    += moon glow x max(0.8 - alpha, 0) x 1.25            full in a black sky, gone in a bright one
out   = min(s, 500)                                       each channel on its own, before exposure
```

- The air glow is always added, but it is so faint that only a night sky shows it.
- Raise the moon's halo by its color. In a sky that is already bright it stays hidden whatever the color.
- When the sky is drawn into a cube map the shader can also apply a scale, a glow towards the sun and a lower limit.
  `TimeOfDay.fxb` has names for some of these (`Atmosphere.CubemapTweak.LightColour`, `LightIntensity`, `LightPower` and
  `GlobalScale`); that they end up here is likely, not traced.

## 17.14 Master address table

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
| `game+0x10D1930` | `0x1410D1930` | R | the final-picture pass | proven in game |
| `game+0xF97CE4` | `0x140F97CE4` | I | just before the final-picture pass is called | proven in game |
| `game+0xF97CF0` | `0x140F97CF0` | I | just after it | proven in game |
| `game+0x10D6F20` | `0x1410D6F20` | D | fetch a render target from the pool | proven in game |
| `game+0x10EEC30` | `0x1410EEC30` | D | draw into a target | offline only |
| `game+0x10F2B40` | `0x1410F2B40` | D | give the pixel shader a picture | offline only |
| `game+0x10E4C60` | `0x1410E4C60` | D | draw one full-screen pass | offline only |
| `game+0x10D4F90` | `0x1410D4F90` | D | describe a texture | proven in game |
| `game+0x10D73F0` | `0x1410D73F0` | D | count the pool's render targets of a kind | proven in game |
| **The car's constants** | | | | |
| `game+0x11C1390` | `0x1411C1390` | R | `CarScene::Renderer`'s constants' fill | proven in game |
| `game+0x11C1883` | `0x1411C1883` | I | its end, before the block is sent | proven in game |
| `game+0x1394A40` | `0x141394A40` | R | the car's slot 134, the fill's only caller | proven in game |
| `game+0x2EC1450` | `0x142EC1450` | P | `Presentation11::CarPresentation` vtable | proven in game |
| `game+0x2EC2B70` | `0x142EC2B70` | P | its ref-counted wrapper's vtable, which real cars have | proven in game |
| `game+0x13B3A70` | `0x1413B3A70` | R | the car's own parameter block filled (from slot 133) | offline only |
| `game+0x11B2A30` | `0x1411B2A30` | R | the car's constants bound to slot 4 | offline only |
| `game+0x139B3A0` | `0x14139B3A0` | R | the car pass (`CarPresentation` slot 120) | proven in game |
| `game+0x139BF69` | `0x14139BF69` | I | in the car pass, the light scenario just applied (`r15` = the car, `rsi` = the view's parameters) | proven in game |
| `game+0x130B910` | `0x14130B910` | R | `SetCameraFocusedOnCar`: the byte at `car+0x319` | proven in game |
| `game+0x13040B0` | `0x1413040B0` | D | the followed car's index in the car list | offline only |
| `game+0x2EA8B68` | `0x142EA8B68` | P | `CarScene::CarRenderModel11` vtable | proven in game |
| `game+0x11C0E40` | `0x1411C0E40` | R | a model's blocks made and sent (slot 17) | offline only |
| `game+0x13EF850` | `0x1413EF850` | R | a pose's block built | offline only |
| `game+0x13F5790` | `0x1413F5790` | R | a pose's block sent | offline only |
| `game+0x11C0620` | `0x1411C0620` | R | a car's poses and model blocks refreshed, once a frame | offline only |
| `game+0x2EA83C8` | `0x142EA83C8` | P | `BaseConstantBuffer` vtable | proven in game |
| `game+0x11B3340` | `0x1411B3340` | F | the constant buffers' update, shared by 104 classes | proven in game |
| `game+0x3660B45` | `0x143660B45` | P | byte: car blocks are copied straight into their buffers | proven in game |
| `game+0x2E834E2` | `0x142E834E2` | P | byte: `enablecardrawbundles`, cars are drawn from lists made ahead | proven in game |

| `game+0x2A7700` | `0x1402A7700` | R | `ForzaCar::Update`: dirt, mud and rubber sent to the picture | offline only |
| `game+0x13A9C40`, `game+0x13AB9D0`, `game+0x13AD8A0` | `0x1413A9C40`, `0x1413AB9D0`, `0x1413AD8A0` | R | the car's dirt, mud and rubber stored (slots 0x268, 0x270, 0x278) | offline only |
| `game+0x13B8750` | `0x1413B8750` | R | the car's rain and wet mud stored from the weather (slot 0x4E0) | offline only |
| `game+0x130D6F0` | `0x14130D6F0` | R | `CPresentation::UpdateWeatherSettings` (slot 0x198) | offline only |
| `game+0x130BFC0` | `0x14130BFC0` | R | `CPresentation::SetIsInterior` (slot 0x240) | offline only |
| `game+0x13F6190` | `0x1413F6190` | R | whether a mesh is in the picture's list or the shadow's, by its flags | offline only |
| `game+0x10DA700`, `game+0x10DA540` | `0x1410DA700`, `0x1410DA540` | R | whether a material is see-through, and alpha-tested | offline only |
| `game+0x11AB150`, `game+0x11AB6F0` | `0x1411AB150`, `0x1411AB6F0` | R | the mesh-by-mesh car draws, not run while the byte above is 1 | proven in game |
| **From scene to screen** | | | | |
| `game+0x2E80980` | `0x142E80980` | P | table of built-in compute shaders, 16 bytes each | offline only |
| `game+0x10BF5A0` | `0x1410BF5A0` | R | the metering and bloom compute passes run | offline only |
| `game+0x114E510` | `0x14114E510` | R | a view's picture settings built | offline only |
| `game+0x1144320` | `0x141144320` | R | `CTrackPresentation::Serialize`: the track's settings read | offline only |
| `game+0x112B7C0` | `0x14112B7C0` | R | the track's settings copied into the view | offline only |
| `game+0x112B500` | `0x14112B500` | R | DynamicPost's presets copied into the view | offline only |
| `game+0x135A7E0` | `0x14135A7E0` | R | the time of day written into the track's settings (`CTrackPresentation` slot 82) | offline only |
| `game+0x10F3150` | `0x1410F3150` | R | a vignette's constants built | offline only |
| `game+0x10EE140` | `0x1410EE140` | R | the colour matrix built | offline only |
| `game+0x32C400` | `0x14032C400` | R | photo mode's sliders applied | offline only |
| **How a car is lit** | | | | |
| `game+0x2EC0B78` | `0x142EC0B78` | P | `Presentation11::CarLS` vtable | proven in game |
| `game+0x2EC1140` | `0x142EC1140` | P | `Presentation11::CarShadowDepthLS` vtable | proven in game |
| `game+0x13AAD20` | `0x1413AAD20` | R | a light scenario given its two cube maps (slot 3) | proven in game |
| `game+0x13A9930` | `0x1413A9930` | R | `CarLS` applied (slot 8) | offline only |
| `game+0x13B3170` | `0x1413B3170` | R | `CarLS` sending its block (slot 17) | proven in game |
| `game+0x130C020` | `0x14130C020` | R | the sun built as one light, with a colour for cars and one for the track | offline only |
| `game+0x13AA370` | `0x1413AA370` | R | a light copied into a scenario's block | offline only |
| `game+0x2EC1D90` | `0x142EC1D90` | P | 13 zones that lower the cube map's share (tunnels) | offline only |
| `game+0x3660180` | `0x143660180` | P | pointer to the renderer's shared state | proven in game |
| `game+0x10EF590` | `0x1410EF590` | R | the global block filled and sent | offline only |
| `game+0x2EA9640` | `0x142EA9640` | P | `Presentation11::CubemapRenderer11` vtable | offline only |
| `game+0x117BBF0` | `0x14117BBF0` | R | the cube map renderer built | offline only |

| `game+0x2F645B0` | `0x142F645B0` | P | the names of the six time-of-day banks | offline only |
| `game+0x197B7B0` | `0x14197B7B0` | R | the time-of-day bank picked | offline only |
| `game+0x10F0210` | `0x1410F0210` | R | the engine's samplers bound, by anisotropy level | offline only |
| **The sky** | | | | |
| `game+0x18AB3D0` | `0x1418AB3D0` | R | the atmosphere object built, with its glow colors | offline only |
| `game+0x18B4210` | `0x1418B4210` | R | the sky shader's constants filled | offline only |
| `game+0x18B5580` | `0x1418B5580` | R | the cube map path picked for a view | offline only |
| **Reading a picture back** | | | | |
| `game+0x10CFAE0` | `0x1410CFAE0` | D | the game's read-back of a flat picture | proven in game |
| `game+0x10CAD40` | `0x1410CAD40` | D | the device's wrapper for a 2D texture | proven in game |
| `game+0x10CADF0` | `0x1410CADF0` | D | the device's wrapper for a 3D texture | proven in game |
| `game+0x2E7E078` | `0x142E7E078` | P | `GraphicsContext11` vtable | proven in game |
| `game+0x2E81C98` | `0x142E81C98` | P | `TextureResource11` vtable | proven in game |
| `game+0x2E7D880` | `0x142E7D880` | P | `Texture11` vtable | proven in game |
| `game+0x2C65028` | `0x142C65028` | P | `CRenderThread` vtable | proven in game |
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

| `game+0x10D2640` | `0x1410D2640` | R | the light manager's list of projected pictures, one for each path | offline only |
| `game+0x10DDC00` | `0x1410DDC00` | R | a projected picture's path turned into a file and loaded | offline only |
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
| `game+0x11941D0` | `0x1411941D0` | R | the colour-grade manager giving a view its colour cube | proven in game |
| `game+0xF975E3` | `0x140F975E3` | C | its call, once a frame for each view | proven in game |
| `game+0x1103A60` | `0x141103A60` | D | make a 3D texture from memory | proven in game |
| `game+0x5D2900` | `0x1405D2900` | D | copy one texture handle over another | proven in game |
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
| `game+0x34ABA60` | `0x1434ABA60` | P | pointer to `CForza` | proven in game |
| `game+0x2E6CCA8` | `0x142E6CCA8` | P | the render thread's game-side interface, vtable | proven in game |
| `game+0xFA9F70` | `0x140FA9F70` | D | `RequestLargeShot` (slot 38) | proven in game |
| `game+0x226C06` | `0x140226C06` | R | `CForza::Update` reading the busy byte | proven in game |
| `game+0xDCF3E0` | `0x140DCF3E0` | F | `PhotoModeScene::Update` (slot 153) | proven in game |
| `game+0x34DCF0` | `0x14034DCF0` | D | photo mode's blend started again | proven in game |
| `game+0x1199060` | `0x141199060` | F | the picture file opened | proven in game |
| `game+0x1191F10` | `0x141191F10` | F | one piece written | proven in game |
| `game+0x118E330` | `0x14118E330` | F | the picture file closed | proven in game |
| `game+0x11938E0` | `0x1411938E0` | R | the sample count | proven in game |
| `game+0xDBCDF0` | `0x140DBCDF0` | F | `PhotoModeScene` `WatermarkLeft` | proven in game |
| `game+0xDBCE70` | `0x140DBCE70` | F | `PhotoModeScene` `WatermarkTop` | proven in game |

## 17.15 Structures and offsets for this system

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
| The render thread (`r14` in the final-picture routine) | `+0x178` | the pool of render targets |
| | `+0x698` | the immediate graphics context object |
| | `+0x6A0` | the image processor |
| | `+0x6C0` | the colour-grade manager |
| | `+0x6E8` | dword: the pool kind of the scene picture |
| | `+0x710` | byte: the post-processing job is still running |
| A handle of a picture (0x30 bytes) | `+0x28` | its `TextureResource11` |
| `TextureResource11` (`0x142E81C98`) | `+0x34`, `+0x35` | state bytes, both 4 when ready |
| | `+0x168` | the `Texture11` |
| `Texture11` (`0x142E7D880`) | `+0x30` | the D3D texture |
| | `+0x38`, `+0x48` | its shader view and its render-target view |
| `GraphicsContext11` (`0x142E7E078`) | `+0x30` | the D3D context |
| | `+0x40` | byte: 1 when that is the immediate context |

### Cars on the render side

| Object | Offset | What |
|---|---|---|
| `Presentation11::CarPresentation` (`0x142EC1450`, wrapper `0x142EC2B70`) | `+0x20` | older matrix (position at `+0x50`) |
| | `+0x1A0` | newer matrix (position at `+0x1D0`) |
| | `+0x300` | velocity |
| | `+0x31C` | blur list entry, handed out every frame |
| | `+0x10C0` | `int[4]`, -1 where there is no wheel |
| | `+0x10E0` | `float[4]`, wheel spin, radians a second |
| | `+0x319` | byte: the camera follows this car |
| | `+0x1100` | the lamps' values, 20 rows |
| | `+0x131C` | floats: dirt, mud (the shaders' "oil"), rubber, rain, wet mud |
| | `+0x12A8` | its depth state: test, write, and the car's number into the stencil |
| | `+0x1288` | its `CarScene::Renderer` |
| | `+0x1B70` | its parameter block, copied to `renderer+0x90` |
| `CarScene::Renderer` | `+0x28` | the car's models and their lists of meshes (17.3) |
| | `+0x560` | the car's constants (`cb4`), 0x310 bytes |
| | `+0x6A0` | row 20-23: world-to-car, relative to the view's camera |
| | `+0x7D8` | row 39.z: how wet the car is |
| | `+0x860` | row 48: spare |
| | `+0x870` | the constants' wrapper; the buffer's own memory is `[renderer+0x888]` |
| `CarScene::CarRenderModel11` (`0x142EA8B68`) | `+0x240` | the model's fixed flags, 40 bytes |
| | `+0x270` | its changing block, 0x50 bytes; wrapper at `+0x2D0` |
| A constant-buffer wrapper | `+0x08`, `+0x0C` | mode and size |
| | `+0x10`, `+0x18` | the buffer; its own memory (modes 1 and 2) |
| `Presentation11::PresentationView11` | `+0x234` | dword: mode, 3 for the picture itself |
| | `+0x500` | its `CarLS`; `+0x5EA0` its `SimpleCarLS` |
| `Presentation11::CarLS` (`0x142EC0B78`) | `+0x1240` | the light scenario's block, 0x4740 bytes |
| | `+0x5980` | the block's wrapper |
| The renderer's shared state (`[0x143660180]`) | `+0x50` | the global block, 0x350 bytes |
| | `+0x540` | the slot number it was last filled for |
| `ForzaCar` | `+0x110` | its `CarInit` ([7.11](07-hooks-races-cars.md#making-a-car-createcar--game0x2cb550)) |
| | `+0x11D0` | the simulation |
| | `+0x4C08` | its dynamics |
| | `+0x4D38` | presentation interface; the render-side car is `[interface+0x8]` |

| | `+0x4FFC` | byte: on a surface that muddies the car (likely) |
| | `+0x5AE8`, `+0x5AEC`, `+0x5AF0` | floats: dirt, mud, rubber |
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
