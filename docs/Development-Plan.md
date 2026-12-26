# AppDesk development plan

**Revision 1 · 27 December 2026 · Proposed implementation order**

Start with **01**. Work down the numbered rows, one row per coding session. Each row is a small phase with its own acceptance test. The section headings group related work into milestones. They are never a request to implement the entire section at once.

**First useful result** at 15 — real dpkg data in a responsive Installed view.  
**First release candidate** at 28 — read-only inventory across dpkg, Flatpak and Snap.  
**First native package change** at 54 — one user Flatpak removal in a disposable VM.  
**First exposure to users** for that action at 56, only after recovery and safety checks pass.

## How to run one phase

1. Pick the lowest unfinished ID with passed prerequisites. Follow the printed order by default. The **Needs** column lists direct prerequisites. Earlier unrelated rows can be skipped when blocked. A milestone summary applies only when its constituent tasks have passed.
2. Start a fresh context. Load this short procedure, the current row, the direct prerequisite handoffs and only the cited feature subsection. Read the relevant definitions and one nearby test. Do not load all five documents or recursively paste older handoffs.
3. Reuse existing code. Limit the change to the named behavior, its necessary wiring and tests. Aim for one or two production modules and one focused test file. If it will not fit, split the row into numbered subtasks such as 54a for the binding and 54b for observation. The parent passes only after both pass.
4. Run the focused test and nearest regression suite. At each milestone run the accumulated automated suite. Record the real commands, results and evidence. A mock proves logic only. Native changes require a disposable, restorable Linux environment with unrelated control installations and files.
5. Save one short handoff per ID in the project work log. Stop after the row. When a required test cannot run, mark it blocked and state why. Never silently count a disabled feature as implemented.

### Copy into a new coding session

> Implement only AppDesk phase [ID]. Use the attached row, its section reference and direct prerequisite handoffs. Verify the required interfaces exist first. Preserve established layer boundaries and disabled capabilities. Add a focused acceptance test and a negative case. Run the tests, report actual results, and return the handoff below. If a prerequisite is missing, identify its ID and stop this phase. Do not implement the next row.

### Handoff format

~~~text
ID / status (PASS, BLOCKED, FAILED or DEFERRED) / revision
Behavior delivered and remaining limitation
Changed paths and reusable interface signatures
Tests run, result, environment and evidence location
Next eligible ID or exact unblock condition
~~~

**Example dependency chain.** Phase 20 proves snapd connectivity. Phase 21 uses it to read Snap installations. Phase 22 joins that reader with 18 and 19. Only then does 23 add cross-source filters. If 20 is blocked, 19 can still proceed. Phase 22 cannot pass until all three inputs are available.

## Baseline and reading key

- The proposed first target is one native Ubuntu LTS amd64 environment with Python, GTK4 and Libadwaita. Pin the actual versions in 01. The first package is a DEB. Additional distributions and sandboxed builds require separate evidence.
- Follow **Software requirements(1).md** for behavior, **HLD.md** for boundaries, **LLD.md** for feature contracts, **Project-Structure.md** §§2–6 for paths and **UI-UX Design.md** for production interaction rules. F01 means SRS Feature 1. F14a is the LLD installation subsection under F14, not a newly approved SRS feature.
- Module names are relative to the project structure. Resolve ambiguous names by role. For example, application/details.py assembles facts and presentation/installed/details.py renders them. Add modules only when needed. Use bootstrap.py for wiring. Widgets never access providers directly.
- The UI prototype is illustrative. Restore per-tab state per LLD §1. Keep unsupported actions unavailable and explain why. No provider means unavailable, never an empty successful scan. Never run the GUI as root.
- The plan brings read-only storage and duplicate comparison ahead of risky changes. Installation identity, resource ownership and process ownership are separate evidence. A group, display name or path alone cannot authorize changes.

## Phase index

| Rows | Milestone | Exit condition |
|---|---|---|
| 01–07 | Foundation | The shell runs with zero providers. |
| 08–15 | First real inventory | A real dpkg record reaches Installed without a write path. |
| 16–28 | Reliable refresh and more providers | An independently usable read-only inventory handles partial failure. |
| 29–41 | Understand installed copies | Users can compare copies and inspect costs without changing packages. |
| 42–52 | Safe change infrastructure | Prove the entire lifecycle with a fake writer before native changes. |
| 53–57 | First native change | Qualify one user Flatpak removal, with data retained. |
| 58–66 | Local maintenance | Each operation needs separate eligibility evidence. Unsupported paths stay disabled. |
| 67–74 | Update discovery and selection | Checking is independently shippable with zero update submissions. |
| 75–80 | Apply selected updates | Prove single-target behavior before multi-provider batches. |
| 81–91 | Explore and installation | A verified offer can install into exactly one reviewed scope. |
| 92–95 | Discovery content | Explore remains useful without history, statistics or artwork. |
| 96–110 | Extend one capability at a time | Each combination is a separate task. Repeat the qualification checklist below. |

