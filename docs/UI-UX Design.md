# AppDesk — UI/UX Design Document

| Document attribute | Value |
|---|---|
| Product | AppDesk — Universal Linux Application Manager |
| Document version | 1.0 |
| Status | Draft for design review and implementation |
| Date | 26 December 2026 |
| Design baseline | index.html, revision 1 |
| Related specification | Software requirements.md (SRS, features 1–18) |
| Platform | Linux desktop application; browser-based interaction prototype |
| Scope | User interface, navigation, visual language, workflows, safety feedback, responsiveness, accessibility and UX acceptance criteria |

> **Interpretation:** This document describes the approved-direction visual prototype as implemented in `index.html`. Statements under **Production requirements** or **Design gaps** are recommendations or SRS requirements not demonstrated fully by the prototype. The HTML uses dummy data and does not execute package managers, system commands, or genuine filesystem operations.

## 1. Product experience

### 1.1 Purpose

AppDesk provides a single graphical interface to discover, install, inspect, manage and update Linux software across different installation mechanisms. The interface should make the software identity and installation source clear without requiring users to learn each package manager's commands.

### 1.2 Design objectives

- **Simple:** Prioritize the three primary tasks — Explore, Installed and Updates.
- **Compact:** Maximize the available content area; eliminate duplicated page titles, summary cards on operational pages and unnecessary promotional elements.
- **Consistent:** Reuse the same header, search, filters, row actions, status tags, confirmation dialogs and information panels across modules.
- **Transparent:** Display the installation source, scope, version, protection status and relevant storage data.
- **Safe:** Require explicit confirmation for destructive operations and prevent changes to protected or unverified components.
- **Progressive disclosure:** Surface routine tasks first; place advanced tools in the hamburger menu and detailed metadata in a drawer.
- **Honest:** Distinguish unknown, estimated, unavailable and verified information; do not present demonstration values as real system measurements.

### 1.3 Intended users

| User group | Main needs |
|---|---|
| New Linux users | Discover software, install it from a suitable source, understand whether an app is installed and update it safely. |
| Everyday desktop users | Search installed software, open apps, recover cache space, manage updates and avoid accidental data loss. |
| Developers and power users | Inspect package identity, version, installation scope, dependencies, duplicate installations and storage consumption. |
| System-conscious users | Identify protected or unverified software and understand the consequences of maintenance actions. |

These are design assumptions, not user-research findings.

## 2. Information architecture

The primary navigation contains exactly three modules. Storage analysis and duplicate detection are advanced Installed subviews, not additional primary tabs.

```text
AppDesk
├── Shared header
│   ├── Hamburger menu
│   │   ├── Storage analysis → Installed subview
│   │   ├── Duplicate applications → Installed subview
│   │   ├── Install from file / URL
│   │   ├── Activity log
│   │   ├── About AppDesk
│   │   └── Reset demo data (prototype only)
│   ├── Context-aware search
│   ├── Explore
│   ├── Installed
│   ├── Updates [available update count]
│   ├── Theme toggle
│   └── Settings
├── Explore
│   ├── Source selection / local installation
│   ├── Thumbnail and release highlights carousel
│   ├── Popular / commonly used / recommended software
│   ├── Category browsing or search results
│   └── Application details → installation review
├── Installed
│   ├── Filters / sorting / refresh
│   ├── Software inventory
│   ├── Installation details
│   ├── Context / quick actions
│   ├── Storage analysis (via hamburger)
│   └── Duplicate applications (via hamburger)
└── Updates
    ├── Check for updates / Update selected
    ├── Filters / sorting
    ├── Selectable update list
    └── Review and operation feedback
```

### 2.1 Navigation behavior

| Event | Result in current prototype |
|---|---|
| Initial load | Explore, All Sources, no search; light appearance. |
| Click a primary tab | Switch module, reset search, shared filters, category and installed subview; close the details drawer. |
| Open Storage Analysis or Duplicate Applications | Switch to Installed and open the selected subview; Installed remains the active primary tab. |
| Click ← Installed | Return to the inventory; retain currently active search and filters. |
| Click application name/card/banner | Open details drawer corresponding to the current application or specific installed instance. |
| Press Escape | Close a popup first, otherwise close the details drawer. |
| Toggle light/dark | Repaint current interface without navigating. |

The Explore source and banner state can persist across ordinary tab switches because the prototype stores them separately from the shared filter state. The app does not implement browser route history.

**Production requirement:** Preserve useful per-module state where appropriate and make navigation predictable. Navigation must not silently cancel an active package operation.

