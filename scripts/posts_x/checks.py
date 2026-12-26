from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import cached_property, lru_cache
from pathlib import Path

from scripts.coletor import guarda
from scripts.posts_x import conectar, conta, fila, marcar, marcas_do_robo, midia, publicar, revisar, saiu, texto

PARECIDO = 0.8
MENOR_COMPARACAO = 4
PASSO = timedelta(minutes=30)
DIAS_DE_BUSCA = 14


@dataclass
class Outro:
    chave: str
    onde: str
    recente: bool
    numero: str | None = None


def _check(nome, falha="", bloqueia=True):
    return {"id": nome, "ok": not falha, "frase": falha, "bloqueia": bool(falha) and bloqueia}


@lru_cache(maxsize=2)
def _lidos_do_coletor(caminho, _mudou_em):
    return [(texto.igual(i["texto"]), i["data"].replace("Z", "+00:00")) for i in guarda.ler(caminho) if i["tipo"] in ("post", "fio")]


def _do_coletor(pasta):
    arquivo = pasta.parent / "bruto/x.jsonl"
    return _lidos_do_coletor(arquivo, arquivo.stat().st_mtime_ns) if arquivo.exists() else []


def outros(pasta, estado, agora):
    achados = []
    ja_saiu = [(linha["chave"], linha["quando"]) for linha in saiu.ler(pasta) if linha["rede"] == "x"]
    for chave, data in ja_saiu + _do_coletor(pasta):
        quando = fila.momento(data).astimezone(agora.tzinfo)
        achados.append(Outro(chave, f"já saiu em {quando:%d/%m/%Y}", agora - quando < saiu.JANELA))
    for post in fila.com(estado, "aprovado", "enviando", "duvida", "parado"):
        quando = fila.momento(post["quando"]).astimezone(agora.tzinfo)
        onde = "pode já ter saído" if post["estado"] != "aprovado" else f"marcado para {quando:%d/%m às %H:%M}"
        if post["estado"] != "parado" or post["enviados"]:
            achados += [Outro(texto.igual(parte), onde, True, post.get("revisao")) for parte in post["partes"]]
    return achados


@dataclass
class Vista:
    pasta: Path
    estado: dict
    agora: datetime

    @cached_property
    def outros(self):
        return outros(self.pasta, self.estado, self.agora)

    @cached_property
    def saidos(self):
        try:
            return [fila.momento(linha["quando"]) for linha in saiu.ler(self.pasta) if linha["rede"] == "x"]
        except (ValueError, KeyError):
            return []


def de_agora(pasta, estado):
    return Vista(pasta, estado, marcar.agora_no_fuso(pasta))


def semelhanca(uma, outra):
    a, b = Counter(uma.split()), Counter(outra.split())
    total = a.total() + b.total()
    if min(a.total(), b.total()) < MENOR_COMPARACAO:
        return float(uma == outra)
    return 2 * (a & b).total() / total


def _duplicado(chaves, numero, conhecidos):
    parecidos = []
    for outro in conhecidos:
        if outro.numero == numero:
            continue
        if outro.chave in chaves and outro.recente:
            return _check("duplicado", f"Igual a um post que {outro.onde}")
        maior = max((semelhanca(chave, outro.chave) for chave in chaves), default=0)
        if maior >= PARECIDO:
            parecidos.append((maior, outro.onde))
    return _check("duplicado", f"Quase igual a um post que {max(parecidos)[1]}" if parecidos else "", bloqueia=False)


def _tamanho(partes):
    grandes = [texto.tamanho(p["texto"]) for p in partes if texto.tamanho(p["texto"]) > texto.LIMITE]
    return _check("tamanho", f"Texto com {grandes[0]} letras, o X aceita {texto.LIMITE}" if grandes else "")


def _link(partes):
    return _check("link", "Tem link, e por aqui não sai post com link" if any(texto.tem_link(p["texto"]) for p in partes) else "")


def _texto(partes):
    achados = [a for p in partes for a in texto.problemas(p["texto"]) if "caracteres" not in a]
    return _check("texto", f"O texto tem: {', '.join(dict.fromkeys(achados))}" if achados else "")


def _imagem(pasta, partes):
    for indice, parte in enumerate(partes, 1):
        if not parte["imagem"]:
            continue
        arquivo, video = pasta / "revisar/img" / parte["imagem"], midia.eh_video(parte["imagem"])
        nome = "o vídeo" if video else "a imagem"
        if not arquivo.is_file():
            return _check("imagem", f"Falta {nome} da parte {indice}")
        grande = not video and arquivo.stat().st_size > revisar.MAIOR_IMAGEM
        if midia.sha(arquivo)[:12] != arquivo.stem or grande:
            return _check("imagem", f"{nome.capitalize()} da parte {indice} não é {nome[0]} que foi guardad{nome[0]}")
        falha = video and midia.falha(arquivo)
        if falha:
            return _check("imagem", f"O vídeo da parte {indice} não serve para o X: {falha}")
    return _check("imagem")


def _conta():
    certa = conectar.conectado() == conta.ARROBA
    return _check("conta", "" if certa else "A conta do X não está conectada", bloqueia=False)


