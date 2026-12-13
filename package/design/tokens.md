# design/tokens.json — the theme file

One file drives the whole visual system. Change a value, re-run
`chassis/build.py`, and every page, card and detail layout picks it up. Nothing
in `chassis/` or `site content/` should be edited to restyle the site.

| Group | Controls | Effect of changing it |
|---|---|---|
| `fontImport` | Google Fonts URL | Swap the typefaces globally |
| `color` | ink, muted, paper, soft, line, orange, orangeSoft, blue, green, yellow, accentHover, success, warning, placeholderBg/Border | Full palette: text, surfaces, borders, accent, category tones, placeholder marks |
| `font` | display, body, mono | Heading / UI / data type stacks |
| `space` | 1–9 (4px scale) | Every margin, padding and gap |
| `radius` | 4, 8, 16, 24, pill | Corner roundness of cards, chips, buttons |
| `layout` | max, gutter | Content column width and page gutters |
| `shadow` | card | Card elevation |
| `motion` | fast, base, slow | Transition timings |

## Conventions

- Colour names are semantic, not literal: `orange` is the accent, `paper` is the
  canvas, `soft` is the recessed surface, `line` is the hairline border.
- Category tones reuse the palette: `cloud → yellow`, `ai → blue`,
  `growth → green`, `devtools/bundle → ink`.
- `placeholderBg` / `placeholderBorder` / `warning` are reserved for
  unconfirmed content. Keep them visually distinct from `success`.
- Values are emitted to `design/theme.css` as CSS custom properties and are
  consumed by `chassis/assets/*.css`.

## Regenerating

```bash
python chassis/build.py          # from the package root
```

`theme.css` is generated. Do not hand-edit it — edit `tokens.json`.
