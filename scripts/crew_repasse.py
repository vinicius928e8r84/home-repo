import bisect
import collections
import json

Fail = None
crew = None

JUNTA_SEGUNDOS = 20
ACAO_SEGUNDOS = 15 * 60
AUTOMATICO = "home-auto-r"
QUEDAS = {"spawn_failed", "gone", "stopped", "never_started"}
PRS = {"pr_ready_review", "pr_ready_merge", "pr_orfa"}


class Historia:
    def __init__(self, eventos):
        self.fechados, self.relatados, self.vermelha = {}, set(), False
        self.respondidas, self.encerradas, self.heads, self.abertos = set(), set(), {}, set()
        self.tipos, self.repos = {}, {}
        self.com_pr = {e["worker"] for e in eventos if e["kind"] in PRS | {"merged"}}
        self.autores = {}

    def pr(self, e):
        return e.get("repo"), e.get("number")

    def ver(self, e):
        crew.module("crew_avisos_regra").anotar_relatado(self.relatados, e)
        ver = getattr(self, "ver_" + e["kind"], None)
        if ver:
            ver(e)
        if e["kind"] in PRS:
            self.heads[self.pr(e)] = e.get("head")
            self.autores[e["worker"]] = self.pr(e)

    def ver_spawned(self, e):
        self.fechados.pop(e["worker"], None)
        self.abertos.add(e["worker"])
        self.tipos[e["worker"]], self.repos[e["worker"]] = e.get("type"), e.get("repo")

    def ver_closed(self, e):
        self.fechados[e["worker"]] = bool(e.get("merged"))
        self.abertos.discard(e["worker"])

    def ver_merged(self, e):
        self.encerradas.add(self.autores.get(e["worker"]))

    def ver_secondmate_mesclou(self, e):
        self.encerradas.add(self.pr(e))

    def ver_decision_answered(self, e):
        self.respondidas.add(e.get("id"))

    def ver_main_vermelha(self, _):
        self.vermelha = True

    def ver_main_verde(self, _):
        self.vermelha = False

    def do_secondmate(self, e):
        secondmates = crew.module("secondmate_vigia")
        repos = {self.repos[nome] for nome in self.abertos if self.tipos[nome] == secondmates.TIPO}
        return e["kind"] in secondmates.DO_SECONDMATE and (e.get("repo") or self.repos.get(e["worker"])) in repos

    def acorda_hoje(self, e):
        tipo, vigia = e["kind"], crew.module("crew_vigia")
        if (tipo in QUEDAS and e["worker"].startswith(AUTOMATICO)) or self.do_secondmate(e):
            return False
        if tipo == "report_written":
            return e["worker"] not in self.com_pr and self.tipos.get(e["worker"]) not in vigia.TIPOS_SEM_PR
        if tipo == "stopped" and not e.get("maquina"):
            return e.get("cause") not in crew.module("crew_retomada_auto").SEM_AVISO_NA_HORA
        return tipo == "told_chief" or any(tipo in tipos for tipos in vigia.ACORDAM.values())

    def passou(self, e):
        tipo, dono = e["kind"], e["worker"]
        if tipo in {"merged", "report_written", "handoff"}:
            return dono in self.fechados
        if tipo in PRS:
            return self.fechados.get(dono, False) or self.pr(e) in self.encerradas or self.heads.get(self.pr(e)) != e.get("head")
        if tipo == "main_verde":
            return self.vermelha
        if tipo == "fila_espera":
            return dono in self.abertos
        return tipo in crew.module("crew_vigia").PEDIDOS and e.get("id") in self.respondidas


class Caixa:
    def __init__(self, historia, destino, atendidos=frozenset()):
        self.historia, self.destino, self.regra = historia, destino, crew.module("crew_avisos_regra")
        self.atendidos = atendidos
        self.espera, self.voltas, self.entregues, self.calados = [], [], {}, set()

    def passou(self, n, e):
        return n not in self.atendidos and self.historia.passou(e)

    def entregar(self, quando, avisos):
        vivos = [(n, e) for n, _, e in avisos if not self.passou(n, e)]
        self.espera = []
        if vivos:
            self.voltas.append((quando, vivos))
            self.entregues.update({n: quando for n, _ in vivos})

    def vencer(self, agora):
        if self.espera and agora - self.espera[0][1] >= self.regra.LOTE_SEGUNDOS:
            self.entregar(self.espera[0][1] + self.regra.LOTE_SEGUNDOS, self.espera)

    def receber(self, novos):
        destinos = [(self.destino(e), (n, t, e)) for n, t, e in novos]
        self.calados.update(aviso[0] for destino, aviso in destinos if destino == self.regra.CALADO)
        urgentes = [aviso for destino, aviso in destinos if destino == self.regra.HORA]
        self.espera = self.espera + [aviso for destino, aviso in destinos if destino == self.regra.LOTE and not self.passou(aviso[0], aviso[2])]
        if urgentes:
            self.entregar(urgentes[-1][1], self.espera + urgentes)


