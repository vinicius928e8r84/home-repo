import { NOTA } from './partes.mjs';

function linhaDaLeitura(l) {
  const nota = l.nota === null ? '' : ` ${NOTA[l.nota]}`;
  return `<tr class="${nota}" data-medida="${l.chave}"><th>${l.nome}</th>
    <td class="voce">${l.voce ?? '<s>—</s>'}</td><td class="modelo">${l.modelo ?? ''}</td>
    <td class="unidade">${l.unidade}</td><td class="como">${l.como}</td></tr>`;
}

function daFrase(linha) {
  const cabeca = linha.tentativa ? 'você' : '';
  return `<table><thead><tr><th></th><td class="voce">${cabeca}</td><td class="modelo">modelo</td><td></td><td class="como">como foi medido</td></tr></thead>
    <tbody>${linha.leitura.map(linhaDaLeitura).join('')}</tbody></table>`;
}

function medidasDoPonto(linhas) {
  const medidas = [];
  for (const linha of linhas) {
    linha.leitura.forEach((l, k) => {
      if (medidas.some(m => m.chave === l.chave)) return;
      medidas.splice(medidas.findIndex(m => m.chave === linha.leitura[k - 1]?.chave) + 1, 0, l);
    });
  }
  return medidas;
}

function celula(l, propria) {
  if (!l) return '<td class="par"></td>';
  const nota = l.nota === null ? '' : ` ${NOTA[l.nota]}`;
  return `<td class="par${nota}"><b>${l.voce ?? '<s>—</s>'}</b><small>${l.modelo ?? (propria ? l.unidade : '')}</small></td>`;
}

function doPonto(linhas) {
  const cabeca = linhas.map((_, n) => `<td class="par">frase ${n + 1}</td>`).join('');
  const corpo = medidasDoPonto(linhas).map(medida => {
    const daMedida = linhas.map(linha => linha.leitura.find(l => l.chave === medida.chave));
    const propria = daMedida.some(l => l && l.unidade !== medida.unidade);
    const celulas = daMedida.map(l => celula(l, propria)).join('');
    return `<tr data-medida="${medida.chave}"><th>${medida.nome}<small>${propria ? '' : medida.unidade}</small></th>${celulas}<td class="como">${medida.como}</td></tr>`;
  }).join('');
  return `<table class="do-ponto"><thead><tr><th><small>você em cima, modelo embaixo</small></th>${cabeca}<td class="como">como foi medido</td></tr></thead>
    <tbody>${corpo}</tbody></table>`;
}

export const tabela = ctx => (ctx.pontoInteiro ? doPonto(ctx.linhas) : daFrase(ctx.atual));
