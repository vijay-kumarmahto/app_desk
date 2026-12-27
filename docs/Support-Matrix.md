# AppDesk support matrix

**Status snapshot:** Phase 28 · 27 December 2026 · Baseline [Phase 01](Work-Log.md)

**Design basis:** [Development Plan](Development-Plan.md) revision 1, [HLD](HLD.md) revision 3, [LLD](LLD.md) revision 1.2, [SRS](Software%20requirements.md) revision 19

Each row identifies one **build × provider × root × action** combination. Only validated rows permit changes. Read-only rows permit verified inspection or preview. The B1 inventory checks cover system dpkg, host snapd and user Flatpak. All writes remain disabled.

## Status vocabulary

| Status | Meaning | Advertise / execute? | Required evidence to assign or change |
|---|---|---|---|
| **untested** | Feasible for this combination in the plan, but no passing acceptance evidence exists for the exact build, provider, root and action. | No (disabled). | Passing phase acceptance test and nearest regression suite, plus a native/disposable-VM test for any capability that can change state. Record the command, result, environment and evidence location in the work log. |
| **read-only** | Only non-mutating inspection/preview is permitted for this combination; every related mutation stays disabled. | Read/preview only after read evidence passes; never a write. | Contract test for read semantics (empty, unavailable and incomplete distinct), fixture test and native read evidence where applicable. A read-only row never authorizes a writer. Phase 28 is the first scheduled read-only preview gate. |
| **validated** | The exact action passed the required contract, negative/adversarial, native and recovery checks for this combination. | Yes, within the tested scope and provider version. | All prerequisites in the Development Plan row and qualification checklist, including disposable-VM evidence for state changes, refusal tests recorded as unimplemented/unsupported, and a support-matrix evidence entry. |
| **unsupported** | Not available by build, provider, root or product policy, or deliberately withheld. | No (disabled) and must show a reason. | A reason and blocking gate/phase are recorded here. Moving to another status requires a new plan row or explicit qualification with evidence; never fall back to a different provider during execution. |

**Current status usage:** Three inventory rows have read-only evidence. No write action is validated. Absence of a row also means unavailable; it never implies approval.

## Builds

| Build | Target platform | Status at snapshot | Notes |
|---|---|---|---|
| **B1** — Ubuntu 26.04 LTS amd64 native DEB (preview) | Ubuntu 26.04.1 LTS, x86_64 | **read-only** | Phase 28 preview 0.1.0~dev0+preview28.1 passed package and GTK launch checks. The matrix below applies only to B1 on a reference host with the listed provider versions. |
| **B2** — AppDesk Snap build | Snap runtime | **unsupported** | No qualified build or host-visibility evidence. Packaging and Phase 28 checks must be repeated on this build before any row can move to untested/read-only/validated. |
| **B3** — AppDesk Flatpak build | Flatpak runtime | **unsupported** | Same separate-build requirement; host managers and files must be demonstrated accessible per format. |
| **B4** — RPM/DNF or Pacman host build | RPM/Pacman-based distribution | **unsupported** | No qualified host build in phases 01–110 except the provider-extension rows 107–110, which require a separate environment and qualification. |
| Other Ubuntu releases or architectures | non-26.04 amd64 | **unsupported** | Re-run Phase 01 baseline and Phase 28 packaging checks on a new build before enabling any row. |

## Roots

| Root ID | Meaning |
|---|---|
| `user` | Current signed-in user's installation/data root, such as a user Flatpak installation or user local/launcher candidates. |
| `system` | Host system root `/` or native system package database visible to a B1 host process. |
| `named-system` | A named Flatpak system installation root, distinct from the default system installation and from the user root. |
| `snap-host` | Local snapd host state reachable through the snapd API. |
| `sandbox` | A confined AppDesk build that cannot see the host. Host capabilities stay inaccessible/unknown; never reported as host packages. |

## Reference-host provider availability (Phase 01)

Runtime provider presence is separate from build support. A missing provider makes its rows unavailable on that host without approvals; installing a provider later still requires the row's qualification evidence.