def numerar(entradas):
    causa, chegou, saida = crew.module("crew_causa"), 0, []
    for e in entradas:
        if not (isinstance(e, dict) and e.get("kind") and e.get("worker")):
            continue
        instante = causa.instante(e.get("at"))
        chegou = max(chegou, instante.timestamp() if instante else 0)
        saida.append((len(saida), chegou, e))
    return saida


def rodadas(numerados):
    grupo = []
    for item in numerados:
        if grupo and item[1] - grupo[0][1] > JUNTA_SEGUNDOS:
            yield grupo
            grupo = []
        grupo.append(item)
    if grupo:
        yield grupo


def destino_de_hoje(e, _):
    regra = crew.module("crew_avisos_regra")
    return regra.LOTE if e["kind"] in crew.module("crew_rotina").TIPOS else regra.HORA


def simular(numerados, destino, atendidos=frozenset(), com_sem_regra=False):
    regra = crew.module("crew_avisos_regra")
    historia = Historia([e for _, _, e in numerados])
    caixa = Caixa(historia, lambda e: destino(e, historia.relatados), atendidos)
    for grupo in rodadas(numerados):
        caixa.vencer(grupo[0][1])
        for _, _, e in grupo:
            historia.ver(e)
        caixa.receber([aviso for aviso in grupo if (historia.acorda_hoje(aviso[2]) and not caixa.passou(aviso[0], aviso[2]))
                       or (com_sem_regra and not regra.tem_regra(aviso[2]["kind"]))])
    caixa.vencer(float("inf"))
    return caixa


def acao_do_chief(e, na_fila):
    tipo = e["kind"]
    if tipo == "spawned":
        return not e["worker"].startswith(AUTOMATICO) and e["worker"] not in na_fila
    if tipo == "told":
        return not (e.get("message") or "").startswith("Vigia: ")
    return tipo == "decision_answered" or (tipo == "closed" and not e.get("merged"))


def combina(acao, aviso):
    if acao["kind"] == "decision_answered":
        return acao.get("id") == aviso.get("id")
    return acao["worker"] == aviso["worker"] and (acao["kind"] != "merged" or aviso["kind"] == "pr_ready_merge")


def com_acao(numerados, voltas):
    agiram, na_fila, horas = set(), set(), [quando for quando, _ in voltas]
    for _, t, e in numerados:
        if e["kind"] == "fila_espera":
            na_fila.add(e["worker"])
        if e["kind"] == "merged" or acao_do_chief(e, na_fila):
            perto = [avisos for _, avisos in voltas[bisect.bisect_left(horas, t - ACAO_SEGUNDOS):bisect.bisect_right(horas, t)]]
            certos = [n for avisos in perto for n, aviso in avisos if combina(e, aviso)]
            agiram.update(certos or [n for avisos in perto[-1:] for n, _ in avisos if e["kind"] != "merged"])
    return agiram


def medir(entradas):
    regra, numerados = crew.module("crew_avisos_regra"), numerar(entradas)
    novos = {n for n, _, e in numerados if not regra.tem_regra(e["kind"])}
    antes = simular(numerados, destino_de_hoje)
    agiram = com_acao(numerados, antes.voltas)
    depois = simular(numerados, regra.destino, agiram, com_sem_regra=True)
    agiram |= com_acao(numerados, depois.voltas) & novos
    return dict(numerados=numerados, antes=antes, depois=depois, agiram=agiram, sem_regra=novos)


def ociosas(medida, lado):
    return [avisos for _, avisos in medida[lado].voltas if not any(n in medida["agiram"] for n, _ in avisos)]


def segurados(medida):
    antes, depois = medida["antes"], medida["depois"]
    saida = []
    for n, chegou, e in medida["numerados"]:
        hoje, novo = antes.entregues.get(n), depois.entregues.get(n)
        if n in depois.calados or (hoje is not None and novo is None):
            saida.append(dict(n=n, e=e, chegou=chegou, espera=None, hoje=hoje, motivo="calado" if n in depois.calados else "caducou no lote"))
        elif novo is not None and novo - chegou > JUNTA_SEGUNDOS:
            saida.append(dict(n=n, e=e, chegou=chegou, espera=novo - chegou, hoje=hoje, motivo="atrasado"))
    return saida


