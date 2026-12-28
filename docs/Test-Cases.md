# AppDesk feature test cases

Baseline is the working tree based on `c2159ed`, including local stabilization changes. This is a test specification. A passing regression run alone does not certify every variation below.

## Running the cases

1. Use a disposable Linux test account with the installed project virtual environment, GTK 4 and libadwaita. Run from the repository root. Use temporary XDG directories and fixture databases. Keep real package managers read-only.
2. For desktop checks launch `.venv/bin/appdesk`. For controlled inputs use the test modules listed under each heading. A name such as `jobs` means `tests/test_jobs.py`. Use the corresponding test setup and substitute the listed inputs in a disposable checkout for variations beyond existing assertions. Use fake providers, clocks and dispatch counters for changes, failures and timing. Never remove real packages.
3. Run the suite on a graphical session with local Unix sockets enabled. Append a filter such as `-k paging` to focus a run.

```sh
APPDESK_GUI_TESTS=1 GTK_A11Y=none .venv/bin/pytest tests -v -rs --tb=short
```

4. Treat each listed input as a separate run from a clean baseline. Expected results follow input order. For boundary value analysis (BVA), vary one quantity at a time just below, at and just above each threshold. Use state transitions and valid/invalid classes for unordered choices. Record skipped prerequisites as blocked.

| Case ID and input | Build / environment | Actual result | Pass / Fail / Blocked | Evidence or defect |
| --- | --- | --- | --- | --- |
| | | | | |

## Startup, navigation and preferences

Fixtures — `startup`, `gui`, `preferences`, `architecture`, `preview_package`, `support_matrix`.

| ID | Setup and steps | Expected outcome |
| --- | --- | --- |
| TC-001 | Run both appdesk and python -m appdesk from the venv with --smoke-test under the optional-import guard. | Both exit 0 and print exactly `AppDesk startup OK`. The guard rejects a direct gi import. |
| TC-002 | Start with zero providers. Tab to navigation, use arrows and activate Explore, Installed and Updates. Open Settings. | Each selected page reports unavailable. Installed has zero rows and hides refresh. Settings opens. |
| TC-003 | Enter editor in Explore, switch to Installed, enter terminal, then return. | Installed starts empty of search text. Explore restores editor. Only the active page receives edits. |
| TC-004 | Stall one inventory reader. Switch tabs and move focus while it runs, then release it. | Navigation responds before completion. Completion leaves the selected tab and current focus intact. |
| TC-005 | With a search active, toggle dark mode, reopen, disable in Settings and reopen again. | Search and page survive the toggle. Dark persists through the first restart and light through the second. |
| TC-006 | Set XDG_CONFIG_HOME to an absolute directory, then a relative one. Try missing, invalid JSON and wrong theme values. | Absolute path is used directly. Relative falls back to ~/.config. Invalid or absent settings start light. |
| TC-007 | Pad `{"theme":"dark"}` with trailing ASCII spaces to 4095, 4096 and 4097 bytes. Reload each. | Dark, dark, light. The oversized input is rejected even though the JSON is valid. |
| TC-008 | Replace preferences with a link, FIFO or writable-by-others file. Try loading and saving. Separately fail sync before replacement of a valid file. | Unsafe reads return promptly with light defaults. No linked target changes. Failed pre-commit save preserves previous bytes. |
| TC-009 | Run architecture checks with allowed local imports and forbidden cross-layer imports. Run the support matrix snapshot test. | Allowed imports pass. Forbidden dependencies are detected. Documented support matches the tested snapshot. |
| TC-010 | Build the preview twice using the packaging fixture. Compare archives and inspect the payload. | Identical inputs produce identical bytes and only the intended read-only preview contents. |

## Discovery and provider reads

Fixtures — `capabilities`, `dpkg_inventory`, `flatpak_inventory`, `snap_client`, `snap_inventory`, `contracts/test_inventory.py` under tests.

