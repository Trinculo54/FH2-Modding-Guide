# 20. Making UI pages: XAML in depth

FH2's pages look like WPF, and most WPF habits carry over, but the game reads them with a reader of its own that
never reports a mistake: a typo is either ignored without a word or stops the game. This chapter says which mistakes
do which, how the game turns text into values, where its layout differs from WPF's, what text and the drawing
presets do, how the pad moves over tiles, and what the game's own pages and HUD can be bound to. For where the files
live, see [4.7](04-game-data.md#47-the-ui-uizip-and-stateflow). For the addresses behind pages, the shared menu files
and the patterns already used on the HUD, see [8.6](08-hooks-ui-camera-input.md#86-add-a-page-or-menu). For adding a
page through the platform, see [Pages](02-platform.md#pages).

Status words are the guide's: **proven in game**, **offline only** (read from the exe's code or from the stock files)
and **unconfirmed**. Addresses are for `forza_durango_release_final.exe` of 24 Nov 2015, image base `0x140000000`.

## Contents

- [20.1 How the game reads a page](#201-how-the-game-reads-a-page)
- [20.2 Mistakes: ignored, or the game stops](#202-mistakes-ignored-or-the-game-stops)
- [20.3 How text becomes a value](#203-how-text-becomes-a-value)
- [20.4 Resources and keys](#204-resources-and-keys)
- [20.5 Markup extensions and bindings](#205-markup-extensions-and-bindings)
- [20.6 Layout, and where it differs from WPF](#206-layout-and-where-it-differs-from-wpf)
- [20.7 Text blocks and fonts](#207-text-blocks-and-fonts)
- [20.8 FZMaterial and its presets](#208-fzmaterial-and-its-presets)
- [20.9 Moving over tiles with the pad](#209-moving-over-tiles-with-the-pad)
- [20.10 What the pages and the HUD are bound to](#2010-what-the-pages-and-the-hud-are-bound-to)
- [20.11 Checklist: a page that won't crash](#2011-checklist-a-page-that-wont-crash)
- [20.12 Master address table](#2012-master-address-table)
- [20.13 Open questions](#2013-open-questions)

## 20.1 How the game reads a page

The reader (AVUI, Turn 10's C++ take on WPF 4) walks the file once and builds each element as it meets it. For each
element it looks up a type by name, for each attribute a property by name, and then turns the attribute's text into
the property's kind of value. All of this is offline only unless marked.

**Types**

- **Only the bare name counts.** Everything up to the `:` or the last `.` is dropped, so `local:FZTextBlock`,
  `ForzaUI:FZTextBlock` and `FZTextBlock` are the same type. The `xmlns` lines aren't used to find types.
- Names are case-sensitive. The lookup compares a 32-bit hash of the name (MurmurHash2, seed `0x23962910`) and not
  the name itself. None of the game's own names collide.
- **An element the game doesn't know becomes an empty `GenericControl`** and the page carries on past it (proven in
  game). `<Page>` is swapped for `UIPage` the same way.
- `Boolean`, `Int32` and `Double` are aliases of `bool`, `int` and `float`. There are no doubles: `sys:Double` is read
  as a float.
- Keep type names under 88 characters. A longer one overruns a buffer on the stack.
- The exe registers about 1,700 types. Most of WPF's panels, shapes, animations and easing functions are there,
  including `UniformGrid`, `WrapPanel`, `DockPanel`, `Viewbox`, `MultiDataTrigger` and `BackEase`.

**Properties**

- `AVUI::Type::FindProperty` (`game+0x157FF60`, [platform-owned](08-hooks-ui-camera-input.md#avuitypefindproperty--game0x157ff60-platform-owned))
  walks the type's own list, then its base type's, and so on up.
- **An attribute the game doesn't know is ignored** (proven in game). The stock pause menu has some. So a misspelled
  attribute does nothing, and nothing tells you.
- A property written as an element (`<local:FZTextBlock.Foo>`) isn't forgiven: see 20.2.

**No messages.** Every "unable to find type" or "unable to find resource" in the reader is built and thrown away in
the release exe. Where a value couldn't be made, the reader carries on with a null. Whether your page survives depends
on what that null meets next, and that is what the next section is about.

## 20.2 Mistakes: ignored, or the game stops

Each row was tried on a test page of its own unless marked otherwise.

| Mistake | What happens | Status |
|---|---|---|
| Unknown attribute, `NotAProperty="5"` | ignored | proven in game |
| Unknown element, `<local:NotARealControl>` | an empty control; the page carries on | proven in game |
| Unknown markup extension on a text, `Text="{Bogus}"` | the text is empty | proven in game |
| `Width="-5"` | the value is refused and the property keeps its default | proven in game |
| `Opacity="abc"` (any float that isn't a number) | a random value: whatever was in memory | proven in game |
| `Margin="0 60 0 0"` (spaces, no commas) | 0 on every side | proven in game |
| `Margin="60, 0 0, 0"` (one comma missing) | read as two numbers: 60 left and right, 0 top and bottom | proven in game |
| The same `x:Name` twice | the first one keeps the name; bindings and storyboards reach that one | proven in game |
| The same `x:Key` twice in one dictionary | **may stop the game**, or the element draws without it. It changes from run to run | proven in game |
| `Visibility="visible"`, `FlowDirection="rtl"`, `TextWrapping="wrap"` (an enum name not exactly right) | **stops the game** | proven in game |
| `IsHitTestVisible="yes"` (a bool that isn't true or false) | **stops the game** | proven in game |
| `Margin="5,5,5"` (1 or 3 numbers with commas) | **stops the game** | proven in game (3) |
| `Background="Reddish"` (an unknown color name on a brush) | **stops the game** | proven in game |
| `<local:FZTextBlock.NotAProperty>5</...>` (unknown property element with something in it) | **stops the game** | proven in game |
| `RenderTransform="1,0,0,1,0,0"` (text for a type that has no text form) | **stops the game** | proven in game |
| A resource with no key and no type to take one from | **stops the game** | proven in game |
| `{TemplateBinding X}` outside a template | **stops the game** | proven in game |
| `{StaticResource Missing}` on a `Margin`, or in a `Setter` for one | **stops the game** | proven in game |
| `{StaticResource Missing}` on a `Style` or a template | expect it to stop the game: mods' pages with missing keys have | unconfirmed for each kind |

All of these happen as the page opens, not when you reach the faulty element.

**The rule behind the table.** Text or a key that can't be turned into a value becomes a null, and the null is still
set on the property.

- On a property that holds **an enum, a bool, a number or a struct** (`Thickness`, `CornerRadius`, `Color`), expect the
  game to read through the null and stop, either at once or at the first layout. Every one tried did.
- On a property that holds **text or an object**, the null is just "nothing", and the part is missing. A missing
  `Style` or template is the exception to expect.
- A value that was read but that the property doesn't accept (a negative width) is dropped quietly.

**62 properties check their value as it is set**, and a null stops the game right there. The ones you'll meet
(offline only, except those proven above):

| On | Properties |
|---|---|
| any element | `Visibility`, `Width`, `Height`, `MinWidth`, `MinHeight`, `Margin`, `HorizontalAlignment`, `VerticalAlignment`, `FlowDirection`, `RenderTransformOrigin`, `DockPanel.Dock` |
| drawing | `FZMaterial.Color`, `FZTextBlock.Color`, `SolidColorBrush.Color`, `Border.CornerRadius`, a gradient's points, radii and modes |
| transforms | the numbers of `TranslateTransform`, `ScaleTransform`, `RotateTransform`, `SkewTransform`, `TranslateTransform3D`, and `AxisAngleRotation3D`'s `Axis` and `Angle` |
| effects | `DropShadowEffect` (`Color`, `BlurRadius`, `Direction`, `Opacity`, `ShadowDepth`), `BlurEffect` (`Radius`, `KernelType`) |
| controls | `ButtonBase.ClickMode`, `Selector.SelectedIndex`, `Expander.ExpandDirection` |

A `Setter` runs the same check on its value while the style is being read, not when the style is applied (proven in
game with `Margin`). So expect a bad value to stop the game even in a style nothing uses.

## 20.3 How text becomes a value

Each type has a converter with its own idea of what's readable. Offline only unless 20.2 has it proven.

| Type | What it reads | If it can't |
|---|---|---|
| bool | `true` or `false`, any case, no spaces around it | null |
| int | as C's `%d`: leading spaces fine, anything after the number ignored (`12px` is 12, `1.5` is 1), no hex | 0 |
| float | as C's `%f`: the same, and `1e3` works | a random value |
| length (`Width`, `Height` and their `Min` and `Max`) | a number, with an optional `in`, `cm` or `pt`; `Auto` and `Infinity` in any case. `"Auto "` with a space isn't Auto | 0 |
| Thickness (`Margin`, `Padding`, `BorderThickness`) | one number for all four sides, or **commas**: `left,top,right,bottom`, or `across,down`. A comma must follow its number at once: `0,-30 ,0,0` reads as two numbers | null when it counts 1 or 3 numbers after seeing a comma |
| CornerRadius | one number for every corner, or four with commas | the missing ones are random |
| Point | `x,y`; the comma is needed | the missing one is random |
| Rect | four numbers with commas | the missing ones are random |
| GridLength (rows and columns) | `Auto`, `*`, `2*`, a number, a number with `px`, `in`, `cm` or `pt`. A space after `*` or `Auto` makes it 0 pixels | 0 pixels |
| Color | `#RGB`, `#ARGB`, `#RRGGBB`, `#AARRGGBB`, `sc#...`, `ContextColor ...`, or a known color's exact name | a bad hex digit counts as 0; an unknown name is null |
| Brush | the same text as Color | an unknown name stops the game; hex never does |
| enums (102 of them) | the exact name: same case, no spaces, no numbers, no lists such as `A, B` | null |
| TimeSpan | `h:m:s`, with hours 0 to 23, minutes and seconds 0 to 59. `0:0:.3` is 0.3 s and `0` is zero. **A bare number is days**, so `"0.5"` isn't half a second | zero (unconfirmed) |
| Duration | a TimeSpan, `Automatic` or `Forever` (exact case) | as TimeSpan |
| KeyTime | a TimeSpan only: not `Uniform`, `Paced` or `50%` | as TimeSpan |
| RepeatBehavior | `Forever`, a count such as `3x` (exact case), or a TimeSpan | may stop the game (unconfirmed) |
| FontWeight | a name in any case (`Thin`, `Light`, `Normal`, `Medium`, `SemiBold`, `Bold`, `Black` and so on), no numbers | `Normal` |
| Geometry (path data) | WPF's path language, with an optional `F0` or `F1` in front. The commands themselves weren't read | not known |
| String, Object | the text as it is | |
| Transform, Matrix, Quaternion, Size3D, Style, DataTemplate and other objects | nothing: text has no converter here. Use an element or a `{StaticResource}` | stops the game |

Things to remember from the table:

- **Write commas in every Margin.** Space-separated numbers are valid WPF and read as something else here.
- **Write hex for brushes and colors.** It can't fail.
- **Copy enum names, don't type them:** `Collapsed`, `Hidden`, `Visible`; `Left`, `Right`, `Center`, `Stretch`; `Top`,
  `Bottom`; `NoWrap`, `Wrap`, `WrapWithOverflow`.
- Times: `0:0:0.5` is half a second.

## 20.4 Resources and keys

**A `{StaticResource Key}` is looked up once, as the page is read,** in this order (offline only, the first two also
proven in game):

1. the `Resources` of the elements still open around it, innermost first;
2. the page's own `Resources`;
3. the elements above it in the tree;
4. the template's owner, when it's in a template;
5. the application's resources (`AnthemApp.xaml` and everything it merges).

What follows from it:

- **A key has to come before its use** in the same dictionary. One defined further down isn't there yet.
- **A key in another element's `Resources` is out of scope.** With a panel's own resources, only what's inside that
  panel sees them. A neighbor that asks for the key gets a null (proven in game: a `Margin` that did so stopped the
  game). A check that only asks "is this key somewhere in the file?" misses this.
- **A missing key is a null,** with the results in 20.2. Not every one is fatal, but don't rely on that.
- **`{DynamicResource Key}` doesn't put a null in the property.** It leaves a reference that is looked up when the
  value is read, so a missing key doesn't stop the page as it loads (offline only; a stock shared dictionary has one
  on a color that is loaded at every start). What the property then shows is most likely its default (unconfirmed).
- **Every resource needs a key.** `Style` and `ControlTemplate` can use their `TargetType` and `DataTemplate` its
  `DataType` instead. Anything else without an `x:Key` stops the game.
- **Never use a key twice in one dictionary.** The first object is thrown away while something still points at it, so
  the page may crash, or draw with neither of the two (both seen in game with the same pair of brushes). This is easy
  to cause when you insert resources into a copy of a stock page: give your own keys a prefix.
- The same key in an *inner* dictionary is fine, and is how you restyle part of a page (see
  [8.6](08-hooks-ui-camera-input.md#the-tiled-menus-shared-files-movement-and-what-a-page-must-keep)).

The platform checks a mod's own pages before it shows them and refuses one with an unknown key or picture, whether or
not the game would have survived it. It doesn't look at scope.

## 20.5 Markup extensions and bindings

Text that starts with `{` and ends with `}` is a markup extension. Offline only unless marked.

| Extension | Notes |
|---|---|
| `{StaticResource}`, `{DynamicResource}` | 20.4 |
| `{TemplateBinding}` | inside a template only |
| `{Binding}` | below |
| `{RelativeSource}` | `Self`, `TemplatedParent`, or `FindAncestor` with `AncestorType` and `AncestorLevel` |
| `{x:Type}`, `{x:Null}`, `{x:Static}` | as in WPF |
| `{Loc}` | the game's own: a text from the string tables |

- **Not there:** `MultiBinding`, `PriorityBinding`, `x:Reference`, `x:Array`, `ComponentResourceKey`. They give a null.
- **WPF's `{}` escape isn't handled** (unconfirmed), so text can't start with a brace.
- An argument the extension doesn't know is skipped.

**A Binding has** `Path`, `ElementName`, `RelativeSource`, `Source`, `Mode`, `Converter`, `ConverterParameter` and
`FallbackValue`. `Mode` is `TwoWay`, `OneWay`, `OneTime`, `OneWayToSource` or `Default`.

- **There is no `StringFormat`, `TargetNullValue` or `UpdateSourceTrigger`.** The exe registers no such properties, so
  they are skipped. Put the formatting in the value, or use two text blocks.
- **A path that leads nowhere does no harm.** The target keeps its default. That's why a part that depends on your mod
  should be collapsed by default and shown by a trigger.
- `local:BindingProxy` is an attached holder with `A`, `B` and `C`. Stock templates use it to pass two values to a
  control that takes only one.

## 20.6 Layout, and where it differs from WPF

The layout code is a close port of WPF 4's: the same two passes in the same order, with floats. `Margin`, alignment,
`Min` and `Max`, `Collapsed` and `Hidden`, `StackPanel`, `DockPanel`, `WrapPanel`, `Canvas`, `Border`, `UniformGrid`,
`Grid` with `Auto`, pixels, stars and spans, and scrolling all behave as you know them. Most of this section is
offline only; the rows marked were seen in game on a test page.

| What | WPF | FH2 | Status |
|---|---|---|---|
| Content bigger than its place | cut off at the edge | **not cut.** It draws over its neighbors. Set `ClipToBounds="True"` where you want the cut | proven in game |
| `Viewbox` | scales something inside itself | sets **its own `RenderTransform`**, so one you write there is lost, and a `RenderTransformOrigin` other than `0,0` moves the content | proven in game (the origin) |
| A star column beside one with a `MinWidth` | the total fits | WPF 4.0's older method: the plain star column is measured too wide, so text wraps late and can run past the end | proven in game |
| `SharedSizeGroup` | shares a size between grids | does nothing | offline only |
| `UseLayoutRounding` | rounds halves to the even number | rounds halves away from zero, to whole page units and not screen pixels | offline only |
| `Auto` columns over star rows together with star columns over `Auto` rows | repeats until it settles | one pass: an `Auto` column can be slightly off | offline only |

Without a `MinWidth` on any star column the shares come out as in WPF, so use pixels or `Auto` where you need a minimum.

**The game's own panels** (offline only):

| Panel | How it lays out |
|---|---|
| `local:ZPanel` | a `Canvas` for layout: children sit at `Canvas.Left` and `Top`, and its own size is 0. `ZOffset` and `Transform` move a child in depth ([8.4](08-hooks-ui-camera-input.md#3d-cards-and-world-anchored-ui)) |
| `local:AutoSizeCanvas` | as large as its furthest child. **A child with no `Canvas.Left` adds nothing to the width, and one with no `Canvas.Top` nothing to the height:** write both on every child, 0 included. `Right` and `Bottom` never count |
| `local:ControllerButtonPanel` | a row of `local:ControllerButtonControl`; any other child is left out. Its left margin counts twice: with `Margin="30,0,0,0"` the first button is at 60. `Layout="RightToLeft"` starts at the margin with no padding and still runs left to right |
| `local:AutoScrollPanel` | gives its child the offered width and unlimited height, and always fills its own place |

An `FZMaterial` with a picture has the picture's size, scaled by `Stretch` (default `Fill`). With no picture and no
size, and an alignment other than `Stretch`, it is 0 wide and nothing shows.

## 20.7 Text blocks and fonts

`local:FZTextBlock` is the game's text element. Offline only unless marked.

| Property | Default | Notes |
|---|---|---|
| `Color` | white, but see below | takes a color, not a brush |
| `Stretch` | `Uniform` | text too long for its place is scaled down |
| `StretchDirection` | `DownOnly` | and never scaled up |
| `TextWrapping` | `NoWrap` | `Wrap`, `WrapWithOverflow` |
| `TextTrimming` | `None` | `CharacterEllipsis`, `WordEllipsis` |
| `TextAlignment` | `Left` | |
| `LineStackingStrategy` | `MaxHeight` | `BlockLineHeight` |
| `LineHeight`, `LineAdjust` | | attached, so a parent can carry them |

- **Text with no color of its own is magenta** (proven in game). The game's own style for every `FZTextBlock` sets a
  debug color, `#FFFF00FF`. Give each text a `Style` that sets one, or a `Color`. Magenta text on a page also means
  "this style didn't load".
- **Long text shrinks; it doesn't get an ellipsis.** The line is set at its natural length and scaled down to fit. For
  an ellipsis, set `TextTrimming` and `Stretch="None"`.
- **Wrapped text that is too tall shrinks as a block.** It wraps once at the full width and is then scaled on both
  axes, keeping its line breaks, so space is left at the sides. Give a description enough height, or `Stretch="None"`.
- With no room at all (a column of width 0) the scale is 0 and the text is gone. Stock result tables hide columns
  that way.

**Letters a font lacks.** The game looks for the letter in the font and then in the fonts chained to it, and if none
has it, draws the "missing" sign. In the Anthem fonts that is a hollow box a little over half the font size wide. The
stand-ins go by language: `fontsettings.xml` in `media\ui\Fonts.zip` names them. The letters the Anthem fonts have are
listed in [8.6](08-hooks-ui-camera-input.md#xaml-that-works).

## 20.8 FZMaterial and its presets

`local:FZMaterial` is the one element that draws shapes, pictures and panels. `Color` fills it, `ImageSource` puts a
picture in it (with both, the picture is multiplied by the color), `Data` gives it a shape, and `Preset` picks the
shader. Each preset is an element of its own, usually a shared resource:

```xml
<local:FZMaterial Width="420" Height="90" Color="#99000000">
    <local:FZMaterial.Preset>
        <local:FZMaterialPresetGlassRoundtangle CornerRadius="8" BlurAmount="Medium" GlassColor="#FFD8D8D8"/>
    </local:FZMaterial.Preset>
</local:FZMaterial>
```

Everything here is read from the shaders in the exe (offline only) unless marked. "r" is the distance from the middle
of the element, where 1 is the middle of an edge.

| Preset (`local:FZMaterialPreset...`) | Draws | Settings and defaults |
|---|---|---|
| (the plain `FZMaterialPreset`, or none) | the color, the picture, or the picture times the color | |
| `Additive` | the same, as light added to what's behind it (the adding is unconfirmed: its blending wasn't read) | |
| `Roundtangle` | rounded corners and a soft edge | `CornerRadius` (one number or four), `Softness` 0 |
| `Glass` | what's behind the page, blurred, tinted and mixed with the color | `GlassColor` white, `BlurAmount` `Low` |
| `GlassRoundtangle` | glass with the rounded shape | both of the above |
| `RadialBar` | a ring that fills (the skill ring) | `Ratio` 0, `AngleAmount` 0, `BarWidth` 0.225, `BackgroundColor` white, `ShadowIntensity` 0.2, `TipGlowFade` 0.2. `TargetRatio` does nothing |
| `XPBar` | the level ring after a race, in a fixed shape | `XPRatio` 0.3, `XPTargetRatio` 0, `XPGlowFade` 0.2, `ShadowIntensity` 0.2 |
| `AnalogGauge` | the round rev counter | `FillAmount`, `RedLineAmount`, `LargeDash`, `SmallDash` |
| `DigitalGauge` | the straight rev bar, 49 segments | the same four |
| `SelfShadow` | darkens what the page has already drawn under it, towards navy | `CornerRadius`, `Softness` 0 |
| `ScreenShadow` | a shadow made from the picture under the UI; on an ordinary page it should draw nothing (unconfirmed) | `BlurAmount` `Low`, `Intensity` 0.5 |
| `Tint` | the picture with a purple to yellow tint, 20% strong (the featured tile) | none: the colors are fixed |

Every preset also has `AlphaMode` (`Normal`, `Disabled`, `Clear`). Nothing here draws a gradient or an outline.

**Rounded corners and `Softness`**

- Both are in page units, 1920 x 1080 to a full page.
- `Softness` fades the edge *inwards* from the element's box, on a smooth curve. It also makes the corners rounder: the
  outer edge has a radius of `CornerRadius + Softness`.
- With `Softness` 0 the edge still gets about 1.4 pixels of smoothing.
- A very large `Softness` (250 or 360) on a page-sized element is how stock pages make their vignettes.

**Glass**

- The result is `mix(blurred picture x GlassColor, Color, alpha of Color)`. So **`Color`'s alpha is how much of the
  background the panel hides**: `#99000000` (60% black) lets 40% through. In a recording of the game it measured about
  53%, because the brightness setting and the display step come after the game's picture.
- `GlassColor`'s alpha is how much the panel replaces what's behind it. Leave it at 1 (`#FF......`).
- The blur is of the finished frame under the UI, so other UI elements behind a glass panel aren't in it.
- The levels are quarter, sixteenth and sixty-fourth size copies of the frame, blurred alike:

| `BlurAmount` | Copy at 1080p | Spread of the blur, in screen pixels |
|---|---|---|
| `Low` | 480 x 270 | about 6 |
| `Medium` | 120 x 67 | about 24 |
| `High` | 30 x 16 | about 95, and blocky |

- Each level is made once a frame, the first time a panel needs it. `High` needs `Medium`, and `Medium` needs `Low`.

**`RadialBar`**

- The ring starts at r 0.56 and is `BarWidth` thick, outwards. `BarWidth` 0.24 ends at 0.80.
- `AngleAmount` is the part of the circle cut away, with the gap centered **at the top**. 0 is a full ring, and the
  skill ring's 0.25 leaves 270 degrees.
- It fills clockwise from the gap's right-hand end: right, bottom, left. Under 0.005, `Ratio` shows nothing.
- The filled part is `Color`, the rest `BackgroundColor`.
- `TipGlowFade` draws the `ImageSource` picture at the fill's end (stock: `HUD/SkillBarTipGlow.png`).

**`XPBar`:** the arc is 285 degrees with the gap at the bottom, r 0.56 to 0.785. It fills clockwise from the lower
left. Up to `XPTargetRatio` the empty part is solid white, beyond it white at 40%.

**The gauges** take their colors from the shader, not from `Color`: white up to `FillAmount`, faint white beyond it,
and orange `#FE5723` past `RedLineAmount`. The round one is 241 degrees with the gap at the bottom (from -120.6 to
+120.6 degrees), r 0.74 to 0.865. `LargeDash` and `SmallDash` are the steps of the notches as a part of the whole
dial. The straight one rounds its fill and red line to whole segments.

## 20.9 Moving over tiles with the pad

On a tiled menu, `TileMenuNavigationManager` moves the focus by the grid numbers on the tiles, not by where they are
drawn. ([8.6](08-hooks-ui-camera-input.md#the-tiled-menus-shared-files-movement-and-what-a-page-must-keep) says what
else such a page must keep.) Offline only.

```xml
<Button local:TileMenuNavigationManager.GridX="2" local:TileMenuNavigationManager.GridY="0"
        local:TileMenuNavigationManager.GridWidth="2" local:TileMenuNavigationManager.GridHeight="1"
        local:TileMenuNavigationManager.TileState="Enabled" />
```

- **`TileState`** is a text: `Enabled`, `Locked` or `Disabled`. A **`Disabled`** tile is left out of the grid, so the
  focus can never land on it. A **`Locked`** one can be focused. Any other text counts as `Disabled`. Most likely a
  missing one does too (unconfirmed), so always write it.
- The grid's size comes from the page's C++ class. A tile outside it is skipped without a word.
- The focus starts at cell (0, 0) of the first group, unless the page's code moves it.

**Which tile a direction picks:**

1. The stick's direction is put in one of eight: up, down, left, right and the diagonals, 45 degrees each.
2. The candidates are the tiles that touch the focused one, corners included. Every cell of each of them on the side
   you push towards is a target, at that cell's middle.
3. A line is drawn from the middle of the focused tile (moved a twelfth of the way towards the tile you came from)
   in that direction, as long as half the tile's longer side plus one cell.
4. The cell nearest that line wins. On a tie it's the first one found, column by column.

What that means for a design:

- **Only touching tiles can be reached,** so leave no empty cells between tiles.
- From a tall or wide tile the move starts at its middle, so the neighbor beside its middle is the one you get.
  There's no remembered row, only that small pull towards where you came from.
- At the edge of the grid nothing happens, and there's no wrapping. On menus that allow it, the move goes on to the
  next or previous group, in the same row.

## 20.10 What the pages and the HUD are bound to

Every page's DataContext is an object of the game's. Its C++ class registers the names, and a binding in your copy of
the page may use **any** of them, also ones the stock page doesn't show. The names and types below come from the exe's
own list of about 3,300 properties (offline only). What fills each one in is marked where it isn't certain.

**A name no type registers** does no harm: the target keeps its default. Some stock pages have such names, so finding
one in a stock page doesn't prove it works. `NotificationBadgePanama` on the pause menu is one (the Porsche tab never
shows a badge). So are 18 paths in `HUDResourceDictionary.xaml`, and most of those on the `Scenes\WPF\F9xx` HUD pages.

### Lists from the database

The rows of the game's car, offer and career lists are database records. When a record has no property of the name you
bind, **the game looks for a column of that name in the list's query.** So a page can show any column the query
returns, under its SQL name, even if the stock page doesn't use it.

- The garage lists' queries select all of `Garage.*`, plus `ManufacturerIcon` (the maker's large logo),
  `ManufacturerMakeName`, `CountryIconPath` and flags such as `IsGifted`, `IsCurrent` and `IsRented`.
- Other columns found in such queries: `BigThumbnail`, `SmallThumbnail`, `Displacement`, `PowertrainID`, `CarBucket`,
  `CarValue`, `IsOwned`, `IsDLC`, `BarnFindState`, `IsPhotoCaptured`, `IsOffRoad`, `UseDarkBg`. Which list has which
  differs: the SQL is plain text in the exe, so look at the query before you rely on a column.
- A registered property wins over a column of the same name.

### The HUD

Each control on `A_Hud.xaml` is **named after the type of its data**: `<local:HUDRadioControl
x:Name="HUDStatusRadio">` shows a `HUDStatusRadio` object. Most likely that name is how it finds its data (unconfirmed),
so keep the `x:Name` and bind the same property names. The game fills the object each frame, compares, and announces
only what changed. To *write* to one of these from a mod, see
[The status route](08-hooks-ui-camera-input.md#the-status-route-a-toast-with-no-hook--game0xaaed00). Lists of
things are `ObservableCollection`s: give them to an `ItemsSource`.

| Data type | Properties (`String` unless noted) |
|---|---|
| `HUDStatus` (the base of all) | `Active`, `Complete` (bool) |
| `HUDStatusSpeedometer` | see below |
| `HUDStatusRadio` | `StationName`, `ArtistName`, `TrackName`, `ErrorTitle`, `ErrorMessage`; `HasChangedStation`, `ShouldDisplayError` (bool) |
| `HUDStatusSkill` | `Score`, `MultiplierString`, `FinalScore`; `MaxMultiplier`, `ScaleX`, `ScaleY`, `NoiseOffsetX`, `NoiseOffsetY`, `NoiseOffsetAngle` (float); `IsPB`, `HideScores` (bool); `Skills`, a list of `Skill`, `SkillScore`, `SkillTypeString`, `IsCombo`, `IsFastAndClean` |
| `HUDStatusSkillToken` | `CurrentPoints`, `SliderPoints`, `Cost`, `BarGlowOpacity` (float); `IsNewPerkAvailable`, `ReadyToStartNewBar`, `ReadyToStartCounting` (bool); `SkillXPAwards` (list) |
| `HUDStatusRaceProgress` | `CurrentLap`, `NumLaps`, `Progress`, `Units`; `IsCircuit` (bool); `Items` (list) |
| `HUDStatusMiniLeaderboard` | `PlayerPosition`, `ParticipantCount`, `MemberDisplayCountText`, `RaceModeTemplateName`; `MemberDisplayCount` (int); `ShowOnlyPlayerPosition`, `ShowMemberDisplayCountPartyIcon` (bool); `TeamScores`; `Items`, a list of `Place`, `Score` (already a time or points), `Gamertag`, `TeamID` (int) and bools such as `IsLocalPlayer`, `IsLeader`, `IsTalking`, `InEvent`, `ShowSplit` |
| `HUDStatusSpeedCamera` | `TitleText`, `SpeedScoreText`, `OldPersonalBestText`, `ComparisonScoreText`, `VsComparisonScoreText`, `VsComparisonUserProfile`, `VsComparisonIsFaster` (bool) |
| `HUDStatusXPAward` | `XPReasonString`; `XPEarned` (int) |
| `HUDStatusMinorNotification` | `Maintext`, `Subtext`, `IconName`, `TemplateName`; `IsPermanent` (bool) |
| `HUDStatusMajorNotification` | `Maintext`, `Subtext`; `XP`, `Countdown` (int); `IsPermanent`, `IsActivatable`, `IsCountdown` (bool) |
| `HUDStatusAnna` | `DestinationDistance`; `NorthAngle` (float); `AnnaDisplayMode` (int); `IsAvailable` (bool); `OptionsList` (list) |

**`HUDStatusSpeedometer`**, with each value's place in the object:

| Property | Type | Offset | What it is |
|---|---|---|---|
| `GaugeFillAmount` | float | `+0x140` | engine speed as a part of the dial (of the rev limit, unconfirmed) |
| `GaugeRedlineAmount` | float | `+0x144` | where the red starts, on the same scale (unconfirmed) |
| `GaugeLargeDashAmount`, `GaugeSmallDashAmount` | float | `+0x148`, `+0x14C` | the notches' steps |
| `NeedleAngle` | float | `+0x12C` | the needle, in degrees (unconfirmed) |
| `IsShiftLightOn` | bool | `+0x124` | on once the fill is past the red line |
| `CurrentGear` | int | `+0x128` | |
| `SpeedDigitOne`, `SpeedDigitTen`, `SpeedDigitHundred` | int | `+0x130`, `+0x134`, `+0x138` | the speed's digits, already in mph or km/h |
| `SpeedLessOrEqualOne`, `SpeedLessTen`, `SpeedLessHundred` | bool | `+0x13C`, `+0x13D`, `+0x13E` | for hiding leading zeros |
| `IsUsingMPH` | bool | `+0x13F` | |
| `IsABSOn`, `IsTCROn`, `IsSTMOn` | bool | `+0x121`, `+0x122`, `+0x123` | the assist working right now (unconfirmed) |
| `IsAnalog` | bool | `+0x120` | round or straight dial (by its name; unconfirmed) |
| `RPMGaugeNumbers` | list | `+0x150` | the numbers round the dial, each with `XPos`, `YPos` (float) and `IsVisible` |

There is no single speed value: a page that wants a speed as one number has to put the digits side by side, or take it
from a mod.

**`AR_OpponentLabel`** (the name tag over a car, class `OpponentLabel`): `UserProfile.FormattedGamertag` and
`UserProfile.FormattedClubTag` (String); `OpponentPlace`, `CurrPodiumPosition`, `Level`, `Team` (int);
`OpacityScalar`, `OpacityOverride` (float); `BadgeImage`, `OpponentDrivatarIcon` (String); and bools `ShowBadgeImage`,
`IsDrivatar`, `IsGhost`, `IsSameClub`, `IsFreeRoamGame`, `IsTeamGame`, `IsInfectedGame`, `IsKingGame`, `IsIt`,
`IsPhotoNeeded`, `IsHighValueTarget`. The game updates it each frame, and hides a label by setting `OpacityScalar` to 0
rather than removing it. If you replace the page, keep that binding.

### The pause menu (`A_PauseMenu`, class `PauseMenuTiled`)

| Property | Type | Notes |
|---|---|---|
| `NotificationBadge...` (`Social`, `Clubs`, `Rivals`, `Progress`, `Marketplace`, `TheIsland`, `SkillTree`, `Tombola`, `BucketList` and more) | String | a count, or empty when there's nothing or the tile is locked. Set as the menu opens |
| `NotificationBadgeHome`, `...Autoshow`, `...Media`, `...BuyCar` | String | registered, but nothing sets them (unconfirmed): always empty |
| `ClubTag`, `ClubName`, `ClubTier`, `ClubTierPosition`, `ClubLevel` | String | from the club service, so most likely empty offline (unconfirmed) |
| `IslandTabNewVisibility`, `PanamaTabNewVisibility` | Visibility | the "new" marks on the two expansion tabs |
| `GamePartyMemberCount` | int | |

The tiles' own words and pictures aren't bindings. They are `local:TileMenuDataItem` resources in the page (`Heading`,
`Description`, `Icon`, `UseAlternateColors`). The platform owns this file, so a mod reaches it through the platform
([4.7](04-game-data.md#who-owns-which-ui-files)).

### Options pages

Every row is a pair: `X`, an int for the row's `SelectedIndex`, and `XOptions`, the list for its `ItemsSource`. On/Off
rows share `OnOffOptions`.

| Page | Rows |
|---|---|
| `A_HUDOptions` (`HudOptions`) | `CameraAngle`, `Map`, `Timers`, `Speedometer`, `Units` with lists of their own; `WrongWay`, `NamesOverCars`, `Ghosts`, `RaceFeats`, `MinorNotifications`, `EnableDrivatarLiveries` |
| `A_AssistOptions` (`AssistOptions`) | `MetaDiff`, `AIDiff`, `Braking`, `Steering`, `TractionControl`, `StabilityControl`, `Shifting`, `SuggestedLine`, `DamageFuelWear`, `Rewind`; `TotalBonus` (float) |
| `A_AudioOptions` (`AudioOptions`) | `RadioVolume`, `SFXVolume`, `VOVolume`, `CarVolume`, `TireVolume` (float sliders); `AudioPreset`, `GPSVoice`, `RadioDJ`, `XboxMusic` |
| `A_ControllerOptions` (`ControllerOptions`) | `Layout` with its list; `RumbleSetting`, `InvertGearUpDown`, `InvertHandbrakeClutch`, `InvertCameraLookBack` |

### Tuning (`A_TuningOptions`, class `TuneMenu`)

`Tuning.<Part>` is a slider object for each setting: `Tuning.TirePressureFront`, `Tuning.CamberRear`,
`Tuning.Gears[0]` and so on, with `Tuning.TirePressureUnits` and the like as texts. `Benchmark.<Name>Label` and
`Benchmark.<Name>Stat` are ready texts.

| Slider property | Type | What it is |
|---|---|---|
| `Minimum`, `Maximum`, `Middle` | float | the part's range in the player's units, and halfway |
| `Value` | float | where it stands. The car stores 0 to 1: `Minimum + (Maximum - Minimum) x stored` |
| `History` | float | the value when the page opened |
| `LargeChange`, `SmallChange` | float | the step; both the same on every stock row |
| `Text` | String | the value, formatted for its unit. Some rows show 100 minus the value |
| `IsReadOnly` | bool | this car's part can't be adjusted |

**Don't show the range of a read-only row.** It gets a stand-in of -10 to 10 (springs and ride height -100 to 100) and
a step of 0. Alignment and gears keep their real range.

### Telemetry (`A_Telemetry`, class `Telemetry`)

Bind through `TelemData` (a `TelemetryViewModel`). It's updated only for values that changed.

| What | Names |
|---|---|
| texts, ready to show | `Speed`, `SpeedUnit`, `Gear`, `Place`, `EngineTorque`, `EnginePower`, `Boost`, `ClutchState`, `GForce` |
| numbers (float) | `RPM`, `SteeringAngle`, `BrakeMeter`, `HandBrakeMeter`, `AccelMeter`, `ClutchMeter` |
| damage (float) | `EngineDmg`, `ClutchDmg`, `TransmissionDmg`, `DriveTrainDmg`, `SteeringDmg`, `AeroFrontDmg`, `AeroRearDmg`, `BodyLeftDmg`, `BodyRightDmg`; most have a `Color...` int beside them |
| tires: `TireFrontLeft`, `TireFrontRight`, `TireRearLeft`, `TireRearRight` | `Friction`, `Camber`, `Pressure`, `Temperature`, `TemperatureLeft`, `TemperatureMid`, `TemperatureRight`, `WearText` (String); `HeatLeft`, `HeatMid`, `HeatRight` (double) |
| suspension: `SuspensionFrontLeft` and so on | `Position`, `Damage` (float), `PositionString`, `Travel` (String) |
| brakes: `BrakeFrontLeft` and so on | `Damage` (float), `ColorDamage` (int) |

`EngineTorque` and `EnginePower` never go below 0.

## 20.11 Checklist: a page that won't crash

Before you start the game:

1. **Every `{StaticResource}` key exists, and in scope:** in `AnthemApp.xaml`'s dictionaries, in the page's own
   resources *above* its first use, or in an element around it.
2. **No key twice in one dictionary,** and an `x:Key` on everything but styles and templates with a type.
3. **Enum names copied exactly.** `Collapsed`, not `collapsed`.
4. **Bools are `True` or `False`.**
5. **Margins, paddings and corners have commas,** with one, two or four numbers (corners: one or four), and no space
   before a comma.
6. **Colors and brushes in hex.**
7. **Floats are really numbers.** A bad one doesn't crash, it just looks different every time.
8. **Property elements spelled right.** `<X.Foo>` is not forgiven, `Foo="..."` is.
9. **`{TemplateBinding}` only inside a template.**
10. **Transforms, styles and templates as elements or resources,** never as text.
11. **Pictures exist,** and non-ASCII letters are written as `&#xf3;`: see
    [8.6](08-hooks-ui-camera-input.md#xaml-that-works).
12. **Every text has a style or a color,** or it's magenta.
13. **`ClipToBounds="True"`** where something must be cut off.
14. On a copy of a stock page: **every `PART_...` and `x:Name` still there**, and `x:Class =` with a space if Extra
    Options rewrites that class.

In the game:

- Open the page itself. The reader works when the page opens, not when the game starts, so a healthy start proves
  nothing about a page you haven't opened. Shared dictionaries are read at start-up.
- Take parts out by halves if it stops. Nothing is logged, and a crash address inside the reader says only which kind
  of mistake it was:

| The game stopped at | Look for |
|---|---|
| `game+0x162DE84` | a null `Margin`: 1 or 3 numbers, or a missing or out-of-scope key |
| `game+0x1577F80` | a bad `Visibility` name |
| `game+0x1650F60` | a bad `FlowDirection` name |
| `game+0x1536046` | a bad `IsHitTestVisible` |
| `game+0xB554EE` | a bad `TextWrapping` |
| `game+0x1599C35` | an unknown color name on a brush |
| `game+0x156C21C` | text for a type that has none (a Transform, say) |
| `game+0x1579593` | an unknown property element |
| `game+0x16A63BC` | a resource with no key |
| `game+0x1477110` | a `{TemplateBinding}` outside a template |
| address 0, with no call stack | the same `x:Key` twice |

All of these were seen in game.

## 20.12 Master address table

All are for reading and for crash addresses. **None is a hook site to recommend,** and `FindProperty` belongs to the
platform.

| RVA | Full address | What | Status |
|---|---|---|---|
| `game+0x1525D00` | `0x141525D00` | `AVUI::Type::Type(type, name, base, isValueType, isEnum)`: registers a type | offline only |
| `game+0x36A1C00` | `0x1436A1C00` | the type table, 256 buckets | offline only |
| `game+0x15405E0` | `0x1415405E0` | find a type by name | offline only |
| `game+0x156F370` | `0x14156F370` | reads an element; falls back to `GenericControl` and `UIPage` | proven in game (the fallback) |
| `game+0x157FF60` | `0x14157FF60` | `AVUI::Type::FindProperty` | proven in game; platform |
| `game+0x15EAF30` | `0x1415EAF30` | register a dependency property | offline only |
| `game+0x15EB050` | `0x1415EB050` | register an attached property | offline only |
| `game+0x15D77E0` | `0x1415D77E0` | `AddOwner` | offline only |
| `game+0x156C080` | `0x14156C080` | turns an attribute's text into a value | proven in game (crash) |
| `game+0x1558A40` | `0x141558A40` | resolves a markup extension or a resource | proven in game (crash) |
| `game+0x15791F0` | `0x1415791F0` | `XamlObjectWriter`'s WriteValue | proven in game (crash) |
| `game+0x15F8A70` | `0x1415F8A70` | `SetValue` | offline only |
| `game+0x15E5970` | `0x1415E5970` | checks a value before it is set | proven in game (crash) |
| `game+0x15E0F10` | `0x1415E0F10` | `GetValue` | proven in game (crash) |
| `game+0x145F8F0` | `0x14145F8F0` | name scope, RegisterName: the first name wins | offline only |
| `game+0x1545000` | `0x141545000` | the key of a resource with no `x:Key` | offline only |
| `game+0x1668310` | `0x141668310` | add to a resource dictionary | proven in game (crash) |
| `game+0x16A63A0` | `0x1416A63A0` | find in a resource dictionary | proven in game (crash) |
| `game+0x149AFA0` | `0x14149AFA0` | resolves a binding path: registered names, then the object itself | offline only |
| `game+0x141EA30` | `0x14141EA30` | a database record's answer: a column of its query | offline only |
| `game+0xB553C0` | `0x140B553C0` | `FZTextBlock` measure | proven in game (crash) |
| `game+0xB01150` | `0x140B01150` | `FZTextBlock` arrange: trimming and shrinking | offline only |
| `game+0x172FD40` | `0x14172FD40` | finds a letter in a font and its stand-ins | offline only |
| `game+0x162F770`, `game+0x161CBA0` | `0x14162F770`, `0x14161CBA0` | an element's measure and arrange | offline only |
| `game+0x162FF60`, `game+0x161D620` | `0x14162FF60`, `0x14161D620` | `Grid` measure and arrange | offline only |
| `game+0x1530620` | `0x141530620` | `Viewbox` arrange | offline only |
| `game+0x36CC390` | `0x1436CC390` | the layout clip's switch: 0, and nothing found that sets it | offline only |
| `game+0xC5A5C0` | `0x140C5A5C0` | draws an `FZMaterial`, one branch per preset | offline only |
| `game+0xC55E80` | `0x140C55E80` | copies the frame for glass | offline only |
| `game+0xC55AF0` | `0x140C55AF0` | makes a blur level | offline only |
| `game+0x2E80CA0` | `0x142E80CA0` | the pixel shader table (16-byte entries); the UI's are 143 to 155 | offline only |
| `game+0x1414950` | `0x141414950` | builds a tile menu's grid | offline only |
| `game+0x1409450` | `0x141409450` | picks the tile for a direction | offline only |
| `game+0x140F500` | `0x14140F500` | reads `TileState` | offline only |
| `game+0x783DB0` | `0x140783DB0` | `HUDSpeedometerComponent::Update` | offline only |
| `game+0xAD6070` | `0x140AD6070` | `HUDStatusSpeedometer::UpdateGauges` | offline only |
| `game+0xE9A620` | `0x140E9A620` | sets a tuning slider's numbers | offline only |
| `game+0xDE3AC0` | `0x140DE3AC0` | fills the pause menu's badges | offline only |

**Type layout:** name `+0x28`, hash `+0x30`, property list `+0x40`, text converter `+0x60`, base type `+0x80`. The rest
of AVUI's layouts are in [8.10](08-hooks-ui-camera-input.md#810-structures-and-offsets-for-this-system).

## 20.13 Open questions

- What `{DynamicResource}` shows when its key is missing.
- The path language's commands, and the text forms of `KeySpline`, `FontFamily`, `PropertyPath` and `Uri`.
- What a TimeSpan that can't be read becomes, and so whether a bad `RepeatBehavior` stops the game.
- How a HUD control is given its data: by its `x:Name` fits every one of them, but the code wasn't found.
- What `FocusManager.FocusedElement` does on a tiled menu beside the start at cell (0, 0).
- How an ordinary list brings the focused row into view.
- What `SnapsToDevicePixels` changes.
