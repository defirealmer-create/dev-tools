# Crosspack packing-slip theme

Visual language for the GitHub surface of this package. Goal: look like a **cargo packing slip**, not a generic AI landing page.

## Palette

| Token | Hex | Use |
|-------|-----|-----|
| Ink | `#0b0d10` | Background |
| Panel | `#171c24` | Cards / crates |
| Paper | `#e8eef2` | Primary text |
| Mute | `#9fb0c3` | Secondary text |
| Stencil amber | `#e8a54b` | Brand accent, Codex/Cursor shared |
| Signal teal | `#3ecfbe` | Ready / Claude / success |
| Grok blue | `#7aa2ff` | Grok host row only |

Avoid: purple/indigo gradients, warm cream paper, terracotta, neon glow stacks, emoji walls.

## Motifs

- Corner registration marks (packing frame)
- Dashed routing lines (skill → host folders)
- Monospace labels only in hero art
- `shared` as a quiet tag, never a badge pile

## Assets

| File | Role |
|------|------|
| [`assets/banner.svg`](assets/banner.svg) | README hero (1280×420) |
| [`assets/terminal-demo.svg`](assets/terminal-demo.svg) | Day-one CLI animation |

Both SVGs are self-contained (no remote fonts/images). Animations respect `prefers-reduced-motion`.

## Copy tone

Plain sentences. What it is, problem, what you get, day one, example, what it is not. Name rivals honestly; do not claim to be “the skill linter.”
