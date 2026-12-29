// Camada mínima que entrega os dados e redesenha a página.
// A página (gerada a partir de painel/index.html) registra desenhos com
// dash.draw(nome, fn) e lê dados com dash.data(id), que vêm de dados/<id>.json.
(function () {
  const PADRAO = {regional: '', bairro: '', periodo: 'ano', linha: '', servico: 'saude', comparar: ''};
  const POR_PERIODO = ['bairros', 'assuntos', 'canais'];
  const fontes = {};
  const desenhos = new Map();
  const aoMudar = [];
  const calculos = {};
  let params = Object.assign({}, PADRAO, lerEndereco());
  let agendado = false;

  function lerEndereco() {
    const p = {};
    new URLSearchParams(location.hash.slice(1)).forEach((v, k) => { if (k in PADRAO && v) p[k] = v; });
    if (p.periodo && !/^(ano|S[12]|M(0[1-9]|1[0-2]))$/.test(p.periodo)) delete p.periodo;
    return p;
  }
  function gravarEndereco() {
    const q = new URLSearchParams();
    Object.keys(PADRAO).forEach((k) => { if (params[k] !== PADRAO[k]) q.set(k, params[k]); });
    const h = q.toString();
    history.replaceState(null, '', h ? '#' + h : location.pathname + location.search);
  }
  function seguro(fn) {
    try { fn(); } catch (e) { console.error(e); }
  }
  function desenhar() {
    agendado = false;
    aoMudar.forEach((fn) => seguro(fn));
    desenhos.forEach((fn, nome) => {
      document.querySelectorAll('[data-draw="' + nome + '"]').forEach((el) => {
        if (!el.closest('[hidden]')) seguro(() => fn(el));
      });
    });
  }
  function agendar() {
    if (agendado) return;
    agendado = true;
    requestAnimationFrame(desenhar);
  }

  window.dash = {
    colors: ['var(--serie-1)', 'var(--serie-2)', 'var(--serie-3)', 'var(--serie-4)', 'var(--serie-5)'],
    data(id) {
      // Valor calculado a partir de outras fontes (dash.calc): refeito a cada leitura.
      const c = calculos[id];
      if (c) {
        const entradas = c.inputs.map((i) => window.dash.data(i));
        const ruim = entradas.find((e) => e.status !== 'ok');
        if (ruim) return {status: ruim.status, data: null, message: ruim.message};
        return {status: 'ok', data: c.fn(...entradas.map((e) => e.data))};
      }
      // Estas fontes têm um arquivo por período: só o do período escolhido é baixado,
      // e cada linha ganha a coluna "periodo" que a página usa para filtrar.
      const p = POR_PERIODO.includes(id) ? params.periodo : null;
      const arquivo = p ? id + '_' + p : id;
      let f = fontes[arquivo];
      if (!f) {
        f = fontes[arquivo] = {status: 'loading', data: [], message: null, refreshing: false, truncated: false, meta: null};
        fetch('dados/' + arquivo + '.json')
          .then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
          .then((j) => { if (p) j.rows.forEach((r) => { r.periodo = p; }); f.data = j.rows; f.meta = j.meta; f.status = 'ok'; })
          .catch((e) => { f.status = 'error'; f.message = String(e); })
          .finally(agendar);
      }
      return f;
    },
    calc(id, def) { calculos[id] = def; },
    draw(nome, fn) {
      if (fn) desenhos.set(nome, fn);
      agendar();
    },
    onData(fn) { aoMudar.push(fn); agendar(); },
    params() { return Object.assign({}, params); },
    setParams(novos) {
      Object.keys(novos).forEach((k) => { params[k] = novos[k] == null ? PADRAO[k] : novos[k]; });
      gravarEndereco();
      agendar();
    },
    resetParams() { params = Object.assign({}, PADRAO); gravarEndereco(); agendar(); },
  };

  // Tema: claro por padrão; a escolha fica guardada no navegador.
  document.querySelectorAll('#botao-tema').forEach((btn) => {
    const aplica = (escuro) => {
      if (escuro) document.documentElement.dataset.tema = 'escuro';
      else delete document.documentElement.dataset.tema;
      btn.setAttribute('aria-pressed', String(escuro));
    };
    aplica(document.documentElement.dataset.tema === 'escuro');
    btn.addEventListener('click', () => {
      const escuro = document.documentElement.dataset.tema !== 'escuro';
      aplica(escuro);
      try { localStorage.setItem('tema', escuro ? 'escuro' : 'claro'); } catch (e) { /* sem armazenamento */ }
    });
  });

  window.addEventListener('hashchange', () => { params = Object.assign({}, PADRAO, lerEndereco()); agendar(); });
  let espera;
  window.addEventListener('resize', () => { clearTimeout(espera); espera = setTimeout(agendar, 120); });
})();
