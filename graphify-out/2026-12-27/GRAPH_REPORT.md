# Graph Report - App_Desk  (2026-12-27)

## Corpus Check
- 142 files · ~101,425 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 7 file(s) not represented in the graph (top: (none) 4, .desktop 1, .tsv 1)

## Summary
- 1898 nodes · 5506 edges · 114 communities (61 shown, 53 thin omitted)
- Extraction: 76% EXTRACTED · 24% INFERRED · 0% AMBIGUOUS · INFERRED: 1346 edges (avg confidence: 0.91)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `a30e7f5e`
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
- SnapdClient
- Capability Registry
- InstallKey
- Minimum contract semantics
- Installed — software inventory
- MappingIndex
- page.py
- Updates — software maintenance
- LaunchRoute
- README.md
- RecoveryTest
- InstalledPage
- storage.py
- InventoryScope
- SnapInventoryTest
- UpstreamMapping
- Partition
- AppDesk support matrix
- JournalStep
- StorageReport
- StorageService
- B1 support matrix (Ubuntu 26.04 amd64 native DEB)
- InventoryCriteria
- Phase 20.1 — Stabilization and quality assurance
- StorageView
- jobs.py
- application/storage.py
- InstallKey
- StorageTest
- accounting.py
- StorageAmounts
- DuplicateGroup
- DpkgReader
- journal.py
- sqlite.py
- Observation
- test_support_matrix.py
- DuplicatesTest
- StartupTest
- account_resources
- permissions.py
- Partition
- read_inventory
- CoordinatorTest
- ApprovedPlan
- StorageGroup
- StateTest
- Terminal
- launcher.py
- probe_environment
- InventoryFilters
- Terminal
- DuplicateFootprint
- _require_ids
- bootstrap.py
- DpkgInventoryTest
- DesktopEntryTest
- SnapClientTest
- LauncherTest
- DetailsDrawer
- StorageView
- ._start
- IdentityTest
- MappingRevocation
- _DeadlineSocket
- ._show_page
- ._display_storage_text
- ._display_storage_tooltip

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
- `Phase 37 — Read-only root storage measurement` --references--> `ResourceEvidence`  [INFERRED]
  docs/Work-Log.md → src/appdesk/domain/accounting.py
- `Phase 22 — Combined Installed inventory` --references--> `build_sources()`  [INFERRED]
  docs/Work-Log.md → src/appdesk/bootstrap.py
- `Phase 38 — Flatpak profiles and resource ownership` --references--> `Ownership`  [INFERRED]
  docs/Work-Log.md → src/appdesk/domain/ownership.py
- `Phase 38 — Flatpak profiles and resource ownership` --references--> `OwnershipState`  [INFERRED]
  docs/Work-Log.md → src/appdesk/domain/ownership.py
- `Phase 39 — Joined payload and data storage evidence` --references--> `DetailsModel`  [INFERRED]
  docs/Work-Log.md → src/appdesk/application/details.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **App Desk Documentation Set** — readme_srs, readme_hld, readme_lld, readme_project_structure, readme_ui_ux_design, readme_development_plan, readme_work_log [EXTRACTED 1.00]
- **Safe native change review, gate, journal and recovery lifecycle** — docs_hld_transaction_coordinator, docs_hld_transaction_protocol, docs_lld_change_gate, docs_lld_approved_plan, docs_lld_journal, docs_lld_adversarial_matrix [EXTRACTED 1.00]
- **AppDesk three-module architecture over layered core** — docs_software_requirements_explore_module, docs_software_requirements_installed_module, docs_software_requirements_updates_module, docs_hld_presentation_layer, docs_hld_application_layer, docs_hld_domain_layer [INFERRED 0.85]
- **Phase 01 Environment Baseline and Safety Policy** — readme_development_baseline, readme_ubuntu_26_04_baseline, readme_pygobject_gtk_libadwaita, readme_safety_baseline, readme_development_plan [INFERRED 0.85]
- **Shared-resource accounting across storage and duplicate analysis** — docs_lld_f17_storage, docs_lld_f18_duplicates, docs_lld_resource_accounting, docs_software_requirements_feature_17_storage_analysis, docs_software_requirements_feature_18_duplicates [INFERRED 0.85]

