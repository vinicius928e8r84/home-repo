import argparse
import json
import os
import sys
from collections import Counter
from typing import NamedTuple

from scripts.freios import saida_utf8
from scripts.video import regras as registro
from scripts.video import roteiro_cenas, voz_cena, voz_congelar, voz_marcas, voz_novas, voz_perfil, voz_texto
from scripts.video import voz_regras as regras
from scripts.video.escrita import conferencia, leitura, tabela
from scripts.video.voz_texto import ANTIGAS, palavras

USO = """Confere o mapa de fala de uma parte contra o perfil de voz do dono, frase por frase.

Regras antigas (as do conferidor do resgate, contadas em PROBLEMAS): nunca diria, sinais, emoji, conectivo, frase telegráfica, fôlego, lista falada.
Regras novas: contração, frase longa, cara de apresentação, pergunta e "you" em cada cena, a tela de cada frase, a duração
estimada da parte (150 a 165 palavras por minuto) contra a meta, termo difícil com dica e saída segura, e o mapa de prosódia.

O mapa de prosódia mora em roteiro/prosodia.json, ao lado do mapa_fala.json (ou no arquivo de --prosodia), uma lista com uma entrada por frase de
"modelo" e "ponte", ligada pelo texto exato da frase:
  {"frase": "o texto exato", "forte": ["palavra forte"], "blocos": ["pedaço,", "pedaço."],
   "entonacao": "desce|sobe|pergunta|lista|contraste",
   "intencao": "segura|conversacional|expressiva|empolgada|ironica", "ligacoes": [["look", "at"]], "tela": "terminal"}
Só a fala corrida (ligacoes: pares de palavras que ligam) é pedida por padrão: frase com ligação possível e nenhuma marcada é acusação experimental.
Palavra forte, blocos, entonação e intenção ficam desligados; se vierem, são conferidos, e "--prosodia-completa" os exige em toda frase.
Os blocos juntos refazem a frase inteira; "tela" é opcional. A chave "prosodia" dentro do mapa_fala.json não é lida. O caminho padrão é prosodia.json na pasta do mapa_fala.json. A tela de uma frase é a da entrada, a do ponto ou a da cena; sem nenhuma, é trava.
Cada termo difícil é um item de "en.say" e leva "respell" (a dica) e "saida_segura" (outra forma de dizer a mesma coisa).
Tudo em inglês: título, tela e frases em português são trava (mapa-em-ingles). Experimentais (não mudam o código de saída): forma cheia que ele diria
reduzida (wanna, gonna, gotta, lemme, kinda, sorta, gimme, dunno, outta, lotta), ponto que não cabe em 6 linhas da faixa, ligação sem marca, cena com muitas
frases curtas em sequência (picada).
Depois da aprovação do dono, "--aprovar" congela o mapa (grava o sha256 ao lado, em prosodia.sha256), e só se não
houver nenhuma acusação, de regra antiga ou nova. Com o sha256 gravado, mapa mudado sem nova aprovação reprova.

Sai com 0 sem nenhuma acusação e com 1 quando há alguma; com --aprovar, sai com 0 só se congelou."""
PROSODIA_PADRAO = "prosodia.json"
TRAVA_DO_PERFIL = "perfil-de-voz"


class Resultado(NamedTuple):
    achados: list
    n_frases: int
    n_palavras: int
    maior_folego: tuple
    novas: dict
    duracao: tuple
    perfil: dict = {}
    vocabulario_fora: tuple = ()
    experimentais: tuple = ()


def frases_do_ponto(ponto):
    return list(ponto["modelo"]) + ([ponto["ponte"]] if ponto["ponte"] else [])


def pontos_do_mapa(mapa):
    for cena in mapa:
        for numero, ponto in enumerate(cena["pontos"], 1):
            yield f"c{cena['cena']}-p{numero}", ponto


def _regras_do_ponto(onde, ponto):
    frases = frases_do_ponto(ponto)
    junto = " ".join(frases)
    achados = voz_texto.nunca_diria(onde, junto) + voz_texto.sinais(onde, junto) + voz_texto.sem_conectivo(onde, junto)
    for frase in frases:
        achados += voz_texto.telegrafica(onde, frase) + voz_texto.folego(onde, frase)
    return achados + voz_texto.lista_falada(onde, ponto["modelo"])