## 01–07 · Foundation

*Read only the relevant part of HLD §§2–3 · Structure §§1,7.*

| ID | Needs | Area | Main files | Implement | Pass when |
|---|---|---|---|---|---|
| 01 | - | Scope | `README.md` | Choose one Ubuntu LTS amd64 VM. Record exact OS, Python, GTK4, Libadwaita and SQLite and provider versions, including absences. | A second developer can reproduce the environment. All writes start untested and disabled. |
| 02 | 01 | Scope | `docs/` | Add a support matrix by build, provider, root and action. Record SRS §3 targets and F14a acceptance as proposed amendments. | Each row distinguishes untested, unsupported, read-only and validated. No assumed approvals. |
| 03 | 01 | Build | `pyproject.toml`, `bootstrap.py` | Create one package, shared main entry and test command. Separate optional dependencies. | Both entry points reach the same smoke test without native provider imports. |
| 04 | 03 | Build | `tests/test_architecture.py` | Check import boundaries from Structure §7. | A deliberately invalid GTK4 import in a domain fixture fails. Clean package passes. |
| 05 | 04 | UI | `main_window.py` | Render centered tabs, menu, search and settings. Show unavailable states without provider calls. | Keyboard reaches each tab. No false zero inventory or up-to-date message. |
| 06 | 05 | UI | `main_window.py` | Store query and focus by tab. Route search only to the active module. | Switching back restores text. No hidden tab receives a search. |
| 07 | 05 | UI | `settings.py`, `preferences.py` | Persist theme under XDG config. Apply without recreating views. | Dark mode survives restart. Malformed preferences fall back safely. |

## 08–15 · First real inventory

*Read only the relevant part of LLD §§1–2, F01 · HLD §4.*

| ID | Needs | Area | Main files | Implement | Pass when |
|---|---|---|---|---|---|
| 08 | 04 | F01 | `domain/identity.py` | Define Partition, InstallKey and TargetStamp. Separate slot from occupant. | Architectures and roots differ. Upgrade keeps key. Observed reinstall invalidates stamp. |
| 09 | 08 | F01 | `software.py`, `evidence.py` | Define installation states and paged results with generation, coverage and reason. | Empty, inaccessible and incomplete results differ. Residual is not installed. |
| 10 | 09 | F01 | `ports/discovery.py`, `inventory.py` | Implement one inventory reader contract and a fixture reader. | Reader works without mutation methods. Repeated cursor ends as incomplete. |
| 11 | 10 | F01 | `environment.py`, `capabilities.py` | Resolve reader availability per visible root and operation. Register factories lazily. | Missing binding affects only its root. Sandboxed visibility never implies host access. |
| 12 | 05, 10 | F01 | `jobs.py` | Dispatch bounded reads with request IDs, deadlines and GUI-thread delivery. | Stalled fixture leaves tabs responsive. Late result cannot replace a newer view. |
| 13 | 11, 12 | F01 | `installed/page.py`, `bootstrap.py` | Bind a virtual table to the inventory service. Use fixtures only in tests. | Three fixture states render distinctly. Production shows no synthetic rows. |
| 14 | 11 | F01 | `debian/probe.py`, `dpkg_inventory.py` | Probe dpkg independently from APT. Parse captured status and architecture records. | Installed, residual, multiarch and broken fixtures retain correct identities. |
| 15 | 13, 14 | F01 | `dpkg_inventory.py`, `bootstrap.py` | Connect bounded read-only enumeration and automatic first load. | Compare keys and states against the VM database. Missing APT still allows inventory. |

## 16–28 · Reliable refresh and more providers

*Read only the relevant part of LLD §4, F01, F09, F10 · UI §6.*

