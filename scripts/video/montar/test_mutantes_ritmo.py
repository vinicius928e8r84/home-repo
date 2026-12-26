import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.test_ritmo import _fala, _P


def _lote(*itens, pasta="."):
    return _P(*[(v, _fala(p) if p else [], c) for v, p, c in itens], pasta=pasta)


@exige_numpy
class TextoDaRegra7(unittest.TestCase):
    def _texto(self, achado):
        from scripts.video.montar.ritmo import texto_do_ritmo
        return texto_do_ritmo(achado)

    def test_o_relatorio_sem_violacao_e_sem_fala(self):
        from scripts.video.montar.ritmo import regra_ritmo
        linhas = self._texto(regra_ritmo(_P()))
        self.assertEqual(linhas, [
            "## Regra 7: ritmo da fala depois da velocidade", "",
            "As palavras de cada trecho contra o tempo de fala dele (sem as pausas longas) dividido pela velocidade, com a mesma conta do `conferir` (`fala.tempo_de_fala`) e o mesmo teto de 185 palavras por minuto, por trecho.", "",
            "Nenhuma violação.", "", "Medido: sem fala palavras por minuto no vídeo todo.", ""])

    def test_o_relatorio_completo_linha_a_linha(self):
        from scripts.video.montar.ritmo import regra_ritmo
        linhas = self._texto(regra_ritmo(_lote((1.0, 190, 1), (1.2, 0, 2), (1.12, 120, 3))))
        self.assertEqual(linhas[4:], [
            "Nenhuma violação.",
            "- AVISO: trecho 1 (cena 1): mesmo a 1.00 vez a gravação a fala corre a 190 palavras por minuto (! na tabela); não dá para ir mais devagar que a gravação: aperte as pausas ou avise o dono",
            "- AVISO: trecho 1 (cena 1): a fala corre a 190 palavras por minuto a 1.00 vez a gravação, teto 185; já está na velocidade da gravação (1.00), não dá para ir mais devagar: aperte as pausas ou avise o dono",
            "", "Medido: 157 palavras por minuto no vídeo todo.", "",
            "Velocidade proposta para cada trecho (* = muda; a base 1.09 é o piso e o trecho lento vai mais rápido, até 1.30, com a mediana até 1.12 e degrau de até 0.08 entre vizinhos da mesma cena; só desce abaixo da base o trecho que passaria de 185 palavras por minuto, e nunca abaixo de 1.00):",
            "",
            "| Trecho | Cena | Palavras/min na gravação | Velocidade hoje | Velocidade proposta | Palavras/min no final | Motivo de ficar abaixo da base |",
            "|---|---|---|---|---|---|---|",
            "| 1 | 1 | 190 | 1.00 | 1.00 | 190 ! | a 1.09 a fala passaria de 185 palavras por minuto (207); desce só o bastante |",
            "| 2 | 2 | - | 1.20 | 1.09 * | - |  |",
            "| 3 | 3 | 120 | 1.12 | 1.30 * | 156 |  |",
            ""])

    def test_com_violacao_aponta_o_comando_que_conserta(self):
        from scripts.video.montar.ritmo import regra_ritmo
        linhas = self._texto(regra_ritmo(_lote((1.09, 190, 1))))
        i = linhas.index("`montar ritmo` propõe a velocidade de cada trecho.")
        self.assertEqual((linhas[i - 3], linhas[i - 1]), ("- VIOLAÇÃO: trecho 1 (cena 1): a fala corre a 207 palavras por minuto a 1.09 vez a gravação, teto 185", ""))
        self.assertTrue(linhas[i - 2].startswith("- AVISO: trecho 1"))


