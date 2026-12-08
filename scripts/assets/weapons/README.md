# Weapon pictures

Drop PNG files here to replace the built-in silhouettes:

| File | Used for |
|---|---|
| `pistol.png` | Arsenal, Sidearms heading |
| `smg.png` | Arsenal, SMGs heading |
| `rifle.png` | Arsenal, Rifles heading, and the rifle in The Range |
| `sniper.png` | Arsenal, Snipers heading |

Use pictures with a transparent background, with the muzzle pointing right.
Any file that is missing falls back to its silhouette. Push the files and the
workflow rebuilds the cards.

## Agent picture

Put `agent.png` in `scripts/assets/` (one folder up) to show a picture on the
right side of the hero card, behind the emblem. A tall picture with the face
near the top works best.

## Current files

`pistol.svg`, `smg.svg`, `rifle.svg` and `sniper.svg` are silhouettes by
Bes-ART from Wikimedia Commons, licensed CC BY-SA 4.0
(https://creativecommons.org/licenses/by-sa/4.0/):

- pistol.svg: https://commons.wikimedia.org/wiki/File:Glock_19_silhouette.svg
- smg.svg: https://commons.wikimedia.org/wiki/File:H%26K_MP5_silhouette.svg
- rifle.svg: https://commons.wikimedia.org/wiki/File:Colt_M4A1_silhouette.svg
- sniper.svg: https://commons.wikimedia.org/wiki/File:Sako_TRG_silhouette.svg

The generator recolours them with a silver gradient. An SVG file takes
priority over a PNG with the same name. Keep the credit line in the profile
README if you keep these files.