def _regras_novas_do_ponto(onde, ponto, prosodia, completa=False):
    frases = frases_do_ponto(ponto)
    achados = voz_marcas.termos_do_ponto(onde, ponto)
    achados += voz_marcas.prosodia_do_ponto(onde, frases, prosodia, completa)
    por_frase = {voz_marcas.chave(e["frase"]): e for e in prosodia if isinstance(e, dict) and isinstance(e.get("frase"), str)}
    for frase in frases:
        achados += voz_texto.contracao(onde, frase) + voz_texto.apresentacao(onde, frase) + voz_novas.ligacao(onde, frase, por_frase.get(voz_marcas.chave(frase)))
    return achados + _regras_de_texto(onde, frases)


def _regras_de_texto(onde, frases):
    achados = voz_novas.faixa(onde, frases)
    for frase in frases:
        achados += voz_novas.ingles(onde, "a frase", frase) + voz_novas.reducoes(onde, frase)
    return achados


def _regras_da_cena(cena, prosodia):
    achados = voz_novas.ingles(f"c{cena['cena']}", "o título da cena", cena.get("titulo")) + voz_novas.ingles(f"c{cena['cena']}", "a tela da cena", cena.get("tela"))
    achados += _regras_da_cena_com_frases(cena, prosodia)
    for numero, ponto in enumerate(cena["pontos"], 1):
        achados += voz_novas.ingles(f"c{cena['cena']}-p{numero}", "a tela do ponto", ponto.get("tela"))
    return achados


def _regras_da_cena_com_frases(cena, prosodia):
    frases = [frase for ponto in cena["pontos"] for frase in frases_do_ponto(ponto)]
    achados = voz_cena.conversa_da_cena(f"c{cena['cena']}", frases) + voz_cena.picada(f"c{cena['cena']}", frases)
    for numero, ponto in enumerate(cena["pontos"], 1):
        por_frase = {voz_marcas.chave(e["frase"]): e for e in prosodia if isinstance(e, dict) and isinstance(e.get("frase"), str)}
        for frase in frases_do_ponto(ponto):
            telas = ((por_frase.get(voz_marcas.chave(frase)) or {}).get("tela"), ponto.get("tela"), cena.get("tela"))
            achados += voz_cena.tela_da_frase(f"c{cena['cena']}-p{numero}", frase, telas)
    return achados


def frases_do_mapa(mapa):
    for onde, ponto in pontos_do_mapa(mapa):
        for frase in frases_do_ponto(ponto):
            yield onde, frase


def _palavras_novas(mapa, conhecidas):
    novas = {}
    if conhecidas is None:
        return novas
    for onde, frase in frases_do_mapa(mapa):
        for palavra in palavras(frase):
            if palavra not in conhecidas and not palavra.isdigit():
                novas.setdefault(palavra, []).append(onde)
    return novas


def _medidas(mapa, conhecidas):
    n_frases = n_palavras = 0
    maior = (0, "")
    for _onde, frase in frases_do_mapa(mapa):
        n_frases += 1
        n_palavras += len(palavras(frase))
        maior = max([maior, *voz_texto.pedacos_de_folego(frase)], key=lambda par: par[0])
    return n_frases, n_palavras, maior, _palavras_novas(mapa, conhecidas)


def _separar_experimentais(achados):
    estado = {}
    def vale(achado):
        trava = voz_novas.TRAVA_DA_REGRA.get(achado.regra)
        if trava not in estado:
            estado[trava] = trava is not None and registro.experimental(trava)
        return estado[trava]
    return [a for a in achados if not vale(a)], [a for a in achados if vale(a)]


def _resultado(mapa, achados, conhecidas, meta):
    cenas = roteiro_cenas.do_mapa(mapa)
    achados, ainda_nao_vale = _separar_experimentais(achados)
    do_perfil = voz_perfil.conferir_parte(cenas)
    experimentais = (do_perfil if registro.experimental(TRAVA_DO_PERFIL) else []) + ainda_nao_vale
    achados += [a for a in do_perfil if a not in experimentais] + voz_perfil.conferir_frases(cenas)
    n_frases, n_palavras, maior, novas = _medidas(mapa, conhecidas)
    duracao = voz_cena.duracao_estimada(n_palavras)
    if meta:
        achados += voz_cena.duracao_fora_da_meta(duracao, meta)
    return Resultado(achados, n_frases, n_palavras, maior, novas, duracao, voz_perfil.medidas(cenas), tuple(voz_perfil.vocabulario_fora(cenas)), tuple(experimentais))


