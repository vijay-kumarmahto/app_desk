# AppDesk | High-level design

**26 December 2026 · Proposed Linux desktop architecture**  
Functional scope · Software requirements revision 19 and AppDesk UI/UX design 1.0

## 1. System architecture

AppDesk is a local modular monolith for discovering, installing, inspecting and updating Linux software. Explore groups available offers by application. Installed preserves every distinct installation. Updates operates on exact installations selected by the user. Storage analysis and duplicate detection are available from Installed through the application menu.

The desktop process runs as the signed-in user. Native package systems remain authoritative for the packages they manage. AppDesk stores local projections, preferences and operation records. It requires no hosted backend, permanent privileged AppDesk service or third-party graphical software store.

### Architecture overview

```mermaid
flowchart TD
    UI["Presentation Layer"]

    UI --> EXP["Explore"]
    UI --> INS["Installed"]
    UI --> UPD["Updates"]

    EXP --> APP["Application Layer"]
    INS --> APP
    UPD --> APP

    APP --> DOM["Domain Layer"]
    APP --> READ["Query Services"]
    APP --> WRITE["Transaction Coordinator"]

    WRITE --> SAFE["Safety and Policy Engine"]
    SAFE --> PLAN["Operation Planner"]

    READ --> REG["Capability Registry"]
    PLAN --> REG

    ENV["Environment Detection"] --> REG

    REG --> APT["APT Providers"]
    REG --> SNAP["Snap Providers"]
    REG --> FLAT["Flatpak Providers"]
    REG --> LOCAL["Local Software Providers"]

    APT --> OS["Linux Operating System"]
    SNAP --> OS
    FLAT --> OS
    LOCAL --> OS

    APP --> DB["SQLite"]
```

### Component ownership

| Layer | Owns | Dependency boundary |
|---|---|---|
| Presentation | Shared header, three workspaces, details, dialogs, progress and accessibility | Sends typed requests through application interfaces. Never constructs commands. |
| Application | Queries, selection, installation, maintenance, updates and recovery | Coordinates domain rules and injected capability interfaces. |
| Domain | Identity, evidence quality, eligibility, protection and ownership | Pure rules independent of desktop toolkit, storage and operating system APIs. |
| Infrastructure | Environment detection, native bindings, file and process access, local persistence | Supplies concrete implementations for the interfaces owned by the application. |

### Execution model

The proposed runtime uses Python, GTK4 and Libadwaita. The UI event loop owns widgets. Bounded workers perform discovery, indexing and transaction observation. Isolate unstable native probes in a separate process when necessary. Use explicit constructor injection at startup. Development and test tools are excluded from runtime requirements.

## 2. Runtime dependencies and startup

**AppDesk can start with zero package management backends.** Its core requires a supported Linux graphical session and the runtime libraries supplied or declared by its distribution package. Optional integrations load independently. A missing integration affects only the capabilities that rely on it.

| Integration | Required for | Behavior if unavailable |
|---|---|---|
| snapd | Live Snap inventory and native Snap transactions through a reachable, compatible API | Disable live Snap management. Mark cached records stale. |
| Flatpak | Native Flatpak operations through a supported library or command binding with access to the target installation | Disable actions for inaccessible installations. A catalog can remain available independently. |
| APT | APT repository queries, dependency resolution and supported APT transactions through a compatible interface | Retain dpkg inventory when readable. Withhold APT planning and execution without a working backend. |
| dpkg | Reading installed Debian package state through a compatible database reader, and applying Debian package changes through the native package stack | Treat Debian inventory as unverified when its database is unavailable. Disable writes that depend on it. |

**Packaging rule.** The package format used to distribute AppDesk has its own prerequisites. A Snap build needs snapd to run, a Flatpak build needs the Flatpak runtime environment, and a DEB is installed through Debian packaging tools. A native build distributed for another Linux family can run without any of those four integrations. Packaging must declare its own required dependencies and keep unrelated providers optional.

