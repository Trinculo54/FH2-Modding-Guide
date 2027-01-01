# 23. Sound banks and the audio files

Almost everything FH2 plays comes out of 740 FMOD Studio banks, and a handful of XML files decide which sound is
used when. This chapter is about those files: what is inside a bank, how to replace a recording, change an event's
numbers, copy an event or add a spoken line, which XML file to edit for which job, how a car's engine bank works,
and what fails. Most of it needs no hook. The hooks and game calls (the radio, UI sounds, a DSP of your own on an
engine) are in [chapter 9](09-hooks-audio-weather-liveries.md), the list of banks by family is in
[4.10](04-game-data.md#410-audio), and what a car's database rows need is in [14.15](14-cars.md#1415-engine-sound).

Addresses are for `forza_durango_release_final.exe` of 24 Nov 2015, written `game+0xRVA`; the full address is
`0x140000000 + RVA`. Three marks are used: **proven in game** (heard in the game), **offline only** and
**unconfirmed**. Here "offline only" covers two things: read from the game's exe or measured over all 740 banks,
and played in FMOD's own PC libraries (versions 1.03.07 and 1.04.04) outside the game. Where it matters, the text
says which.

## Contents

- [23.1 What do you want to do?](#231-what-do-you-want-to-do)
- [23.2 The banks, and which FMOD fits](#232-the-banks-and-which-fmod-fits)
- [23.3 Inside a bank](#233-inside-a-bank)
- [23.4 The samples](#234-the-samples)
- [23.5 Replace a recording](#235-replace-a-recording)
- [23.6 An event's numbers, curves and parameters](#236-an-events-numbers-curves-and-parameters)
- [23.7 Limits, priority and distance](#237-limits-priority-and-distance)
- [23.8 Copy an event, or change its parts](#238-copy-an-event-or-change-its-parts)
- [23.9 Sound tables and their keys](#239-sound-tables-and-their-keys)
- [23.10 Spoken lines](#2310-spoken-lines)
- [23.11 The audio XML files](#2311-the-audio-xml-files)
- [23.12 Engine banks](#2312-engine-banks)
- [23.13 Getting a bank into the game](#2313-getting-a-bank-into-the-game)
- [23.14 What goes wrong](#2314-what-goes-wrong)
- [23.15 Master address table](#2315-master-address-table)
- [23.16 Open questions](#2316-open-questions)

## 23.1 What do you want to do?

| You want to | Do this | Status |
|---|---|---|
| Use another event for a menu action | point its trigger at it in `ui\UI4Audio.xml` ([23.11](#2311-the-audio-xml-files)) | offline only |
| Change which line is spoken when | edit `vo\DialogueScript.xml` ([23.10](#2310-spoken-lines)) | proven in game |
| Add a spoken line with your own recording | a bank of your own and two XML rows ([23.10](#2310-spoken-lines)) | proven in game |
| Swap a menu, tire, weather or crowd sound | replace its recording in the bank ([23.5](#235-replace-a-recording)) | proven in game for a menu sound |
| Make a sound louder, lower, later, or follow something else | change the event's numbers in place ([23.6](#236-an-events-numbers-curves-and-parameters)) | proven in game for volume along a curve, pitch and start |
| Give one event another event's sound | copy the event in its place ([23.8](#238-copy-an-event-or-change-its-parts)) | proven in game |
| Give a car another stock car's engine | one `UPDATE Data_Engine` ([14.15](14-cars.md#1415-engine-sound)), no bank | proven in game |
| Give a car an engine sound of its own | a bank in a car pack ([23.12](#2312-engine-banks)) | proven in game |
| Play something the game doesn't know about | not a bank job: a hook ([9.1](09-hooks-audio-weather-liveries.md#91-play-your-own-audio-on-a-station), [9.4](09-hooks-audio-weather-liveries.md#94-other-audio-ui-sounds-engine-sound-ambience-and-reverb)) | |

## 23.2 The banks, and which FMOD fits

The banks are in `media\audio\fmodanthem\durango`: 740 files, 5.5 GB, with 4,859 events and 56,333 samples (87
hours). 513 banks hold events; 725 hold samples. Speech banks have samples and no events. `MasterBank.bank` is the
mixer: every return bus and VCA, and the mixer's snapshots. `MasterBank.strings.bank` holds every path: 4,871 of
them, 1,725 events, 2,009 buses, 754 banks and 383 VCAs. Of all the events, 1,686 have a path; the rest are
*nested* events, played by another event and never asked for by name. 39 paths have no event in any loose bank;
they belong to thirteen cars whose banks aren't shipped loose.

**Versions.** A bank's `FMT ` chunk holds two numbers: the version that wrote it and the oldest version that can
read it. All the game's banks say 46 and 44. The game's loader (`game+0x1AE6779`) takes a bank whose **first number
is 44 or more and whose second is 47 or less**, and refuses anything else with error 0x52. **Offline only** (read
in the code).

| FMOD | Writes | Reads | Good for |
|---|---|---|---|
| The game's own (its headers say 1.03.05) | (46, 44) in the shipped banks | 44 or more, readable by 47 or less | |
| Libraries 1.03.07, 64-bit | | 44 or more, readable by 44 | loads all 740 banks and plays their events, without sound tables |
| Libraries 1.04.04, 64-bit | | 44 or more, readable by 51 | the same, and looks up sound tables |
| Studio program 1.02.10 | 40 | 40 only | nothing here |
| Studio program 1.04.04 | (50, 50) | | the game refuses its banks |
| Studio program 1.05.04 | up to 56 | 44 or more, readable by 56 | the game refuses its banks (unconfirmed: never run) |

So no later Studio writes a bank the game takes. A 1.03 Studio program should (unconfirmed), and everything proven
in this chapter was done the other way: by changing a copy of one of the game's own banks.

**The PC libraries are a good test bench.** Load `MasterBank.bank`, the strings bank and your bank with the 1.04.04
libraries, and you find a broken bank before the game does. What to know:

- They have no XMA decoder, so the stock samples don't play: convert the event's samples to 16-bit PCM in a scratch
  copy first, under ids of their own ([23.5](#235-replace-a-recording)).
- Start the system with missing plug-ins allowed. The banks name effects of the game's own (`Turn10Saturator`,
  `ShapeEQComp`, `Stereo Transceiver`) that the PC libraries don't have; an event plays without them.
- An engine event is silent until its parameter `MaxAudibleOverride` is 1, and plays an octave low until `Doppler`
  is set to 0.
- FMOD's license treats a tool that contains its libraries as something to ask about, so let users point your tool
  at a copy of their own.

## 23.3 Inside a bank

A bank is a RIFF file. Everything about the events is in one `LIST PROJ`, with one list per kind of object, and the
samples follow it as one FSB5 block:

```text
RIFF 'FEV '
  FMT            two u32: written by, readable from
  LIST PROJ
    BNKI         the bank's own id
    IBSS GBSS RBSS MBSS      buses: an event's input, its tracks, returns (MasterBank only), an event's master
    BEFX PEFX SEFX SCFX      effects: FMOD's own, plug-ins, sends, side chains
    VCAS                     VCAs (MasterBank only)
    EVTS TLNS PMLS PRMS      events, timelines (with transitions), parameter sheets, parameters
    CTRS CRVS MPGS MODS      automation: controllers, curves, mapping curves, modulators
    WAIS MUIS EVIS SPIS PRIS instruments: a sound, a multi, a nested event, a scatterer, a programmer instrument
    WAVS                     one WAV per sample used
    SNAS                     snapshots
    EFIS SUBS                always empty
    SNDH         where the sample block is
    STDT         paths (the strings bank only)
    STBL         the sound table (speech, music and radio banks)
  SND            the sample block, FSB5
```

Four rules hold in every one of the 740 banks (**offline only**, and every changed bank heard in game followed
them):

- **Ids.** Objects are named by 16-byte ids. A chunk that starts with its id defines the object; the same id
  anywhere else refers to it.
- **Counted lists.** A list that holds any number of one kind of object starts with an `LCNT` chunk, a `u32` count
  of the chunks after it. **An empty list holds nothing at all, not even a count of 0.** Put the first object in an
  empty list without adding an `LCNT` and FMOD's loader reads the object as the count and crashes.
- **Arrays** inside a chunk start with a `u16` of twice the count plus one and, when there are any elements, a `u16`
  element size. `01 00` is an empty array, `03 00 10 00` one element of 16 bytes.
- **Strings** are a `u16` length and the bytes.

Stock banks keep a list's objects in id order, compared as bytes. The loader doesn't need it.

`SNDH` is an array of one element: the sample block's offset in the **file** and its size. The block starts on a
32-byte boundary, so `SND ` begins with zeros when it has to. Change anything above it that changes size, and
`SNDH` has to be written again.

### What the chunks hold

| Chunk | What is in it |
|---|---|
| `EVNT` | the event: +0 id, +16 its snapshot (zeros unless it is a snapshot event), +32 timeline, +48 input bus, +64 master track, +80 to +92 its limits ([23.7](#237-limits-priority-and-distance)), +93 an array of its parameter sheets, then three more arrays, the last for user properties |
| `IBSB` | the event's input bus: +18 the mixer bus it plays into (zeros for a nested event) |
| `MBSB` | the event's master track |
| `GBSB` | an audio track: +18 the track or master track it plays into, +34 channel layout, +38 `ffffffff` |
| `RBSB` | a return bus (`MasterBank.bank` only) |
| `BUS ` | second chunk of every bus: 5 bytes (the second is the layout that comes in), an array of effects before the fader, an array of effects after it, `u16` 8, volume, pitch |
| `TLNB` | a timeline: +16 its event, +32 two arrays of (instrument id, `u32` start, `u32` length), then transitions and markers. Times are in samples at 48,000 a second |
| `TRNB` | a transition, 80 bytes: +16 the marker it goes to, +32 and +36 start and end, +40 the parameter it asks, +56 and +60 lowest and highest value, +64 the chance in percent (unconfirmed where not read from use) |
| `PMLB` | a parameter's sheet (same id as the parameter): +32 its event, +48 an array of (instrument id, float start, float length) along the parameter |
| `PRMB` | a parameter: +17 `u32` kind (0 the game's, 1 distance, 2 angle), +21 name, then floats: minimum, maximum, the value it starts at |
| `WAIB` | a sound: +20 the `WAV ` it plays |
| `WAV ` | +22 `u32`: the sample's index in the sample block |
| `MUIB`, `SPIB` | a multi and a scatterer: the `PLST` beside them lists (instrument id, float weight) |
| `EVIB` | a nested event: +16 the event, +32 100.0, +36 an array of (`u32` number, parameter id, float) for what it hands on |
| `PRIB` | a programmer instrument: +16 the name the game's code answers with a sound (speech) |
| `INST` | the part every instrument has, 107 bytes ([below](#the-instrument-record)) |
| `BEFB` | one of FMOD's effects: +16 layout, +20 type: 3 low pass, 5 high pass, 6 echo, 11 limiter, 12 parametric EQ, 18 compressor, 19 reverb, 27 panner, 28 three-band EQ |
| `PEFB` | a plug-in effect: +16 layout, +20 its name |
| `PMEF` | an effect's values: a `u32` count, then a `u32` kind and a value each (0 float, 1 int, 2 a bool of one byte, 3 data with a `u16` length), in FMOD's order for that effect |
| `SEFB` | a send: +16 layout, +20 the return bus, +36 level in dB |
| `CTRL`, `CURV` | automation, a pair with one id ([23.6](#curves)) |
| `MODU` | a random amount or an envelope ([23.6](#random-amounts-and-envelopes)) |
| `MAP ` | the scale of a curve's height: +16 an array of (stored, real) floats |
| `PROP` | a row for one number of an object: `u32` number, `u32`, the id of a `MAP `, an array of its `CTRL`s, an array of its `MODU`s |
| `SNAB` | a snapshot: rows of 28 bytes saying which bus, effect or VCA it sets, and to what |

The names mislead in one place: **a bank's group buses (`GBUS`) are its events' audio tracks**, not the mixer's
groups. The mixer's own buses are return buses in `MasterBank.bank`.

### The instrument record

`INST` is always 107 bytes. Known fields:

| Offset | What |
|---|---|
| +0 | the timeline it sits on (zeros when it sits on a parameter's sheet or in a multi) |
| +16, +20 | float volume in dB, float pitch in semitones |
| +24, +28 | -1 and 1 when it loops, 0 and 0 when it plays once |
| +33 | 100.0 nearly everywhere |
| +53, +69 | the parameter its pitch follows, and the value of it at which the sample plays at its own pitch (1.0 when it follows none). This is how an engine loop follows the revs |
| +77 | `u32`: 65 for nearly everything on a timeline or sheet, 32 for every entry of a multi |
| +83 | the track it plays into (zeros for an entry of a multi) |
| +99, +103 | channel layout and its mask |

**Channel layout** is 0 for mono (mask 1), 1 for stereo (mask 3) and 2 for whatever comes (mask `ffffffff`). It is
written on instruments, tracks, input buses, effects and sends, and is handed down the chain; only a panner changes
it. A wrong one isn't refused, it plays at the wrong level: -14.5 dB where -12 was asked, for a stereo sample on a
mono track.

## 23.4 The samples

Every stock sample is **XMA2** at 48,000 Hz, mono (48,939) or stereo (7,394). The block is an FSB5, version 1:

```text
+0x00 'FSB5'   +0x04 version (1)          +0x08 sample count   +0x0C size of the sample headers
+0x10 size of the name table              +0x14 size of the data
+0x18 codec    +0x1C 0, or 1 for Vorbis   +0x20 eight zero bytes and a 24-byte hash
+0x3C sample headers, then the name table (u32 offsets, then the names), then the data
```

A sample header is a `u64`: bit 0 "chunks follow", 4 bits of rate code (9 is 48,000 Hz), 2 bits of channels (1, 2,
6, 8), 27 bits of data offset divided by 32, 30 bits of length in frames. Each chunk after it is a `u32` (bit 0
"another follows", 24 bits of size, 7 bits of kind) and its bytes: 2 a rate in Hz that overrides the code, 3 a loop
(first and last frame), 6 the XMA seek table, 11 the Vorbis setup, 13 the loudest point. Each sample's data is
padded to 32 bytes. The game takes a block whose samples changed under the old hash.

| Codec | In the game |
|---|---|
| 10, XMA2 | plays: every stock bank. Only Microsoft's console tools write it, and PC FMOD can't play it. vgmstream decodes it |
| 2, 16-bit PCM | plays. **Proven in game**, in a stock bank written again whole and in a car pack's engine bank. About ten times the size of XMA2 |
| 15, Vorbis | plays. **Proven in game**, in the menu bank and a car's engine bank |
| 11 MPEG, 12 CELT | the exe has decoders; never tried |

**A block has one codec.** Change one sample and every other sample in the bank has to be written again in the same
codec.

### Listing a bank

This Python lists a bank's samples. It was run on stock, PCM and Vorbis banks.

```python
# banklist.py
import struct, sys

RATES = {1: 8000, 2: 11000, 3: 11025, 4: 16000, 5: 22050, 6: 24000, 7: 32000, 8: 44100, 9: 48000, 10: 96000}
CODECS = {2: 'PCM16', 10: 'XMA2', 11: 'MPEG', 12: 'CELT', 15: 'Vorbis'}

def chunks(d, at, end):
    """(id, kind, start, end) of each chunk; kind is set for RIFF and LIST, whose own chunks begin at start."""
    while at + 8 <= end:
        cid, size = struct.unpack_from('<4sI', d, at)
        box = cid in (b'RIFF', b'LIST')
        yield cid, d[at + 8:at + 12] if box else b'', at + (12 if box else 8), at + 8 + size
        at += 8 + size + (size & 1)

def find(d, want, at=0, end=None):
    """(file offset, data) of every chunk of one id, anywhere in the tree."""
    for cid, kind, a, b in chunks(d, at, len(d) if end is None else end):
        if cid == want:
            yield a, d[a:b]
        elif kind:
            yield from find(d, want, a, b)

def samples(d, fsb):
    """The FSB5 block at file offset fsb: its codec, and (name, rate, channels, frames, {chunk kind: bytes})."""
    magic, version, count, heads, names, size, codec = struct.unpack_from('<4s6I', d, fsb)
    assert magic == b'FSB5' and version == 1
    at, out = fsb + 0x3C, []
    for i in range(count):
        v, = struct.unpack_from('<Q', d, at)
        at += 8
        more, rate, chans = v & 1, RATES.get(v >> 1 & 15, 0), (1, 2, 6, 8)[v >> 5 & 3]
        frames, extra = v >> 34, {}
        while more:
            c, = struct.unpack_from('<I', d, at)
            more, n, kind = c & 1, c >> 1 & 0xFFFFFF, c >> 25
            extra[kind] = d[at + 4:at + 4 + n]
            at += 4 + n
        if 2 in extra:
            rate, = struct.unpack('<I', extra[2][:4])
        table = fsb + 0x3C + heads
        o, = struct.unpack_from('<I', d, table + 4 * i)
        name = d[table + o:d.index(b'\0', table + o)].decode('utf-8')
        out.append((name, rate, chans, frames, extra))
    return CODECS.get(codec, codec), out

if __name__ == '__main__':
    d = open(sys.argv[1], 'rb').read()
    print('FMT', struct.unpack('<2I', next(find(d, b'FMT '))[1][:8]), 'events', len(list(find(d, b'EVNT'))))
    for _, sndh in find(d, b'SNDH'):
        if len(sndh) >= 12:                                  # a bank without samples has an empty one
            codec, got = samples(d, struct.unpack_from('<I', sndh, 4)[0])
            for name, rate, chans, frames, extra in got:
                loop = struct.unpack('<2I', extra[3][:8]) if 3 in extra else ''
                print(f'{name}  {codec} {rate} Hz {chans} ch {frames / rate:.3f} s {loop}')
```

A stock sample's name ends in its asset id in braces: `Engine_02791 {0f118a82-7519-402d-ac63-b7559ad32708}`.

### Vorbis

An FSB5 Vorbis sample is its Vorbis packets, each after a `u16` size, **with the three header packets left out**.
Chunk 11 says which setup header to use: a `u32` id, the `u32` size of a seek table, then the table, pairs of
(frame, byte offset) where pair k is the last packet with fewer than k x 48,000 frames decoded once it is in. Block
sizes are always 256 and 2,048.

- The id is the CRC32 of the setup header, and the player must already hold that header. The game holds 161, in a
  table at file offset 0x233B280 of the exe (32 bytes a row).
- Ordinary libvorbis makes headers the game holds at every quality from -1 to 10 for 32,000, 44,100 and 48,000 Hz,
  mono and stereo. At 96,000 Hz that is only true from quality 6, and below 32,000 Hz never. Check the CRC32
  against the table before you ship a bank.
- **The `u32` at +0x1C must be 1** for a Vorbis block. With 0 there, both PC libraries crash.
- **Make loops a multiple of 1,024 frames long.** FMOD plays a compressed sample through a buffer of two halves of
  1,024 frames, and a loop of another length can come round with four stale frames: a click, up to every other
  turn. In one car's bank 189 of 605 turns clicked before this, none after (measured in the PC libraries). Resample
  the loop to the nearest multiple and put the changed rate in chunk 2. Rates such as 47,677 Hz play at the right
  pitch, without a click: **proven in game**.
- A loop that starts partway into its sample should start on a multiple of 1,024 too, or its first turn can click.
  The game has only four such loops. 16-bit PCM has neither problem.

## 23.5 Replace a recording

**Proven in game:** `HZ2_SFX_UI.bank` with one menu sound swapped and all 89 samples written as 16-bit PCM, read
from `mediaoverride`. Every other menu sound played as before.

1. Copy the bank. Keep its **file name**, its bank id and its events as they are.
2. Decode all its samples to WAV. vgmstream reads the FSB5 block on its own, or the bank.
3. Put your recording in the sample's place: 48,000 Hz, 16-bit, and the **same number of channels**, or the level
   is wrong. A looping sample needs its loop points, and your recording should be as long as the old one: the
   event's timeline says how long the instrument plays, and a shorter one crashed the 1.04.04 library once.
4. Write a new block with every sample in the old order under the old names, put it in the bank, and correct `SNDH`
   and the sizes of `SND ` and `RIFF`.
5. Give the changed recording an id of its own (below).

```python
# putblock.py
import array, struct
from banklist import chunks, find

def pcm_block(tail, items):
    """An FSB5 block of 16-bit PCM at 48,000 Hz. items: (name, channels 1 or 2, PCM bytes, loop or None), in the
    old block's order. tail: the old block's 32 bytes from +0x1C (the flag, eight zeros and the hash)."""
    heads, data, names, offs = b'', b'', b'', []
    for name, chans, pcm, loop in items:
        frames = len(pcm) // (2 * chans)
        peak = min(max(map(abs, array.array('h', pcm)), default=0) / 32768, 1.0)
        v = 9 << 1 | chans - 1 << 5 | len(data) // 32 << 7 | frames << 34 | 1
        heads += struct.pack('<Q', v)
        if loop is not None:                                  # kind 3: first and last frame
            heads += struct.pack('<3I', 1 | 8 << 1 | 3 << 25, *loop)
        heads += struct.pack('<If', 4 << 1 | 13 << 25, peak)  # kind 13: the loudest point
        data += pcm + bytes(-len(pcm) % 32)
        offs.append(4 * len(items) + len(names))
        names += name.encode('utf-8') + b'\0'
    table = struct.pack(f'<{len(offs)}I', *offs) + names
    table += bytes(-(0x3C + len(heads) + len(table)) % 32)
    return (struct.pack('<4s6I', b'FSB5', 1, len(items), len(heads), len(table), len(data), 2)
            + bytes(4) + tail[4:32] + heads + table + data)

def put_block(bank, block):
    """The bank with another sample block. SND is the file's last chunk; SNDH says where the block is."""
    at = next(a for cid, _, a, _ in chunks(bank, 12, len(bank)) if cid == b'SND ')
    pad = -at % 32
    out = bytearray(bank[:at] + bytes(pad) + block)
    sndh = next(find(bank, b'SNDH'))[0]
    struct.pack_into('<2I', out, sndh + 4, at + pad, len(block))
    struct.pack_into('<I', out, at - 4, pad + len(block))
    struct.pack_into('<I', out, 4, len(out) - 8)
    return bytes(out)
```

This is the layout the game was heard playing, but this short version itself was only checked offline.
[FH2 Car Converter](https://github.com/Trinculo54/FH2-Car-Converter) has a fuller one for engine banks in
`tools/fm_engine_bank.py`, with a reader and writer for the whole chunk tree and for string tables.

**Recordings are shared between banks.** 4,056 of the game's 8,499 recordings are in more than one bank under the
same id (the `WAV ` chunk's, which `WAIB`+20 names): mostly cars' banks, and 33 in `MasterBank.bank` and another.
FMOD plays the copy of **whichever bank it loaded first**, for the events of both. So your recording under the old
id could go unheard behind another car's bank, or turn up in that other car. Give each changed recording a new id,
in its `WAV ` and in every `WAIB` that names it. **Offline only** (seen in both PC libraries; the recordings
replaced in game so far did play).

## 23.6 An event's numbers, curves and parameters

These can be changed **in place**: no chunk changes size, so the samples stay as they are (XMA2 included) and
nothing has to be decoded. It is the cheapest edit there is. Only a curve's points, when you add or remove some,
move the sample block.

**Proven in game** this way: a master track's pitch, an instrument's start on the timeline, and a point of a volume
curve. The rest was measured in FMOD's PC library, by changing one number and playing the event beside the
unchanged one, and is **offline only**.

| Number | Where | Unit |
|---|---|---|
| A track's volume and pitch | `BUS `, the two floats after the `u16` 8 | dB, semitones |
| An instrument's volume and pitch | `INST` +16, +20 | dB, semitones |
| When a sound starts on the timeline, and how long it plays | `TLNB`, the two arrays at +32 | 48,000ths of a second, `u32` |
| The stretch of a parameter a sound plays over | `PMLB`, the array at +48 | the parameter's own unit, start and length |
| A parameter's range and starting value | `PRMB`, floats after the name | its own unit. A parameter nobody sets stays at the starting value |
| A send's level | `SEFB` +36 | dB |
| An effect's values | `PMEF` | as FMOD's documentation has them for that effect |

Two effects to expect:

- **The master track's pitch moves the timeline too.** An octave down runs the timeline at half speed, so a sound
  placed at 0.25 s is heard at 0.5 s.
- **A curve can override the number.** Where there is a curve, the fixed number isn't used for a track's volume, a
  send's level or an effect's value. It is *added* to the curve for any pitch, and for the volume of an instrument.

### Curves

A curve is a `CTRL` and a `CURV` with the same id.

- `CTRL` (68 bytes): +16 what it drives, +32 the parameter sheet or timeline it follows, +48 the curve's id, +64 a
  `u32` saying which number: 0 volume or level, 1 pitch, 4 an instrument's fade, 1000 + n an effect's value n. On a
  nested event it can also be one of the numbers in `EVIB`, and then the curve drives that parameter of the nested
  event.
- `CURV`: +32 an array of points, 16 bytes each: where along the parameter, the value, the bend to the next point
  (-1 to 1), and 0. Points run upwards. **Along a timeline the first field is a `u32` in 48,000ths of a second**,
  not a float.

The value is **stored on a scale**, which the `PROP` row for that number gives by naming a `MAP `:

| Number | Stored | Real |
|---|---|---|
| Pitch | -1 to 1 | times 24 semitones: 0.5 is an octave up |
| Volume, level, three-band EQ gains | 10 down to -20 | the same, in dB |
| | -27, -32, -36, -39 | -30, -40, -50, -60 dB, straight lines between |
| | -42 | silent |
| Simple low pass, cutoff (most) | 0 to 1 | 10 to 22,000 Hz |
| Low pass and high pass, cutoff | 0 to 10 | 10, 100, 400, 750, 1,250, 2,000, 3,200, 5,500, 10,000, 18,000, 22,000 Hz, a step each |
| Parametric EQ, center frequency | 0 to 10 | 20 Hz, then the same steps |
| Parametric EQ, gain | 0 to 2 | -30 to 30 dB |
| Panner, direction and extent | -1 to 1, 0 to 1 | -180 to 180 degrees, 0 to 360 degrees |
| A nested event's parameter | 0 to 1 | that parameter's minimum to maximum |

Between two points FMOD runs along the stored numbers, not the real ones. With a bend `b`, the value has gone the
share `(1000^(b*t) - 1) / (1000^b - 1)` of the way at the share `t` of the distance; 0 is a straight line. The
stock engines' fades use -0.2547 on the way in and 0.2547 on the way out, which puts both at 0.707 in the middle:
two loops that fade over each other keep their loudness.

### Random amounts and envelopes

A `MODU` adds to the stored number: +16 what it works on, +32 which number, +36 the kind. Kind 1 is a random
amount, with the lowest and highest as floats at +42 and +46. Kind 0 is an envelope of ten floats from +42: the
amount at the start, at the peak and where it settles, then the seconds of attack, hold, decay and release, then
three more, probably bends. Amounts on a volume or level are in dB on the stored scale; on any other number with a
`MAP ` they are a percentage of that scale's length, so the common 3.125 on a pitch is 1.5 semitones. An envelope
on an instrument starts with the instrument, and one on a track or an effect starts with the event. **Offline
only.**

## 23.7 Limits, priority and distance

Four numbers in `EVNT` say how many copies of an event may be heard and who goes first:

| Offset | What | Stock values |
|---|---|---|
| +80 `u32` | copies at once | 65 for 2,742 events (the editor's "no limit", it seems), 1 for 1,406, 2 for 537 |
| +84 `u32` | priority for a channel, 0 to 256: **lower is kept first** | 128, 64, 192, 256, 0 |
| +88 `u8` | at the limit: 1, a new copy doesn't start; 0, the quietest goes silent | 0 for 3,704, 1 for 1,131 |
| +89 `u32` | how far ahead its sounds are scheduled | 0 mostly: leave it |

- With 0 at +88, FMOD sorts the copies by how loud they are now and silences the quietest until the limit is met.
  They keep running unheard and can come back. When each one started doesn't count.
- 65 is a real limit too: nothing was found that treats it specially.
- A nested event's own limit and priority don't count, only those of the event that was started (played in the
  1.03.07 library).

**Proven in game:** the byte at +88, changed from 0 to 1 on the pause menu's tab sound, whose limit is 1. Quick
presses then played one whoosh instead of restarting it. The rest is **offline only**.

**Distance belongs to the panner**, not the event. An event is 3D when its master track has one. Its rolloff value
decides what distance does between its minimum and maximum distance (**offline only**, played with 10 and 200):

| Value | Rolloff | At the maximum distance |
|---|---|---|
| 0 | linear squared | silent |
| 1 | linear | silent |
| 2 | inverse | stops falling and stays there, -26 dB in the test |
| 3 | inverse, tapered | silent |
| 4 | custom | the panner does nothing: curves along the event's distance do it |

Closer than the minimum a sound gets no louder. So a sound you want to hear from farther away needs the panner's
maximum distance, or its distance curve, changed; its volume only makes it louder near by.

## 23.8 Copy an event, or change its parts

### What belongs to an event

To copy an event into another bank, or in place of another event, bring everything it owns:

- its timeline with its transitions, its parameter sheets and its parameters;
- the instruments on those, the `WAV `s they play with their samples, and every nested event, each with all of this
  again;
- its input bus and master track, and its audio tracks (the `GBUS` lists whose `GBSB`+18 leads to its master track);
- the effects and sends on all of them;
- its automation and modulators.

Four kinds name their owner without being named back, so look for them from the owner's side: `CTRL` (+16, +32),
`CURV` (+16), `MODU` (+16) and `GBSB` (+18).

Not the event's: the mixer bus its input bus plays into, return buses, VCAs and snapshots. Mapping curves (`MAP `)
are shared by a bank's events, and many are in `MasterBank.bank` too: whatever the master bank defines keeps its
id.

### Give one event another's sound

**Proven in game** twice: the pause menu's move sound replaced by a copy of the countdown's end tone from the same
bank, and the Acura Integra Type R's exhaust replaced by a copy of the Ferrari 250 GTO's (389 pieces, two nested
events, 52 samples).

1. Take the pieces above out of the source bank, and give every one a **new id**, swapped everywhere inside the
   copies. That includes the tracks and their effects: FMOD keeps one object per id, the first loaded, and a copy
   whose tracks keep the old ids plays into the *other* bank's event and isn't heard (**offline only**).
2. Remove the old event's pieces. Give the copy the **old event's id**, and the old input bus's mixer bus at
   `IBSB`+18. The game then finds the copy by the old path.
3. Put the samples in, all in one codec, and set the `WAV `s' indexes.
4. Put the pieces in their lists, correct every `LCNT` (adding one to a list that was empty), the list sizes and
   `SNDH`.

A car's event gets its parameters by name, so a copy may have parameters the old event lacked, and the other way
round. Don't copy a snapshot event, an event with a programmer instrument, or into a bank with a sound table
(unless you write the table again, [23.9](#239-sound-tables-and-their-keys)).

### Add and remove parts

A new track, sound, multi, nested event, effect, send or curve can be put into a stock event, and any of them taken
out. **Proven in game:** a new track with an echo, a multi of two tones and a nested event in menu sounds; and in
an engine, two loops taken out and a new one put in that fades in and out along the revs and follows them in pitch.
Sends, the other effects and modulators have only been played offline.

| Part | Its list | What names it |
|---|---|---|
| A track | `GBUS`: `GBSB`, `BUS `, rows 1 and 0 | its own `GBSB`+18 names where it plays into |
| A sound | `WAIT`: `WAIB`, `INST`, rows 0, 4, 1, 5, 6, 7, 8, 9 | `TLNB` (the second array, or the first when it loops), or `PMLB` |
| A multi | `MUIT`: `MUIB`, `PLST`, `INST`, the same rows | the same, always the first array of `TLNB` |
| A nested event | `EVIT`: `EVIB`, `INST`, the same rows, 3, and one per parameter handed on | the same as a multi |
| An effect | `BEFF` or `PEFF`: `BEFB` or `PEFB`, `PMEF`, a row from 1000 up for each float | one of the two arrays of a `BUS ` |
| A send | `SEFF`: `SEFB`, row 0 | the same |
| A curve | `CTRL` and `CURV` | the `CTRO` of its sheet or timeline, and the `PROP` row of the number it drives |

"Rows" are `PROP` chunks in the part's `LIST PRPS`, in that order; one with nothing on it is the number, 2, sixteen
zero bytes and two empty arrays. A sound in a multi has zeros for its timeline and track and 32 at `INST`+77.

- **Don't take out an engine event's last send.** An engine's `_Engine` event is silent when `Focus` is 0, which is
  how every other driver's car is heard, except through its send. Without it, other cars lose their engine.
- **A multi or nested event isn't cut off by the end of its place** on the timeline; a single sound is.
- **A stereo sound needs stereo tracks** from there to the first panner. Mono sounds on a track raised to stereo
  come out 1.8 dB louder.

### The smallest new event

An event built from nothing plays in the 1.04.04 library; it hasn't been tried in the game.

| List | What to put in it |
|---|---|
| `EVTS` | `EVNT`: id, 16 zero bytes, timeline id, input bus id, master track id, `u32` 65, `u32` 128, 5 zero bytes, the array of parameter ids, an empty array, 4 zero bytes |
| `IBSS` | `LIST IBUS`: `IBSB` (id, `u16` 24, the mixer bus's id, `u32` 2, `ffffffff`), `BUS `, its rows |
| `MBSS` | `LIST MBUS`: `MBSB` (id), `BUS `, its rows |
| `TLNS` | `LIST TMLN`: `TLNB` (id, event id, five empty arrays), an empty `TRNS`, `CTRO` |
| `PRMS` | `LIST PARM` for each parameter: `PRMB` (id, 5 zero bytes, name, minimum, maximum and start as floats, 9 zero bytes, an array of its own id), its rows |
| `PMLS` | `LIST PMLO` for each parameter: `PMLB` (its id twice, the event's id, an empty array), `CTRO` |

It also needs a path the game can find, and something that asks for it: see
[23.13](#2313-getting-a-bank-into-the-game).

## 23.9 Sound tables and their keys

Speech, music and radio samples aren't tied to an event. The game asks FMOD for a sample **by name**
(`Studio::System::getSoundInfo`, `game+0x1A98920`), and FMOD looks the name up in the sound table of every loaded
bank. 217 banks have a table (the `HZ2_DX`, `HZ2_MX` and `HZ2_VO` ones), with a key for each of their 17,841
samples.

`STBL` is: `u32` 1, `u32` 0, `u16` n, n keys of 8 bytes in rising order as little-endian numbers, `u16` n again,
then n entries of 3 bytes: the sample's index as a `u16`, and a 0. In banks without a table the chunk is empty.

**A key is Bob Jenkins' lookup3 hash (`hashlittle2`, both seeds 0) of the sample's name.** The name is the one in
the sample block without the id in braces, and case matters. All 17,841 stock keys match, so a table can be written
for any list of names:

```python
# soundkey.py
import struct

M = 0xFFFFFFFF
def rot(x, k): return (x << k | x >> 32 - k) & M

def sound_key(name):
    d = name.encode('utf-8')
    a = b = c = (0xDEADBEEF + len(d)) & M
    while len(d) > 12:
        x, y, z = struct.unpack_from('<3I', d)
        a, b, c = (a + x) & M, (b + y) & M, (c + z) & M
        a = (a - c & M) ^ rot(c, 4);  c = c + b & M
        b = (b - a & M) ^ rot(a, 6);  a = a + c & M
        c = (c - b & M) ^ rot(b, 8);  b = b + a & M
        a = (a - c & M) ^ rot(c, 16); c = c + b & M
        b = (b - a & M) ^ rot(a, 19); a = a + c & M
        c = (c - b & M) ^ rot(b, 4);  b = b + a & M
        d = d[12:]
    if d:
        x, y, z = struct.unpack('<3I', d.ljust(12, b'\0'))
        a, b, c = (a + x) & M, (b + y) & M, (c + z) & M
        c = (c ^ b) - rot(b, 14) & M
        a = (a ^ c) - rot(c, 11) & M
        b = (b ^ a) - rot(a, 25) & M
        c = (c ^ b) - rot(b, 16) & M
        a = (a ^ c) - rot(c, 4) & M
        b = (b ^ a) - rot(a, 14) & M
        c = (c ^ b) - rot(b, 24) & M
    return c | b << 32

def sound_table(names):
    """STBL's data for a bank whose sample block holds these names, in this order."""
    rows = sorted((sound_key(n), i) for i, n in enumerate(names))
    n = struct.pack('<H', len(rows))
    return (struct.pack('<2I', 1, 0) + n + b''.join(struct.pack('<Q', k) for k, _ in rows)
            + n + b''.join(struct.pack('<HB', i, 0) for _, i in rows))

assert struct.pack('<Q', sound_key('HZ2_VO_Ashley_PDLC_Barn1_1_Barnfind')).hex() == '7b422fef924c05a1'
```

Replacing a recording in such a bank leaves the names, and so the table, alone. Adding, removing or renaming a
sample means writing the table again. The same line has the same name in every language's bank.

## 23.10 Spoken lines

Which line is spoken when is in `media\audio\vo\DialogueScript.xml`: 623 triggers and 816 lines.

```xml
<Trigger id="GarageGreet">
    <Param_Cooldown value="0.0"/>
    <Event name="Ashley/HZ2_VO_Ashley_Greet_GarageGreet_1"/>
    <Event name="Ashley/HZ2_VO_Ashley_Greet_GarageGreet_2"/>
</Trigger>
```

The game fires a trigger by its id. A line is `<voice>/<sample name>`: the game splits it at the last slash
(`game+0x1014FC0`), finds the sample by its name in any loaded bank, looks up the event `event:/Master/VO/<voice>`,
and plays the event with that sample as a stream (`game+0x100DF30`). The voice events are in `HZ2_VO.bank`: Ashley,
Ben, Anna, SatNav and more, each with its own processing and place in the mix. If the sample or the voice isn't
found, nothing plays.

| Row | Meaning | When it isn't given |
|---|---|---|
| `Param_Cooldown` | how long before the trigger speaks again. The game divides it by the number of lines in the trigger. Minutes, by the script's own comment | 60 |
| `Param_DelayTime` | seconds, by the comment | 1 |
| `Param_Disabled` | on for `true` | off |
| `Param_PlayASAP` | on for `true` | off |
| `Param_MaxQuePos` | the loader compares it with the word `true`; any number reads as 0 | -1 |

How the last three act in play isn't read. A trigger that should always speak needs `<Param_Cooldown value="0.0"/>`.

### Add a line of your own

**Proven in game:** the garage's greeting became a 5-second recording from a new bank, in Ashley's voice event, and
the Autoshow's a stock line of Ben's, with only these files in `mediaoverride`.

1. **A bank of your own**, for example `MyMod_Lines.bank`. Start from a stock speech bank (`HZ2_DX_*`): it has a
   bank id, empty lists, a sample block and a sound table. Give `BNKI` a new id, replace the samples with yours
   (48,000 Hz mono, 16-bit PCM, names of your choosing) and write `STBL` from the names. Put your mod's name in the
   sample names, because a name is looked up in every loaded bank.
2. **A row in `media\audio\AudioBanks.xml`**, under `GlobalBanks`: `<Bank name="MyMod_Lines" localised="false"/>`.
   The loader (`game+0x101EDB0`) reads as many rows as there are.
3. **An `<Event>` row** under a trigger in `DialogueScript.xml`: `<Event name="Ashley/MyMod_Hello_1"/>`.

The bank goes in `mediaoverride\audio\fmodanthem\durango`, the XML files in `mediaoverride\audio` and
`mediaoverride\audio\vo`. Both XML files are shared by every mod that adds lines: start from the copy the player
already has and add your rows, don't replace it.

Spoken lines in the game are one channel, at about -17 LUFS with peaks near -3 dB. Match that, or yours will jump
out.

**In several languages:** a bank with `localised="true"` is read as `<name>_<language>.bank`, so make one each for
BR, DE, EN, ES, FR, IT, JP, MX, PL and RU, each with its own bank id and the same sample names. A bank that isn't
localised speaks the same in every language. Localised banks of one's own are **offline only**.

### Play a line from a flow or a mod

All of this is read from the code and **offline only**.

- **A new trigger id works as far as the code goes.** `CDialogueManager::SerializeAndInitMappings`
  (`game+0x85AFA0`) makes a trigger for every `<Trigger id>` in the file, known or not. It has to be there when the
  game starts.
- **From a flow** ([stateflow.zip](04-game-data.md#stateflowzip-which-page-opens-when)), the state `trigger_vo` of
  `global.xml` plays one:

  ```xml
  <node state="global.trigger_vo" target="ANNANavNearestEvent" />
  ```

  It also takes `blocking`, `one_shot`, `use_custom_handlers`, `blockui` and `pausable`.
- **From a cutscene**, the message `PlayVO:<trigger>` does it
  ([19.11](19-cinematics.md#1911-sounds-subtitles-messages-and-ui-panels)).
- **From a mod**, the flow state ends in `game+0x511340`: the `DialogueModule`, a pointer for the status, the
  trigger's name as a `std::string`, five option bytes and a float, and a line number or -1. It looks the trigger
  up, checks the cooldown and queues the line. Status 2 means no such trigger, or still cooling down; 4 means
  `one_shot` and already played. Which thread may call it isn't known; a flow avoids the question.
- **The profile remembers.** `game+0x511340` counts each trigger it plays, by name, in the player's profile;
  `one_shot` reads that count. A new trigger name probably gets a record in the save too (unconfirmed).
- **Gameplay lines have no subtitles.** The script holds no text, and the exe's subtitle classes belong to
  cutscenes and the video player.

## 23.11 The audio XML files

235 XML files sit under `media\audio`. **Edit them as text, in place.** The game's reader is loose: comments full
of dashes, a bare `&` and stray text are all in the stock files, and a strict XML library refuses eleven of them.
It decodes no entities either, so a library that writes `&amp;` changes what the player sees.

What each file does, and the fields its loader reads. An attribute that isn't listed isn't read. That these are the
fields is **offline only**; only `DialogueScript.xml` and `AudioBanks.xml` have been heard changed in game.

| File | Loader | What it decides |
|---|---|---|
| `AudioBanks.xml` | `game+0x101EDB0` | the banks loaded at the start: `Bank` with `name`, `localised`. 29 rows, 7 localised |
| `vo\DialogueScript.xml` | `game+0x85AFA0` | spoken lines ([23.10](#2310-spoken-lines)) |
| `ui\UI4Audio.xml` | `game+0x101F8F0` | which event a menu action plays: `UITrigger` with `trigger`, `fmodevent`. 177 rows |
| `AudioGlobals.xml` | `game+0x101E7C0` | `GlobalEvent` (`ReferenceName`, `EventName`): weather sounds, and which traffic sound a traffic car's engine name gets. `CarWithSoftTop` and `CarWithNoWipers` (`EngineName`): 24 and 12 cars |
| `AudioCollisionInfo.xml` | `game+0x101AD30` | `CollisionEvent` (`Material1`, `Material2`, `PlayMaterial`); `BreakEvent` (`Group`, `Event`) with `Smashable` `Name` rows: **the break sound of a breakable object, by its model name**. 41 events cover 763 names. Seven timings for scrapes |
| `AudioSnapshotInfo.xml` | `game+0x101B640` | the mixer's states (pause, rewind, the volume options): `Snapshot` with `Name`, `EventName`, `ParamName`, `ParamMinValue`, `ParamMaxValue`, `Category` |
| `AudioSurfacesInfo.xml` | `game+0x101BD00` | tire sounds on a change of surface: `SurfaceTransitionType` with `Name`, `PrevSurfaceType`, `CurrSurfaceType`; `TireOffGroundMinTimeThreshold` |
| `AudioPassbyInfo.xml` | `game+0x196B130` | pass-by sounds: `Profile` with `Name`, `LeadInSeconds`, `DurationInSeconds`, `Event`, `InstanceLimit`, and which kind of car gets which |
| `SatNavConfig.xml` | `game+0xA4FA10` | the 77 sat-nav phrases: `AudioEvent` `name` is a sample name |
| `AmbientEmitterInfo.xml` | `game+0x196E2D0` | the festival emitters' `Radius` |
| `Reverb_Types.xml` | `game+0x101F4C0` | `ReverbType` `Group`: the mixer bus of each reverb |
| `RadioInfo_<language>.xml` | `game+0x100FD20` | stations and playlists ([9.2](09-hooks-audio-weather-liveries.md#92-add-a-station)). `SoundName` is a sample name in a radio bank's sound table. `RadioInfo.xml` is read if the language's file is missing |
| `cars\GlobalCarSettings.xml`, `cars\<engine>.xml` | `game+0x101D000` | how the car's values are shaped on the way to its engine ([23.12](#from-the-car-to-the-parameters)) |

- **These five are never asked for**, and editing them does nothing: `Ambience_Templates.xml`,
  `Placeable_Audio_Events.xml`, `Triggerable_Audio_Events.xml`, `Reverb_Templates.xml`, `Reverb_Snapshots.xml`.
  Their names are nowhere in the exe.
- `AudioGlobals.xml` is opened past the file resolver; see [3, What can be
  overridden](03-extra-options.md#what-can-be-overridden).
- By the code, a break sound for a new breakable object needs no hook: add a `Smashable` row with its model name
  under the `BreakEvent` of a material that fits.

## 23.12 Engine banks

A car's sound is the bank `PG_<name>.bank`, where the name is its engine's `Data_Engine.MediaName`. It has three
events with a path, `event:/Master/PG_Cars/PG_<name>/PG_<name>_Engine`, `_Exhaust` and `_Intake`, all three going
at once. Each holds loops recorded at fixed revs, laid along `EngineRPM`, each with its pitch following the revs
(`INST`+53 and +69) and fading over into the next. The database side, and what the three groups look like in
memory, is in [14.15](14-cars.md#1415-engine-sound) and [9.4](09-hooks-audio-weather-liveries.md#engine-sound).

### An engine sound of its own

**Proven in game** in car packs: engines built from recordings, and new turbo whistles, blow-offs and backfires.

- Make the bank from a stock `PG_` bank close to the engine you want, under a new file name `PG_<new name>.bank`.
  Give it new ids for the bank and **everything its events own, tracks included**
  ([23.8](#238-copy-an-event-or-change-its-parts)).
- The game looks paths up in `MasterBank.strings.bank` only. Give your bank a string table (`STDT`) with its three
  event paths under the new name: **FH2 Mod Platform 2.9.2 and later** adds a car pack's `PG_` bank's paths to the
  game's list as it starts, and logs how many. Without that, the car is silent.
- Put the bank in the pack's `media\audio\fmodanthem\durango`, and set the engine's `MediaName` to `<new name>` in
  the pack's SQL. A pack with a bank and SQL and no car works.
- [FH2 Car Converter](https://github.com/Trinculo54/FH2-Car-Converter) shows one way to build such a bank, and its
  `write_strings` writes the string table.

To put recordings in place of the stock engine, replace the instruments that sit directly on the event's
`EngineRPM` sheet. The running sound of every stock engine is there, on one or two tracks nearly always, while
turbo, backfires and gear changes sit on other sheets or in nested events. Then:

- Place each recording around its own revs, with a fade as wide as the gap to its neighbor.
- Two more things still sound like the old engine: the **burble** off the throttle (`Burble_A_*`, in the Exhaust
  event, in 346 banks) and, in some banks, a low loop for the subwoofer with `LFE` in its name.
- For cockpit recordings, use a second set of loops on a track whose volume follows `View`, silent at 0 and 1 and
  full at
  2. **Proven in game:** heard from the driver's seat only.
- Every car engine goes through a shared group in the mixer, with a compressor at about -27 dB and 4:1 and 7.5 dB
  of make-up (**offline only**, read from `MasterBank.bank`). Small differences in level between loops are
  flattened there.

### What the game sends an engine

Once a frame the game sets the three events' parameters from the car. A parameter an event doesn't have is skipped.
Read from the code (**offline only**), except `View` 2 and `Focus`, which are proven in game.

| Parameter | What it is | Sent to |
|---|---|---|
| `EngineRPM` | the revs, after the shaping below. 0 to 20,000 | all three (`game+0x1016A50`) |
| `Throttle` | the pedal, 0 to 1; three quarters of it during a shift | all three |
| `ThrottleDelta` | how much the throttle moved since the last frame, held to 10 a second | all three |
| `PosTorque`, `NegTorque` | what the engine pulls, 0 to 1, and holds back, 0 to -1, as a share of the most it can | all three |
| `Boost` | boost over the most the car makes, 0 to 1. A car with neither turbo nor supercharger has its throttle here | all three |
| `ClutchPosition` | 1 when the clutch grips, 0 when it is open | all three |
| `View` | 0 outside, 1 the hood and bumper cameras, 2 the driver's seat | all three |
| `Focus` | 1 for the car being followed, 0 for any other | all three |
| `MaxAudibleOverride` | how much of the car is heard. At 0 it is silent | all three |
| `Doppler` | semitones, -12 to 12 | all three |
| `Gear` | 0 reverse, 1 to 8, 9 neutral. The stock banks stop at 8 | Engine (`game+0x1016960`) |
| `GearRatio`, `TransmissionRPM` | the gear's ratio, the gearbox side of the clutch | Engine |
| `MissedShift` | 1 on a missed shift | Engine |
| `Backfire` | 1 for one frame when the exhaust should pop | Exhaust (`game+0x1016A00`) |
| `SuperchargerRPM`, `TurboRPM` | revs from idle to redline, 0 to 1; the turbo's spin, 0 to 1 | Intake (`game+0x1016C80`) |
| `EngineUpgradeLevel` | the camshaft's level, once as the car is built | Engine |
| `ExhaustUpgradeLevel` | 0 to 3, once | Exhaust |
| `IntakeUpgradeLevel`, `TurboUpgradeLevel`, `CSCUpgradeLevel` or `DSCUpgradeLevel` | 0 to 3, once | Intake |

`EngineRPMDelta` and `TurboBoostDelta`, which 13 cars' events have, are never sent. There are more for reverb and
for the echo off nearby walls. **No parameter says whether the engine runs**, and no stock bank has a starter or
shut-off sound: those need a mod that plays them, not just a bank.

Backfires are chance: off the throttle, between 60 % and 75 to 82 % of the way from idle to the redline, 5 to 15 in
a hundred at each try, then none for 0.7 to 1.8 seconds, by the kind of exhaust (`game+0xF7D8A0`).

### From the car to the parameters

Two files shape the numbers first (`game+0x1027550`): `media\audio\cars\GlobalCarSettings.xml`, then the car's own
`cars\<engine>.xml`, which only says what is different.

- **`CamshaftRPMScalar`** stretches the revs so that idle stays where it is and the car's redline lands on the top
  of the recordings: `StockMaxRPM` for the first camshaft, `L3MaxRPM` for the last. The Integra Type R revs to
  8,400 and its recordings are played up to 8,800. 145 stock banks have no such file, and then next to nothing is
  stretched: make the loops of a bank of your own reach the car's redline.
- **`ScalarDuringState`** (0.75) lowers the throttle during a shift.
- **`RPMDrivelineFlex`**, `TransmissionDrivelineFlex` and `ThrottleDrivelineFlex` make the revs wobble after a
  shift. Only 20 cars use them.
- **`ClampRateOfChange`** limits how fast boost and `ThrottleDelta` move. Boost's limit never takes effect, because
  the files give it in another unit.

### Turbo, blow-off and superchargers

These are nested events in the **Intake** event, along the level of the fitted part, so they only sound when the
car has one. Built from the files and played in the PC library; new sounds in place of the turbo's are **proven in
game**.

- **Turbo** (`TurboUpgradeLevel`): an idle loop on the timeline, and a whistle made of loops along `Boost`. When
  `Throttle` falls under about 0.2, a transition jumps to the marker `Blowoff`, where `Boost` picks: high (about
  0.6 to 0.85 and up) plays the loud blow-off, about 0.2 and up the soft one, less nothing. The limits differ from
  car to car. It works because the game's boost takes a moment to fall: play the event offline with boost dropped
  to 0 at once and it never blows off.
- **Superchargers**: `DSCUpgradeLevel` for a positive-displacement one (5 to 7 loops along `EngineRPM`) and
  `CSCUpgradeLevel` for a centrifugal one (`CSC_Whistle` over the whole range, with a pitch curve). 0 is none. Put
  a new supercharger sound in the Intake event: the Engine event doesn't get these parameters.
- **Backfires** are samples on `Backfire` in the Exhaust event. A bang is mostly peak, so a recording at full scale
  still sounds 10 to 14 dB quieter than the stock ones, which are squashed. Raise the instrument's volume for the
  rest.

### The game's saturator

`Turn10Saturator` is an effect of the game's own on 340 of the engine banks. Its two values are the input gain, 0
to 48 dB, and the saturation `s`, 0 to 1. For each sample `x` (`game+0x20FE30`, **offline only**):

```text
v = |x| * 10^(gain / 20)
if v > s:  v = v / (v + 1 - s)
the sign of x is put back
```

At `s` = 1 everything over full level is cut off flat; at 0 everything is bent. Half the stock ones have a gain of
11.5 dB or more, often moved by `Throttle`, `EngineRPM` or `Boost`. So recordings put in place of the stock loops
come out louder and rougher than they went in.

## 23.13 Getting a bank into the game

- **Replace a stock bank:** the same file name under `mediaoverride\audio\fmodanthem\durango`. **Proven in game**
  for the menu bank and an engine bank. It needs media overrides on ([3, Media
  overrides](03-extra-options.md#media-overrides)). Two mods that change one bank can't both win, so say which bank
  you ship.
- **From a car pack** ([2, Car packs](02-platform.md#car-packs)): a pack's `media` folder is mounted ahead of the
  game's and banks use the same lookup, so any changed bank can come from a pack by the code. An engine bank from a
  pack is **proven in game**; any other kind is **offline only**. With Extra Options, a pack is left out as a whole
  when `mediaoverride`, `mediapc` or one of its mods has the same file.
- **Under a new name**, a bank is only loaded if something asks for it:

| New bank | What asks for it |
|---|---|
| `PG_<name>.bank` in a car pack | the engine's `MediaName`; the platform adds its paths. **Proven in game** |
| A bank listed in `AudioBanks.xml` | the game, at the start. Its *samples* are then found by name. **Proven in game** |
| The same, for its *events* | nothing adds their paths to the game's list, so they can't be found by path |
| `AudioBankLoad`, `AudioBankUnload` in a flow | the stateflow has states of these names, which load and unload a bank by name through the audio queue (`game+0x1012400`, `game+0x1023A50`). **Offline only** |

- **Banks stay loaded.** The bank manager (`game+0x10121E0`) keeps one bank per lower-cased path for as long as
  something uses it. A car holds its own, so a changed engine bank is read again after a change to another car,
  unless a car near you has the same engine (**offline only**). Banks from `AudioBanks.xml` need a restart. What
  else can be reloaded while the game runs is in [chapter 24](24-live-changes.md).
- **World audio** is the exception: an area's ambient banks are inside the GeoChunks, not loose
  ([10, FMOD bank entries](10-file-formats.md#fmod-bank-entries-key-type-0x0a)).

## 23.14 What goes wrong

The silent copy under a second name was met in the game. The crashes and clicks were met in FMOD's PC libraries,
and the rest follows from the rules above.

| Symptom | Cause | Fix |
|---|---|---|
| A new car or engine is silent | its event paths aren't in the game's list | a string table in the bank, platform 2.9.2 or later, or a stock name |
| A bank copied under a second file name is silent, with no log line | the same ids twice: the second load fails | new ids for the bank and everything in it |
| The new car is silent only when the car it was made from was there first | its tracks or effects kept the old ids, and play into the other bank's event | new ids for `GBSB` and the effects too |
| The replaced sound plays the old recording, or your recording turns up in another car | a recording shared under one id; the first bank loaded wins | a new id for the `WAV ` and the `WAIB`s that name it |
| Crash while the bank loads | an object in a list that had no `LCNT` | add the count with the first object |
| Crash as a Vorbis bank loads | 0 at +0x1C of the block | 1 for Vorbis |
| A click at a steady speed, every second or so | Vorbis loops that aren't a multiple of 1,024 frames | resample them, with the rate in chunk 2 |
| The whole bank is ignored | the wrong `FMT ` version | write (46, 44) in the game's layout; don't just change the numbers of a newer bank |
| A sound plays 2 to 3 dB off, or has lost its width | a stereo sample on mono instruments and tracks | match the channels, or raise the layout down to the panner |
| The volume you set does nothing | a curve drives it | change the curve's points |
| A spoken line never plays | the sample name doesn't match in case, or is missing from `STBL`, or the trigger is cooling down | check the key, set `Param_Cooldown` to 0 for a test |
| An XML edit does nothing | the file is one of the five that are never read, or the attribute isn't one the loader reads | [23.11](#2311-the-audio-xml-files) |
| Other drivers' cars have no engine | the Engine event's send was removed | put it back |
| An engine plays an octave low in a test player | `Doppler` isn't set | set it to 0 |

## 23.15 Master address table

All **offline only** (read from the code) unless the chapter says otherwise. None needs a hook for the jobs above.

| RVA | Address | What |
|---|---|---|
| **FMOD in the exe** | | |
| `game+0x1003840` | `0x141003840` | FMOD start-up: 250 channels |
| `game+0x1AE6779` | `0x141AE6779` | the bank version check |
| `game+0x1AF76D0` | `0x141AF76D0` | `EVNT` reader |
| `game+0x1A98920` | `0x141A98920` | `Studio::System::getSoundInfo`; called from `game+0x100DF30` and `RadioStreamFmod::load` |
| `game+0x1A99830` | `0x141A99830` | `Studio::System::lookupID` |
| `game+0x1A9A550` | `0x141A9A550` | `Studio::System::registerPlugin` |
| `game+0x1A9B1E0` | `0x141A9B1E0` | `ParameterInstance::setValue` |
| `game+0x1019B80` | `0x141019B80` | registers the game's own effects |
| `game+0x20FE30` | `0x14020FE30` | `Turn10Saturator`'s sum; its description is built at `game+0x2100B0` |
| **Banks** | | |
| `game+0x10121E0` | `0x1410121E0` | bank manager: one bank per lower-cased path |
| `game+0x1012400`, `game+0x1023A50` | `0x141012400`, `0x141023A50` | load and unload a bank by name |
| `game+0x101EDB0` | `0x14101EDB0` | reads `AudioBanks.xml` |
| **Dialogue** | | |
| `game+0x85AFA0` | `0x14085AFA0` | `CDialogueManager::SerializeAndInitMappings` |
| `game+0x85A5F0`, `game+0x85A6D0` | `0x14085A5F0`, `0x14085A6D0` | find or make a trigger by name; find only |
| `game+0x85AD30` | `0x14085AD30` | queue a line: manager, trigger, line number, a flag |
| `game+0x511340` | `0x140511340` | play a trigger by name, with cooldown and profile record |
| `game+0x505E70`, `game+0x506FA0` | `0x140505E70`, `0x140506FA0` | a trigger's cooldown; the time since it last played |
| `game+0x946390` | `0x140946390` | `States::TriggerVO` starting |
| `game+0x1014FC0` | `0x141014FC0` | splits `<voice>/<sample>` |
| `game+0x100DF30` | `0x14100DF30` | finds the sample and the voice's event, and plays them |
| **A car's sound** | | |
| `game+0x101D000` | `0x14101D000` | reads `cars\GlobalCarSettings.xml` and the car's own file |
| `game+0x1027550` | `0x141027550` | shapes the car's values |
| `game+0x1016A50` | `0x141016A50` | sends the common parameters (**proven in game**, [9.4](09-hooks-audio-weather-liveries.md#engine-sound)) |
| `game+0x1016960`, `game+0x1016A00`, `game+0x1016C80` | `0x141016960`, `0x141016A00`, `0x141016C80` | sends the Engine's, Exhaust's and Intake's own |
| `game+0xF7D8A0` | `0x140F7D8A0` | decides a backfire |

The loaders of the other XML files are in the table in [23.11](#2311-the-audio-xml-files).

## 23.16 Open questions

- How a trigger picks among its lines. The exe's only `srand` is in the dialogue picker, so at random is the likely
  answer.
- Whether the game plays an event built from nothing, or a copy under a new path in a car pack's bank. FMOD's own
  libraries play both.
- What the game does with an engine event started beside the usual three in a `PG_` bank.
- Changed send levels, effect values (other than an echo's), random amounts and envelopes: played offline, not yet
  heard in game.
- The first bank the game loads when two share a recording.
- The values of `ShapeEQComp` and `Stereo Transceiver`, a scatterer's own settings, and what the third byte of a
  sound table's entry is for.
- FMOD's live update, which lets FMOD Studio watch a running game, is compiled in behind the start-up option
  `audioprofile`. Nobody has made it work here. By the code it listens on port 9264 on every address of the PC, so
  don't turn it on for players.
