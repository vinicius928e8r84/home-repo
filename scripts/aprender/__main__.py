import argparse
import json
import subprocess
import sys
from collections import namedtuple
from datetime import UTC, datetime
from functools import partial
from pathlib import Path

from scripts.aprender import atualizada, banco, barrar, ditado, fontes, modelo, perfil, ranking, regras, seca, seu_dia
from scripts.coletor import guarda

CASA = Path.home()
REPO = Path(__file__).resolve().parents[2]
TENTATIVAS_VAZIAS = 3
IDEIAS_MOSTRADAS = 80
Pilha = namedtuple("Pilha", "voz arquivo lote ideias", defaults=(None,))


def avisar(texto):
    crew = CASA / "home-repo/scripts/crew.py"
    subprocess.run([sys.executable, str(crew), "tell", "chief", f"[voz diária] {texto}"], check=False)


def pergunta_do_perfil(mudanca):
    crew = CASA / "home-repo/scripts/crew.py"
    texto = (
        "[voz diária] Proposta semanal para o perfil de voz; leve ao dono. Com o sim: "
        f"`python -m scripts.aprender aprovar`; com o não: `recusar`.\n{mudanca}"
    )
    return [sys.executable, str(crew), "tell", "chief", texto]


def _entregar(voz, mudanca):
    if subprocess.run(pergunta_do_perfil(mudanca), check=False).returncode == 0:
        perfil.enviada(voz)


def _feitos(pasta):
    arquivo = pasta / "feitos.json"
    lidos = json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else {}
    return {"feitas": lidos.get("feitas", []), "vazios": lidos.get("vazios", {})}


def _resposta(texto, perguntar):
    try:
        return regras.entender(perguntar(texto))
    except ValueError:
        return regras.entender(perguntar(texto))


def _um_lote(pilha, unidades, perguntar, limpar):
    guardadas = regras.ler(pilha.arquivo)
    ideias = None if pilha.ideias is None else banco.ja_propostas(pilha.ideias)[-IDEIAS_MOSTRADAS:]
    lidas, sugeridas = _resposta(regras.pedido(pilha.lote, unidades, guardadas, ideias), perguntar)
    guardadas = regras.ler(pilha.arquivo)
    novas, aceitas = regras.juntar(guardadas, lidas, regras.Lote(pilha.lote, unidades), limpar)
    feitos = _feitos(pilha.voz)
    numeros = [unidade["id"] for unidade in unidades]
    vezes = 0 if aceitas else 1 + max(feitos["vazios"].get(numero, 0) for numero in numeros)
    if aceitas:
        regras.gravar(pilha.arquivo, novas)
    if ideias is not None:
        aceitas += banco.juntar(pilha.ideias, sugeridas, unidades, limpar)
        vezes = 0 if aceitas else vezes
    if aceitas or vezes >= TENTATIVAS_VAZIAS:
        feitos["feitas"] += numeros
        feitos["vazios"] = {n: v for n, v in feitos["vazios"].items() if n not in numeros}
    else:
        feitos["vazios"] |= dict.fromkeys(numeros, vezes)
    guarda.trocar(pilha.voz / "feitos.json", json.dumps(feitos, indent=1))
    return aceitas, vezes


def aprender(pilha, unidades, perguntar, limpar):
    lote, feitas = pilha.lote, set(_feitos(pilha.voz)["feitas"])
    faltam = [unidade for unidade in unidades if unidade["id"] not in feitas]
    avisos, lidos = [], 0
    for parte in regras.lotes_de(faltam):
        try:
            aceitas, vezes = _um_lote(pilha, parte, perguntar, limpar)
        except modelo.Teto as erro:
            avisos.append(f"{lote}: {erro}; {len(faltam) - lidos} trechos pendentes")
            break
        except (OSError, ValueError) as erro:
            avisos.append(f"{lote}: falhou ({type(erro).__name__}: {str(erro)[:120]}); {len(faltam) - lidos} trechos pendentes")
            break
        lidos += len(parte)
        print(f"{lote}: {len(parte)} trechos, {aceitas} regras e ideias novas ou reforçadas")
        if not aceitas:
            fim = "desisti deles" if vezes >= TENTATIVAS_VAZIAS else "ficam pendentes"
            avisos.append(f"{lote}: resposta vazia para {len(parte)} trechos ({vezes}ª vez); {fim}")
    return faltam, avisos