| Provider | Phase 01 baseline | Effect on B1 matrix |
|---|---|---|
| dpkg | 1.23.7 (`1.23.7ubuntu1.1`) present | System inventory passed read-only verification in Phase 15. |
| APT | 3.2.2 (`3.2.2ubuntu0.1`) present | Rows are untested pending APT phases; dpkg remains independent inventory authority. |
| snapd / snap | 2.78 (`2.78+ubuntu26.04`) present | Phase 28 checked the local API against the packaged host inventory. |
| Flatpak | **absent** | User inventory was checked using an isolated Flatpak 1.16.6 deployment. Without the optional binding the UI reports the source unavailable. |
| RPM / DNF / Pacman | RPM and Pacman absent, DNF unverified | Provider rows are unsupported for B1. |
| PackageKit | Package `1.3.4` present; `pkcon` absent | Not an advertised provider or second writer for B1; unsupported as a separate executor. |
| AppStream | `appstreamcli` 1.1.2 present | Metadata enrichment only; no installation authority. |
| Local launchers, AppImages, PWA registrations, archives | Host files unverified; no provider implemented | Local rows are untested pending phases 30, 89–91 and 96–97; candidates grant no deletion rights. |

## B1 support matrix (Ubuntu 26.04 amd64 native DEB)

Rows below are B1 host-process combinations only. `untested` rows are disabled until their gate passes; `unsupported` rows remain disabled with the reason shown. Write rows stay disabled regardless of provider availability until their qualification phases pass.

### dpkg — `system` root

| Build | Provider | Root | Action | Status | Gate / reason / evidence |
|---|---|---|---|---|---|
| B1 | dpkg | system | Installed inventory | read-only | [Phase 15](Work-Log.md) verified native keys and states independently of APT. |
| B1 | dpkg | system | Details | untested | Phase 26; metadata/dependency/protection evidence where available. |
| B1 | dpkg | system | Storage analysis | untested | Phases 37–40 plus Debian payload locator qualification. |
| B1 | dpkg | system | Open | untested | Phases 30–32 via verified launcher alias; wrong-root forwarding must block. |
| B1 | dpkg | system | Force stop | untested | Phases 58–60 with stable process handle and exclusive-service evidence. |
| B1 | dpkg | system | Clear cache | unsupported | No qualified Debian/app-specific exclusive cache locator; package name never authorizes home data access. |
| B1 | dpkg | system | Reset | unsupported | No qualified Debian/reset locator; current-user local state only after F04 evidence. |
| B1 | dpkg | system | Uninstall (remove) | unsupported | APT owns removal in phases 98–99. dpkg supplies installed state. |
| B1 | dpkg | system | Uninstall (purge) | unsupported | Purge is not qualified by the development plan; default must refuse. |
| B1 | dpkg | system | Check updates | unsupported | APT owns candidate discovery; dpkg supplies inventory only. |
| B1 | dpkg | system | Apply selected updates | unsupported | APT owns planning/transaction path; dpkg has no writer in AppDesk. |
| B1 | dpkg | system | Catalog search | unsupported | APT owns repository offers. |
| B1 | dpkg | system | Catalog install | unsupported | Repository install routes through APT phases 98/101. |
| B1 | dpkg | system | Local file/URL/archive install | unsupported | Local DEB handoff routes through `providers/local/artifacts.py` and APT phases 89/90/91/98/102. |

### APT — `system` root

| Build | Provider | Root | Action | Status | Gate / reason / evidence |
|---|---|---|---|---|---|
| B1 | APT | system | Installed inventory | unsupported | dpkg is authoritative for Debian installed state; do not create duplicate installed rows. |
| B1 | APT | system | Details | unsupported | Installed identity/details come from dpkg plus optional metadata; no second installation row. |
| B1 | APT | system | Storage analysis | unsupported | System APT cache management is not per-application storage evidence. |
| B1 | APT | system | Open | unsupported | Launch resolution belongs to verified launcher routes, not APT. |
| B1 | APT | system | Force stop | unsupported | Process ownership belongs to process evidence, not APT. |
| B1 | APT | system | Clear cache | unsupported | No per-app APT cache ownership; system package cache is not authorized. |
| B1 | APT | system | Reset | unsupported | APT manages packages, not application local data. |
| B1 | APT | system | Uninstall (remove) | untested | Phases 98–99; APT planner/native enforcement and removal without implicit autoremove. |
| B1 | APT | system | Uninstall (purge) | unsupported | Not qualified; blocked by policy and absence of native purge evidence. |
| B1 | APT | system | Check updates | untested | Phase 68; candidates need origin, architecture, freshness and hold evidence. |
| B1 | APT | system | Apply selected updates | untested | Phases 98 and 100; exact target plus declared dependency changes only. |
| B1 | APT | system | Catalog search | untested | Phase 83; repository provenance required. |
| B1 | APT | system | Catalog install | untested | Phases 98 and 101; one trusted repository install after native enforcement proof. |
| B1 | APT | system | Local DEB install | untested | Phases 89–90 and 98/102; immutable verified object handoff. |
| B1 | APT | system | URL/archive install | unsupported | URL staging reserved for Phase 90; archives remain preview-only (Phase 91). |

