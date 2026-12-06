# Prep Your TEF — Design Tokens

## Source of truth

The canonical visual identity is defined in the repository's `design.md`.

Implement semantic tokens in `apps/web/src/design-tokens.css` and keep Tailwind mappings synchronized in `apps/web/src/index.css`. Before changing a value, inspect both files and existing usages. Do not duplicate token values in individual pages or create a competing token system.

When a semantic token is missing, add it centrally and map it to the correct theme. Do not invent a one-off hexadecimal value in a component. If the intended value or theme behavior is unclear, document the gap and use the closest existing semantic token until it is resolved.

## Brand palette from `design.md`

| Name | Value | Intended use |
|---|---|---|
| `primary` | `#C8102E` | Main brand action and selected state |
| `primary-pressed` | `#9E0B22` | Pressed/active primary action |
| `primary-deep` | `#780018` | Deep burgundy brand emphasis |
| `brand-bright` | `#E11D38` | Strong brand accent where the design calls for it |
| `brand-highlight` | `#FF4D6D` | Highlight, waveform, or chart accent with adequate contrast |
| `canvas` | `#FFFFFF` | Light-theme page canvas and public landing canvas |
| `surface-muted` | `#FAFAFA` | Light inset surface and subdued panel |
| `foreground` | `#0A0A0A` | Main text on light surfaces |
| `muted-foreground` | `#525252` | Secondary text on light surfaces |
| `border` | `#E5E5E5` | Standard light-theme border |
| `dark-band-start` | `#0B0B0F` | Public marketing AI band gradient start |
| `dark-band-mid` | `#26030B` | Public marketing AI band gradient midpoint |
| `dark-band-end` | `#4A0413` | Public marketing AI band gradient end |

Use these values through semantic CSS variables. Components should consume `--primary`, `--background`, `--foreground`, `--muted-foreground`, `--border`, `--ring`, or the existing semantic equivalents—not reference raw brand hex values directly.

## Semantic color rules

- **Primary action:** use the primary brand color with a foreground that passes contrast requirements. Use the pressed token for pressed interaction states; do not simulate the state by arbitrarily darkening a color in component CSS.
- **Primary text/accent/focus:** use the established `--primary-text`, `--accent`, and `--ring` roles. Keep focus visible on every supported surface.
- **Background and surfaces:** use `--background`, `--surface-muted`, and the established surface/elevated tokens. A surface level must be distinguishable through a deliberate combination of color, border, and spacing.
- **Borders and inputs:** use `--border`, `--border-subtle`, and `--input` according to their semantic purpose. Do not use a low-contrast hairline as the only indication of an essential input boundary.
- **Feedback:** use `--success`, `--warning`, `--destructive`, and `--info` and their foreground pairs. Brand red and destructive/error semantics are not interchangeable, even where their hues are similar.
- **Charts and media:** use chart or brand-highlight tokens intentionally. Labels, symbols, or line styles must still make information understandable without color alone.
- **Gradients and public surfaces.** Reuse `public-hero-surface` and `public-primary` from `apps/web/src/index.css` for landing and account-access pages. Use `--feature-gradient` with its foreground tokens for the landing instructor band and desktop account context panel. Keep the form itself on `--card`. Reserve `--brand-cta-gradient` for the closing call to action.
- **Overlays.** Use `--overlay` for dialogs and `--overlay-subtle` for sheets. Pair elevated surfaces with their foreground tokens so portaled components follow the active theme.

## Themes

- The public landing experience uses its documented light canvas, dark AI section, and crimson closing section.
- Application routes must respect the application's selected theme.
- Theme-specific values belong in the shared token layer. Do not hardcode light surfaces in a component that must work in dark mode.
- For dark workspaces, define explicit canvas, surface, elevated surface, foreground, muted foreground, border, input, ring, and feedback pairs in the central token system. Use the actual approved values in `design-tokens.css`; do not use the marketing gradient tokens as a substitute for a complete dark theme.
- Check portaled dialogs, dropdowns, command menus, tooltips, popovers, and sheets. Portaled content must inherit or explicitly apply the same theme as the page that opened it.
- Keep sufficient separation between canvas, surface, elevated surface, selected state, and modal overlay. Do not attempt to establish hierarchy by making every element darker or brighter.

