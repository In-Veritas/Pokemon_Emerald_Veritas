"""Run with python3 tests/test_veritas_arm.py after a default build.

Requires Unicorn 2 and arm-none-eabi-nm. All mutations stay inside the emulator.
"""
import datetime
import struct
import subprocess
import unittest
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP

from save_fixtures import slot

ROM = Path(__file__).resolve().parents[1] / "Pokemon_Emerald_Veritas"
BUFFER = 0x02001000
STOP = 0x03007F00


class Arm:
    def __init__(self, path=ROM):
        nm = subprocess.check_output(["arm-none-eabi-nm", str(path.with_suffix(".elf"))], text=True)
        self.sym = {a[2]: int(a[0], 16) for line in nm.splitlines()
                    if len(a := line.split()) == 3}
        self.cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        self.read = self.cpu.mem_read
        self.write = self.cpu.mem_write
        self.cpu.mem_map(0x02000000, 0x40000)
        self.cpu.mem_map(0x03000000, 0x8000)
        self.cpu.mem_map(0x08000000, 0x2000000)
        self.write(0x08000000, path.with_suffix(".gba").read_bytes())
        for n in (1, 2):
            self.write(self.sym[f"gSaveBlock{n}Ptr"], struct.pack("<I", self.sym[f"gSaveblock{n}"]))
        # Test dates come from gLocalTime, without cartridge I/O.
        self.write(self.sym["RtcCalcLocalTime"], b"\x70\x47")  # bx lr

    def call(self, name, *args):
        self.cpu.reg_write(UC_ARM_REG_SP, 0x03007E00)
        self.cpu.reg_write(UC_ARM_REG_LR, STOP | 1)
        for i, value in enumerate(args):
            self.cpu.reg_write(UC_ARM_REG_R0 + i, value)
        self.cpu.emu_start(self.sym[name] | 1, STOP, count=1000000)
        if self.cpu.reg_read(UC_ARM_REG_PC) != STOP:
            raise AssertionError(f"{name} exceeded instruction limit")
        return self.cpu.reg_read(UC_ARM_REG_R0)

    def half(self, addr):
        return int.from_bytes(self.read(addr, 2), "little")