| ID | Needs | Area | Main files | Implement | Pass when |
|---|---|---|---|---|---|
| 16 | 15 | F10 | `sqlite.py`, `migrations/cache` | Create the XDG cache database and a versioned inventory schema. | Cold creation and migration pass. Corrupt cache rebuilds without touching state. |
| 17 | 16 | F10 | `projections.py` | Publish complete partitions atomically. Preserve baseline on partial reads. | Older generations cannot resurrect removed rows. Interrupted commit preserves baseline. |
| 18 | 17 | F10 | `inventory.py`, `installed/page.py` | Connect full refresh and cached startup. Label stale rows and failed sources. | External install and removal appear after refresh. Failed scan removes nothing. |
| 19 | 15 | F01 | `flatpak/probe.py`, `inventory.py` | Enumerate user, system and named roots including branches and runtimes. | Equal refs in two roots stay distinct. Missing remote does not hide deployments. |
| 20 | 15 | F01 | `snap/client.py`, `probe.py` | Probe local snapd with bounded transport and explicit failures. | Absent daemon, timeout and successful empty response differ. |
| 21 | 20 | F01 | `snap/inventory.py` | Normalize instance, revision, channel and active status. | Parallel instances remain separate. Historical revisions do not become extra apps. |
| 22 | 18, 19, 21 | F01 | `bootstrap.py`, `settings.py` | Register both new readers. Surface coverage and retry per provider. | Stall Snap and verify other rows load. Reconcile native lists root by root. |
| 23 | 06, 22 | F09 | `inventory.py`, `shared/filters.py` | Combine text, source, type and scope. Separate package format from manager. | Java plus system plus APT intersects correctly. DEB evidence creates no duplicate row. |
| 24 | 23 | F09 | `inventory.py`, `installed/page.py` | Add stable sort, paging and Clear Filters. Accept optional size evidence. | Ties use keys. Unknown sizes stay last both ways. Clear retains query. |
| 25 | 24 | F10 | `inventory.py`, `projections.py` | Refresh matching scope including unseen matches. Preserve view anchor. | New matching software appears. Renamed rows leave the view without false global deletion. |
| 26 | 25 | F06 | `details.py`, `installed/details.py` | Render selected identity, metadata, dependencies and protection evidence where available. | Delayed response from copy A never overwrites copy B. Unknown fields are explicit. |
| 27 | 26 | F06 | `flatpak/permissions.py`, `details.py` | Show declared and effective access separately, with provenance. | Missing evidence shows unknown. A conflicting override remains visible. |
| 28 | 02, 07, 27 | Gate | `tests/scenarios`, `packaging/debian` | Package a read-only preview and compare results on clean and populated VMs. | Both launch. Missing providers remain explicit. Capture cold start, cached view and search timing. |

## 29–41 · Understand installed copies

*Read only the relevant part of LLD F02, F06, F07, F17, F18 · UI §§6–7.*

| ID | Needs | Area | Main files | Implement | Pass when |
|---|---|---|---|---|---|
| 29 | 26 | F07 | `details.py`, `installed/page.py` | Resolve menu and drawer actions from the captured key. Start with Details only. | Right click, keyboard and ellipsis still target the same row after sorting. |
| 30 | 26 | F01 | `local/desktop_entries.py` | Link verified launcher aliases. Keep ambiguous standalone launchers as candidates. | Two aliases do not create two packages. Candidate grants no deletion rights. |
| 31 | 29, 30 | F02 | `linux/launcher.py` | Implement one verified launch route as signed-in user with structured arguments. | Wrong-root forwarding blocks launch. Distinguish accepted request from verified running. |
| 32 | 31 | F02 | `maintenance.py`, `details.py` | Expose Open through the shared dispatcher with failure feedback. | Correct copy opens in VM. Ambiguous and nonlaunchable rows have no Open. |
| 33 | 22 | F18 | `domain/matching.py` | Define vetted upstream mappings with provenance, review version and revocation. | Same-name fork stays possible. Revoking a mapping removes confirmation. |
| 34 | 33 | F18 | `duplicates.py` | Group distinct active keys. Explain weak matches and include labeled out-of-filter copies. | Parallel branches compare. A weak link cannot merge two confirmed groups. |
| 35 | 34, 26 | F18 | `installed/duplicates.py` | Open comparison via menu and return to prior view. Keep removal disabled. | Versions, roots and uncertainty visible. Back restores filters and focus. |
| 36 | 09 | F17 | `domain/accounting.py` | Compute unions by scan-local resource identity with separate shared and estimated buckets. | 120 + 90 exclusive plus 50 shared yields 260 total, never 310. |
| 37 | 36, 12 | F17 | `linux/storage.py` | Measure one approved root read-only. Bound traversal and support cancellation. | Hard links count once. Denied subtree marks partial. No mount traversal. |
| 38 | 37, 19 | F17 | `flatpak/data.py`, `ownership.py` | Map current-user data, cache and config. Detect shared profiles across branches. | Two roots sharing one profile produce one shared charge and no exclusive deletion claim. |
| 39 | 38, 26 | F06 F17 | `storage.py`, `details.py` | Join payload evidence and data measurements. Feed comparable sizes to details and sorting. | Overlapping estimates stay separate. Nested cache is counted once. |
| 40 | 39 | F17 | `installed/storage.py` | Add on-demand filtered breakdown, largest consumers, coverage and detail links. | Source and type totals reconcile. Interrupted scan reports partial and no exact savings. |
| 41 | 35, 40 | F18 | `installed/duplicates.py` | Add combined footprint from the resource union and separate expected savings. | Shared profile contributes once. Unknown reclaimable bytes stay unknown. |