**Startup sequence.** Initialize the interface and empty capability registry, load local state if accessible, identify the execution environment and probe eligible bindings in the background. Publish results incrementally. Start reconciliation for interrupted changes before accepting overlapping writes. Settings exposes source availability, reasons and a retry action. Missing integrations never trigger automatic software installation or repository changes.

### Cold-start decision table

Each row assumes the indicated conditions. Independent sources can still contribute results.

| Host condition | What AppDesk may show | What AppDesk must withhold |
|---|---|---|
| Healthy dpkg and APT, no Snap or Flatpak backend | Native inventory from dpkg and available offers from usable APT indexes | Snap and Flatpak actions. Native writes still require a safe transaction path. |
| No apt executable, readable dpkg database and compatible reader | Installed package states, including broken packages, with available metadata | APT changes without a separately proven resolver and writer. |
| No snap command, reachable compatible snapd API | Snap inventory through the API. Evaluate refresh and install independently. | Any operation denied by daemon policy. The CLI is optional for an API adapter. |
| Snap command present, daemon unreachable | Last-known Snap rows marked stale and a retry reason | Live Snap results or changes. A timeout cannot prove absence. |
| No flatpak command, compatible library and accessible installation | Library-backed reads where tested. Probe each user and named system installation. | Access to invisible installations. If both library and CLI are missing, no native Flatpak operation. |
| Flatpak installed, no configured remotes | Local deployments and available local details | Remote offers or updates with no resolvable origin. Never silently add Flathub. |
| No supported package backend, some launchers or user-selected files | A separate list of local candidates. Open only a trusted, uniquely resolved target. Show instructions for supported sources. | Package ownership, update eligibility, reset, removal or installation inferred from a filename. |
| No providers, catalog, local evidence or cache | Functional tabs, settings and source diagnostics. Explore says “No catalog connected”, Installed says “No inventory source available”, Updates says “Updates could not be checked”. | Fake recommendations, “0 installed”, “Up to date”, automatic installation of package managers or privileged scans. |
| Sandboxed build sees its runtime but cannot see the host | Explicitly identify the visible environment. Show host capabilities as inaccessible or unknown. | Treating sandbox packages as host packages or bypassing confinement. |
| Independent trusted catalog available, corresponding installer absent | Browse-only offers with a reason and setup guidance | Install button until a compatible target, trust policy and writer are verified. |

## 3. Runtime design and dependency rules

```mermaid
flowchart TD
  U["Desktop UI"] --> Q["Read use cases"]
  U --> W["Change use cases"]
  Q --> S["Read models and coverage"]
  Q --> E["Evidence readers"]
  W --> P["Policy and plan review"]
  P --> T["Journal and transaction coordinator"]
  T --> X["Bound executor and observer"]
  X --> N["Native services or verified local resources"]
  E --> N
  B["Startup probes"] --> R["Capability snapshot"]
  R --> Q
  R --> W
  T --> S
```

The diagram shows runtime flow. Source code dependencies point inward. Presentation calls application use cases. Application depends on domain rules and small ports it owns. Infrastructure implements those ports. Only the startup composition root imports concrete adapters. A capability snapshot is read-only data, never a global service locator.

### How an adapter becomes usable

1. **Bootstrap.** Initialize settings and an empty registry before importing optional bindings. Load trusted, packaged descriptors independently. Missing libraries disable only their binding. Contain incompatible native probes in a worker process when a crash could bring down the GUI.
2. **Identify the target.** Establish host, container or sandbox visibility, current user, installation root and accessible databases. OS release information selects hints only. Resolve tools from trusted locations. Never infer permission or host identity from PATH.
3. **Probe without mutation.** Test a supported read interface, API compatibility, database accessibility, catalog configuration and authorization prerequisites separately. Bound probe duration. No automatic repository configuration, privilege escalation or package installation. Avoid activating optional services just to populate a settings screen where passive detection suffices.
4. **Publish an immutable snapshot.** Each record carries environment, provider, scope, operation, binding ID, evidence, reason, observation time and generation. Distinguish absence, permission denial, temporary failure, unsupported version and unknown. Track freshness and authorization separately. A stale read is evidence for display only.
5. **Resolve per request.** Intersect the capability with current target evidence, protection policy and requested effects. A read can succeed while a write is blocked. If multiple interfaces expose the same database, use one proven executor. Never retry through another writer after an ambiguous submission.
6. **Invalidate.** Re-probe affected capabilities after configuration or session changes, service loss, manual retry or expiry. Cancel obsolete reads. Freeze or invalidate pending plans on generation changes. Continue observing submitted transactions through their original provider.

