import re

from scripts.coletor import filtro

SAUDE = (
    r"saude|medic\w*|doutora?|hospital\w*|clinic\w*|consultas?|exames?|remedios?|antibiotic\w*|vacin\w*|cirurgi\w*|pressao|diabet\w*"
    r"|ansiedade|ansios[oa]|depress\w*|terapi\w*|terapeut\w*|psic(?:olog|iatr)\w*|insonia|dor(?:es)?|doen\w*|febre|gripe|virose|covid"
    r"|cancer|gravid\w*|dieta|emagrec\w*|engord\w*|burnout|panico|exaust\w*|health\w*|doctors?|sick|illness|disease|surgery|blood"
    r"|anxi\w*|therap\w*|pregnan\w*|insomnia|headache|flu|fever|pills?"
)
DINHEIRO = (
    r"dinheiro|grana|salario\w*|fatur\w*|lucr(?:o|os|ei|ar|ou|ativ\w*)|prejuizo\w*|renda|reais|paguei|pagar|pagou|pag[oa]|pagamento\w*"
    r"|boleto\w*|divida\w*|emprestimo\w*|invest\w*|financ\w*|imposto\w*|aluguel|mensalidade\w*|orcamento\w*|preco\w*|custo\w*|custou|car[oa]"
    r"|cobr(?:ei|ar|ou|anca)\w*|vend(?:i|a|as|eu|er|endo|emos)|compr(?:ei|a|as|ar|ou)|money|salary|revenue|profit\w*|income|earn\w*"
    r"|paid|pay(?:s|ing|ment|ments|check)?|price\w*|cost\w*|invoice\w*|debt\w*|loan\w*|rent|tax(?:es)?|budget\w*|dollars?|usd|brl|mrr|arr"
    r"|sales?|sold|selling|bought"
)
CLIENTE = r"client\w*|fregues\w*|customer\w*|contrat\w*|contract\w*|proposta comercial|chefe|patrao|demiti\w*|boss|fired"
INTIMO = (
    r"sozinh[oa]|solidao|namor\w*|espos[oa]|marido|casament\w*|divorc\w*|separacao|me separei|terminei com|brig(?:a|as|uei|amos|ou)"
    r"|chor(?:o|ei|ou|ar|ando)|trist\w*|medo|vergonha|saudades?|familia\w*|mae|pai|filh[oa]s?|irma(?:o|os|s)?|sexo|sexual\w*"
    r"|me sint\w*|me senti\w*|deus|igreja|orei|rezar|morreu|morte|falec\w*|luto|bebi|bebidas?|alcool|drogas?|cigarro"
    r"|lonely|loneliness|alone|girlfriend|boyfriend|wife|husband|marri\w*|divorce\w*|breakup|cried|crying|sad|sadness|afraid|scared"
    r"|ashamed|family|mother|father|mom|dad|son|daughter|brother|sister|sex|god|church|pray\w*|died|death|grief|drunk|alcohol|drugs"
    r"|i feel|i am feeling|i'm feeling"
)
VALOR = r"r\$|us\$|\$ ?\d|\b\d+ ?(?:k|mil)\b.{0,30}\b(?:mes|ano|month|year)\b"
FORA = re.compile(rf"\b(?:{SAUDE}|{DINHEIRO}|{CLIENTE}|{INTIMO})\b|{VALOR}")


def fora(texto):
    return bool(FORA.search(filtro.dobrar(texto)))
