---
version: alpha
name: Prep Your TEF
colors:
  primary: "#C8102E"
  primary-pressed: "#9E0B22"
  primary-deep: "#780018"
  brand-bright: "#E11D38"
  brand-highlight: "#FF4D6D"
  canvas: "#FFFFFF"
  surface-muted: "#FAFAFA"
  foreground: "#0A0A0A"
  muted-foreground: "#525252"
  border: "#E5E5E5"
  dark-band-start: "#0B0B0F"
  dark-band-mid: "#26030B"
  dark-band-end: "#4A0413"
typography:
  hero:
    fontFamily: Plus Jakarta Sans
    fontSize: 60px
    fontWeight: 800
    lineHeight: 1.06
    letterSpacing: -0.04em
  section-heading:
    fontFamily: Plus Jakarta Sans
    fontSize: 48px
    fontWeight: 800
    lineHeight: 1.12
    letterSpacing: -0.035em
  body:
    fontFamily: Plus Jakarta Sans
    fontSize: 16px
    fontWeight: 400
    lineHeight: 1.55
rounded:
  compact: 8px
  panel: 16px
  card: 24px
  pill: 9999px
spacing:
  unit: 4px
  gutter: 16px
  gutter-wide: 32px
  container: 1280px
  marketing-section: 80px
  marketing-section-wide: 112px
---

# Prep Your TEF design system

The Prep Your TEF landing page establishes a crimson and burgundy identity, Plus Jakarta Sans typography, neutral surfaces, pill actions, and layered practice previews. Apply that design to the French interface and existing product journeys.

## Colors and themes

| Role | CSS token | Treatment |
| --- | --- | --- |
| Primary action and selection | `--primary`, `--primary-pressed`, `--primary-deep` | Crimson `#C8102E`, pressed red `#9E0B22`, and burgundy `#780018`. Use white action text. |
| Primary text, tint and focus | `--primary-text`, `--accent`, `--ring` | Burgundy text on rose-tinted light surfaces, with a vivid crimson focus ring. |
| Neutral workspace | `--background`, `--surface-muted`, `--foreground`, `--muted-foreground` | White canvas, `#FAFAFA` inset panels, `#0A0A0A` headings, `#525252` secondary copy. |
| Dividers and controls | `--border`, `--border-subtle`, `--input` | Light neutral hairlines for panels and stronger borders where a form control needs a visible edge. |
| Public page emphasis | `--feature-gradient`, `--brand-gradient`, `--brand-cta-gradient` | Black through deep burgundy for the AI instructor band and account context, crimson through burgundy for hero emphasis and primary actions, and a deeper red blend for the final call to action. |
| Waveforms and charts | `--brand-highlight`, chart tokens | Display rose and crimson accents with readable labels or markings that communicate the same information. |
| Feedback | `--success`, `--warning`, `--destructive`, `--info` and foreground pairs | Use established semantic meanings with a label or icon. Brand red and error red serve different roles. |

The public landing uses a fixed light canvas with a dark AI band and a crimson closing band. Application routes respect the selected theme. Dark workspaces use a charcoal canvas, raised neutral surfaces, readable rose text and focus, and crimson filled actions. Give fixed dark sections explicit surface and foreground pairs so nested cards and controls are readable in either theme.

## Typography and geometry

- Self-host Plus Jakarta Sans Variable through Fontsource. Use 400–500 for body copy, 600–700 for UI labels and controls, and 800 for display headings. Use system sans-serif as the fallback and tabular numerals for timers and metrics.
- Marketing hero type is 36px on small screens, 48px on tablet and up to 60px on desktop. Section titles range from 30px to 48px. Use tight tracking, short lines and uppercase styling for prominent marketing headings. Use sentence case and the shared `text-h1`–`text-h4` scale in workspaces.
- Primary public actions are 44–56px high with fully rounded ends. Secondary public actions use a neutral outline. Use the pill radius for buttons, single-line fields, select triggers and segmented tabs. Use 8px for compact navigation items, 16px for textareas and inset panels, and 24px for feature cards.
- Use a 4px spacing grid, a centered marketing container up to 1280px, and side gutters of 16/24/32px. Section padding is typically 80px on small screens and 112px at desktop width. Use compact, content-driven spacing for task-focused pages.

## Page and component patterns

- **Landing.** Use a sticky neutral header with a single mobile menu. Place the headline, short explanation and diagnostic action alongside an illustrative practice card. Follow with the steps to get started, practice cards, a dark AI instructor section, an illustrative progress section, common questions and a full-width crimson action band.
- **Public account access.** Carry the landing page’s wordmark, hero background and pill-shaped controls into a focused, theme-aware form. Use a 24px outer card. On wide screens, the burgundy context panel explains the diagnostic journey. On narrow screens, show the form and keep key actions and diagnostic status within reach.
- **Interactive previews.** Start the spoken listening sample on request and show its progress through a waveform. The silent speaking preview uses the particle orb to show when the coach speaks and listens. Play the silent preview once when it comes into view, offer pause and replay, and show a still frame for reduced motion.
- **Practice cards.** Use white cards with a thin neutral border, a tinted icon tile and a muted example panel. Use crimson for a selected response, waveform progress or an action. Keep all four competencies available in the navigation or practice content wherever the product offers them.
- **Workspace.** Use the neutral canvas, clear contextual heading, consistent sidebar navigation and shared semantic status colors. Keep exams and active practice focused on their actual task and controls.
- **Forms and overlays.** Use shadcn fields, labels, helper text, and contextual errors. Apply the same theme to portaled menus, dialogs and sheets. Use shadcn sub-primitives for cards, tabs, progress and other compound components.
- **Progress.** Pair bars and metrics with labels. Keep levels explicitly estimated and mark marketing examples as illustrative. Account views use real data and show meaningful empty states.

## Responsive and accessible behavior

At 768px, desktop navigation and two-column practice layouts can appear where content fits. At 1024px, the hero becomes two columns. At 1280px, the practice cards show four across. On narrow screens, place previews below the copy and give full-width actions room to wrap. Preserve at least 44px primary touch targets, visible keyboard focus, and readable contrast across light, dark and gradient surfaces. Keep transition durations near 150–200ms and honor reduced motion. Audio, microphone and timer illustrations should be visibly illustrative and remain outside the tab order.

Implement these patterns with the semantic tokens in `apps/web/src/design-tokens.css` and their Tailwind mappings in `apps/web/src/index.css`. Follow `.agents/rules/ui.md` for component composition and the page migration rule.