**Example composition.** A Debian adapter can assemble a dpkg inventory reader, AppStream metadata reader, APT resolver and a separately authorized transaction executor. If the executor is missing, the other three remain useful. PackageKit may be an alternative binding to the same underlying database. It does not create a second installation or an independent write lock.

### SOLID rules and enforceable review checks

| Principle | Boundary | Reject a change when… |
|---|---|---|
| Single responsibility | Separate detection, inventory, planning, execution, observation, presentation and policy. | An inventory reader requests privileges, changes state or constructs UI controls. |
| Open/closed | Add a provider through its descriptor, ports, bindings and contract fixtures. | A new implementation of an existing operation adds provider-name branches to shared workflows. A genuinely new operation may require a new use case and UI. |
| Liskov substitution | All implementations of a port obey the same result, scope, cancellation and error semantics. | A reader returns empty success on denial, or a targeted updater substitutes a system upgrade. |
| Interface segregation | Separate inventory, offer search, plan, apply, observe, cancel, launch and data location contracts. | A read-only adapter must implement dummy writes or raise unsupported-method exceptions during normal dispatch. |
| Dependency inversion | Inject narrow ports at construction. Keep domain rules pure and testable with fixtures. | Domain imports GTK4, Libadwaita, SQLite, subprocess or a provider library, or a use case discovers concrete adapters itself. |

**Build checks.** Enforce the import graph in CI, run shared contract suites for each declared capability, and test a synthetic read-only provider without touching core workflows. Require source-specific integration tests in disposable environments before enabling each writer. SOLID compliance must be demonstrated by the implementation.

### Minimum contract semantics

| Contract | Required output or invariant |
|---|---|
| Probe | Capability facts and observation time. Distinguish unavailable from an unanswered probe. |
| Read | Records, coverage partition, generation, cursor, completion and diagnostics. An empty page alone never closes a scan. |
| Plan | Immutable targets, trusted origin, dependency delta, known side effects, affected resources, preconditions, expiry and guarantees the backend can actually enforce. |
| Apply | Bound to an approved plan. Return rejection before submission, a native receipt, a terminal outcome or an explicitly uncertain submission. |
| Observe | Report native progress and postconditions independently. Distinguish staged, active, failed, cancelled and unknown. |
| Cancel | Optional. A request to cancel is separate from confirmation that work stopped. |

These are internal interfaces inside one desktop application. No network microservices, general plugin marketplace or generic privileged command runner are required.


## 4. Identity and data ownership

| Object | Identity and essential fields | Authority |
|---|---|---|
| Application | Internal group ID, vetted AppStream or upstream IDs, aliases, match evidence | Metadata and curated mappings. Used for browsing and comparison. |
| Offer | Provider, repository or remote, native ID, architecture, branch or channel, candidate version, eligible scopes | Current catalog. A local file is a distinct input with a verified fingerprint. |
| Installation | Environment ID, provider, installation root or scope owner, native instance key, architecture and parallel-install slot where applicable | Native inventory. Retain origin, version, revision, type, protection and verification as observed facts. |
| Update candidate | Installation ID, observed version, proposed version, source and check generation | Provider update query. Invalidated when the installed copy changes. |
| Action plan | Operation ID, exact targets, observed state, dependency effects, data effects, authorization needs and expiry | Fresh provider plan plus domain policy. Material changes invalidate consent. |
| Storage evidence | Resource ID, owner set, category, byte count, measurement method and timestamp | Provider accounting or verified filesystem observation. Unknown is distinct from zero. |

**Identity examples**

