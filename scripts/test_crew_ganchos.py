import unittest
from unittest import mock

from scripts.test_crew_dono import DonoCase


class GanchosNaMesa(DonoCase):
    def mesa_com(self, desligados):
        ganchos = self.crew.module("freios/ganchos")
        with mock.patch.object(ganchos, "desligados", return_value=desligados) as conferir:
            texto = self.texto()
        conferir.assert_called_once_with(self.crew.ROOT)
        return texto.splitlines(), ganchos.AVISO

    def test_com_os_ganchos_desligados_a_mesa_avisa_logo_depois_do_titulo(self):
        linhas, aviso = self.mesa_com(True)
        self.assertTrue(linhas[0].startswith("# Mesa:"))
        self.assertEqual(linhas[2], f"FREIOS DESLIGADOS: {aviso}")

    def test_com_os_ganchos_ligados_a_mesa_nao_fala_deles(self):
        linhas, _ = self.mesa_com(False)
        self.assertFalse([linha for linha in linhas if "FREIOS DESLIGADOS" in linha])


if __name__ == "__main__":
    unittest.main()