def podia_esperar(e):
    regra = crew.module("crew_avisos_regra")
    return e["kind"] in regra.CALADOS | regra.EM_LOTE | {"merged"} or (e["kind"] in regra.ESPERA_SE and regra.ESPERA_SE[e["kind"]](e))


def nao_podiam(medida):
    return [s for s in segurados(medida) if not podia_esperar(s["e"])]


def contar(tipos):
    contas = collections.Counter(tipos).most_common()
    return ", ".join("%s %d" % par for par in contas) or "nenhum"


def rotulo(e):
    alvo = " %s#%s" % (e.get("repo"), e["number"]) if e.get("number") else ""
    detalhe = " ".join(str(e.get("resultado") or e.get("motivo") or e.get("title") or "").split())[:80]
    return "%s %s%s%s" % (e["kind"], e["worker"], alvo, " «%s»" % detalhe if detalhe else "")


def hora(segundos):
    return crew.datetime.datetime.fromtimestamp(segundos).strftime("%d/%m %H:%M")


def linha_do_segurado(s, agiram):
    como = "atrasado %d min" % round(s["espera"] / 60) if s["espera"] is not None else s["motivo"]
    hoje = "não chega" if s["hoje"] is None else "na hora" if s["hoje"] - s["chegou"] <= JUNTA_SEGUNDOS else "em %d min" % round((s["hoje"] - s["chegou"]) / 60)
    agiu = "; o chief agiu depois dele" if s["n"] in agiram else ""
    return "- %s  %s (hoje: %s%s): %s" % (hora(s["chegou"]), como, hoje, agiu, rotulo(s["e"]))


def resumo(medida, lado):
    voltas, paradas = len(medida[lado].voltas), len(ociosas(medida, lado))
    return "%d voltas, %d sem ação registrada (%d%%)" % (voltas, paradas, round(100 * paradas / (voltas or 1)))


def relatar(medida, ilegiveis):
    numerados, lista = medida["numerados"], segurados(medida)
    if not numerados:
        return "nenhum evento legível (%d linhas ilegíveis)" % ilegiveis
    sobram = [e["kind"] for avisos in ociosas(medida, "depois") for _, e in avisos]
    texto = [
        "%d eventos de %s a %s; %d linhas ilegíveis" % (len(numerados), hora(numerados[0][1]), hora(numerados[-1][1]), ilegiveis),
        "Antes:  " + resumo(medida, "antes"), "Depois: " + resumo(medida, "depois"),
        "Erro, pergunta, decisão, falha, trava, mensagem ou tipo sem regra segurado: %d" % len(nao_podiam(medida)),
        "Avisos calados depois dos quais o chief agiu (confira um a um): %d" % sum(s["motivo"] == "calado" and s["n"] in medida["agiram"] for s in lista),
        "Avisos nas voltas sem ação que sobram: " + contar(sobram),
        "Tipos sem regra, que passam na hora: " + contar(e["kind"] for n, _, e in numerados if n in medida["sem_regra"]),
        "", "Ação registrada = recado a worker, worker aberto ou fechado à mão, decisão respondida, ou merge depois de PR pronta, até %d min depois da volta." % (ACAO_SEGUNDOS // 60),
        "Relatório conta como sem PR quando o registro não mostra PR daquele worker.",
        "Fora da conta, porque não ficam em events.jsonl: mensagens do dono, fim de `avise` e `mesclar`, lembretes e prazos. Nada disso passa pela regra nova.",
        "A conta supõe o chief livre: ocupado, ele junta mais avisos numa volta só, antes e depois."]
    for motivo in ("calado", "caducou no lote", "atrasado"):
        achados = [s for s in lista if s["motivo"] == motivo]
        texto += ["", "## %s: %d (%s)" % (motivo.capitalize(), len(achados), contar(s["e"]["kind"] for s in achados))] + [linha_do_segurado(s, medida["agiram"]) for s in achados]
    return "\n".join(texto)


def ler(linha):
    try:
        return json.loads(linha)
    except ValueError:
        return None


def comando(a):
    try:
        with open(a.arquivo, encoding="utf-8", errors="replace") as f:
            entradas = [ler(linha) for linha in f if linha.strip()]
    except OSError as e:
        raise Fail("repasse", str(e)) from e
    return relatar(medir(entradas), sum(not isinstance(e, dict) for e in entradas))


def registrar(sub):
    s = sub.add_parser("repasse", help="lê um events.jsonl, sem escrever nada, e diz quantas voltas o chief teria antes e depois da resposta aos avisos de rotina, quantas sem ação, e todo aviso que chegaria atrasado ou calado")
    s.add_argument("arquivo", help="o events.jsonl a repassar")
    s.set_defaults(fn=lambda a: crew.show(comando(a)))
