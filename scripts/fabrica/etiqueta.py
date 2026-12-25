import json
import re

from scripts.freios.de_fora import DONO_DA_FABRICA
from scripts.freios.instalar import RAIZ, Falha, chamar, rodar

ETIQUETA = "v0"
OFICIAL = re.compile(r"v\d+")
REGRA = "Etiquetas da fábrica"
CHECKS_DO_HOME = (
    "Freios",
    "Auditoria de dependências",
    "Ensaio da fábrica / Freios",
    "Ensaio da fábrica / Auditoria de dependências",
)


def commit_inteiro(ref, rodar_=rodar):
    return rodar_(["git", "rev-parse", "--verify", f"{ref}^{{commit}}"], cwd=RAIZ).strip()


def exigir_main(etiqueta, commit, rodar_=rodar):
    if not OFICIAL.fullmatch(etiqueta):
        return
    try:
        rodar_(["git", "merge-base", "--is-ancestor", commit, "origin/main"], cwd=RAIZ)
    except Falha as erro:
        raise Falha(f"{commit[:7]} não está na main do home-repo: a {etiqueta} só anda com o que já entrou por PR") from erro


def exigir_checks(commit, rodar_=rodar):
    dados = json.loads(rodar_(["gh", "api", f"repos/{DONO_DA_FABRICA}/commits/{commit}/check-runs?per_page=100"]))
    verdes = {c["name"] for c in dados["check_runs"] if c["conclusion"] == "success"}
    outros = {c["name"] for c in dados["check_runs"] if c["conclusion"] != "success"}
    faltam = [nome for nome in CHECKS_DO_HOME if nome not in verdes or nome in outros]
    if faltam:
        raise Falha(f"no commit {commit[:7]} não estão verdes: {', '.join(faltam)}")


def commit_da_etiqueta(etiqueta, rodar_=rodar):
    refs = json.loads(rodar_(["gh", "api", f"repos/{DONO_DA_FABRICA}/git/matching-refs/tags/{etiqueta}"]))
    return next((r["object"]["sha"] for r in refs if r["ref"] == f"refs/tags/{etiqueta}"), None)


def exigir_avanco(etiqueta, commit, atual, rodar_=rodar):
    if atual is None:
        return
    situacao = json.loads(rodar_(["gh", "api", f"repos/{DONO_DA_FABRICA}/compare/{atual}...{commit}"]))["status"]
    if situacao != "ahead":
        raise Falha(f"{commit[:7]} não vem depois de {atual[:7]}, onde a {etiqueta} está: ela só anda para a frente; "
                    "para desfazer uma mudança, reverta por PR e rode andar de novo")


def regra_das_etiquetas():
    return {"name": REGRA, "target": "tag", "enforcement": "active", "bypass_actors": [],
            "conditions": {"ref_name": {"include": ["refs/tags/v[0-9]", "refs/tags/v[0-9][0-9]"], "exclude": []}},
            "rules": [{"type": "deletion"}, {"type": "non_fast_forward"}]}


def em_dia(atual, certa):
    tipos = {regra["type"] for regra in atual.get("rules", [])}
    return (all(atual.get(campo) == certa[campo] for campo in ("target", "enforcement", "bypass_actors", "conditions"))
            and tipos == {regra["type"] for regra in certa["rules"]})


def proteger_etiquetas(slug=DONO_DA_FABRICA, rodar_=rodar):
    regras = json.loads(rodar_(["gh", "api", f"repos/{slug}/rulesets?per_page=100"]))
    numero = next((regra["id"] for regra in regras if regra["name"] == REGRA), None)
    certa = regra_das_etiquetas()
    if numero is None:
        chamar(("POST", f"repos/{slug}/rulesets", certa), rodar_)
        return True
    if em_dia(json.loads(rodar_(["gh", "api", f"repos/{slug}/rulesets/{numero}"])), certa):
        return False
    chamar(("PUT", f"repos/{slug}/rulesets/{numero}", certa), rodar_)
    return True


def mover(etiqueta, commit, atual, rodar_=rodar):
    if atual is None:
        return chamar(("POST", f"repos/{DONO_DA_FABRICA}/git/refs", {"ref": f"refs/tags/{etiqueta}", "sha": commit}), rodar_)
    return chamar(("PATCH", f"repos/{DONO_DA_FABRICA}/git/refs/tags/{etiqueta}", {"sha": commit, "force": False}), rodar_)