### snapd — `snap-host` root

| Build | Provider | Root | Action | Status | Gate / reason / evidence |
|---|---|---|---|---|---|
| B1 | snapd | snap-host | Installed inventory | read-only | Phase 28 packaged comparison against local snapd 2.78 and missing-socket VM checks. |
| B1 | snapd | snap-host | Details | untested | Phase 26; identity, confinement and metadata where available. |
| B1 | snapd | snap-host | Storage analysis | unsupported | No Snap storage locator qualification scheduled in the current plan. |
| B1 | snapd | snap-host | Open | untested | Phases 30–32 via verified launcher route. |
| B1 | snapd | snap-host | Force stop | untested | Phases 58–60 with exclusive process/service evidence. |
| B1 | snapd | snap-host | Clear cache | unsupported | No qualified Snap cache locator; do not infer data paths. |
| B1 | snapd | snap-host | Reset | unsupported | No qualified Snap reset/data locator in current plan; snapshots/retention must be explained separately. |
| B1 | snapd | snap-host | Uninstall | untested | Phases 103–104; retention/snapshot disclosure and lost-response reconciliation required. |
| B1 | snapd | snap-host | Check updates | untested | Phase 70 and 103; reconcile independent automatic refreshes. |
| B1 | snapd | snap-host | Apply selected updates | untested | Phases 103 and 105; constrained refresh only, unsupported revision constraints disabled. |
| B1 | snapd | snap-host | Catalog search | untested | Phase 84; channel/publisher evidence and stale-response rejection. |
| B1 | snapd | snap-host | Catalog install | untested | Phases 103 and 106; confinement review and change-ID reconciliation. |
| B1 | snapd | snap-host | Local file/URL/archive install | unsupported | No Snap writer path for local inputs. |

### Flatpak — `user`, `system` and `named-system` roots

Runtime note: Flatpak is absent on the Phase 01 reference host, so these rows are additionally unavailable there until a compatible Flatpak installation is present and probed. The preview check covers user inventory only.

| Build | Provider | Root | Action | Status | Gate / reason / evidence |
|---|---|---|---|---|---|
| B1 | Flatpak | user | Installed inventory | read-only | Phase 28 user ref comparison with Flatpak 1.16.6 and missing-binding VM checks. |
| B1 | Flatpak | user | Details | untested | Phases 26–27; declared vs effective permissions. |
| B1 | Flatpak | user | Storage analysis | untested | Phases 38–40; unique profile shared across branches. |
| B1 | Flatpak | user | Open | untested | Phases 30–32; copy-specific launcher route. |
| B1 | Flatpak | user | Force stop | untested | Phases 58–60; exclusive process evidence. |
| B1 | Flatpak | user | Clear cache | untested | Phases 61–63 after a qualified Flatpak cache locator and containment check. |
| B1 | Flatpak | user | Reset | untested | Phases 64–65; shared-profile reset blocked, current-user data only. |
| B1 | Flatpak | user | Uninstall | untested | Phases 53–56; first native change, profile retained, one exact user ref. |
| B1 | Flatpak | user | Check updates | untested | Phase 69; installation/branch/origin keyed, missing remote explicit. |
| B1 | Flatpak | user | Apply selected updates | untested | Phase 76; one user-scope update after VM enforcement/verification. |
| B1 | Flatpak | user | Catalog search | untested | Phase 82; configured remotes only, never add Flathub. |
| B1 | Flatpak | user | Catalog install | untested | Phase 87; configured-remote user install with native effect comparison. |
| B1 | Flatpak | user | Local file/URL/archive install | unsupported | Flatpak does not consume generic local artifacts in this plan; route through owning manager only. |
| B1 | Flatpak | system | Installed inventory | untested | Phase 19; system root distinct from user root. |
| B1 | Flatpak | system | Details | untested | Phases 26–27; installation-specific identity. |
| B1 | Flatpak | system | Storage analysis | untested | Phases 38–40; shared profiles across branches if accessible. |
| B1 | Flatpak | system | Open | untested | Phases 30–32; wrong-root forwarding must block. |
| B1 | Flatpak | system | Force stop | untested | Phases 58–60. |
| B1 | Flatpak | system | Clear cache | unsupported | Current-user scope only; system/shared data not eligible without separate qualification. |
| B1 | Flatpak | system | Reset | unsupported | Reset is limited to current-user local state; system/shared profile stays blocked. |
| B1 | Flatpak | system | Uninstall | unsupported | Phase 53–56 qualifies one user ref only; system removal requires separate qualification. |
| B1 | Flatpak | system | Check updates | untested | Phase 69; same remote checks, root kept distinct. |
| B1 | Flatpak | system | Apply selected updates | unsupported | Phase 76 qualifies user scope only; system update needs separate evidence. |
| B1 | Flatpak | system | Catalog search | untested | Phase 82; searchable catalog independent of installation root. |
| B1 | Flatpak | system | Catalog install | unsupported | Phase 87 qualifies configured-remote user install only. |
| B1 | Flatpak | system | Local file/URL/archive install | unsupported | No system writer for local artifacts. |
| B1 | Flatpak | named-system | Installed inventory | untested | Phase 19; named installation roots probed separately. |
| B1 | Flatpak | named-system | Details | untested | Phases 26–27; root identity preserved. |
| B1 | Flatpak | named-system | Storage analysis | untested | Phases 38–40; shared profile detection. |
| B1 | Flatpak | named-system | Open | untested | Phases 30–32; copy-specific route only. |
| B1 | Flatpak | named-system | Force stop | untested | Phases 58–60. |
| B1 | Flatpak | named-system | Clear cache | unsupported | No qualified named-root cleanup or user-owned exclusion. |
| B1 | Flatpak | named-system | Reset | unsupported | Current-user scope only and shared profiles block reset. |
| B1 | Flatpak | named-system | Uninstall | unsupported | Only one exact user ref is qualified in phases 53–56. |
| B1 | Flatpak | named-system | Check updates | untested | Phase 69; equal refs in different roots remain separate. |
| B1 | Flatpak | named-system | Apply selected updates | unsupported | Only user-scope update is qualified in phase 76. |
| B1 | Flatpak | named-system | Catalog search | untested | Phase 82; catalog offers still source-scoped. |
| B1 | Flatpak | named-system | Catalog install | unsupported | User-scope install qualification only in phase 87. |
| B1 | Flatpak | named-system | Local file/URL/archive install | unsupported | No named-root writer for local artifacts. |

