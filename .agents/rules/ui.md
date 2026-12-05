# UI Rules — TEF Platform

## Component Library

Always use **shadcn/ui** as the primary component library.

- Never create custom primitives that duplicate what shadcn already provides.
- Extend shadcn components via `className` and `cva` variants — do not fork them.
- When a required component is not in shadcn, build it from Radix UI primitives
  following the same composition pattern shadcn uses.
- Import components from `@/components/ui/*`, never inline raw HTML equivalents.

---

## shadcn Sub-Primitives — Mandatory Usage

**Every shadcn component that exposes sub-primitives must be composed using
those sub-primitives.** Never recreate their structure with raw `<div>`,
`<h*>`, `<p>`, `<span>`, `<hr>`, `<button>`, or `<ul>/<li>` elements.
Customize appearance via `className`, not by replacing the primitive.

### Installed components and their required sub-primitives

| Component | Sub-primitives (use ALL that apply) |
|---|---|
| **Alert** | `Alert`, `AlertTitle`, `AlertDescription` |
| **Avatar** | `Avatar`, `AvatarImage`, `AvatarFallback`, `AvatarGroup`, `AvatarGroupCount`, `AvatarBadge` |
| **Badge** | `Badge` (with `badgeVariants`) |
| **Breadcrumb** | `Breadcrumb`, `BreadcrumbList`, `BreadcrumbItem`, `BreadcrumbLink`, `BreadcrumbPage`, `BreadcrumbSeparator`, `BreadcrumbEllipsis` |
| **Button** | `Button` (with `buttonVariants`) |
| **Card** | `Card`, `CardHeader`, `CardTitle`, `CardDescription`, `CardContent`, `CardFooter` |
| **Collapsible** | `Collapsible`, `CollapsibleTrigger`, `CollapsibleContent` |
| **Dialog** | `Dialog`, `DialogTrigger`, `DialogPortal`, `DialogOverlay`, `DialogContent`, `DialogHeader`, `DialogFooter`, `DialogTitle`, `DialogDescription`, `DialogClose` |
| **DropdownMenu** | `DropdownMenu`, `DropdownMenuTrigger`, `DropdownMenuContent`, `DropdownMenuGroup`, `DropdownMenuLabel`, `DropdownMenuItem`, `DropdownMenuCheckboxItem`, `DropdownMenuRadioGroup`, `DropdownMenuRadioItem`, `DropdownMenuSeparator`, `DropdownMenuShortcut`, `DropdownMenuSub`, `DropdownMenuSubTrigger`, `DropdownMenuSubContent` |
| **Input** | `Input` — never use raw `<input>` |
| **Progress** | `Progress` — never use raw `<progress>` |
| **Separator** | `Separator` — never use raw `<hr>` |
| **Sheet** | `Sheet`, `SheetTrigger`, `SheetClose`, `SheetContent`, `SheetHeader`, `SheetFooter`, `SheetTitle`, `SheetDescription` |
| **Sidebar** | `SidebarProvider`, `Sidebar`, `SidebarHeader`, `SidebarContent`, `SidebarFooter`, `SidebarGroup`, `SidebarGroupLabel`, `SidebarGroupAction`, `SidebarGroupContent`, `SidebarMenu`, `SidebarMenuItem`, `SidebarMenuButton`, `SidebarMenuAction`, `SidebarMenuBadge`, `SidebarMenuSkeleton`, `SidebarMenuSub`, `SidebarMenuSubItem`, `SidebarMenuSubButton`, `SidebarInput`, `SidebarInset`, `SidebarRail`, `SidebarSeparator`, `SidebarTrigger` |
| **Skeleton** | `Skeleton` — never use a styled empty `<div>` as a loading placeholder |
| **Tabs** | `Tabs`, `TabsList`, `TabsTrigger`, `TabsContent` |
| **Textarea** | `Textarea` — never use raw `<textarea>` |
| **Tooltip** | `TooltipProvider`, `Tooltip`, `TooltipTrigger`, `TooltipContent` |

### Composition rules

1. **Use every applicable sub-primitive.** For example, a Card with a title
   and body must use `Card` > `CardHeader` > `CardTitle` + `CardContent`,
   never `Card` > `<div>` > `<h3>` + `<div>`.
2. **Do not wrap content directly in the root component** when sub-primitives
   exist. Slot content into the correct child (`*Header` for titles,
   `*Content` for body, `*Footer` for actions, `*Title`/`*Description` for
   semantic text).
3. **Semantic mapping**: if there is a shadcn sub-primitive whose name matches
   the semantic role (title, description, header, footer, trigger, close,
   separator, label, item), use it — even if the raw HTML "works fine."
4. **Styling**: customize via `className` on the sub-primitive. Do not replace
   a sub-primitive with a raw element + custom classes.

