import unittest
from datetime import date

from scripts.aprender import perfil, regras
from scripts.aprender.amostra import Amostra


def regra(numero, grupos=3, classe="voz"):
    provas = [{"grupo": f"g{n}", "trecho": "x", "data": "2026-03-01", "origem": "post"} for n in range(grupos)]
    return {
        "id": f"{classe}-{numero}", "classe": classe, "texto": f"Regra de número {numero}", "vezes": grupos,
        "grupos": [p["grupo"] for p in provas], "provas": provas, "contra": "",
    }


class Perfil(Amostra):
    def propor(self, guardadas, dia=date(2026, 3, 10)):
        regras.gravar(self.voz / "regras.jsonl", guardadas)
        return perfil.propor(self.voz, self.perfil, guardadas, dia)

    def test_propor_mostra_um_diff_curto_e_nao_mexe_no_perfil(self):
        antes = self.perfil.read_text()
        mudanca = self.propor([regra(n) for n in range(20)])
        self.assertEqual(self.perfil.read_text(), antes)
        self.assertEqual(sum(linha.startswith("+- ") for linha in mudanca.splitlines()), perfil.POR_SEMANA)

    def test_so_regra_de_voz_com_tres_provas_e_proposta(self):
        self.assertEqual(self.propor([regra(1, grupos=2), regra(2, classe="pensa")]), "")

    def test_no_maximo_uma_proposta_por_semana_e_nunca_duas_pendentes(self):
        self.assertTrue(self.propor([regra(1)]))
        perfil.enviada(self.voz)
        self.assertEqual(self.propor([regra(2)], date(2026, 4, 1)), "")
        perfil.decidir(self.voz, self.perfil, False)
        self.assertEqual(self.propor([regra(2)], date(2026, 3, 16)), "")
        self.assertTrue(self.propor([regra(2)], date(2026, 3, 17)))

    def test_proposta_que_nao_chegou_ao_dono_e_oferecida_de_novo(self):
        primeira = self.propor([regra(1)])
        self.assertEqual(self.propor([regra(2)], date(2026, 3, 11)), primeira)
        perfil.enviada(self.voz)
        self.assertEqual(self.propor([regra(2)], date(2026, 3, 12)), "")

    def test_aprovar_acrescenta_as_linhas_e_recusar_nao(self):
        self.propor([regra(1)])
        perfil.decidir(self.voz, self.perfil, True)
        self.assertTrue(self.perfil.read_text().startswith("# Voz\n\n- frase curta\n"))
        self.assertIn(f"{perfil.SECAO}\n\n- Regra de número 1\n", self.perfil.read_text())
        aprovado = self.perfil.read_text()
        self.propor([regra(2)], date(2026, 4, 1))
        perfil.decidir(self.voz, self.perfil, False)
        self.assertEqual(self.perfil.read_text(), aprovado)
        self.assertEqual(regras.ler(self.voz / "regras.jsonl")[0]["perfil"], "recusada")


if __name__ == "__main__":
    unittest.main()
