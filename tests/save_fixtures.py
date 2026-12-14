"""Small synthetic Veritas save slots, with sectors rotated on disk."""
import struct


def slot(counter, version=5, corrupt_id=None, bad_egg=False):
    data = [bytearray(4096) for _ in range(14)]
    struct.pack_into("<BxH", data[0], 0, 0xFF, version)
    data[0][4:6] = b"\xbb\xff"
    struct.pack_into("<I", data[0], 15, 0x12345678)
    struct.pack_into("<I", data[0], 0xB4, 0xABCD0000 | (counter & 0xFFFF))
    data[1][0x23C] = 1
    for flag in (0x8C0, 0x8C1, 0x12A, 0x3C8):
        data[2][0x13D8 - 3968 + flag // 8] |= 1 << (flag & 7)
    if bad_egg:
        # Simulate a changed OT in the final box. The encrypted payload
        # and checksum still correspond to Bernard's original OT.
        pos = 4 + 419 * 80 - 8 * 3968
        struct.pack_into("<I", data[13], pos + 4, 0x12345678)
        data[13][pos + 19] = 7
        struct.pack_into("<H", data[13], pos + 28, 118)
        struct.pack_into("<12I", data[13], pos + 32, 2607 ^ 118, *([2607] * 11))
    for sid, sector in enumerate(data):
        total = sum(struct.unpack_from("<992I", sector)) & 0xFFFFFFFF
        check = (total + (total >> 16)) & 0xFFFF
        struct.pack_into("<HHII", sector, 0xFF4, sid, check, 0x08012025, counter)
    if corrupt_id is not None:
        struct.pack_into("<H", data[1], 0xFF4, corrupt_id)
    return b"".join(data[4:] + data[:4])
