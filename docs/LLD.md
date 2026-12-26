# AppDesk | Low-level design

**Revised design 1.2 · 27 December 2026 · Python / GTK4 / Libadwaita**

This document defines the objects, calls, state changes and acceptance cases for the 18 SRS features. A developer can start with a feature below and follow its application owner into the existing project tree. Names inside those files are proposed Python interfaces. No implementation or platform support is implied.

**Design basis** — Software requirements.md (revision 19) defines behavior. AppDesk-HLD.md (revision 3) defines authority, transaction and recovery boundaries. AppDesk-Project-Structure.md defines placement. AppDesk UI-UX Design.md (1.0) supplies interaction rules and UX acceptance IDs. The UI document supplies the detailed behavior of index.html because its text preview exposes only the shell. Demo data, simulated progress and demo reset are excluded.

## Architecture decision

Keep one unprivileged desktop application, the four existing layers and the existing project layout. Start with a single AppDesk change at a time, a bounded pool for reads and a small durable journal. The user can browse while a package manager works. Native providers remain responsible for their own locks, permissions and transaction guarantees.

### What changed after auditing 1.1

| Previous design cost | Decision for 1.2 | Trade-off or reason to revisit |
|---|---|---|
| Multiple scheduling lanes, priority rules and fixed queue budgets | Use Libadwaita's worker pool, coalesce repeated reads and run the active change on one background worker. | Measure input delay and stalled reads before adding scheduling policy.
| Per-resource reservations and reference counts | One session-wide change gate, shared by all AppDesk windows. | Independent changes wait. Revisit only if measured wait time warrants concurrent writers. |
| Shadow copies, overlays and removal tombstones | Collect one inventory result per partition, check its generation and publish it in one SQLite transaction. | Peak memory grows with the largest partition. Move to disk staging if measured memory requires it. |
| Temporary SQL selection tables | Keep selected keys and candidate facts in memory. Persist the exact approved targets once. | Unapproved selections end with the session. |
| Separate workflow engine and event history | Store one row per native step and its target results. Use one coordinator and the same recovery rules after restart. | Activity shows current and final states. Detailed progress is transient. |
| A separate interface for every method | Group methods that are always used together. Keep optional operations independently injectable. | Split an interface when an adapter would need a dummy method. |
| Generic dependency graph across providers | Let each native resolver order its own changes. Run independent provider groups sequentially. | Decline cross-manager dependencies that cannot be reviewed and enforced safely. |

**Safety retained.** A selected installation, a process and a filesystem resource each need their own evidence. User confirmation cannot override protection policy. If a provider cannot enforce a reviewed action, expose the reason and record a capability gap for that build. The twelve earlier risk scenarios remain in section 10.

The SRS leaves performance targets open. The design makes no percentage claim about complexity reduction. Its measurable changes are fewer persistent structures, one active mutation and no custom scheduler.

## Feature index

