# De Olho no 156

O que Curitiba pede à prefeitura, e o que fica sem resposta. Painel independente com os pedidos feitos à Central 156 da Prefeitura de Curitiba no ano, vistos por regional e por bairro: quantos pedidos, sobre o quê, quanto tempo levam para ter resposta e onde ficam parados.

Usa só dados públicos. Não há endereços nem dados pessoais nos arquivos deste repositório.

## O que o painel mostra

- Pedidos por regional e por bairro, no total e por mil habitantes, no ano inteiro, por semestre ou por mês.
- Pontos de atenção: sinais de deficiência e oportunidades de melhoria em cada local, gerados por regras fixas.
- Tempo mediano até a resposta e parcela de pedidos sem conclusão.
- Os assuntos mais pedidos, separados em solicitações de serviço e em reclamações e denúncias.
- A evolução mês a mês, comparada com 2025, e os canais por onde os pedidos chegam.
- Mapa dos bairros, colorido pela medida escolhida.
- Gargalos: serviços e órgãos com mais pedidos parados há mais de 90 dias.

## Fontes

| Dado | Fonte | Arquivo |
|---|---|---|
| Pedidos do 156 | Portal de Dados Abertos de Curitiba, base "156" (espelho C3SL/UFPR) | não versionado, veja abaixo |
| População por bairro | IBGE, Censo 2022, agregados por bairro (básico) | `dados/ibge_censo2022_bairros_basico_BR.csv` |
| Divisa de bairros | IPPUC, geodownloads (SIRGAS 2000 / UTM 22S) | `dados/ippuc/` |

Os dados são refeitos toda segunda-feira por `atualiza.py`, rodado pelo GitHub Actions (`.github/workflows/atualizar.yml`). Se a rotina falhar, ela abre uma issue no repositório (ou comenta na que já estiver aberta) com o link da execução, e o site segue com os dados anteriores. A data do arquivo em uso aparece no alto de cada página.

## Atualização automática

```sh
python3 atualiza.py PASTA_PARA_OS_ARQUIVOS_BRUTOS    # baixa o que falta, recalcula e confere
```

O script olha a listagem do espelho do C3SL/UFPR e escolhe sozinho o que usar:

- 156: o arquivo mais recente do ano. Em janeiro, enquanto o ano novo tem poucos dias, fica o último arquivo do ano anterior.
- Ônibus: os dias úteis das últimas 4 semanas completas. Dias com tabela reduzida (feriado) ou sem arquivo no espelho saem da conta; com menos de 10 dias, o script para com erro.

Se a entrada for a mesma da última vez, aquela parte não é refeita. No fim, confere se os números fazem sentido (volume de pedidos e de partidas, parte encontrada no GPS) e para com erro se não fizerem, sem publicar nada. No GitHub, a rotina grava os arquivos novos em `dados/` e dispara a publicação do site; também pode ser rodada à mão na aba Actions.

## Como gerar os dados à mão

Precisa só de Python 3, sem bibliotecas extras.

```sh
# 1. Baixe a base mais recente (troque a data) e a do fim do ano anterior
curl -O http://dadosabertos.c3sl.ufpr.br/curitiba/156/2026-12-28_156_-_Base_de_Dados.csv
curl -O http://dadosabertos.c3sl.ufpr.br/curitiba/156/2025-12-31_156_-_Base_de_Dados.csv

# 2. Gere os arquivos agregados em dados/
BASE=2026-12-28_156_-_Base_de_Dados.csv
ANTERIOR=2025-12-31_156_-_Base_de_Dados.csv
python3 agrega.py   "$BASE" dados "$ANTERIOR"
python3 gargalos.py "$BASE" dados
python3 mapa.py     dados/ippuc/DIVISA_DE_BAIRROS.shp "$BASE" dados
python3 insights.py dados                  # depois dos outros: lê o que eles geraram
```

Cada arquivo da base traz os pedidos do ano até a data do nome. O ano anterior é opcional: sem ele, o painel fica sem a comparação entre os anos. Os scripts usam a data do nome do arquivo como referência, então mantenha o nome original.

## Painel dos ônibus (protótipo)