## 3. Shared layout

### 3.1 Desktop header (sticky)

```text
┌─────────────────────────────────────────────────────────────────────────────────────────────┐
│ ☰  [ Search current module       × ]    Explore  Installed  Updates n                  ☾  ⚙ │
└─────────────────────────────────────────────────────────────────────────────────────────────┘
```

The above schematic represents a **single desktop row**: hamburger and expanding search at the far left, exactly centered primary navigation, and theme/settings at the far right. No AppDesk branding icon or repeated application title appears in the header.

| Element | Placement and behavior |
|---|---|
| Hamburger | Leftmost control; opens an anchored menu below the trigger. |
| Search | Immediately right of hamburger; expands through remaining left header area up to navigation. |
| Primary navigation | Centered independently of unequal left/right contents; active item has pale accent surface and accent text. |
| Updates count | Small inline badge showing all available updates, not only filtered updates. |
| Theme | Right toolbar; moon/sun glyph signals appearance switching. |
| Settings | Right end; opens preferences dialog. |

The header uses a three-column grid (`1fr auto 1fr`), 12 px inter-column gap, 10 px vertical and 24 px horizontal padding; the left group has a 10 px gap. Use a search input with a search symbol and explicit clear control.

### 3.2 Main content

- The main content is centered, max width 1350 px including padding.
- Standard desktop padding: 18 px top, 36 px sides and 60 px bottom.
- Explore, Installed and Updates must not repeat their tab names as large page headings or use a redundant explanatory subtitle.
- Meaningful content headings (e.g. Popular applications, Storage breakdown) remain for organization.
- Secondary screens display a compact back action and subview name.
- Keep source controls and operational actions near the top; list data should be immediately visible.

### 3.3 Overlay hierarchy

| Layer | Prototype z-index | Design role |
|---|---:|---|
| Sticky header | 10 | Persistent navigation |
| Details drawer and scrim | 30 | Inspect one app or installation |
| Context/hamburger menu | 45 | Quick choices |
| Confirmation dialog and scrim | 50 | Review or confirm an operation |
| Toast | 70 | Immediate status feedback |

## 4. Visual design system

Use the following exact prototype theme values as the baseline for the native GUI. Map them to semantic theme tokens rather than hardcoding independent colors throughout the code.

### 4.1 Color tokens

| Semantic token | Light | Dark | Usage |
|---|---|---|---|
| Page background | `#F6F7FA` | `#141820` | Main canvas |
| Surface | `#FFFFFF` | `#202631` | Header, cards, tables, dialogs |
| Secondary surface | `#F2F4F8` | `#2A313E` | Search, table headings, tags, hover |
| Text | `#182333` | `#EDF0F6` | Primary content |
| Muted text | `#647185` | `#A5AFBF` | Secondary metadata |
| Border | `#E2E7EF` | `#364050` | Separators, outlines |
| Accent text | `#4357C8` | `#A0AAFF` | Active navigation, highlighted text |
| Accent surface | `#EEF0FF` | `#30385C` | Active navigation, selection |
| Success | `#167B58` | `#74DCB0` | Installed, running, updated states |
| Danger | `#C23D45` | `#FF9D9D` | Destructive action text |

Primary filled buttons use `#4357C8` with white text and `#3649B6` on hover in both themes. Warning tags are amber (prototype text `#A96A0A`, translucent amber background). A 3 px focus outline uses `#8293FF`. Validate contrast in both themes before production; warning text may require a different dark-theme value.

### 4.2 Typography

System UI sans-serif stack (system-ui, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif); map to the host Linux desktop's native readable font.

| Element | Size | Weight / treatment |
|---|---:|---|
| Base body and controls | 14 px | Line height 1.5; buttons 600 |
| Banner app title | 25 px | Strong, compact |
| Application detail title | 24 px | Strong |
| Section heading | 19 px | Strong, slight negative letter spacing |
| Secondary subview title | 17 px | Strong |
| Detail-group heading | 15 px | Strong |
| Application name | 14 px | 700; truncate with ellipsis if needed |
| Supporting metadata | 12 px | Muted |
| Filter labels / table headers / tags | 11 px | 650–700; headers uppercase |

Do not apply the obsolete 30 px page-title style to primary module views. Use actual headings only where they improve orientation or describe distinct content.

### 4.3 Spacing, shape and elevation

