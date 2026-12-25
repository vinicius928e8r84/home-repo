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

    def test_com_os_ganchos_desligados_a_mesa_avisa_logo_depois_dos_logins(self):
        linhas, aviso = self.mesa_com(True)
        dos_logins = next(i for i, linha in enumerate(linhas) if linha.startswith("Logins"))
        self.assertEqual(linhas[dos_logins + 2], f"FREIOS DESLIGADOS: {aviso}")

    def test_com_os_ganchos_ligados_a_mesa_nao_fala_deles(self):
        linhas, _ = self.mesa_com(False)
        self.assertFalse([linha for linha in linhas if "FREIOS DESLIGADOS" in linha])


if __name__ == "__main__":
    unittest.main()
