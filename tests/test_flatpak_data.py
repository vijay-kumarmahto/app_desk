from dataclasses import replace
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from appdesk.domain.accounting import ResourceCategory, account_resources
from appdesk.domain.evidence import Coverage
from appdesk.domain.identity import InstallKey, Partition
from appdesk.domain.ownership import OwnershipState
from appdesk.domain.software import Installation, InstallationState
from appdesk.infrastructure.linux.storage import measure_root
from appdesk.infrastructure.providers.flatpak import data
from appdesk.infrastructure.providers.flatpak.data import (
    FlatpakDataMap,
    FlatpakDataRoot,
    FlatpakProfile,
    map_profiles,
)


def flatpak_item(app_id, *, branch="stable", architecture="amd64",
                 root="user", scope="user", generation=1,
                 kind="app", state=InstallationState.INSTALLED,
                 verified=True, provider="flatpak"):
    name = "Runtime" if kind == "runtime" else "Application"
    native = f"{kind}/{app_id}/{architecture}/{branch}"
    partition = Partition("host", provider, root,
                          f"uid:1000" if scope == "user" else "system")
    return Installation(
        key=InstallKey(partition, native, architecture),
        name=app_id,
        version="1",
        revision="1",
        origin="flathub",
        input_format="flatpak",
        software_type=name,
        scope=scope,
        state=state,
        verified=verified,
        generation=generation,
    )