| ID | Setup and steps | Expected outcome |
| --- | --- | --- |
| TC-011 | Probe zero, one and two accessible roots. Deny one, retry it, then simulate confinement with a host hint. | Only accessible roots supply data. Retry is local. Other users remain isolated. Confinement prevents host probes and bindings. |
| TC-012 | Remove one optional binding, throw a probe error and then a factory error. Restore and retry. | Affected capability reports a sanitized reason. Working sources stay usable. Retry restores the capability. |
| TC-013 | Read dpkg status with amd64 and i386 copies, a requested removal still installed, and residual configuration. Compare to native status without apt. | Architectures stay distinct. Current installed state wins over requested removal. Residual data is excluded from installed counts. |
| TC-014 | Read empty isolated and empty host databases. Repeat with a truncated last stanza, inconsistent architecture and a changing database. | Only the valid empty isolated read establishes absence. Broken or unstable reads cannot erase the last good inventory. |
| TC-015 | For N bytes of valid dpkg output set max_bytes to N−1, N and N+1. Repeat with timeout zero and cancel on the last record. | Incomplete, complete, complete. Timeout and cancellation never publish a successful empty result. |
| TC-016 | Load the same Flatpak ref in user, system and named roots. Add another branch, a runtime and a missing origin. Open details. | Distinct roots and branches remain separate. Runtime and origin-less deployment survive. Details refer to the selected deployment. |
| TC-017 | Fail system discovery, insert an invalid ref, then cancel during an empty listing and during final conversion. | Healthy user deployments survive local failures. Invalid data is reported. Neither cancellation establishes absence. |
| TC-018 | Return a successful empty snapd response, valid chunked JSON, 403, missing socket, malformed JSON and truncated framing. | First two decode successfully. Only valid empty results establish zero. Denial, unavailable transport and malformed replies remain distinguishable without raw exception text. |
| TC-019 | Send a valid N-byte Snap body without Content-Length with caps N−1, N and N+1. Delay headers beyond the total timeout. | Only the undersized cap rejects the complete body. Slow headers consume the same deadline as the body. |
| TC-020 | List parallel Snap instances, a disabled local revision and revision history. Inject conflicting current revisions and one malformed row. | One row per installed instance including disabled, with correct channel and details. History adds no copy. Conflicts degrade coverage and valid unrelated rows survive. |
| TC-021 | Request 999, 1000 and 1001 provider pages at the default budget. End each with a terminal page. Set max_pages to 0 separately. | First two complete. Third stops after 1000 calls with incomplete coverage. Zero raises ValueError before reading. |
| TC-022 | Insert an empty intermediate page, repeat a key, then separately cycle a cursor, invalidate continuation or cancel between pages. | Continue past empty pages, count identical copies once, stop before reissuing a cyclic request. Invalid or cancelled scans cannot certify completeness. |

## Inventory, identity and background jobs

Fixtures — `identity`, `inventory_models`, `inventory_filters`, `inventory_paging`, `jobs`, `projections`, `gui`.