A página `painel/onibus.html` compara a tabela de horários da URBS com o registro de GPS dos ônibus, por linha, por hora do dia, por bairro e por regional. Nas linhas com ônibus a cada 10 minutos ou menos, mede também o intervalo entre um ônibus e outro e a espera média no ponto (`onibus_intervalos.json`). Os dados vêm do espelho público do C3SL/UFPR (`http://dadosabertos.c3sl.ufpr.br/curitibaurbs/`); o serviço oficial da URBS exige chave de acesso.

```sh
# Para cada dia D: tabelaVeiculo, pontosLinha e linhas de D, e veiculos de D+1
# (o arquivo de veículos de um dia traz as posições do dia anterior; são cerca de 20 MB por dia)
python3 onibus.py PASTA_COM_OS_ARQUIVOS dados 2026-12-07 2026-12-08 2026-12-09 2026-12-10 2026-12-11
python3 onibus_156.py PASTA/AAAA-MM-DD_156_-_Base_de_Dados.csv dados   # reclamações do 156 x pontualidade
python3 onibus_insights.py dados           # pontos de atenção, depois dos dois acima
```

O método e os limites estão no alto de `onibus.py` e nas notas da página. Partidas que aparecem na tabela sem veículo (operadores fora do registro de GPS, quase sempre em linhas metropolitanas) ficam fora da conta. O recorte por bairro e regional usa o bairro onde fica o ponto de partida (divisa do IPPUC em `dados/ippuc`) e precisa de `dados/mapa.json`, gerado antes por `mapa.py`; ele fala dos pontos com horário na tabela, quase sempre terminais e pontos finais, não de todos os ônibus que passam pelo bairro. Em resumo: cada partida programada é procurada no GPS dos ônibus da mesma linha, a até 100 metros do ponto, e conta como "no horário" se saiu de 1 minuto antes a 5 minutos depois.

O histórico fica em `dados/onibus_semanas.json` (um resumo por semana da rede, de cada regional e bairro) e em `dados/onibus_semanas_linhas.json` (de cada linha, baixado pela página só quando uma linha é escolhida). A cada rodada, `onibus.py` refaz as semanas dos dias processados e mantém as mais antigas como estavam; por isso esses dois arquivos não podem ser apagados. As primeiras semanas (de outubro de 2026 em diante) foram preenchidas à mão, rodando `onibus.py` para os dias úteis de cada uma.

`onibus_156.py` cruza as reclamações de ônibus da Central 156 (atraso, adianto, ônibus que não parou e pedidos de mais viagens) com a pontualidade medida, por bairro e regional, em `onibus_reclamacoes.json`. A base 156 não traz a linha, então o cruzamento para no bairro; as reclamações são do ano inteiro e a pontualidade, das últimas quatro semanas. Os limites de cada leitura ("pouco pontual e reclama", "pouco pontual e quase não reclama") estão no alto do script.

## Painel de acesso a serviços

A página `painel/acesso.html` mostra quantos moradores ficam longe da unidade de saúde, do CMEI, da escola municipal, do CRAS, da UPA e do ponto de ônibus mais próximos, por regional e por bairro.

```sh
python3 acesso.py dados PASTA/AAAA_MM_DD_pontosLinha.json.xz   # o arquivo de pontos da URBS é opcional
```

- Unidades: cadastros de equipamentos do IPPUC, em `dados/ippuc/equipamentos/` (baixados de `https://ippuc.org.br/geodownloads/geo.htm`, arquivos `*_SIRGAS.zip`). Eles não são atualizados sozinhos: para renovar, baixe de novo e troque os arquivos.
- Moradores: setores do Censo 2022 reduzidos a um ponto cada, em `dados/ibge_censo2022_setores_curitiba.csv`, gerado uma vez por `setores.py` a partir da malha de setores com atributos do IBGE (Paraná, 27 MB, não versionada).
- Distância em linha reta do centro do setor até a unidade mais próxima. Os limites de "longe" estão no alto de `acesso.py` e são escolha deste projeto.
- Distância não é necessidade: bairros de renda alta têm poucas unidades municipais e aparecem "longe". A página avisa isso; não há renda por setor nos dados usados.

## Página Meu bairro

