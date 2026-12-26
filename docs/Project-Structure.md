# AppDesk | Project structure

**Repository design · Python, GTK4 and Libadwaita · Companion to AppDesk-HLD.md**

Use one installable Python package under `src/appdesk/`. Organize the UI by screen, application code by user task, domain code by rule and infrastructure by Linux integration. A developer adding Snap support should find the Snap-specific code in one folder. A developer changing uninstall confirmation should find one workflow shared by all sources.

## 1. Repository layout

The following paths describe the target repository. Add modules as their first use case is implemented. The tree omits routine `__init__.py` files below the package root. Keep package initializers free of optional backend imports.

```text
appdesk/
├── pyproject.toml                 # Build, dependencies, entry point and test settings
├── README.md                      # Setup, run, test and supported environments
├── .gitignore
├── docs/
│   ├── Software requirements.md
│   ├── AppDesk-HLD.md
│   ├── AppDesk-Project-Structure.md
│   ├── AppDesk UI-UX Design.md
│   └── prototype/
│       └── index.html             # Visual reference only
├── src/
│   └── appdesk/
│       ├── __init__.py
│       ├── __main__.py            # Entry point for python -m appdesk
│       ├── bootstrap.py           # Create and connect concrete dependencies
│       ├── presentation/
│       ├── application/
│       ├── domain/
│       ├── infrastructure/
│       └── resources/
├── packaging/                     # Linux distribution and desktop integration
└── tests/
```

Define the installed `appdesk` GUI entry point and `python -m appdesk` to call the same `main()`. Keep mandatory GUI dependencies, optional backend bindings and development tools separate. Distribution packages supply required system libraries. Never install a package manager at startup.

## 2. Presentation

All paths in sections 2–5 are relative to `src/appdesk/`.

```text
presentation/
├── main_window.py                 # Header, navigation, menu and tab state
├── explore/
│   ├── page.py                    # Search, source selector and catalog
│   └── banner.py                  # Thumbnail and release highlights
├── installed/
│   ├── page.py                    # Inventory, filters and context menu
│   ├── details.py                 # Installation-specific drawer
│   ├── storage.py                 # On-demand storage analysis
│   └── duplicates.py              # Compare copies and choose a target
├── updates/
│   ├── page.py                    # Check, select, review and apply
│   └── table_model.py             # Libadwaita row state keyed by installation ID
├── shared/
│   ├── filters.py                 # Source, type, scope and sort controls
│   ├── review_dialog.py           # Plan, effects and confirmation
│   └── activity.py                # Progress and per-target outcomes
├── settings.py                    # Theme, history and source diagnostics
└── jobs.py                        # Dispatch work and deliver results to Libadwaita
resources/
├── icons/
├── styles/
└── translations/
```

The window starts even with no package backends. Widgets send typed requests, display capability reasons and render results on the Libadwaita thread. Keep selection semantics out of the table model. The context menu and details drawer request the same actions for the same installation ID.

## 3. Application

```text
application/
├── ports/
│   ├── discovery.py               # Probe, inventory, catalog and update readers
│   ├── transactions.py            # Plan, apply, observe and optional cancel
│   ├── desktop.py                 # Launch, process, data, storage and permission ports
│   └── persistence.py             # Projections, preferences and journal interfaces
├── capabilities.py                # Resolve eligible bindings from a snapshot
├── catalog.py                     # Offers, source selection and release metadata
├── recommendations.py             # Local history and ranking
├── inventory.py                   # Scoped refresh, reconciliation and filters
├── details.py                     # Assemble evidence and eligible actions
├── maintenance.py                 # Open, force stop, clear cache and reset
├── storage.py                     # Schedule scans and aggregate measurements
├── duplicates.py                  # Group installations for review
├── updates.py                     # Checks, selection snapshots and batch requests
└── operations/
    ├── planning.py                # Install, uninstall, update and maintenance plans
    ├── coordinator.py             # Review, reserve, authorize, dispatch and observe
    ├── reservations.py            # Coordinate overlapping AppDesk operations
    └── recovery.py                # Reconcile unfinished work after restart
```