## Communities (114 total, 53 thin omitted)

### Community 0 - "DuplicateReport"
Cohesion: 0.25
Nodes (3): DuplicateGroupCard, DuplicatesView, PossibleMatchCard

### Community 1 - "Installation"
Cohesion: 0.07
Nodes (19): Binding, CapabilityRegistry, InventoryService, expired(), link_launchers(), SortOrder, InventoryReader, InventoryStore (+11 more)

### Community 3 - "Explore module"
Cohesion: 0.15
Nodes (17): Milestone Discovery content (92–95), Milestone Explore and installation (81–91), F14 Software installation source selection (LLD), F14a Install from catalog, file or URL (LLD), F15 Featured application banners (LLD), F16 Recommendations and discovery (LLD), Context-aware search, Explore module (+9 more)

### Community 4 - "Project Overview & Documentation"
Cohesion: 0.16
Nodes (13): App Desk, Development Baseline (Phase 01), Development Plan, Getting Started, High-Level Design, Low-Level Design, Supported Application Formats and Package Managers, Project Structure (+5 more)

### Community 5 - "ShellTest"
Cohesion: 0.06
Nodes (21): DetailsModel, DetailsService, Metadata, PermissionEvidence, Preferences, MainWindow, open_in_drawer(), wait() (+13 more)

### Community 6 - "Transaction Coordinator"
Cohesion: 0.16
Nodes (16): Milestone Apply selected updates (75–80), First exposure to users (phase 56), Milestone First native change (53–57), First native package change (phase 54), Milestone Safe change infrastructure (42–52), Concurrency and scope reservations, Privilege boundary and polkit authorization, Transaction Coordinator (+8 more)

### Community 7 - "ReviewDialogTest"
Cohesion: 0.14
Nodes (3): _label(), ReviewDialog, ReviewDialogTest

### Community 8 - "AppDesk support matrix"
Cohesion: 0.04
Nodes (48): AppDesk work log, Development environment consolidation, Phase 01 — Scope, Phase 02 — Support matrix, Phase 03 — Package and startup, Phase 04 — Import boundaries, Phase 05 — Main window, Phase 06 — Per-tab search and focus (+40 more)

### Community 9 - ".__init__"
Cohesion: 0.22
Nodes (5): OpenController, finished(), worker(), read(), receive()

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
Cohesion: 0.11
Nodes (7): validate_generation(), InstallationState, optional_bytes(), _record(), _record(), SnapInstallation, _text()

### Community 32 - "sqlite.py"
Cohesion: 0.09
Nodes (10): InventoryCache, load_inventory(), _partition_id(), publish_inventory(), _rows(), start_scan(), open_cache(), CacheTest (+2 more)

### Community 36 - "Persistence lifetime rules"
Cohesion: 0.17
Nodes (13): First release candidate (phase 28), Milestone Reliable refresh and more providers (16–28), Persistence lifetime rules, Scale envelope and failure isolation, SQLite local persistence, F09 Filter and sort (LLD), F10 Context-aware refresh (LLD), Persistence ports (persistence.py) (+5 more)

### Community 37 - "installed/duplicates.py"
Cohesion: 0.19
Nodes (10): DuplicateCopy, _amount_text(), _copy_lines(), _copy_storage_text(), CopyRow, _display_name(), _expected_savings_text(), _mapping_text() (+2 more)

### Community 38 - "SnapdClient"
Cohesion: 0.13
Nodes (6): _CorruptCache, SnapdClient, SnapdResponseError, probe_snapd(), SnapdProbe, SnapdStatus

### Community 39 - "Capability Registry"
Cohesion: 0.11
Nodes (19): Application Layer, APT Providers, Capability Registry, Capability snapshot, Domain Layer, Environment Detection, Flatpak Providers, Local Software Providers (+11 more)