def conferir(mapa, conhecidas=None, prosodia=None, meta=None, **opcoes):
    prosodia = prosodia or []
    completa = opcoes.pop("completa", False)
    if opcoes:
        raise TypeError(f"opção que o voz não tem: {sorted(opcoes)}")
    achados = []
    for onde, ponto in pontos_do_mapa(mapa):
        achados += _regras_do_ponto(onde, ponto)
    for onde, ponto in pontos_do_mapa(mapa):
        achados += _regras_novas_do_ponto(onde, ponto, prosodia, completa)
    for cena in mapa:
        achados += _regras_da_cena(cena, prosodia)
    todas = [frase for _onde, frase in frases_do_mapa(mapa)]
    achados += voz_marcas.prosodia_sobrando("prosodia.json", todas, prosodia)
    return _resultado(mapa, achados, conhecidas, meta)


def mapa_do_roteiro(dados):
    return [
        {"cena": c.numero, "titulo": c.nome, "fecho": c.fecho, "tela": "", "pontos": [{"modelo": list(p.frases), "ponte": None} for p in c.pontos]}
        for c in roteiro_cenas.do_roteiro(dados)
    ]


def conferir_roteiro(dados, meta=None):
    mapa = mapa_do_roteiro(dados)
    achados = []
    for onde, ponto in pontos_do_mapa(mapa):
        achados += _regras_do_ponto(onde, ponto)
        for frase in ponto["modelo"]:
            achados += voz_texto.contracao(onde, frase) + voz_texto.apresentacao(onde, frase)
        achados += _regras_de_texto(onde, ponto["modelo"])
    for cena in mapa:
        frases = [f for p in cena["pontos"] for f in p["modelo"]]
        achados += voz_cena.conversa_da_cena(f"c{cena['cena']}", frases) + voz_cena.picada(f"c{cena['cena']}", frases)
        achados += voz_novas.ingles(f"c{cena['cena']}", "o título da cena", cena["titulo"])
    return _resultado(mapa, achados, None, meta)


def _ler(caminho):
    with open(caminho, encoding="utf-8") as arquivo:
        return json.load(arquivo)


def palavras_conhecidas(transcricoes, roteiro):
    if not transcricoes and not roteiro:
        return None
    conhecidas = set()
    for caminho in transcricoes:
        for frase in _ler(caminho)["frases"]:
            conhecidas |= set(palavras(frase["texto"]))
    for cena in _ler(roteiro) if roteiro else []:
        conhecidas |= set(palavras(cena["fala_esperada"]))
    return conhecidas


def ler_prosodia(caminho, explicito):
    if not os.path.exists(caminho):
        if explicito:
            raise SystemExit(f"voz: não achei o mapa de prosódia {caminho}")
        return []
    dados = _ler(caminho)
    entradas = dados.get("frases") if isinstance(dados, dict) else dados
    if not isinstance(entradas, list):
        raise SystemExit(f'voz: {caminho} precisa ser uma lista de entradas ou {{"frases": [...]}}')
    return entradas


def _linhas(achados):
    return [f"  {a.onde}: [{a.regra}] {a.detalhe}" for a in achados]


def medidas_do_perfil(medida):
    return (
        f"perfil: mediana {medida['mediana']:g} palavras por frase; {voz_perfil.percentual(medida['longas'])} das frases acima do p90 dele;"
        f" {voz_perfil.percentual(medida['perguntas'])} em pergunta; cenas sem palavra de apoio: {medida['sem_apoio'] or 'nenhuma'}"
    )


