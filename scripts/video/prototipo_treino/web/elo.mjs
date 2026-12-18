const { document, location, fetch, setInterval } = globalThis;

const elo = document.getElementById('outra');
const dados = await (await fetch('/dados.json')).json();

if (dados.outra) {
  elo.hidden = false;
  setInterval(() => {
    elo.href = `${dados.outra}?f=${new URL(location.href).searchParams.get('f') ?? ''}`;
  }, 300);
}