### Community 41 - "InstallKey"
Cohesion: 0.11
Nodes (11): Phase 38 — Flatpak profiles and resource ownership, FlatpakDataMap, FlatpakDataRoot, FlatpakProfile, _home_directory(), map_profiles(), _require_absolute_path(), _require_owners() (+3 more)

### Community 42 - "Minimum contract semantics"
Cohesion: 0.14
Nodes (14): Milestone First real inventory (08–15), First useful result (phase 15), Minimum contract semantics, Identity and data ownership, ArtifactRef, F01 Unified discovery (LLD), Partition, InstallKey, TargetStamp value objects, InstallKey (+6 more)

### Community 43 - "Installed — software inventory"
Cohesion: 0.14
Nodes (16): Milestone Understand installed copies (29–41), Storage accounting rule, F06 Details and storage information (LLD), F07 Quick actions (LLD), F17 Storage analysis (LLD), F18 Duplicate detection (LLD), Resource accounting and shared buckets, Feature 17 — Application Storage Analysis (+8 more)

### Community 44 - "MappingIndex"
Cohesion: 0.21
Nodes (4): IdentityEvidence, MappingIndex, MatchEvidence, MatchingTest

### Community 45 - "page.py"
Cohesion: 0.11
Nodes (9): source_label(), InventoryPage, RootServices, _column(), bind(), _scope_text(), SourceState, _visible_rows() (+1 more)

### Community 46 - "Updates — software maintenance"
Cohesion: 0.18
Nodes (12): Milestone Update discovery and selection (67–74), F11 Update filtering, sorting and selection (LLD), F12 Check for updates (LLD), Feature 11 — Update Filtering, Sorting and Selection, Feature 12 — Check for Updates, Accessibility requirements, Design gaps and recommendations, State and notification system (+4 more)

### Community 48 - "LaunchRoute"
Cohesion: 0.12
Nodes (10): actions_for(), QuickAction, MaintenanceService, Launcher, LaunchResult, LaunchRoute, LaunchStatus, LinuxLauncher (+2 more)

### Community 50 - "RecoveryTest"
Cohesion: 0.10
Nodes (7): Phase 46 — Exclusive session ownership, change_session(), change_owner(), _claim(), Reader, RecoveryTest, ReservationTest

### Community 53 - "storage.py"
Cohesion: 0.07
Nodes (17): Phase 39 — Joined payload and data storage evidence, InstallationStorage, _evidence(), _excluded_paths(), measure_root(), unavailable(), measure_roots(), _mount_id() (+9 more)

### Community 54 - "InventoryScope"
Cohesion: 0.19
Nodes (4): InventoryScope, FlatpakReader, deployment(), FlatpakInventoryTest

### Community 55 - "SnapInventoryTest"
Cohesion: 0.27
Nodes (3): SnapReader, snap(), SnapInventoryTest

### Community 56 - "UpstreamMapping"
Cohesion: 0.15
Nodes (4): MappingProvenance, _require_review_version(), _require_text(), UpstreamMapping

### Community 57 - "Partition"
Cohesion: 0.21
Nodes (6): Partition, _binding(), FlatpakProbe, FlatpakRoot, probe_flatpak(), FlatpakPermissionsTest

### Community 58 - "AppDesk support matrix"
Cohesion: 0.18
Nodes (11): AM-01 — Proposed SRS §3 non-functional targets, AM-02 — Proposed SRS Feature 14a (installation) acceptance, AppDesk support matrix, Builds, Phase 22 development evidence · 27 December 2026, Phase 28 packaged preview · 27 December 2026, Proposed amendments (not approved), Reference-host provider availability (Phase 01) (+3 more)

### Community 59 - "JournalStep"
Cohesion: 0.10
Nodes (10): Coordinator, Recovery, verified_result(), ChangeGate, Decision, Reservation, Journal, JournalStep (+2 more)