## Typography

Use Plus Jakarta Sans Variable, self-hosted through Fontsource when available, with a system sans-serif fallback. Use tabular numerals for timers, score values, durations, and metrics where alignment matters.

### Brand display scale

| Role | Font size | Weight | Line height | Letter spacing |
|---|---:|---:|---:|---:|
| Marketing hero | 60px desktop; responsive down to 36px | 800 | 1.06 | -0.04em |
| Marketing section heading | 48px maximum; responsive down to 30px | 800 | 1.12 | -0.035em |
| Body | 16px | 400 | 1.55 | normal |

### Application typography

- Use the shared `text-h1`–`text-h4` and body/metadata classes already defined by the app. Inspect their current CSS definitions before changing sizes.
- Application page headings should be clearly subordinate to marketing display headings; do not use 48–60px display type inside routine admin pages.
- Use 400–500 for body copy, 600–700 for controls and labels, and 800 for large marketing display headings.
- Prefer sentence case for application headings, labels, and actions. Reserve uppercase styling for deliberate marketing emphasis or short overlines.
- Use concise text and appropriate line length. Avoid making every label bold or every metadata value a separate heading.

## Spacing

Use a 4px base unit. Prefer values on this scale:

`4, 8, 12, 16, 20, 24, 32, 40, 48, 64, 80, 112px`

- Default app page gutter: 16px on narrow screens, 24px on medium screens, 32px on wide screens where content allows.
- Wide content container: up to 1280px for the public landing page; set narrower maximums for text-heavy forms or editors when they improve readability.
- Marketing section padding: typically 80px on smaller layouts and 112px at desktop width, adjusted to the composition.
- Application pages use compact, task-focused spacing. Do not reuse marketing section padding in an admin table or form.
- Use spacing to show grouping: related fields are closer together than unrelated sections. Avoid arbitrary margins that vary between equivalent components.

## Radius, sizing, and elevation

| Token/role | Value or rule |
|---|---|
| Compact navigation radius | 8px |
| Panel radius | 16px |
| Feature card radius | 24px |
| Pill radius | 9999px |
| Primary touch target | At least 44px high/wide where practical |
| Compact desktop controls | Follow the established component library sizing; preserve adequate target size and keyboard usability |

- Use the pill radius for single-line inputs, select triggers, buttons, badges and both parts of a segmented tab control. Use the 16px panel radius for textareas, default cards, menus and dialogs, and 24px for prominent feature cards. Use 8px for compact navigation and menu items. Radio indicators are circular.
- Do not use pill shapes for every surface. Pill radii are for actions, chips, and components whose semantics support a fully rounded shape.
- Use elevation sparingly. Prefer layout, borders, and surface contrast first. Use stronger elevation for overlays or genuinely floating content rather than every card.
- Shadows and transitions must come from existing tokens or shared component styles.

## Responsive rules

- At 768px, use desktop navigation or two-column layouts only when the content fits comfortably.
- Around 1024px, the marketing hero may become two columns if both columns retain adequate readable width.
- At 1280px, four practice cards may fit in a row; do not force four columns if the actual container is narrower.
- Use content-driven breakpoints and the app's existing Tailwind breakpoint conventions. The values above are design guidance, not permission to introduce conflicting breakpoint systems.

## Motion

- Keep routine transitions near 150–200ms.
- Respect `prefers-reduced-motion` and the application's reduced-motion behavior.
- Animations must communicate a state or support understanding. Do not animate essential data in a way that makes it hard to read.
- A silent marketing preview may play once when visible only if it has a clear pause/replay affordance and a reduced-motion still state. Application workflows must not autoplay intrusive audio.

## Token change policy

When changing tokens:

1. Identify the existing token and its consumers.
2. Check light and dark themes, including portaled UI.
3. Check contrast and selected/hover/focus/disabled states.
4. Update both `design-tokens.css` and Tailwind mappings as needed.
5. Inspect representative pages that use the token before declaring the change complete.
