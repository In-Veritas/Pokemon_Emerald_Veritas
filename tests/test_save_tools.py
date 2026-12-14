"""Exercise both tools on generated data. Never load a user's save."""
import contextlib
import io
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from save_fixtures import slot

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
import repair_bad_egg_save as repair
import save_editor as editor


class SaveTools(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "test.sav"
        self.out = self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def load(self, first, second):
        self.path.write_bytes(first + second + bytes(4 * 4096))
        save = editor.SaveFile()
        save.load(str(self.path))
        return save

    def run_repair(self, *args, success=True):
        result = subprocess.run([sys.executable, "-B", TOOLS / "repair_bad_egg_save.py",
                                 self.path, *args], capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return result

    def test_select_slot(self):
        broken = bytearray(slot(3))
        broken[100] ^= 1
        for other in (broken, slot(3, corrupt_id=14), slot(3, corrupt_id=0), slot(3, corrupt_id=65535)):
            self.assertEqual(self.load(slot(2), other).active_slot, 0)
            self.assertEqual(repair.SaveFile(self.path).pick_slot(None)[0], 0)
        self.assertEqual(self.load(slot(0), slot(0xFFFFFFFF)).active_slot, 0)
        self.assertEqual(repair.SaveFile(self.path).pick_slot(None)[0], 0)

    def test_bad_egg_and_flags(self):
        self.load(slot(2), slot(3, bad_egg=True))
        before = self.path.read_bytes()
        self.assertIn("1 repairable", self.run_repair().stdout)
        self.assertEqual(before, self.path.read_bytes())
        self.run_repair("--repair", "--reset-beldum")
        self.assertEqual(before, Path(str(self.path) + ".bak").read_bytes())
        save = repair.SaveFile(self.path)
        info = save.parse_slot(1)
        self.assertTrue(info)
        self.assertEqual(before[:repair.SLOT_SIZE], save.raw[:repair.SLOT_SIZE])
        self.assertEqual(before[2 * repair.SLOT_SIZE:], save.raw[2 * repair.SLOT_SIZE:])
        flags = save.assemble(info, 1, 4)[repair.SB1_FLAGS:]
        for flag in (0x12A, 0x3C8):
            self.assertFalse(repair.flag_get(flags, flag))
        for flag in (0x8C0, 0x8C1):
            self.assertTrue(repair.flag_get(flags, flag))
        mon = repair.BoxMon(save.assemble(info, 5, 13), 4 + 419 * 80, None)
        self.assertEqual((mon.ot_id, mon.flags), (2607, 2))
        self.assertTrue(mon.valid_under(mon.ot_id))
        self.assertIn("No changes written", self.run_repair("--reset-beldum").stdout)

    def test_editor_boundaries(self):
        save = self.load(slot(2), slot(3))
        for action, start, size in [
            (save.clear_tv_shows, 0x2804, 900),
            (save.clear_poke_news, 0x2B88, 64),
            (save.clear_link_battle_records, 0x3188, 86),
            (save.clear_record_mixing_gift, 0x39E4, 16),
            (save.clear_other_secret_bases, 0x1C14 + 192, 14 * 192),
        ]:
            expected = bytearray(b"\xAA" * (4 * 3968))
            save._write_saveblock1_data(expected)
            action()
            expected[start:start+size] = bytes(size)
            self.assertEqual(save._get_saveblock1_data(), expected, action.__name__)
            self.assertFalse(save.verify_checksums())

    def test_stats_keys_and_legacy_slot(self):
        for version in (4, 5):
            save = self.load(slot(2, version=version), slot(3))
            save.set_game_stat(1, 1234)
            self.assertEqual(save.get_game_stat(1), 1234)
            for i in (0, 1):
                expected = 0 if i == 0 and version == 4 else 1234 ^ (0xABCD0002 + i)
                self.assertEqual(struct.unpack_from("<I", save._get_saveblock1_data(i), 0x1718)[0], expected)
                self.assertFalse(save.verify_checksums(i))
        self.load(slot(2), slot(3, version=4))
        before = self.path.read_bytes()
        self.run_repair("--reset-beldum", success=False)
        self.assertEqual(before, self.path.read_bytes())

    def test_healthy_name_is_preserved(self):
        self.assertIsNone(editor.try_fuzzy_name_repair(editor.encode_gba_string("BILES", 8), 8))


if __name__ == "__main__":
    unittest.main()
