const { document, fetch, FormData } = globalThis;

const VARIANTES = [
  { chave: 'a', nome: 'Pauta', resumo: 'Papel claro. A melodia das duas vozes desenhada em cima da frase, e uma tabela de medidas.' },
  { chave: 'b', nome: 'Estúdio', resumo: 'Todas as frases à esquerda. Um ponto de tom por palavra, e um cartão para cada medida.' },
  { chave: 'c', nome: 'Palco', resumo: 'Escura, só a frase. Um traço de tom por palavra, e as medidas numa fila só.' },
];
const formulario = document.getElementById('escolha');
const estado = document.getElementById('estado');
const botao = formulario.querySelector('button[type="submit"]');

const cartao = v => `<label class="opcao">
  <input type="radio" name="variante" value="${v.chave}">
  <a href="/?variant=${v.chave}" target="_blank" rel="noopener"><img src="/capturas/${v.chave}.png" alt="Captura da variante ${v.nome}" loading="lazy"></a>
  <span class="nome"><b>${v.chave.toUpperCase()}</b>${v.nome}</span>
  <span class="resumo">${v.resumo}</span>
  <a class="abrir" href="/?variant=${v.chave}" target="_blank" rel="noopener">abrir e treinar →</a>
</label>`;

async function mostrarUltimo() {
  const votos = await (await fetch('/api/votos')).json();
  const ultimo = votos.at(-1);
  if (!ultimo) return;
  const nome = VARIANTES.find(v => v.chave === ultimo.variante)?.nome;
  estado.textContent = `Último voto registrado: ${ultimo.variante.toUpperCase()}, ${nome}${ultimo.comentario ? ` (“${ultimo.comentario}”)` : ''}. Votar de novo troca a escolha.`;
}

async function votar(evento) {
  evento.preventDefault();
  const campos = new FormData(formulario);
  botao.disabled = true;
  const resposta = await fetch('/api/voto', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ variante: campos.get('variante'), comentario: campos.get('comentario') }),
  });
  botao.disabled = false;
  if (!resposta.ok) {
    estado.textContent = `O voto não foi gravado: ${(await resposta.json()).erro}.`;
    return;
  }
  await mostrarUltimo();
}

document.getElementById('opcoes').innerHTML = VARIANTES.map(cartao).join('');
formulario.addEventListener('change', () => {
  botao.disabled = !new FormData(formulario).get('variante');
});
formulario.addEventListener('submit', evento => {
  votar(evento).catch(erro => {
    botao.disabled = false;
    estado.textContent = `O voto não foi gravado: ${erro.message}.`;
  });
});
mostrarUltimo().catch(() => {});
