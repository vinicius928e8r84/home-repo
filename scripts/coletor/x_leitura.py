import json
import re
from datetime import UTC, datetime, timedelta
from functools import partial
from urllib.parse import urlencode

from scripts.coletor import guarda, x
from scripts.coletor.x_conta import API, Recusou, http

TETO_DA_RODADA = 1000
TETO_DO_MES = 3000
POR_PAGINA = 100
MENOR_PAGINA = 5
PAGINAS_POR_TRECHO = 64
ATRASO = timedelta(minutes=1)
SEGUNDO = timedelta(seconds=1)
MENCOES = "mencoes"
FLUXOS = ("historico", *x.IDADES, MENCOES)
SO_DO_DONO = ("24h", "7d")
CAMPOS_DA_MENCAO = "created_at,text,conversation_id"
CAMPOS = f"{CAMPOS_DA_MENCAO},entities,attachments,public_metrics"
NOMES = (("post.fields", "note_post"), ("tweet.fields", "note_tweet"))
LIBERAR = "python3 -m scripts.coletor --liberar-x"
APAGADOS = "x-apagados.jsonl"
ENDERECO_DO_POST = re.compile(
    r"(?:x:|(?:https?://)?(?:www\.|mobile\.)?(?:x|twitter)\.com/\w+(?:/web)?/status/)?(\d+)(?:[/?#]\S*)?"
)


class GastoAlto(RuntimeError):
    pass


class Caderno:
    def __init__(self, pasta):
        self.caminho = pasta / "bruto/x-estado.json"
        self.dados = {"falta": {}, "gasto": {}, "liberado": {}}
        if self.caminho.exists():
            self.dados |= json.loads(self.caminho.read_text(encoding="utf-8"))

    def gravar(self):
        guarda.trocar(self.caminho, json.dumps(self.dados))

    def gasto(self, mes):
        return self.dados["gasto"].get(mes, 0)

    def gastar(self, mes, leituras):
        self.dados["gasto"][mes] = self.gasto(mes) + leituras
        self.gravar()

    def restam(self, mes):
        return max(TETO_DO_MES, self.dados["liberado"].get(mes, 0)) - self.gasto(mes)

    def parar(self):
        self.dados["parado"] = True
        self.gravar()

    def liberar(self, mes):
        self.dados["parado"] = False
        self.dados["liberado"][mes] = self.gasto(mes) + TETO_DA_RODADA
        self.gravar()

    def _anotar(self, fluxo, inicio, fim):
        trechos = self.dados["falta"].setdefault(fluxo, [])
        if trechos and trechos[-1][1] == x.hora(inicio):
            trechos[-1][1] = x.hora(fim)
        else:
            trechos.append([x.hora(inicio), x.hora(fim)])

    def planejar(self, desde, agora):
        primeira = "ate" not in self.dados
        anterior = guarda.momento(f"{desde}T00:00:00Z" if primeira else self.dados["ate"])
        if agora - anterior < ATRASO:
            return
        for fluxo, idade in {"historico": timedelta(0)}.items() if primeira else x.IDADES.items():
            self._anotar(fluxo, anterior - idade, agora - idade)
        self._anotar(MENCOES, anterior, agora)
        self.dados["ate"] = x.hora(agora)
        self.gravar()


def mes_de(agora):
    return f"{agora:%Y-%m}"


class Leitor:
    def __init__(self, conta, caderno, agora, chamar=http):
        self.usuario, self.cabecalhos = conta
        self.caderno = caderno
        self.agora = agora
        self.chamar = chamar
        self.lidos = 0

    def _cabem(self):
        mes = mes_de(self.agora)
        if self.caderno.dados.get("parado") or TETO_DA_RODADA - self.lidos < MENOR_PAGINA:
            self.caderno.parar()
            raise GastoAlto(f"parou no teto de {TETO_DA_RODADA} leituras por rodada; para seguir de onde parou: {LIBERAR}")
        if self.caderno.restam(mes) < MENOR_PAGINA:
            raise GastoAlto(f"o mês já teve {self.caderno.gasto(mes)} leituras; volta no mês que vem, ou agora com {LIBERAR}")
        return min(POR_PAGINA, TETO_DA_RODADA - self.lidos, self.caderno.restam(mes))

    def _pagina(self, lista, campos, extras):
        for posicao, (parametro, texto_longo) in enumerate(NOMES):
            consulta = urlencode({**extras, parametro: f"{campos},{texto_longo}"})
            try:
                return self.chamar(f"{API}/users/{self.usuario}/{lista}?{consulta}", None, self.cabecalhos)
            except Recusou as erro:
                if erro.codigo != 400 or posicao == len(NOMES) - 1:
                    raise

    def paginas(self, fluxo, inicio, fim):
        lista, campos, extras = "tweets", CAMPOS, {"start_time": inicio, "end_time": fim, "exclude": "retweets"}
        if fluxo == MENCOES:
            lista, campos = "mentions", CAMPOS_DA_MENCAO
            del extras["exclude"]
        elif fluxo in SO_DO_DONO:
            campos += ",non_public_metrics"
        marcadores = set()
        for _ in range(PAGINAS_POR_TRECHO):
            resposta = self._pagina(lista, campos, {**extras, "max_results": self._cabem()})
            itens, meta = resposta.get("data", []), resposta.get("meta", {})
            self.lidos += len(itens)
            self.caderno.gastar(mes_de(self.agora), len(itens))
            seguinte = meta.get("next_token")
            yield itens, len(itens) == meta.get("result_count") and seguinte not in marcadores
            if not seguinte:
                return
            marcadores.add(seguinte)
            extras["pagination_token"] = seguinte
        raise RuntimeError("o X mandou páginas demais: rode de novo")