def _paginas(pasta):
    guardadas = regras.ler(pasta / "voz/regras.jsonl")
    guarda.trocar(pasta / "voz/regras.md", regras.pagina("Voz: regras tiradas das revisões", guardadas, "voz"))
    guarda.trocar(pasta / "voz/como-pensa.md", regras.pagina("Como ele pensa", guardadas, "pensa"))
    pessoais = regras.ler(pasta / "autoconhecimento/observado.jsonl")
    guarda.trocar(pasta / "autoconhecimento/observado.md", regras.pagina("O que disse e o padrão observado", pessoais, "pessoal"))
    ranking.escrever(pasta)
    return guardadas


def _leitura(opcoes, agora):
    barrar.carregar(opcoes.pasta)
    return fontes.Leitura(
        opcoes.pasta,
        opcoes.videos,
        opcoes.barra,
        agora,
        dias=opcoes.dias,
        zap=opcoes.com_whatsapp,
        intimo=opcoes.com_intimo,
        sem=tuple(opcoes.sem),
        sessoes=opcoes.sessoes,
    )


def _ditados(opcoes, perguntar, limpar):
    if not opcoes.com_wispr:
        return [], []
    voz, lidas, avisos, tentadas = opcoes.pasta / "voz", [], [], set()
    for _ in range(ditado.LOTES_POR_DIA):
        try:
            unidades = ditado.unidades(opcoes.pasta, limpar)
        except barrar.SemListas as erro:
            return lidas, [*avisos, f"ditado: {erro}; nenhum ditado foi ao modelo"]
        feitas = tentadas | set(_feitos(voz)["feitas"])
        lote = next(regras.lotes_de([u for u in unidades if u["id"] not in feitas]), [])
        if not lote:
            break
        tentadas |= {u["id"] for u in lote}
        vigiada = ditado.vigiado(perguntar, opcoes.pasta, limpar, lote)
        novas, falhas = aprender(Pilha(voz, voz / "regras.jsonl", "ditado"), lote, vigiada, limpar)
        lidas, avisos = lidas + novas, avisos + falhas
    return lidas, avisos


def _sem_as_listas(pasta):
    if not (pasta / "terceiros.txt").exists():
        return "falta terceiros.txt"
    try:
        barrar.carregar(pasta)
    except barrar.SemListas as erro:
        return str(erro)
    return ""


def rodar(opcoes, agora, perguntar_modelo=modelo.perguntar):
    pasta, voz = opcoes.pasta, opcoes.pasta / "voz"
    if falta := _sem_as_listas(pasta):
        return [f"falhou: {falta} na pasta privada; sem a lista nada vai ao modelo"], ""
    with guarda.tranca(voz):
        hoje = atualizada.dia_do_dono(pasta, agora)
        quando = atualizada.hora_do_dono(pasta, agora)
        if not opcoes.sem:
            atualizada.comecar(pasta, quando)
        perguntar = partial(perguntar_modelo, voz, str(hoje), modelo=opcoes.modelo)
        limpar = fontes.limpador(pasta)
        leitura = _leitura(opcoes, agora)
        pilha = Pilha(voz, pasta / "autoconhecimento/observado.jsonl", "pessoal")
        intimas, piores = aprender(pilha, fontes.pessoais(leitura), perguntar, limpar)
        antes = regras.ler(voz / "regras.jsonl")
        ditados, falhos = _ditados(opcoes, perguntar, limpar)
        geral = Pilha(voz, voz / "regras.jsonl", "geral", None if opcoes.sem_ideias else pasta)
        novas, ruins = aprender(geral, fontes.gerais(leitura), perguntar, limpar)
        if not ruins + falhos and not opcoes.sem:
            atualizada.terminar(pasta, quando, ditados + novas, atualizada.mudancas(antes, regras.ler(voz / "regras.jsonl")))
        avisos = falhos + ruins + piores
        if not novas and not intimas and not ditados:
            avisos.append("nada novo para ler; a coleta trouxe algo?")
        paginas = _paginas(pasta)
        if opcoes.com_wispr and opcoes.sem_ideias:
            seu_dia.propor(pasta, str(hoje))
        elif opcoes.com_wispr:
            avisos += _ideias_do_dia(opcoes, str(hoje), perguntar_modelo)
        mudanca = perfil.propor(voz, opcoes.perfil, paginas, hoje)
    return avisos, mudanca