| Component | Value |
|---|---|
| Buttons / source pills | 8 px radius; default padding 9 × 14 px |
| Search | 9 px radius; padding 6 × 10 px |
| Standard card / table | 14 px radius; 1 px border |
| Filter panel | 12 px radius; 14 px padding |
| App card | 17 px padding; 12 px grid gap |
| Banner | 18 px radius; minimum desktop height 220 px |
| Modal | 16 px radius; 24 px padding; max width 480 px |
| Details drawer | 26 px padding; width min(600 px, viewport width) |
| Standard card shadow | 0 8 px 28 px, subtle low-opacity shadow |
| Section spacing | 21 px vertical margin; section heading gap 10 px |

Use low elevation rather than heavy shadows; border contrast defines surfaces. Button and icon hover states provide a clear response. The prototype uses an app-card lift of 2 px on hover (150 ms transition); this is optional for the native desktop implementation.

### 4.4 Iconography and artwork

- No AppDesk icon in the shared header.
- Individual software entries retain their own icon. Prototype icons are 45 × 45 px on cards, 38 × 38 px in inventory rows and 66 × 66 px in large detail headers.
- The prototype uses colored monograms / glyphs and an illustrative thumbnail. The production app should use verified application icons and authentic screenshots from authorized metadata.
- Prefer consistent, recognizable native icons for menu, search, close, settings, theme, refresh, operation state and navigation; provide accessible names.
- Do not use sponsored labels, advertisements, marketing CTAs or fabricated release claims in banners.

## 5. Explore — software discovery

### 5.1 Layout and content

```text
[All Sources] [APT] [Snap] [Flatpak] [More Sources ▾]     [+ Install from file / URL]

┌─────────────────────────────────────────────────────────────────────┐
│ [App icon] Application name            [Illustrative app thumbnail] │
│            Category · Version                                     │
│            Short factual description                       ‹   ›  │
│ ● ○                                                                 │
└─────────────────────────────────────────────────────────────────────┘

Popular applications                          Sample recommendations
[ App card ]   [ App card ]   [ App card ]   [ App card ]

Commonly used applications
[ App card ]   [ App card ]   [ App card ]   [ App card ]

Recommended for you / Recommended from recent searches
[ App card ]   [ App card ]   [ App card ]   [ App card ]

Browse categories
[Development] [Internet] [Multimedia] [Graphics] [Productivity] [All]
```

- Source bar is the first content row; no separate Explore page title.
- More Sources opens a selection dialog for DEB, RPM, Pacman, AppImage, Standalone, PWA, TAR.GZ, TAR.XZ, Other.
- The selected source is highlighted and limits the eligible software cards, recommendations and featured app.
- Install from file / URL is available at the end of the source bar and in the hamburger menu.

### 5.2 Banner carousel

| Banner | Content | Behavior |
|---|---|---|
| 1 — thumbnail | Application name, icon, category, version, neutral description and thumbnail. | Clicking banner opens application details. |
| 2 — release highlights | Same app identity, version and a short list of changes. | Clicking opens the same app details. |

The prototype switches manually between two banners using previous/next and dot controls; the default selected banner is the thumbnail. Both arrows toggle between the two slides. When the source changes, reset to banner 1. Hide the entire carousel while search/category filtering is active or no eligible app exists. Do not auto-rotate by default. In production, show only verified release information; hide/fallback gracefully when it is absent. The sample release text is explicitly illustrative.

### 5.3 Application cards

An application card represents a logical catalog application, not an installed instance. It displays app icon, name, category, brief description, number/name of available sources, and Install or Installed state. Card click opens detail. An Installed tag means at least one instance exists; other source options remain accessible in the drawer. Production should make this alternate-source availability discoverable.

### 5.4 Searching and recommendations

- Search filters available catalog applications within the active source and category.
- Matching is case-insensitive over available identity, name, description and category fields.
- Search/category results replace the discovery sections and show result count and Clear action.
- Clear resets query and category; the chosen source is retained.
- Recommendations use recent nonempty Explore searches recorded when the input changes commit (on change/blur); otherwise show general sample recommendations.
- Clearing history from Settings removes the recommendation history. No history is sent to a server in the prototype.
- Popular and commonly used sections are sample curated subsets, not measured popularity rankings. Production must use legitimate rankings or label data accordingly.

### 5.5 Installation journey

1. Select source/category or search for software.
2. Select a card/banner to inspect details, or click Install on an eligible card.
3. Review available installation sources and source-specific installed state.
4. Choose source and User/System scope in the install dialog.
5. Confirm Install or Cancel.
6. In the demo, add a distinct installed record and show source-specific success notification.
7. Installed inventory and catalog installed indicators reflect the new instance.