def _aprovado(pasta, estado, item, agora):
    if not item or item["estado"] != "aprovado":
        return _check("aprovado")
    rodada = publicar.Rodada(estado, pasta, agora, {})
    mesmo = fila.selo_do_post(item, item["partes"], pasta) == item.get("selo")
    falha = rodada.mudou_depois_do_sim(item) if mesmo else "o texto ou a imagem não é o que você aprovou"
    return _check("aprovado", falha and falha[0].upper() + falha[1:])


def _horario(estado, item):
    if not item or item["estado"] != "aprovado":
        return _check("horario")
    quando = fila.momento(item["quando"])
    perto = [p for p in fila.com(estado, "aprovado") if p is not item and abs(fila.momento(p["quando"]) - quando) < publicar.ESPACO]
    return _check("horario", "Há outro post a menos de 30 minutos" if perto else "", bloqueia=False)


def do_post(vista, post):
    if midia.eh_artigo(post):
        return [_check("artigo", midia.ARTIGO_NAO_SAI)]
    pasta, estado = vista.pasta, vista.estado
    versao, item = post["versoes"][-1], marcar.da_revisao(estado, post["id"])
    ja = len(item["enviados"]) if item else 0
    partes = marcar.partes_de(versao)[ja:]
    try:
        duplicado = _duplicado({texto.igual(p["texto"]) for p in partes}, post["id"], vista.outros)
    except (ValueError, KeyError):
        duplicado = _check("duplicado", f"Não consegui ler o que já saiu ({saiu.ARQUIVO})")
    feitos = [duplicado, _tamanho(partes), _link(partes), _texto(partes), _imagem(pasta, partes)]
    return [*feitos, _conta(), _aprovado(pasta, estado, item, vista.agora), _horario(estado, item)]


def barrar(pasta, numero, ciente):
    estado, post = fila.ler(pasta), revisar._achar(revisar.ler(pasta), numero)
    falhas = [c for c in do_post(de_agora(pasta, estado), post) if not c["ok"]]
    for falha in falhas:
        if falha["bloqueia"] and falha["id"] != "aprovado":
            raise revisar.Recusa(f"Não enviei. {falha['frase']}")
        if falha["id"] == "duplicado" and not ciente:
            raise revisar.Recusa(f"Não enviei. {falha['frase']}. Confira e confirme")


def barrar_reserva(pasta, numero, caminho):
    vista = de_agora(pasta, fila.ler(pasta))
    momento = vista.agora
    if caminho != "site":
        registro = publicar.Rodada(vista.estado, pasta, momento, {}).saidas()
        feitas = [*vista.saidos, *(fila.momento(r["quando"]) for r in registro)]
        momento = max([momento, *(feita + publicar.ESPACO for feita in feitas)])
    for outro, ficha in marcas_do_robo.pendentes(pasta).items():
        quando = fila.momento(ficha["quando"])
        if outro != numero and abs(quando - momento) < publicar.ESPACO:
            reserva = f"O Robô tem um post reservado para as {quando:%H:%M} e este envio derrubaria a reserva"
            saida = f"Poste depois das {quando + publicar.ESPACO:%H:%M}, ou mude a hora da reserva"
            raise revisar.Recusa(f"Não enviei. {reserva}. {saida}")


def _marcadas(vista, numero):
    da_fila = [p for p in fila.com(vista.estado, "aprovado") if p.get("revisao") != numero]
    do_robo = [f for n, f in marcas_do_robo.marcadas(vista.pasta).items() if n != numero]
    horas = [(fila.momento(p["quando"]), len(p["partes"])) for p in da_fila]
    return horas + [(fila.momento(f["quando"]), f["partes"]) for f in do_robo]


def saiu_perto(vista, quando):
    return any(abs(feita - quando) < publicar.ESPACO for feita in vista.saidos)


def cabe(vista, numero, partes, quando):
    estado, agora = vista.estado, vista.agora
    if saiu_perto(vista, quando):
        return False
    marcados = _marcadas(vista, numero)
    feitas = [fila.momento(r["quando"]) for r in publicar.Rodada(estado, vista.pasta, agora, {}).saidas()]
    if any(abs(hora - quando) < publicar.ESPACO for hora, _ in marcados):
        return False
    if quando == agora and any(hora <= agora for hora, _ in marcados):
        return False
    if any(quando - feita < publicar.ESPACO for feita in feitas):
        return False
    dia = quando.date()
    ocupadas = sum(feita.astimezone(quando.tzinfo).date() == dia for feita in feitas)
    ocupadas += sum(n for hora, n in marcados if hora.astimezone(quando.tzinfo).date() == dia)
    return not ocupadas or ocupadas + partes <= publicar.POSTS_POR_DIA


def vaga(vista, numero, partes):
    agora = vista.agora
    if cabe(vista, numero, partes, agora):
        return {"agora": True, "dia": f"{agora:%Y-%m-%d}", "hora": f"{agora:%H:%M}"}
    quando = agora.replace(minute=agora.minute // 30 * 30, second=0, microsecond=0)
    for _ in range(DIAS_DE_BUSCA * 48):
        quando += PASSO
        if cabe(vista, numero, partes, quando):
            return {"agora": False, "dia": f"{quando:%Y-%m-%d}", "hora": f"{quando:%H:%M}"}
    return {"agora": False, "dia": "", "hora": ""}
