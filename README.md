# 🧭 Pré-viabilidade de Projetos de Carbono: REDD+, ARR e IFM Lado a Lado

🇧🇷 Português · [🇺🇸 English](README.en.md)

Antes de gastar com inventário, linha de base e validação, quem desenvolve projetos de carbono precisa responder rápido, imóvel por imóvel: **dá projeto aqui? De que tipo? Fecha a conta?** Este projeto faz essa triagem para uma carteira de imóveis rurais. Ele checa o que pode travar o projeto, mede no mapa a área elegível de cada modalidade, estima os créditos ano a ano por 30 anos, monta o fluxo de caixa com três cenários de preço e entrega um **parecer go/no-go** num relatório pronto para o cliente ou o comitê de investimento.

![Mapa de aptidão](outputs/mapa_aptidao.png)

## 🖥️ Relatório de exemplo
**[Abrir o relatório →](https://ailtoncastro22.github.io/demos/previabilidade.html)**: decisão por imóvel, premissas e uma ficha por fazenda com mapa de aptidão, quadro de áreas, checagens, gráfico de caixa acumulado e a tabela das modalidades com o parecer.

## 🎯 Desafio
A mesma fazenda pode servir para modalidades diferentes, e cada uma tem regras e economia próprias:
- **REDD+** só gera créditos se a floresta estiver **ameaçada**: floresta grande e remota tem estoque alto e quase nenhum crédito;
- **ARR** (reflorestamento) exige área **aberta há mais de 10 anos** e não pode contar a APP nem o **déficit de Reserva Legal**, porque recompor o que a lei já obriga não é adicional;
- **IFM** (proteger floresta que seria explorada) só faz sentido onde existe **Plano de Manejo aprovado**, e precisa pagar a renda da madeira que deixa de ser vendida;
- REDD+ e IFM **disputam a mesma floresta**, enquanto ARR pode entrar **junto**, no mesmo projeto;
- e antes de tudo, **CAR, documento da terra e sobreposição com floresta pública** podem travar qualquer modalidade.

## ⚙️ Como funciona
```mermaid
flowchart LR
  A[Uso do solo<br/>2014 · 2024] --> C[Áreas elegíveis<br/>REDD+ · ARR · IFM]
  B[CAR, APP, RL,<br/>floresta pública] --> K[Checagens:<br/>ok · ressalva · impeditivo]
  B --> C
  C --> D[Créditos ano a ano<br/>30 anos]
  D --> E[Fluxo de caixa<br/>3 cenários de preço]
  E --> F[VPL · TIR · payback<br/>preço de equilíbrio]
  K --> G[Parecer go/no-go<br/>por imóvel]
  F --> G
```

1. **Checagens que podem travar o projeto:** situação do CAR, documento da terra, sobreposição com **floresta pública não destinada** (impeditivo acima de 5% do imóvel), déficit de Reserva Legal e desmatamento recente.
2. **Áreas elegíveis no raster:**

   | Modalidade | Área elegível |
   |---|---|
   | REDD+ | Floresta em 2014 e 2024, fora de floresta pública |
   | ARR | Pastagem em 2014 e 2024, fora de APP (largura pela regra do Código Florestal) e de floresta pública, × parte que o dono aceita restaurar, **menos o déficit de RL** |
   | IFM | A floresta elegível, só se houver Plano de Manejo aprovado |

3. **Créditos ano a ano:**
   - *REDD+:* taxa de risco do mapa jurisdicional (ver [projeto 15](https://github.com/ailtoncastro22/15-avaliacao-areas-redd)) aplicada à floresta que sobra a cada ano × fator de emissão, menos desmatamento residual, vazamento e buffer.
   - *ARR:* curva de crescimento **Chapman-Richards**, plantio em três etapas anuais.
   - *IFM:* emissões da exploração evitada, um talhão por ano no ciclo de 35 anos.
4. **Fluxo de caixa:** desenvolvimento, validação, verificações periódicas, monitoramento, plantio e manutenção, taxas por crédito, comercialização e repartição de benefícios. Inclui também os **custos de oportunidade** que costumam ficar de fora: o arrendamento que o pasto deixa de render e a madeira que não é vendida. A receita só entra nos **anos de verificação**.
5. **Indicadores:** VPL a 10% ao ano nos preços baixo, base e alto, TIR, payback e **preço de equilíbrio** (o preço do crédito que zera o VPL).
6. **Parecer:**
   - por modalidade: *viável* (fecha até no preço baixo), *viável no cenário base*, *inviável* ou *inelegível*;
   - por imóvel: *seguir* (com a combinação recomendada), *não seguir agora* (há impeditivo) ou *não seguir*;
   - se o ARR não fecha sozinho, o modelo testa se ele fecha **agrupado** ao projeto florestal, dividindo desenvolvimento e validação.

![VPL por imóvel e modalidade](outputs/comparativo_vpl.png)

## 🔍 Entregas
- **Relatório HTML autocontido** (`relatorio_previabilidade.html`), que pode ir por e-mail ou ser impresso em A4. Traz a decisão por imóvel, as premissas e uma ficha por imóvel com mapa de aptidão, quadro de áreas, checagens, gráfico de caixa acumulado e tabela das modalidades com o parecer.
- **Mapa de aptidão em prancha A4**, com grade UTM, escala, rosa dos ventos, localização e carimbo.
- **Tabelas:** `modalidades.csv` (indicadores), `fluxo_caixa.csv` (ano a ano, por cenário), `checagens.csv`, `areas_imoveis.csv` e `decisao_imoveis.csv`.

![Relatório](outputs/relatorio_previa.png)

Os três imóveis de exemplo foram montados para cobrir as situações mais comuns:

| Imóvel | Situação | Parecer |
|---|---|---|
| F1 · Santa Luzia | Fazenda na frente de desmatamento, com floresta e pasto | **Seguir com REDD+**. O ARR não fecha sozinho, mas fica no positivo agrupado ao REDD+ |
| F2 · Rio Branco | Floresta grande e remota, com Plano de Manejo | **Seguir com IFM**. Ameaça baixa demais para REDD+ |
| F3 · Boa Vista | Pasto, posse sem título e sobreposição com floresta pública | **Não seguir agora**. Além do impeditivo, o déficit de RL absorve todo o pasto disponível para ARR |

## 📐 Metodologias de referência
- **Verra (VCS):**
  - REDD+: [VM0048 — Reducing Emissions from Deforestation and Forest Degradation](https://verra.org/documents/methodology-for-reducing-emissions-from-deforestation-and-forest-degradation);
  - ARR: [VM0047 — Afforestation, Reforestation and Revegetation](https://verra.org/methodologies/vm0047);
  - IFM: VM0010 v1.4 — Improved Forest Management: Conversion from Logged to Protected Forest (na [lista de metodologias ativas da Verra](https://verra.org/program-methodology/vcs-program-standard/vcs-program-methodologies-active/)).
- **Código Florestal** ([Lei 12.651/2012](https://www.planalto.gov.br/ccivil_03/_ato2011-2014/2012/lei/l12651.htm)): faixas de APP de curso d'água (art. 4º) e percentuais de Reserva Legal na Amazônia Legal (art. 12), com a redução para 50% prevista onde há ZEE.
- **[Cercarbono](https://www.cercarbono.com/):** metodologias equivalentes para REDD+ e ARR.

> Este repositório é uma **simplificação didática** com dados sintéticos. Preços, custos e descontos são **premissas de trabalho** editáveis no topo de `src/previabilidade.py`, não cotações de mercado. Uma pré-viabilidade serve para decidir onde vale investir no estudo completo (inventário, linha de base oficial, consulta às comunidades e diligência fundiária). Não substitui esse estudo nem a validação por terceiros.

## 🗂️ Dados
| Arquivo | Conteúdo |
|---|---|
| `data/cobertura_2014.tif`, `data/cobertura_2024.tif` | Floresta, vegetação secundária, pastagem, agricultura e água, 50 m |
| `data/imoveis.geojson` | Limites (estilo CAR) e o que se levanta com o proprietário: situação do CAR, documento da terra, Reserva Legal exigida, Plano de Manejo, estoque de carbono, risco de desmatamento, pasto disponível |
| `data/hidrografia.geojson` | Rios com largura, que define a faixa de APP |
| `data/restricoes.geojson` | Floresta pública não destinada (estilo Cadastro Nacional de Florestas Públicas) |
| `data/rodovias.geojson`, `data/ufs_ibge.geojson` | Rodovias e limites estaduais do IBGE |

> ⚠️ **Dados sintéticos** gerados por `src/gerar_dados.py`. Para dados reais: [SICAR](https://www.car.gov.br/), [MapBiomas](https://brasil.mapbiomas.org/), [Cadastro Nacional de Florestas Públicas (SFB)](https://www.gov.br/florestal/), hidrografia da [ANA](https://metadados.snirh.gov.br/) e o mapa de risco do projeto 15.

## ▶️ Como rodar
```bash
pip install -r requirements.txt
python src/gerar_dados.py
python src/previabilidade.py
```

## 🛠️ Tecnologias
Python · rasterio · GeoPandas · NumPy · pandas · Matplotlib · matemática financeira (VPL, TIR, preço de equilíbrio) · cartografia (layout A4) · HTML/CSS