### Community 60 - "StorageReport"
Cohesion: 0.07
Nodes (16): StorageConsumer, StorageReport, ResourceCategory, _as_of_text(), BreakdownBar, _bytes_text(), _consumer_storage_text(), _consumer_storage_tooltip() (+8 more)

### Community 61 - "StorageService"
Cohesion: 0.12
Nodes (11): Phase 40 — On-demand filtered storage analysis, _copy(), _copy_storage(), join_storage(), StorageJoin, StorageService, Coverage, flatpak_item() (+3 more)

### Community 62 - "B1 support matrix (Ubuntu 26.04 amd64 native DEB)"
Cohesion: 0.29
Nodes (7): Additional providers and sandboxed builds, APT — `system` root, B1 support matrix (Ubuntu 26.04 amd64 native DEB), dpkg — `system` root, Flatpak — `user`, `system` and `named-system` roots, Local evidence and artifacts — `user` root, snapd — `snap-host` root

### Community 63 - "InventoryCriteria"
Cohesion: 0.12
Nodes (9): filter_inventory(), InventoryCriteria, InventoryView, _normalized(), RowCursor, RowPage, InventorySource, InventoryFiltersTest (+1 more)

### Community 64 - "Phase 20.1 — Stabilization and quality assurance"
Cohesion: 0.67
Nodes (3): Phase 20.1 — Stabilization and quality assurance, Repairs in implementation order, Validation and evidence

### Community 68 - "jobs.py"
Cohesion: 0.06
Nodes (15): _Job, JobResult, Key, Reader, ReadJobs, finished(), ReadRequest, Receiver (+7 more)

### Community 69 - "application/storage.py"
Cohesion: 0.12
Nodes (17): _active_installations(), analyze(), _empty_view(), _measurement_parts(), payload_evidence(), _payload_resource_id(), _require_amount_view(), _require_diagnostics() (+9 more)

### Community 70 - "InstallKey"
Cohesion: 0.14
Nodes (7): InstallKey, classify_ownership(), Ownership, OwnershipState, _validate_owners(), key(), OwnershipTest

### Community 72 - "accounting.py"
Cohesion: 0.23
Nodes (7): _aggregate(), _require_text(), _alternatives_text(), _attributable_text(), _bytes_text(), _category_text(), _shared_text()

### Community 74 - "StorageAmounts"
Cohesion: 0.14
Nodes (4): _category_mapping(), _require_count(), StorageAmounts, _sum_categories()

### Community 75 - "DuplicateGroup"
Cohesion: 0.16
Nodes (5): DuplicateGroup, PossibleMatch, _require_text(), MatchKind, _normalized_name()

### Community 76 - "DpkgReader"
Cohesion: 0.23
Nodes (4): reader(), owners(), read_details(), DpkgReader

### Community 77 - "journal.py"
Cohesion: 0.10
Nodes (15): ActivityEntry, JournalConflict, Phase, ReviewStep, Verification, load_activity(), Outcome, _effects() (+7 more)

### Community 78 - "sqlite.py"
Cohesion: 0.19
Nodes (14): _backup(), cache_path(), _check_files(), _check_schema(), _connect_state(), _directory(), _filesystem(), has_state_evidence() (+6 more)

### Community 79 - "Observation"
Cohesion: 0.11
Nodes (11): _native_result(), Correlation, RecoveryReader, Observation, correlate(), FakeWriter, interrupt(), apply() (+3 more)

### Community 81 - "DuplicatesTest"
Cohesion: 0.14
Nodes (7): _active(), DuplicateReport, DuplicateService, _normalized_name(), _resolve_join(), _unique_mappings(), DuplicatesTest

### Community 84 - "account_resources"
Cohesion: 0.26
Nodes (5): account_resources(), _merge(), AccountingTest, key(), resource()

### Community 85 - "permissions.py"
Cohesion: 0.08
Nodes (8): build(), _context(), _policy(), _query(), query(), _selector(), main(), PreviewPackageTest

### Community 86 - "Partition"
Cohesion: 0.11
Nodes (16): prepare_review(), TargetStamp, Block, Effect, EffectKind, Enforcement, Intent, Plan (+8 more)