## 42–52 · Safe change infrastructure

*Read only the relevant part of LLD §§2–4, §10 · UI §9.*

| ID | Needs | Area | Main files | Implement | Pass when |
|---|---|---|---|---|---|
| 42 | 02, 08 | Core | `operations.py`, `ports/transactions.py` | Define frozen intent, effects, approval, receipt and outcomes for one target. | Origin, revision, owner or expiry changes invalidate approval. |
| 43 | 42, 26 | Core | `protection.py`, `planning.py` | Reject protected effects, extra removals and unsupported guarantees using fixture plans. | Added essential removal and forced broad upgrade are rejected before dispatch. |
| 44 | 16, 42 | Core | `sqlite.py`, `migrations/state` | Create private durable state separately from cache. Define first-run initialization and lost-state handling. | Network or unsafe storage and ambiguous state loss pause writes. Browsing survives. |
| 45 | 44 | Core | `journal.py` | Persist reviewed targets and ordered steps atomically with guarded phase transitions. | Disk full rolls back incomplete intent. Duplicate transition fails. No secrets recorded. |
| 46 | 42 | Core | `reservations.py` | Allow one change owner. Deduplicate clicks and reject conflicting operations. | Second process stays read-only if ownership fails. No automatic queue. |
| 47 | 43, 45, 46 | Core | `coordinator.py` | Run one fake writer through review, pending intent, receipt and verification. | Reject means zero effects. Lost reply records uncertainty and never resubmits. |
| 48 | 47 | Core | `recovery.py` | Reconcile each durable phase on startup. Require new consent for unstarted work. | Crash before and after submission yields at most one call. Version alone cannot prove success. |
| 49 | 48, 05 | Core | `shared/activity.py` | Render outcomes, diagnostics and retry verification. Document manual resolution evidence. | Unresolved work stays visible after restart. Dismissing a toast never releases the gate. |
| 50 | 47, 29 | Core | `shared/review_dialog.py` | Present scope, exact target, dependencies, data effects and danger styling. | Changing an option rebuilds review. Cancel creates no intent. |
| 51 | 49, 50, 07 | Core | `linux/authorization.py`, `coordinator.py` | Integrate authorization boundary with a fake service. Recheck after waits at enforcement. | Denial, forged verdict and plan drift cause zero effects. GUI never collects passwords. |
| 52 | 51, 28 | Gate | `tests/contracts`, `tests/scenarios` | Inject crashes around journal commits and fake native submission. Exercise denial and cancellation races. | Record LLD A01, A04, A05, A08 and A10 outcomes. Native writes remain disabled. |

## 53–57 · First native change

*Read only the relevant part of LLD F05, §3 · HLD §7.*

| ID | Needs | Area | Main files | Implement | Pass when |
|---|---|---|---|---|---|
| 53 | 52, 19, 38 | F05 | `flatpak/transactions.py` | Resolve one user ref and review related operations. Reject runtime removal or ambiguous scope. | Preview has zero effects. Unexpected dependency blocks approval. |
| 54 | 53 | F05 | `flatpak/transactions.py` | Implement opt-in VM execution and observation. Compare operations at native ready boundary. | Changed ref or related effect aborts. Successful removal preserves profile and system copy. |
| 55 | 54 | F05 | `coordinator.py`, `recovery.py` | Reconcile actual removal and invalidate affected projections after success or interruption. | Lost response never repeats removal. UI stays blocked while outcome is unknown. |
| 56 | 55, 29 | F05 | `details.py`, `installed/page.py` | Expose reviewed uninstall only for the qualified scope after VM evidence is recorded. | Denial leaves row intact. Success refreshes inventory. No optional cleanup yet. |
| 57 | 56, 41 | F18 | `installed/duplicates.py` | Route one explicitly chosen copy through F05. Recompute group afterward. | Nothing preselected. Retained copy and shared data survive. No group removal. |

