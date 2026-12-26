CARREGOU = 'article[data-testid="tweet"], article[data-testid="notification"], [data-testid="emptyState"]'

ARTIGOS = r"""
() => {
  const texto = no => !no ? '' : [...no.childNodes].map(c =>
    c.nodeType === 3 ? c.textContent : c.nodeName === 'IMG' ? (c.alt || '') : c.nodeName === 'BR' ? '\n' : texto(c)).join('');
  return [...document.querySelectorAll('article[data-testid="tweet"]')].map(artigo => {
    const citado = [...artigo.querySelectorAll('div[role="link"]')].find(d => d.querySelector('[data-testid="User-Name"]'));
    const meus = seletor => [...artigo.querySelectorAll(seletor)].filter(e => !citado || !citado.contains(e));
    const um = seletor => meus(seletor)[0];
    const soltos = meus('div, span, a').filter(e => !e.closest('[data-testid="tweetText"]')).map(e => e.textContent.trim());
    const marca = soltos.findIndex(t => /^(Article|Artigo)$/.test(t));
    const hora = um('a[href*="/status/"] time');
    const video = um('[data-testid="videoPlayer"]');
    return {
      link: hora ? hora.closest('a').getAttribute('href') : '',
      data: hora ? hora.getAttribute('datetime') : '',
      texto: texto(um('[data-testid="tweetText"]')),
      anuncio: soltos.some(t => /^(Ad|Promoted|Anúncio|Promovido)$/.test(t)),
      cortado: !!um('[data-testid="tweet-text-show-more-link"]'),
      contexto: (um('[data-testid="socialContext"]') || {}).textContent || '',
      resposta: soltos.some(t => /^(Replying to|Respondendo a)\s*@/.test(t)),
      fio: soltos.some(t => /^(Show this thread|Mostrar esta sequência|Mostrar este fio)$/.test(t)),
      artigo: marca < 0 ? null : (soltos.slice(marca + 1).find(t => t && !/^(Article|Artigo)$/.test(t)) || ''),
      metricas: um('[role="group"][aria-label]')?.getAttribute('aria-label') || '',
      alts: meus('[data-testid="tweetPhoto"] img').filter(i => !i.closest('[data-testid="videoPlayer"]')).map(i => i.alt || ''),
      video: !!video,
      duracao: video?.textContent.match(/\d{1,2}(:\d{2}){1,2}/)?.[0] || '',
      cartao: !!um('[data-testid="card.wrapper"]'),
      enquete: !!um('[data-testid="cardPoll"]'),
      citado: citado ? {
        autor: citado.querySelector('[data-testid="User-Name"]').textContent.match(/@\w{1,15}/)?.[0] || '',
        texto: texto(citado.querySelector('[data-testid="tweetText"]')),
      } : null,
    };
  });
}
"""

PAGINA = r"""
() => {
  const resto = document.body.cloneNode(true);
  resto.querySelectorAll('article, script, style, [data-testid="sidebarColumn"], [data-testid="UserDescription"], [data-testid="UserName"], [data-testid="UserProfileHeader_Items"]')
    .forEach(e => e.remove());
  const de = seletor => document.querySelector(seletor);
  const menu = de('[data-testid="SideNav_AccountSwitcher_Button"] [data-testid^="UserAvatar-Container-"]');
  return {
    caixa: !!de('[role="dialog"], [role="alertdialog"], [aria-modal="true"]'),
    fora: resto.textContent,
    conta: de('a[data-testid="AppTabBar_Profile_Link"]')?.getAttribute('href')
      || (menu ? '/' + menu.getAttribute('data-testid').slice('UserAvatar-Container-'.length) : ''),
    login: !!de('[data-testid="loginButton"], [data-testid="login"], input[autocomplete="username"]'),
    captcha: !!de('iframe[src*="arkoselabs"], iframe[src*="captcha"]'),
    aba: de('[role="tab"][aria-selected="true"]')?.innerText.trim() || '',
    vazio: de('[data-testid="emptyState"]')?.textContent || '',
    seguidores: de('a[href$="/verified_followers"], a[href$="/followers"]')?.textContent || '',
    destaques: !!de('[role="tablist"] a[href$="/highlights"]'),
  };
}
"""