`painel/bairro.html` junta, para um bairro, os números dos três painéis (156, ônibus e acesso), sempre ao lado do número da cidade, com link próprio para compartilhar (`bairro.html#bairro=Portão`). Dá para pôr um segundo bairro ao lado (`bairro.html#bairro=Portão&comparar=Batel`). Não tem script de dados: lê os mesmos arquivos de `dados/`.

A ficha do bairro também lista as linhas que saem dele (`onibus_linhas_area.json`), com link para a ficha de cada linha.

## Página Minha linha

`painel/linha.html` é a ficha de uma linha de ônibus (`linha.html#linha=040`): pontualidade ao lado da rede, espera no ponto nas linhas frequentes, pontos de atenção, semana a semana, hora do dia e os bairros de onde ela sai. Também não tem script de dados próprio. A busca da capa aceita nome de bairro e nome ou número de linha.

## Troca de tabela de horários

O histórico semanal guarda, para a rede e para cada linha, as partidas sem veículo na tabela (`sem_veiculo`). Somadas às programadas, elas dão o tamanho da tabela de horários por dia. O gráfico semanal marca "tabela" na semana em que esse tamanho muda 10% ou mais sobre a semana anterior e "parcial" na semana em que 20% ou mais das partidas estavam sem veículo e ficaram fora da conta. O ponto de atenção de tendência avisa quando uma dessas semanas entra na comparação. A marca só enxerga mudança no número de partidas: uma tabela com os mesmos horários em outros minutos passa sem marca.

## Medição parcial

Partida que aparece na tabela sem veículo não tem como ser procurada no GPS e fica fora da conta. Quando 10% ou mais das partidas da tabela de uma linha, de um bairro, de uma regional ou da rede estão assim nos dias analisados, o painel dos ônibus, a ficha da linha e a ficha do bairro mostram o aviso "Medição parcial" junto dos números principais: a pontualidade mostrada vale só para as outras partidas. Por bairro e regional, a conta usa o ponto de onde a partida sairia (`sem_veiculo` em `onibus_areas.json`).

## Refazer o histórico semanal

Quando o método do `onibus.py` muda, as semanas antigas do histórico precisam ser refeitas, ou ficam calculadas de um jeito e as novas de outro:

```
python3 historico.py PASTA_BRUTA                          # todas as semanas do histórico, só compara
python3 historico.py PASTA_BRUTA 2026-10-05 2026-11-23    # só essas semanas (datas de segundas-feiras)
python3 historico.py PASTA_BRUTA --gravar                 # troca as semanas em dados/ e refaz os pontos de atenção
```

Sem `--gravar`, o script só mostra quantas linhas do histórico ficariam iguais, mudadas, novas ou sumidas, e a maior diferença de pontualidade. Cada semana leva uns 2 minutos e baixa perto de 100 MB do espelho da URBS; o que ele baixa, apaga ao fim da semana. Semana sem arquivos no espelho fica como estava.

## Testes

`python3 -m unittest discover -s testes -v` roda os testes do cálculo de pontualidade, sem instalar nada. Eles montam um dia inventado, com cinco linhas e poucos registros de GPS, e conferem os números que o `onibus.py` grava: partida no horário, atrasada, adiantada e sem registro; partidas fora da conta; plataformas vizinhas; ônibus que contorna o quarteirão; espera, buraco e comboio nas linhas frequentes; bairro e regional; histórico semanal; e os nomes das linhas. `testes/test_historico.py` confere as contas do `historico.py`. `testes/test_onibus_insights.py` confere as regras do `onibus_insights.py`: monta arquivos pequenos, roda o script e verifica o limite de cada regra (o valor que entra e o vizinho que fica de fora), os textos, o aviso de troca de tabela, o caso de poucos dados e, por fim, que rodar de novo nos dados publicados devolve o mesmo arquivo. O GitHub roda os mesmos testes a cada push (`.github/workflows/testes.yml`).

## Estrutura