### Local evidence and artifacts — `user` root

| Build | Provider | Root | Action | Status | Gate / reason / evidence |
|---|---|---|---|---|---|
| B1 | local/desktop entries | user | Installed inventory candidates | untested | Phases 30 and 96–97; launcher aliases stay candidates until verified; no deletion right. |
| B1 | local/desktop entries | user | Details | untested | Phase 26; unverified fields marked unknown/candidate. |
| B1 | local/desktop entries | user | Storage analysis | unsupported | No verified exclusive root for candidates; do not scan home broadly. |
| B1 | local/desktop entries | user | Open | untested | Phases 30–32; unique verified route only, otherwise disabled. |
| B1 | local/desktop entries | user | Force stop | untested | Phases 58–60; independent process ownership proof required. |
| B1 | local/desktop entries | user | Clear cache | unsupported | No verified exclusive cache root; explicit locator qualification required first. |
| B1 | local/desktop entries | user | Reset | unsupported | No verified exclusive state roots; candidate grants no reset rights. |
| B1 | local/desktop entries | user | Uninstall/remove | unsupported | Candidates and launchers never authorize deletion; PWA reset must not clear browser profile. |
| B1 | local/desktop entries | user | Check updates | unsupported | No update source; future updates require verified matching source. |
| B1 | local/desktop entries | user | Apply selected updates | unsupported | No update writer or matching source. |
| B1 | local/desktop entries | user | Catalog search | unsupported | A file picker/local candidate is not a searchable repository. |
| B1 | local/desktop entries | user | Catalog install | unsupported | Local input path only; no catalog offer. |
| B1 | local/artifacts | user | Local file/URL/archive inspect and preview | untested | Phases 89–91; hash/extension never proves trust; bounded HTTPS, archive escape checks. |
| B1 | local/artifacts | user | Local DEB install | unsupported | Only APT can install the verified artifact into the system root (Phase 102). |
| B1 | local/artifacts | user | Local AppImage/archive installation | unsupported | AppImage inspection only (96); archives preview-only (91); no inferred install/removal root. |
| B1 | local/artifacts | user | URL download install | unsupported | Phase 90 staging only until a matching native writer is qualified. |

### Additional providers and sandboxed builds

| Build | Provider | Root | Action | Status | Gate / reason / evidence |
|---|---|---|---|---|---|
| B1 | RPM/DNF or other RPM managers | system | All inventory/details/storage/launch/stop/cleanup/reset/uninstall/update/catalog/install actions | unsupported | Host is Debian-family and provider absent; phases 107–110 require a separate environment/build. |
| B1 | Pacman | system | All actions | unsupported | Host is Debian-family and provider absent; separate environment qualification required. |
| B1 | PackageKit | system | Any inventory or writer action | unsupported | Not a separate executor or duplicate writer for the dpkg database. |
| B2/B3 or any sandbox build | Any provider | sandbox | All host inventory/details/storage/launch/stop/cleanup/reset/uninstall/update/catalog/install actions | unsupported | Host visibility not demonstrated; sandboxed packages must not be reported as host packages. Rebinding requires per-build Phase 28 and matrix qualification. |

