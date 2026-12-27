from dataclasses import FrozenInstanceError
import unittest

from appdesk.domain.identity import InstallKey, Partition
from appdesk.domain.ownership import Ownership, OwnershipState, classify_ownership


def key(name, root="user"):
    return InstallKey(Partition("host", "flatpak", root, "uid:1000"),
                      name, "amd64")


class OwnershipTest(unittest.TestCase):
    def setUp(self):
        self.first = key("app/org.example.First/x86_64/stable")
        self.second = key("app/org.example.Second/x86_64/stable")

    def test_only_one_known_owner_is_exclusive(self):
        ownership = classify_ownership(frozenset({self.first}))
        self.assertEqual(ownership.state, OwnershipState.EXCLUSIVE)
        self.assertTrue(ownership.exclusive)
        self.assertFalse(ownership.shared)
        self.assertFalse(ownership.unknown)
        self.assertEqual(ownership.exclusive_owner, self.first)
        self.assertTrue(ownership.allows_exclusive_deletion)
        self.assertTrue(ownership.allows_deletion_by(self.first))
        self.assertFalse(ownership.allows_deletion_by(self.second))
        self.assertEqual(Ownership.from_owners(ownership.owners), ownership)

    def test_several_empty_or_unknown_owners_never_claim_exclusive_deletion(self):
        shared = classify_ownership(frozenset({self.first, self.second}))
        self.assertEqual(shared.state, OwnershipState.SHARED)
        self.assertFalse(shared.exclusive)
        self.assertTrue(shared.shared)
        self.assertIsNone(shared.exclusive_owner)
        self.assertFalse(shared.allows_exclusive_deletion)
        self.assertFalse(shared.allows_deletion_by(self.first))
        self.assertFalse(shared.allows_deletion_by(self.second))

        empty = classify_ownership(frozenset())
        self.assertEqual(empty.state, OwnershipState.SHARED)
        self.assertFalse(empty.exclusive)
        self.assertFalse(empty.allows_exclusive_deletion)

        unknown = classify_ownership(None)
        self.assertEqual(unknown.state, OwnershipState.UNKNOWN)
        self.assertFalse(unknown.exclusive)
        self.assertTrue(unknown.unknown)
        self.assertIsNone(unknown.exclusive_owner)
        self.assertFalse(unknown.allows_exclusive_deletion)
        self.assertFalse(unknown.allows_deletion_by(self.first))

    def test_invalid_ownership_combinations_are_rejected(self):
        invalid = [
            (OwnershipState.UNKNOWN, frozenset({self.first})),
            (OwnershipState.EXCLUSIVE, None),
            (OwnershipState.EXCLUSIVE, frozenset()),
            (OwnershipState.EXCLUSIVE, frozenset({self.first, self.second})),
            (OwnershipState.SHARED, None),
            (OwnershipState.SHARED, frozenset({self.first})),
        ]
        for state, owners in invalid:
            with self.subTest(state=state, owners=owners):
                with self.assertRaises(ValueError):
                    Ownership(state, owners)
        for args in [("exclusive", frozenset({self.first})),
                     (OwnershipState.SHARED, {self.first}),
                     (OwnershipState.SHARED, frozenset({"not-a-key"})),
                     (OwnershipState.SHARED, (self.first, self.second))]:
            with self.subTest(args=args), self.assertRaises(TypeError):
                Ownership(*args)
        with self.assertRaises(TypeError):
            classify_ownership({self.first})
        ownership = classify_ownership(frozenset({self.first}))
        with self.assertRaises(TypeError):
            ownership.allows_deletion_by("not-a-key")
        with self.assertRaises(FrozenInstanceError):
            ownership.state = OwnershipState.SHARED


if __name__ == "__main__":
    unittest.main()
