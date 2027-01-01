# 21. Car physics, parts and PI

This chapter follows a car's numbers from the database to the road: how the game builds a car's physics from its
rows, fitted parts and tune, what the columns mean and in which units, which parts it accepts, how it works out PI,
class and the ratings, how the engine, the tires and the physics step work, and how a mod can read or change all of it
while the car drives. It's for anyone who edits car data, makes a car pack, shows a gauge or builds a tuning tool.

Addresses are for `forza_durango_release_final.exe` of 24 Nov 2015 (TimeDateStamp `0x565501ED`, SizeOfImage
`0x3A18000`), image base `0x140000000`, written as `game+0xRVA`. Read [14.3](14-cars.md#143-the-database) first for the
tables a car needs; this chapter doesn't repeat them.

Marks: **proven in game**, **offline only** (read from the exe or the files, or run in the game's own code outside the
game) and **unconfirmed**. **Unless a line says otherwise, everything here is offline only.** Much of it is the
stronger kind: the game's functions were run outside the game and matched to the last bit.

## Contents

- [21.1 What do you want to do?](#211-what-do-you-want-to-do)
- [21.2 From the database to a driving car](#212-from-the-database-to-a-driving-car)
- [21.3 The tune block: sliders from 0 to 1](#213-the-tune-block-sliders-from-0-to-1)
- [21.4 What the physics columns mean](#214-what-the-physics-columns-mean)
- [21.5 Which parts the loader accepts](#215-which-parts-the-loader-accepts)
- [21.6 PI, class and the ratings](#216-pi-class-and-the-ratings)
- [21.7 FH2-Oracle: PI without starting the game](#217-fh2-oracle-pi-without-starting-the-game)
- [21.8 Engine torque, boost and throttle](#218-engine-torque-boost-and-throttle)
- [21.9 Tires: heat, pressure, wear, grip and force](#219-tires-heat-pressure-wear-grip-and-force)
- [21.10 The physics step](#2110-the-physics-step)
- [21.11 Reading a car's live numbers](#2111-reading-a-cars-live-numbers)
- [21.12 Changing a car while it drives](#2112-changing-a-car-while-it-drives)
- [21.13 What a car load waits for](#2113-what-a-car-load-waits-for)
- [21.14 PhysicsSettings.ini](#2114-physicssettingsini)
- [21.15 What goes wrong](#2115-what-goes-wrong)
- [21.16 Master address table](#2116-master-address-table)
- [21.17 Open questions](#2117-open-questions)

## 21.1 What do you want to do?

| You want to | Start at |
|---|---|
| Change a car's power, weight, grip or gearing in the database | 21.4, and 21.3 for the ranges that cut your number |
| Make a converted car handle like the original | 21.4: units, and the columns that are per kilogram |
| Add an upgrade part or an engine swap | 21.5 |
| Know the PI and class of a changed car | 21.6, and 21.7 to work them out without the game |
| Show a speedometer, boost gauge or tire display | 21.11 |
| Change handling while the car drives | 21.12 |
| Find out why a car never finishes loading | 21.13 and 21.15 |
| Change a physics rule for every car | 21.14 |

## 21.2 From the database to a driving car

Three steps, each its own object:

1. **The rows.** The car's `Data_Car` row, its 43 part slots (stock, or what the player fitted) and its tune.
2. **The setup, `CCarDynamicsInit`**: one plain block of 0x38F0 bytes, nearly all numbers, still in the database's
   units. `InitCarDynInitFromDB` (`game+0x1056210`) fills it with about 45 small readers. Every car keeps its own at
   `ForzaCar+0x1200`.
3. **The live physics, `CCarDynamics`**: built from the setup by its `Init` (`game+0x12D11E0`), or rebuilt on a car
   already in the world by `RuntimeReInit` (`game+0x12DA510`). Here units are converted, sliders applied and curves
   built.

So a changed row reaches a car only when its setup is built again, and a changed setup only when the live physics are
([21.12](#2112-changing-a-car-while-it-drives)).

**Two pointers to the same object.** `ForzaCar+0x4C08` points at an interface inside `CCarDynamics`, 0x3A0 bytes from
its start. [Chapter 11](11-structures.md#115-car-physics-ccardynamics) counts from that pointer and calls it `dyn`.
This chapter counts from the object's start and calls it `phys`:

```
phys = *(ForzaCar + 0x4C08) - 0x3A0        phys offset = dyn offset + 0x3A0
W(n) = phys + 0x1550 + 0x4B0 * n           wheel n: 0 and 1 the fronts, 2 and 3 the rears
```

**Live mass is in units of 100 kg** (proven in game: a 1,156.661 kg car reads 11.5666 at `phys+0xF0`). Torques and
inertias are multiplied by 0.01 on the way in to match, so a live force or torque is a hundredth of the real one.

The parts of the setup a mod is likely to touch, as offsets from `ForzaCar+0x1200`:

| Offset | What | Unit |
|---|---|---|
| `+0x000` | drive type: 0 FWD, 1 RWD, 2 AWD | |
| `+0x158`, `+0x15C` | `GameDragScale`, `GameTorqueScale` | scale |
| `+0x160` | mass | kg |
| `+0x164`, `+0x168` | center of mass height, less the ride height; front weight share, 0.01 to 0.99 | m; fraction |
| `+0x190`, `+0x194` | body downforce, front and rear | 21.4 |
| `+0x324`, `+0x3B4` | front and rear suspension, 0x90 bytes each | |
| `+0x4A0`, `+0x4A4`, `+0x4AC` | clutch in, clutch out and shift times (which column fills which is unconfirmed) | s |
| `+0x4B0`, `+0x4B4`, `+0x4B8` | final drive; gear count with reverse; ratios from reverse up | |
| `+0x524` to `+0x530` | chassis part's grip: front sideways, front lengthways, rear sideways, rear lengthways | scale |
| `+0xE30`, `+0x2318` | front and rear tires, 0x14E8 bytes each | |
| `+0x3800` | the tune block, 44 sliders (21.3) | 0 to 1 |
| `+0x38D0`, `+0x38D4` | product of the fitted parts' `DragScale`, and of their `WindInstabilityScale` | scale |
| `+0x38D8` | sum of the fitted parts' `MassDiff` | kg |

**The fitted parts** are at `ForzaCar+0x120`, a block of 0xB4 bytes: one unused number, the wheel id at `+0x124`
(-1 = the car's `StockWheelID`), then the 43 part row ids from `+0x128` in the order of
[14.3](14-cars.md#the-43-upgrade-tables). The tune the player set is at `ForzaCar+0x1D4`, in the same order as the tune
block.

## 21.3 The tune block: sliders from 0 to 1

Every tunable number is kept as a **slider position from 0 to 1**, not as a value. `CCarDynamicsInit::SetTuningData`
(`game+0x12E3680`) fills 44 of them:

- with a tune, the player's position (-1 means "not set");
- otherwise `(default - min) / (max - min)` from the database's default, **cut to 0..1** (0.5 when min equals max).

The live value is then `min + slider x (max - min)`. **A default outside its range is silently cut**: a
`FinalDriveRatio` of 7.0 in the database drove as 6.1 (proven in game).

Some ranges are the car's own, from `Min...` and `Max...` in the same row: springs, dampers, anti-roll bars, ride
height, and the wings' two ends. The others are the same for every car and come from the `CarTuning` keys in
`PhysicsSettings.ini`:

| Slider | Default from | Stock range |
|---|---|---|
| Final drive | `FinalDriveRatio` | 2.2 to 6.1 |
| Gears 1 to 8 | `GearRatio1` to `GearRatio8` | 0.48 to 6.0 |
| Differential lock, acceleration | `Front/RearLimitedSlipTorqueAccel` | 0 to 2000 N m |
| Differential lock, deceleration | `Front/RearLimitedSlipTorqueDecel` | 0 to 1000 N m |
| Center balance | `RearToqueSplit` (the game's spelling) | 0.01 to 0.99 |
| Camber, toe | `StaticCamber`, `StaticToe` | -5 to 5 degrees |
| Caster | `Caster` | 1 to 7 degrees |
| Tire pressure | always 30 psi | 15 to 55 psi |
| Handbrake | `BiasHandbrake` | 0 to 5.5 |
| Traction control slip | `AssistsTCSSlipDefTakeoff`, `...Moving` | 0.1 to 30 |

Reverse (`GearRatio0`) isn't tunable and isn't cut. Six stock gearboxes have a gear outside the range: one first gear of
6.4, which drives as 6.0, and five top gears of 0.34 to 0.478, which drive as 0.48.

Where each slider sits, from the start of the block (`ForzaCar+0x4A00`). A save's garage table keeps the same numbers
as its `Tuning_*` columns:

| Offset | Slider |
|---|---|
| `+0x00`, `+0x04` | front, rear downforce |
| `+0x08` | final drive |
| `+0x0C`, `+0x10` | brake pressure, brake balance |
| `+0x18` | center balance |
| `+0x30` to `+0x58` | front: tire pressure, camber, toe, caster, spring, anti-roll bar, ride height, bump damping, rebound damping, differential acceleration, differential deceleration |
| `+0x5C` to `+0x84` | the same for the rear; caster's place (`+0x68`) is unused |
| `+0x90` to `+0xAC` | gears 1 to 8 |

## 21.4 What the physics columns mean

The ranges are the stock database's. `part tables` means every `List_Upgrade*` table that has the column. How sure: the
storage and formulas were read in the code, and the ones marked *game* were also seen live in the running game. Columns
not listed are in [4.5.1](04-game-data.md#451-cars-and-makes), or nobody has worked out what they do.

### Weight and parts

| Column | Table | Unit | Stock | What it does |
|---|---|---|---|---|
| `Mass` | `List_UpgradeCarBodyWeight` | kg | 484.5 to 7,484 | the car's mass with this weight part. *Game* |
| `InitialMass` | same | kg | 489.5 to 7,484 | **not** the live mass (*game*). Only a reference: when `Mass` is below it, body lift shrinks by `Mass / InitialMass` |
| `CMHeight` | same | m | 0.264 to 1.038 | height of the center of mass |
| `CMBackFront` | same | fraction | 0.36 to 0.65 | share of the weight on the front axle |
| `BlockDimX`, `Y`, `Z` | same | m | 1.5 to 3.1, 0.65 to 1.9, 3.1 to 12.9 | the box (width, height, length) the moments of inertia are worked out from |
| `MassDiff` | part tables | kg | -136 to 220 | each fitted part adds this |
| `WeightDistDiff` | part tables | fraction | -0.07 to 0.043 | added to the front weight share |
| `DragScale` | part tables | scale | 0.99 to 1.1 | all fitted parts' values are multiplied together, then into the drag |
| `WindInstabilityScale` | part tables | scale | 0.9 to 1.01 | the same for wind instability |
| `Mass` | `List_Wheels` | kg | 25 to 52 | another wheel than stock adds the difference **once**, not per wheel, and changes the axles' own mass |

### Engine and boost

How these combine into a torque curve is in [21.8](#218-engine-torque-boost-and-throttle).

| Column | Table | Unit | Stock | What it does |
|---|---|---|---|---|
| `TorqueScale` | `List_TorqueCurve` | N m | 46 to 1,511 | multiplies the curve's points, which run from 0 to 1: the peak torque before parts and boost |
| `ZeroThrottleTorqueScale` | `List_TorqueCurve` | N m | 25 to 700 | multiplies the curve's **last** point, which is the torque with the throttle shut (engine braking) |
| `NumTorqueValues` | `List_TorqueCurve` | count | 24 to 181 | how many of `v0`, `v1`... count |
| `RedlineRPM` | `List_UpgradeEngineCamshaft` | rpm | 2,200 to 10,500 | where the red zone starts. The limiter cuts in later, see 21.8 |
| `TorqueCurveMaxRPM` | same | rpm | 2,300 to 12,000 | the engine speed of the curve's last point; with the redline it sets the rev limit |
| `TorqueScale` | engine part tables | scale | | each fitted part adds `TorqueScale - 1` to the engine's gain |
| `MaxScale`, `MinScale` | `List_UpgradeEngineTurbo*` | scale | 1.15 to 5, 0.67 to 0.96 | torque gain on full boost and off boost |
| `PowerMaxScale`, `PowerMinScale` | same | **hp** | 25 to 550, 10 | the engine **power** at which boost is full, and where it starts |
| `MomentInertia` | same | s x 100 | 21 to 137 | not an inertia here: the turbo's lag in hundredths of a second |
| `RobScale` | turbo and supercharger tables | scale | 0.81 to 1.57 | what driving the charger costs: `RobScale - 1` joins the gains |
| `ZeroRPMScale`, `RedlineRPMScale` | `List_UpgradeEngineCSC`, `DSC` | scale | 0.86 to 0.89, 1.10 to 1.75 (CSC) | supercharger gain at 0 rpm and at the redline. Neither is an engine speed |
| `TorqueDropOffRPM0`, `1` | turbo and supercharger tables | rpm | 9,000, 15,000 | between these the charger's gain fades |
| `TorqueDropOffScale0`, `1` | same | scale | 1.0, 0.75 | from this share of it to this share |
| `MaxScaleScale` | `List_UpgradeEngineIntercooler` | scale | 1.0 to 1.09 | `MaxScaleScale - 1` is added to the charger's full gain |
| `MomentInertia` | `Data_Engine`, flywheel, transmission, driveline | kg m2 | | rotating inertia of that part (the unit is unconfirmed) |
| `GameTorqueScale` | `Data_Car` | scale | 0.7 to 1.3 | multiplies drive torque in the drivetrain, after the engine. It isn't in the peak figures the game shows |

### Gearbox, clutch and differentials

| Column | Table | Unit | Stock | What it does |
|---|---|---|---|---|
| `FinalDriveRatio` | `List_UpgradeDrivetrainTransmission` | ratio | 2.2 to 6.0 | slider default, cut to 2.2..6.1. *Game* |
| `NumGears` | same | count | 2 to 9 | **counts reverse**: 6 is five forward gears. *Game* |
| `GearRatio0` | same | ratio | -9 to -1.82 | reverse, negative |
| `GearRatio1` to `8` | same | ratio | | slider defaults, cut to 0.48..6.0; -1 marks a gear the car hasn't got |
| `GearShiftTime` | same | s | 0 to 0.3 | how long the change itself takes, between clutch in and clutch out |
| `ClutchMaxTorque` | `List_UpgradeDrivetrainClutch` | N m | 555 to 5,000 | the most the clutch carries before it slips. *Game* |
| `ClutchInTime`, `ClutchOutTime` | same | s | 0 to 0.15, 0 to 0.3 | |
| `...LimitedSlipTorqueAccel`, `Decel` | `List_UpgradeDrivetrainDifferential` | N m | 0 to 2,000, 0 to 1,500 | the most torque the differential moves from the faster wheel to the slower one, on and off power |
| `...LimitedSlipRelVelClamp` | same | rpm | 50 | the wheel speed difference that takes it to the full figure. Smaller bites sooner |
| `...LimitedSlipAccelDefInputTorque` | same | N m | 50 | the drive torque at which the "Accel" figure applies in full; below it the lock blends from "Decel" |
| `RearToqueSplit` | same | fraction | 0.5 to 0.8 | AWD: share of the drive torque sent to the rear |

The `...` stands for `Front`, `Rear` or `Center`. The center ones aren't tunable. The tuning menu's percentages are the
slider: 100 % acceleration lock is 2,000 N m, 100 % deceleration 1,000 N m. What the code does with them each step:

```
input = engine torque x gear ratio x final drive
lock  = Decel                                              input <= 0
      = Decel + (Accel - Decel) x input / AccelDefInputTorque      in between
      = Accel                                              input >= AccelDefInputTorque
moved = lock x clamp((left speed - right speed) / RelVelClamp, -1, 1)
left wheel torque -= moved;  right wheel torque += moved
```

### Suspension

**Spring, damper and anti-roll columns are per kilogram of car.** The game multiplies them by the live mass (*game*),
so `DefSpringRate` 60 on a 1,400 kg car is 84,000 N/m at each wheel (N/m is the best reading of the unit: it gives the
stock cars ride frequencies of 1.1 to 3.7 Hz, from `sqrt(4 x rate) / (2 x pi)`). When you convert a car, divide each
wheel rate by the **whole** car's mass. A heavier car gets stiffer springs by itself, and a weight reduction softens
them.

| Column | Table | Unit | Stock | What it does |
|---|---|---|---|---|
| `Def/Min/MaxSpringRate` | `List_SpringDamperPhysics` | N/m per kg | 12.6 to 160 | spring rate at one wheel. *Game* |
| `Def/Min/MaxDampenBumpRate` | same | N s/m per kg | 1.0 to 13 | damping in compression |
| `Def/Min/MaxDampenReboundRate` | same | N s/m per kg | 1.0 to 14.9 | damping in extension |
| `DampenBumpClamp`, `DampenReboundClamp` | same | N per kg | 10, 10 to 14.9 | the most force the damper gives (unconfirmed) |
| `BumpstopStiffness`, `BumpstopDamping` | same | as above | 10 to 50, 1 to 2 | extra spring and damping past `MaxCompressHeight` (unconfirmed) |
| `Def/Min/MaxRideHeight` | same | m | 0.04 to 0.77 | |
| `MaxCompressHeight` | same | m | 0.02 to 0.6 | where the bump stop starts (unconfirmed) |
| `MaxStretchDeltaFromRideHeight` | same | m | 0.07 to 0.23 | how far the wheel drops below ride height (unconfirmed) |
| `StaticCamber`, `StaticToe`, `Caster` | same | degrees | -5 to 0, -1 to 0, 5 | |
| `SuspensionPhysicsTypeID` | same | id | 2 to 19 | the linkage, below |
| `Def/Min/MaxSwaybarStiffness` | `List_AntiSwayPhysics` | N/m per kg | 0 to 40 | anti-roll bar: force = difference in wheel travel x this x mass. *Game* |
| `SwaybarDamping` | same | N s/m per kg | 2 | a damper across the axle: resists how fast the car rolls. *Game* |
| `Front/RearLat/LongFrictionScale` | `List_UpgradeCarBodyChassisStiffness` | scale | 0.955 to 1.085 | the chassis part's grip, per axle and direction |

`SuspensionPhysicsTypeID` picks a row of `List_SuspensionPhysicsType`:

- **1**: a simple independent wheel, no file. No stock car uses it.
- **2**: a live axle, no file.
- **3 to 19**: a real linkage, read from `media\physics\suspension\<name>.xml`. In order: Strut, FiveLink,
  ModernWishbone, VintageWishbone, SwingAxle, TrailingArm, TrailingBeam, TrailingLateral, OffroadWishboneFront,
  OffroadWishboneRear, OffroadTrailingBeam, WishboneFrontMidEngine, WishboneRearMidEngine, WishboneRallyFront,
  WishboneRallyRear, RallyTrailingBeam, OffroadWishboneTruck.

With a linkage, the row's own `ChassisPivot*`, `TirePivotX` and `CamberChangeRatio*` are probably ignored
(unconfirmed). `List_SuspensionType` is only the upgrade screen's text.

### Aero

| Column | Table | Stock | What it does |
|---|---|---|---|
| `BodyAeroLongitudinalDrag` | `Data_Car` | 94 to 1,698 | body drag, times the parts' `DragScale` and `GameDragScale`. Force grows with speed squared |
| `BodyAeroForwardDownforceFront`, `Rear` | `Data_Car` | -500 to 310, -500 to 575 | body downforce per axle; negative is lift. The same scale as the drag |
| `GameDragScale` | `Data_Car` | 0.7 to 1.25 | the car's own drag multiplier |
| `Drag0`, `Downforce0` | `List_AeroPhysics` | 0 to 20, 0 to 100 | a wing at slider 0 |
| `Drag1`, `Downforce1` | `List_AeroPhysics` | 0 to 45, 0 to 150 | the wing at slider 1. A fixed wing has both ends equal |
| `DefaultTuneSlider` | `List_AeroPhysics` | 0 to 0.5 | where its slider starts |
| `TireAeroHackShouldApply` | `Data_Car` | 1 | turns on the downforce limiter |
| `TireAeroHackMinSpringLoad`, `Max` | `Data_Car` | 0 to 1, 0 to 1.55 | the limiter's range, in multiples of the car's weight |

The **downforce limiter** has nothing to do with tires. Once the four springs together carry more than
`MinSpringLoad` times the car's weight, downforce fades in a straight line, to nothing at `MaxSpringLoad` times. It
keeps a fast car off its bump stops. Lift is never scaled. 350 stock cars use 1.0 and 1.55. Four have far lower numbers
(the Caterham R500, the Nissan GT-R and both Huracáns) and so **have no downforce at all**, whatever wing they wear:
if a car's wing does nothing, look here first.

### Tires and brakes

| Column | Table | Unit | Stock | What it does |
|---|---|---|---|---|
| `FrontTireWidthMM`, `FrontTireAspect`, `FrontWheelDiameterIN` and rear | `Data_Car` | mm, %, inches | | the stock size. **Only these set the rolling radius** |
| `FrontTireWidth` and rear | `List_UpgradeCarBodyTireWidth*` | mm | 125 to 450 | the fitted width: changes grip and sidewall, not the radius |
| `FrontWheelDiameter` and rear | `List_UpgradeRimSize*` | inches | 10 to 24 | the fitted rim: changes the sidewall, not the radius |
| `TorqueFreeLatFrictionScale` | `List_TireCompound` | scale | 1.6 to 1.8 | the compound's cornering grip. The front tires' value counts for all four wheels. *Game* |
| `TorqueFreeLongFrictionScaleBrake` | same | scale | 1.4 to 1.9 | grip under braking |
| `...ScaleAccel0`, `1` with `...AccelSpeed0`, `1` | same | scale, m/s | 1.15 to 1.4, 5 and 15 | traction grip at low and at high speed, blended by speed squared |
| `TireFricWidth0`, `1`, `TireFricScale0`, `1` | same | mm, scale | 150 and 400 to 650, 0.86 to 1.2 | grip by width: a straight line between the two, flat outside |
| `WetFrictionModFrictionScale`, `SlipScale` | same | scale | 0.955 to 1, 1 to 1.2 | on a wet road: grip, and the slip at which it peaks |
| `Lat/LongAccel/LongBrake` + `Front/Rear` + `ScalarMax` | `Data_Car` | scale | 0.22 to 3.74 | stretches the grip curves' heavy load (`MaxLoadCurve`) for this car; 0 or less = neither this nor the clamp is used |
| ... `ScalarClamp` | `Data_Car` | scale | 1.17 to 18.7 | the same for the load past which grip stops growing |
| `BrakeTorqueSlider`, `BrakeBiasSlider` | `List_UpgradeBrakes` | 0 to 1 | 0.435 to 0.52, 0.5 to 0.55 | default brake pressure and balance |
| `GameFrictionScaleBraking` | same | scale | 1.0 to 1.205 | braking strength of the fitted brakes (unconfirmed) |

**Fitted tires never change the car's size.** The game keeps the stock overall diameter and works the sidewall out
again to fill it:

```
D          = 2 x (width x aspect / 100 + rim x 25.4 / 2)            mm, from Data_Car
new aspect = (D - new rim x 25.4) / 2 / new width x 100
```

So wider tires and bigger rims give a lower profile on the same rolling radius, and the speed in each gear follows
`Data_Car` alone.

## 21.5 Which parts the loader accepts

### Every part must belong to what it's fitted to

The loader compares each part row's owner column with the car, or with the fitted engine, drivetrain, body or motor.
On a mismatch it logs, for example, `CreateEnginePartUpgradeRecord: EngineId doesn't match part's`, returns no record,
and most readers then use that null record without a look. In a test that put another owner's part in each of the 43
slots in turn, **26 of them crashed the loader**. The rest were slots it checks, or parts it never read. Treat every
wrong-owner part as a crash. The owner columns are in [14.3](14-cars.md#the-43-upgrade-tables).

**An engine swap must bring its own parts.** Fit another engine but leave the old engine's camshaft, exhaust and so on
in their slots, and the loader crashes (`game+0x105CADF` in one run). Switch all 18 engine sub-slots to the new
engine's rows; its stock ones are the safe choice. Drivetrain and body swaps follow the same rule.

A row id that doesn't exist at all is different: it counts as an empty slot.

### Slots that can't be empty

Measured on one turbocharged car by emptying each slot in turn (-1, or an id with no row). What another car does is
unconfirmed, and an electric car's motor slots weren't tried.

| Empty slot | Result |
|---|---|
| Engine, Drivetrain, CarBody, Camshaft | the loader crashes |
| TireCompound, RimSizeFront, Valves, Displacement, PistonsCompression, FuelSystem, Ignition, Exhaust, Intake, Clutch | the car has no grip or no drive |
| SpringDamper, RimSizeRear, Flywheel, Transmission, Driveline, Weight | PI comes out as 0 |
| Brakes, TireWidthFront, TireWidthRear, ChassisStiffness, the car's own turbo | loads, with a different PI |
| Anti-roll bars, RearWing, Manifold, RestrictorPlate, OilCooling, Intercooler, Differential, the aero body parts | loads, same PI |

On an electric car an empty `MotorParts` slot leaves the car with no motor.

### One charger only

Before it reads any part, the loader keeps the **first** fitted of TurboSingle, TurboTwin, TurboQuad, CSC, DSC and
Manifold, in that order, and empties the others. Twin turbo plus supercharger gives you the twin turbo.

### Numbers for new rows

Give a new `List_Upgrade*` row the id **owner x 1000 + 0 to 999**, the owner being the car, or the engine, drivetrain or
body it belongs to. Stock rows use the low end (up to 14), so start at 100.

This matters most for engine swaps: the same 2012 GT-R swap in a 1995 Corrado (car 309) left a black screen for good
when its row was numbered 42,483,806, and drove as 309,634 (proven in game, one run each; why isn't known). A camshaft
and a torque curve numbered over 20 million did no harm in the same file. The shop also finds an engine's turbos and
superchargers by `id / 1000`. Rows already in a player's garage must keep their ids
([4.5](04-game-data.md#id-ranges-and-why-ids-are-forever)).

## 21.6 PI, class and the ratings

### What PI is

PI is a simulated lap time: 15 segments from `media\physics\PI.xml`, driven three times with different wing settings,
the fastest counting. The formula, the class limits and the number on screen are in
[14.3](14-cars.md#class-and-shown-pi). What a mod needs beyond that:

- **A car with no upgrades shows its stored PI**, `Data_Car.PerformanceIndex`. The game works PI out only once a part is
  fitted (proven in game). If you change a stock car's data, write the new `PerformanceIndex` and `ClassID` too, or the
  shop keeps showing the old ones.
- **PI ignores the tune.** The simulation gets every slider at the car's default.
- **PI assumes ABS is on.** With it off the same car comes out 0.001 to 0.003 higher.
- **The lap is arithmetic, not driving.** It asks the car for its cornering grip, braking and acceleration at set
  speeds. Mass, weight distribution, aero, tires, gears, shift time, drive type and the torque curve count. The
  tires' heat, pressure and wear curves, damage and steering don't.
- **Gears are added for the lap.** When the top gear runs out below 71 m/s (159 mph), the simulation gives the car one
  or two more. A short gearbox costs less PI than you'd think.
- **A wheel swap alone** moves PI by up to 0.007 either way, through its mass.

`PI.xml` holds the lap's limits (`MinPITimeSeconds` 138, `MaxPITimeSeconds` 243, `TrackWidthMeters` 16), friction and lap
time scales for FWD, RWD and AWD, and the segments (`StraightLengthMeters`, `CornerRadiusMeters`,
`CornerAngleDegrees`). Changing it changes every car's PI, but not the numbers stored in `Data_Car`.

### The five ratings

`game+0x1044DA0` makes a car's whole stat card. Each rating runs from 3 to 10 and is cut at both ends:

| Rating | What is measured | Scale | 3 at | 10 at |
|---|---|---|---|---|
| Speed | top speed, m/s | straight line | 39.12 | 121.59 |
| Acceleration | mean acceleration at 13 speeds from 40 to 80 mph, m/s² | logarithm | 0.806 | 13.05 |
| Launch | the same from 20 to 40 mph | logarithm | 2.12 | 12.65 |
| Braking | mean braking at 8 speeds from 50 to 120 mph, m/s² | logarithm | 10.43 | 24.7 |
| Handling | mean cornering at 8 speeds from 50 to 120 mph, m/s² | logarithm | 8.5 | 25.0 |

```
straight line: 3 + 7 x (x - lo) / (hi - lo)        logarithm: 3 + 7 x (ln x - ln lo) / (ln hi - ln lo)
```

### The Sim figures

`SimTimeTo60MPH`, `SimTopSpeed`, `SimBrakeDistance100MPH`, `SimLatGees60MPH` and the other `Sim*` columns come from the
same routine with its "run tests" flag set: `CAutomatedCarStats` really drives the car through a set of tests. Fitting
upgrades runs it again for the new build. Two things to know when you compare your own timing with them:

- the tests use **0.05 s clutch and shift times** in place of the car's own (`ACSGlobalClutchInTime`,
  `ACSGlobalClutchOutTime` and `ACSGlobalShiftTime` in `PhysicsSettings.ini`), so a real full-throttle run is slower: the
  2005 Impreza STi's quarter mile is 13.38 s in the database, and 14.7 s in a plain full-throttle run, about half of the
  gap being the shifts;
- the units are seconds, meters, m/s and g, with engine speeds in rad/s, torque in hundreds of N m and power in hundreds
  of watts.

## 21.7 FH2-Oracle: PI without starting the game

[FH2-Oracle](https://github.com/Trinculo54/FH2-Oracle) loads your own copy of the game's exe into its own process and
runs the game's car loader and PI code on any database, with no game running and no GPU. Every stock car comes out
within 0.0001 of its stored PI, with the same class and shown number, and three upgraded builds of a changed car matched
the upgrade shop exactly (proven in game).

```
oracle.exe <game exe> <database> inputs\track.txt inputs\settings.txt 247 365
oracle.exe <game exe> <database> inputs\track.txt inputs\settings.txt @my.jobs
```

It prints `label id PI laptime` for each car; `piclass.py` turns PI into the class and the shown number. A job file has
one build per line: `<label> <car id> [P <43 part ids>] [T <44 tune values>] [W <wheel id>]`, the parts in the order of
[14.3](14-cars.md#the-43-upgrade-tables) and -1 for an empty slot. `ORACLE_STATS=1` also runs the game's performance test
and prints the `Sim*` figures and the five ratings. Its README has the rest.

What it's good for:

- **The right PI for a changed stock car.** Run it on your edited database and store the answer:

  ```sql
  UPDATE Data_Car SET PerformanceIndex = 0.329861, ClassID = 0 WHERE Id = 247;   -- the 2000GT's stock figures
  ```

- **Testing a car pack.** A part with the wrong owner, or a missing `List_TorqueCurve` row, crashes it in the same
  loader code the game runs. A lap that never ends means a car with no grip or no drive.
- **Checking a port** of the game's physics against the real thing.

Run about 100 cars at a time: it never frees memory. If your install changes `PI.xml` or `PhysicsSettings.ini`, make its
input files from your install with `make_inputs.py`.

## 21.8 Engine torque, boost and throttle

### The full-throttle curve

The camshaft row's `TorqueCurveFullThrottleID` names the `List_TorqueCurve` row. With `N` points, point `i` sits at
`i x TorqueCurveMaxRPM / (N - 1)` rpm. Every gain **adds**; they aren't multiplied together:

```
M      = 1 + sum of (TorqueScale - 1) over the fitted engine parts + (RobScale - 1) of a fitted charger
base   = v[i] x TorqueScale x M                       (a point at or under 0 isn't multiplied by M)
turbo  = (MinScale - 1 + M) / M                       engine power at or under PowerMinScale
       = (MaxScale - 1 + M + MaxScaleScale - 1) / M   engine power at or over PowerMaxScale
         a straight line between, by the power of the point before
torque = base x (1 + (turbo - 1) + (supercharger - 1))
```

A supercharger works like the turbo line, but by engine speed: `ZeroRPMScale` at 0 rpm to `RedlineRPMScale` at
`RedlineRPM`. Past `TorqueDropOffRPM0` the part of a charger's gain over 1 fades towards `TorqueDropOffScale1` of itself
at `TorqueDropOffRPM1`.

This gives the stored `SimPeakTorque` and `SimPeakPower` of all 353 stock cars with an engine. The peaks only count
points up to the redline.

**The last point isn't full throttle.** It's stored times `ZeroThrottleTorqueScale` and is the torque with the throttle
shut, which is why stock curves seem to dive far below zero at the end. When you write a curve of your own, keep the
last point for engine braking.

**Electric motors:** one point every 100 rpm from 0, so the number of points (`Data_Motor.NumRPMEntriesArray`) sets where
the curve ends: `(points - 1) x 100` rpm.

### The rev limit

```
rev limit = RedlineRPM + 0.5 x (TorqueCurveMaxRPM - RedlineRPM)
```

Not the redline itself. A car with a 7,000 rpm redline and a curve to 9,000 sat on its limiter at 7,995 rpm (proven in
game on one car). To move the limit, move either column. Electric motors use the same rule with their curve's end:
17,000 rpm for the Tesla. Over the limit the fuel is cut for about 0.04 s at a time.

### Boost while driving

**A turbo's boost follows engine power, not engine speed:**

1. The engine's power is smoothed over the lag time (`MomentInertia / 100` seconds, or 0.1 s when that is 0).
2. Smoothed power between `PowerMinScale` and `PowerMaxScale` sets a target pressure. 14.7 is one atmosphere, so the
   scale looks like psi absolute.
3. The pressure closes on the target at 15 times the gap per second.
4. The pressure sets the torque gain, from the off-boost one to the full one. Below 0.2 m/s a turbo adds nothing.

Shutting the throttle drops the target to a quarter of an atmosphere (3.675) and plays the blow-off sound. Two things
hold a blow-off back: the rev limiter's cut, and the 0.08 s misfires of a worn engine.

A supercharger's target follows engine speed and throttle, with the same 15-per-second follow.

### What the throttle does

The torque at the wheels is the curve at the current engine speed, times the gains, times the throttle (0 to 1), then
times `GameTorqueScale` in the drivetrain (that last one is read from the code, not run). Engine braking comes from a
separate curve read and isn't scaled by the gains.

There is a third gain in the code, a timed overboost inside an rpm window. **Nothing can turn it on:** the loader clears
its settings on every build, and no column, part or tune reaches them.

## 21.9 Tires: heat, pressure, wear, grip and force

One function, `CCarDynamics::UpdateFrictionModifiersTire` (`game+0x12EEC00`), works out each tire's heat, pressure and
wear each physics step and turns them into two grip factors. A second (`game+0x12B3610`) turns load, slip and those
factors into force. Temperatures are in **degrees Fahrenheit**, pressures in **psi**, speeds in m/s.

### Heat, pressure and wear

- Each tire has three tread temperatures (inner, middle, outer) and a heat store in its core. All start at 120 °F.
  `average = (inner + middle + outer) / 3 + core`.
- **Cold pressure** is `15 + 40 x slider`, 30 psi by default. Hot pressure follows the ideal gas law: 30 psi cold is 34.1
  at 200 °F and 37.3 at 260 °F. It closes a tenth of the gap each second.
- **Wear** runs from 0 to 1 and only counts in the modes that have it.

| `List_TireCompound` column | Stock | What it does |
|---|---|---|
| `RollResistanceHeatTransfer` | 0.025 to 0.03 | °F a second from rolling, for each m/s |
| `FrictionHeatTransfer` | 1.2 to 1.3 | °F a second from slipping, at full slip |
| `HeatSlipMagToSlipPercentIn0..2`, `Out0..2` | 0, 0.75, 1.1 to 0, 0.1, 1 | how much slip gives how much of that heat |
| `RelTireSpeedToDoubleHeatTransfer`, `LoadToDoubleHeatTransfer` | 255 mph, 1,000 kg | the slip speed and the load that double the heating |
| `SlidingFrictionHeatTransfer` | 35 to 40 | °F a second a hard slide puts into the core |
| `SlidingSlipIn0`, `In1` | 1.8, 4.0 | the slip where that starts, and where it's full |
| `SlidingOffsetAddToTemp`, `...Clamp` | 0.01, 1.0 | share of the core's heat reaching the tread each second, at most this many °F |
| `SlidingOffsetCooling` | 0.7 to 0.75 | share of its heat the core loses each second |
| `AirTempDiffHeatTransfer` | 0.005 to 0.0062 | share of its heat above 70 °F the tread loses each second |
| `AirSpeedToDoubleHeatTransfer` | 56 mph | the speed that doubles that cooling |
| `OverheatedTemp`, `AirTempDiffHeatTransferOverheated` | 240 °F, 1.0 | extra cooling above this temperature |
| `PressureChangeSpeed` | 0.1 | share of the pressure gap closed each second |
| `FrictionWear` | 0.00021 to 0.00025 | wear for each °F of slip heat |
| `CamberAffectOutsideHeatIn`, `Out` | 5°, 0.6 | at this camber one shoulder gets 1.6 times the heat and the other 0.4 |
| `HUDTemps0` to `3` | 120 to 150, 180 to 200, 240, 270 °F | the telemetry's colors (unconfirmed) |

### What it does to grip

Grip curves are `List_TireAffectCurve` rows, chosen by the compound's `AffectCurve...ID` columns: up to 51 points spread
evenly from `MinInput` to `MaxInput`. On two stock compounds:

| Input | Grip |
|---|---|
| Temperature | 1.0 up to 160 °F, falling to 0.99 at 300 °F |
| Hot pressure | 1.0 from 24 to 42 psi; 1.05 at 0, 0.95 at 60 |
| Camber | full from -4.6 to -0.3 degrees, falling to 0.15 at the far ends |
| Speed | up to 1.45 below 1.5 m/s, 1.0 above |

In normal driving, temperature and pressure move grip by under 1 %. **Camber is the one that matters.** To make heat
count, a mod has to change the curves.

### From slip to force

1. **The curve.** Each compound names three `List_TireFrictionMultiCurve` rows: cornering, acceleration and braking. Each
   has two `List_TireFrictionCurve` rows of 100 points, one for a light load (`MinLoadCurve`) and one for a heavy one
   (`MaxLoadCurve`, in kg), spread from no slip to `MaxSlip` (degrees sideways, a ratio lengthways). The game blends
   between them by load. Past `LoadClamp` more load gives no more grip.
2. **Slip.** Lengthways it's `(ground speed - wheel surface speed) / max(forward speed, 6 m/s)`; sideways it's the slip
   angle. Each is divided by the slip at its own curve's peak, so 1.0 is "at the peak" both ways.
3. **One friction circle.** The two combine as `sqrt(side² + long²)`. Both curves are read at that combined slip, and
   each direction gets its share of the force. Spin the wheels and cornering grip goes, as on the road.
4. **Grip** multiplies it: the road surface, the compound, tire width, the two heat factors and the chassis part. Resting
   on the bump stops for too long cuts it.

The game doesn't check the point counts in these tables: more than 100 in `List_TireFrictionCurve`, or more than 51 in
`List_TireAffectCurve`, overwrites whatever follows in memory.

## 21.10 The physics step

`CPhysicsWorld::StepWorld` (`game+0x12EB450`, vtable slot 22) runs once a frame for the world you drive in, from the App
Thread ([16.3](16-game-loop.md#163-one-frame-on-the-app-thread)). It walks the cars in the list at `world+0x200F8`
(begin and end pointers, each entry a car's `phys`) and runs `game+0x12EB090` for each:

1. copies the controls and runs the assists and the gearbox logic;
2. runs the **sub-steps**: 8 of 1/480 s in a 1/60 s frame. Each one runs the engine, boost and clutch, works out every
   force, moves the car and places each wheel against the road;
3. does its end-of-frame work once.

**The game steps other worlds too.** To work out an AI car's figures it drives it in a private world, thousands of steps
a second, on **worker threads**. A hook on `StepWorld` sees all of them (proven in game). Act only when the world's list
holds the car you want:

```cpp
// car is the player's ForzaCar; both pointers were checked as in 7.2
static bool is_cars_world(const uint8_t* world, const uint8_t* car) {
    const uint8_t* phys = *(uint8_t* const*)(car + 0x4C08) - 0x3A0;
    const uint8_t* const* at  = *(const uint8_t* const* const*)(world + 0x200F8);
    const uint8_t* const* end = *(const uint8_t* const* const*)(world + 0x20100);
    for (; at && at < end; ++at)
        if (*at == phys) return true;
    return false;
}
```

Worth knowing about the movement itself:

- **Spin is capped at 6 rad/s** (just under one turn a second). A mod that sets a faster spin is cut at the next
  sub-step.
- Speed is added first, then position from the new speed (semi-implicit Euler). Position carries a small correction, so
  it stays exact far from the map's origin.
- A wheel turning slower than about half a turn a second can be stopped outright.
- The step never looks for the ground. The collision code leaves each wheel a plane (`W+0x160` normal, `W+0x170` points,
  `W+0x3A0` valid), and the step casts the wheel's travel against it.

## 21.11 Reading a car's live numbers

Find the player's car as in [7.2](07-hooks-races-cars.md#72-find-the-players-car-and-follow-every-car), then read plain
fields; no game function has to be called. Offsets are given from both pointers (21.2):

| Number | `phys` | `dyn` | Type and unit |
|---|---|---|---|
| Speed | `+0x11C8` | `+0xE28` | float, m/s, up and down included. x 2.23694 = mph, x 3.6 = km/h |
| Engine speed | `+0x4E8` | `+0x148` | float, **rad/s**. x 9.5493 = rpm |
| Redline | `+0x568` | `+0x1C8` | float, rad/s (`RedlineRPM`) |
| Torque curve's end | `+0x56C` | `+0x1CC` | float, rad/s (`TorqueCurveMaxRPM`), not the redline |
| Rev limit | `+0x968` | `+0x5C8` | float, rad/s. Proven in game on one car, with the two above |
| On the limiter | `+0x550` | `+0x1B0` | int, 1 while the fuel is cut |
| Gear | `+0xE40` | `+0xAA0` | byte: 0 reverse, 1 to 8 forward, 9 neutral |
| Gearbox state | `+0x154C` | `+0x11AC` | int: 2 driving, 3 clutch in, 4 and 5 changing, 6 clutch out, 0 and 1 pulling away (unconfirmed) |
| Throttle, after assists | `+0x1530` | `+0x1190` | float, 0 to 1 |
| Clutch | `+0xE2C` | `+0xA8C` | float, 0 to 1 |
| Turbo pressure | `+0x510` | `+0x170` | float. - 14.7 = what a gauge shows in psi; negative is vacuum (the unit is unconfirmed) |
| Supercharger pressure | `+0x518` | `+0x178` | the same |
| Engine power | `+0x534` | `+0x194` | float, hundreds of watts. / 7.457 = hp |
| Mass | `+0xF0` | `-0x2B0` | float, hundreds of kg. Proven in game |
| Final drive | `+0xF30` | `+0xB90` | float. Proven in game |
| Engine wear | `+0x4F0` | `+0x150` | float, 0 to 1 |
| Fuel, and fuel at the start | `+0x51C`, `+0xE20` | `+0x17C`, `+0xA80` | floats (unconfirmed) |

Per wheel, from `W(n) = phys + 0x1550 + 0x4B0 x n`, which is `dyn + 0x11B0 + 0x4B0 x n`:

| Number | `W` | Type and unit |
|---|---|---|
| Wheel spin | `+0xC` | float, rad/s. Proven in game |
| Tread temperature: inner, middle, outer | `+0x3C`, `+0x40`, `+0x44` | floats, °F |
| Core heat | `+0x48` | float, °F on top of the tread's average |
| Hot pressure | `+0x4C` | float, psi |
| Wear | `+0x50` | float, 0 to 1 |
| Grip factor: sideways, lengthways | `+0x60`, `+0x64` | floats, 1 = no change |
| **Combined slip** | `+0x25C` | float. 1 = at the peak of grip, above 1 = sliding. The best single number for a slip display |
| Share of peak slip: lengthways, sideways | `+0x1EC`, `+0x204` | floats |
| Slip ratio | `+0x28C` | float |
| Slip angle | `+0x274` | float, radians (the unit is unconfirmed) |
| On the ground | `+0x3A0` | flag |
| Surface | `+0x151` | byte, the surface's index |
| Rolling radius | `+0x3C0` | float, m. Proven in game |
| Spring rate | `+0x3CC` | float, `...SpringRate` x live mass. Proven in game |

A car has a turbo, a supercharger or neither: show the pressure that moves.

**When to read.** For the player's car, a detour on `ForzaCar::Update` is the easiest place: call the original, then
read. The frame's physics step is over by then, so the numbers agree with each other. In a `StepWorld` detour, read after
the original, and only for the car's own world (21.10). From your own thread a read can land in the middle of a frame,
which does no harm to a gauge; copy through the guarded helper in
[5.8](05-hooking.md#58-reading-game-memory-without-crashing).

```cpp
struct Gauges { float mph, rpm, boost_psi; int gear; float slip[4]; };

static bool read_gauges(const uint8_t* car, Gauges* g) {     // car: a checked ForzaCar of kind 0
    const uint8_t* dyn = nullptr;
    if (!read_ok(&dyn, car + 0x4C08, sizeof dyn) || !dyn) return false;   // read_ok: chapter 5.8
    const uint8_t* phys = dyn - 0x3A0;                       // check dyn's vtable first (chapter 11.5)
    float v = 0, w = 0, p = 0; uint8_t gear = 0;
    if (!read_ok(&v, phys + 0x11C8, 4) || !read_ok(&w, phys + 0x4E8, 4) ||
        !read_ok(&p, phys + 0x510, 4) || !read_ok(&gear, phys + 0xE40, 1)) return false;
    g->mph = v * 2.23694f;  g->rpm = w * 9.5493f;  g->boost_psi = p - 14.7f;  g->gear = gear;
    for (int n = 0; n < 4; ++n)
        if (!read_ok(&g->slip[n], phys + 0x1550 + 0x4B0 * n + 0x25C, 4)) return false;
    return true;
}
```

**When there's nothing to read.** In menus before free roam, in the garage and while loading there is no driven car:
hide the gauge instead of showing zeros. A car change frees the old object, so find the car again each frame and never
keep `dyn`. While the game is paused the values stand still.

## 21.12 Changing a car while it drives

This is a cheat online: mark such a mod offline-only ([chapter 12](12-online.md)).

### Numbers you can simply write

The step reads these fresh each time and nothing else is worked out from them. They're in live units: multiply the
database's per-kilogram figures by the mass at `phys+0xF0`, and torques by 0.01. Two were written in game and kept (the
rear anti-roll bar and the limiter's switch); the rest are unconfirmed.

| Field | `phys` |
|---|---|
| Anti-roll bar stiffness and damping: front; rear | `+0x1008`, `+0x100C`; `+0x1020`, `+0x1024` |
| Differential lock (accel, decel, speed in rad/s, input torque): front; rear; center | from `+0xEF8`; `+0xF0C`; `+0xF20` |
| Downforce limiter: on (byte), min, max | `+0x1524`, `+0x1528`, `+0x152C` |
| Spring and the two damper rates, per wheel | `W+0x3CC`, `W+0x3D0`, `W+0x3D8` |
| Clutch torque | `+0xE3C` |

Everything else (final drive, gears as a set, ride height, alignment, mass, engine, tires, brakes) feeds other numbers
and needs a rebuild.

### Rebuilding the live physics

Change the setup at `ForzaCar+0x1200`, then call `RuntimeReInit` through the physics interface's vtable slot at `+0x238`
(`game+0x12DA500`): `void (dyn, CCarDynamicsInit* init, int flag)` with flag 2, which is how the game calls it.

```cpp
using ReInitFn = void (*)(void* dyn, void* init, int flag);
// On the App Thread, in a StepWorld detour, before the original, for the car's own world only.
*(float*)(car + 0x4A00 + 0x08) = 0.5f;                       // final drive slider: halfway, 4.15
((ReInitFn)(game + 0x12DA500))(dyn, car + 0x1200, 2);
```

Proven in game on one car: final drive, mass (10 to 10,000 kg), springs and tire compound all changed while driving, both
ways, with no crash and no jolt felt. Those rebuilds filled the setup from the database first (below); changing the
setup in place, as in the sample, is offline only.

**A slider beats its column.** Where the tune block holds 0 or more, that position counts, and changing the default (say
the final drive at `+0x4B0`) does nothing. Write the slider, or set it to -1 so the default is used.

What a rebuild does to a moving car:

- **Speed and spin are kept,** and so is the fuel. The center of mass stays where it was.
- **A new ride height settles over about half a second**, with no jump and no bounce.
- The result is the same as a fresh build of the same parts. One leftover lasts a single sub-step: the traction grip
  factor at `phys+0x12A4`.

### Rebuilding from the database

To pick up changed rows, fill the setup again first, the way the game's car load does:

1. Make a build description with its constructor (`game+0x10428B0`, 0x180 bytes) and fill it from the car:

   | Description | From the car | What |
   |---|---|---|
   | `+0x0` | `+0x118` | car id |
   | `+0x4` | `+0x120`, 0xB4 bytes | wheel and parts |
   | `+0xB8` | `+0x1D4`, 0xB0 bytes | tune |
   | `+0x168` | 0 | 1 would mean "use the stock parts" |
   | `+0x169` to `+0x16B` | `+0x329` to `+0x32B` | assists; the first is ABS |
   | `+0x16C` | 1 | |
   | `+0x170` to `+0x17F` | `+0x32C` to `+0x33B` | |

2. Take a reference on the game's database object, `[[game+0x354F4F8]+0x40]` (vtable slot at `+0x10`): the builder
   releases one.
3. Keep the byte at `ForzaCar+0x4AE8`. Call the builder, `game+0xF670D0`:
   `void (car, init, void** db, description, nullptr, 0)` with `init` = `car+0x1200`. Put the byte back.
4. Call `RuntimeReInit` as above.

The setup build takes 8 to 14 ms, so the player sees one long frame. Byte checks:

| Function | Bytes |
|---|---|
| `game+0x12EB450` StepWorld | `48 89 5C 24 10 56 48 83 EC 30 48 8B D9 48 83 C1` |
| `game+0x12DA500` rebuild | `48 81 C1 60 FC FF FF E9 04 00 00 00` |
| `game+0xF670D0` setup builder | `48 8B C4 4C 89 40 18 56 57 41 56 48 81 EC F0 00` |
| `game+0x10428B0` description | `40 53 48 83 EC 20 48 8B D9 48 83 C1 04 E8 DE 71` |

**Rules that came from crashes, all proven in game unless marked:**

- **Only on your own world's step, and only once.** Rebuilding on any `StepWorld` call ran two builds at once on two
  threads, or one on a worker. Both crash: at `game+0x12DCDA3` (the car's scratch memory used twice) and at
  `game+0x107FC92` (the car's drawing takes no jobs at that moment). Limited to the player's world, 17 rebuilds ran
  without a fault.
- **Not while the game builds the same car itself** (offline only). There's no lock. The game does that when parts
  change and when the car loads (`game+0xF670D0` has two callers, `game+0xF75610` and `game+0xF67270`).
- **Not right after a pause** (a precaution, offline only). Let about 30 steps go by first.
- **Don't use the game's own helper**, `game+0x2A2B10`. It skips the player's car and changes nothing.
- The game pauses while its window is out of focus, and no step runs then. Queue the rebuild.

### PI and class after a rebuild

They don't follow by themselves: the car keeps its old class at `ForzaCar+0x590` (int) and PI at `+0x594` (float), and
`Data_Car.PerformanceIndex` isn't read again. To show the new figures, work them out as the game does, on the same thread:

```cpp
// stats = *(void**)(game + 0x365D6F0), classes = *(void**)(game + 0x365D6E0); either can be null early on.
// modifier = Data_Car.CarClassModifier, 0 on every stock car.
double pi  = ((double (*)(void*, void*, double, void*, void*, void*))(game + 0x1046E00))
                 (stats, car + 0x1200, modifier, nullptr, nullptr, nullptr);
int   cls  = ((int (*)(void*, double, int))(game + 0x10499B0))(classes, pi, -1);
int   shown = ((int (*)(void*, double))(game + 0x104C8D0))(classes, pi);
```

This gives all 354 stock cars' stored PI, class and number, takes about 2.3 ms and doesn't change the setup. It hasn't
been run inside the game. **Don't write the result into the car.** Those two fields may reach the player's garage in the
save, and nobody has traced how far they go.

### Reloading the whole car

A rebuild changes driving, not the model or the sound. The game's `stateflow.zip` has two leftover scripts that unload
and reload the player's car on the spot, `car_reload.root` and `debug_car_select_flow.root`; nothing in the finished
game starts them. An object with a `GameStateMachineComponent` whose `TargetFlow` names a script runs it. The second
one blocks the pause menu and clears the rewind history, which makes it the better pattern. **Unconfirmed:** nobody has
run either, and it isn't known whether paint and tune survive.

## 21.13 What a car load waits for

The files a car asks for are in [14.2](14-cars.md#142-how-the-game-loads-a-car). Above that sits one loader thread
(`game+0xFD0CA0`) that takes **one car at a time**. Each request holds its state at `+0x20` and its car at `+0x28`:

| State | Waiting for |
|---|---|
| 1 to 4 | files, the engine's `MediaName` and its camshafts' redlines, and the engine sound's `.xml` |
| 5 | **the car's model**: the byte at `ForzaCar+0x51DC` turns 1 when the drawing says its scene has loaded |
| 7 | the model again, and a list that is probably only used online |
| 8 | done; the thread takes the next car |

- **There is no time limit.** A model that neither loads nor fails holds state 5 for good, and no other car loads
  either. Frames and the radio carry on, which fits the endless black screen with music still playing (unconfirmed).
- A model that **fails** isn't the same: the car then asks for the stand-in model `NUL_CAR_00`.
- A request that got no free place waits in state 12 instead
  ([7.11](07-hooks-races-cars.md#making-a-car-createcar--game0x2cb550)).

**Reading a dump of a hang:** look for the thread with `game+0xFD1510` on its stack. The request is at `[rbp+0x270]` in
that frame. State 5 or 7 is the wait above; state 4 means the game's own update has stopped. If no thread stands there,
look at `States::WaitForPlayerCarLoaded` (`game+0x9650D0`) instead.

## 21.14 PhysicsSettings.ini

`media\physics\PhysicsSettings.ini` holds the physics numbers that are the same for every car. Put a changed copy in an
override folder ([4.4](04-game-data.md#44-override-folders-and-zipmanifestxml)). It's read at start-up into one block the
car code uses (`game+0x367AD70`).

- **The file doesn't have every setting.** The game knows about 560, and the shipped file sets 378 of them. A key that's
  missing keeps its built-in default, so you can add one that isn't there, such as
  `WheelMassInertia\WheelInertiaMinClamp` (1.82).
- **Nine keys in it do nothing** in the car physics: `FuelBurnPerHorsepowerHour` and the eight under
  `SteeringWheelFilter`.
- Numbers may have a trailing `f`. Yes/no values take `true`, `t`, `yes`, `y`, `on`, or any whole number but 0.
- The `FrictionTorqueMod` blocks are different: a missing `WetTurnScale0` counts as 0.

**Only six settings were found to move PI,** by changing each setting by 25 % on nine cars: `HighSpeedDragScale0`,
`WheelMassInertia\WheelInertiaMinClamp`, and under `SidewallScalePeakSA` the keys `TireSidewall0`, `TireSidewall1`,
`TireSidewallScalePeakSASR0` and `TireSidewallScalePeakSASR1`. Most of the file changes how cars drive without changing
their class. A bigger change, or another car, may bring in others (unconfirmed). The stored PI of stock cars doesn't
follow either way.

## 21.15 What goes wrong

| What you see | Cause | Fix |
|---|---|---|
| Crash while a car loads, in the setup builder | a part that belongs to another car or engine | check every part's owner column (21.5) |
| Crash in the loader at `game+0x105E5DC` | the camshaft's `List_TorqueCurve` row is missing (offline only) | add the row |
| Black screen for good on leaving the garage, radio still playing | a car model that never finishes loading; once, an engine swap with a far-off row id | 21.13; number swaps `car x 1000 + n` |
| The car drives with another final drive, gear or lock than you wrote | the slider's range cut it | 21.3 |
| A changed car shows its old PI and class | an unmodified car shows the stored ones | update `PerformanceIndex` and `ClassID` (21.7) |
| Stiff or floaty after changing the weight | springs and dampers are per kilogram of car | scale them the other way if you want the old rates |
| A wing does nothing | the downforce limiter's range is near 0 | set `TireAeroHackMinSpringLoad` and `Max` to 1.0 and 1.55 |
| Revs past or short of the redline you set | the limit is halfway to the curve's end | move `TorqueCurveMaxRPM` too |
| A new torque curve has no engine braking, or odd torque at the top | its last point is the throttle-shut one | 21.8 |
| The second charger does nothing | only the first fitted one counts | 21.5 |
| Bigger rims or wider tires don't change top speed | the rolling radius comes from `Data_Car` | change the sizes there |
| Crash at `game+0x12DCDA3` or `game+0x107FC92` in a live rebuild | the rebuild ran on another world's step, or twice | 21.12 |
| A per-step hook runs thousands of times a second | the game's private worlds | check the world's car list (21.10) |

## 21.16 Master address table

Everything here is offline only unless the last column says otherwise.

| Address | What | Seen in game |
|---|---|---|
| `game+0x1056210` (`0x141056210`) | `InitCarDynInitFromDB`: fills the setup from the database | |
| `game+0x10482F0` (`0x1410482F0`) | makes a car-level part's record and checks its owner | |
| `game+0x104D5F0` (`0x14104D5F0`) | a car's stock part ids | |
| `game+0x10428B0` (`0x1410428B0`) | constructor of the build description | yes |
| `game+0xF670D0` (`0x140F670D0`) | setup builder `(car, init, void** db, description, nullptr, 0)` | yes |
| `game+0xF75610` (`0x140F75610`) | the car's load, `ForzaCar` vtable slot 9 | |
| `game+0xF67270` (`0x140F67270`) | builds the setup into the car, then a full physics `Init` | |
| `game+0x12D11E0` (`0x1412D11E0`) | `CCarDynamics::Init` | |
| `game+0x12DA510` (`0x1412DA510`) | `CCarDynamics::RuntimeReInit`, from the object's start | yes |
| `game+0x12DA500` (`0x1412DA500`) | the same from the interface pointer: vtable slot at `+0x238` | yes |
| `game+0x2A2B10` (`0x1402A2B10`) | the game's own live rebuild; skips the player's car | yes |
| `game+0x12E3680` (`0x1412E3680`) | `CCarDynamicsInit::SetTuningData` | |
| `game+0x12C3E60` (`0x1412C3E60`) | default, min and max to a slider position | |
| `game+0x12E0A50` (`0x1412E0A50`) | sets up a combustion engine and its rev limit | |
| `game+0x12E21C0` (`0x1412E21C0`) | sets up an electric motor | |
| `game+0x12E3580` (`0x1412E3580`) | sets up the gearbox | |
| `game+0x12E01C0` (`0x1412E01C0`) | sets up the final drive and differentials | |
| `game+0x12E3D20` (`0x1412E3D20`) | sets up the wheels: springs, ride height, alignment | |
| `game+0x12CFBA0` (`0x1412CFBA0`) | builds a tire model | |
| `game+0x12DD2F0` (`0x1412DD2F0`) | sets up the aero | |
| `game+0x12E2F10` (`0x1412E2F10`) | sets up the anti-roll bars | |
| `game+0x1046E00` (`0x141046E00`) | works out PI: `double (stats, init, double modifier, double* lap time or null, null, null)` | |
| `game+0x10499B0` (`0x1410499B0`) | class from PI | |
| `game+0x104C8D0` (`0x14104C8D0`) | shown number from PI | |
| `game+0x104C9E0` (`0x14104C9E0`) | PI from a shown number | |
| `game+0x1044DA0` (`0x141044DA0`) | the stat card: peaks, `Sim*`, PI, ratings, class | |
| `game+0x1066660` (`0x141066660`) | `CCarPIPhysicsSim::SerializeInputs`: reads `PI.xml` | |
| `game+0x12EB450` (`0x1412EB450`) | `CPhysicsWorld::StepWorld`, vtable slot 22 | yes |
| `game+0x12EB090` (`0x1412EB090`) | one car, one frame | |
| `game+0x12D6D30` (`0x1412D6D30`) | controls, assists and gearbox before the sub-steps | |
| `game+0x12D33F0` (`0x1412D33F0`) | forces and movement of one sub-step | |
| `game+0x12B4AA0` (`0x1412B4AA0`) | works out every force | |
| `game+0x12E7170` (`0x1412E7170`) | moves the car by one sub-step | |
| `game+0x12D4140` (`0x1412D4140`) | places a wheel against its contact plane | |
| `game+0x12EEC00` (`0x1412EEC00`) | `CCarDynamics::UpdateFrictionModifiersTire`: heat, pressure, wear | |
| `game+0x12B3610` (`0x1412B3610`) | tire force from load and slip | |
| `game+0x12B5140` (`0x1412B5140`) | two-wheel-drive drivetrain | |
| `game+0x12B5820` (`0x1412B5820`) | all-wheel-drive drivetrain | |
| `game+0x12B42E0` (`0x1412B42E0`) | engine torque: curve, boost, throttle | |
| `game+0x12F39D0` (`0x1412F39D0`) | turbo | |
| `game+0x12F32B0` (`0x1412F32B0`) | supercharger | |
| `game+0x12F09E0` (`0x1412F09E0`) | rev limiter | |
| `game+0x12EE920` (`0x1412EE920`) | misfires of a worn engine | |
| `game+0x12B27C0` (`0x1412B27C0`) | aero forces, with the downforce limiter | |
| `game+0x12B9E80` (`0x1412B9E80`) | anti-roll bar forces | |
| `game+0x12EC800` (`0x1412EC800`) | `CAICarStatsImp::UpdateAllDataAndState`: steps an AI car's private world | yes |
| `game+0x104E390` (`0x14104E390`) | `CGamePhysicsSettings::Init`: names every setting and where it goes | |
| `game+0x12DEE10` (`0x1412DEE10`) | the settings' built-in defaults | |
| `game+0xFD0CA0` (`0x140FD0CA0`) | the car loader's thread | |
| `game+0xF6D90B` (`0x140F6D90B`) | where a car is marked ready (`+0x51DC`), in `Car::OnEvent` | |
| `game+0x367AD70` (`0x14367AD70`) | data: the physics settings the car code reads | |
| `game+0x365D6F0` (`0x14365D6F0`) | data: pointer to the PI calculator | |
| `game+0x365D6E0` (`0x14365D6E0`) | data: pointer to the class calculator | |
| `game+0x354F4F8` (`0x14354F4F8`) | data: `[+0x40]` of this object is the game's database | yes |

Methods of the physics interface, by vtable offset, in both vtables (`game+0x2EB4BB8` and `game+0x2EB5E18`). The
position, velocity and spin ones are in [11.5](11-structures.md#115-car-physics-ccardynamics):

| Slot offset | Function | Returns |
|---|---|---|
| `+0xF0` | `game+0x12C8200` | redline, rpm |
| `+0x108` | | top speed, m/s |
| `+0x120` | `game+0x12C92E0` | braking at a speed |
| `+0x138` | `game+0x12CA540` | cornering grip at a speed |
| `+0x140` | `game+0x12C9F90` | acceleration at a speed |
| `+0x158` | `game+0x12CBEF0` | pointer to the controls |
| `+0x198` | `game+0x12C71D0` | gear |
| `+0x2A0` | `game+0x12CD5E0` | speed, m/s |
| `+0x2F8` | `game+0x12C92D0` | mass, hundreds of kg |
| `+0x338` | `game+0x12C8120` | the torque curve's end, rpm |
| `+0x3E8` | `game+0x12C25E0` | is the rev limiter cutting? |
| `+0xAF0` | `game+0x12B8180` | drag at a speed |

## 21.17 Open questions

- Whether `phys+0x10` is the center of mass, as [7.3](07-hooks-races-cars.md#73-fly-or-move-the-players-car) has it,
  or the body's origin: a rebuild moves it when the center of mass shifts inside the car.
- What the second gear byte at `phys+0xE41` means. Its getter is `game+0x12C7CF0`.
- Who reads the car's stored class and PI (`ForzaCar+0x590`, `+0x594`), and whether they reach the save.
- Why an engine swap with a far-off row id hung, and where the limit is.
- Which option turns tire wear on. The mode is the int at `phys+0x130C`: 0 is heat and pressure only, 1 and 2 add wear.
- Names for most of the calls inside the step, and for the surface fields the tire force reads.
- How the linkage files in `media\physics\suspension` are solved.
- Which wheel is left and which is right.
- The damage columns (`List_DamageModDef`), the `FreeRevOverrides` and `FixListing*` columns, and torque steer: read by
  the game, effect not traced.