A port is a small Python interface describing one capability. A file may contain several related `Protocol` definitions. A read-only provider implements only the readers it supports. Keep the coordinator responsible for sequencing. Put provider-specific commands in infrastructure and eligibility rules in the domain.

## 4. Domain

```text
domain/
├── identity.py                    # Application, offer and installation identifiers
├── software.py                    # Package, installation and update candidate facts
├── capabilities.py                # Availability, scope, reason and freshness
├── evidence.py                    # Coverage, confidence, provenance and generation
├── operations.py                  # Immutable plan, effects, receipt and outcome
├── protection.py                  # Protected packages and permitted changes
├── ownership.py                   # Exclusive, shared and unknown ownership
├── matching.py                    # Confirmed and possible duplicate rules
└── accounting.py                  # Shared resource and storage calculations
```

Domain rules use plain Python values. They never open a database, start a process, import GTK4 or Libadwaita or inspect the filesystem. An application group is for browsing. An installation key identifies the exact target. A data path or process needs its own ownership evidence.

## 5. Infrastructure

```text
infrastructure/
├── environment.py                 # Host, sandbox, user, roots and visibility
├── providers/
│   ├── debian/
│   │   ├── probe.py               # Check dpkg and APT independently
│   │   ├── dpkg_inventory.py      # Installed, residual and broken states
│   │   ├── apt_catalog.py         # Repository offers
│   │   ├── apt_updates.py         # Candidate versions and origin
│   │   ├── apt_planner.py         # Resolve dependency effects
│   │   └── transactions.py        # Supported native writer and observer
│   ├── snap/
│   │   ├── probe.py               # Check snapd API reachability
│   │   ├── client.py              # Local snapd API transport
│   │   ├── inventory.py
│   │   ├── catalog.py
│   │   ├── updates.py
│   │   ├── transactions.py        # Plan, submit and track native changes
│   │   └── data.py                # Snap-specific data locations
│   ├── flatpak/
│   │   ├── probe.py               # Binding and installation accessibility
│   │   ├── inventory.py           # User, system and named installations
│   │   ├── catalog.py             # Remotes and offers
│   │   ├── updates.py
│   │   ├── transactions.py        # Ref-bound transactions and runtimes
│   │   ├── permissions.py
│   │   └── data.py
│   └── local/
│       ├── desktop_entries.py     # Launcher evidence
│       ├── appimage.py            # Portable application candidates
│       └── artifacts.py           # Selected file identity and format checks
├── linux/
│   ├── commands.py                 # Bounded command execution for CLI bindings
│   ├── authorization.py            # Native authorization integration
│   ├── launcher.py                 # Verified desktop launch routes
│   ├── processes.py                # Process identity and ownership evidence
│   ├── filesystem.py               # Constrained traversal and cleanup
│   └── storage.py                  # Measurement and resource identity
├── metadata/
│   └── appstream.py                # Shared catalog metadata normalization
└── persistence/
    ├── sqlite.py                   # Connections, transactions and migrations
    ├── projections.py              # Rebuildable catalog and inventory views
    ├── journal.py                  # Durable intent, native receipts and outcomes
    ├── preferences.py              # Settings and local search history
    └── migrations/
        ├── state/
        │   └── 001_initial.sql
        └── cache/
            └── 001_initial.sql
```

### Provider boundaries

- **Debian** keeps APT and dpkg together because they operate on the same Debian installation state. APT availability and dpkg inventory access are checked separately. Local DEB inputs route to this provider after verification.
- **Snap and Flatpak** own their native API calls and installation-specific behavior. A transactions module may contain separate planner, executor and observer classes. Split the file when these implementations grow independently.
- **Local discovery** can report a candidate without granting permission to delete or reset it. An artifact reader delegates a supported package to the owning manager.
- **Linux utilities** supply reusable low-level operations. Providers determine which resources belong to an installation. Domain rules decide whether the evidence permits the requested action.

