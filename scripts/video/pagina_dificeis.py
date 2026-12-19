import argparse
import json
import os
import sys

from scripts.freios import saida_utf8

USO = """Gera a página de voto das palavras difíceis (Lavish) a partir do JSON de `palavras_dificeis` e do mapa de fala.

A página mostra uma palavra por vez, o dono vota manter, tirar ou outra dica, e no fim copia o resumo.
Segue o contrato de docs/pagina-de-voto.md. Confira depois com python -m scripts.video.votar <url ou pasta>."""
SAIDA = ".lavish/palavras-dificeis-1812/index.html"
OPCOES = (
    ("manter", "Manter com esta dica", "A palavra continua na lista e o treino usa a dica do mapa."),
    ("tirar", "Tirar da lista", "A palavra deixa de contar como difícil."),
    ("outra", "Manter, com outra dica", "A palavra fica, mas a dica precisa mudar. Diga qual no resumo."),
)
FUNIL = (
    ("1", "Contar", "cada palavra dita nas tomadas"),
    ("2", "Filtrar", "homófona, frase pulada, 2 letras"),
    ("3", "Reprovar", "erro alto no treino ou gravação"),
)
DESCARTADAS = (
    ("improve, test, coverage, over, time", "vinham de uma frase inteira que você pulou (c9-p2-d3), contadas como erro"),
    ("wait", "a última palavra de “cut the wait”, dita como weight (homófonas)"),
)


def _com_dica(item):
    return isinstance(item, dict) and item.get("word") and item.get("respell")


def _ditas(mapa):
    for cena in mapa:
        itens = [i for ponto in cena.get("pontos", []) for i in (ponto.get("en") or {}).get("say") or []]
        yield from ((cena["cena"], i) for i in itens if _com_dica(i))


def dicas_do_mapa(mapa):
    achadas = {}
    for numero, item in _ditas(mapa):
        dica = achadas.setdefault(item["word"], {"respell": item["respell"], "ipa": item.get("ipa", ""), "tip": item.get("tip", ""), "cenas": []})
        if numero not in dica["cenas"]:
            dica["cenas"].append(numero)
    return achadas


def cartoes(dificeis, dicas):
    saida = []
    for item in dificeis["palavras"]:
        dica = dicas.get(item["palavra"], {"respell": "", "ipa": "", "tip": "", "cenas": []})
        saida.append({"palavra": item["palavra"], "motivos": item["motivos"], "ditos": item["ditos"], "erros": item["erros_gravacao"] + item["erros_treino"], "vezes": item["gravacao"] + item["treino"], **dica})
    return saida


def barra(erros, vezes):
    largura = 240 * erros / vezes if vezes else 0
    return (
        f'<svg viewBox="0 0 260 44" style="max-width:360px" role="img" aria-labelledby="b{erros}{vezes}"><title id="b{erros}{vezes}">{erros} de {vezes} vezes ouvida errada</title>'
        f'<rect x="10" y="8" width="240" height="14" rx="3" fill="none" stroke="currentColor" opacity=".4"/>'
        f'<rect x="10" y="8" width="{largura:.1f}" height="14" rx="3" fill="currentColor"/>'
        f'<text x="10" y="38" font-size="11" fill="currentColor">{erros} de {vezes} ouvidas errado</text></svg>'
    )


def funil():
    caixas = "".join(
        f'<g id="f{n}"><title>{t}: {d}</title><rect x="{10 + (int(n) - 1) * 200}" y="10" width="180" height="56" rx="6" fill="none" stroke="currentColor"/>'
        f'<text x="{20 + (int(n) - 1) * 200}" y="34" font-size="14" font-weight="700" fill="currentColor">{n}. {t}</text>'
        f'<text x="{20 + (int(n) - 1) * 200}" y="54" font-size="9" fill="currentColor" opacity=".75">{d}</text></g>'
        for n, t, d in FUNIL
    )
    setas = "".join(f'<path id="s{i}" d="M{192 + i * 200} 38 h16" stroke="currentColor" stroke-width="2" marker-end="url(#ponta)"/>' for i in range(2))
    return (
        '<svg viewBox="0 0 610 76" role="img" aria-labelledby="tf"><title id="tf">Três passos: contar, filtrar, reprovar</title>'
        '<defs><marker id="ponta" markerWidth="8" markerHeight="8" refX="6" refY="4" orient="auto"><path d="M0 0 L8 4 L0 8 Z" fill="currentColor"/></marker></defs>'
        f"{caixas}{setas}</svg>"
    )


def cartao_html(c):
    cenas = ", ".join(f"cena {n}" for n in c["cenas"]) or "fora do mapa"
    ditos = ", ".join(c["ditos"]) or "sem registro"
    return (
        f'<article class="item card card-border bg-base-100" data-palavra="{c["palavra"]}" hidden><div class="card-body">'
        f'<h2 class="card-title text-3xl">{c["palavra"]}</h2>'
        f'<p>{"; ".join(c["motivos"])}. Ouvida como <strong>{ditos}</strong>.</p>{barra(c["erros"], c["vezes"])}'
        f'<dl class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1"><dt class="opacity-70">Dica no mapa</dt><dd><code>{c["respell"]}</code> <span class="opacity-70">{c["ipa"]}</span></dd>'
        f'<dt class="opacity-70">Como dizer</dt><dd>{c["tip"]}</dd><dt class="opacity-70">Onde aparece</dt><dd>{cenas}</dd></dl></div></article>'
    )