Local file/URL workflow: choose format, select a file or enter URL, then Preview install. A missing input is rejected. The prototype adds an **unverified candidate**; it never uploads, executes or installs the submitted content.

**Production requirements:** Validate file type and package identity, check source availability and compatibility, disclose dependencies, privileges, download/storage requirements and verification status; present progress and failure recovery. Do not treat user-provided URL or file as implicitly trusted.

## 6. Installed — software inventory

### 6.1 Layout

```text
                                                             [↻ Refresh]
[Installation source ▾] [Software type ▾] [Scope ▾] [Sort by ▾] [Clear filters]

15 of 15 components                               Sample discovery · system & user
┌──────────────────────────────────────────────────────────────────────────────┐
│ Application             Source   Scope    Storage   Status          Actions │
│ [icon] Application A     Snap     User     653 MB    ● Running          •••  │
│        Applications · version                                              │
│ [icon] Application A     DEB      System   498 MB    Stopped            •••  │
│ [icon] System component  APT      System   30 MB     Protected          •••  │
└──────────────────────────────────────────────────────────────────────────────┘
```

The rows and values above are illustrative. No aggregate storage dashboard, inventory count card, cache card, Storage Analysis button or Duplicate Apps button appears at the top of this primary view. The Storage **column** remains to support per-application inspection and sorting.

### 6.2 Filters and sorting

| Control | Options |
|---|---|
| Installation source | All Sources, APT, Snap, Flatpak, DEB, RPM, Pacman, AppImage, Standalone, PWA, TAR.GZ, TAR.XZ, Other |
| Software type | All Types, Applications, System packages, Libraries, Dependencies, Runtimes, Services, Drivers, Development tools |
| Scope | All Scopes, User, System |
| Sort by | Name A–Z (default), Name Z–A, Storage largest, Storage smallest, Source A–Z, Source Z–A |
| Clear filters | Restore filter/sort defaults without clearing the search query. |
| Refresh | Respect current query and filters; retain the criteria and sort state. |

Search and filter conditions combine with AND logic. The prototype Refresh reports the matching count and leaves the dummy inventory unchanged; actual discovery and partial results are production requirements.

### 6.3 Inventory row

| Column | Information |
|---|---|
| Application | Icon, display name, software type and installed version |
| Source | Installation method tag |
| Scope | User or System |
| Storage | Attributable total; demo MB/GB |
| Status | Protected, Unverified, Running or Stopped (precedence in that order) |
| Actions | Ellipsis quick-action menu |

Each installation is shown separately. Two packages with the same application name but different source must not be merged. A row click opens its own installed details. Right-click or ellipsis opens a contextual menu labeled with app name and source.

### 6.4 Application details drawer

Open a right-side drawer without losing the inventory context. Close using ×, Escape or click outside. A drawer is independently scrollable.

```text
┌──────────────────────────────────────────────────────┐
│ [Icon] Application name                        [×]  │
│        Software type · Version                       │
│ Short description                                   │
│ [Open] [Clear cache] [Reset] [Force stop] [Uninstall] │
│ ────────────────────────────────────────────────────│
│ Installation information                            │
│ Package ID                 Installed version        │
│ Source                     Scope                    │
│ Publisher / license        Architecture / date      │
│ Website                    Status / protection      │
│ ────────────────────────────────────────────────────│
│ Storage usage (estimated)                           │
│ Installed size             Application data         │
│ Cache                      Configuration            │
│ Total attributable         Shared dependencies      │
│ ────────────────────────────────────────────────────│
│ File locations / Dependencies / Permissions         │
└──────────────────────────────────────────────────────┘
```

Details group fields:

| Group | Content |
|---|---|
| Header | Icon, name, category/type, version, description |
| Installation information | Package identifier, version, source, scope, publisher, license, architecture, date, website, running status, verification, system protection |
| Storage | Installed software, app data, cache, configuration, attributable total, shared dependencies note |
| Locations | Installation, executable, app data, cache and configuration paths |
| Dependencies | Known dependencies/relationships; show unavailable if not discovered |
| Permissions | Filesystem, network, camera/microphone, location, device access and elevated privileges |

Use Unknown or Not verified when metadata is missing; do not equate unknown permission information with denied. The prototype does not retrieve real metadata or permission grants.

Explore details uses the same drawer shell, but shows source-specific Install buttons, available source type, available version and about metadata rather than installed maintenance actions.

### 6.5 Quick actions and eligibility