Register built-in factories in `bootstrap.py`. Load optional bindings inside their factories or probes. If a binding is missing, publish its unavailable reason and continue loading other providers. The application receives only the interfaces it needs.

## 6. Packaging and tests

```text
packaging/
├── desktop/
│   ├── appdesk.desktop
│   └── appdesk.metainfo.xml
├── debian/                         # Native DEB packaging
└── rpm/                            # RPM packaging when supported
tests/
├── unit/
│   ├── domain/
│   └── application/
├── contracts/
│   ├── test_inventory.py           # Empty, incomplete and inaccessible reads
│   └── test_transactions.py        # Scope, outcomes and cancellation semantics
├── integration/
│   ├── providers/
│   ├── linux/
│   └── persistence/
├── ui/
│   ├── test_navigation.py
│   └── test_selection.py
├── scenarios/
│   ├── test_no_backends.py
│   ├── test_shared_profile.py
│   └── test_interrupted_update.py
├── fixtures/                       # Synthetic package records and API responses
└── test_architecture.py            # Enforce import boundaries
```

Run unit and contract suites with fixtures. Test native changes in disposable systems. Packaging a DEB or RPM is independent of implementing support for managing other packages of that format. Add a privileged helper only when a specific operation needs one and its restricted interface has been reviewed.

## 7. Dependency rules

| Code location | Allowed project dependencies |
|---|---|
| domain | Other domain modules |
| application | Domain and application interfaces |
| presentation | Application requests, results and domain value types |
| infrastructure | Domain types and application ports |
| bootstrap.py | All layers for wiring |
| __main__.py | Bootstrap entry point |

Use the architecture test to reject imports that cross these boundaries. A Libadwaita widget must never import a Snap client. An application use case must never instantiate a SQLite repository. Provider modules must never import one another to perform a fallback write.

## 8. Where each SRS feature belongs

| Features | Application owner | Supporting code |
|---|---|---|
| 1, 9, 10 · Discovery, filtering, refresh | inventory.py | Provider readers, evidence and projections |
| 2, 3, 4, 8 · Open, cache, reset, force stop | maintenance.py | Ownership, Linux operations and source-specific locators |
| 5 · Uninstall | operations/planning.py and coordinator.py | Protection and native transactions |
| 6, 7 · Details and quick actions | details.py | Capability resolution and shared action handlers |
| 11–13 · Select, check and apply updates | updates.py and operations/ | Provider queries, transaction journal and recovery |
| 14, 15 · Source selection, installation and banners | catalog.py and operations/ | Native offers, AppStream metadata and planners |
| 16 · Recommendations | recommendations.py | Preferences and local history |
| 17 · Storage analysis | storage.py | Accounting and Linux measurements |
| 18 · Duplicate detection | duplicates.py | Matching and installation identity |

## 9. Runtime files outside the repository

| Default location | Contents | Recovery behavior |
|---|---|---|
| `~/.config/appdesk/` | User preferences | Use defaults when absent |
| `~/.local/state/appdesk/state.db` | Operation journal and private history in separate tables | Reconcile pending work before conflicting changes. Clearing history leaves the journal intact. |
| `~/.cache/appdesk/cache.db` | Catalog, inventory and measurements | Rebuild from providers |
| `~/.cache/appdesk/artwork/` | Bounded image cache | Evict and fetch again |

Honor XDG directory overrides. Keep user databases, native command output and actual application data out of version control.

## 10. Implementation sequence

1. **Prove startup and inventory.** Build the entry point, wiring, window, Installed page, inventory port, identity and coverage types, and a read-only dpkg reader. Test both a missing reader and a valid empty database.
2. **Prove extensibility.** Add a second reader such as Flatpak. Verify that neither the Installed page nor the inventory workflow needs a provider-specific branch.
3. **Prove one safe change.** Implement a single supported operation with review, authorization, journaling and recovery. Test interruption and denial before enabling more writers.
4. **Expand by feature.** Introduce the remaining screens, providers and optional files as their behavior becomes testable. For a new provider such as Pacman, add its infrastructure package, factory registration and tests. Introduce a new contract only when the operation has genuinely different semantics.
