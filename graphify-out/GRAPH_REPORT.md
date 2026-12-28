# Graph Report - App_Desk  (2026-12-27)

## Corpus Check
- 142 files · ~101,647 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 7 file(s) not represented in the graph (top: (none) 4, .desktop 1, .tsv 1)

## Summary
- 1896 nodes · 5507 edges · 100 communities (59 shown, 41 thin omitted)
- Extraction: 76% EXTRACTED · 24% INFERRED · 0% AMBIGUOUS · INFERRED: 1341 edges (avg confidence: 0.91)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `c2159ed2`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- DuplicateReport
- Installation
- Explore module
- Project Overview & Documentation
- ShellTest
- Transaction Coordinator
- ReviewDialogTest
- AppDesk support matrix
- .__init__
- Release & Acceptance Gates
- Foundation & Repository Layout
- Graphify Tooling Setup
- Installed module
- Infrastructure Layer
- Paged Read Models
- Visual Design Tokens
- Phase Handoff Format
- Desktop Ports
- Main Window Navigation
- Design Principles
- Overlay Hierarchy
- appdesk
- test_architecture.py
- InstallationState
- sqlite.py
- Persistence lifetime rules
- installed/duplicates.py
- read_inventory
- Capability Registry
- InstallKey
- Minimum contract semantics
- Installed — software inventory
- MappingIndex
- .__init__
- Updates — software maintenance
- LaunchRoute
- README.md
- RecoveryTest
- InstalledPage
- storage.py
- Installation
- main_window.py
- UpstreamMapping
- permissions.py
- AppDesk support matrix
- JournalStep
- StorageReport
- StorageService
- B1 support matrix (Ubuntu 26.04 amd64 native DEB)
- InventoryCriteria
- Phase 20.1 — Stabilization and quality assurance
- InventoryCriteria
- InventoryScope
- InstallKey
- operations.py
- StorageTest
- InstallationStorage
- StorageAmounts
- DuplicateGroup
- change_owner.py
- journal.py
- sqlite.py
- interrupt
- test_support_matrix.py
- DuplicatesTest
- SourceState
- ResourceEvidence
- permissions.py
- Partition
- os
- CoordinatorTest
- ApprovedPlan
- StorageGroup
- StateTest
- Terminal
- launcher.py
- Terminal
- DpkgInventoryTest
- DetailsDrawer
- InventoryFilters
- IdentityTest
- matching.py

## God Nodes (most connected - your core abstractions)
1. `InstallKey` - 116 edges
2. `Partition` - 97 edges
3. `Installation` - 88 edges
4. `ReadPage` - 77 edges
5. `ShellTest` - 64 edges
6. `InventoryScope` - 63 edges
7. `CoordinatorTest` - 56 edges
8. `InstalledPage` - 55 edges
9. `InventoryCriteria` - 55 edges
10. `item()` - 53 edges

## Surprising Connections (you probably didn't know these)
- `Phase 22 — Combined Installed inventory` --references--> `build_sources()`  [INFERRED]
  docs/Work-Log.md → src/appdesk/bootstrap.py
- `Phase 37 — Read-only root storage measurement` --references--> `ResourceEvidence`  [INFERRED]
  docs/Work-Log.md → src/appdesk/domain/accounting.py
- `Phase 39 — Joined payload and data storage evidence` --references--> `DetailsModel`  [INFERRED]
  docs/Work-Log.md → src/appdesk/application/details.py
- `Phase 39 — Joined payload and data storage evidence` --references--> `InstallationStorage`  [INFERRED]
  docs/Work-Log.md → src/appdesk/application/storage.py
- `Phase 39 — Joined payload and data storage evidence` --references--> `StorageService`  [INFERRED]
  docs/Work-Log.md → src/appdesk/application/storage.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **App Desk Documentation Set** — readme_srs, readme_hld, readme_lld, readme_project_structure, readme_ui_ux_design, readme_development_plan, readme_work_log [EXTRACTED 1.00]