## 58–66 · Local maintenance

*Read only the relevant part of LLD F03–F05, F08 and shared file rules.*

| ID | Needs | Area | Main files | Implement | Pass when |
|---|---|---|---|---|---|
| 58 | 26 | F06 F08 | `linux/processes.py` | Collect process and exclusive service evidence with owner, start identity and scope. | PID reuse and shared services yield no exclusive target. Details can show unknown. |
| 59 | 58, 52 | F08 | `maintenance.py`, `linux/processes.py` | Plan stop for one verified boundary. Warn about unsaved work. Recheck immediately. | A02 passes. Reassignment or ambiguous service stops dispatch. |
| 60 | 59, 29 | F08 | `maintenance.py`, `details.py` | Bind one tested stable process handle or provider boundary. Report survivors and refresh status. | Disposable target stops. Unrelated control survives. Unsupported kernels get no numeric fallback. |
| 61 | 38, 52 | F03 | `linux/filesystem.py` | Implement constrained read-only inspection of one approved cache tree. | Traversal, symlink, bind mount and shared-root tests reject unsafe entries. |
| 62 | 61 | F03 | `linux/filesystem.py` | Prove provider deletion or enforceable exclusion in a disposable tree. Default to refusal. | A03 passes even with competing rename. If exclusion is unavailable record inspection-only support. |
| 63 | 62, 39, 29 | F03 | `maintenance.py`, `details.py` | Review and clear one eligible cache. Remeasure and report partial results. | Config survives. Removed bytes and recovered blocks differ when files stay open. |
| 64 | 58, 61, 38, 52 | F04 | `maintenance.py` | Plan current-user reset. List exclusions and require quiescence where necessary. | Running or shared profile blocks reset. Closing manually suffices only after revalidation. |
| 65 | 64, 62, 29 | F04 | `maintenance.py`, `details.py` | Confirm and execute one eligible reset via coordinator. Record outcome by category. | Package remains installed. Other users and control profile unchanged. Partial failure is visible. |
| 66 | 56, 62 | F05 | `planning.py`, `coordinator.py` | Add unchecked optional cleanup as a separate step. Recheck ownership after removal. | A06 passes. Retrying failed cleanup never repeats uninstall. |

## 67–74 · Update discovery and selection

*Read only the relevant part of LLD F12 then F11 · UI §8.*

| ID | Needs | Area | Main files | Implement | Pass when |
|---|---|---|---|---|---|
| 67 | 22, 17 | F12 | `updates.py`, `software.py` | Model native candidates against observed stamps. Publish complete partitions only. | Stale candidates disabled. Failed source prevents global up-to-date message. |
| 68 | 67 | F12 | `debian/apt_updates.py` | Read APT candidates with origin, architecture, freshness and holds. | Held package visible but ineligible. Cached metadata alone is labeled stale. |
| 69 | 67 | F12 | `flatpak/updates.py` | Read candidates by installation, branch and origin. | Equal IDs across roots stay separate. Missing remote has an explicit reason. |
| 70 | 67 | F12 | `snap/updates.py` | Check snapd candidates and reconcile independent refreshes. | Already refreshed instance loses stale candidate. No refresh submission. |
| 71 | 68, 69, 70, 06 | F12 | `updates/page.py` | Add Check, timestamp, badge and partial-source diagnostics. | Empty, offline and no filtered matches differ. Writer call count stays zero. |
| 72 | 71, 24 | F11 | `updates/table_model.py` | Apply filters and storage sort. Store individual selection by candidate identity. | Reordering retains selection. Revision change invalidates it. |
| 73 | 72 | F11 | `updates.py` | Toggle eligible matches across pages with generation checks. | Second toggle clears only matching keys. Incomplete membership disables Select All. |
| 74 | 73 | F11 | `updates/page.py` | Show indeterminate state, selected and hidden counts. Freeze a review snapshot. | A09 passes. Hidden choices are disclosed. Changed membership forces review. |

