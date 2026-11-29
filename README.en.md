# 🧭 Carbon Project Pre-feasibility: REDD+, ARR and IFM Side by Side

[🇧🇷 Português](README.md) · 🇺🇸 English

Before spending on inventory, baseline and validation, carbon project developers need a quick answer, property by property: **is there a project here? Of what kind? Do the numbers work?** This project runs that screening for a portfolio of rural properties. It checks what could block the project, measures each modality's eligible area on the map, estimates credits year by year for 30 years, builds the cash flow under three price scenarios and delivers a **go/no-go verdict** in a report ready for the client or the investment committee.

![Suitability map](outputs/mapa_aptidao.png)

## 🖥️ Sample report
**[Open the report →](https://ailtoncastro22.github.io/demos/previabilidade.html?lang=en)** (in English, with a PT/EN switch; the embedded map sheet and charts are in Portuguese): decision per property, assumptions and one record per farm with a suitability map, area table, checks, cumulative cash chart and the modality table with the verdict.

## 🎯 Challenge
The same farm may suit different modalities, and each one has its own rules and economics:
- **REDD+** only generates credits if the forest is **under threat**: a large, remote forest has a high carbon stock and almost no credits;
- **ARR** (reforestation) requires land that has been **open for more than 10 years** and cannot count riparian protection zones (APP) or the **Legal Reserve deficit**, because restoring what the law already requires is not additional;
- **IFM** (protecting forest that would be logged) only makes sense where there is an **approved Forest Management Plan**, and it must pay for the timber income that is given up;
- REDD+ and IFM **compete for the same forest**, while ARR can be **combined** with either in the same project;
- and above all, **the CAR registry, land title and overlap with public forest** can block any modality.

## ⚙️ How it works
```mermaid
flowchart LR
  A[Land use<br/>2014 · 2024] --> C[Eligible areas<br/>REDD+ · ARR · IFM]
  B[CAR, APP, Legal Reserve,<br/>public forest] --> K[Checks:<br/>ok · caveat · blocking]
  B --> C
  C --> D[Credits year by year<br/>30 years]
  D --> E[Cash flow<br/>3 price scenarios]
  E --> F[NPV · IRR · payback<br/>break-even price]
  K --> G[Go/no-go verdict<br/>per property]
  F --> G
```

1. **Checks that can block the project:** CAR status, land title, overlap with **undesignated public forest** (blocking above 5% of the property), Legal Reserve deficit and recent deforestation.
2. **Eligible areas on the raster:**

   | Modality | Eligible area |
   |---|---|
   | REDD+ | Forest in 2014 and 2024, outside public forest |
   | ARR | Pasture in 2014 and 2024, outside APP (width by the Forest Code rule) and public forest, × the share the owner agrees to restore, **minus the Legal Reserve deficit** |
   | IFM | The eligible forest, only if there is an approved Forest Management Plan |

3. **Credits year by year:**
   - *REDD+:* the risk rate from the jurisdictional map (see [project 15](https://github.com/ailtoncastro22/15-avaliacao-areas-redd)) applied to the remaining forest each year × emission factor, minus residual deforestation, leakage and buffer.
   - *ARR:* **Chapman-Richards** growth curve, with planting in three annual stages.
   - *IFM:* emissions from avoided logging, one harvest block per year in a 35-year cycle.
4. **Cash flow:** development, validation, periodic verifications, monitoring, planting and maintenance, per-credit fees, brokerage and benefit sharing. It also includes the **opportunity costs** that are usually left out: the lease income the pasture gives up and the timber that is not sold. Revenue only comes in **verification years**.
5. **Indicators:** NPV at 10% per year at low, base and high prices, IRR, payback and **break-even price** (the credit price that makes the NPV zero).
6. **Verdict:**
   - per modality: *viable* (works even at the low price), *viable in the base case*, *not viable* or *ineligible*;
   - per property: *go* (with the recommended combination), *not now* (there is a blocker) or *no-go*;
   - if ARR does not work on its own, the model tests whether it works **bundled** with the forest project, sharing development and validation.

![NPV per property and modality](outputs/comparativo_vpl.png)

## 🔍 Deliverables
- **Self-contained HTML report** (`relatorio_previabilidade.html`) that can be emailed or printed on A4. It includes the decision per property, the assumptions and a record per property with a suitability map, area table, checks, cumulative cash chart and the modality table with the verdict.
- **A4 suitability map sheet**, with UTM grid, scale, compass rose, location map and title block.
- **Tables:** `modalidades.csv` (indicators), `fluxo_caixa.csv` (year by year, per scenario), `checagens.csv`, `areas_imoveis.csv` and `decisao_imoveis.csv`.

![Report](outputs/relatorio_previa.png)

The three sample properties were built to cover the most common situations:

| Property | Situation | Verdict |
|---|---|---|
| F1 · Santa Luzia | Farm on the deforestation frontier, with forest and pasture | **Go with REDD+**. ARR does not work alone, but turns positive bundled with REDD+ |
| F2 · Rio Branco | Large, remote forest with a Forest Management Plan | **Go with IFM**. Threat too low for REDD+ |
| F3 · Boa Vista | Pasture, possession without title and overlap with public forest | **Not now**. Besides the blocker, the Legal Reserve deficit absorbs all the pasture available for ARR |

## 📐 Reference methodologies
- **Verra (VCS):**
  - REDD+: [VM0048 — Reducing Emissions from Deforestation and Forest Degradation](https://verra.org/documents/methodology-for-reducing-emissions-from-deforestation-and-forest-degradation);
  - ARR: [VM0047 — Afforestation, Reforestation and Revegetation](https://verra.org/methodologies/vm0047);
  - IFM: VM0010 v1.4 — Improved Forest Management: Conversion from Logged to Protected Forest (on [Verra's list of active methodologies](https://verra.org/program-methodology/vcs-program-standard/vcs-program-methodologies-active/)).
- **Brazilian Forest Code** ([Law 12,651/2012](https://www.planalto.gov.br/ccivil_03/_ato2011-2014/2012/lei/l12651.htm)): river APP widths (art. 4) and Legal Reserve percentages in the Legal Amazon (art. 12), with the reduction to 50% allowed where there is ecological-economic zoning.
- **[Cercarbono](https://www.cercarbono.com/):** equivalent methodologies for REDD+ and ARR.

> This repository is a **teaching simplification** with synthetic data. Prices, costs and deductions are **working assumptions** editable at the top of `src/previabilidade.py`, not market quotes. A pre-feasibility study is for deciding where to invest in the full study (inventory, official baseline, community consultation and land due diligence). It does not replace that study or third-party validation.

## 🗂️ Data
| File | Content |
|---|---|
| `data/cobertura_2014.tif`, `data/cobertura_2024.tif` | Forest, secondary vegetation, pasture, cropland and water, 50 m |
| `data/imoveis.geojson` | Boundaries (CAR-style) and what is gathered from the owner: CAR status, land title, required Legal Reserve, Forest Management Plan, carbon stock, deforestation risk, pasture available |
| `data/hidrografia.geojson` | Rivers with width, which sets the APP strip |
| `data/restricoes.geojson` | Undesignated public forest (in the style of the National Public Forest Registry) |
| `data/rodovias.geojson`, `data/ufs_ibge.geojson` | Roads and IBGE state boundaries |

> ⚠️ **Synthetic data** generated by `src/gerar_dados.py`. For real data: [SICAR](https://www.car.gov.br/), [MapBiomas](https://brasil.mapbiomas.org/), the [National Public Forest Registry (SFB)](https://www.gov.br/florestal/), hydrography from [ANA](https://metadados.snirh.gov.br/) and the risk map from project 15.

## ▶️ How to run
```bash
pip install -r requirements.txt
python src/gerar_dados.py
python src/previabilidade.py
```

## 🛠️ Technologies
Python · rasterio · GeoPandas · NumPy · pandas · Matplotlib · financial math (NPV, IRR, break-even price) · cartography (A4 layout) · HTML/CSS

> The code and the static charts and maps are in Portuguese, the language of the original audience; the interactive demo can be switched to English, and this page summarizes the project in English.