- **Safe native change review, gate, journal and recovery lifecycle** — docs_hld_transaction_coordinator, docs_hld_transaction_protocol, docs_lld_change_gate, docs_lld_approved_plan, docs_lld_journal, docs_lld_adversarial_matrix [EXTRACTED 1.00]
- **AppDesk three-module architecture over layered core** — docs_software_requirements_explore_module, docs_software_requirements_installed_module, docs_software_requirements_updates_module, docs_hld_presentation_layer, docs_hld_application_layer, docs_hld_domain_layer [INFERRED 0.85]
- **Phase 01 Environment Baseline and Safety Policy** — readme_development_baseline, readme_ubuntu_26_04_baseline, readme_pygobject_gtk_libadwaita, readme_safety_baseline, readme_development_plan [INFERRED 0.85]
- **Shared-resource accounting across storage and duplicate analysis** — docs_lld_f17_storage, docs_lld_f18_duplicates, docs_lld_resource_accounting, docs_software_requirements_feature_17_storage_analysis, docs_software_requirements_feature_18_duplicates [INFERRED 0.85]

## Communities (100 total, 41 thin omitted)

### Community 1 - "Installation"
Cohesion: 0.09
Nodes (18): Binding, CapabilityRegistry, InventoryService, expired(), SortOrder, InventoryReader, InventoryStore, Preview (+10 more)

### Community 3 - "Explore module"
Cohesion: 0.15
Nodes (17): Milestone Discovery content (92–95), Milestone Explore and installation (81–91), F14 Software installation source selection (LLD), F14a Install from catalog, file or URL (LLD), F15 Featured application banners (LLD), F16 Recommendations and discovery (LLD), Context-aware search, Explore module (+9 more)

### Community 4 - "Project Overview & Documentation"
Cohesion: 0.16
Nodes (13): App Desk, Development Baseline (Phase 01), Development Plan, Getting Started, High-Level Design, Low-Level Design, Supported Application Formats and Package Managers, Project Structure (+5 more)

### Community 5 - "ShellTest"
Cohesion: 0.05
Nodes (26): DetailsService, build_sources(), main(), ReadPage, Metadata, PermissionEvidence, Preferences, failed() (+18 more)

### Community 6 - "Transaction Coordinator"
Cohesion: 0.16
Nodes (16): Milestone Apply selected updates (75–80), First exposure to users (phase 56), Milestone First native change (53–57), First native package change (phase 54), Milestone Safe change infrastructure (42–52), Concurrency and scope reservations, Privilege boundary and polkit authorization, Transaction Coordinator (+8 more)

### Community 7 - "ReviewDialogTest"
Cohesion: 0.14
Nodes (3): _label(), ReviewDialog, ReviewDialogTest

### Community 8 - "AppDesk support matrix"
Cohesion: 0.04
Nodes (49): AppDesk work log, Development environment consolidation, Phase 01 — Scope, Phase 02 — Support matrix, Phase 03 — Package and startup, Phase 04 — Import boundaries, Phase 05 — Main window, Phase 06 — Per-tab search and focus (+41 more)

### Community 9 - ".__init__"
Cohesion: 0.27
Nodes (4): finished(), worker(), read(), receive()

### Community 10 - "Release & Acceptance Gates"
Cohesion: 0.33
Nodes (6): Milestone Extend one capability at a time (96–110), Qualification checklist for every new binding, Release checks, Adversarial acceptance matrix A01–A12, Acceptance and release gates, Packaging and tests

### Community 11 - "Foundation & Repository Layout"
Cohesion: 0.40
Nodes (5): Milestone Foundation (01–07), Distribution plan, AppDesk local modular monolith, Implementation sequence, Repository layout

### Community 12 - "Graphify Tooling Setup"
Cohesion: 0.67
Nodes (4): graphify skill workflow, graphify knowledge graph rules, graphify project knowledge graph instructions, graphifyy[watch] development dependency

### Community 13 - "Installed module"
Cohesion: 0.21
Nodes (12): Milestone Local maintenance (58–66), Protection boundary, F02 Open (LLD), F03 Clear Cache (LLD), F04 Reset (LLD), F08 Force Stop (LLD), Linux filesystem containment contract (openat2), Feature 2 — Application Launching (+4 more)

### Community 24 - "test_architecture.py"
Cohesion: 0.33
Nodes (3): ArchitectureTest, imports(), violations()

### Community 31 - "InstallationState"
Cohesion: 0.09
Nodes (11): InventoryPage, RootServices, Coverage, validate_generation(), InstallationState, optional_bytes(), _record(), SnapInstallation (+3 more)