| Area | Jump to design |
|---|---|
| Shared | [Runtime](#runtime) · [Records](#records) · [Changes](#changes) · [Persistence](#persistence) |
| Explore | [14 Sources and installation](#f14) · [15 Banners](#f15) · [16 Recommendations](#f16) |
| Installed | [1 Discovery](#f01) · [9 Filtering](#f09) · [10 Refresh](#f10) · [6 Details](#f06) · [7 Quick actions](#f07) |
| Actions | [2 Open](#f02) · [8 Force stop](#f08) · [3 Clear cache](#f03) · [4 Reset](#f04) · [5 Uninstall](#f05) |
| Advanced | [17 Storage](#f17) · [18 Duplicates](#f18) |
| Updates | [12 Check](#f12) · [11 Selection](#f11) · [13 Apply](#f13) |
| Verification | [Acceptance and release gates](#verification) |

<a id="runtime"></a>
## 1. Runtime and shared UI

`__main__.py → bootstrap.main()` constructs a single user-session coordinator, repositories, provider factories, use cases and MainWindow. Paths below are relative to `src/appdesk/`. Feature owner paths are relative to `application/`. Domain objects are immutable values. Infrastructure implements the narrow protocols in `application/ports/`. Widgets receive services through constructors.

1. Construct the empty registry and display the shell before I/O. Open preferences and migrate state and cache independently. Read unfinished journal entries before enabling any change. A corrupt cache can be rebuilt. An unreadable journal puts changes on hold and offers diagnostics.
2. Detect environment, current user, host visibility, sandbox and accessible roots. Bind cached rows only to the matching environment and mark them stale until refreshed.
3. `CapabilityRegistry.resolve(snapshot, operation, partition) → Binding | Unavailable(reason)` chooses one tested binding per operation. Probe independently off the UI thread. Track probe time, access, availability, reason and generation. Reprobe on environment changes, source retry and before changing software.
4. `presentation/jobs.py` submits bounded worker jobs. A queued Libadwaita signal carries `(view, request_id, generation, result)`. The receiving slot ignores superseded requests and disposed views. Cancel previous reads cooperatively. Closing a drawer detaches its observer and leaves submitted work in Activity.

| Binding family | Independent decisions |
|---|---|
| Debian | Read dpkg even if APT is absent. Distinguish installed, broken and residual states. APT supplies offers, candidates and dependency plans. A local DEB shares the same database and writer lock. |
| Snap | Probe the local daemon API independently of CLI presence. Observe native change IDs, channels, confinement and retention. Recheck for independent refreshes. |
| Flatpak | Probe each named user/system installation, remote and ref. Local deployments remain visible without remotes. Never add a remote automatically. |
| RPM managers and Pacman | Bind inventory and resolver separately. Admit one writer per native database. Withhold selected changes when only a broader upgrade is possible. |
| Portable files, archives and web apps | Use verified manifests, desktop entries or browser registration within a profile. Record weak evidence as a candidate. No inferred ownership of a parent directory or browser profile. |

Missing optional imports disable only their binding. With no providers, preserve Settings and diagnostics. Show “No catalog connected”, “No inventory source available” or “Updates could not be checked” as appropriate. A completed empty read is a different state.

### Work scheduling

`presentation/jobs.py` uses one bounded Libadwaita read pool. Start with the toolkit default pool size and adjust from measurements. Keep only the latest pending request per view and partition. A repeated refresh replaces a waiting request. Allow one expensive storage scan at a time. Give providers deadlines and cooperative cancellation. Isolate a binding in a child process only if it can crash the GUI or cannot be interrupted safely. Mark a timed-out read incomplete. Retry is explicit.

Run the single active change and its observation on a background worker independent of the read pool. Workers own their native objects and database connections. Libadwaita slots apply immutable results on the UI thread. Closing a view detaches its progress display. For an in-flight native operation, allow safe detachment only after durable intent exists. Defer normal exit during irreversible local cleanup until a safe checkpoint. Never kill a package transaction to enforce a UI timeout.

### Window state and event handling

`MainWindow` owns `TabState(query, source, types, scope, sort, category, focus_key, scroll_anchor)` per tab. Explore starts on All Sources. Installed and Updates default to all filters and name ascending. A tab change saves the old state and restores the destination before issuing its query. Clear search changes only query. Clear Filters restores filters and sort while keeping query. A proposed 200 ms debounce applies only to typing. Enter dispatches immediately. Never send an Installed or Updates query to a catalog.

Keep hamburger and search left, the three tabs centered, theme and settings right. Omit the product icon and repeated page titles. Above 1050 px show four cards across, from 741–1050 show three, and at 740 or below wrap navigation onto row two, use two cards, stack the banner and allow horizontal table scrolling. Use the UI document’s palette and spacing tokens in `resources/styles/`.

`settings.py` applies light/dark changes without rebuilding models, persists the choice and shows live source diagnostics and history controls. Menu routes include Storage Analysis, Duplicate Applications, Activity and About. Advanced views save Installed state plus the invoking route. Back restores the original route, anchor and focus, falling back to the next surviving row. Activity shows timestamped recent events and all unfinished changes. Toast dismissal never discards results.

Use Tab and Shift+Tab between controls, arrows inside menus, Enter/Space to invoke, Shift+F10 for a row menu and Escape to close the top overlay. Trap focus only inside a modal, restore it to the invoker and default destructive dialogs to Cancel. Announce result counts and terminal states with accessible text. Use labels alongside color, including for uncertain results.

<a id="records"></a>
## 2. Value objects and ports

| Type and domain module | Fields and invariant |
|---|---|
| `Partition` · identity.py | environment, provider, root ID, scope owner. A user ID or named system root disambiguates equal scope labels. |
| `InstallKey` · identity.py | partition, native instance, architecture, parallel slot. Use a Flatpak ref including branch, a Snap instance or a Debian package plus architecture. Ordinary upgrades preserve the key. |
| `AppKey / OfferKey` · identity.py | AppKey groups vetted identities for display. OfferKey includes catalog, origin, native ID, arch, branch/channel and candidate version. Neither can replace an installed target. |
| `TargetStamp` · identity.py | InstallKey, provider lifecycle token where available, observed revision, origin and local incarnation counter. A key identifies a slot. Approval also binds its observed occupant. |
| `ArtifactRef` · identity.py | Verified content identity, provider namespace, trusted provenance, format, architecture and immutable staging reference. A URL or filename alone cannot identify content. |
| `Installation` · software.py | key, optional app key, name, version, revision, origin, format, type, scope, state, verification, observed generation. Keep provider and original input format separate. |
| `Candidate` · software.py | installation key, observed version/revision, proposed version/revision, origin, check generation, eligibility reason, restart hint. Native binding decides version ordering. |
| `Evidence[T]` · evidence.py | optional value, source, observed time, generation, confidence, freshness and missing reason. Verified zero requires positive evidence. |
| `ReadPage[T]` · evidence.py | partition, generation, predicate, snapshot token if available, records, next cursor, completion, coverage and diagnostics. Completion describes the requested scope. |
| `Decision` · capabilities.py | action, target, enabled, reason, evidence generation. Recompute on changed evidence. |
| `Plan` · operations.py | operation ID, actor, environment, action, exact targets, expected state, origin, required effects, optional data effects, affected resources, authorization needs, expiry and enforcement guarantees. |

Use canonical typed tuples for keys and a versioned, reversible encoding in SQLite. Normalize missing slot to a defined sentinel. Local candidates use a separate evidence ID until verified. A renamed display label never changes a native identity.

| Port module | Related contracts |
|---|---|
| discovery.py | `probe(env) → CapabilityFacts`, `inventory(scope,cursor) → ReadPage[Installation]`, `search(criteria,cursor) → ReadPage[Offer]`, `check(partition,cursor) → ReadPage[Candidate]` |
| desktop.py | `resolve_launch(key) → LaunchRoute`, `processes(key) → ProcessEvidence`, `locate(key,kinds) → OwnedRoots`, `measure(roots) → ResourceSet`, `permissions(key) → PermissionFacts`. Separate action ports launch, terminate and delete validated targets. |
| transactions.py | `plan(intent) → Plan or Block`, `apply(approved) → Rejected, Receipt, Terminal or Uncertain`, `observe(receipt) → Observation`, optional `cancel(receipt) → CancelRequestResult` |
| persistence.py | `publish(scope, generation, result)`, `save_review(plan)`, `advance(step, expected_phase, result)`, `load_unfinished()` and separate preference/history methods |

### Ownership of shared rules and SOLID checks

| Principle | Concrete design | Reject during review |
|---|---|---|
| Single responsibility | `operations/planning.py` assembles effects. Pure `domain/protection.py` decides whether effects are allowed. The coordinator only sequences calls. | A coordinator parses provider output or decides Debian package policy. |
| Open/closed | A built-in factory contributes a descriptor, supported ports, scope resolver and contract fixtures. Registry selection uses operation, environment, scope and guarantees. | Adding an existing capability requires a new provider branch in the UI or use case. |
| Liskov substitution | All readers distinguish empty, unavailable and incomplete. All targeted writers either enforce scope or decline before submission. | A binding replaces one selected update with a distribution upgrade. |
| Interface segregation | Group query and refresh on one inventory repository and the three journal methods on one journal. A reader can register alone. Cancellation is optional. | Dummy cancellation, cleanup or mutation methods on a read-only binding. |
| Dependency inversion | Constructor injection supplies ports, clock, ID source and repositories. `domain/` uses only pure values. `bootstrap.py` wires implementations. | GTK4 in domain, SQLite in application, or provider imports in presentation. |

`inventory.py` owns an immutable `QuerySpec` and shared filter semantics used by Updates and advanced views. `shared/filters.py` only translates control state. `capabilities.py` intersects provider facts with policy decisions for menus, details and review. `updates.py` owns selection and batch summaries. `operations/recovery.py` calls the same outcome function as live execution. These are classes or functions in the existing files. No additional service layer is required.

### Identity changes and trust

Use stable environment and native-root identifiers, plus a fresh session epoch for live handles. Never equate host and sandbox paths by spelling. A confirmed removal closes an incarnation. Reappearance starts a new one, invalidating menus, candidates, consent and stored ownership. A full rescan alone must not change the incarnation of an unchanged record. If the provider cannot distinguish an intervening same-version reinstall, reacquire evidence, disclose uncertainty and withhold actions requiring continuous identity. Never persist a live PID, file descriptor or Libadwaita object as reusable authority.

An offer additionally binds its catalog partition, remote identity and immutable candidate reference where available. A candidate includes the TargetStamp, architecture, branch/channel, exact proposed content and resolved source. A freshly observed equivalent candidate may retain selection across checks. Changed provenance, target or content requires reselection even if the version string is identical.

Every read accepts cancellation and deadline context. Map failures to missing binding, denied, offline, busy, invalid input, stale evidence, incomplete coverage or unknown submission. Return the affected partition, retry advice and a sanitized explanation. Only pre-submission errors can be retried without first resolving submission status.

<a id="changes"></a>
## 3. Shared change protocol

`operations/planning.py` resolves effects. `operations/coordinator.py` runs the approved changes. `operations/reservations.py` exposes one `try_acquire(operation_id)` and `release(operation_id)` pair for a single session owner. A second window uses that owner. If a second process cannot reach or establish the exclusive owner, it stays read-only. The gate covers install, uninstall, reset, clear cache, force stop and updates. F02 uses a separately verified launch route and is withheld for a target undergoing incompatible maintenance.

```mermaid
flowchart TD
    A["Review exact effects"] --> B{"Approved and gate free?"}
    B -->|No| X["Cancel or show Busy"]
    B -->|Yes| C["Save reviewed targets"]
    C --> D{"Still permitted?"}
    D -->|No| E["Stop and explain"]
    D -->|Yes| F["Commit pending intent"]
    F --> G["Submit once and observe"]
    G --> H{"Outcome verified?"}
    H -->|No| I["Pause changes and reconcile"]
    H -->|Yes| J{"Another approved step?"}
    J -->|Yes| D
    J -->|No| K["Refresh and release"]
```

A busy gate returns immediately. No destructive command waits in an automatic queue. If the operation already owns the gate, a duplicate click opens its Activity entry. The user must request a new review after a conflicting change. Native locks or an authoritative system service still protect against other users and package tools.

### Enforcement boundary

The signed-in desktop and its databases are untrusted inputs to any privileged mechanism. Prefer a supported native service. A future narrowly scoped helper must derive the caller from authenticated IPC, independently resolve the target and protected effects, enforce the appropriate native authorization policy and reject arbitrary commands, paths, environment overrides or raw package flags. Never run the GUI as root. If the service authorizes inside submission, record pending intent first. A prior permission probe is advisory.

`ApprovedPlan` binds an immutable revision, actor, environment, operation, target stamps, origin and content, dependencies, removals, data/permission effects, enforcement mode and expiry. Use monotonic expiry for live review. Invalidate unsubmitted approvals after restart or environment change. The adapter compares the actual resolved effects with the approved set while the native transaction still admits a safe abort. A changed version, new runtime, extra permission or unapproved removal requires a new review. If there is no enforceable guard, expose preview only. Package scripts remain a trust boundary.

| Binding | Execution gate | Failure behavior |
|---|---|---|
| Debian | Require authoritative dependency resolution and native exclusion through commit. Include holds, architecture, essential/protected state, removals, conffile decisions and broken package status. | APT simulation alone permits preview only. Do not remove a lock file, force a hold change or silently repair interrupted dpkg. |
| Snap | Target an exact instance. Check channel, revision constraints, confinement and native data effects. Track the daemon change ID. | Withhold a revision-specific operation if the daemon cannot constrain the reviewed revision. Reconcile automatic refreshes independently. |
| Flatpak | Bind installation, remote, ref and commit. Compare resolved operations at the transaction ready callback. Reject unapproved remotes, runtime changes and replacements. | Abort before execution on mismatch. Inspect individual operation outcomes, including nonfatal errors. |
| Other native managers | Require the same scope and effect guarantees. Treat read support, writer support and AppDesk’s own distribution format independently. | A full-upgrade-only provider cannot service an arbitrary subset. |
| Local resources | Bind process handles or authorized file operations to verified exclusive resources. | Disable an unsafe route on the current kernel, filesystem or sandbox. |

### Execution and recovery

1. Show target, origin, scope, versions, permission changes, dependencies, trust, data effects and warnings. Refuse protected effects or uncertain destructive ownership before offering confirmation. Changing a material option rebuilds the plan. Cancel before approval writes no intent.
2. On approval acquire the gate and commit the complete exact target list and ordered steps in one state transaction. Each step is one independently observable native request or local change. Never submit an incomplete review. An uninstall and its optional cleanup are separate steps.
3. Before each step recheck expiry, authorization, actual targets and effect set. After any wait, check again. Commit Dispatch pending before the call. Use the native enforcement boundary above. Save a returned handle immediately. For synchronous results proceed directly to verification.
4. Observe native evidence and reread postconditions. Commit per-target results and step status together. Close verified steps. Stop on uncertainty, cancel remaining work on request, and never retry a call just because its reply was lost.
5. Invalidate affected inventory, candidates, details, badges, storage and duplicate results. Release the gate only after safe termination or reconciliation. On restart, stale cached views are never used as authority. Unstarted steps require fresh consent.

| Stored step phase | Restart or error handling |
|---|---|
| Reviewed | No dispatch occurred. Mark skipped after restart. Rebuild and review before any new attempt. |
| Dispatch pending | Delivery may have occurred. Query correlation and native evidence. Never resubmit. A proven pre-effect rejection can close as failed. |
| Accepted | Reconnect using the original binding and handle. Cancellation requested is not proof of cancellation. |
| Reconciling | Repeat read-only checks. Record verified success, partial, failure, skipped or cancelled. |
| Unresolved | Show Needs verification in Activity, keep changes paused and provide Retry verification with diagnostics. Resolve only from evidence or documented manual investigation confirming no work remains active. Never infer success from an isolated version match. |
| Closed | Return stored results to repeated requests. Retry creates a new operation after fresh review. |

Single-step and bulk actions use this same table. The six phase labels implement the HLD interruption rules in one journal column. Keep the execution result separate from verification, staged activation and restart requirements. A verified staged deployment can close with activation pending. Recheck it at next launch.

**Failure example.** The first provider completes. The second accepts work but disk space runs out before its receipt is saved. Keep the first result, freeze all new changes and retain the receipt in memory if possible. The second step remains Dispatch pending on disk. After restart, inspect that provider and do not replay either step. A lost or unreadable state database also blocks changes. Browsing and diagnostics remain available.

<a id="persistence"></a>
## 4. SQLite and preferences

Use the two stores and migration directories in the project structure. PK denotes the primary key. Use UTC times, integer bytes, encoded typed keys and null for unknown values. Store private preferences under `~/.config/appdesk/`, durable data under `~/.local/state/appdesk/state.db` and rebuildable data under `~/.cache/appdesk/cache.db`. Honor XDG overrides. Keep bounded artwork beside the cache.

| Table | PK | Minimum fields and purpose |
|---|---|---|
| state · step | operation_id, step_no | actor, environment, action, binding, revision, approved time, expected effects, phase, native reference, outcome, sanitized reason, updated time. The operation ID doubles as the client request ID. |
| state · target | operation_id, step_no, target_id | parent step FK, role, observed stamp, desired content, scope, origin, result, verification, activation, restart, category outcomes. These rows are the approved manifest. |
| state · history | normalized_term | display term, last_used. Only opted-in Explore terms. |
| cache · installation | install_key | partition, name, normalized search fields, type, scope, origin, version, incarnation, verification, freshness. Index partition and normalized name. |
| cache · candidate | install_key | observed stamp, exact proposed facts, check time, eligibility and reason. |
| cache · offer | offer_key, locale | app key, source, metadata and freshness. Index source and app key. |

`journal.py` inserts all reviewed rows or none, advances a step only when its previous phase matches, and indexes unfinished phases. Store approved facts needed for reconciliation, never credentials, raw commands, live handles to files or processes, or search text. Native job references must be reconnectable identifiers. Activity groups rows by operation ID. Retain all unresolved evidence. Live progress and storage resource sets can remain in memory.

Use short SQLite transactions, foreign keys and bounded busy handling. Use durable commits on a tested local filesystem. Enable WAL only where locking and shared memory are supported. If state storage cannot safely support the journal, require a trusted local state location before enabling changes. Verify directory ownership and private access, back up before versioned migrations and refuse unknown newer state schemas. Never rebuild lost state as if no operation had existed. A corrupt cache can be discarded. If cache writes fail, present fresh reads in memory and label unavailable coverage.

### One publication rule for inventory and updates

`projections.py` serializes generation checks and local cache commits with a short in-process lock. Maintain one generation per partition and data kind. Separate UI request IDs prevent drawing into a stale view. No database lock spans a provider call, filesystem traversal or user dialog.

1. Increment the relevant generation when starting a newer scan. Capture it in the worker. For update checks also capture the inventory generation. Read pages off-thread until authoritative completion. Reject repeated cursors, inconsistent snapshot tokens or conflicting keys as incomplete.
2. Before a change, invalidate affected generations and suspend ordinary publication for the affected partitions. Also invalidate on external changes. Reconciliation reads can verify postconditions. After reconciliation advance the generations again, resume publication and request fresh reads. Startup treats all cached generations as stale.
3. Under the publication lock discard superseded results. Within a single SQLite transaction apply F10’s full or filtered rules. Replace obsolete candidates only within confirmed complete coverage. A failed transaction leaves the previous snapshot intact. Do not retire missing rows from a partial scan.
4. Example — a Java scan starts at generation 7. Uninstall invalidates it at 8. A result carrying 7 cannot reinsert the removed key. A new scan after reconciliation observes the current state.

Collect inventory and update results one partition at a time per worker. Fetch catalog pages on demand, use indexed queries and a virtualized Libadwaita table. Avoid loading a complete remote catalog. Keep only current storage results, selection and view state in memory. Introduce disk staging, full-text search or extra indexes only after measuring a specific bottleneck.

## 5. Explore

<a id="f14"></a>
### F14 · Software installation source selection

**SRS 14.1–14.8 · UX-03, UX-05, UX-21**  
`presentation/explore/page.py → catalog.py → CatalogService.browse(criteria, cursor) → OfferPage`

- Build source choices from capabilities. All Sources fans out to searchable catalogs. APT, Snap and Flatpak restrict that set. More Sources lists DEB, RPM, Pacman, AppImage, standalone, web/PWA, TAR.GZ, TAR.XZ and registered formats with Browse, File, URL or Unavailable and a reason.
- Keep the current query on source change. Increment request generation, reset the banner, fetch pages and merge only matching responses. Group offers by vetted AppKey. Show separate cards for ambiguous matches. A card opens source alternatives with publisher, version, architecture, scope, origin, trust, permissions and installed-copy badges.
- A failed source yields partial results and Retry for that source. A reachable catalog with no installer is browse-only. Never treat a file picker as a searchable repository.

#### F14a · Install from catalog, file or URL

`CatalogService.prepare_install(offer_or_artifact, scope) → InstallIntent → operations/planning.py`

1. Require an explicit source and eligible scope. Resolve the exact offer again. An identical installed target links to Details. A replacement or change of version needs an explicit compatible plan.
2. For local input, `providers/local/artifacts.py` validates a selected readable file or supported URL. Proposed default allows HTTPS downloads only, limits redirects and bytes, checks each destination against policy and stages private content. Distinguish a PWA registration URL from a package download. Reject missing input, incompatible format/architecture, unsafe archive entries, unknown trust or absent handler. Never execute the preview.
3. Bind the verified artifact fingerprint and stable input to the plan. Delegate DEB/RPM to a compatible native provider. Display dependencies, origin, scope, space warnings and permission effects. A changed file or offer invalidates approval. Apply section 3’s protocol and reread the intended partition. Show Installed only after observing the correct instance. An unverified outcome stays in Activity.

`ArtifactReader.inspect(input)` returns provenance, detected format, architecture, immutable content reference and trust verdict. Never treat a matching extension or a hash computed from an untrusted download as proof of publisher identity. For remote packages require trusted source evidence and verified content. Reject embedded credentials, unsupported schemes, redirects into disallowed destinations and unbounded input. Enforce size, expanded-byte, entry-count and time limits. Reject absolute paths, traversal, escaping links and special files in archives. Keep download and extraction unprivileged. A package service consumes the exact verified object through a supported immutable handoff or independently verified private copy. Reopening a user-controlled pathname after review is insufficient. Remove abandoned staging safely. Unsupported archives stay preview-only.

Treat catalog descriptions, translations, artwork and desktop metadata as untrusted. Render plain text, cap decoded image dimensions, isolate risky decoders and never use remote text as command arguments without provider validation. Missing localized metadata falls back to a trusted default label or native ID.

**Acceptance** — Two trusted sources offer the same app. Choose Flatpak user scope. Only that deployment appears after verification. Replacing a selected DEB after review causes zero submissions.

<a id="f15"></a>
### F15 · Featured application banners

**SRS 15.1–15.8 · UX-04**  
`catalog.py → featured(source, locale) → tuple[Slide] → presentation/explore/banner.py`

Build a slide list for an eligible featured offer. Slide zero contains app name, thumbnail or icon, optional authentic artwork, category and version. Later slides use verified release highlights for that offer and version. Missing artwork uses a neutral layout. Omit unavailable release text, advertising and fabricated claims. Hide the entire component if no suitable offer exists.

`BannerState(offer_key, generation, slides, index)` resets to index zero on source change. Previous, Next and dots change the index manually, wrapping within the list. Hide controls for one slide. Hide the carousel during search or category filtering. Clicking or pressing Enter opens that offer. Ignore late artwork for a different generation.

**Acceptance** — Switch from Snap to APT while Snap artwork loads. The late image cannot replace the APT thumbnail. A lone thumbnail has no empty second slide.

<a id="f16"></a>
### F16 · Recommendations and discovery

**SRS 16.1–16.11 · UX-02, UX-18**  
`recommendations.py → RecommendationService.sections(source, locale, history_epoch) → Sections`

1. Restrict candidates to visible offers. Rank popularity only within comparable metrics, source and reporting period. Without trustworthy counts, omit the popularity claim. Use a curated general list and category rotation for common apps. Category shortcuts cover Development, Internet, Multimedia, Graphics, Productivity and All.
2. Proposed personalization is opt-in. Keep the latest 20 distinct committed Explore terms locally. Ignore empty values, URLs, paths and partial keystrokes. Match against cached name, category and description. Rank exact name before prefix before token match, then recent term and stable key. Never send stored terms for recommendations. Explain when an explicit live search sends the current term to a selected source.
3. Deduplicate by vetted AppKey within a section. Join observed installations and link each result to offer details. Fall back to general suggestions with no history. Recompute on source or catalog change, history update and a proposed daily refresh while active.
4. Route history mutations through the session owner. Serialize writes and Clear with the same lock. Each queued write carries the current in-memory history epoch. Clear advances it, deletes history in one transaction and drops derived suggestions. Reject older writes and ranking results. Jobs do not survive restart. Disable increments the epoch and stops personalization while retaining history until cleared. A failed clear must be reported. Logical clearing cannot guarantee erasure of old backups.

**Acceptance** — Clear history during ranking. No old personal result returns. With no reliable statistics, general cards remain available without install counts or ranking labels.

## 6. Installed

<a id="f01"></a>
### F01 · Unified discovery

**SRS 1.1–1.9 · UX-06, UX-19**  
`presentation/installed/page.py → inventory.py → InventoryService.discover(environment) → InventorySnapshot`

Enumerate accessible user and system partitions independently at startup and on refresh. Read native inventory first where available. Supplement it with launchers, manifests, browser registrations and approved portable locations. Do not scan every home directory. Apply the binding rules in section 1 to all supported formats, including manually extracted software.

Normalize apps, system packages, libraries, dependencies, runtimes, services, drivers and development tools even when no GUI exists. Merge evidence only for the same InstallKey. Preserve version, method, scope and verification. Show residual package state separately from active installs. Associate an alias only when it resolves uniquely. Keep unverified candidates distinct and withhold destructive actions.

Each source publishes coverage independently. Show a warning with missing partitions and retry. Startup and manual scans use F10’s publication rules.

**Acceptance** — A package, two Flatpak roots and a launcher alias for the package produce three verified rows. An inaccessible additional root produces a warning. A library without an icon remains searchable.

<a id="f09"></a>
### F09 · Filter and sort

**SRS 9.1–9.8 · UX-02, UX-07**  
`presentation/shared/filters.py → inventory.py → query(criteria, cursor) → RowPage`

Combine source, software type, scope and normalized text by intersection. Within a multi-value facet accept any selected value. Search case-folded name, package ID and verified aliases. “All” removes only that facet. Map a DEB filter to known format evidence and APT to manager/source evidence. Preserve one row per key even when both match.

Sort name, storage or source ascending or descending. Compare bytes before formatting, keep unknown sizes last in both directions and use InstallKey ascending as final tie-breaker. Cursor includes generation, unknown flag, sort value and key. Reset pagination on criteria change. Clear Filters keeps search and restores name A–Z. Offer Clear Filters for no matches and Retry for unavailable data.

**Acceptance** — Searching Java with system scope and library type excludes user apps. Sorting descending places unknown after verified zero. Clearing filters still searches Java.

<a id="f10"></a>
### F10 · Context-aware refresh

**SRS 10.1–10.8 · UX-07**  
`inventory.py → refresh(criteria, generation) → RefreshReport(changed, coverage, diagnostics)`

Capture criteria, sort, anchor and the section 4 generation. Classify a locally filtered full enumeration as filtered coverage unless it was explicitly requested and validated as a full publication. Query every relevant partition, including those with no cached matches. Push down only predicates with equivalent semantics. Otherwise enumerate that partition and filter locally. Starting another overlapping scan supersedes older publication for that partition. A view change also invalidates its old rendering request.

| Result | Publication rule |
|---|---|
| Complete full identity space | Atomically upsert observations and retire absent keys in that exact partition. |
| Complete filtered result | Replace matching view membership. Upsert fresh evidence. Recheck missing prior matches by ID when possible. Mark unverified old facts stale. A changed type or name may explain disappearance. |
| Partial, cancelled or failed | Keep the last complete baseline. Show verified observations separately with incomplete coverage. Never infer removal. |
| Explicit confirmed removal | Retire that key and invalidate dependent rows immediately. |

Reapply the latest query and sort, restoring the anchor where possible. Report completed and failed sources separately.

**Acceptance** — With Java + APT active, a new Java library absent from cache appears. An unrelated APT package remains cached. A late older scan cannot restore a removed row.

<a id="f06"></a>
### F06 · Details and storage information

**SRS 6.1–6.10 · UX-08, UX-09**  
`presentation/installed/details.py → details.py → DetailsService.load(key, request_id) → DetailsModel`

Render cached identity first. Request independent detail blocks. Merge only matching key and generation. Cancel obsolete reads when switching copies. If the copy disappeared, disable actions and offer refresh.

| Block | Returned evidence |
|---|---|
| Identity | Name, icon, native ID, installed version, description, publisher, category, license, architecture, website, installation date, method, origin and scope |
| Locations | Installation, executable, local data, cache and configuration paths with verification status |
| Usage | Installed payload, data, cache, config, attributable subtotal and separate shared references from F17 |
| Relationships | Dependencies with IDs, versions and available status, running state, protection and reasons |
| Permissions | Filesystem, network/internet, camera, microphone, location, devices, elevated privileges and provider-specific access. Store declared request and effective grant separately with provenance. |
| Actions | Decisions from F07 plus Force Stop where eligible. Refresh after each operation. |

Render granted, denied, requested or unknown. A declaration with unavailable effective status shows “Requested · effective access unknown”. An inaccessible fact cannot become denied or zero.

**Acceptance** — Open two installations in quick succession. Late permission and size data from the first never appear in the second. Shared dependencies stay outside the exclusive subtotal.

<a id="f07"></a>
### F07 · Quick actions

**SRS 7.1–7.7 · UX-08, UX-09, UX-20**  
`details.py → actions_for(key, snapshot) → tuple[Decision]`

Right-click, ellipsis and keyboard menu capture the row key at invocation. Show name and source/scope, Details and applicable Open, Clear Cache, Reset, Uninstall and Force Stop. Hide unsupported actions. Explain blocked actions in Details. The menu and drawer share one dispatcher. Resolve the captured key again before invoking a handler. Never reuse the current row index after sorting.

**Acceptance** — Reorder the table with a menu open. Choosing Uninstall either reviews the original key or reports that it disappeared. A protected package never reaches the writer.

## 7. Installation-specific actions

<a id="f02"></a>
### F02 · Open

**SRS 2.1–2.5 · UX-08**  
`maintenance.py → open(key) → LaunchResult → infrastructure/linux/launcher.py`

Resolve a trusted, uniquely bound desktop route, native ref, browser registration or executable. Recheck root, owner and executable identity. Dispatch as the signed-in user with structured arguments and no shell interpolation. Hide Open if no unique route exists. Report launch rejection or timeout with Retry. Distinguish a launch request accepted from a verified running state.

Resolve desktop-file precedence, activation mode and single-instance forwarding. Use a tested native launcher with structured fields and trusted executable resolution. If D-Bus activation or an existing instance could redirect the request across roots, withhold that route. Never interpret a desktop entry as a shell script. An unverified package candidate can expose Open only with independent trust and unique launch evidence.

**Acceptance** — A generic launcher resolves to the wrong installed copy. Open stays unavailable for that route. A verified copy-specific route starts only the requested instance.

<a id="f08"></a>
### F08 · Force Stop

**SRS 8.1–8.10 · UX-10**  
`maintenance.py → plan_stop(key) → StopPlan → infrastructure/linux/processes.py`

Collect PID, start time, user, executable identity and installation ownership for discovery. Acquire a stable process handle before approval and revalidate the association through that handle. A numeric PID plus start time is insufficient for dispatch. Resolve exclusive service units and activation routes. Exclude protected, shared and ambiguous processes. Show eligible targets, omissions and unsaved-work warning. Require confirmation and any native authorization.

Immediately after the final identity check, request forced termination for approved targets and stop only verified exclusive service units through their manager. Never signal by name. A replaced PID or newly discovered target is outside consent. Requery survivors and respawns, refresh running status and report partial or unknown where appropriate. Do not repeatedly terminate new processes automatically.

For direct signals use a pidfd and `pidfd_send_signal` or a provider handle with equivalent binding. Never fall back to a numeric signal on unsupported kernels. A stable handle protects against PID reuse, while process ownership still needs independent proof. If exec or reassignment can invalidate that proof, require a provider-managed boundary or withhold the action. A service stop requires a verified exclusive unit, scope and lifecycle. Reject shared templates, ambiguous activation and unapproved service cascades. Report already exited processes separately. Close all handles on cancellation or completion. Reacquire on a new review after restart.

**Acceptance** — One PID is reused and a shared service remains. Neither is signalled. Report surviving or uncertain targets even when the other process ended.

### Shared file operation rules for F03–F05

`domain/ownership.py` classifies each resource as exclusive, shared or unknown. `infrastructure/linux/filesystem.py` accepts verified root handles and permitted relative entries from the locator. Bind approved roots to identity, user, category and mount. Recheck during use. Reject changed roots, links that could redirect traversal, unexpected mounts and ambiguous ownership. Exclude documents and unrelated data. Withhold the action if containment cannot be enforced. Record per-category attempted, removed, skipped and failed counts. A partial deletion has no automatic rollback.

**Linux containment contract.** Use an allowlisted root from a trusted locator. Open relative to a pinned directory descriptor with `openat2` constraints such as `RESOLVE_BENEATH`, `RESOLVE_NO_SYMLINKS` and `RESOLVE_NO_XDEV`, or a tested equivalent. Reject root, whole-home, shared browser profile, mount transitions, unapproved hard-linked objects and unexpected special files. Validate owner, category and filesystem identity on each traversal. Work as the data owner. A privileged package authorization never grants unrestricted home cleanup.

A safe lookup does not make a later `unlinkat` conditional on the inode checked earlier. Require a provider-managed deletion primitive or an enforceable exclusion boundary that prevents competing replacement or rename throughout deletion. An advisory AppDesk lock or a stopped GUI alone cannot guarantee this. If neither route is available, provide measurements and a reason for withholding cleanup. Stop on changed identity or loss of exclusion. Record completed categories and remaining uncertainty before offering a new plan.

<a id="f03"></a>
### F03 · Clear Cache

**SRS 3.1–3.6 · UX-10**  
`maintenance.py → plan_clear_cache(key) → CleanupPlan(cache_only) → CleanupResult`

Locate exclusive cache roots, exclude configuration and data subtrees, and show measurable recoverable bytes. Ask for confirmation. Revalidate and remove only approved cache entries. Remeasure using comparable evidence. Return separate `attributable_bytes_removed` and `filesystem_bytes_recovered`. A reduced directory total alone cannot prove freed blocks. Open-but-deleted files, snapshots or other filesystem activity can make physical recovery unknown. Report verified recovery only when attributable. Concurrent cache growth or incomplete measurements yield unknown recovery. Refresh details and invalidate storage aggregates.

**Acceptance** — A verified 40 MiB cache drops to 10 MiB after one denied subtree. Report partial cleanup and 30 MiB reduction if verified. Configuration and shared files remain unchanged.

<a id="f04"></a>
### F04 · Reset

**SRS 4.1–4.8 · UX-10**  
`maintenance.py → plan_reset(key) → ResetPlan(categories, stop_requirement) → ResetResult`

Enumerate local data, preferences, configuration and cache. Explain permanent loss, exclusions and unaffected remote accounts. Require an explicit reset decision. If running, ask the user to close the app or separately invoke F08. Replan after stopping. Require enforceable quiescence where concurrent writes could invalidate reset. Block reset before deletion if required roots are shared or unverifiable. A reset affects only the current user’s verified local state, including for a system installation. Explicitly exclude other users, saved credentials outside verified roots, remote accounts and cloud rehydration.

Delete only approved local state. Check category postconditions and that the selected installation remains installed. Report partial if deletion began and a category failed. Do not launch the app to regenerate defaults.

**Acceptance** — Two copies share a profile. Reset is blocked even after confirmation. An exclusive profile can reset without uninstalling the package or modifying cloud data.

<a id="f05"></a>
### F05 · Uninstall

**SRS 5.1–5.12 · UX-11**  
`operations/planning.py → plan_uninstall(key, remove_local_data=False) → RemovalPlan`

1. Verify target, current version, ownership, reverse dependencies and protected-system consequences. Resolve native removal effects for apps and non-GUI components. Block essential components, unsafe dependency breakage, unrequested collateral removals and uncertain impact. Never add a blanket autoremove.
2. Show source, scope, version, affected dependants, native retention effects and optional data removal unchecked. Disable optional cleanup when exclusive ownership is missing. Bind the choice and pre-removal ownership evidence to consent.
3. Use section 3 for confirmation, authorization and targeted removal. Verify absence in the original partition. If removal fails or remains uncertain, do not start cleanup.
4. If approved, independently revalidate retained root identity and ownership against surviving installations. Journal cleanup as a separate dispatch. Report package and data outcomes separately. Refresh inventory, dependencies, storage, updates and duplicate groups. Classify retained data separately.

**Provider consequences.** An unchecked optional cleanup box excludes only AppDesk’s discretionary deletion. Show any mandatory native deletion or retained snapshots even when the box is off. Distinguish Debian removal from purge and never infer ownership of home data from a package name. For Snap, describe automatic snapshot policy and existing snapshots independently. Never promise that purge destroys prior snapshots. For Flatpak, a shared app ID across branches or installations may share data. Recheck surviving copies before cleanup. If the user requests preservation that cannot be honored, block that plan. A native uninstall that already removed data leaves no second deletion to perform.

**Acceptance** — Removing a selected runtime needed by an essential package is blocked. If package removal succeeds and optional cleanup fails, report partial success. Retrying cleanup cannot submit uninstall again.

## 8. Advanced Installed tools

<a id="f17"></a>
### F17 · Storage analysis

**SRS 17.1–17.9 · UX-12**  
`presentation/installed/storage.py → storage.py → analyze(criteria, scan_id) → StorageReport`

Open from the hamburger only. Seed the view with Installed criteria. Request measurements for matching keys on demand. Show coverage, as-of time, per-installation totals, largest consumers, breakdowns by source and type, shared dependencies and potentially recoverable cache. Selecting a row opens F06. Cancel leaves a clearly marked partial report.

1. `linux/storage.py` emits a scan-local resource ID, category, owner set, allocated bytes, method and quality. Prefer native resource identities for shared objects. For filesystem traversal track device and inode per scan. Exclude nested cache and config from data. Never sum native package estimates with a scan of the same payload.
2. `domain/accounting.py` unions resource IDs before summing. Keep exclusive installed payload, data, cache and configuration separate. Count a runtime referenced by several rows once even if the runtime is also a row. Preserve shared classification when filters hide another owner. Unknown ownership cannot imply exclusivity.
3. Assign cross-source or cross-type resources to one shared bucket per breakdown. Compute verified subtotals separately from estimates. Show missing coverage and avoid claims of exact physical usage for compressed, snapshot or reflink storage. Recoverable cache includes only disjoint eligible cache resources and remains an estimate until verified after cleanup.
4. Keep the latest report in memory by partition generation, key and scan ID. Invalidate touched resource owners after a change. Bound I/O concurrency and avoid holding a DB transaction during traversal.

`StorageReport` exposes exclusive known bytes, shared known bytes, estimated amounts, unmeasured resource count, coverage and measurement time. Deduplicate only within a consistent scan and measurement basis. Do not infer physical uniqueness from inode equality across changing mounts or unrelated snapshots. If native and filesystem evidence overlap without a reliable mapping, report them as alternative estimates. Recompute duplicate totals from resource membership rather than adding rounded row totals. A partial scan cannot establish exclusive ownership for deletion.

**Acceptance** — 120 MiB and 90 MiB exclusive plus a shared 50 MiB runtime produce 260 MiB, including when the runtime is listed separately. A filtered first-copy view shows 120 MiB exclusive and references 50 MiB shared. It cannot promise 170 MiB reclaimable.

<a id="f18"></a>
### F18 · Duplicate detection

**SRS 18.1–18.9 · UX-13**  
`presentation/installed/duplicates.py → duplicates.py → compare(criteria) → DuplicateGroup[]`

Build an index of distinct active InstallKeys by stable upstream ID or reviewed mapping in `domain/matching.py`. Include parallel installed versions, roots and source variants. Exclude historical revisions that are not independently installed. Require two distinct keys. Name/icon similarity yields a separate possible match with reasons. Never merge confirmed groups through a weak link.

Use filtered keys as entry points and show related copies outside the filter with an explicit label. Compare name, version, source, scope, running state and storage. Compute combined footprint with F17’s union. Keep all removal choices empty initially. Keep leaves a copy untouched. Uninstall routes one selected key through F05 and refreshes the group before any further choice. No group-level deletion.

**Acceptance** — Two same-name apps with different upstream IDs remain unconfirmed. A verified user/system pair appears once. Closing the comparison writes nothing.

## 9. Updates

<a id="f12"></a>
### F12 · Check for updates

**SRS 12.1–12.8 · UX-16, UX-19**  
`presentation/updates/page.py → updates.py → UpdateService.check() → CheckReport`

Check all accessible update partitions independently of the current screen predicate. Read current installations and provider candidates without requesting installation. Compare provider-native version/revision facts and bind each candidate to the same installation, origin and scope. Exclude incompatible offers and invalidate candidates whose installed state changed.

Join every candidate against the current TargetStamp and inventory generation at publication. An installation changed during the check triggers revalidation. Expose held or policy-blocked updates with a reason and separate them from actionable counts. Show the timestamp of the last successful metadata check. An offline cached index alone cannot establish current availability. Replace each complete partition atomically. Remove obsolete candidates within that coverage. A failed source retains stale, disabled rows with a reason. Restore the active search, filters, order and anchor. Reconcile F11 selection and badge using current eligible candidates. Expose incomplete coverage alongside the badge. Say “Up to date” only after complete coverage with no available updates. Distinguish no filtered matches from no updates.

**Acceptance** — APT reports no candidates while Snap times out. Old APT candidates disappear, Snap rows remain disabled, and the screen identifies the failed source. The writer call count is zero.

<a id="f11"></a>
### F11 · Update filtering, sorting and selection

**SRS 11.1–11.10 · UX-14, UX-15**  
`updates.py → SelectionService.toggle_matching(snapshot, criteria) → SelectionSummary`

Keep Update Selected above the filter bar, with no top statistics. Reuse F09 for candidate rows joined to installed facts. Use installed size for Storage sort and label download size separately when available. `presentation/updates/table_model.py` renders the service result and forwards key-based events.

Use a session dictionary `dict[InstallKey, Candidate]`. Keep selection changes on the UI thread. Let M be eligible keys across **all pages** matching the current query and filters, V all matching rows, and S the session selection with observed candidate facts. A proposed separate “Update this” command reviews just the invoked eligible key, leaving unrelated selections untouched.

| Event | Rule |
|---|---|
| Toggle one | Add or remove the eligible key and its observed candidate facts. Reject stale or disabled rows. |
| Toggle all | If M is empty disable the control. If M is contained in S, subtract M. Otherwise take the union of S and M. |
| Render | Checked when all nonempty M selected, mixed when some selected, otherwise clear. Show count of S and count of S outside V. Provide Review hidden, Clear hidden and Clear all. |
| Change filters | Preserve S. Recalculate M and V. Never select newly matching entries implicitly. |
| New check | Retain only unchanged eligible facts after revalidation. Disclose removed or changed selections and require fresh selection for changed versions. |
| Start review | Resolve all selected IDs and versions against one snapshot. Freeze a tuple of selected candidate facts, page through it in Review and disable conflicting edits. Persist it as target rows only on approval. If a stable snapshot is unavailable, revalidate membership and disclose differences before confirmation. |

Compute matching keys from one candidate generation off-thread and apply the set change in one UI event. If it changes during the request, abort the toggle, recompute and announce the changed count. Never treat a partially fetched remote page as the complete set. When complete membership is unavailable, disable Select All for that scope and allow individually verified rows. On a review mismatch keep the manifest read-only until the user rebuilds it. On completion, clear successful targets, remove ineligible rows and surface failed targets through a separately reviewed Retry.

**Acceptance** — S contains A and C. M and V contain A and B. Header is mixed with one hidden. The first toggle yields A, B, C. The second leaves C selected and hidden. Clear hidden empties S. A disabled row is never included.

<a id="f13"></a>
### F13 · Individual and batch updates

**SRS 13.1–13.12 · UX-17, UX-19**  
`updates.py → prepare_batch(manifest) → operations/planning.py → coordinator.py → BatchResult`

1. Group exact targets by compatible native writer, database, root and scope. Preserve source, branch/channel and configuration policy. Reject implicit migrations, unrelated upgrades, unexpected removal or unreviewable effects. Required dependencies appear separately from selected items. Disclose known data migration or restart effects.
2. Resolve shared prerequisites once. Order independent groups deterministically and respect prerequisite order. Reject conflicting plans before review. Review every selected item including hidden entries, old/new versions, scope, dependency deltas and authorization. Freeze the approved revision. Acquire the section 3 gate once for the batch. Process one provider step at a time.
3. Publish Initiated, Waiting for authorization, Downloading and Updating when observable. Use indeterminate progress if the backend has no percentage. Skip affected targets on failed prerequisites. After a verified failure, continue independent approved groups only if still safe. Uncertainty stops the batch. A changed plan stops affected work for fresh review.
4. Cancellation prevents new submissions. Request cancellation of an accepted job only where supported. Await confirmed terminal state. Closing the page leaves the coordinator active. Never roll back another provider automatically.
5. Observe each target and reread installed state and candidates. Record successful, partial, failed, skipped, cancelled or Needs verification plus a restart flag. A staged change remains pending activation. Do not offer the same staged version for another submission. A missing native receipt plus a matching version stays unverified until evidence resolves it. Refresh both screens and reconcile selection. Retry only confirmed failed, retryable targets through a new plan.
6. Count selected targets exactly once. List required dependencies below the summary. Any unresolved target keeps verification open. All successful means success. Mixed success or a partially changed target means partial. Otherwise show the distinct failure, cancellation and skip counts.

Use `Group(binding, scope, selected, required, approved_revision)`. Let each native resolver order dependencies inside its group. Decline an inseparable cross-provider change and explain which prerequisite must be addressed before a new review. Treat an already selected dependency as one selected target with a relationship to the dependent. Never count it again as an extra update. When a provider returns only an aggregate failure, reread each target and keep ambiguous outcomes unresolved. Distinguish cancellation requested from cancellation confirmed. If completion wins the race, show the actual completed result.

**Acceptance** — APT updates one chosen package plus a library. A Flatpak update fails before submission. Summary shows one selected success, one failure and one related library change. Retry includes only the failed Flatpak after a fresh check.

<a id="verification"></a>
## 10. Acceptance and release gates

The acceptance paragraphs are test specifications. They have not been executed against an application. Use feature IDs in test names to connect failures to this document. Each SRS range covers the numbered requirements within that feature.

| Test location | Fixtures and assertions |
|---|---|
| `tests/unit/domain/` | Identity under version changes, protected reverse dependencies, uncertain ownership, duplicate grouping, shared byte accounting and missing measurements. |
| `tests/unit/application/` | F09/F10 publication, F11 set operations over page boundaries, F13 summaries, F15 late artwork, F16 history invalidation. Inject a fake clock and deterministic readers. |
| `tests/contracts/test_inventory.py` | Run every reader against complete empty, partial page, inaccessible root, repeated cursor and out-of-order completion. Require bounded termination and no false removal. |
| `tests/contracts/test_transactions.py` | Substitute denial, expired consent, changed dependency, uncertain submission and unsupported cancellation. Assert zero dispatch before authorization and zero automatic replays. |
| `tests/integration/` | Use disposable Linux environments for native operations. Verify binding selection, scoped roots, file replacement, shared profiles, PID reuse, journal migration and actual postconditions. |
| `tests/ui/test_navigation.py` | UX-01, UX-02, UX-18, UX-20. Switch tabs with independent queries, toggle theme mid-search, clear history, inspect focus return and test widths 740, 741, 1050 and 1051. |
| `tests/ui/test_selection.py` | UX-14, UX-15, UX-17. Select across pages, filter, review hidden entries and change a candidate during review. Assert no stale dispatch. |
| `tests/scenarios/` | No backend, shared profile and interrupted update. Restart after each durable phase. Assert appropriate diagnostics, preserved unknowns and blocked overlapping work. |
| `tests/test_architecture.py` | Reject GTK4 and SQLite imports in domain, provider imports in widgets, concrete repository wiring in application and cross-provider fallback writes. |

### Regression tests for the simplified design

| Case | Expected behavior |
|---|---|
| Two windows approve different changes together | One owner acquires the gate. The other receives Busy. No delayed execution. |
| Two clicks submit the same approved operation | One reviewed manifest and one submission per step. The second click opens Activity. |
| Failure halfway through storing an approved batch | SQLite rolls back all step and target rows. No native call. |
| Old result arrives during a write or after verification | The affected projection rejects it. Browsing an unrelated partition still works. |
| App quits after review and before the first submission | Unsubmitted steps become skipped. No persisted selection becomes permission to execute. |
| First group succeeds, second is uncertain, third has not started | Preserve the first result, reconcile the second and require fresh review for the third. |
| A filtered selection includes off-screen entries | Header and hidden counts cover the complete matching set. A changed candidate cannot inherit approval. |

### Adversarial acceptance matrix

Use disposable systems for privileged tests. Capture the requested target, native call count, observed effects and resulting journal phase. Verify unrelated control installations and files before and after every destructive scenario.

| Audit | Injected condition | Required observation |
|---|---|---|
| A01 | Resolver adds a protected removal while approval waits. Caller supplies a forged UI verdict. | Trusted mechanism rejects the operation. No package changes. |
| A02 | Process exits, PID is reused and another copy owns the activation bus name. | No signal to replacement and no misdirected launch. |
| A03 | Swap a cache entry after enumeration, bind mount another volume or recreate a profile during reset. | No access outside reviewed resources. Unsupported exclusion blocks dispatch. Already completed effects remain visible. |
| A04 | Interrupt before and after each journal commit and native submission. Fail receipt storage with disk full. | At most one AppDesk submission for that attempt. Pending work is reconciled without automatic retry. |
| A05 | Deliver a previous generation after removal and a same-version reinstall. | Old response cannot resurrect a row or reuse prior approval. |
| A06 | Remove a Snap with retained snapshots or one of two Flatpak branches using a shared profile. | Explain manager effects and preserve unrelated data. No extra cleanup without proof. |
| A07 | Substitute a same-version file, change repository identity or introduce an archive escape. | Refuse dispatch or require new review of verified input. |
| A08 | Request cancellation as a job completes, then reboot with a staged change. | Preserve actual outcome and confirm activation independently. |
| A09 | Stall one provider while filtering and selecting across many pages. | Other sources remain responsive. No dropped terminal events or selection outside the reviewed set. |
| A10 | Add a read-only fake provider and a writer that attempts an unrequested system upgrade. | Reader works without write stubs. Writer fails the contract suite. |
| A11 | Share a runtime between filtered copies, keep a deleted file open and interrupt measurement. | One shared charge, partial coverage and no unsupported recovery claim. |
| A12 | Replay an old history write after Clear, then open on an unsupported network home. | No repopulated history and no unsafe state database fallback. |

### Release evidence per capability

Maintain a row per build, host distribution, kernel, confinement, provider version, scope and operation. Record the tested binding, allowed guarantees, failed scenarios, evidence location and verdict. Distinguish untested, unsupported, read-only and validated. A new provider version with changed semantics requires targeted requalification. Initial status for all native writes in this design is **untested**. Preserve normal read functionality if one writer is withdrawn.

Performance runs should report median and p95 wall time, peak memory, database growth, UI event delay, queue depth, dropped obsolete requests and time to first useful page. Compare cold and warm data with identical fixtures. Inspect index usage and scan cancellation before introducing an additional process or service. Read isolation required for safety remains independent of performance tuning.

### Proposed implementation order

1. Deliver F01, F09, F10 and read-only F06 with dpkg, then a second inventory reader. Verify empty and unavailable states independently.
2. Prove the coordinator with one supported operation, denial and crash recovery. Use that protocol for F03–F05 and F08. Route F07 to the same handlers. Keep F02 unprivileged. Complete F17 and F18 against shared-resource fixtures.
3. Add F14–F16 and F12, then F11 and F13. Enable each native writer only after its exact-target and recovery cases pass. Record capabilities separately for native DEB, RPM and sandboxed builds.

### Audit conclusion

The main remaining costs are per-provider integration and trustworthy ownership evidence. These cannot be removed by rearranging classes. Release the inventory slice independently. Extend support only where exact execution, failure reporting and recovery can be demonstrated. Treat a disabled capability as a documented limitation. Keep the application a single package with the existing module boundaries.

### Decisions awaiting validation

The SRS leaves non-functional requirements open. The debounce, opt-in history limit, daily recommendation refresh, HTTPS input policy and individual update shortcut are proposed defaults. The exact supported source/build combinations, trusted metadata feeds, safe native writers and privileged operations need platform evidence.

Measure cold and warm starts separately. The HLD proposes a usable cached view within two seconds for 10,000 installed records and local filtering within 200 ms at p95 on a four-core, 8 GB SSD host. Treat the HLD’s 100,000 records, one million offers and 20 providers as optional stress experiments after the baseline. Include a stalled source in the initial correctness tests. Record network and authorization separately. These are evaluation targets, with no benchmark or accessibility certification claimed.


## 11. Linux and persistence references

These sources explain the platform constraints behind the design. Each implementation still needs capability checks against the versions shipped on its target distribution.

| Reference | Design consequence |
|---|---|
| [Debian apt-get manual](https://manpages.debian.org/unstable/apt/apt-get.8.en.html) | Simulation runs without normal locking. Review cannot rely on a simulation as a commit guarantee. |
| [libflatpak transaction API](https://docs.flatpak.org/en/latest/libflatpak-api-reference.html) | Inspect resolved operations at the ready boundary and observe individual outcomes. |
| [Snap decommissioning](https://snapcraft.io/docs/explanation/security/decommissioning/) | Distinguish automatic snapshot creation from existing retained snapshots. |
| [Linux pidfd_send_signal](https://man7.org/linux/man-pages/man2/pidfd_send_signal.2.html) | Address the captured process through a stable handle. |
| [Linux openat2](https://man7.org/linux/man-pages/man2/openat2.2.html) | Constrain path resolution and separately address mutation races. |
| [polkit architecture](https://www.freedesktop.org/software/polkit/docs/latest/polkit.8.html) | The privileged mechanism authorizes the caller and validates the requested operation. |
| [SQLite write-ahead logging](https://www.sqlite.org/wal.html) | Account for local shared memory and serialized writes when selecting journal mode. |