def _ideias_do_dia(opcoes, hoje, perguntar_modelo):
    perguntar = partial(perguntar_modelo, opcoes.pasta / seu_dia.DIAS, hoje, modelo=opcoes.modelo)
    try:
        frase = seu_dia.montar(opcoes.pasta, opcoes.perfil, hoje, perguntar)
    except (ValueError, OSError, subprocess.SubprocessError) as erro:
        return [f"o Seu dia ficou sem ideias de post: {type(erro).__name__}"]
    return ["o Seu dia ficou sem ideias de post: nenhuma nova passou"] if frase.startswith(f"{hoje}: 0 ") else []


def argumentos(lista=None):
    analisador = argparse.ArgumentParser(prog="python -m scripts.aprender")
    analisador.add_argument("acao", nargs="?", default="rodar", choices=("rodar", "seca", "aprovar", "recusar"))
    videos = CASA / "video-dados"
    analisador.add_argument("--pasta", type=Path, default=videos / "persona")
    analisador.add_argument("--videos", type=Path, default=videos)
    analisador.add_argument("--barra", type=Path, default=CASA / "home-repo/state/crew/_mesa/barra-do-dono.jsonl")
    analisador.add_argument("--perfil", type=Path, default=CASA / "pessoal/voz/perfil.md")
    analisador.add_argument("--sessoes", type=Path, default=CASA / ".local/share/crew/pi-agent/sessions")
    analisador.add_argument("--modelo", default=modelo.MODELO)
    analisador.add_argument("--dias", type=int, default=fontes.DIAS, help="quantos dias de falas e posts olhar para trás")
    analisador.add_argument("--sem", action="append", default=[], help="grupo que fica de fora, como post:ID (para prova)")
    analisador.add_argument("--sem-ideias", action="store_true")
    analisador.add_argument("--com-wispr", action="store_true", help="manda ao modelo os ditados já filtrados; só com o sim do dono")
    analisador.add_argument("--com-whatsapp", action="store_true", help="manda ao modelo as mensagens dele; só com o sim do dono")
    analisador.add_argument("--com-intimo", action="store_true", help="manda ao modelo o íntimo dele; só com um sim do dono para isso")
    analisador.add_argument("--sem-avisar", action="store_true", help="não manda nada ao chief nem ao dono")
    opcoes = analisador.parse_args(lista)
    if any(caminho.resolve().is_relative_to(REPO) for caminho in (opcoes.pasta, opcoes.perfil)):
        analisador.error("--pasta e --perfil não podem ficar dentro do repositório, que é público")
    return opcoes


def _sem_modelo(opcoes):
    if opcoes.acao == "seca":
        print(json.dumps(seca.medir(_leitura(opcoes, datetime.now(UTC))), ensure_ascii=False, indent=1))
        return 0
    with guarda.tranca(opcoes.pasta / "voz"):
        print(perfil.decidir(opcoes.pasta / "voz", opcoes.perfil, opcoes.acao == "aprovar"))
    return 0


def main(lista=None, perguntar_modelo=modelo.perguntar):
    opcoes = argumentos(lista)
    if opcoes.acao != "rodar":
        return _sem_modelo(opcoes)
    try:
        avisos, mudanca = rodar(opcoes, datetime.now(UTC), perguntar_modelo)
    except Exception as erro:
        if not opcoes.sem_avisar:
            avisar(f"a rodada quebrou ({type(erro).__name__}); tudo fica pendente")
        raise
    for aviso in avisos:
        print(f"AVISO {aviso}")
    if avisos and not opcoes.sem_avisar:
        avisar("; ".join(avisos)[:600])
    if mudanca:
        print(mudanca)
        if not opcoes.sem_avisar:
            _entregar(opcoes.pasta / "voz", mudanca)
    return 1 if any("falhou" in aviso for aviso in avisos) else 0


if __name__ == "__main__":
    sys.exit(main())
