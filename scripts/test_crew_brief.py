import string
import unittest

from scripts import crew


class BriefTest(unittest.TestCase):
    def test_the_rendered_brief_calls_the_chief_by_its_name(self):
        campos = {nome: "x" for _, nome, _, _ in string.Formatter().parse(crew.BRIEF) if nome}
        brief = crew.BRIEF.format(**campos)
        self.assertNotIn("orquestrador", brief)
        self.assertIn("[chief]", brief)


if __name__ == "__main__":
    unittest.main()