| Action | Visible when | Review and result in demo |
|---|---|---|
| Open | Verified, non-protected Application | No destructive confirmation; mark that instance running. |
| Clear cache | Verified, non-protected component with cache greater than zero | Display recoverable amount; confirm; set only cache to zero. |
| Reset | Verified, non-protected Application | Confirm permanent local data/settings/cache removal; stop instance and clear data/cache/config. |
| Force stop | Verified, non-protected running Application | Warn about unsaved work; confirm; mark instance stopped. |
| Uninstall | Verified, non-protected component | Confirm source-specific removal and optional removal of local app data/settings; remove record. |
| Details | Any discovered entry | Open drawer even when management actions are blocked. |

The same rules apply in the drawer and context menu. Protected and unverified components do not offer the above management actions. This eligibility is a simplified visual prototype rule; production must use source-specific capability and dependency checks, not simply a software type label.

**Safety requirements:** Always identify the precise instance and scope, prevent actions against protected/shared resources, show actual consequences and request genuine authorization only when required. Never infer that all files associated with a display name belong to one application. Successful notifications must correspond to actual operation results.

## 7. Advanced Installed tools

Access both tools **only through the hamburger menu**, then show Installed as active. Use a compact back button and descriptive subpage title. The existing query/filter controls remain available.

### 7.1 Storage analysis

```text
[← Installed] Storage analysis                              [↻ Refresh]
[Source ▾] [Type ▾] [Scope ▾] [Sort ▾] [Clear filters]

[ Matching components ] [ Attributable storage ] [ Recoverable cache ]

┌───────────────────── Storage breakdown ─────────────────────┐
│ Total attributable storage                     Estimated   │
│ [Software/runtime █████][Data ███][Cache ██][Config █]      │
│ Legend with category names + values                         │
└─────────────────────────────────────────────────────────────┘
[ By installation source: horizontal bars ] [ By software type: bars ]
Largest storage consumers
[ Reusable inventory table, largest first ]
```

- Summary cards are visible **only on this screen**.
- All calculations use the matching filtered inventory.
- Display software/runtime, app data, cache and configuration in a segmented horizontal bar. Color values: `#6075D6`, `#56B39E`, `#E3AD5B`, `#A28BC8`.
- Legends display both category and amount. Group by source and software type with labeled horizontal bars; next list largest consumers by total attributable storage.
- Selecting an inventory row opens that installation's details.
- An estimated/demo label is visible. Shared runtimes are separate entries in the sample data.

Production must distinguish logical size, actual occupied disk space, shared dependencies and recoverable bytes. A separate shared-dependencies total and verified/estimated/unavailable category state are needed as described by the SRS. Deduplicate based on actual file ownership/accounting, not sum of package sizes; do not claim the prototype verifies this.

### 7.2 Duplicate applications

```text
[← Installed] Duplicate apps                                [↻ Refresh]
[Source ▾] [Type ▾] [Scope ▾] [Sort ▾] [Clear filters]

Review confirmed matching identities. Nothing is removed automatically.

┌───────────────────────────────────────────────────────────┐
│ Firefox              Confirmed match · 2 installations   │
│ [individual instance: Snap / System / version / storage]   │
│ [individual instance: Flatpak / User / version / storage]  │
└───────────────────────────────────────────────────────────┘
```

- Group records that share a logical app identity and have more than one installed instance.
- Group header displays name, match label, instance count and combined attributable sample size.
- Individual rows retain source, scope, version, storage and status; use normal row detail and uninstall review.
- A group remains visible if any member matches current filters. The prototype shows the full group for comparison; explain this behavior rather than hiding nonmatching counterparts silently.
- No automatic removal. The user chooses which specific installation to remove through its regular action menu/drawer.

Production requires reliable identity matching across package managers, version/scope distinctions, uncertainty labels and a clearly explained storage calculation. A possible match must not be presented as a confirmed duplicate without sufficient evidence.

## 8. Updates — software maintenance

### 8.1 Layout

```text
                                       [↻ Check for updates] [Update selected (n)]
[Installation source ▾] [Software type ▾] [Scope ▾] [Sort by ▾] [Clear filters]

n matching updates                                 Updates preserve their original sources
┌──────────────────────────────────────────────────────────────────────────────┐
│ ☐  Application           Source   Version change       Scope     Action    │
│ ☐  [icon] Application A    Snap     1.0 → 1.1           User      [Update]  │
│ ☐  [icon] Application B    APT      2.0 → 2.1           System    [Update]  │
└──────────────────────────────────────────────────────────────────────────────┘
```