### Community 32 - "sqlite.py"
Cohesion: 0.09
Nodes (10): InventoryCache, load_inventory(), _partition_id(), publish_inventory(), _rows(), start_scan(), open_cache(), CacheTest (+2 more)

### Community 36 - "Persistence lifetime rules"
Cohesion: 0.17
Nodes (13): First release candidate (phase 28), Milestone Reliable refresh and more providers (16–28), Persistence lifetime rules, Scale envelope and failure isolation, SQLite local persistence, F09 Filter and sort (LLD), F10 Context-aware refresh (LLD), Persistence ports (persistence.py) (+5 more)

### Community 37 - "installed/duplicates.py"
Cohesion: 0.16
Nodes (11): _amount_text(), _copy_lines(), _copy_storage_text(), CopyRow, _display_name(), DuplicateGroupCard, _expected_savings_text(), _mapping_text() (+3 more)

### Community 38 - "read_inventory"
Cohesion: 0.05
Nodes (16): read_inventory(), finish(), _CorruptCache, _DeadlineSocket, SnapdClient, SnapdResponseError, SnapReader, probe_snapd() (+8 more)

### Community 39 - "Capability Registry"
Cohesion: 0.11
Nodes (19): Application Layer, APT Providers, Capability Registry, Capability snapshot, Domain Layer, Environment Detection, Flatpak Providers, Local Software Providers (+11 more)

### Community 41 - "InstallKey"
Cohesion: 0.07
Nodes (17): Phase 38 — Flatpak profiles and resource ownership, classify_ownership(), Ownership, OwnershipState, _validate_owners(), FlatpakDataMap, FlatpakDataRoot, FlatpakProfile (+9 more)

### Community 42 - "Minimum contract semantics"
Cohesion: 0.14
Nodes (14): Milestone First real inventory (08–15), First useful result (phase 15), Minimum contract semantics, Identity and data ownership, ArtifactRef, F01 Unified discovery (LLD), Partition, InstallKey, TargetStamp value objects, InstallKey (+6 more)

### Community 43 - "Installed — software inventory"
Cohesion: 0.14
Nodes (16): Milestone Understand installed copies (29–41), Storage accounting rule, F06 Details and storage information (LLD), F07 Quick actions (LLD), F17 Storage analysis (LLD), F18 Duplicate detection (LLD), Resource accounting and shared buckets, Feature 17 — Application Storage Analysis (+8 more)

### Community 44 - "MappingIndex"
Cohesion: 0.25
Nodes (3): IdentityEvidence, MappingIndex, MatchingTest

### Community 45 - ".__init__"
Cohesion: 0.31
Nodes (4): source_label(), _column(), bind(), _scope_text()

### Community 46 - "Updates — software maintenance"
Cohesion: 0.18
Nodes (12): Milestone Update discovery and selection (67–74), F11 Update filtering, sorting and selection (LLD), F12 Check for updates (LLD), Feature 11 — Update Filtering, Sorting and Selection, Feature 12 — Check for Updates, Accessibility requirements, Design gaps and recommendations, State and notification system (+4 more)

### Community 48 - "LaunchRoute"
Cohesion: 0.12
Nodes (10): actions_for(), QuickAction, MaintenanceService, Launcher, LaunchResult, LaunchRoute, LaunchStatus, LinuxLauncher (+2 more)

### Community 50 - "RecoveryTest"
Cohesion: 0.09
Nodes (7): Phase 46 — Exclusive session ownership, change_session(), recover_state(), wait(), Reader, RecoveryTest, ReservationTest

### Community 52 - "InstalledPage"
Cohesion: 0.10
Nodes (4): InstalledPage, _Row, _storage_text(), _storage_tooltip()

### Community 53 - "storage.py"
Cohesion: 0.12
Nodes (16): Phase 39 — Joined payload and data storage evidence, _evidence(), _excluded_paths(), measure_root(), unavailable(), measure_roots(), _mount_id(), _require_bool_callable() (+8 more)

### Community 54 - "Installation"
Cohesion: 0.10
Nodes (8): DetailsModel, _active(), _copy(), _copy_storage(), DuplicateCopy, Installation, inventory(), InventoryModelsTest

### Community 55 - "main_window.py"
Cohesion: 0.13
Nodes (5): ModulePage, TabState, _add_sources(), ThemeButton, Activity