def _ou_nada(funcao, *argumentos):
    try:
        return funcao(*argumentos)
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


def _guardar(caminho, lidos):
    legiveis = [item for item in lidos if item is not None]
    if lidos and not legiveis:
        raise RuntimeError("o X não mandou nada legível: o formato pode ter mudado")
    return guarda.acrescentar(caminho, legiveis), len(lidos) - len(legiveis)


def post_do_x(link_ou_id):
    achado = ENDERECO_DO_POST.fullmatch(link_ou_id.strip())
    if not achado:
        raise ValueError(link_ou_id)
    return f"x:{achado[1]}"


def _apagados(bruto):
    return {registro["id"] for registro in guarda.ler(bruto / APAGADOS)}


def _marcar_apagados(bruto, posts):
    guarda.acrescentar(bruto / APAGADOS, [{"id": post["id"], "fonte": "x", "data": post["data"], "texto": ""} for post in posts])


def expurgar(bruto):
    apagados = _apagados(bruto)
    for nome, chave in (("x", "id"), ("x-medicoes", "post")):
        caminho = bruto / f"{nome}.jsonl"
        guardados = guarda.ler(caminho)
        ficam = [registro for registro in guardados if registro.get(chave) not in apagados]
        if len(ficam) < len(guardados):
            guarda.trocar(caminho, "".join(json.dumps(registro, ensure_ascii=False) + "\n" for registro in ficam))


def remover(bruto, post):
    estava = any(registro["id"] == post for registro in guarda.ler(bruto / "x.jsonl"))
    _marcar_apagados(bruto, [{"id": post, "data": x.hora(datetime.now(UTC))}])
    return estava


def _guardar_pagina(bruto, fluxo, itens, agora):
    apagados = _apagados(bruto)
    itens = [item for item in itens if f"x:{item.get('id')}" not in apagados]
    if fluxo == MENCOES:
        return _guardar(bruto / "x.jsonl", [_ou_nada(x.mencao, item) for item in itens])
    novos, sem_post = _guardar(bruto / "x.jsonl", [_ou_nada(x.registro, item) for item in itens])
    medidos = [_ou_nada(x.medicao, item, fluxo, agora) for item in itens]
    return novos, sem_post + _guardar(bruto / "x-medicoes.jsonl", medidos)[1]


def _data(item):
    return guarda.momento(item["created_at"])


def _ate_onde_leu(itens, fim):
    datas = [data for item in itens if (data := _ou_nada(_data, item))]
    if datas != sorted(datas, reverse=True) or not datas:
        return fim
    return min(fim, x.hora(datas[-1] + SEGUNDO))


def _anotar_apagados(bruto, inicio, fim, vieram):
    desde, ate = guarda.momento(inicio), guarda.momento(fim)
    sumidos = [
        post
        for post in guarda.ler(bruto / "x.jsonl")
        if post.get("tipo") != "mencao" and post["id"] not in vieram and desde <= guarda.momento(post["data"]) < ate
    ]
    _marcar_apagados(bruto, sumidos)


def _ler_fluxo(leitor, fluxo):
    caderno = leitor.caderno
    trechos = caderno.dados["falta"][fluxo]
    while trechos:
        inicio, fim = trechos[0]
        vieram = set()
        for itens, inteira in leitor.paginas(fluxo, inicio, fim):
            vieram.update(f"x:{item.get('id')}" for item in itens)
            yield _guardar_pagina(caderno.caminho.parent, fluxo, itens, leitor.agora)
            if not inteira:
                raise RuntimeError("a resposta do X veio incompleta: rode de novo")
            trechos[0][1] = _ate_onde_leu(itens, trechos[0][1])
            caderno.gravar()
        if fluxo in x.IDADES:
            _anotar_apagados(caderno.caminho.parent, inicio, fim, vieram)
        trechos.pop(0)
        caderno.gravar()


def tarefas(leitor, desde):
    leitor.caderno.planejar(desde, leitor.agora - ATRASO)
    falta = leitor.caderno.dados["falta"]
    return [partial(_ler_fluxo, leitor, fluxo) for fluxo in FLUXOS if falta.get(fluxo)]
