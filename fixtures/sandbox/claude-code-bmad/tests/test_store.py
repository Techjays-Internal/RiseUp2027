import unittest

from notes.store import NoteStore


class StoreTest(unittest.TestCase):
    def test_recent_is_newest_first(self):
        s = NoteStore()
        s.add("old", "2026-11-01")
        s.add("new", "2026-11-30")
        self.assertEqual([n.title for n in s.recent()], ["new", "old"])


if __name__ == "__main__":
    unittest.main()