### Community 57 - "permissions.py"
Cohesion: 0.10
Nodes (12): _flatpak_roots(), _context(), _policy(), _query(), read_permissions(), query(), _selector(), _binding() (+4 more)

### Community 58 - "AppDesk support matrix"
Cohesion: 0.18
Nodes (11): AM-01 — Proposed SRS §3 non-functional targets, AM-02 — Proposed SRS Feature 14a (installation) acceptance, AppDesk support matrix, Builds, Phase 22 development evidence · 27 December 2026, Phase 28 packaged preview · 27 December 2026, Proposed amendments (not approved), Reference-host provider availability (Phase 01) (+3 more)

### Community 59 - "JournalStep"
Cohesion: 0.11
Nodes (8): Coordinator, Recovery, verified_result(), ChangeGate, Decision, Reservation, Journal, JournalStep

### Community 60 - "StorageReport"
Cohesion: 0.07
Nodes (15): StorageConsumer, StorageReport, _as_of_text(), BreakdownBar, _bytes_text(), _consumer_storage_text(), _consumer_storage_tooltip(), _ConsumerRow (+7 more)

### Community 61 - "StorageService"
Cohesion: 0.15
Nodes (9): Phase 40 — On-demand filtered storage analysis, _resolve_join(), join_storage(), StorageJoin, StorageService, flatpak_item(), StorageJoinTest, item() (+1 more)

### Community 62 - "B1 support matrix (Ubuntu 26.04 amd64 native DEB)"
Cohesion: 0.29
Nodes (7): Additional providers and sandboxed builds, APT — `system` root, B1 support matrix (Ubuntu 26.04 amd64 native DEB), dpkg — `system` root, Flatpak — `user`, `system` and `named-system` roots, Local evidence and artifacts — `user` root, snapd — `snap-host` root

### Community 63 - "InventoryCriteria"
Cohesion: 0.19
Nodes (4): InventoryView, RowCursor, RowPage, InventoryPagingTest

### Community 64 - "Phase 20.1 — Stabilization and quality assurance"
Cohesion: 0.67
Nodes (3): Phase 20.1 — Stabilization and quality assurance, Repairs in implementation order, Validation and evidence

### Community 66 - "InventoryCriteria"
Cohesion: 0.21
Nodes (5): filter_inventory(), InventoryCriteria, _normalized(), InventorySource, InventoryFiltersTest

### Community 68 - "InventoryScope"
Cohesion: 0.06
Nodes (15): link_launchers(), InventoryScope, FlatpakReader, _record(), _Job, Reader, ReadJobs, finished() (+7 more)

### Community 69 - "InstallKey"
Cohesion: 0.07
Nodes (16): _active_installations(), analyze(), _empty_view(), payload_evidence(), _payload_resource_id(), _require_amount_view(), _require_diagnostics(), _require_key() (+8 more)

### Community 70 - "operations.py"
Cohesion: 0.18
Nodes (6): CancellationPort, CancelRequestResult, EffectKind, Enforcement, _summary(), TransactionTest

### Community 74 - "StorageAmounts"
Cohesion: 0.09
Nodes (6): DuplicateFootprint, _category_mapping(), _require_count(), ResourceCategory, StorageAmounts, _sum_categories()

### Community 75 - "DuplicateGroup"
Cohesion: 0.19
Nodes (4): DuplicateGroup, PossibleMatch, _require_text(), MatchKind

### Community 77 - "journal.py"
Cohesion: 0.12
Nodes (16): ActivityEntry, JournalConflict, Phase, ReviewStep, Transition, Verification, TargetStamp, Outcome (+8 more)

### Community 78 - "sqlite.py"
Cohesion: 0.17
Nodes (15): load_activity(), _backup(), cache_path(), _check_files(), _check_schema(), _connect_state(), _directory(), _filesystem() (+7 more)

### Community 79 - "interrupt"
Cohesion: 0.22
Nodes (7): Peer, PolicyDecision, interrupt(), apply(), checkpoint(), observe(), plan()

### Community 81 - "DuplicatesTest"
Cohesion: 0.30
Nodes (4): DuplicateService, _normalized_name(), _unique_mappings(), DuplicatesTest

### Community 84 - "ResourceEvidence"
Cohesion: 0.12
Nodes (11): _measurement_parts(), account_resources(), MeasurementMethod, MeasurementQuality, _merge(), _require_text(), ResourceEvidence, AccountingTest (+3 more)