## 75–80 · Apply selected updates

*Read only the relevant part of LLD F13, §3 · UI §§8–9.*

| ID | Needs | Area | Main files | Implement | Pass when |
|---|---|---|---|---|---|
| 75 | 74, 52 | F13 | `updates.py`, `planning.py` | Resolve one candidate plus disclosed dependencies. Reject source switches and unrelated changes. | Held or changed candidate cannot be submitted. A broad upgrade fails the contract. |
| 76 | 75, 69 | F13 | `flatpak/transactions.py` | Qualify one user-scope update through native enforcement and verification in VM. | Selected ref changes. Other root stays untouched. Runtime drift aborts. |
| 77 | 76 | F13 | `updates/page.py`, `shared/activity.py` | Expose individual review, progress, cancellation request, restart state and refreshed results. | Cancellation racing completion reports actual outcome. Pending activation rechecks on restart. |
| 78 | 77 | F13 | `planning.py` | Group compatible targets, deduplicate dependencies and order steps deterministically. | Shared library appears once. Conflicting or inseparable cross-provider effects block review. |
| 79 | 78 | F13 | `coordinator.py` | Execute approved groups serially using two fixture providers. Stop on uncertainty. | First success survives second failure. Unknown step prevents subsequent dispatch. |
| 80 | 79 | F13 | `updates/page.py` | Wire Update Selected above filters. Summarize per target and retry failed items after fresh review. | Successful targets never repeat. Both inventory and candidates refresh. |

## 81–91 · Explore and installation

*Read only the relevant part of LLD F14, F14a · UI §5 · HLD §§5–7.*

| ID | Needs | Area | Main files | Implement | Pass when |
|---|---|---|---|---|---|
| 81 | 33, 06, 12 | F14 | `catalog.py`, `metadata/appstream.py` | Model OfferKey, paged results and vetted grouping. Keep uncertain offers separate. | Two sources can share a card without losing source-specific identities. |
| 82 | 81, 19 | F14 | `flatpak/catalog.py` | Read offers from configured remotes only. | No remote is added. Missing remote leaves local inventory intact. |
| 83 | 81, 15 | F14 | `debian/apt_catalog.py` | Read available APT offers and label repository provenance. | Local DEB format does not invent a second repository offer. |
| 84 | 81, 20 | F14 | `snap/catalog.py` | Search Snap offers with channel and publisher evidence. | Older response is discarded after source switch. |
| 85 | 82, 83, 84, 26 | F14 | `explore/page.py` | Add All Sources, source pills, categories, More Sources and installed badges. | Search survives source change. File-only and unavailable choices explain their limitations. |
| 86 | 85, 52 | F14a | `catalog.py`, `planning.py` | Review one exact catalog offer, scope, trust, conflicts, space and permission effects. | Installed copy links to Details. Changed offer or insufficient space blocks submission. |
| 87 | 86, 82 | F14a | `flatpak/transactions.py` | Qualify one configured-remote user install with native effect comparison. | Only approved deployment and disclosed prerequisites appear. Failed verification stays in Activity. |
| 88 | 87 | F14a | `explore/page.py` | Connect reviewed install, cancellation and verified badge refresh. | No premature Installed status. Restart after lost receipt does not reinstall. |
| 89 | 86 | F14a | `local/artifacts.py` | Inspect one selected local package without execution. Bind provenance and immutable content. | Swapped same-version file fails A07. Extension and self-computed hash alone never establish trust. |
| 90 | 89 | F14a | `local/artifacts.py` | Stage bounded HTTPS inputs with destination and redirect validation. | Credentials, forbidden redirects and oversized payloads are rejected before native handoff. |
| 91 | 89 | F14a | `local/artifacts.py` | Preview one archive format under bounded extraction rules. Keep unsupported installs disabled. | Escaping links, traversal, special files and expansion limits fail safely. |

## 92–95 · Discovery content

*Read only the relevant part of LLD F15–F16 · UI §§5,9.*