- No Updates page title/subtitle or aggregate statistics cards.
- Check for updates and primary Update selected button are aligned at the top right, above filters.
- No duplicate sticky/footer Update selected control at the bottom.
- Reuse Installed source/type/scope/sort filters and context-aware search.
- The table shows checkbox, application icon/name/type, source, installed version → available version, scope and individual Update button.

### 8.2 Selection rules

- A row can be selected individually when eligible.
- Header checkbox selects/deselects all eligible updates matching active criteria.
- Selection is stored by installation identity, not application name.
- Selections previously made outside current filters remain selected in the prototype; the top button count reflects all selected available entries.
- If nobody is selected, Update selected is disabled.
- A review dialog lists all actual selected instances, source and old/new version before confirming.
- Production should visibly indicate hidden selections, expose a way to clear all selected items and implement an indeterminate header checkbox.

### 8.3 Update journey

1. Click Check for updates to discover, not install, available updates. Demo feedback appears while checking sample sources.
2. Filter or search. Select one or several entries, or use individual Update.
3. Open Review updates dialog. Show exact apps, source, version change, dependency information and any required authorization.
4. Confirm Update or Cancel.
5. Demo marks operation loading, shows downloading/initiated toast; after the simulated delay, versions change to available versions, completed entries disappear from Updates, relevant selections clear, and the overall badge updates.
6. Installed inventory/details reflect updated versions; source and scope are retained.

**Production requirements:** Show explicit progress and per-item results; support awaiting authorization, download, installation, success, partial result, failure, skipped, cancelled and restart required. Prevent conflicting operations. Support appropriate retry and cancellation. Do not silently update unselected packages or switch source/scope.

## 9. Shared dialogs, settings and feedback

### 9.1 Dialog design

Dialogs are centered, max width 480 px, with clear title, concise consequence or instruction, relevant controls and bottom-aligned Cancel/primary action. Confirmation labels name the action (Install, Reset, Uninstall, Update), rather than ambiguous OK. The overlay dims the underlying view.

For destructive actions show affected installation and irreversible effect. Optional data removal during Uninstall starts unchecked. A production irreversible confirmation should use a danger-styled confirmation and safe default focus.

### 9.2 Settings and hamburger utilities

| Feature | Behavior |
|---|---|
| Theme switch | Light ↔ dark in session; accessible from shared header and Settings. |
| Clear search history | Removes local recommendation history; shows notification. |
| Supported sources note | Prototype lists sample detected sources (APT, Snap, Flatpak). |
| Activity log | Last 10 session notification messages in reverse chronological order. |
| About | Product identity and prototype scope. |
| Reset demo data | Confirm and restore sample inventory, selection/history and activity; return Explore. Prototype-only utility, exclude from production builds. |

### 9.3 State and notification system

| State | Current design / required behavior |
|---|---|
| Empty results | Centered neutral message such as No software matches your search or filters. Keep controls visible for recovery. |
| Installed / running | Green tag with explicit label, not color alone. |
| Stopped | Neutral tag. |
| Protected / unverified | Amber tag; show reason in details; block destructive actions. |
| Unknown metadata | Descriptive label (Unknown, Not verified, Not available). |
| Checking / updating | Demo loading flag and temporary toast; disable relevant action buttons. |
| Confirmation | Explain data loss, source, scope and dependency implications before any operation. |
| Success | Toast with actual action and affected installation; prototype says simulation. |
| Failure / partial / cancelled | Production: persistent actionable summary, clear cause, affected packages and retry only where safe. |
| Restart required | Production: distinguish app restart and system restart, provide safe restart guidance. |
| Unsupported source / operation | Production: explain unavailable capability without offering misleading actions. |

Toast appears bottom-right, auto-dismisses after 3.6 seconds and uses `aria-live="polite"` in the HTML. Important errors must not disappear without a way to recover or review them. Production activity records should contain timestamp, target and outcome while protecting personal information.

## 10. Responsive and accessibility requirements

### 10.1 Responsive layout baseline

| Width | Behavior |
|---|---|
| Above 1050 px | Single-row header with centered navigation; four Explore cards per row; storage grouping side by side; standard content padding. |
| 741–1050 px | Three Explore cards per row; reduced side padding; compact table columns; header remains centered. |
| Up to 740 px | Hamburger/search/theme/settings first row; centered primary navigation second row; banner stacks vertically; two cards per row; six categories wrap into three columns; summary and storage panel layouts stack; table scrolls horizontally; drawer can fill screen. |

Desktop is the primary target. Minimum practical window size and fractional DPI behavior require real visual tests. Small-screen horizontal scrolling in the prototype is intentional but should be tested for usability on Linux. At 740 px and below inventory/update tables have min-width 690/680 px respectively, not a hard viewport constraint.

