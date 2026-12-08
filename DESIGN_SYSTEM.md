# MoodBeats "Mood Plane" Design System

MoodBeats places every song on two measured axes: **valence** (darker → brighter) and
**energy** (calm → intense). The interface is built around that plane. Colour is reserved
for mood, so a colour always means the same mood on every screen; everything else is a quiet
plum-night neutral. Tokens live in `frontend/src/shared/styles/variables.css`.

## Signature: the mood map

- **Home** plots a random sample of the library's analysed songs as dots on the
  valence × energy plane (`GET /api/analytics/mood-map`). The four corners are buttons that
  open Discover for that mood: Energetic (top left), Euphoric (top right), Sad (bottom left),
  Chill (bottom right). Unanalysed songs (still at the 0.5 / 0.5 default) are left off.
- **Song page** shows that song's own position on a small plane, or "Not analysed yet".
- **Sidebar mark** and the sign-in illustration are the same plane in miniature.

## Colour

| Token | Value | Use |
| --- | --- | --- |
| `--bg` | `#15121c` | Page background |
| `--surface` / `-2` / `-3` | `#1d1926` / `#26212f` / `#302a3a` | Panels, hover, tracks |
| `--line` / `--line-strong` | `#332d3e` / `#4a4257` | Borders, dividers |
| `--text` / `--muted` / `--faint` | `#f2eef7` / `#a59cb3` / `#7d7489` | Text levels |
| `--action` / `--action-ink` | `#f2eef7` / `#15121c` | Primary buttons (bone on ink) |
| `--mood-euphoric` | `#ffd166` | Euphoric only |
| `--mood-chill` | `#6ee7d8` | Chill only |
| `--mood-sad` | `#8fa3ff` | Sad only |
| `--mood-energetic` | `#ff6b6b` | Energetic only |
| `--mood-romantic` | `#ff8fc8` | Romantic only (also the saved heart) |
| `--ok` / `--danger` | `#6ee7a8` / `#ff8a8a` | Success and error messages |

Actions are neutral on purpose: if a button were yellow it would read as "euphoric".
Older token names (`--amber`, `--text-primary`, …) are kept as aliases of the new values.

## Type

- **Display:** Unbounded 500/600, page titles and section titles only.
- **Body:** Figtree 400–700.
- **Data:** Martian Mono for numbers, times, counts and small labels (`.num`, `.page-eyebrow`).

## Components

- **Page header:** `.page-eyebrow` (the section's real name) → `.page-title` → `.page-lead`.
- **Buttons:** `.btn-primary` (bone), `.btn-secondary` (outline), `.btn-danger` (quiet until hover), all pill-shaped, at least 40 px tall.
- **Mood badge:** `.badge .badge-<mood>`, an outline pill with a dot in the mood colour. A song with no mood shows no badge rather than a guessed one.
- **Mood mix:** a stacked bar of the real share of each mood (Discover results, playlists, analytics); shares under 1 % read "<1%".
- **Player:** neutral bar whose top edge takes the playing song's mood colour.
- No frosted glass, glows or decorative gradients; the cover placeholder is a muted plum tone.

## Rules

- Never show a value that was not measured: placeholders (0.5 defaults, empty moods) are listed as "not measured" or left out.
- Motion is limited to short fades and hover states and is switched off under `prefers-reduced-motion`.
- Every control has a text label or an `aria-label`; emoji are not used as buttons.