| ID | Needs | Area | Main files | Implement | Pass when |
|---|---|---|---|---|---|
| 92 | 85 | F15 | `explore/banner.py` | Show genuine thumbnail first and verified release slides next. Support manual navigation. | Missing content hides slides. Search hides banner. Late artwork never crosses sources. |
| 93 | 85 | F16 | `recommendations.py` | Rank only comparable source metrics. Provide category fallback and installed badges. | No fabricated popularity. Missing statistics still produce a useful general view. |
| 94 | 44, 07, 85 | F16 | `preferences.py`, `settings.py` | Add opt-in local history with bounded retention, disable and clear. | A12 passes. Old queued writes cannot restore cleared terms. Exclude URLs and paths. |
| 95 | 93, 94 | F16 | `recommendations.py`, `explore/page.py` | Rank locally using committed terms. Refresh on source, catalog and history changes. | Clearing restores general results. Stored terms never leave the machine. |

## 96–110 · Extend one capability at a time

*Read only the relevant part of HLD §§5,9 · LLD §§3,10.*

| ID | Needs | Area | Main files | Implement | Pass when |
|---|---|---|---|---|---|
| 96 | 30, 22 | F01 | `local/appimage.py` | Inspect user-selected AppImages and standalone candidates without executing them. | Replacing a file invalidates evidence. No inferred removal root. |
| 97 | 30, 22 | F01 | `providers/local` | Read one browser registration format per task. Bind PWA to profile and user. | Same URL in different profiles stays separate. No browser-wide reset. |
| 98 | 52, 15 | Core | `debian/apt_planner.py` | Prove native enforcement through commit for one APT action per run. | Holds and protected dependencies survive drift. Simulation alone remains preview-only. |
| 99 | 98, 56 | F05 | `debian/transactions.py` | Qualify Debian removal separately from purge. | No implicit autoremove. Broken state stays blocked. Home data survives. |
| 100 | 98, 80 | F13 | `debian/transactions.py` | Qualify selected APT update plus declared dependency changes. | Extra unrelated upgrade aborts. Verify native mixed batch with Flatpak before advertising it. |
| 101 | 98, 86 | F14a | `debian/transactions.py` | Qualify one trusted repository install. | Changed origin or dependency set requires fresh review. |
| 102 | 101, 89 | F14a | `debian/transactions.py` | Qualify immutable local DEB handoff. Add URL input separately after 90. | Native service consumes verified bytes. Reopening a mutable path is rejected. |
| 103 | 52, 21 | Core | `snap/transactions.py` | Prove instance binding, native change observation and independent refresh detection. | Lost response triggers reconciliation. Unsupported revision constraints disable that action. |
| 104 | 103, 56 | F05 | `snap/transactions.py` | Qualify one Snap removal with retention disclosure. | Existing snapshots and automatic snapshot behavior explained separately. |
| 105 | 103, 80 | F13 | `snap/transactions.py` | Qualify one constrained refresh. Recheck after automatic changes. | No wrong instance or channel changes. Unsupported pinning remains disabled. |
| 106 | 103, 86 | F14a | `snap/transactions.py` | Qualify one verified Snap install and confinement review. | Changed confinement invalidates approval. Reconnect by native change ID. |
| 107 | 22, 28 | F01 | `providers/` | Add one reader per run for RPM database, Pacman or another chosen environment. | Repeat reader contracts and compare against native data. No new UI branch. |
| 108 | 107, 85 | F14 | `providers/` | Add one compatible catalog per run. Keep RPM file input distinct from DNF offers. | Wrong host stays unavailable. Adopt no package writer from a different database. |
| 109 | 107, 67 | F12 | `providers/` | Add one provider update check per run against the same root. | Full-upgrade-only policy does not make individual rows actionable. |
| 110 | 52, 107, 108, 109, 80, 86, 56 | Core | `providers/` | Qualify one new action using its feature prerequisites below. Start with preview only. | Native evidence covers approval drift, denial, crash and unaffected controls. Otherwise keep disabled. |

## Qualification checklist for every new binding

Repeat this sequence separately for each **build × provider × root × operation**. A successful user Flatpak removal grants no system Flatpak, APT or Snap capability. Use a suffix for repeated rows, for example 107-rpm and 107-pacman. Keep prerequisites in the same environment.

| Action | Existing behavior to reuse before enabling another provider |
|---|---|
| Inventory and details | 08–13, 16–18, 23–27. Verify missing, incomplete and empty responses separately. |
| Open and stop | 30–32 for launch or 58–60 for stop. Prove exclusive routing independently. |
| Storage and local changes | Repeat 37–40 with a provider locator. Then 61–63 for cache, 64–65 for reset or 66 for optional cleanup after qualified uninstall. |
| Uninstall | 52 and the workflow in 53–56. Test protection, retention and exact scope separately. |
| Updates | 67–74 and 75–80. Never use a global upgrade as a substitute for selected updates. |
| Catalog installation | 81–88 with a compatible catalog. File input also requires 89, URL input 90, and archive handling 91. Preview never implies installation support. |