### 10.2 Accessibility

The prototype already provides native buttons, labeled several inputs and navigation icons, visible focus outlines, keyboard Enter access for most catalog cards and banners, Escape dismissal, and polite live notification feedback.

**Requirements before production acceptance:**

- Support keyboard-only navigation throughout every screen, selectable row, source control, dialog and context menu (Tab/Shift+Tab, Enter/Space, Escape, appropriate arrow movement).
- Use actual semantic table/list row structures or native accessible equivalents; ensure installed rows and action menus have accessible focus targets.
- Announce current tab, active filter, selected/deselected update and menu expanded state programmatically.
- Trap focus in modal dialogs, restore focus to opener and supply associated labels/title; do not allow assistive technology to interact with dimmed background.
- Ensure visible focus, screen-reader names and logical reading order; provide sufficient clickable area for all icon controls.
- Validate text contrast against WCAG 2.2 AA design target (4.5:1 normal text, 3:1 large text), both themes. Do not use status colors alone.
- Accommodate text scaling, localized longer names, high contrast preferences and reduced motion.
- Provide accessible equivalents for graphical storage information (category names, numeric values and readable lists).

Accessibility conformance has not been certified or visually tested by this document.

## 11. UX acceptance criteria

These tests validate design intent independently from backend implementation. Prototype checks can use dummy data; production tests must use controlled package fixtures and real capabilities without endangering a live system.

| ID | Scenario | Expected outcome |
|---|---|---|
| UX-01 | Launch desktop layout | Hamburger far left, search beside it, primary tabs centered, theme/settings right; no header product icon or redundant module titles. |
| UX-02 | Search in each module | Results come only from current module; clear removes query; active source/filter rules apply. |
| UX-03 | Explore source selection | Active source highlighted; eligible cards/banner update; source changes reset carousel. |
| UX-04 | Navigate carousel | Thumbnail appears first, release highlights second; no advertisement; banner opens matching application. |
| UX-05 | Install from catalog | Source and scope selected; confirm/cancel works; specific installation appears after success. |
| UX-06 | Review installed entries | Instance identity, source, scope, version, storage, status and actions visible; duplicate names remain separate. |
| UX-07 | Filter + refresh inventory | Combined criteria apply and remain after refresh; no-match feedback shown when appropriate. |
| UX-08 | Open details/menu | Correct instance selected; metadata and supported actions are consistent in both routes. |
| UX-09 | Protected or unverified entry | Destructive actions blocked; detail inspection remains available; reason visible. |
| UX-10 | Clear cache/reset/force stop | Explain impact and confirm; affect only selected instance; cache clearing retains config/data. |
| UX-11 | Uninstall | Consent required; data removal option initially unchecked; only selected installation removed; cancel changes nothing. |
| UX-12 | Storage analysis | Available via hamburger; aggregate metrics not shown in main inventory; results reflect filters and documented accounting. |
| UX-13 | Duplicates | Available via hamburger; show individually comparable installations; no automatic uninstallation. |
| UX-14 | Updates page | No top statistics; Update selected appears at top above filters; count badge updates after successful operation. |
| UX-15 | Update select all | Select/deselect eligible matching rows; explain selections outside active filters; primary button count matches intended targets. |
| UX-16 | Check updates | Discover without installing; preserve search/filters/sorting; show results or failure. |
| UX-17 | Bulk / individual update | Review exact source and old/new version; update preserves source/scope; refresh both views after completion. |
| UX-18 | Theme/settings | Current content retained during theme change; history clearing works; both themes legible. |
| UX-19 | Empty/error/progress | Actionable feedback, no fake success, relevant controls appropriately enabled or disabled. |
| UX-20 | Keyboard / narrow windows | Usable tab order, focus management, drawer dismissal, overflow behavior and readable content. |
| UX-21 | Local install preview | Missing file/URL rejected; entered format and candidate visible; no unauthorized execution. |

## 12. SRS feature traceability