class VeritasTests(unittest.TestCase):
    def setUp(self):
        self.arm = Arm()
        self.call = self.arm.call
        self.sym = self.arm.sym

    def trainers(self):
        return [self.arm.half(self.sym["gRematchTable"] + i * 16) for i in range(64)]

    def test_registered_contacts(self):
        self.assertEqual(self.call("GetNumRegisteredNPCs"), 0)
        for idx, trainer in enumerate(self.trainers()):
            self.assertEqual(self.arm.half(self.sym["sMatchCallTrainers"] + idx * 20), trainer)
            self.call("FlagSet", 0x15C + idx)
            self.assertEqual(self.call("GetRegisteredMatchCallId", idx), idx)
        self.assertEqual(self.call("GetNumRegisteredNPCs"), 64)
        self.assertGreaterEqual(self.call("GetRegisteredMatchCallId", 64), 64)
        for idx in (64, 78, 0xFFFF):
            self.assertEqual(self.call("SelectMatchCallMessage", idx, BUFFER, 1), 0)
            self.assertEqual(self.arm.read(BUFFER, 4), self.arm.read(self.sym["gText_CallCantBeMadeHere"], 4))

    def test_wilton_birthday(self):
        self.assertEqual(self.trainers()[8], 78)
        self.call("FlagSet", 0x15C + 8)
        self.call("VarSet", 0x405B, 0x0101)
        self.call("VarSet", 0x4062, 0x0101)
        self.call("SeedRng", 1)
        self.assertTrue(self.call("SelectMatchCallTrainer"))
        state = self.sym["sMatchCallState"]
        self.assertEqual(self.arm.half(state + 4), 8)
        self.assertEqual(self.arm.read(state + 8, 1), b"\x01")

    def test_rematch_rank(self):
        for flag in range(0x8C7, 0x8CC):
            self.call("FlagSet", flag)
        self.arm.write(self.sym["sRtc"], bytes([0, 1, 1]))
        self.assertFalse(self.call("ShouldTrainerRequestBattle", 0))
        trainers = self.trainers()
        defeated = (0, 2, 8, 32, 63)
        for idx in defeated:
            self.call("FlagSet", 0x500 + trainers[idx])
        for battles in range(12):
            self.call("SetGameStat", 9, battles)
            selected = [i for i in range(64) if self.call("ShouldTrainerRequestBattle", i)]
            rank = (1 + battles) % 6
            self.assertEqual(selected, list(defeated[rank:rank+1]))

    def test_rtc_century(self):
        start = datetime.date(2000, 1, 1)
        for day in range(36525):
            d = start + datetime.timedelta(days=day)
            self.assertEqual(self.call("ConvertDateToDayCount", d.year - 2000, d.month, d.day), day + 1)

    def test_rtc_validation(self):
        rtc = bytearray([0x24, 2, 0x29, 0, 0x23, 0x59, 0x59, 0x40, 0, 0])
        self.arm.write(BUFFER, bytes(rtc))
        self.assertEqual(self.call("RtcCheckInfo", BUFFER), 0)
        for index, value, flag in [(0, 0x23, 0x100), (1, 0, 0x80), (1, 0x13, 0x80),
                                   (1, 0xFF, 0x80), (2, 0, 0x100), (4, 0x24, 0x200),
                                   (5, 0x60, 0x400), (6, 0x60, 0x800)]:
            bad = rtc.copy()
            bad[index] = value
            self.arm.write(BUFFER, bytes(bad))
            self.assertTrue(self.call("RtcCheckInfo", BUFFER) & flag)
        self.assertEqual(self.call("ConvertDateToDayCount", 20, 255, 1), 0)

    def test_calendar(self):
        self.call("VarSet", 0x405B, 0x0101)
        self.assertFalse(self.call("IsAnySpecialDateToday"))
        self.call("EnableNationalPokedex")
        self.call("VarSet", 0x4062, 0x0101)
        for days in range(366):
            self.arm.write(self.sym["gLocalTime"], struct.pack("<h", days))
            d = datetime.date(2001, 1, 1) + datetime.timedelta(days=days)
            date = d.month * 256 + d.day
            self.assertEqual(self.call("GetUnlockedCalendarDate"), date)
            self.assertEqual(self.call("PlayerBirthdayDaysAway"), (-days) % 365)
            special = d.day == 1 or date in (0x020E, 0x0401, 0x0A1F, 0x0B15, 0x0C19)
            self.assertEqual(self.call("IsAnySpecialDateToday"), special)
        for bad in (0, 1, 0x100, 0x021D, 0x041F, 0x0D01, 0xFFFF):
            self.call("VarSet", 0x405B, bad)
            self.assertFalse(self.call("IsCalendarDateSet"))
            self.assertEqual(self.call("GetUnlockedCalendarDate"), 0)
            self.call("VarSet", 0x405B, 0x0101)
            self.call("VarSet", 0x4062, bad)
            self.assertEqual(self.call("PlayerBirthdayDaysAway"), 0xFFFF)
            self.assertEqual(self.call("FanClub_GetBirthdayAskState"), 1)

    def test_expired_delivery(self):
        self.call("EnableNationalPokedex")
        self.call("VarSet", 0x405B, 0x0101)
        self.call("DeliveryDay_GetTodaysOffer")
        self.assertEqual(self.arm.half(self.sym["gSpecialVar_Result"]), 1)
        self.arm.write(self.sym["gLocalTime"], b"\x01\x00")
        self.call("DeliveryDay_TryPurchase")
        self.assertEqual(self.arm.half(self.sym["gSpecialVar_Result"]), 0)

    def test_ev_multipliers_and_caps(self):
        self.call("EnableNationalPokedex")
        self.call("VarSet", 0x405B, 0x0C19)  # Gift Day
        self.arm.write(self.sym["gSaveblock1"] + 0x2B88, bytes((6, 2, 1, 0)))  # Training Day
        for other, expected in [(0, 16), (247, 8), (255, 0)]:
            self.arm.write(BUFFER, bytes(100))
            # Species, Macho Brace, Pokérus, HP and Attack EVs.
            for field, value in [(11, 1), (12, 181), (34, 16), (26, 255), (27, other)]:
                self.arm.write(BUFFER + 120, struct.pack("<I", value))
                self.call("SetMonData", BUFFER, field, BUFFER + 120)
            self.call("MonGainEVs", BUFFER, 1)
            self.assertEqual(self.call("GetMonEVCount", BUFFER), 255 + other + expected)
            self.assertEqual(self.call("GetMonData3", BUFFER, 30, 0), expected)

    def test_flash_slots(self):
        # Supply synthetic flash through the ABI of ReadFlashSector.
        addr = self.sym["ReadFlashSector"]
        self.arm.write(addr, b"\x70\x47")

        def read_sector(cpu, address, size, data):
            offset = cpu.reg_read(UC_ARM_REG_R0) * 4096
            cpu.mem_write(cpu.reg_read(UC_ARM_REG_R1), flash[offset:offset+4096])

        self.arm.cpu.hook_add(UC_HOOK_CODE, read_sector, begin=addr, end=addr)
        self.arm.write(self.sym["gReadWriteSector"], struct.pack("<I", self.sym["gSaveDataBuffer"]))
        empty = bytes(14 * 4096)
        for first, second, status, counter in [
            (empty, empty, 0, 0),
            (slot(2), slot(3), 1, 3),
            (slot(0), slot(0xFFFFFFFF), 1, 0),
            (slot(2, corrupt_id=14), slot(3), 255, 3),
            (slot(2), slot(3, corrupt_id=65535), 255, 2),
            (slot(2, corrupt_id=0), slot(3, corrupt_id=32), 2, 0),
        ]:
            flash = first + second
            self.assertEqual(self.call("GetSaveValidStatus"), status)
            self.assertEqual(self.arm.read(self.sym["gSaveCounter"], 4), struct.pack("<I", counter))

        # A footer outside the 14-element table must never be copied,
        # even if it has a correct data checksum and a valid signature.
        locations = self.sym["gRamSaveSectorLocations"]
        self.arm.write(locations, struct.pack("<IHxx", BUFFER, 4))
        self.arm.write(locations + 14 * 8, struct.pack("<IHxx", BUFFER + 8, 4))
        self.arm.write(BUFFER + 8, b"test")
        flash = slot(2, corrupt_id=14) + empty
        self.call("CopySaveSlotData", 0xFFFF, locations)
        self.assertEqual(self.arm.read(BUFFER, 4), b"\xff\x00\x05\x00")
        self.assertEqual(self.arm.read(BUFFER + 8, 4), b"test")


if __name__ == "__main__":
    unittest.main()