1. Run the feature contract against fixtures. Expose only a preview until the exact native binding has passed review.
2. Record the native baseline, selected key, approved effects and unrelated control state. Test success, denial, stale approval and external changes in a disposable VM.
3. Interrupt before and after submission. Record call count, native receipt, actual effects and journal phase. Unknown outcomes stay unresolved. No automatic replay.
4. Confirm UI, inventory, activity and recovery agree. Record verdict and evidence in the support matrix. Requalify when native semantics change. Mark a safe refusal as a passed **refusal test** and the unavailable operation as **unsupported**.
5. Package each extra build separately. Repeat 28 on that build and verify host visibility before enabling any native action. A package format alone establishes no management capability.

## Release checks

Run these checks at each applicable release, including the early read-only preview. Release only the proven subset. Optional later rows do not hold up an earlier release.

| Check | Evidence required |
|---|---|
| Scope | Map each advertised action to a passing row, build, provider version, installation root and test record. List omissions in release notes. |
| Responsiveness | On the proposed four-core, 8 GB SSD reference host, measure 10,000 records. Proposed targets are a usable cached view within 2 s and local filtering p95 within 200 ms. Record cold and warm runs separately. These are pending SRS approval. |
| UX | Run applicable UI §11 checks with keyboard, screen reader, narrow window, scaling, both themes and long names. Verify focus return and readable error states. |
| Failure isolation | Repeat no-backend, slow-source, offline, partial scan, low-disk and corrupt-cache scenarios. Check both useful results and truthful limitations. |
| Safety | Run relevant LLD §10 adversarial tests below. Keep unsupported operations disabled. A failed safety test blocks that capability. |
| Delivery | Install, upgrade and remove the built package on a clean VM. Verify startup, migrations, retained user state and unrelated software. Record build ID and limitations. |

### LLD adversarial test routing

| Cases | Run after | What must hold |
|---|---|---|
| A01, A10 | 52 and every writer | Protected or broadened plans rejected. Read-only providers need no write stubs. |
| A02 | 32, 60 | No launch into the wrong copy or signal to a reused PID. |
| A03, A06 | 62, 66, 104 as applicable | No deletion outside verified ownership. Explain native retention. |
| A04, A05 | 17, 52, 55 and each new writer | No stale resurrection, reused approval or duplicate dispatch. |
| A07 | 86, 89–91 as applicable | Substituted content or archive escape rejected. |
| A08, A09 | 74, 77–80 | Selection remains exact. Completion, cancellation and activation remain distinguishable. |
| A11 | 40–41, 63 | Count shared storage once and never infer physical recovery from size alone. |
| A12 | 44, 94–95 | Unsafe state storage blocks writes. Cleared terms stay cleared. |

## Feature lookup

These IDs locate the relevant rows. Follow their Needs columns for shared prerequisites. Later provider extensions do not imply that every operation works on every source.

| SRS / LLD | Capability | Rows |
|---|---|---|
| F01 | Inventory | 08, 09, 10, 11, 12, 13, 14, 15, 19, 20, 21, 22, 30, 96, 97, 107 |
| F02 | Launch | 31, 32 |
| F03 | Cache cleanup | 61, 62, 63 |
| F04 | Reset | 64, 65 |
| F05 | Uninstall | 53, 54, 55, 56, 66, 99, 104 |
| F06 | Details | 26, 27, 39, 58 |
| F07 | Quick actions | 29 |
| F08 | Force stop | 58, 59, 60 |
| F09 | Filters and sort | 23, 24 |
| F10 | Refresh | 16, 17, 18, 25 |
| F11 | Update selection | 72, 73, 74 |
| F12 | Check updates | 67, 68, 69, 70, 71, 109 |
| F13 | Apply updates | 75, 76, 77, 78, 79, 80, 100, 105 |
| F14 | Source selection | 81, 82, 83, 84, 85, 108 |
| F14a | Installation | 86, 87, 88, 89, 90, 91, 101, 102, 106 |
| F15 | Banners | 92 |
| F16 | Recommendations | 93, 94, 95 |
| F17 | Storage analysis | 36, 37, 38, 39, 40 |
| F18 | Duplicate detection | 33, 34, 35, 41, 57 |