### Community 85 - "permissions.py"
Cohesion: 0.09
Nodes (4): build(), main(), PreviewPackageTest, StartupTest

### Community 86 - "Partition"
Cohesion: 0.12
Nodes (12): prepare_review(), AuthorizedTransactions, Block, Effect, Intent, Plan, check_protection(), EffectEvidence (+4 more)

### Community 91 - "StorageGroup"
Cohesion: 0.21
Nodes (3): StorageGroup, GroupBarRow, GroupSection

### Community 94 - "launcher.py"
Cohesion: 0.16
Nodes (8): DesktopEntry, _current_desktop(), _open_checked(), _spawn(), application_roots(), DesktopReader, _entry(), _system_file()

### Community 97 - "Terminal"
Cohesion: 0.10
Nodes (13): _native_result(), Correlation, RecoveryReader, TransactionPort, ApprovedPlan, Observation, Receipt, Rejected (+5 more)

### Community 101 - "DpkgInventoryTest"
Cohesion: 0.09
Nodes (11): build_inventory(), reader(), _desktop_roots(), owners(), read_details(), DpkgReader, failed(), parse_record() (+3 more)

### Community 105 - "DetailsDrawer"
Cohesion: 0.21
Nodes (7): _alternatives_text(), _attributable_text(), _bytes_text(), _category_text(), DetailsDrawer, read(), _shared_text()

### Community 107 - "InventoryFilters"
Cohesion: 0.14
Nodes (4): read(), receive(), Facet, InventoryFilters

### Community 109 - "matching.py"
Cohesion: 0.14
Nodes (6): MappingRevocation, _matchable(), MatchEvidence, _normalized_name(), _require_review_version(), _require_text()

## Knowledge Gaps
- **58 isolated node(s):** `appdesk`, `Milestone Extend one capability at a time (96–110)`, `Release checks`, `Packaging and tests`, `Distribution plan` (+53 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 565 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **41 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `InstallKey` connect `InstallKey` to `Installation`, `ShellTest`, `ReviewDialogTest`, `InstallationState`, `sqlite.py`, `read_inventory`, `InstallKey`, `LaunchRoute`, `storage.py`, `Installation`, `permissions.py`, `StorageReport`, `StorageService`, `InventoryCriteria`, `InventoryScope`, `operations.py`, `StorageTest`, `InstallationStorage`, `StorageAmounts`, `DuplicateGroup`, `journal.py`, `DuplicatesTest`, `ResourceEvidence`, `Partition`, `CoordinatorTest`, `StorageGroup`, `Terminal`, `launcher.py`, `DpkgInventoryTest`, `IdentityTest`, `matching.py`?**
  _High betweenness centrality (0.178) - this node is a cross-community bridge._
- **Are the 73 inferred relationships involving `InstallKey` (e.g. with `actions_for()` and `DetailsModel`) actually correct?**
  _`InstallKey` has 73 INFERRED edges - model-reasoned connections that need verification._
- **What connects `appdesk`, `Milestone Extend one capability at a time (96–110)`, `Release checks` to the rest of the system?**
  _58 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Installation` be split into smaller, more focused modules?**
  _Cohesion score 0.08521303258145363 - nodes in this community are weakly interconnected._
- **Why does `Partition` connect `Installation` to `ShellTest`, `ReviewDialogTest`, `InstallationState`, `sqlite.py`, `read_inventory`, `InstallKey`, `MappingIndex`, `Installation`, `UpstreamMapping`, `permissions.py`, `StorageService`, `InventoryCriteria`, `InventoryScope`, `operations.py`, `StorageTest`, `journal.py`, `sqlite.py`, `SourceState`, `ResourceEvidence`, `Partition`, `CoordinatorTest`, `Terminal`, `launcher.py`, `DpkgInventoryTest`, `IdentityTest`?**
  _High betweenness centrality (0.103) - this node is a cross-community bridge._
- **Are the 65 inferred relationships involving `Partition` (e.g. with `Binding` and `CapabilityRegistry`) actually correct?**
  _`Partition` has 65 INFERRED edges - model-reasoned connections that need verification._
- **Should `ShellTest` be split into smaller, more focused modules?**
  _Cohesion score 0.05322953923837576 - nodes in this community are weakly interconnected._