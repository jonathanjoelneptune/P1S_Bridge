import unittest
from bridge_window import choose_window,public_windows

class WindowTests(unittest.TestCase):
    def setUp(self):
        self.one={"window_id":"abc:123:1","title":"Daydream","minimized":False,"_hwnd":2748}
        self.two={"window_id":"def:321:2","title":"Other","minimized":False,"_hwnd":3567}
    def test_single(self):
        self.assertEqual(choose_window([self.one]),self.one)
    def test_multiple_require_explicit_choice(self):
        with self.assertRaises(RuntimeError):choose_window([self.one,self.two])
        self.assertEqual(choose_window([self.one,self.two],self.two["window_id"]),self.two)
    def test_stale_selection_never_switches(self):
        with self.assertRaises(RuntimeError):choose_window([self.two],self.one["window_id"])
    def test_minimized(self):
        with self.assertRaises(RuntimeError):choose_window([{**self.one,"minimized":True}])
    def test_public_fields(self):
        self.assertNotIn("_hwnd",public_windows([self.one])[0])