## Proposed amendments (not approved)

These items are recorded as proposed amendments to the SRS. They are **not** approved requirements or validation evidence, and no capability may be enabled from them.

### AM-01 — Proposed SRS §3 non-functional targets

SRS §3 currently states: *"Features pending discussion and approval."* The Development Plan and HLD propose the following targets for review. They remain unapproved until the SRS is explicitly amended.

| Proposed area | Target / acceptance (proposed) | Status |
|---|---|---|
| Responsiveness | On a four-core, 8 GB RAM, SSD reference host with 10,000 records: usable cached view within 2 s; local filtering p95 within 200 ms. Measure cold and warm runs separately; exclude network and authorization time. | Proposed, not approved |
| UX | Keyboard-only use, screen reader, narrow window, high-DPI scaling, light and dark themes, long names, visible focus return and readable error states pass UI §11 checks. | Proposed, not approved |
| Failure isolation | No-backend, slow-source, offline, partial-scan, low-disk and corrupt-cache scenarios show useful results and truthful limitations. | Proposed, not approved |
| Safety | Relevant LLD §10 adversarial scenarios pass; unsupported operations stay disabled; a failed safety test blocks that capability. | Proposed, not approved |
| Delivery | Install, upgrade and remove the built package on a clean VM; verify startup, migrations, retained user state and unaffected unrelated software; record build ID and limitations. | Proposed, not approved |
| Scope | Each advertised action maps to a passing row, build, provider version, installation root and test record; omissions are listed in release notes. | Proposed, not approved |

### AM-02 — Proposed SRS Feature 14a (installation) acceptance

SRS Feature 14 covers source selection only; F14a is an LLD installation subsection, not an approved SRS feature. The following acceptance criteria and supporting contract points are recorded as proposed amendments:

- **Core acceptance (quoted from LLD F14a):** Two trusted sources offer the same app. Choose Flatpak user scope. Only that deployment appears after verification. Replacing a selected DEB after review causes zero submissions.
- **Proposed behavioral scope:** Require an explicit source and eligible scope; re-resolve the exact offer; an identical installed target links to Details; local input validates provenance/format/architecture/trust and binds an immutable artifact fingerprint; display dependencies, origin, scope, space warnings and permission effects; apply the section 3 change protocol; show Installed only after observing the correct instance; keep unverified outcomes in Activity.
- **Proposed safety limits:** Default to HTTPS-only bounded staging with redirect/destination validation; reject missing input, incompatible format/architecture, unsafe archive entries, unknown trust or absent handler; reject absolute paths, traversal, escaping links, special files, oversized expansion and unbounded time; unsupported archives remain preview-only; never treat extension or self-computed hash as publisher identity.
- **Status:** Proposed, not approved; phases 86–91 and 102 remain disabled until implemented and qualified.

## Update rule

When a phase passes, update only the exact affected row(s) and append evidence to the [work log](Work-Log.md). A passing fixture test alone changes no row to `validated`. New builds, provider versions, roots or operations require their own qualification evidence; one successful combination never implies another.

## Phase 22 development evidence · 27 December 2026

The original Phase 15 snapshot covered only dpkg. The current development
shell enables read-only inventory for visible host dpkg and snapd databases
and discovered Flatpak user, default system and named system installations.
Unavailable sources report their own failure and can be retried. See
[Phase 22](Work-Log.md#phase-22--combined-installed-inventory) for native
comparisons, including temporary Flatpak roots. Packaged B1 evidence follows. No write capability has been enabled.

## Phase 28 packaged preview · 27 December 2026

B1 `0.1.0~dev0+preview28.1` exposes read-only inventory. Native comparison
of the extracted DEB used Ubuntu 26.04.1 amd64, dpkg 1.23.7, snapd 2.78
and an isolated Flatpak 1.16.6 user installation. The package tests compared
the keys with dpkg-query, snapd instance names and revisions, and the local
Flatpak ref list. The two offline guest scenarios covered absent snapd and
missing or partial Flatpak coverage. See [the release checks](../packaging/debian/README.md)
and [the work log](Work-Log.md) for evidence and timing limitations.
The development drawer remains available for inspection. This gate does
not qualify every metadata field, additional Flatpak roots, other builds
or any package management action.