def relatorio(resultado):
    antigas = [a for a in resultado.achados if a.regra in ANTIGAS]
    novas = [a for a in resultado.achados if a.regra not in ANTIGAS]
    por_regra = ", ".join(f"{regra} {n}" for regra, n in sorted(Counter(a.regra for a in novas).items()))
    media = resultado.n_palavras / resultado.n_frases if resultado.n_frases else 0
    linhas = [
        f"{resultado.n_frases} frases, {resultado.n_palavras} palavras; média {media:.1f} por frase;"
        f" maior fôlego: {resultado.maior_folego}"
    ]
    if resultado.perfil:
        linhas.append(medidas_do_perfil(resultado.perfil))
    menor, maior = resultado.duracao
    linhas.append(f"duração estimada: {menor:.1f} a {maior:.1f} min ({regras.PPM_MINIMO} a {regras.PPM_MAXIMO} palavras por minuto)")
    if resultado.vocabulario_fora:
        linhas.append(f"vocabulário fora do que ele disse (informativo, não é acusação): {len(resultado.vocabulario_fora)} palavras: {', '.join(resultado.vocabulario_fora)}")
    if resultado.novas:
        linhas.append(f"palavras que não estão nas gravações dele nem no roteiro aprovado: {dict(sorted(resultado.novas.items()))}")
    linhas += [f"PROBLEMAS: {len(antigas)} (regras antigas)", *_linhas(antigas)]
    linhas += [f"REGRAS NOVAS: {len(novas)} acusações" + (f" ({por_regra})" if por_regra else ""), *_linhas(novas)]
    if resultado.experimentais:
        linhas += [f"experimental: reprovaria: {len(resultado.experimentais)} acusações (não mudam o código de saída)", *_linhas(resultado.experimentais)]
    return linhas


def da_escrita(dados):
    sem_titulo = [f"cena {cena.numero}: sem título; só avisa, não barra" for cena in roteiro_cenas.das_cenas(dados) if not cena.nome]
    return conferencia.linhas(conferencia.conferir(leitura.do_roteiro(dados), regras=[r for r in tabela.do_tipo("roteiro") if r.id not in tabela.DO_VOZ])) + sem_titulo


def main(argv=None):
    saida_utf8.configurar()
    analisador = argparse.ArgumentParser(prog="voz", description=USO, formatter_class=argparse.RawDescriptionHelpFormatter)
    analisador.add_argument("mapa", help="mapa_fala.json da parte")
    analisador.add_argument("--transcricao", action="append", default=[], help="transcrição das gravações dele (repetível)")
    analisador.add_argument("--roteiro", help="roteiro aprovado, cenas.json")
    analisador.add_argument("--prosodia", help=f"mapa de prosódia congelado (padrão: {PROSODIA_PADRAO} na pasta do mapa_fala.json)")
    analisador.add_argument("--meta", nargs=2, type=float, metavar=("MIN", "MAX"), help="meta de duração da parte, em minutos")
    analisador.add_argument("--prosodia-completa", action="store_true", help="exige também palavra forte, blocos, entonação e intenção em toda frase (desligado por padrão)")
    analisador.add_argument("--aprovar", action="store_true", help="congela o mapa de prosódia depois da aprovação do dono")
    argumentos = analisador.parse_args(argv)
    conhecidas = palavras_conhecidas(argumentos.transcricao, argumentos.roteiro)
    caminho = argumentos.prosodia or os.path.join(os.path.dirname(os.path.abspath(argumentos.mapa)), PROSODIA_PADRAO)
    prosodia = ler_prosodia(caminho, bool(argumentos.prosodia))
    dados = _ler(argumentos.mapa)
    if roteiro_cenas.e_roteiro(dados):
        resultado = conferir_roteiro(dados, argumentos.meta)
        print("\n".join([*relatorio(resultado), *da_escrita(dados)]))
        return 1 if resultado.achados else 0
    resultado = conferir(dados, conhecidas, prosodia, argumentos.meta, completa=argumentos.prosodia_completa)
    escrita = da_escrita(dados)
    if argumentos.aprovar:
        aprovado, linhas = voz_congelar.aprovar(caminho, prosodia, resultado.achados)
        print("\n".join([*relatorio(resultado), *linhas, *escrita]))
        return 0 if aprovado else 1
    resultado.achados.extend(voz_congelar.conferir(caminho, prosodia))
    print("\n".join([*relatorio(resultado), *escrita]))
    return 1 if resultado.achados else 0


if __name__ == "__main__":
    sys.exit(main())