| ID | Setup and steps | Expected outcome |
| --- | --- | --- |
| TC-023 | Rescan one copy, upgrade it, change architecture or root, then remove and reinstall the same version. | Rescan and upgrade retain the slot. Different slots remain distinct. A known lifecycle break invalidates earlier evidence. Without a provider token a hidden reinstall cannot be inferred. |
| TC-024 | Construct a blank identity, contradictory coverage, unexplained failure and partial records with diagnostics. | Invalid combinations are rejected. Valid partial results retain root, generation, predicate and diagnostics. |
| TC-025 | Search empty text, mixed-case name, native ID, verified alias and a missing term. Clear search. | All rows, corresponding matches, then zero matches for the missing term. Clearing restores the inventory. |
| TC-026 | Combine two sources with one scope, type, format and manager. Try remote name as manager. Clear filters with search active. | Choices within a facet combine by union. Facets intersect. No manager is inferred from format or remote. Search survives clearing filters. |
| TC-027 | Refresh a filtered user root after adding a match and renaming another out of scope. Retry and switch tabs. | New match appears. Renamed item remains in full inventory. System rows and active filters survive. |
| TC-028 | Load 0, 1, 2, 99, 100, 101, 199, 200 and 201 matches. Navigate to both ends and back. | Page counts are 0, 1, 1, 1, 1, 2, 2, 2, 3. Final row counts are 0, 1, 2, 99, 100, 1, 99, 100, 1. No next at end or previous at start. Every key appears once going forward. |
| TC-029 | Query three rows with limits −1, 0, 1, 2 and True. Reuse a cursor after changing the view. | First two and Boolean raise ValueError. Valid limits return one and two rows with continuations. Foreign cursor is rejected. |
| TC-030 | Sort both ways by name, source and storage using ties, unknown, 0 and 1 byte. Delete the first visible row and refresh. | Ties use stable ascending keys. Unknown stays last. Zero is known. The next surviving anchor remains visible. |
| TC-031 | Hold generation 1, finish generation 2, then release 1. Repeat with a stalled Snap reader and retry another source. | Only current results publish on the UI thread. Other source results and retries remain responsive. |
| TC-032 | Fill the worker queue, submit another replacement for the same view, detach it and release readers. Separately let a reader exceed its deadline. | Pending replacements coalesce within the bound. Detached callbacks stay silent. Timeout is terminal even after a late success. |
| TC-033 | Seed a complete cache, reopen offline, return partial, failed and filtered reads, then a complete empty generation followed by an older reply. | Cached rows remain identifiable until authoritative replacement. Complete empty persists across restart and stale replies cannot restore removed rows. |
| TC-034 | Set generation to −1, 0, 1 and True on a row and page. | Reject negative and Boolean values. Accept zero and one. |

## Details, launchers and duplicate comparison

Fixtures — `desktop_entries`, `details`, `flatpak_permissions`, `launcher`, `maintenance`, `matching`, `duplicates`, `gui`.

| ID | Setup and steps | Expected outcome |
| --- | --- | --- |
| TC-035 | Associate zero, one and two verified desktop aliases with one copy. Search each alias and compare inventory counts. | Only verified associations provide trusted aliases. Additional launchers never inflate installation count. Discovery executes no commands. |
| TC-036 | Shadow a system launcher with a hidden or untrusted user entry. Deny one directory and fail an ownership lookup. | Shadowed entries grant no launch rights. Other directories remain visible. Unverified candidates stay distinguishable. |
| TC-037 | Open A’s menu, reorder rows, choose Details. Repeat after removing A. Request B before A’s slow reply arrives. | Actions track the original key. No neighbor inherits A’s action. Late A data never overwrites B. |
| TC-038 | Open each architecture’s details. Fail metadata loading, switch tabs, then remove the selected copy during refresh. | Native metadata matches architecture. Failure retains identity. Switching closes the drawer. Disappeared copies offer no stale action. |
| TC-039 | Compare Flatpak declared and effective permissions including a conflicting bus rule, missing effective data and malformed input. Change root or commit. | Sources and conflicts remain distinct. Missing values show unknown. Mismatched evidence never attaches. |
| TC-040 | Open the verified parallel instance using a dispatch spy. Reject once, retry, then simulate timeout and cancellation. | Only the selected instance dispatches directly without shell fallback. Retry issues a fresh request. Failure, timeout and cancellation are distinguishable. |
| TC-041 | Replace the launcher, change its owner, redirect through precedence, or supply an ambiguous, protected, stale or wrong-root copy. | No dispatch occurs in each invalid variant. Management actions stay disabled in read-only inventory. |
| TC-042 | Compare 0, 1, 2 and 3 distinct active keys sharing verified upstream identity across roots. Repeat with inactive rows. | Confirmed group counts are 0, 0, 1, 1 with group sizes 2 and 3. Inactive rows do not contribute. |
| TC-043 | Compare case and Unicode variants and a fork. Add a reviewed mapping, revoke it, then weakly link two confirmed groups. | Names alone yield possible matches. Reviewed evidence confirms with version and provenance. Revocation removes that basis. Weak links never merge confirmed groups. |
| TC-044 | Open duplicate comparison with zero then one group member matching filters. Inspect branches and return to inventory. | Hidden when none match. Otherwise other copies are labeled outside the filter. Branches keep distinct keys. Back restores inventory without writes. |