class FlatpakDataTest(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(TemporaryDirectory()))
        self.app_id = "org.example.Editor"

    def test_two_roots_sharing_one_profile_produce_one_shared_charge(self):
        user = flatpak_item(self.app_id, branch="stable", root="user", scope="user")
        system = flatpak_item(self.app_id, branch="beta", root="system", scope="system")
        profile_dir = self.home / ".var" / "app" / self.app_id
        sizes = {}
        for directory in ("data", "cache", "config"):
            path = profile_dir / directory
            path.mkdir(parents=True)
            (path / "payload.bin").write_bytes(b"x" * 120_000)
            sizes[directory] = (path / "payload.bin").stat().st_blocks * 512

        mapped = map_profiles((user, system), home=self.home)

        self.assertTrue(mapped.complete)
        self.assertEqual(mapped.diagnostics, ())
        self.assertEqual(len(mapped.profiles), 1)
        profile, = mapped.profiles
        self.assertEqual(profile.app_id, self.app_id)
        self.assertEqual(profile.directory, str(profile_dir))
        self.assertEqual(profile.owners, frozenset({user.key, system.key}))
        self.assertTrue(profile.shared)
        self.assertEqual(profile.ownership.state, OwnershipState.SHARED)
        self.assertIsNone(profile.ownership.exclusive_owner)
        self.assertFalse(profile.ownership.allows_deletion_by(user.key))
        self.assertFalse(profile.ownership.allows_deletion_by(system.key))
        self.assertEqual([root.category for root in profile.roots], [
            ResourceCategory.DATA, ResourceCategory.CACHE,
            ResourceCategory.CONFIGURATION,
        ])
        self.assertEqual(len(mapped.roots), 3)
        for root in profile.roots:
            self.assertEqual(root.app_id, self.app_id)
            self.assertEqual(root.owners, profile.owners)
            self.assertEqual(root.path, str(profile_dir / {
                ResourceCategory.DATA: "data",
                ResourceCategory.CACHE: "cache",
                ResourceCategory.CONFIGURATION: "config",
            }[root.category]))
            self.assertFalse(root.ownership.allows_exclusive_deletion)
        self.assertIs(mapped.profile_for(user.key), profile)
        self.assertIs(mapped.profile_for(system.key), profile)
        self.assertEqual(mapped.roots_for(user.key), profile.roots)
        self.assertEqual(mapped.roots_for(system.key), profile.roots)

        evidence = []
        for root in mapped.roots:
            measured = measure_root(root.path, scan_id="scan-1",
                                    category=root.category, owners=root.owners)
            self.assertEqual(measured.coverage, Coverage.COMPLETE)
            evidence.append(measured.evidence)

        account = account_resources(evidence)
        self.assertEqual(len(account.resources), 3)
        self.assertEqual(account.exclusive_bytes, 0)
        self.assertEqual(account.totals.shared_verified_bytes, sum(sizes.values()))
        self.assertEqual(account.totals.shared_estimated_bytes, 0)
        self.assertEqual(account.total_bytes, sum(sizes.values()))
        self.assertEqual(
            account.by_category[ResourceCategory.DATA].shared_verified_bytes,
            sizes["data"],
        )
        self.assertEqual(
            account.by_category[ResourceCategory.CACHE].shared_verified_bytes,
            sizes["cache"],
        )
        self.assertEqual(
            account.by_category[ResourceCategory.CONFIGURATION].shared_verified_bytes,
            sizes["config"],
        )
        self.assertEqual(account.for_owner(user.key).exclusive_bytes, 0)
        self.assertEqual(account.for_owner(user.key).shared_bytes,
                         sum(sizes.values()))

    def test_profiles_are_grouped_by_app_id_and_ignore_inactive_or_other_rows(self):
        stable = flatpak_item(self.app_id, branch="stable")
        beta = flatpak_item(self.app_id, branch="beta")
        other = flatpak_item("org.example.Other")
        runtime = flatpak_item("org.example.Platform", kind="runtime")
        residual = flatpak_item(self.app_id, branch="old",
                                state=InstallationState.RESIDUAL)
        candidate = flatpak_item(self.app_id, branch="candidate",
                                 state=InstallationState.CANDIDATE)
        unverified = flatpak_item(self.app_id, branch="unverified", verified=False)
        dpkg_item = flatpak_item("org.example.Editor", provider="dpkg")
        invalid_id = flatpak_item("..")
        unrecognized = replace(
            flatpak_item(self.app_id),
            key=replace(flatpak_item(self.app_id).key, native_instance="app/missing"),
        )

        mapped = map_profiles(
            (stable, beta, other, runtime, residual, candidate, unverified,
             dpkg_item, invalid_id, unrecognized),
            home=self.home,
        )

        self.assertFalse(mapped.complete)
        self.assertEqual(len(mapped.diagnostics), 2)
        self.assertNotIn("escape", "".join(mapped.diagnostics))
        self.assertEqual([profile.app_id for profile in mapped.profiles],
                         [self.app_id, "org.example.Other"])
        editor, distinct = mapped.profiles
        self.assertEqual(editor.owners, frozenset({stable.key, beta.key}))
        self.assertTrue(editor.shared)
        self.assertEqual(distinct.owners, frozenset({other.key}))
        self.assertFalse(distinct.shared)
        self.assertEqual(distinct.ownership.state, OwnershipState.EXCLUSIVE)
        self.assertTrue(distinct.ownership.allows_deletion_by(other.key))
        self.assertNotIn("org.example.Platform",
                         [profile.app_id for profile in mapped.profiles])
        for profile in mapped.profiles:
            self.assertNotIn("..", Path(profile.directory).parts)
        self.assertIsNone(mapped.profile_for(runtime.key))
        self.assertEqual(mapped.roots_for(runtime.key), ())

    def test_home_environment_and_unavailable_home(self):
        item = flatpak_item(self.app_id)
        override = self.home / "override"
        with patch.dict(os.environ, {"HOME": str(self.home)}):
            mapped = map_profiles([item])
        self.assertEqual(
            mapped.profiles[0].directory,
            str(self.home / ".var" / "app" / self.app_id),
        )
        mapped = map_profiles([item], home=override)
        self.assertEqual(
            mapped.profiles[0].directory,
            str(override / ".var" / "app" / self.app_id),
        )
        with (patch.dict(os.environ, {"HOME": ""}, clear=False),
              patch.object(data.Path, "home", side_effect=RuntimeError)):
            mapped = map_profiles([item])
        self.assertEqual(mapped.profiles, ())
        self.assertEqual(mapped.diagnostics,
                         ("Current user's home directory is unavailable.",))
        self.assertFalse(mapped.complete)

        with self.assertRaises(ValueError):
            map_profiles([item], home="relative/home")
        with self.assertRaises(ValueError):
            map_profiles([item], home=str(self.home) + "\0")
        with self.assertRaises(TypeError):
            map_profiles([item], home=b"/tmp")
        with self.assertRaises(TypeError):
            map_profiles(["not an installation"], home=self.home)

    def test_mapping_objects_enforce_invariants(self):
        item = flatpak_item(self.app_id)
        profile = map_profiles([item], home=self.home).profiles[0]
        root = profile.roots[0]
        with self.assertRaises(ValueError):
            replace(root, app_id="../bad")
        with self.assertRaises(TypeError):
            replace(root, category="data")
        with self.assertRaises(ValueError):
            replace(root, path="relative/data")
        with self.assertRaises(TypeError):
            replace(root, owners=frozenset())
        with self.assertRaises(TypeError):
            replace(root, owners={item.key})
        with self.assertRaises(ValueError):
            replace(profile, roots=profile.roots[:2])
        with self.assertRaises(ValueError):
            replace(profile, owners=frozenset({replace(item, key=replace(
                item.key, native_instance="app/org.example.Other/x86_64/stable")).key}))
        with self.assertRaises(ValueError):
            FlatpakDataMap((profile, profile), ())
        with self.assertRaises(ValueError):
            FlatpakDataMap((), ("",))
        with self.assertRaises(TypeError):
            FlatpakDataMap((root,), ())
        with self.assertRaises(TypeError):
            profile.ownership.allows_deletion_by("not-a-key")


if __name__ == "__main__":
    unittest.main()
