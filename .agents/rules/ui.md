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

**Read the repository-root `design.md` before every UI task. It is the sole
visual reference for landing pages, student pages, shared layouts, and future
UI changes.** It replaces the previous Apple/iOS direction. Do not load or
apply `apple-ui-designer`, Apple Human Interface Guidelines, or an unrelated
visual design skill as the design source.

The shadcn composition requirements above remain binding. `design.md` controls
visual choices; it does not replace accessibility, authentication, exam timing,
or other engineering requirements in AGENTS.md.

### Apply the documented system

- Use the documented purple primary action (#5645d4), navy (#0a1530) for
  feature emphasis, white workspace surfaces, and pastel sky/peach/mint/rose/
  lavender panels. Reserve purple backgrounds for actions and small accents.
- Use 8px rectangular buttons and inputs, 12px cards, thin hairline borders,
  and restrained shadows. Pill shapes are for tabs and badges.
- Follow the typography scale, editorial headings, spacing, and responsive
  behavior in `design.md`. Use Notion Sans when legally available; otherwise
  use the installed OFL-licensed Inter Variable package as the approved
  substitute. Self-host it through Fontsource; do not fetch an unlicensed font.
- Marketing uses the centered navy hero and workspace demonstration. Student
  workspaces use a light navigation sidebar, a clear contextual header, and
  readable task-focused content. Keep active exams free of marketing chrome.
- Reuse shared design tokens and components. Scope student overrides so teacher
  and admin workflows are not inadvertently restyled. Apply the same tokens to
  dialogs, menus, and sheets rendered in portals.
- The reference has no complete dark theme. Where a dark mode already exists,
  retain an accessible counterpart using its documented navy surfaces and
  preserve the user's theme choice.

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

1. Visual choices can be traced to `design.md`.
2. Components use every applicable shadcn sub-primitive.
3. Navigation, page headers, cards, forms, and overlays use consistent tokens.
4. Mobile layouts have no horizontal overflow; primary controls are reachable.
5. Focus, keyboard interaction, contrast, and reduced motion are verified.
6. Loading, empty, error, and unavailable states remain honest and actionable.
7. Student actions, saved answers, timers, access decisions, and payment costs
   retain their existing behavior.
