"""Compare the default build to 56f3bcbb. Pass the original .elf with its .gba alongside."""
import argparse
import struct
from itertools import product
from pathlib import Path

from unicorn import UC_HOOK_CODE
from test_veritas_arm import Arm, BUFFER


def dial(arm, idx, seed, original):
    arm.call("SeedRng", seed)
    arm.write(BUFFER, bytes(1024))
    if original:
        trainer = arm.half(arm.sym["gRematchTable"] + idx * 16)
        arm.call("MatchCall_MaybeGoCasualForPlayerCall", trainer)
        result = arm.call("SelectMatchCallMessage", trainer, BUFFER)
    else:
        result = arm.call("SelectMatchCallMessage", idx, BUFFER, 1)
    return result, arm.read(arm.sym["gRngValue"], 4), arm.read(BUFFER, 1024).split(b"\xff")[0]


def compare_calls(old, new):
    for arm in (old, new):
        arm.write(arm.sym["gSaveblock2"] + 4, b"\xbb\xff")
        arm.write(arm.sym["sRtc"], bytes([0, 1, 1]))
    for seed, idx in product(range(32), range(64)):
        if dial(old, idx, seed, True) != dial(new, idx, seed, False):
            raise AssertionError(f"Call mismatch for seed {seed}, rematch {idx}")
    print("2048 matching calls including RNG state")


def prepare_award(arm, date, birthday, flags, evs):
    arm.call("VarSet", 0x405B, date)
    arm.call("VarSet", 0x4062, date if birthday else 0)
    arm.call("VarSet", 0x4061, 0)
    arm.write(arm.sym["gSaveblock1"] + 0x2B88, bytes((6 if flags & 4 else 0, 2, 1, 0)))
    arm.write(BUFFER, bytes(100))
    fields = [(11, 1), (12, 181 if flags & 1 else 0), (34, 16 if flags & 2 else 0)]
    for field, value in fields + list(enumerate(evs, 26)):
        arm.write(BUFFER + 120, struct.pack("<I", value))
        arm.call("SetMonData", BUFFER, field, BUFFER + 120)


def compare_evs(old, new):
    for arm in (old, new):
        arm.call("EnableNationalPokedex")
    species = [1, 4, 7, 10, 19, 25, 65, 113, 149, 277, 384, 410]
    dates = [0x0102, 0x0B15, 0x0C19]
    spreads = [(), (254, 254), (255, 255), (255, 254), (160, 120, 105, 72, 48, 1)]
    cases = product(species, dates, (False, True), range(8), spreads)
    for count, (enemy, *params) in enumerate(cases, 1):
        for arm in (old, new):
            prepare_award(arm, *params)
            arm.call("MonGainEVs", BUFFER, enemy)
        if old.read(BUFFER, 100) != new.read(BUFFER, 100):
            raise AssertionError(f"EV mismatch for species {enemy}, {params}")
    print(f"{count} matching EV awards")


def instructions(arm):
    count = 0

    def tick(cpu, address, size, data):
        nonlocal count
        count += 1

    arm.cpu.hook_add(UC_HOOK_CODE, tick)
    arm.call("EnableNationalPokedex")
    prepare_award(arm, 0x0102, False, 0, ())
    count = 0
    arm.call("MonGainEVs", BUFFER, 1)
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    args = parser.parse_args()
    compare_calls(Arm(args.original), Arm())
    compare_evs(Arm(args.original), Arm())
    print("MonGainEVs instructions with stubbed RTC", instructions(Arm(args.original)), instructions(Arm()))
