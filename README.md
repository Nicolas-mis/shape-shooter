# Shape Shooter

A small top-down arena shooter written in Python with pygame. Ten rounds, one
rule: shoot each shape before it reaches you. Every round is faster than the
last, and standing still for three seconds ends the run.

![Gameplay screenshot](screenshot.png)

## Run it

Requires Python 3.10 or newer.

```bash
pip install -r requirements.txt
python "shapeshooter (updated).py"
```

The game uses [pygame-ce](https://pyga.me), the community edition of pygame. If
you already have the original `pygame` installed, uninstall it first or use a
virtual environment, because the two packages conflict.

## Controls

| Action | Input |
| --- | --- |
| Move | WASD or arrow keys |
| Aim | Mouse |
| Shoot | Left click or Space |
| Pause / resume | P |
| Restart | R |
| Pause, then quit | Esc |

## How it works

- **State machine:** the menu, gameplay, pause, win and game-over screens are
  explicit states, so input and rendering never mix between them.
- **Frame-rate independence:** movement and timers are based on elapsed time,
  not frame counts.
- **Rules separate from rendering:** `Game.update()` receives its input as
  arguments and never draws, so it can be run without a player at the keyboard.
- **Fair spawns:** enemies appear only at points a safe distance from the player.

## Background

This is a rewrite of my first version from 2023. It fixes problems in the
original, including faster diagonal movement, enemies spawning on top of the
player, a respawn delay that only worked once, and missed bullets that were
never removed.
