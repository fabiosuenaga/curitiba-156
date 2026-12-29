# Monta o site estático em site/ a partir das páginas do painel e dos dados gerados.
# Uso: python3 monta_site.py
# Gera site/index.html (capa, de painel/capa.html), site/156.html (de painel/index.html), site/onibus.html,
# site/acesso.html, site/bairro.html e site/linha.html e copia todos os JSON de dados/ para site/dados/
# (as páginas e os dados são gerados e ficam fora do git). Os arquivos site/dash.js, site/base.css,
# site/logo.svg, site/favicon.svg, site/og.png (imagem da pré-visualização dos links) e site/lib/ são fixos
# e não são tocados.
import glob, os, re, shutil

AQUI = os.path.dirname(os.path.abspath(__file__))
ENDERECO = 'https://fabiosuenaga.github.io/curitiba-156/'   # endereço público, para a pré-visualização dos links
DADOS = sorted(glob.glob(os.path.join(AQUI, 'dados', '*.json')))
# (fonte em painel/, arquivo em site/, endereço no menu, rótulo no menu, título, descrição)
PAGINAS = [
    ('capa.html', 'index.html', './', 'Início', 'De Olho no 156 · Curitiba, bairro por bairro',
     'Como a cidade funciona no seu bairro: pedidos à Central 156, pontualidade dos ônibus e distância até o posto de saúde, '
     'a creche e a escola em cada bairro de Curitiba. Projeto independente com dados abertos.'),
    ('index.html', '156.html', '156.html', 'Central 156', 'De Olho no 156 · Curitiba',
     'De Olho no 156: painel independente dos pedidos feitos à Central 156 de Curitiba, por regional e por bairro: '
     'volume, assuntos, tempo de resposta e pedidos parados. Dados abertos da prefeitura, do IBGE e do IPPUC.'),
    ('onibus.html', 'onibus.html', 'onibus.html', 'Ônibus', 'De Olho no Ônibus · Curitiba',
     'Pontualidade dos ônibus de Curitiba: o que a tabela de horários promete e o que o GPS registra, por linha, por hora '
     'do dia, por bairro e por regional. Painel independente com dados abertos da URBS.'),
    ('acesso.html', 'acesso.html', 'acesso.html', 'Acesso', 'De Olho no Acesso · Curitiba',
     'Quem mora longe do posto de saúde, da creche, da escola, do CRAS e da UPA em Curitiba, por regional e por bairro. '
     'Painel independente com dados abertos do IPPUC, do IBGE e da URBS.'),
    ('bairro.html', 'bairro.html', 'bairro.html', 'Meu bairro', 'Meu bairro · Curitiba',
     'A ficha de cada bairro de Curitiba: o que os moradores pedem à Central 156, a pontualidade dos ônibus e a distância '
     'até o posto de saúde, a creche e a escola. Painel independente com dados abertos.'),
    ('linha.html', 'linha.html', 'linha.html', 'Minha linha', 'Minha linha · Curitiba',
     'A ficha de cada linha de ônibus de Curitiba: quantas partidas saem no horário, em que horas ela atrasa mais, '
     'quanto se espera no ponto e como ela vem andando semana a semana. Painel independente com dados abertos da URBS.'),
]
MOLDE = '''<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>@TITULO@</title>
<meta name="description" content="@DESCRICAO@">
<link rel="canonical" href="@URL@">
<meta property="og:type" content="website">
<meta property="og:site_name" content="De Olho no 156">
<meta property="og:locale" content="pt_BR">
<meta property="og:title" content="@TITULO@">
<meta property="og:description" content="@RESUMO@">
<meta property="og:url" content="@URL@">
<meta property="og:image" content="@IMAGEM@">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="De Olho no 156: como a cidade funciona no seu bairro? Mapa dos bairros de Curitiba.">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="favicon.svg" type="image/svg+xml">
<link rel="preload" href="lib/inter-latin-wght-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="base.css">
<script>try { if (localStorage.getItem("tema") === "escuro") document.documentElement.dataset.tema = "escuro"; } catch (e) {}</script>
</head>
<body>
<main class="pagina">
@CORPO@
<footer class="rodape">
  <p>Projeto independente, sem vínculo com a Prefeitura de Curitiba nem com a URBS. Dados públicos: base “156” do Portal de Dados Abertos de Curitiba, Censo 2022 do IBGE, divisa de bairros do IPPUC e dados de ônibus da URBS.</p>
</footer>
</main>
<script src="lib/d3.min.js"></script>
<script src="dash.js"></script>
<script>
@SCRIPT@
</script>
</body>
</html>
'''

logo = open(os.path.join(AQUI, 'site', 'logo.svg'), encoding='utf-8').read().strip()
for fonte, arquivo, href, _, titulo, descricao in PAGINAS:
    pagina = open(os.path.join(AQUI, 'painel', fonte), encoding='utf-8').read()
    pagina = re.sub(r'<meta name="dash-[^>]*>\n', '', pagina)             # marcas só do artefato
    pagina = pagina.replace('--font-anthropic-sans', '--fonte-sans').replace('--font-anthropic-serif', '--fonte-serif')
    nav = '<nav class="c156-nav" aria-label="Painéis">' + ''.join(
        f'<a href="{href}"' + (' aria-current="page"' if alvo == arquivo else '') + f'>{rotulo}</a>'
        for _, alvo, href, rotulo, _, _ in PAGINAS) + '</nav>'
    pagina = pagina.replace('<!--site:logo-->', '<span class="marca-logo">' + logo + '</span>')
    pagina = pagina.replace('<!--site:nav-->', nav)
    pagina = pagina.replace('<!--site:tema-->', '<button type="button" class="c156-btn" id="botao-tema" aria-pressed="false">Modo escuro</button>')
    corpo, script = re.match(r'(.*)<script>(.*)</script>\s*$', pagina, re.S).groups()
    html = (MOLDE.replace('@TITULO@', titulo).replace('@DESCRICAO@', descricao).replace('@RESUMO@', descricao)
            .replace('@URL@', ENDERECO + ('' if href == './' else href)).replace('@IMAGEM@', ENDERECO + 'og.png')
            .replace('@CORPO@', corpo.strip()).replace('@SCRIPT@', script.strip()))
    open(os.path.join(AQUI, 'site', arquivo), 'w', encoding='utf-8').write(html)

destino = os.path.join(AQUI, 'site', 'dados')
shutil.rmtree(destino, ignore_errors=True)                                # tira arquivos de versões antigas
os.makedirs(destino)
for d in DADOS:
    shutil.copy(d, destino)
print(len(PAGINAS), 'páginas e', len(DADOS), 'arquivos de dados')