## Storage measurement and accounting

Fixtures — `storage`, `flatpak_data`, `ownership`, `accounting`, `storage_join`, `storage_report`, `gui`.

| ID | Setup and steps | Expected outcome |
| --- | --- | --- |
| TC-045 | Open Storage analysis before measurement, then publish 120 and 90 MiB exclusive payloads sharing 50 MiB. Open each consumer and filter to one. | No scan is distinguishable from zero. Exclusive total is 210 MiB, shared 50 MiB once. Filtering to the first shows 120 exclusive and shared evidence stays separate. |
| TC-046 | Give one resource unknown, zero, one and two known owners. Repeat its evidence in the same scan and in a different scan. | Only one proven owner qualifies as exclusive. Two share it. Unattributed bytes cannot justify cleanup. Deduplicate within a scan only. |
| TC-047 | Join repeated runtime evidence, overlapping estimates, verified files and unknown sizes. Inject conflicting evidence for one resource. | Runtime is charged once. Estimates and verified amounts stay separate. Unknown contributes no invented bytes. Conflicts are rejected. |
| TC-048 | Measure two Flatpak roots sharing a user app ID, with nested cache and config. Add an inactive row, then remove the fixture profile. | One shared profile charge, no nested double count, no inactive owner. A confirmed missing profile contributes zero. |
| TC-049 | Measure an empty directory, then a file and a hard link. Add a symlink outside the root and simulate another mount on the same device. | Empty measures zero. File allocation equals st_blocks × 512 once. Neither external target nor mount is traversed. Contents remain unchanged. |
| TC-050 | With three direct files set max_entries to 2, 3 and 4. Repeat with 0 and True. | Two files and incomplete coverage, then three files complete twice. Zero and Boolean limits are rejected. |
| TC-051 | Place one file one directory below the root. Set max_depth to −1, 0, 1 and 2. | Invalid, depth-limited, complete, complete. Depth zero visits only the root directory. |
| TC-052 | Deny the entire root, then one subtree. Cancel mid-scan, expire the deadline and finish an old scan after refresh. | Inaccessible root has unknown bytes. Partial traversal preserves measured bytes and diagnostics. Interrupted results never claim completeness. Old results cannot replace current measurements. |
| TC-053 | Compare duplicate footprints with shared dependencies and shared cache. Repeat with incomplete cache coverage and no reclaim evidence. | Group footprint uses the resource union. Shared cache is excluded from exclusive savings. Incomplete estimates and unsupported savings remain unknown. |

## Review, protection and authorization

Fixtures — `contracts/test_transactions.py` under tests, `protection`, `review_dialog`, `coordinator`. Exercise these through the harness even when the desktop has no live change provider.

| ID | Setup and steps | Expected outcome |
| --- | --- | --- |
| TC-054 | Review one exact update, then a refusal, preview-only plan, forced full upgrade, unknown scope and extra update. | Only the exact enforceable update proceeds. Refusal stays visible. No blocked plan can authorize submission. |
| TC-055 | Review uninstall with one selected removal, wrong architecture, duplicate removal and an extra removal. Add ordinary and essential removals to an update. | Only the single selected uninstall passes. Every effect is checked. Unexpected and essential removals block the update. |
| TC-056 | Request optional profile deletion with ownership unknown, shared and exclusively proven. Deselect it and inspect the rebuilt plan. | Only exclusive evidence permits the option. Rebuilding without it removes the data effect. |
| TC-057 | Present a review at 360×520 with and without administrator requirements. Inspect target, version, scope and authorization using keyboard navigation. | Summary can receive focus, identifies exact copy and policy, and distinguishes no additional authorization. Cancel is the safe default. |
| TC-058 | Approve at time 10 with expiry 50. Test 9, 10, 11, 49, 50, 51 and restart at 20. Click Confirm exactly at expiry. | Invalid, valid, valid, valid, invalid, invalid. Restart invalidates prior consent. Expired click invokes no confirmation. |
| TC-059 | Change actor, owner, environment, target, effects or binding after review. Return rebuilds out of order, double confirm, then repeat with cancellation. | Material changes require new review. Only the newest matching plan confirms once. Cancellation ignores late replies. |
| TC-060 | Decline review, deny preflight, then change the plan during preflight. Inspect journal and fake provider calls. | No unconfirmed submission. Decline creates no intent. Replacement cannot inherit earlier confirmation. |
| TC-061 | Supply a forged desktop permission, wrong actor, unavailable policy or Boolean service reply. Change connection, protection or content during the authorization wait. | Service validates independently and fails closed. Wrong actor is rejected before prompting. No dispatch or private diagnostic leakage. |
| TC-062 | Expire consent during pending commit and during service wait. Lose the lock at each stage in separate runs. | Each final check prevents dispatch. Persisted unfinished work remains recoverable. |