def botoes():
    return "".join(
        f'<button type="button" class="btn btn-outline btn-block justify-start h-auto py-3 text-left" data-voto-opcao="{valor}">'
        f'<span class="block"><strong>{nome}</strong><br><span class="font-normal opacity-75">{explica}</span></span></button>'
        for valor, nome, explica in OPCOES
    )


PAGINA = """<!doctype html>
<html lang="pt-BR" data-theme="luxury" data-lavish-annotate="off">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Palavras que você erra: manter ou tirar?</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/daisyui@5.5.19/daisyui.css">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/daisyui@5.5.19/themes.css">
<script src="https://cdn.jsdelivr.net/npm/@tailwindcss/browser@4.2.4/dist/index.global.js"></script>
<style>
*, *::before, *::after { box-sizing: border-box; }
:where(.grid, .flex) > * { min-width: 0; }
:where(p, h1, h2, h3, li, dd, dt, td, th) { overflow-wrap: anywhere; }
:where(img, svg) { max-width: 100%; height: auto; }
body { background: var(--color-base-200, #1c1917); color: var(--color-base-content, #e7e5e4); margin: 0; font-family: system-ui, sans-serif; }
main { max-width: 760px; margin: 0 auto; padding: 24px 16px 64px; display: grid; gap: 20px; }
[hidden] { display: none !important; }
#fim textarea { width: 100%; min-height: 9rem; font-family: ui-monospace, monospace; }
</style>
</head>
<body>
<main>
<header><h1 class="text-2xl font-bold">Palavras que você erra: manter ou tirar da lista?</h1>
<p class="opacity-80">O treino usa uma lista de palavras difíceis. A conta já foi limpa: de 8 palavras sobraram 2. Falta só o seu voto em cada uma.</p></header>
<section class="card card-border bg-base-100"><div class="card-body"><h2 class="card-title">Como uma palavra entra na lista</h2>@FUNIL@
<ul class="list-disc pl-5 text-sm opacity-90">@DESCARTADAS@</ul></div></section>
<section id="voto" data-voto-itens='@ITENS@'>
<p id="progresso" class="font-semibold"></p>
@CARTOES@
<div class="grid gap-2 mt-4">@BOTOES@</div>
</section>
<section id="fim" hidden><div class="card card-border bg-base-100"><div class="card-body"><h2 class="card-title">Seu voto</h2>
<p>Copie o resumo e mande para o chief.</p>
<textarea class="textarea textarea-bordered" data-voto-resumo readonly></textarea>
<button type="button" class="btn btn-primary" id="enviar">Enviar ao chief</button></div></div></section>
</main>
<script>
const itens = JSON.parse(document.getElementById('voto').dataset.votoItens);
const votos = {};
let atual = 0;
const cartoes = [...document.querySelectorAll('.item')];
const resumo = () => itens.map(p => p + ': ' + (votos[p] || 'sem voto')).join('\\n');
function mostrar() {
  cartoes.forEach(c => { c.hidden = c.dataset.palavra !== itens[atual]; });
  document.getElementById('progresso').textContent = 'Palavra ' + (atual + 1) + ' de ' + itens.length;
}
function terminar() {
  document.getElementById('voto').hidden = true;
  document.getElementById('fim').hidden = false;
  document.querySelector('[data-voto-resumo]').value = resumo();
}
document.querySelectorAll('[data-voto-opcao]').forEach(b => b.addEventListener('click', () => {
  votos[itens[atual]] = b.dataset.votoOpcao;
  atual += 1;
  if (atual >= itens.length) terminar(); else mostrar();
}));
document.getElementById('enviar').addEventListener('click', () => {
  if (window.lavish && window.lavish.queuePrompt) window.lavish.queuePrompt('Voto das palavras difíceis:\\n' + resumo(), { tag: 'voto', text: 'Voto das palavras difíceis' });
});
mostrar();
</script>
</body>
</html>
"""


def pagina(dificeis, mapa):
    lista = cartoes(dificeis, dicas_do_mapa(mapa))
    trocas = {
        "@FUNIL@": funil(),
        "@DESCARTADAS@": "".join(f"<li><strong>{nomes}</strong>: {motivo}.</li>" for nomes, motivo in DESCARTADAS),
        "@ITENS@": json.dumps([c["palavra"] for c in lista], ensure_ascii=False),
        "@CARTOES@": "".join(cartao_html(c) for c in lista),
        "@BOTOES@": botoes(),
    }
    texto = PAGINA
    for chave, valor in trocas.items():
        texto = texto.replace(chave, valor)
    return texto


def _ler(caminho):
    with open(caminho, encoding="utf-8") as arquivo:
        return json.load(arquivo)


def main(argv=None):
    saida_utf8.configurar()
    analisador = argparse.ArgumentParser(prog="pagina_dificeis", description=USO, formatter_class=argparse.RawDescriptionHelpFormatter)
    analisador.add_argument("dificeis", help="JSON da lista (saída de palavras_dificeis --json)")
    analisador.add_argument("--mapa", required=True, help="mapa_fala.json com as dicas")
    analisador.add_argument("--saida", default=SAIDA, help="onde gravar o HTML (padrão %(default)s)")
    argumentos = analisador.parse_args(argv)
    try:
        texto = pagina(_ler(argumentos.dificeis), _ler(argumentos.mapa))
    except (OSError, ValueError, KeyError) as erro:
        sys.stderr.write(f"pagina_dificeis: {erro}\n")
        return 2
    os.makedirs(os.path.dirname(os.path.abspath(argumentos.saida)), exist_ok=True)
    with open(argumentos.saida, "w", encoding="utf-8") as arquivo:
        arquivo.write(texto)
    sys.stdout.write(f"{argumentos.saida}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