### HTML → shadcn mapping (never use the left column)

| ❌ Raw HTML | ✅ Use instead |
|---|---|
| `<button>` | `Button` |
| `<input>` | `Input` |
| `<textarea>` | `Textarea` |
| `<hr>` | `Separator` |
| `<progress>` | `Progress` |
| `<img>` inside an avatar | `AvatarImage` + `AvatarFallback` |
| `<div>` as card header | `CardHeader` |
| `<h2>`/`<h3>` as card title | `CardTitle` |
| `<p>` as card description | `CardDescription` |
| `<div>` as card body | `CardContent` |
| `<div>` as card footer | `CardFooter` |
| `<div>` as dialog header/footer | `DialogHeader` / `DialogFooter` |
| `<h2>` as dialog title | `DialogTitle` |
| `<p>` as dialog description | `DialogDescription` |
| `<div>` as sheet header/footer | `SheetHeader` / `SheetFooter` |
| `<h2>` as sheet title | `SheetTitle` |
| `<p>` as sheet description | `SheetDescription` |
| `<div>` as tab panel | `TabsContent` |
| `<button>` as tab trigger | `TabsTrigger` |
| `<div>` as tooltip text | `TooltipContent` |
| `<span>` as badge | `Badge` |
| `<div className="animate-pulse ...">` | `Skeleton` |
| `<nav>` breadcrumb list | `BreadcrumbList` |
| `<li>` breadcrumb item | `BreadcrumbItem` |
| `<a>` breadcrumb link | `BreadcrumbLink` |
| Custom menu item `<div>` | `DropdownMenuItem` |
| Custom menu label `<span>` | `DropdownMenuLabel` |
| Custom menu separator `<hr>` | `DropdownMenuSeparator` |

---

## Design Language — design.md

**Before every UI task, read the references listed in the [UI design system
section of AGENTS.md](../../AGENTS.md#ui-design-system).** The repository-root
[design.md](../../design.md) defines the visual identity for all routes. The
guides in `docs/design-system/` extend it with UX patterns, component guidance,
accessibility, and verification. Do not load or apply `apple-ui-designer`, Apple
Human Interface Guidelines, or an unrelated visual design skill as the design source.

The shadcn composition requirements above remain binding. `design.md` controls
visual choices; it does not replace accessibility, authentication, exam timing,
or other engineering requirements in AGENTS.md.

### Migrate each page you touch

- **Whenever a route or screen is changed, migrate the whole page to `design.md`
  and the guides in `docs/design-system/` in the same change.** This applies to
  public, student, teacher, and admin pages, including feature work and fixes
  that touch a page's UI. Review the
  whole page for legacy styling, including empty, loading, error, and disabled
  states and any menus, dialogs, or sheets it owns.
- Replace page-specific legacy colors, typography, spacing, and shapes with
  shared tokens and the applicable shadcn components. Fix page-owned styling
  locally and reuse shared components for patterns shared by multiple pages.
  Keep route-specific treatments scoped to the pages they serve.
- Use the crimson and burgundy brand palette, neutral surfaces, and self-hosted
  Plus Jakarta Sans from `design.md`. Apply geometry to fit the surface, with
  pill actions on marketing pages and compact controls in workspaces. Respect
  the user's theme choice on application routes.
- Before reporting completion, open the migrated route in a browser and capture
  and inspect screenshots at narrow and wide widths. Use the [visual QA
  checklist](../../docs/design-system/VISUAL_QA_CHECKLIST.md) to verify relevant
  states, interactions, keyboard focus, contrast, and existing behavior. Report
  any checks that remain unverified.

### Content and interaction

- Use real server data for student progress, goals, allowances, and activity.
  Never fill an empty account with invented results or sample submissions.
- Keep estimated levels explicitly labeled as estimates. Show availability
  and credit costs before starting paid or automated activities.
- Keep primary actions clear, and use descriptive empty, loading, error, and
  disabled states. Do not add decorative controls that appear functional.
- Maintain keyboard access, visible focus, at least 44px primary touch targets,
  sufficient contrast, and reduced-motion support. Use responsive menus or
  sheets when appropriate to the task, not a mandatory iOS pattern.
- Do not change server-authoritative timers, saved work, ownership checks,
  booking transactions, or billing confirmation behavior for visual changes.

### Review checklist

1. Each touched page follows `design.md` and `docs/design-system/` across its visible states.
2. Components use every applicable shadcn sub-primitive.
3. Navigation, page headers, cards, forms, and overlays use consistent tokens.
4. Mobile layouts have no horizontal overflow; primary controls are reachable.
5. Focus, keyboard interaction, contrast, and reduced motion are verified.
6. Loading, empty, error, and unavailable states remain honest and actionable.
7. Student actions, saved answers, timers, access decisions, and payment costs
   retain their existing behavior.