| Caminho | Conteúdo |
|---|---|
| `comum.py` | Funções usadas pelos outros scripts: leitura da base, população do Censo e regional de cada bairro |
| `agrega.py` | Totais da cidade, das regionais e dos bairros, assuntos e canais, um arquivo por período (`bairros_ano.json`, `assuntos_S1.json`, `canais_M03.json`...), e os meses dos dois anos (`meses.json`) |
| `gargalos.py` | Pedidos parados por serviço e por órgão, em cada local (`gargalos_*.json`) |
| `onibus.py` | Pontualidade dos ônibus por linha, hora, dia, bairro e regional (`onibus_*.json`) |
| `insights.py` | Pontos de atenção de cada local (`insights.json`) |
| `onibus_156.py` | Reclamações de ônibus no 156 contra a pontualidade medida, por bairro e regional |
| `acesso.py` | Moradores longe de cada serviço público, unidades e pontos de atenção (`acesso*.json`) |
| `setores.py` | Reduz a malha de setores do Censo a um ponto por setor de Curitiba (roda uma vez) |
| `atualiza.py` | Baixa os arquivos mais recentes e roda todos os scripts acima, com conferência no fim |
| `mapa.py` | Contornos simplificados dos bairros, prontos para desenho (`mapa.json`) |
| `dados/` | Arquivos gerados e as fontes do IBGE e do IPPUC |
| `painel/index.html` | Página do painel do 156 (vira `site/156.html`) |
| `painel/capa.html` | Capa do site, com busca de bairro (vira `site/index.html`) |
| `monta_site.py` | Monta o site estático em `site/` |
| `site/` | Site pronto para hospedar: só arquivos estáticos |

## Site

A pasta `site/` roda em qualquer hospedagem de arquivos estáticos (GitHub Pages, Cloudflare Pages, Netlify ou um servidor próprio). Não há servidor de aplicação nem etapa de build além do script abaixo.

```sh
python3 monta_site.py                      # gera as páginas de site/ e copia os dados
python3 -m http.server 8000 -d site        # confira em http://localhost:8000
```

Rode o `monta_site.py` de novo sempre que mudar `painel/index.html` ou os arquivos de `dados/`. Abrir `site/index.html` direto do disco não funciona, porque o navegador bloqueia a leitura dos dados; use um servidor local.

Os filtros ficam no endereço (`156.html#regional=Regional Matriz&bairro=Centro&periodo=M03`), então dá para compartilhar o link de uma regional, de um bairro ou de um período. As pastas `site/dados/` e `site/index.html` são geradas e ficam fora do git: o workflow do GitHub Pages roda o `monta_site.py` a cada push.

`painel/index.html` é a fonte da página. `site/dash.js` entrega os dados a ela, `site/base.css` define cores e tipos (tema claro por padrão, com botão para o escuro), `site/lib/inter-latin-wght-normal.woff2` é a fonte Inter (licença OFL), `site/logo.svg` e `site/favicon.svg` são o logo (desenho próprio, um punho erguido com a frase "Poder para o povo"), e `site/lib/d3.min.js` é a biblioteca d3 7.9.0 (licença ISC).

## Licença

O código está sob a licença MIT (arquivo `LICENSE`). Os dados em `dados/` vêm de bases públicas da Prefeitura de Curitiba, da URBS, do IPPUC e do IBGE e seguem os termos de cada fonte.

## Como ler os números

- **Pedido** é qualquer registro: solicitação, reclamação, denúncia, elogio, sugestão ou pedido de informação. "Coleta", o assunto mais comum, é sobretudo agendamento de retirada de resíduos, não reclamação.
- **Sem conclusão** é o pedido cuja situação não é "Concluído" nem "Respondido".
- **Parado há mais de 90 dias** é o pedido sem conclusão criado mais de 90 dias antes da data do arquivo.
- **Tempo mediano até a resposta** só conta pedidos já respondidos, então serviços com muito atraso parecem mais rápidos do que são.
- **Pedidos por mil habitantes** usa quem mora no bairro, não quem circula por ele. Bairros centrais ou com poucos moradores ficam com taxas altas.
- "Concluído" é a situação registrada pela prefeitura. A base não diz se o problema foi resolvido.
- **Regional** vem da divisa de bairros do IPPUC. Campo Comprido, dividido entre duas, conta na Regional Portão, onde está a maioria dos seus pedidos.
- **Pontos de atenção** e **gargalos** usam sempre o ano inteiro, qualquer que seja o período escolhido. São indícios para investigar, não conclusões.
- Os nomes dos bairros seguem a grafia do IBGE.