### Community 87 - "read_inventory"
Cohesion: 0.19
Nodes (4): read_inventory(), finish(), FixtureReader, InventoryContractTest

### Community 91 - "StorageGroup"
Cohesion: 0.21
Nodes (3): StorageGroup, GroupBarRow, GroupSection

### Community 94 - "launcher.py"
Cohesion: 0.23
Nodes (6): _current_desktop(), _open_checked(), _spawn(), application_roots(), _entry(), _system_file()

### Community 95 - "probe_environment"
Cohesion: 0.24
Nodes (3): RootAccess, probe_environment(), CapabilityTest

### Community 97 - "Terminal"
Cohesion: 0.10
Nodes (12): AuthorizedTransactions, CancellationPort, TransactionPort, ApprovedPlan, CancelRequestResult, Receipt, Rejected, Uncertain (+4 more)

### Community 100 - "bootstrap.py"
Cohesion: 0.21
Nodes (10): build_inventory(), build_sources(), _desktop_roots(), _flatpak_roots(), main(), _service(), read_permissions(), DesktopReader (+2 more)

### Community 101 - "DpkgInventoryTest"
Cohesion: 0.15
Nodes (5): failed(), parse_record(), probe_dpkg(), DpkgInventoryTest, decode()

## Knowledge Gaps
- **58 isolated node(s):** `appdesk`, `Milestone Extend one capability at a time (96–110)`, `Release checks`, `Packaging and tests`, `Distribution plan` (+53 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 567 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **53 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `InstallKey` connect `InstallKey` to `Installation`, `ShellTest`, `ReviewDialogTest`, `InstallationState`, `sqlite.py`, `InstallKey`, `MappingIndex`, `LaunchRoute`, `storage.py`, `Partition`, `StorageReport`, `StorageService`, `InventoryCriteria`, `StorageView`, `application/storage.py`, `StorageTest`, `accounting.py`, `DuplicateGroup`, `journal.py`, `DuplicatesTest`, `account_resources`, `Partition`, `read_inventory`, `CoordinatorTest`, `StorageGroup`, `Terminal`, `launcher.py`, `Terminal`, `DuplicateFootprint`, `_require_ids`, `DpkgInventoryTest`, `IdentityTest`?**
  _High betweenness centrality (0.168) - this node is a cross-community bridge._
- **Are the 73 inferred relationships involving `InstallKey` (e.g. with `actions_for()` and `DetailsModel`) actually correct?**
  _`InstallKey` has 73 INFERRED edges - model-reasoned connections that need verification._
- **What connects `appdesk`, `Milestone Extend one capability at a time (96–110)`, `Release checks` to the rest of the system?**
  _58 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Installation` be split into smaller, more focused modules?**
  _Cohesion score 0.07330827067669173 - nodes in this community are weakly interconnected._
- **Why does `Partition` connect `Partition` to `Installation`, `ShellTest`, `ReviewDialogTest`, `InstallationState`, `sqlite.py`, `InstallKey`, `MappingIndex`, `page.py`, `InventoryScope`, `UpstreamMapping`, `StorageService`, `InventoryCriteria`, `jobs.py`, `InstallKey`, `StorageTest`, `DpkgReader`, `journal.py`, `account_resources`, `Partition`, `read_inventory`, `CoordinatorTest`, `Terminal`, `launcher.py`, `probe_environment`, `Terminal`, `_require_ids`, `bootstrap.py`, `DpkgInventoryTest`, `DesktopEntryTest`, `LauncherTest`, `IdentityTest`?**
  _High betweenness centrality (0.096) - this node is a cross-community bridge._
- **Are the 65 inferred relationships involving `Partition` (e.g. with `Binding` and `CapabilityRegistry`) actually correct?**
  _`Partition` has 65 INFERRED edges - model-reasoned connections that need verification._
- **Should `ShellTest` be split into smaller, more focused modules?**
  _Cohesion score 0.06473953628425173 - nodes in this community are weakly interconnected._