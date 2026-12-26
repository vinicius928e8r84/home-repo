import datetime
import json
import unittest
from unittest import mock

from scripts.test_crew_empurrar import MaquinaEmpurra

REDE = dict(type="error", message="fetch failed: ECONNRESET")


class DoisVigias(MaquinaEmpurra):
    def setUp(self):
        super().setUp()
        self.retomados = []
        self.fechados = []
        self.mesclados = set()
        mock.patch.object(self.crew.module("crew_retomada_auto"), "rede_voltou", lambda: True).start()
        mock.patch.object(self.crew.module("crew_retomada"), "retomar", self.retomar).start()
        vigia = self.crew.module("crew_vigia")
        mock.patch.object(vigia, "mesclado_com_relatorio", lambda meta: meta["name"] in self.mesclados).start()
        mock.patch.object(self.crew, "cmd_close", self.fechar).start()

    def retomar(self, pedido):
        self.retomados.append((self.lugar, pedido.name))
        meta = self.crew.read_meta(pedido.name)
        self.gravar(meta, dict(state="idle", turns=3, at=self.agora(), outcome=None))

    def fechar(self, a):
        self.fechados.append((self.lugar, a.name))
        meta = self.crew.read_meta(a.name)
        meta["closed"] = self.agora()
        self.crew.write_meta(meta)

    def agora(self):
        return datetime.datetime.fromtimestamp(self.clock.now, datetime.timezone.utc).isoformat()

    def gravar(self, meta, estado):
        with open(meta["state_file"], "w", encoding="utf-8") as f:
            json.dump(estado, f)

    def parar_por_rede(self, meta):
        self.gravar(meta, dict(state="idle", turns=2, at=self.agora(), outcome=REDE))

    def worker_da_vps(self, nome):
        pc, self.state = self.state, self.vps
        try:
            return self.add_worker(nome, pane="w5:p1")
        finally:
            self.state = pc

    def os_dois(self, voltas=4):
        avisos = []
        for _ in range(voltas):
            self.clock.now += 60
            self.watch()
            avisos = self.vigia_da_vps()
        return avisos


class CadaWorkerTemUmVigiaSo(DoisVigias):
    def test_worker_parado_e_retomado_uma_vez_pelo_vigia_da_maquina_dele(self):
        self.parar_por_rede(self.add_worker("pc-job"))
        self.parar_por_rede(self.worker_da_vps("vps-job"))
        self.os_dois()
        self.assertEqual(sorted(self.retomados), [("pc", "pc-job"), ("vps", "vps-job")])

    def test_worker_mesclado_e_fechado_uma_vez_pelo_vigia_da_maquina_dele(self):
        for meta in (self.add_worker("pc-job"), self.worker_da_vps("vps-job")):
            self.gravar(meta, dict(state="idle", turns=1, at=self.agora()))
        self.mesclados = {"pc-job", "vps-job"}
        self.os_dois()
        self.assertEqual(sorted(self.fechados), [("pc", "pc-job"), ("vps", "vps-job")])

    def test_a_parada_do_pc_chega_ao_chief_da_vps_uma_vez_so(self):
        self.parar_por_rede(self.add_worker("pc-job"))
        avisos = self.os_dois()
        self.assertEqual(len([linha for linha in avisos if "pc-job: parou, causa: rede" in linha]), 1)


class VigiaDaVpsSemOPc(DoisVigias):
    def test_com_o_vigia_do_pc_parado_o_worker_da_vps_volta_e_fecha_pelo_vigia_da_vps(self):
        self.add_worker("pc-job")
        self.watch()
        meta = self.worker_da_vps("vps-job")
        self.parar_por_rede(meta)
        self.vigia_da_vps()
        self.assertEqual(self.retomados, [("vps", "vps-job")])
        self.mesclados = {"vps-job"}
        self.vigia_da_vps()
        self.assertEqual(self.fechados, [("vps", "vps-job")])

    def test_o_que_o_pc_guardou_parado_chega_uma_vez_quando_ele_volta(self):
        meta = self.add_worker("pc-job")
        self.watch()
        self.rede_caiu = True
        self.parar_por_rede(meta)
        self.watch()
        self.assertEqual(self.retomados, [("pc", "pc-job")])
        self.vigia_da_vps(11)
        self.rede_caiu = False
        avisos = self.os_dois()
        self.assertEqual(len([linha for linha in avisos if "pc-job: parou, causa: rede" in linha]), 1)
        self.assertEqual(self.retomados, [("pc", "pc-job")])


if __name__ == "__main__":
    unittest.main()
