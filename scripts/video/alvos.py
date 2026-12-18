import argparse
import json
import re
import sys

from scripts.freios import saida_utf8
from scripts.video import voz, voz_novas
from scripts.video.voz_marcas import chave
from scripts.video.voz_texto import Achado, palavras

PADROES = ("sentence-stress", "final-consonants", "vowel-precision", "grammatical-endings", "pitch-variation")
REGRA = "alvos-de-pronuncia"
VOGAIS = "aeiouy"
LETRAS_MINIMAS = 3
SEM_S_FINAL = {"this", "was", "has", "does", "its", "his", "always", "perhaps", "across", "yes", "plus", "focus", "less", "unless", "is", "us", "as", "gets"}
SEM_ED_FINAL = {"need", "speed", "feed", "seed", "indeed", "hundred", "exceed", "proceed", "succeed", "breed", "bleed", "weed", "agreed"}
PAUSA = re.compile(r"[,.?!:;()]")
USO = """Confere os alvos de pronúncia do mapa de prosódia (prosodia.json) e, com --propor, escreve a lista de candidatos.

Cada frase leva "alvos": [{"palavra": "callers", "padrao": "vowel-precision"}], com um dos cinco padrões do dono:
sentence-stress, final-consonants, vowel-precision, grammatical-endings, pitch-variation.
O código acha pelo texto os candidatos: consoante final antes de pausa, final -ed ou -s, palavra forte (campo "forte" da entrada).
Frase com candidato e sem alvos reprova; alvo com palavra que não está na frase ou com padrão fora da lista também.
Com --dificeis LISTA (a saída de palavras_dificeis --saida), a conferência também reprova a frase que diz uma palavra difícil sem alvo para ela.
Com --propor ARQUIVO, grava as entradas com "alvos" e "ligacoes" propostos pelo código, para o dono aprovar; com --dificeis, cada palavra
difícil dita na frase vira alvo vowel-precision.
Sai com 0 sem acusação e com 1 quando há alguma."""


def candidatos(frase, entrada=None, dificeis=()):
    achados = [("vowel-precision", palavra) for palavra in dict.fromkeys(palavras(frase)) if palavra in dificeis]
    for pedaco in PAUSA.split(frase):
        todas = palavras(pedaco)
        ultima = todas[-1] if todas else ""
        if len(ultima) >= LETRAS_MINIMAS and ultima[-1] not in VOGAIS and ultima[-1].isalpha():
            achados.append(("final-consonants", ultima))
    for palavra in dict.fromkeys(palavras(frase)):
        if len(palavra) >= 5 and palavra.endswith("ed") and palavra not in SEM_ED_FINAL:
            achados.append(("grammatical-endings", palavra))
        elif len(palavra) >= 4 and palavra.endswith("s") and not palavra.endswith(("ss", "us", "is")) and palavra not in SEM_S_FINAL:
            achados.append(("grammatical-endings", palavra))
    for forte in (entrada or {}).get("forte") or []:
        achados += [("sentence-stress", palavra) for palavra in palavras(str(forte))[:1]]
    return list(dict.fromkeys(achados))


def _defeitos_dos_alvos(frase, alvos):
    todas = set(palavras(frase))
    defeitos = []
    for alvo in alvos:
        if not isinstance(alvo, dict):
            defeitos.append(f"alvo que não é um objeto: {alvo!r}")
        elif alvo.get("padrao") not in PADROES:
            defeitos.append(f"alvo com padrão fora de {list(PADROES)}: {alvo.get('padrao')!r}")
        elif not any(p in todas for p in palavras(str(alvo.get("palavra") or ""))):
            defeitos.append(f"alvo '{alvo.get('palavra')}' não está na frase")
    return defeitos


def conferir(entradas, dificeis=()):
    achados = []
    for entrada in entradas:
        frase = entrada.get("frase") or ""
        alvos = entrada.get("alvos")
        if not isinstance(alvos, list) or not alvos:
            achou = candidatos(frase, entrada, dificeis)
            if achou:
                lista = ", ".join(f"{palavra} ({padrao})" for padrao, palavra in achou)
                achados.append(Achado("prosodia.json", REGRA, f"frase com candidato a alvo [{lista}] e sem alvos: {frase}"))
            continue
        achados += [Achado("prosodia.json", REGRA, f"{defeito}: {frase}") for defeito in _defeitos_dos_alvos(frase, alvos)]
        sem_alvo = [p for p in dict.fromkeys(palavras(frase)) if p in dificeis and not any(p in palavras(str(a.get("palavra") or "")) for a in alvos if isinstance(a, dict))]
        achados += [Achado("prosodia.json", REGRA, f"palavra difícil '{p}' sem alvo: {frase}") for p in sem_alvo]
    return achados


def propor(entradas, dificeis=()):
    saida = []
    for entrada in entradas:
        frase = entrada.get("frase") or ""
        alvos = [{"palavra": palavra, "padrao": padrao} for padrao, palavra in candidatos(frase, entrada, dificeis)]
        ligacoes = [list(par) for par in voz_novas.ligacoes_possiveis(frase)]
        saida.append({**entrada, "alvos": entrada.get("alvos") or alvos, "ligacoes": entrada.get("ligacoes") or ligacoes})
    return saida


def _dificeis(caminho):
    if not caminho:
        return set()
    with open(caminho, encoding="utf-8") as arquivo:
        return {item["palavra"] for item in json.load(arquivo)["palavras"]}


def relatorio(entradas, achados):
    por_frase = {chave(e.get("frase") or "") for e in entradas}
    return [f"{len(por_frase)} frases", f"ACUSAÇÕES: {len(achados)}", *[f"  {a.onde}: [{a.regra}] {a.detalhe}" for a in achados]]


def main(argv=None):
    saida_utf8.configurar()
    analisador = argparse.ArgumentParser(prog="alvos", description=USO, formatter_class=argparse.RawDescriptionHelpFormatter)
    analisador.add_argument("prosodia", help="prosodia.json da parte")
    analisador.add_argument("--propor", metavar="ARQUIVO", help="grava as entradas com alvos e ligações propostos")
    analisador.add_argument("--dificeis", metavar="LISTA", help="lista de palavras_dificeis --saida: a conferência exige alvo para cada palavra difícil e o --propor a põe como alvo")
    argumentos = analisador.parse_args(argv)
    try:
        entradas = [e for e in voz.ler_prosodia(argumentos.prosodia, True) if isinstance(e, dict)]
    except (OSError, ValueError, SystemExit) as erro:
        sys.stderr.write(f"alvos: {erro}\n")
        return 2
    dificeis = _dificeis(argumentos.dificeis)
    if argumentos.propor:
        with open(argumentos.propor, "w", encoding="utf-8") as arquivo:
            json.dump(propor(entradas, dificeis), arquivo, ensure_ascii=False, indent=1)
    achados = conferir(entradas, dificeis)
    sys.stdout.write("\n".join(relatorio(entradas, achados)) + "\n")
    return 1 if achados else 0


if __name__ == "__main__":
    sys.exit(main())