- APT/dpkg uses the package database root, binary package name and architecture. A locally installed DEB can appear in that same database. Record the local origin when known and avoid creating another installed row.
- Snap uses the full instance name, including a parallel instance key. A refresh changes its revision. A retained inactive revision is not automatically another user-facing installation.
- Flatpak uses the named installation plus the full application or runtime ref, including architecture and branch. Record the remote as origin. Two installations can share a data directory even when their package scopes differ.
- A portable file needs verified file identity and location. A launcher alone is evidence of a possible installation. Replacing the file invalidates a pending operation.

Version is ordinarily mutable. Include a version in the instance key only when the provider permits independent side-by-side versions. Never dispatch an action by display name, row position or duplicate group ID.

**Worked example.** A user has an editor from APT, plus user and system Flatpak copies on the same branch. Explore groups verified offers into one card. Installed lists three rows. Selecting the user Flatpak update leaves the other two untouched. If the two Flatpaks use the same profile, AppDesk blocks a reset scoped to one copy and explains the shared path. Removing one package can still proceed with data retained if the native plan is safe.

## 5. Source capabilities and adaptation

At install time, distribution packaging supplies compatible dependencies and any required OS policy files. On launch and explicit refresh, probe installed services, supported API versions, accessible roots, configured remotes, session permissions and sandbox restrictions. Detect capabilities independently of distribution name. Re-probe after a service or permission change.

An adapter implements only the contracts it can honor. CatalogProvider, InventoryProvider and UpdateProvider supply reads. Installer, Updater and Uninstaller plan and execute changes. Launcher, ProcessProvider, DataLocator, PermissionProvider and StorageProvider supply optional capabilities. Each advertised action also needs per-instance eligibility.