@exige_numpy
class ContasDoRitmo(unittest.TestCase):
    def test_o_motivo_da_descida_usa_o_teto_dado_ou_o_do_conferir(self):
        from scripts.video.montar.ritmo import motivo_da_descida
        self.assertEqual(motivo_da_descida(180.0, 1.09), "a 1.09 a fala passaria de 185 palavras por minuto (196); desce só o bastante")
        self.assertIn("passaria de 200 palavras", motivo_da_descida(190.0, 1.09, 200))

    def test_trecho_exatamente_na_velocidade_minima_nao_reprova(self):
        from scripts.video.montar.ritmo import abaixo_do_piso
        P = _lote((1.05, 175, 1), (1.0, 190, 1), (0.9999999999, 190, 1), (1.09, 120, 1))
        self.assertEqual(abaixo_do_piso(P), [])

    def test_sem_velocidade_no_trecho_vale_a_base(self):
        from scripts.video.montar.ritmo import abaixo_do_piso
        P = _lote((1.0, 120, 1))
        del P.trechos[0]["velocidade"]
        self.assertEqual(abaixo_do_piso(P), [])
        self.assertEqual(len(abaixo_do_piso(P, [1.0])), 1)

    def test_o_teto_e_as_tres_frases_do_piso(self):
        from scripts.video.montar.ritmo import abaixo_do_piso
        self.assertEqual(abaixo_do_piso(_lote((0.9, 120, 4))), ["trecho 1 (cena 4): velocidade 0.90, abaixo de 1.00: a fala nunca vai mais devagar que a gravação"])
        self.assertEqual(abaixo_do_piso(_lote((1.05, 120, 4))), ["trecho 1 (cena 4): velocidade 1.05, abaixo da base 1.09 sem motivo: a 1.09 a fala cabe em 185 palavras por minuto"])
        self.assertEqual(abaixo_do_piso(_lote((1.02, 175, 4))), ["trecho 1 (cena 4): velocidade 1.02, mais lenta que o necessário: a base 1.09 passaria de 185 palavras por minuto e o mínimo que faz caber é 1.05"])

    def test_o_video_sem_fala_nao_tem_ritmo(self):
        from scripts.video.montar.ritmo import palavras_por_minuto, palavras_por_minuto_do_trecho
        P = _lote((1.09, 0, 1))
        self.assertIsNone(palavras_por_minuto(P))
        self.assertIsNone(palavras_por_minuto_do_trecho(P, P.trechos[0]))

    def test_o_piso_nunca_desce_de_1_00_nem_sai_do_zero(self):
        from scripts.video.montar.ritmo import _maior_que_cabe, _piso_do_trecho
        self.assertEqual(_piso_do_trecho(400.0, 1.09, 185), 100)
        self.assertEqual(_piso_do_trecho(None, 1.09, 185), 109)
        self.assertEqual(_maior_que_cabe(100000.0, 185), 0)
        self.assertEqual(_maior_que_cabe(100.0, 185), 185)

    def test_a_mediana_desce_primeiro_quem_menos_queria(self):
        from scripts.video.montar.ritmo import _limitar_a_mediana
        self.assertEqual(_limitar_a_mediana([1.3, 1.3, 1.0], 1.12, [1.9, 1.5, 1.0]), [1.3, 1.12, 1.0])
        self.assertEqual(_limitar_a_mediana([1.2, 1.25, 1.0], 1.12, [1.0, 1.0, 1.0]), [1.12, 1.25, 1.0])
        self.assertEqual(_limitar_a_mediana([1.12, 1.12], 1.12, [2.0, 2.0]), [1.12, 1.12])
        self.assertEqual(_limitar_a_mediana([], 1.12, []), [])


@exige_numpy
class ProporEGravar(unittest.TestCase):
    def test_o_resumo_da_proposta(self):
        from scripts.video.montar.ritmo import propor
        p = propor(_lote((1.09, 120, 1), (1.0, 190, 2), (1.3, 100, 3)))
        trechos, ajustes = p.pop("trechos"), p.pop("ajustes")
        self.assertEqual(p, {"alvo": 180, "teto": 185, "piso": 1.09, "teto_velocidade": 1.3, "mediana_maxima": 1.12, "degrau": 0.08,
                             "ppm_antes": 146, "ppm_depois": 147, "velocidade_minima": 1.0, "velocidade_maxima": 1.3, "mediana": 1.12})
        self.assertEqual(ajustes, [{"trecho": 1, "inicio": 0.0, "muda": {"velocidade": 1.12}}])
        self.assertEqual(trechos[0], {"trecho": 1, "cena": 1, "inicio": 0.0, "ppm_gravado": 120, "atual": 1.09, "proposta": 1.12, "ppm_final": 134, "sem_saida": False, "motivo": None})
        self.assertEqual((trechos[1]["ppm_gravado"], trechos[1]["sem_saida"]), (190, True))

    def test_ajuste_so_quando_muda_um_centesimo(self):
        from scripts.video.montar.ritmo import propor
        self.assertEqual(propor(_lote((1.122, 120, 1)))["ajustes"], [])
        self.assertEqual(len(propor(_lote((1.11, 120, 1)))["ajustes"]), 1)

    def test_sem_trecho_nenhum(self):
        from scripts.video.montar.ritmo import propor
        p = propor(_P())
        self.assertEqual((p["velocidade_minima"], p["velocidade_maxima"], p["mediana"], p["trechos"]), (None, None, None, []))

    def test_o_comando_cria_a_pasta_grava_legivel_e_resume(self):
        from scripts.video.montar.ritmo import ritmo
        with tempfile.TemporaryDirectory() as raiz, contextlib.redirect_stdout(io.StringIO()) as saida:
            pasta = Path(raiz) / "a" / "b"
            P = _lote((1.09, 190, 1), pasta=str(pasta))
            self.assertEqual(ritmo(P), 0)
            self.assertEqual(ritmo(P), 0)
            texto = (pasta / "ritmo.json").read_text(encoding="utf-8")
        self.assertEqual(texto, json.dumps(json.loads(texto), ensure_ascii=False, indent=1))
        self.assertIn("ritmo: 207 palavras por minuto hoje, 190 com 1 velocidades novas (de 1.0 a 1.0 vez a gravação, mediana 1.0; alvo 180, teto 185) -> ", saida.getvalue())


if __name__ == "__main__":
    unittest.main()
