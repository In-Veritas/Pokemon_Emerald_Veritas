"""Cross-check both standalone save utilities against the compiled GBA layout."""
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import repair_bad_egg_save as repair
import save_editor as editor


class SaveLayout(unittest.TestCase):
    def test_agbcc_layout(self):
        offsets = {
            "money": "MONEY", "coins": "COINS", "pcItems": "PC_ITEMS",
            "flags": "FLAGS", "gameStats": "GAME_STATS", "secretBases": "SECRET_BASES",
            "tvShows": "TV_SHOWS", "pokeNews": "POKE_NEWS", "oldMan": "OLD_MAN",
            "dewfordTrends": "DEWFORD_TRENDS", "contestWinners": "CONTEST_WINNERS",
            "linkBattleRecords": "LINK_BATTLE_RECORDS", "recordMixingGift": "RECORD_MIXING_GIFT",
            "lilycoveLady": "LILYCOVE_LADY", "trainerNameRecords": "TRAINER_NAME_RECORDS",
        }
        checks = {
            f"offsetof(struct SaveBlock1, {field})": getattr(editor, "SB1_OFF_" + name)
            for field, name in offsets.items()
        }
        checks.update({
            "SAVE_VERSION": editor.SAVE_VERSION,
            "offsetof(struct SaveBlock1, playerPartyCount)": repair.SB1_PARTY_COUNT,
            "offsetof(struct SaveBlock1, playerParty)": repair.SB1_PARTY,
            "sizeof(((struct SaveBlock1 *)0)->flags)": repair.SB1_FLAGS_SIZE,
            "offsetof(struct SaveBlock2, encryptionKey)": editor.SB2_OFF_ENCRYPTION_KEY,
            "offsetof(struct SaveBlock2, playerName)": repair.SB2_PLAYER_NAME,
            "offsetof(struct SaveBlock2, playerTrainerId)": repair.SB2_TRAINER_ID,
            "offsetof(struct ContestWinner, monName)": editor.WINNER_MON_NAME,
            "offsetof(struct ContestWinner, trainerName)": editor.WINNER_TRAINER_NAME,
            "offsetof(struct PokemonStorage, boxes)": repair.STORAGE_BOXES,
            "sizeof(struct SecretBase)": editor.SIZEOF_SECRET_BASE,
            "sizeof(struct ContestWinner)": editor.SIZEOF_CONTEST_WINNER,
            "sizeof(struct LinkBattleRecord)": editor.SIZEOF_LINK_BATTLE_RECORD,
            "sizeof(struct Pokemon)": 100, "sizeof(struct BoxPokemon)": 80,
            "sizeof(TVShow)": editor.SIZEOF_TV_SHOW, "sizeof(PokeNews)": editor.SIZEOF_POKE_NEWS,
            "FLAG_SYS_GAME_CLEAR": editor.FLAG_SYS_GAME_CLEAR,
            "FLAG_SYS_POKEMON_GET": repair.FLAG_SYS_POKEMON_GET,
            "FLAG_SYS_POKEDEX_GET": repair.FLAG_SYS_POKEDEX_GET,
            "FLAG_RECEIVED_BELDUM": repair.FLAG_RECEIVED_BELDUM,
            "FLAG_HIDE_MOSSDEEP_CITY_STEVENS_HOUSE_BELDUM_POKEBALL": repair.FLAG_HIDE_BELDUM_BALL,
            "PLAYER_NAME_LENGTH": editor.PLAYER_NAME_LENGTH,
            "SECRET_BASES_COUNT": editor.SECRET_BASES_COUNT,
            "SECTOR_DATA_SIZE": repair.SECTOR_DATA_SIZE,
            "SECTOR_SIGNATURE": repair.SECTOR_SIGNATURE,
        })
        self.assertEqual(editor.SAVE_VERSION, repair.SAVE_VERSION)
        self.assertEqual(editor.SB1_OFF_FLAGS, repair.SB1_FLAGS)
        source = ''.join(f'#include "{h}.h"\n' for h in
                         ("global", "save", "pokemon_storage_system", "constants/flags"))
        for i, (expr, expected) in enumerate(checks.items()):
            source += f"STATIC_ASSERT(({expr}) == {expected}, layout_check_{i})\n"
        cpp = ["cc", "-E", "-x", "c", "-iquote", "include", "-iquote", "gflib",
               "-DMODERN=0", "-Itools/agbcc/include", "-Itools/agbcc", "-nostdinc", "-undef", "-"]
        data = subprocess.check_output(cpp, input=source.encode(), cwd=ROOT)
        data = subprocess.check_output(["tools/preproc/preproc", "layout.c", "charmap.txt", "-i"],
                                       input=data, cwd=ROOT)
        subprocess.check_output(["tools/agbcc/bin/agbcc", "-mthumb-interwork", "-O2", "-o", "-", "-"],
                                input=data, cwd=ROOT)


if __name__ == "__main__":
    unittest.main()