| Provider | Discovery and identity | Source-specific behavior and limits |
|---|---|---|
| APT / dpkg | Repository indexes, AppStream and dpkg inventory | Use a native resolver to preview dependency effects and protect essential components. Prefer a supported transaction service. A [simulation](https://manpages.ubuntu.com/manpages/jammy/man8/apt-get.8.html) is a preview, never proof that state stayed unchanged. |
| Snap | Store metadata and local snapd inventory | Submit a targeted install, refresh or removal through snapd. Observe change status, channel, confinement and any retention effects. Reconcile independent automatic refreshes. |
| Flatpak | Enumerate installations, remotes, refs and runtimes | Use a transaction bound to the chosen installation and ref. Review related runtimes. Inspect effective permissions and overrides where exposed. |
| RPM / DNF, other RPM managers, Pacman | Native database plus distribution-specific repositories | Separate package format from transaction manager. Choose one writer per database. Disable selected updates if the manager requires a wider upgrade than the reviewed scope. |
| Local DEB or RPM | User-selected artifact and compatible manager | Verify format, architecture, provenance and dependency plan. Route through the native installer. Future updates require a verified matching source. |
| AppImage, standalone software and archives | User-selected files, known locations, launchers and installation manifests | Offer only verified actions. An extracted directory without ownership evidence stays a candidate. Never infer a removal root from an executable path. |
| Web apps and PWAs | Browser profile and app registration | Delegate to a supported browser integration. Never clear an entire browser profile to reset one web app. |

A capability may be available, unavailable, temporarily offline, blocked by policy or awaiting authorization. Return a human-readable reason. An offline store can coexist with valid local inventory. Unsupported providers remain visible in source settings with an explanation. There is no fallback to a different source during execution.

## 6. Screen behavior and read flows

### Explore

Keep the hamburger at far left, search beside it, the three main tabs centered and theme/settings on the right. Preserve each tab's query and filters separately. Reflow the header at narrow widths. Use accessible names, visible focus and keyboard alternatives to right-click.

1. Query enabled catalogs for All Sources or the chosen source. More Sources distinguishes searchable repositories from file and URL inputs.
2. Normalize results, group high-confidence app matches and join installation status. Keep ambiguous matches separate. Show available versions, publisher, origin, scope and permission information before source selection.
3. Show the app thumbnail first and verified release highlights on subsequent manual slides. Reset on source change. Hide the carousel during search or category filtering. Omit unavailable highlights and advertising.
4. Build discovery sections from credible popularity data, common categories and optional local search history. Keep rankings source-specific when metrics differ. Use general suggestions when evidence is missing. Clearing history also clears derived recommendations.
5. Selecting Install creates a plan for the exact offer and scope. Show dependency, trust and permission changes before authorization. Confirm the resulting installation through a fresh inventory read.

### Installed

Read local inventory immediately and refresh providers independently. Include non-GUI components and both user and system scope. Combine search, type, source and scope filters. Sort by name, size or source, placing unknown sizes last. Clear Filters preserves the query.

A refresh searches the underlying provider again. For example, searching Java with APT selected must find a newly installed matching package absent from the cache. If a provider lacks targeted queries, enumerate it and apply the predicate locally. Update the query view only within the successful scope. Never discard unrelated records after a filtered scan or interpret a failed scan as removal.

The details drawer and context menu consume the same action list. Details add publisher, license, version, architecture, locations, dependencies, usage, protection and running state. Show permission evidence by category and distinguish requested, granted, denied and unknown. A sandbox declaration alone cannot prove current access.

### Updates

Check for Updates performs discovery only. Present current and candidate versions with source and scope. Keep Update Selected at the top and omit summary cards. Select All toggles eligible matching rows only. Show an indeterminate state for partial selection.

Preserve selections outside a filter and explicitly disclose them, for example **5 selected · 2 hidden**. Offer a way to review or clear hidden choices. Before execution, show every selected target and dependency effect. Freeze the reviewed set. A changed candidate requires fresh review. After an incomplete check, show which sources failed and retain their stale rows as unavailable for execution.

### Advanced tools

Storage Analysis and Duplicate Applications open from the hamburger menu as Installed subviews. Restore the saved query, filters, selection and scroll position on return. Run expensive measurements on demand. The default Installed screen has no storage dashboard.

## 7. Changes, authorization and recovery

All entry points use the same coordinator. The coordinator owns consent and sequencing. The bound planner, executor and observer supply native behavior.

```mermaid
flowchart TD
  A["Resolve exact target and capability"] --> B{"Safe plan available?"}
  B -->|No| X["Block and explain"]
  B -->|Yes| C["Review targets and consequences"]
  C -->|Declined| Y["Cancel before submission"]
  C -->|Accepted| D["Reserve resources and request OS authorization if needed"]
  D -->|Denied| X
  D -->|Ready| E{"State still matches plan?"}
  E -->|Changed| F["Release and rebuild plan"]
  F --> B
  E -->|Yes| G["Submit native operation and track progress"]
  G --> H["Reconcile effects or mark unresolved"]
```

**Privilege boundary.** The GUI runs as the signed-in user. Prefer native services with OS authorization such as [polkit](https://polkit.pages.freedesktop.org/polkit/polkit.8.html). When a required operation lacks a suitable service, use a narrowly scoped, on-demand helper only after its interface is reviewed. It validates the caller, action, targets and dependency closure independently. It accepts no arbitrary shell strings or caller-defined privileged deletion roots. AppDesk never collects passwords or stores authorization tokens. An unavailable safe execution path disables the action.

**Concurrency.** Serialize writes against the same native database or service. Reserve overlapping data roots and process identities for maintenance. Acquire reservations in a stable order and release them on every exit. Respect external locks and revalidate under the provider's transaction boundary where supported. If the backend cannot constrain a change to reviewed effects, block that operation. Avoid holding native locks while waiting for a review dialog.

| Action | Required checks and outcome |
|---|---|
| Open | Resolve the selected copy's trusted launcher, ref or verified executable. If a generic launcher could open another copy, disable Open and explain why. |
| Clear Cache | Resolve exclusive cache roots through the source or app-specific locator. Exclude configuration, documents and shared paths. Measure before and after, reporting unknown recovery if the difference cannot be verified. |
| Reset | Explain permanent local effects and require confirmation. Verify the app is stopped where needed. Remove only verified, exclusive local state. Leave the package and remote accounts intact. |
| Force Stop | Warn about unsaved work. Recheck process identity, start time, user and exclusive association immediately before acting. Exclude protected and shared services. Refresh running state and disclose any survivors. |
| Uninstall | Check reverse dependencies, protected components and consequences. Require explicit confirmation. Default optional data removal to off. Revalidate any cleanup after verified package removal. Report retained data or cleanup failure independently. |
| Install or update | Verify provider, provenance, scope, current state, available space where known and dependency effects. Refuse silent source switches, unexpected removals or wider upgrades. Report restart needs separately. |

Treat catalog text, artwork, desktop entries, archives and paths as untrusted inputs. Sanitize displayed text, limit downloads and extraction, reject path traversal, and never execute metadata as code. For cleanup, use directory-relative operations with no symlink traversal, validate ownership at use time and reject changed roots or unexpected mounts. Unknown ownership blocks destructive actions. User consent cannot override protected-system policy.

### Batch outcomes and interruption handling

A user selects one APT package and one Flatpak. The APT resolver adds a required library. The review lists both chosen targets and the library separately. After approval the APT group succeeds, then the Flatpak remote becomes unavailable. The summary reports **one selected update succeeded, one failed** and lists the library under related changes. Refresh both providers. Retry creates a fresh plan only for a confirmed failed target after reconciliation.

There is no atomic transaction across package managers. Do not undo a completed group automatically. Skip dependent work if its prerequisite fails. Stop starting new groups after cancellation. A submitted job remains in progress until the provider confirms cancellation or completion.

Record initiation, waiting for authorization, downloading and applying when observable. Use indeterminate progress for missing percentages. Persist success, partial success, failure, skipped or cancelled per target, plus any restart flag. When the result is unknown, show **Needs verification**. On restart, query the native transaction ID or re-read the target. Never automatically replay an interrupted change. Keep progress and outcomes accessible in Activity even after a toast disappears.

### Transaction protocol and limits of consent

| Durable phase | Rule on interruption |
|---|---|
| Reviewed | Approval binds action, subject, environment, target IDs, source, dependency effects and expiry. Expired or changed plans return to review. |
| Dispatch pending | Persist this phase before the native call. A crash here could mean the call ran. Look up a correlation token when supported. Never assume the operation was unsent. |
| Accepted | Store the native transaction handle. Reconnect to the original provider and observe until a terminal result or a documented uncertainty. |
| Reconciling | Compare expected and actual versions, remaining files and activation state. Matching state alone does not prove AppDesk caused the change. |
| Closed or unresolved | Record verified success, partial outcome, failure, cancellation, or unresolved status. Keep overlapping writes blocked until unresolved effects are reconciled or explicitly investigated. |

Native managers can change state independently. Exactly-once delivery across SQLite and an external service cannot be guaranteed. A local operation ID suppresses duplicate clicks, but native idempotency requires backend support. Scope reservations across AppDesk windows using one user-session coordinator. Rely on native locks or a trusted system-side arbiter for cross-user writes. A per-user lock cannot protect a system database from other sessions.

**Protection boundary.** An approved dependency plan constrains package identities and declared effects. It cannot guarantee the behavior of arbitrary package scripts. Require trusted package origins and native verification, explain the remaining trust decision, and decline unsupported untrusted installs. A package plan does not authorize unrelated data deletion. A privileged helper must independently resolve facts from trusted sources and may never trust the UI's cached safety verdict.

**Irreversible local changes.** Check directory handles and ownership during traversal, reject unexpected mounts and avoid following links. If the required protection cannot be established, disable the operation. If an app can recreate files during a reset, require enforceable quiescence or withhold a guaranteed reset. Track category-level outcomes and never promise rollback of already deleted data.

## 8. Storage and duplicate analysis

**Accounting rule.** Count a resource once within each reported total. Keep installed payload, application data, cache, configuration and shared dependencies in distinct buckets. Exclude cache and configuration subtrees from broader data scans. Classify retained data separately after uninstall.

- Prefer native shared-object accounting. For filesystem scans use allocated bytes and deduplicate hard links by device and inode during the scan. Inode matching cannot establish unique physical usage for reflinks, snapshots or compressed stores. Mark estimates and avoid mixing incompatible measures into a verified total.
- When ownership overlaps, show a shared bucket. If a runtime also appears as an inventory row, reference the same resource in totals. Report source and type breakdowns, largest consumers, measurement time, coverage and potentially recoverable cache. Partial scans show known bytes and missing coverage.
- Match duplicates using stable upstream identifiers or reviewed mappings. Similar names or icons produce possible matches only. Compare source, version, scope, running state and storage for each copy. Explain any extra copies shown outside the active filters. Never preselect a removal.
- Keep group footprint separate from expected savings. Two copies with 120 MiB and 90 MiB exclusive usage plus one shared 50 MiB runtime occupy 260 MiB together. Removing the first copy does not imply the runtime will be freed. Report actual recovery only after remeasurement.

## 9. Persistence, deployment and operating limits

| Local state | Lifetime and invalidation |
|---|---|
| Catalog and artwork | Per-user bounded cache keyed by source, locale and offer. Invalidate on metadata or remote change. Show freshness offline. |
| Inventory, updates and measurements | Rebuildable snapshots by provider and generation. Invalidate affected records after changes. Reject late results from superseded queries. |
| Preferences and search history | User-private local settings with history disable and clear controls. Personalization stays local. Explicit online searches may send the current query to the chosen catalog. |
| Operation journal | Store minimal operation IDs, native references, timestamps, target IDs, phase and sanitized outcome. Commit intent before submission. Keep unresolved entries for reconciliation. Exclude passwords, raw command output and search history. |

Use separate cache and durable state locations so clearing a cache cannot erase recovery records. Version SQLite schemas and use transactional migrations. If durable intent cannot be recorded, preserve browsing and pause mutations. Refresh the visible screen progressively as workers finish. Isolate failures by source. Avoid scanning entire home directories at startup.

**Distribution plan.** Package the same core for multiple Linux distributions. Start validation with a native DEB build and APT, Snap and Flatpak on a compatible host. Add native RPM and other distribution builds with their respective adapters. Test sandboxed AppDesk packages separately. Access to host managers, processes and files must be demonstrated per format. Publish a capability matrix for each tested build. Do not promise equal host management from every sandbox.

**Proposed engineering targets.** The SRS leaves non-functional requirements open. For review, target a usable cached view within two seconds for 10,000 installed records and a filtered local result within 200 ms at the 95th percentile. Measure on a documented four-core, 8 GB RAM, SSD test host, separately from network and authorization time. These are proposed targets without benchmark results. Validate keyboard-only use, focus return, light and dark themes, narrow windows and high-DPI scaling before release.

### Scale envelope and failure isolation

- **Many providers.** Probe asynchronously with bounded concurrency and per-provider deadlines. Prioritize user requests over background work. Back off failing sources, expose manual retry and keep responsive providers available. A timeout after submission means observation failed, not that the native operation stopped.
- **Large catalogs.** Stream pages into indexed per-source projections. Use a virtualized list, stable keyset pagination and indexed search where available. Cache media separately under a byte limit. Avoid downloading every catalog on launch.
- **Consistency.** Scope records by environment, provider, installation root and scan generation. Publish a completed partition atomically. Retire a missing record only after an authoritative complete scan of its identity space or an explicit removal observation. A nonmatching search result leaves the underlying record intact.
- **Bulk actions.** Resolve filtered selections to a durable manifest of exact IDs and observed versions. Page through review and stream execution in provider-supported groups. If the source cannot provide a consistent snapshot, revalidate membership and disclose changes before review. Never execute against a live search predicate.
- **Large filesystems.** Scan only approved roots with limited I/O concurrency. Support cancellation and partial summaries. Avoid holding a database transaction across filesystem traversal or a network request.
- **Workload tests.** Repeat the 10,000-row baseline at 100,000 installed records, one million catalog offers, 20 simulated providers and one unresponsive source. Measure cold and warm behavior separately. These are stress scenarios, not proven limits. Scale by measurement before introducing additional services.
