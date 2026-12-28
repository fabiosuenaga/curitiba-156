# Monta o site estático em site/ a partir da página do painel e dos dados gerados.
# Uso: python3 monta_site.py
# Gera site/index.html e copia todos os JSON de dados/ para site/dados/ (os dois são gerados e ficam fora do git). Os arquivos
# site/dash.js, site/base.css, site/logo.svg, site/favicon.svg e site/lib/d3.min.js são fixos e não são tocados.
import glob, os, re, shutil

AQUI = os.path.dirname(os.path.abspath(__file__))
DADOS = sorted(glob.glob(os.path.join(AQUI, 'dados', '*.json')))

pagina = open(os.path.join(AQUI, 'painel', 'index.html'), encoding='utf-8').read()
pagina = re.sub(r'<meta name="dash-[^>]*>\n', '', pagina)                 # marcas só do artefato
pagina = pagina.replace('--font-anthropic-sans', '--fonte-sans').replace('--font-anthropic-serif', '--fonte-serif')
logo = open(os.path.join(AQUI, 'site', 'logo.svg'), encoding='utf-8').read().strip()
pagina = pagina.replace('<!--site:logo-->', '<span class="marca-logo">' + logo + '</span>')
pagina = pagina.replace('<!--site:tema-->', '<button type="button" class="c156-btn" id="botao-tema" aria-pressed="false">Modo escuro</button>')
corpo, script = re.match(r'(.*)<script>(.*)</script>\s*$', pagina, re.S).groups()

html = f'''<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>De Olho no 156 · Curitiba</title>
<meta name="description" content="De Olho no 156: painel independente dos pedidos feitos à Central 156 de Curitiba em 2026, por regional e por bairro: volume, assuntos, tempo de resposta e pedidos parados. Dados abertos da prefeitura, do IBGE e do IPPUC.">
<link rel="icon" href="favicon.svg" type="image/svg+xml">
<link rel="preload" href="lib/inter-latin-wght-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="base.css">
<script>try {{ if (localStorage.getItem("tema") === "escuro") document.documentElement.dataset.tema = "escuro"; }} catch (e) {{}}</script>
</head>
<body>
<main class="pagina">
{corpo.strip()}
<footer class="rodape">
  <p>Projeto independente, sem vínculo com a Prefeitura de Curitiba. Dados públicos: base “156” do Portal de Dados Abertos de Curitiba, Censo 2022 do IBGE e divisa de bairros do IPPUC.</p>
</footer>
</main>
<script src="lib/d3.min.js"></script>
<script src="dash.js"></script>
<script>
{script.strip()}
</script>
</body>
</html>
'''
destino = os.path.join(AQUI, 'site', 'dados')
shutil.rmtree(destino, ignore_errors=True)                                # tira arquivos de versões antigas
os.makedirs(destino)
open(os.path.join(AQUI, 'site', 'index.html'), 'w', encoding='utf-8').write(html)
for d in DADOS:
    shutil.copy(d, destino)
print('site/index.html e', len(DADOS), 'arquivos de dados')