| SRS feature | UI specification | Prototype coverage / production gap |
|---|---|---|
| 1 Unified discovery | §6 Inventory | Simulated inventory; real source discovery needed. |
| 2 Launch | §6.5 Open | Running status toggled only. |
| 3 Cache cleanup | §6.5 Clear cache | Illustrative bytes; verified accounting needed. |
| 4 Reset | §6.5 Reset | Confirmation and state change; real ownership verification needed. |
| 5 Uninstall | §6.5 Uninstall | Instance removal and optional-data UI; real dependencies/auth needed. |
| 6 Details/storage/permissions | §6.4 | Drawer demonstrated; most real fields unavailable. |
| 7 Context menu | §6.3, §6.5 | Right-click/ellipsis demonstrated; keyboard navigation needed. |
| 8 Force stop | §6.5 | Simulated process state; real process ownership needed. |
| 9 Filters/sorting | §6.2 | Search, filters, sorting and defaults demonstrated. |
| 10 Refresh | §6.2 | Scope preserved; real rediscovery needed. |
| 11 Update filters/selection | §8 | Scoped select all; cross-filter selection disclosure needed. |
| 12 Check updates | §8.3 | Simulated check, not real discovery. |
| 13 Update management | §8.3 | Success path demonstrated; full progress/outcome/authorization needed. |
| 14 Source selection | §5.1, §5.5 | Source options present; capabilities and real repository metadata needed. |
| 15 Banners | §5.2 | Thumbnail/release slides demonstrated; authentic content needed. |
| 16 Recommendations | §5.4 | Sample data/local history; trustworthy popularity source needed. |
| 17 Storage analysis | §7.1 | Scoped totals/grouping; shared-size verification needed. |
| 18 Duplicate detection | §7.2 | Same-ID matching; reliable cross-source identity/uncertainty needed. |

## 13. Design gaps and recommended implementation decisions

| Priority | Issue observed in prototype | Recommendation |
|---|---|---|
| P0 — Safety | UI gating and dummy Boolean protection flags cannot safeguard actual package operations. | Enforce capability, ownership, dependency and authorization checks in the application/service layer before enabling and again before executing actions. |
| P0 — Updates | Selected updates can remain hidden by filters; header selection lacks indeterminate state and is not disabled during loading. | Clearly disclose hidden selections; disable selection during execution or lock the operation snapshot; review full target list. |
| P0 — Feedback | Demo operations mainly simulate success; transient toast cannot represent longer or failed package transactions. | Introduce operation state model, persistent progress/result summary, per-target outcomes and safe cancellation/retry. |
| P0 — Destructive UX | Destructive dialog confirmation uses ordinary primary button; action eligibility depends largely on type. | Make irreversible consequences unambiguous, use danger treatment, verify actual supported action and safe target. |
| P1 — Identity | Installed identifier is app plus source, so same-source identities across scope/version are not fully modeled. | Use source-specific package ID plus installation scope/instance identity and version where needed. |
| P1 — Metadata | Thumbnail, versions, release notes, recommendations and storage are sample data. | Connect verified metadata, never fabricate release/popularity information; label unavailable or estimated values. |
| P1 — Storage | Sample sums do not validate shared-file accounting; retained data after uninstall is not modeled. | Measure attributable and shared storage separately; accurately distinguish leftover data from installed packages. |
| P1 — Duplicates | Same-ID grouping treats all matches as confirmed and displays whole group despite filters. | Distinguish confirmed/possible matches; explain full-group compare behavior and exact combined storage. |
| P1 — Accessibility | Missing focus management, semantic rows, full keyboard/menu controls and validated contrast. | Address §10 before declaring accessibility compliance. |
| P2 — State | Session-only theme/history and navigation resets; activity log lacks timestamps. | Add local preference storage, privacy-controlled history and meaningful activity records. |
| P2 — Visual validation | No full browser/desktop rendering verification, real application icons or multi-DPI checks. | Validate screenshots at target window sizes, light/dark, long names, localization and native toolkit scaling. |

The design should remain a compact three-module application. Avoid creating a separate dashboard, permanent advanced-tool navigation or extra statistics cards unless user testing proves a need.

## 14. Handoff and change control

- Use this document and the SRS as the UI and functional implementation references; the actual prototype is the visual baseline.
- Implement components independently: shared header/search, source selector, carousel, catalog card, filter toolbar, inventory table, update table, details drawer, context menu, dialog, toast, and advanced storage/duplicate views.
- Keep UI state separate from package operation logic. Native GUI views should receive real data/capabilities from application-layer services, with one authoritative instance identity per action.
- Prototype-only labels, fake values, reset-demo action and mock artwork must not ship as real data.
- Verify every UX acceptance criterion, compare to the latest SRS, and record deviations before release.

### Source and validation note

This specification was derived from the supplied `index.html` revision 1 and the existing SRS feature structure. Wireframes are schematic, not captured screenshots. Styling values are taken from the effective prototype CSS; production recommendations are explicitly distinguished from observed behavior. The design has not been verified by browser rendering, native Linux toolkit testing, user research or an accessibility audit.