## Persistence, coordination, recovery and activity

Fixtures — `cache`, `state`, `projections`, `journal`, `reservations`, `coordinator`, `recovery`, `activity`.

| ID | Setup and steps | Expected outcome |
| --- | --- | --- |
| TC-063 | Create and reopen a cold cache. Migrate a prior schema and interrupt migration. Corrupt a disposable cache or remove its inventory table. | Reopen preserves rows. Migration keeps backup and generation. Failed migration rolls back. Damaged cache can rebuild independently of operation state. |
| TC-064 | Open locked, newer and symlink-to-state caches. Simulate full disk, deferred commit failure and cancellation during projection publication. | No unsafe rebuild or linked write. Every failed publication preserves the prior rows and generation together. |
| TC-065 | Explicitly initialize durable state and reopen. Try missing database with marker or backup, changed marker, orphan journal, corrupt, empty, newer and untrusted state. | Valid state retains identity. Ambiguous or unsafe state is preserved and blocks changes. Read-only inventory remains available. |
| TC-066 | Upgrade old state, then inject migration failure on a fresh copy. Inspect backup and reopen. | Successful upgrade retains identity. Failure rolls back to the prior durable version. |
| TC-067 | Submit 1 then 2 simultaneous requests. Try duplicate and conflicting targets from another process, replace the lock and repeat with missing runtime storage. | One owner at most. No second dispatch or automatic promotion. Replaced lock revokes ownership. Unsafe runtime stays read-only. |
| TC-068 | Write an ordered manifest. Fail the second step, attempt a stale transition, duplicate ID, premature success and missing target on reopen. | No partial manifest or half-closed step. Invalid transitions fail. Missing targets prevent unsafe continuation. |
| TC-069 | Observe the journal from another connection immediately before each fake call. Inspect stored fields after receipt and completion. | Pending intent is durable before submission. Receipt differs from verified outcome. Session credentials, commands and private diagnostics are absent. |
| TC-070 | Fail pending persistence, then separately fail receipt persistence after acceptance. Return a running handle on another run. | Zero submissions on pending failure. Accepted work retains its handle and pauses on receipt failure. Running work is polled without resubmission. |
| TC-071 | Lose the reply under live ownership. Fail the verification reread and attempt a concurrent change. Restore evidence and reconcile. | Original ownership protects verification. Failed reread blocks competing changes. Recovery does not replay the operation. |
| TC-072 | Restart after review, around submission and after acceptance. Try a matching version alone, then original binding and handle with independent evidence. | Review-only work is skipped without reusing consent. Ambiguous work remains unresolved. Accepted work reconnects only to the original job. Version alone cannot prove success. |
| TC-073 | Return provider rejection with no effects, success without postcondition, running and unavailable responses. | Proven rejection closes without effects. Unverified success stays unresolved. Running and unavailable work keep further changes paused. |
| TC-074 | Add one unresolved entry plus 49, 50 and 51 closed entries. Reopen Activity using the read-only reader. | 50, 51 and 51 entries respectively. Unresolved stays first. At most 50 closed entries appear. Reading does not mutate state. |
| TC-075 | Dismiss the activity notification, reopen Activity and retry while another owner holds the gate. Release it and retry with verified success requiring restart. | First retry reports incomplete without disturbing the owner. Final retry shows success and restart requirement and hides retry. |
