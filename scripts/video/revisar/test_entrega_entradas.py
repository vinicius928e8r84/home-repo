import json
import unittest

from scripts.video.revisar import entrega
from scripts.video.revisar import test_padrao


class EntradaDaParte(test_padrao.Entregar):
    def sem_entrada(self, campo, texto, existe):
        video, antes, notas_ = self.preparado()
        itens = [{"grupo": "aprovado", "nome": "nada some", "estado": "sem medida", "texto": texto}]
        (self.raiz / "trabalho" / video.stem / "conferir.json").write_text(json.dumps({"video": str(video), "itens": itens}), encoding="utf-8")
        (video.parent / "partes").mkdir(exist_ok=True)
        (video.parent / "partes" / f"{video.stem}.json").write_text(json.dumps({"roteiro": "roteiro/parte-1.json"}), encoding="utf-8")
        if existe:
            (video.parent / "roteiro").mkdir(exist_ok=True)
            (video.parent / "roteiro" / "soltas-parte-1.json").write_text("{}", encoding="utf-8")
        self.gerar(video, antes, notas_)
        return video

    def test_check_sem_medida_com_a_entrada_existente_recusa(self):
        video = self.sem_entrada("soltas", "passe --soltas x.json", True)
        self.assertTrue(any("a entrada existe" in a for a in self.achados(video)))

    def test_check_sem_medida_com_entrada_que_nao_existe_so_avisa(self):
        video = self.sem_entrada("soltas", "passe --soltas x.json", False)
        self.assertEqual(self.achados(video), [])
        dados = entrega.dados_da_pagina((self.raiz / ".lavish" / f"revisar-{video.stem}" / "index.html").read_text(encoding="utf-8"))
        self.assertEqual(len(entrega.avisos_de_entrada(video, dados)), 1)

    def test_check_sem_medida_por_outro_motivo_nao_conta(self):
        video = self.sem_entrada("soltas", "nenhum quadro de mapa no vídeo", True)
        self.assertEqual(self.achados(video), [])


if __name__ == "__main__":
    unittest.main()
