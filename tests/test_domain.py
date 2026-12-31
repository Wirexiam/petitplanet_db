import unittest

from ppdb.domain import PERSONA, classify, persona_part


class Rules(unittest.TestCase):
    def tags(self, *args):
        return {key for key, _, _ in classify(*args)}

    def test_multi(self):
        self.assertTrue(
            {"npc", "fight", "insect", "persona"}
            <= self.tags("NpcPersonaGameModule.InsectFight")
        )
        self.assertEqual(self.tags("ConfigVarGetCookRecipeName"), {"cook", "recipe"})
        self.assertIn(
            ("friends", "namespace", "Friend"),
            classify("X", "", "miHoYo.HYG.Friendship"),
        )

    def test_noise(self):
        for name in (
            "Question",
            "Request",
            "Permission",
            "Emission",
            "Remote",
            "Concurrency",
            "CardData",
            "Avoidance",
            "Insector",
            "Workshop",
        ):
            self.assertEqual(self.tags(name), {"other"}, name)
        self.assertNotIn("shop", self.tags("Shop", "", "MiHoYo.SDK", "MiHoYoSDK.dll"))

    def test_persona(self):
        for part in PERSONA:
            self.assertEqual(
                persona_part("NpcPersonaGameModule." + part, "NPCPersonaGameModule"),
                part,
            )
        self.assertIsNone(
            persona_part("NpcPersonaGameModule.Qte.ViewData", "QteGameNodeViewData")
        )
