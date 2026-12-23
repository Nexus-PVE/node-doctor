"""The swap bar is coloured by memory pressure, not by how full swap is (0.9.6).

Seen on a real node: swap 100% full for days with 27% of memory used and no swapping at all
(vmstat si/so 0). That is parked, idle memory and must not be shown in red."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "nodedoctor" / "static"


@unittest.skipUnless(shutil.which("node"), "node not installed")
class SwapLevel(unittest.TestCase):
    def levels(self, cases):
        src = (STATIC / "app.js").read_text()
        level = re.search(r"^const level = .*$", src, re.M).group(0)
        fn = re.search(r"^function swapLevel\(.*?^}", src, re.M | re.S).group(0)
        js = f"{level}\n{fn}\nconsole.log(JSON.stringify({json.dumps(cases)}.map(([s, m]) => swapLevel(s, m === null ? undefined : m))))"
        return json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30, check=True).stdout)

    def test_full_swap_with_free_memory_is_ok(self):
        self.assertEqual(self.levels([[100, 27], [90, 60], [60, 84.9]]), ["ok", "ok", "ok"])

    def test_short_memory_brings_the_colour_back(self):
        self.assertEqual(self.levels([[100, 85], [100, 94.9], [100, 95], [60, 96]]), ["warn", "warn", "fail", "warn"])

    def test_little_swap_is_ok_whatever_memory_says(self):
        self.assertEqual(self.levels([[10, 99], [49.9, 99]]), ["ok", "ok"])

    def test_without_a_memory_reading_the_old_limits_apply(self):
        self.assertEqual(self.levels([[40, None], [60, None], [90, None]]), ["ok", "warn", "fail"])

    def test_the_new_texts_are_translated(self):
        vi = (STATIC / "i18n.js").read_text()
        app = (STATIC / "app.js").read_text()
        for text in ("swap is full but memory is free: no action needed",
                     "idle pages parked on disk; high use matters only when memory is short too"):
            self.assertIn(f'"{text}"', app)
            self.assertIn(f'"{text}"', vi)


if __name__ == "__main__":
    unittest.main()
