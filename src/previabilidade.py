"""Pré-viabilidade de projetos de carbono para imóveis rurais: REDD+, ARR e IFM lado a lado.

Para cada imóvel:
1. Checagens que podem travar o projeto (CAR, documento da terra, floresta pública, déficit de Reserva Legal,
   desmatamento recente)
2. Áreas elegíveis de cada modalidade a partir do uso do solo de 2014 e 2024, da APP e da Reserva Legal
   - REDD+ : floresta estável há 10 anos
   - ARR   : pastagem estável há 10 anos, fora de APP, descontado o déficit de RL (obrigação legal, não é adicional)
   - IFM   : floresta com Plano de Manejo aprovado que deixa de ser explorada (no espírito da VM0010)
3. Créditos ano a ano em 30 anos, fluxo de caixa com 3 cenários de preço, VPL, TIR, payback e preço de equilíbrio
4. Parecer go/no-go por modalidade e por imóvel, num relatório HTML autocontido

Uso:
    python src/previabilidade.py
"""
import base64
import io
import logging
from html import escape
from pathlib import Path

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker
import numpy as np
import pandas as pd
import rasterio
from matplotlib.colors import ListedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from rasterio.features import rasterize

import cartografia as carto

RAIZ = Path(__file__).resolve().parents[1]
DATA, OUT = RAIZ / "data", RAIZ / "outputs"
FLORESTA, SECUNDARIA, PASTAGEM, AGRICULTURA, AGUA = 1, 2, 3, 4, 5
HA_PIXEL = 0.25
HORIZONTE = 30
MODALIDADES = ["REDD+", "ARR", "IFM"]
CENARIOS = ["baixo", "base", "alto"]
AUTOR = "Ailton Mereles De Castro Junior"

# Premissas (US$). São hipóteses de trabalho para comparar alternativas, não cotações de mercado.
GERAL = {"taxa_desconto": 0.10, "desenvolvimento": 150_000, "validacao": 60_000, "verificacao": 45_000,
         "taxa_emissao_por_credito": 0.20, "comercializacao": 0.05, "repartição_beneficios": 0.05,
         "desconto_incerteza": 0.10}
PREMISSAS = {
    "REDD+": {"precos": (4.0, 7.0, 12.0), "verificar_a_cada": 2, "monitoramento_ha_ano": 2.5,
              "estoque_pos_desmatamento": 35.0, "desmatamento_residual": 0.20, "vazamento": 0.15, "buffer": 0.15},
    "ARR": {"precos": (18.0, 30.0, 45.0), "verificar_a_cada": 5, "monitoramento_ha_ano": 2.0,
            "plantio_ha": 1_000.0, "manutencao_ha_ano": 250.0, "anos_manutencao": 3, "arrendamento_perdido_ha_ano": 25.0,
            "curva": (380.0, 0.08, 1.6),  # Chapman-Richards: tCO2e/ha máximo, taxa, forma
            "vazamento": 0.05, "buffer": 0.15},
    "IFM": {"precos": (6.0, 9.0, 13.0), "verificar_a_cada": 2, "monitoramento_ha_ano": 1.5, "ciclo_anos": 35,
            "emissao_por_m3": 3.5, "madeira_em_pe_m3": 8.0, "vazamento": 0.25, "buffer": 0.15},
}
CORES_MOD = {"REDD+": "#1F5E3F", "ARR": "#C98A1B", "IFM": "#1E5A70"}
VEREDITO_COR = {"Viável": "#1F5E3F", "Viável no cenário base": "#9A6F00", "Inviável nas premissas": "#B23A1E",
                "Inelegível": "#7A7A70"}
log = logging.getLogger("previab")


# ---------------------------------------------------------------- leitura e áreas
def ler():
    cob = {}
    for ano in (2014, 2024):
        with rasterio.open(DATA / f"cobertura_{ano}.tif") as src:
            cob[ano], transform = src.read(1), src.transform
    vet = {n: gpd.read_file(DATA / f"{n}.geojson") for n in ["imoveis", "hidrografia", "restricoes", "rodovias"]}
    return cob, transform, vet


def faixa_app(largura_m):
    """Largura da APP de curso d'água (Lei 12.651/2012, art. 4º, I) a partir da largura do rio."""
    for limite, faixa in [(10, 30), (50, 50), (200, 100), (600, 200)]:
        if largura_m < limite:
            return faixa
    return 500


def mascaras(cob, transform, vet):
    forma = cob[2024].shape
    r = lambda geoms: rasterize([(g, 1) for g in geoms], out_shape=forma, transform=transform, dtype="uint8") == 1  # noqa: E731
    rios = vet["hidrografia"]
    app = r(rios.buffer(rios["largura_m"] / 2 + rios["largura_m"].map(faixa_app)).geometry) & (cob[2024] != AGUA)
    return {"app": app, "publica": r(vet["restricoes"].geometry),
            "imovel": {im: r([g]) for im, g in zip(vet["imoveis"]["imovel"], vet["imoveis"].geometry)}}


def areas_imovel(im, cob, msk):
    m = msk["imovel"][im["imovel"]]
    ha = lambda x: float((m & x).sum() * HA_PIXEL)  # noqa: E731
    total = float(m.sum() * HA_PIXEL)
    flo_est = (cob[2014] == FLORESTA) & (cob[2024] == FLORESTA)
    pasto_est = (cob[2014] == PASTAGEM) & (cob[2024] == PASTAGEM)
    vegetacao = ha(cob[2024] == FLORESTA) + ha(cob[2024] == SECUNDARIA)
    deficit_rl = max(0.0, im["rl_exigida_pct"] / 100 * total - vegetacao)
    arr_bruto = ha(pasto_est & ~msk["app"] & ~msk["publica"])
    a = {
        "area_total_ha": total, "floresta_2024_ha": ha(cob[2024] == FLORESTA), "floresta_estavel_ha": ha(flo_est),
        "secundaria_ha": ha(cob[2024] == SECUNDARIA), "pastagem_estavel_ha": ha(pasto_est),
        "agricultura_ha": ha(cob[2024] == AGRICULTURA), "app_ha": ha(msk["app"]), "app_sem_vegetacao_ha": ha(msk["app"] & (cob[2024] >= PASTAGEM)),
        "floresta_publica_ha": ha(msk["publica"]), "desmatamento_2014_2024_ha": ha((cob[2014] == FLORESTA) & (cob[2024] != FLORESTA)),
        "rl_exigida_ha": im["rl_exigida_pct"] / 100 * total, "deficit_rl_ha": deficit_rl,
        "arr_bruto_ha": arr_bruto,
    }
    a["eleg_REDD+"] = ha(flo_est & ~msk["publica"])
    a["eleg_ARR"] = max(0.0, arr_bruto * im["pasto_disponivel_pct"] / 100 - deficit_rl)
    a["eleg_IFM"] = a["eleg_REDD+"] if im["pmfs_aprovado"] else 0.0
    return a


def checagens(im, a):
    c = []
    c.append(("Cadastro Ambiental Rural", "ok" if im["situacao_car"] == "Ativo" else "ressalva",
              f"CAR {im['situacao_car'].lower()}" + ("" if im["situacao_car"] == "Ativo" else ": regularizar antes da validação")))
    c.append(("Documento da terra", "ok" if im["documento_terra"].startswith("Título") else "ressalva",
              im["documento_terra"] + ("" if im["documento_terra"].startswith("Título") else
                                       ": comprovar posse e cadeia dominial para ter direito aos créditos")))
    pub = a["floresta_publica_ha"]
    c.append(("Floresta pública não destinada", "ok" if pub == 0 else ("impeditivo" if pub > 0.05 * a["area_total_ha"] else "ressalva"),
              "Sem sobreposição" if pub == 0 else f"{carto.numero(pub)} ha sobrepostos ({100 * pub / a['area_total_ha']:.0f}% do imóvel): "
              "a área não é do declarante até prova em contrário"))
    c.append(("Reserva Legal", "ok" if a["deficit_rl_ha"] == 0 else "ressalva",
              f"Exigida {im['rl_exigida_pct']}%: " + ("cumprida" if a["deficit_rl_ha"] == 0 else
                                                     f"déficit de {carto.numero(a['deficit_rl_ha'])} ha a recompor por lei (não gera crédito adicional)")))
    d = a["desmatamento_2014_2024_ha"]
    c.append(("Desmatamento recente no imóvel", "ok" if d < 0.02 * a["area_total_ha"] else "ressalva",
              f"{carto.numero(d)} ha entre 2014 e 2024" + ("" if d < 0.02 * a["area_total_ha"] else
                                                           ": checar autorização de supressão e embargos")))
    return pd.DataFrame(c, columns=["checagem", "status", "detalhe"])


# ----------------------------------------------------------------- créditos ano a ano
def creditos(mod, im, a):
    """Créditos líquidos gerados em cada ano 1..30 e custos operacionais específicos da modalidade."""
    p, g = PREMISSAS[mod], GERAL
    area = a[f"eleg_{mod}"]
    anos = np.arange(1, HORIZONTE + 1)
    cred, custo = np.zeros(HORIZONTE), np.zeros(HORIZONTE)
    if area <= 0:
        return cred, custo
    if mod == "REDD+":
        fe = im["estoque_tco2e_ha"] * (1 - g["desconto_incerteza"]) - p["estoque_pos_desmatamento"]
        floresta = area
        for i in range(HORIZONTE):
            desm = floresta * im["taxa_risco_pct_ano"] / 100
            floresta -= desm
            cred[i] = desm * fe * (1 - p["desmatamento_residual"]) * (1 - p["vazamento"]) * (1 - p["buffer"])
        custo += area * p["monitoramento_ha_ano"]
    elif mod == "ARR":
        cmax, k, forma = p["curva"]
        estoque = lambda idade: cmax * (1 - np.exp(-k * np.maximum(idade, 0))) ** forma  # noqa: E731
        plantado = np.zeros(HORIZONTE)
        for coorte in range(3):  # plantio em 3 etapas iguais (anos 1, 2 e 3)
            ha_c = area / 3
            idade = anos - (coorte + 1)
            cred += ha_c * (estoque(idade) - estoque(idade - 1))
            custo[coorte] += ha_c * p["plantio_ha"]
            custo[coorte + 1: coorte + 1 + p["anos_manutencao"]] += ha_c * p["manutencao_ha_ano"]
            plantado[coorte:] += ha_c
        cred *= (1 - p["vazamento"]) * (1 - p["buffer"]) * (1 - g["desconto_incerteza"])
        custo += plantado * (p["monitoramento_ha_ano"] + p["arrendamento_perdido_ha_ano"])
    elif mod == "IFM":
        talhao = area / p["ciclo_anos"]
        volume = talhao * im["volume_manejo_m3_ha"]
        cred[:] = volume * p["emissao_por_m3"] * (1 - p["vazamento"]) * (1 - p["buffer"]) * (1 - g["desconto_incerteza"])
        custo += area * p["monitoramento_ha_ano"] + volume * p["madeira_em_pe_m3"]  # renda da madeira que deixa de entrar
    return cred, custo


def fluxo(mod, cred, custo, preco):
    """Fluxo de caixa anual (anos 0..30). Os créditos só viram receita nos anos de verificação."""
    p, g = PREMISSAS[mod], GERAL
    cf = np.zeros(HORIZONTE + 1)
    cf[0] -= g["desenvolvimento"]
    cf[1] -= g["validacao"]
    cf[1:] -= custo
    acumulado = 0.0
    for t in range(1, HORIZONTE + 1):
        acumulado += cred[t - 1]
        if (t % p["verificar_a_cada"] == 0) or t == HORIZONTE:
            liquido = preco * (1 - g["comercializacao"] - g["repartição_beneficios"]) - g["taxa_emissao_por_credito"]
            cf[t] += acumulado * liquido - g["verificacao"]
            acumulado = 0.0
    return cf


def vpl(cf, taxa=GERAL["taxa_desconto"]):
    return float(np.sum(cf / (1 + taxa) ** np.arange(len(cf))))


def tir(cf):
    if vpl(cf, 0) <= 0 or cf[0] >= 0:
        return np.nan
    lo, hi = -0.9, 5.0
    for _ in range(100):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if vpl(cf, mid) > 0 else (lo, mid)
    return mid


def payback(cf):
    acum = np.cumsum(cf)
    neg = np.where(acum < 0)[0]
    return int(neg[-1] + 1) if len(neg) and neg[-1] + 1 < len(cf) else np.nan


def avaliar_modalidade(mod, im, a):
    cred, custo = creditos(mod, im, a)
    precos = PREMISSAS[mod]["precos"]
    fluxos = {c: fluxo(mod, cred, custo, pr) for c, pr in zip(CENARIOS, precos)}
    v0, v1 = vpl(fluxo(mod, cred, custo, 0.0)), vpl(fluxo(mod, cred, custo, 1.0))
    r = {"imovel": im["imovel"], "modalidade": mod, "area_elegivel_ha": round(a[f"eleg_{mod}"]),
         "creditos_30a": round(cred.sum()), "creditos_medios_ano": round(cred.mean())}
    for c in CENARIOS:
        r[f"vpl_{c}"] = round(vpl(fluxos[c]))
    # se entrar agrupada num projeto que já existe, a modalidade não paga de novo desenvolvimento e validação
    r["vpl_base_agrupado"] = round(r["vpl_base"] + GERAL["desenvolvimento"] + GERAL["validacao"] / (1 + GERAL["taxa_desconto"]))
    r["tir_base"] = tir(fluxos["base"])
    r["payback_base_anos"] = payback(fluxos["base"])
    r["preco_equilibrio"] = round(-v0 / (v1 - v0), 2) if a[f"eleg_{mod}"] > 0 and v1 > v0 else np.nan
    r["veredito"] = ("Inelegível" if a[f"eleg_{mod}"] <= 0 else "Viável" if r["vpl_baixo"] > 0 else
                     "Viável no cenário base" if r["vpl_base"] > 0 else "Inviável nas premissas")
    return r, cred, fluxos


def parecer_imovel(chk, mods):
    imped = chk[chk["status"] == "impeditivo"]
    viaveis = mods[mods["veredito"].str.startswith("Viável")]
    if len(imped):
        return "Não seguir agora", "Resolver antes: " + "; ".join(imped["checagem"].str.lower()) + ". Refazer a pré-viabilidade depois.", []
    if viaveis.empty:
        return "Não seguir", "Nenhuma modalidade fecha a conta nas premissas atuais.", []
    florestal = viaveis[viaveis["modalidade"].isin(["REDD+", "IFM"])].sort_values("vpl_base", ascending=False)
    escolha = list(florestal["modalidade"][:1]) + list(viaveis.loc[viaveis["modalidade"] == "ARR", "modalidade"])
    arr = mods[mods["modalidade"] == "ARR"].iloc[0]
    agrupar = (len(florestal) and "ARR" not in escolha and arr["area_elegivel_ha"] > 0 and arr["vpl_base_agrupado"] > 0)
    if agrupar:
        escolha.append("ARR agrupado")
    texto = "Seguir para o estudo de viabilidade com " + " + ".join(escolha)
    if agrupar:
        texto += (f" (sozinho o ARR não fecha, mas agrupado no mesmo projeto divide desenvolvimento e validação e passa a ter "
                  f"VPL de US$ {carto.numero(arr['vpl_base_agrupado'] / 1e3)} mil no preço base; margem estreita, rever custos de plantio)")
    if len(florestal) > 1:
        texto += f" (REDD+ e IFM disputam a mesma floresta: {florestal['modalidade'].iloc[0]} tem o maior VPL)"
    n_ress = (chk["status"] == "ressalva").sum()
    return "Seguir", texto + (f". {n_ress} ressalva(s) a tratar em paralelo." if n_ress else "."), escolha


# -------------------------------------------------------------------- figuras
CLASSES_MAPA = [("Floresta estável (REDD+/IFM)", "#3F7F4F"), ("Pastagem estável (candidata a ARR)", "#E9B84A"),
                ("APP de curso d'água", "#7FB3D5"), ("Outros usos / não elegível", "#E4DDCB"),
                ("Vegetação secundária", "#A9C98A"), ("Água", "#4F8FC0")]


def classificar_mapa(cob, msk, vet):
    """Classe de aptidão para o mapa (dentro dos imóveis) e cobertura esmaecida (fora)."""
    flo_est = (cob[2014] == FLORESTA) & (cob[2024] == FLORESTA)
    pasto_est = (cob[2014] == PASTAGEM) & (cob[2024] == PASTAGEM)
    c = np.full(cob[2024].shape, 3)
    c[flo_est] = 0
    c[pasto_est] = 1
    c[cob[2024] == SECUNDARIA] = 4
    c[msk["app"]] = 2
    c[cob[2024] == AGUA] = 5
    c[msk["publica"] & ~(cob[2024] == AGUA)] = 3
    dentro = np.logical_or.reduce(list(msk["imovel"].values()))
    return c, dentro


def mapa_geral(cob, msk, vet, transform, resumo, destino):
    fig = plt.figure(figsize=carto.A4)
    carto.moldura(fig)
    ax = fig.add_axes([0.045, 0.075, 0.64, 0.85])
    c, dentro = classificar_mapa(cob, msk, vet)
    h, w = c.shape
    ext = (transform.c, transform.c + w * transform.a, transform.f + h * transform.e, transform.f)
    escala, xmin, ymin, xmax, ymax = carto.extensao_em_escala(ax, fig, (ext[0], ext[2], ext[1], ext[3]), margem=0.0)
    cmap = ListedColormap([cor for _, cor in CLASSES_MAPA])
    ax.imshow(np.where(dentro, c, np.nan), extent=ext, cmap=cmap, vmin=0, vmax=5, interpolation="nearest", zorder=1)
    fora = np.where(cob[2024] == FLORESTA, 0, np.where(cob[2024] == AGUA, 2, 1)).astype(float)
    ax.imshow(np.where(dentro, np.nan, fora), extent=ext, cmap=ListedColormap(["#B9CBB5", "#EEEAE0", "#A9C6DC"]), vmin=0, vmax=2,
              interpolation="nearest", zorder=0)
    pub = vet["restricoes"]
    pub.plot(ax=ax, facecolor="none", edgecolor="#8E2B1E", hatch="\\\\\\\\", linewidth=0, zorder=3)
    pub.boundary.plot(ax=ax, color="#8E2B1E", linewidth=1.1, linestyle="--", zorder=3)
    p = pub.geometry.iloc[0].centroid
    ax.text(p.x + 2_200, p.y - 2_600, "Floresta pública\nnão destinada", fontsize=6.5, color="#8E2B1E", style="italic",
            ha="center", path_effects=carto.HALO, zorder=6)
    rod = vet["rodovias"]
    rod[rod["tipo"] == "vicinal"].plot(ax=ax, color="#555", linewidth=0.8, linestyle=(0, (4, 2)), zorder=4)
    fed = rod[rod["tipo"] == "federal"]
    fed.plot(ax=ax, color="#4A4A4A", linewidth=3, zorder=4)
    fed.plot(ax=ax, color="#F0B44C", linewidth=1.6, zorder=4)
    g = fed.geometry.iloc[0].interpolate(0.9, normalized=True)
    ax.text(g.x, g.y + 600, "BR-000", fontsize=6.5, fontweight="bold", path_effects=carto.HALO, zorder=6)
    im = vet["imoveis"].merge(resumo[["imovel", "decisao"]], on="imovel")
    im.boundary.plot(ax=ax, color="white", linewidth=3.2, zorder=5)
    im.boundary.plot(ax=ax, color=carto.TINTA, linewidth=1.5, zorder=5)
    for _, r in im.iterrows():
        x, y = r.geometry.centroid.x, r.geometry.bounds[3]
        ax.text(x, y + 350, f"{r['imovel']} · {r['nome']}", ha="center", va="bottom", fontsize=7.5, fontweight="bold",
                path_effects=carto.HALO, zorder=7)
    ax.set_xlim(xmin, xmax)
    ax.set_ylim(ymin, ymax)
    ax.set_aspect("equal")
    carto.grade_utm(ax, passo=5_000)
    carto.escala_grafica(ax, escala)
    pos = ax.get_position()
    carto.rosa_dos_ventos(fig, ax, pos.x1 - 0.045, pos.y1 - 0.07)

    x0, larg = 0.715, 0.27
    fig.text(x0, 0.952, "PRÉ-VIABILIDADE DE PROJETOS DE CARBONO", fontsize=6.5, color=carto.VERDE, fontweight="bold", va="top")
    fig.text(x0, 0.928, "Aptidão dos imóveis", fontsize=13.5, color=carto.TINTA, fontweight="bold", va="top")
    fig.text(x0, 0.888, "REDD+, ARR e IFM · uso do solo 2014–2024", fontsize=8.5, color="#4B5A50", va="top")
    fig.add_artist(Line2D([x0, x0 + larg], [0.866, 0.866], transform=fig.transFigure, color=carto.TINTA, linewidth=0.8))
    simbolos = [Patch(facecolor=cor, edgecolor="#888", linewidth=0.3, label=rot) for rot, cor in CLASSES_MAPA]
    simbolos += [Patch(facecolor="#B9CBB5", label="Fora dos imóveis: floresta"), Patch(facecolor="#EEEAE0", edgecolor="#bbb", linewidth=0.3,
                                                                                      label="Fora dos imóveis: outros usos"),
                 Patch(facecolor="none", edgecolor="#8E2B1E", hatch="\\\\\\\\", linestyle="--", label="Floresta pública não destinada"),
                 Patch(facecolor="none", edgecolor=carto.TINTA, linewidth=1.5, label="Limite do imóvel (CAR)"),
                 Line2D([], [], color="#F0B44C", linewidth=2, label="Rodovia federal"),
                 Line2D([], [], color="#555", linewidth=0.8, linestyle=(0, (4, 2)), label="Estrada vicinal")]
    leg = fig.add_axes([x0, 0.56, larg, 0.29])
    leg.set_axis_off()
    leg.legend(handles=simbolos, loc="upper left", frameon=False, fontsize=6.8, title="LEGENDA", alignment="left",
               title_fontproperties={"weight": "bold", "size": 7.5}, borderaxespad=0, labelspacing=0.5)
    fig.text(x0, 0.545, "DECISÃO POR IMÓVEL", fontsize=6.3, fontweight="bold", color=carto.TINTA, va="top")
    for i, r in resumo.iterrows():
        yi = 0.52 - i * 0.032
        cor = {"Seguir": carto.VERDE, "Não seguir agora": "#B23A1E", "Não seguir": "#B23A1E"}[r["decisao"]]
        fig.text(x0, yi, f"{r['imovel']} · {r['nome']}", fontsize=6.6, va="top")
        fig.text(x0 + larg, yi, r["decisao"].upper(), fontsize=6.4, va="top", ha="right", color=cor, fontweight="bold")
        fig.text(x0, yi - 0.014, r["modalidades_recomendadas"] or "—", fontsize=6, va="top", color="#4B5A50")
    carto.mapa_localizacao(fig, [x0, 0.225, 0.125, 0.205], gpd.read_file(DATA / "ufs_ibge.geojson"), "PA",
                           vet["imoveis"].to_crs(4674).union_all().centroid)
    fig.text(x0 + 0.14, 0.43, "\n".join(["Critérios de elegibilidade:", "• REDD+/IFM: floresta em", "  2014 e 2024",
                                         "• ARR: pastagem em 2014 e", "  2024, fora de APP, menos", "  o déficit de Reserva Legal",
                                         "• fora de floresta pública"]), fontsize=6, color="#4B5A50", va="top", linespacing=1.55)
    carto.carimbo(fig, x0, 0.19, larg, [
        ("Projeção", "SIRGAS 2000 / UTM zona 22S (EPSG:31982)"), ("Fontes", "Uso do solo estilo MapBiomas; CAR; IBGE"),
        ("Referência", "Verra VM0048, VM0047, VM0010"), ("Elaboração", AUTOR),
        ("Data", pd.Timestamp.today().strftime("%d/%m/%Y")), ("Observação", "Dados sintéticos para portfólio")])
    fig.savefig(destino, dpi=150, facecolor="white")
    plt.close(fig)


def png_b64(fig, dpi=130):
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode()


def mini_mapa(im_row, cob, msk, vet, transform):
    c, _ = classificar_mapa(cob, msk, vet)
    m = msk["imovel"][im_row["imovel"]]
    h, w = c.shape
    ext = (transform.c, transform.c + w * transform.a, transform.f + h * transform.e, transform.f)
    fig, ax = plt.subplots(figsize=(4.6, 4.6))
    ax.imshow(np.where(m, c, np.nan), extent=ext, cmap=ListedColormap([cor for _, cor in CLASSES_MAPA]), vmin=0, vmax=5,
              interpolation="nearest")
    gpd.GeoSeries([im_row.geometry]).boundary.plot(ax=ax, color=carto.TINTA, linewidth=1.4)
    pub = vet["restricoes"].clip(im_row.geometry)
    if len(pub):
        pub.plot(ax=ax, facecolor="none", edgecolor="#8E2B1E", hatch="\\\\\\\\", linewidth=0.8, linestyle="--")
    xmin, ymin, xmax, ymax = im_row.geometry.buffer(400).bounds
    lado = max(xmax - xmin, ymax - ymin)
    cx, cy = (xmin + xmax) / 2, (ymin + ymax) / 2
    ax.set_xlim(cx - lado / 2, cx + lado / 2)
    ax.set_ylim(cy - lado / 2, cy + lado / 2)
    barra = 2_000 if lado > 8_000 else 1_000
    x0, y0 = cx - lado / 2 + lado * 0.05, cy - lado / 2 + lado * 0.05
    ax.plot([x0, x0 + barra], [y0, y0], color="black", linewidth=3)
    ax.text(x0 + barra / 2, y0 + lado * 0.015, f"{barra // 1000} km", ha="center", fontsize=8, path_effects=carto.HALO)
    ax.annotate("N", xy=(cx + lado * 0.44, cy + lado * 0.46), xytext=(cx + lado * 0.44, cy + lado * 0.36), ha="center",
                fontsize=10, fontweight="bold", arrowprops={"arrowstyle": "-|>", "color": "black"})
    ax.set_axis_off()
    return png_b64(fig)


def grafico_caixa(im, fluxos_im, mods):
    fig, ax = plt.subplots(figsize=(6.4, 3.4))
    for mod in MODALIDADES:
        if mods.loc[mods["modalidade"] == mod, "area_elegivel_ha"].iloc[0] <= 0:
            continue
        acum = np.cumsum(fluxos_im[mod]["base"]) / 1e6
        ax.plot(range(HORIZONTE + 1), acum, color=CORES_MOD[mod], linewidth=2, label=mod)
        lo, hi = np.cumsum(fluxos_im[mod]["baixo"]) / 1e6, np.cumsum(fluxos_im[mod]["alto"]) / 1e6
        ax.fill_between(range(HORIZONTE + 1), lo, hi, color=CORES_MOD[mod], alpha=0.12, linewidth=0)
    ax.axhline(0, color="#555", linewidth=0.8)
    ax.set(xlabel="Ano", ylabel="Caixa acumulado (US$ milhões)", xlim=(0, HORIZONTE))
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: carto.numero(v, 1)))
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False, fontsize=8, loc="upper left")
    ax.text(0.99, 0.02, "linha: preço base · faixa: preço baixo a alto", transform=ax.transAxes, ha="right", fontsize=7, color="#666")
    return png_b64(fig)


def grafico_comparativo(mods, destino):
    fig, ax = plt.subplots(figsize=(12, 4.4))
    eleg = mods[mods["area_elegivel_ha"] > 0].reset_index(drop=True)
    x = np.arange(len(eleg))
    for j, (c, alpha) in enumerate(zip(CENARIOS, [0.45, 1.0, 0.7])):
        ax.bar(x + (j - 1) * 0.26, eleg[f"vpl_{c}"] / 1e6, width=0.25, color=[CORES_MOD[m] for m in eleg["modalidade"]], alpha=alpha,
               label=f"Preço {c}", edgecolor="white", linewidth=0.5)
    ax.axhline(0, color="#333", linewidth=0.8)
    ax.set_xticks(x, [f"{r.imovel} · {r.modalidade}" for r in eleg.itertuples()])
    ax.set(ylabel="VPL a 10% a.a. (US$ milhões)", title="Valor presente líquido por imóvel e modalidade (30 anos)")
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: carto.numero(v, 0)))
    ax.legend(handles=[Patch(color="#888", alpha=a, label=f"Preço {c}") for c, a in zip(CENARIOS, [0.45, 1.0, 0.7])], frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(destino, dpi=130)
    plt.close(fig)


# -------------------------------------------------------------------- relatório
CSS = """:root{--tinta:#15241C;--suave:#4B5A50;--verde:#1F5E3F;--papel:#F2EFE6;--linha:#DDD7C6;--alta:#B23A1E;--media:#9A6F00}
*{box-sizing:border-box} body{margin:0;background:var(--papel);color:var(--tinta);font:14px/1.55 "Segoe UI",system-ui,-apple-system,Roboto,Arial,sans-serif}
.folha{max-width:1120px;margin:28px auto;background:#fff;border:1px solid var(--linha);box-shadow:0 18px 40px -28px rgba(21,36,28,.45)}
header{background:var(--tinta);color:#E8EDE6;padding:26px 40px 22px;border-bottom:4px solid var(--verde)}
.selo{font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:#9CC9AE;font-weight:600}
h1{font-size:26px;line-height:1.2;margin:6px 0 4px;color:#fff;font-weight:650} header p{margin:0;color:#B9C6BC}
main{padding:8px 40px 28px} section{padding:22px 0 12px;border-bottom:1px solid var(--linha)} section:last-of-type{border-bottom:0}
h2{font-size:13px;letter-spacing:.1em;text-transform:uppercase;color:var(--verde);margin:0 0 12px} h2 em{font-style:normal;color:#A39C86;margin-right:8px}
h3{font-size:20px;margin:0 0 2px} .sub{color:var(--suave);margin:0 0 14px;font-size:13px}
.cards{display:grid;grid-template-columns:repeat(3,1fr);gap:12px} .card{border:1px solid var(--linha);border-top:4px solid;border-radius:6px;padding:12px 14px}
.card b{display:block} .card b.dec{font-size:18px} .card span{display:block;font-size:12px;color:var(--suave)} .card p{margin:6px 0 0;font-size:12.5px}
table{border-collapse:collapse;width:100%;font-size:12.5px} th{text-align:left;font-size:11px;text-transform:uppercase;letter-spacing:.06em;color:var(--suave);font-weight:600;border-bottom:1.5px solid var(--tinta);padding:6px 8px}
td{border-bottom:1px solid #ECE8DC;padding:6px 8px;vertical-align:top} .num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap} th.num{text-align:right}
.ficha{display:grid;grid-template-columns:340px 1fr;gap:24px;align-items:start} .ficha img{width:100%;border:1px solid var(--linha)}
.st{display:inline-block;min-width:86px;text-align:center;font-size:11px;font-weight:700;padding:2px 8px;border-radius:999px}
.ok{background:#E0ECE3;color:var(--verde)} .ressalva{background:#F5EBCB;color:var(--media)} .impeditivo{background:#F6DED6;color:var(--alta)}
.ver{font-weight:700} .decisao{border-left:4px solid;padding:10px 14px;background:#FAF8F2;margin:14px 0 4px;font-size:13.5px}
.leg{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:11.5px;color:var(--suave);margin-top:6px} .leg i{display:inline-block;width:11px;height:11px;margin-right:5px;vertical-align:-1px;border:1px solid rgba(0,0,0,.2)}
.grade2{display:grid;grid-template-columns:1fr 1fr;gap:24px;margin-top:16px} .nota{font-size:12.5px;color:var(--suave)} .nota b{color:var(--tinta)}
footer{display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;padding:14px 40px;font-size:11.5px;color:var(--suave);background:#FAF8F2;border-top:1px solid var(--linha)}
@media (max-width:860px){header,main,footer{padding-left:18px;padding-right:18px} .cards,.ficha,.grade2{grid-template-columns:1fr} .tab{overflow-x:auto}}
@media print{body{background:#fff} .folha{margin:0;border:0;box-shadow:none;max-width:none} .imovel{break-before:page} @page{size:A4;margin:12mm}
 header,.st,.card,.decisao{-webkit-print-color-adjust:exact;print-color-adjust:exact}}"""


def relatorio(imoveis, areas, checks, mods, resumo, figs, destino):
    e = lambda v: escape(str(v), quote=True)  # noqa: E731
    n = carto.numero
    usd = lambda v: f"US$ {n(v / 1e6, 2)} mi" if abs(v) >= 1e6 else f"US$ {n(v / 1e3)} mil"  # noqa: E731
    cor_dec = {"Seguir": "#1F5E3F", "Não seguir agora": "#B23A1E", "Não seguir": "#B23A1E"}
    cards = "".join(
        f"<div class='card' style='border-top-color:{cor_dec[r.decisao]}'><span>{e(r.imovel)} · {n(r.area_ha)} ha</span>"
        f"<b>{e(r.nome)}</b><b class='dec' style='color:{cor_dec[r.decisao]}'>{e(r.decisao)}</b>"
        f"<p>{e(r.modalidades_recomendadas or 'Nenhuma modalidade recomendada')}</p></div>" for r in resumo.itertuples())
    leg = "".join(f"<span><i style='background:{cor}'></i>{e(rot)}</span>" for rot, cor in CLASSES_MAPA[:5])
    blocos = []
    for _, im in imoveis.iterrows():
        a, chk = areas[im["imovel"]], checks[im["imovel"]]
        md = mods[mods["imovel"] == im["imovel"]]
        rs = resumo[resumo["imovel"] == im["imovel"]].iloc[0]
        tab_areas = "".join(f"<tr><td>{rot}</td><td class='num'>{n(a[k])} ha</td></tr>" for rot, k in [
            ("Área total", "area_total_ha"), ("Floresta em 2024", "floresta_2024_ha"), ("Floresta estável 2014–2024", "floresta_estavel_ha"),
            ("Pastagem estável 2014–2024", "pastagem_estavel_ha"), ("Vegetação secundária", "secundaria_ha"),
            ("APP de curso d'água", "app_ha"), ("Reserva Legal exigida", "rl_exigida_ha"), ("Déficit de Reserva Legal", "deficit_rl_ha"),
            ("Sobreposição com floresta pública", "floresta_publica_ha")])
        tab_chk = "".join(f"<tr><td><span class='st {r.status}'>{r.status.capitalize()}</span></td><td><b>{e(r.checagem)}</b><br>"
                          f"<span class='nota'>{e(r.detalhe)}</span></td></tr>" for r in chk.itertuples())
        linhas = []
        for r in md.itertuples():
            if r.area_elegivel_ha <= 0:
                motivo = ("sem Plano de Manejo aprovado" if r.modalidade == "IFM" else
                          "a pastagem disponível não cobre o déficit de Reserva Legal, que a lei já obriga a recompor"
                          if r.modalidade == "ARR" and a["deficit_rl_ha"] > 0 else "sem área elegível")
                linhas.append(f"<tr><td><b style='color:{CORES_MOD[r.modalidade]}'>{r.modalidade}</b></td><td class='num'>0</td>"
                              f"<td colspan='6' class='nota'>Inelegível: {motivo}</td></tr>")
                continue
            tir_txt = "—" if pd.isna(r.tir_base) else f"{100 * r.tir_base:.0f}%"
            pb = "" if pd.isna(r.payback_base_anos) else f" · {int(r.payback_base_anos)} anos"
            extra = (f" · agrupado a outro projeto (sem novo desenvolvimento e validação): VPL base {usd(r.vpl_base_agrupado)}"
                     if not r.veredito.startswith("Viável") and r.modalidade == "ARR" and r.vpl_base_agrupado > 0 else "")
            linhas.append(
                f"<tr><td><b style='color:{CORES_MOD[r.modalidade]}'>{r.modalidade}</b></td><td class='num'>{n(r.area_elegivel_ha)}</td>"
                f"<td class='num'>{n(r.creditos_medios_ano)}</td><td class='num'>{usd(r.vpl_baixo)}</td><td class='num'><b>{usd(r.vpl_base)}</b></td>"
                f"<td class='num'>{usd(r.vpl_alto)}</td><td class='num'>{tir_txt}{pb}</td><td class='num'>US$ {n(r.preco_equilibrio, 2)}</td></tr>"
                f"<tr><td></td><td colspan='7' class='ver' style='color:{VEREDITO_COR[r.veredito]};border-bottom:1px solid #ECE8DC'>{e(r.veredito)}<span class='nota' style='font-weight:400'>{extra}</span></td></tr>")
        blocos.append(f"""<section class="imovel"><h2><em>{e(im['imovel'])}</em>Ficha do imóvel</h2>
<h3>{e(im['nome'])}</h3><p class="sub">CAR {e(im['cod_car'])} · {n(a['area_total_ha'])} ha · {e(im['documento_terra'])} ·
Plano de Manejo: {'aprovado' if im['pmfs_aprovado'] else 'não'} · risco de desmatamento {n(im['taxa_risco_pct_ano'], 2)}% ao ano</p>
<div class="ficha"><div><img src="data:image/png;base64,{figs['mini'][im['imovel']]}" alt="Mapa de aptidão de {e(im['nome'])}">
<div class="leg">{leg}</div></div>
<div><table><thead><tr><th>Uso e restrições</th><th class="num">Área</th></tr></thead><tbody>{tab_areas}</tbody></table></div></div>
<div class="grade2"><div><table><thead><tr><th>Status</th><th>Checagem</th></tr></thead><tbody>{tab_chk}</tbody></table></div>
<div><img style="width:100%" src="data:image/png;base64,{figs['caixa'][im['imovel']]}" alt="Caixa acumulado por modalidade"></div></div>
<div class="tab" style="margin-top:16px"><table><thead><tr><th>Modalidade</th><th class="num">Área (ha)</th><th class="num">Créditos/ano</th>
<th class="num">VPL baixo</th><th class="num">VPL base</th><th class="num">VPL alto</th><th class="num">TIR · payback</th>
<th class="num">Preço de equilíbrio</th></tr></thead><tbody>{''.join(linhas)}</tbody></table></div>
<div class="decisao" style="border-left-color:{cor_dec[rs['decisao']]}"><b style="color:{cor_dec[rs['decisao']]}">{e(rs['decisao'])}.</b> {e(rs['justificativa'])}</div>
</section>""")
    premissas = "".join(
        f"<tr><td><b style='color:{CORES_MOD[m]}'>{m}</b></td><td class='num'>US$ {n(p['precos'][0], 0)} / {n(p['precos'][1], 0)} / {n(p['precos'][2], 0)}</td>"
        f"<td class='num'>{p['verificar_a_cada']} anos</td><td class='num'>{100 * p['vazamento']:.0f}%</td><td class='num'>{100 * p['buffer']:.0f}%</td></tr>"
        for m, p in PREMISSAS.items())
    html = f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Pré-viabilidade de projetos de carbono · 3 imóveis</title><style>{CSS}</style></head><body><div class="folha">
<header><div class="selo">Pré-viabilidade · REDD+ · ARR · IFM</div><h1>Pré-viabilidade de projetos de carbono</h1>
<p>Carteira de 3 imóveis rurais no Pará · horizonte de {HORIZONTE} anos · emitido em {pd.Timestamp.today():%d/%m/%Y}</p></header><main>
<section><h2><em>01</em>Decisão por imóvel</h2><div class="cards">{cards}</div>
<img style="width:100%;margin-top:18px;border:1px solid var(--linha)" src="data:image/png;base64,{figs['mapa']}" alt="Mapa de aptidão dos imóveis"></section>
<section><h2><em>02</em>Premissas</h2><div class="grade2"><div class="tab"><table><thead><tr><th>Modalidade</th><th class="num">Preço baixo / base / alto</th>
<th class="num">Verificação</th><th class="num">Vazamento</th><th class="num">Buffer</th></tr></thead><tbody>{premissas}</tbody></table></div>
<div class="nota"><p><b>Valores em US$, taxa de desconto de {100 * GERAL['taxa_desconto']:.0f}% ao ano.</b> Desenvolvimento US$ {n(GERAL['desenvolvimento'])},
validação US$ {n(GERAL['validacao'])}, cada verificação US$ {n(GERAL['verificacao'])}. Da receita saem {100 * GERAL['comercializacao']:.0f}% de comercialização,
{100 * GERAL['repartição_beneficios']:.0f}% de repartição de benefícios e US$ {n(GERAL['taxa_emissao_por_credito'], 2)} por crédito emitido.
Desconto de incerteza de {100 * GERAL['desconto_incerteza']:.0f}% nos créditos.</p>
<p><b>Custos que não aparecem na planilha do desenvolvedor e entram aqui:</b> o arrendamento que o pasto deixa de render no ARR e a madeira que deixa de ser vendida no IFM.
Os preços são cenários hipotéticos para comparar alternativas, não cotações.</p></div></div></section>
{''.join(blocos)}
<section><h2><em>{len(imoveis) + 3:02d}</em>Nota metodológica</h2><div class="nota">
<p><b>REDD+</b> (desmatamento não planejado evitado, Verra VM0048): créditos sobre a floresta estável desde 2014, com a taxa de risco do mapa jurisdicional
aplicada à floresta remanescente a cada ano, descontados o desmatamento residual ({100 * PREMISSAS['REDD+']['desmatamento_residual']:.0f}%), o vazamento e o buffer.</p>
<p><b>ARR</b> (Verra VM0047): restauração da pastagem que está aberta desde 2014, fora de APP e descontado o déficit de Reserva Legal, porque recompor o que a lei já exige
não é adicional. Crescimento pela curva de Chapman-Richards, com plantio em três etapas anuais.</p>
<p><b>IFM</b> (no espírito da VM0010, conversão de floresta explorada em protegida): só para floresta com Plano de Manejo aprovado. Os créditos vêm das emissões da exploração
que deixa de acontecer, um talhão por ano em ciclo de {PREMISSAS['IFM']['ciclo_anos']} anos. REDD+ e IFM disputam a mesma floresta e não se somam.</p>
<p><b>Limites.</b> Pré-viabilidade serve para decidir onde gastar com o estudo completo: inventário, linha de base oficial, consulta às comunidades e diligência fundiária.
Dados sintéticos para portfólio.</p></div></section></main>
<footer><span>Elaboração: {AUTOR} · Geoprocessamento e carbono</span><span>Dados sintéticos para portfólio</span></footer></div></body></html>"""
    destino.write_text(html, encoding="utf-8")


# ------------------------------------------------------------------------- main
def main() -> None:
    OUT.mkdir(exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    cob, transform, vet = ler()
    msk = mascaras(cob, transform, vet)
    imoveis = vet["imoveis"]
    areas, checks, linhas, fluxos, series, resumo = {}, {}, [], {}, [], []
    for _, im in imoveis.iterrows():
        a = areas[im["imovel"]] = areas_imovel(im, cob, msk)
        checks[im["imovel"]] = checagens(im, a)
        fluxos[im["imovel"]] = {}
        for mod in MODALIDADES:
            r, cred, fl = avaliar_modalidade(mod, im, a)
            linhas.append(r)
            fluxos[im["imovel"]][mod] = fl
            for c in CENARIOS:
                series += [{"imovel": im["imovel"], "modalidade": mod, "cenario": c, "ano": t,
                            "creditos": round(cred[t - 1]) if t else 0, "caixa_usd": round(v)} for t, v in enumerate(fl[c])]
    mods = pd.DataFrame(linhas)
    for _, im in imoveis.iterrows():
        md = mods[mods["imovel"] == im["imovel"]]
        dec, just, escolha = parecer_imovel(checks[im["imovel"]], md)
        rec = " + ".join(escolha)
        resumo.append({"imovel": im["imovel"], "nome": im["nome"], "area_ha": round(areas[im["imovel"]]["area_total_ha"]),
                       "decisao": dec, "modalidades_recomendadas": rec, "justificativa": just})
        log.info("%s %s: %s — %s", im["imovel"], im["nome"], dec, just)
    resumo = pd.DataFrame(resumo)

    mods.to_csv(OUT / "modalidades.csv", index=False)
    resumo.to_csv(OUT / "decisao_imoveis.csv", index=False)
    pd.DataFrame(series).to_csv(OUT / "fluxo_caixa.csv", index=False)
    pd.concat([c.assign(imovel=k) for k, c in checks.items()]).to_csv(OUT / "checagens.csv", index=False)
    pd.DataFrame(areas).T.round(1).rename_axis("imovel").to_csv(OUT / "areas_imoveis.csv")

    mapa_geral(cob, msk, vet, transform, resumo, OUT / "mapa_aptidao.png")
    grafico_comparativo(mods, OUT / "comparativo_vpl.png")
    figs = {"mapa": base64.b64encode((OUT / "mapa_aptidao.png").read_bytes()).decode(),
            "mini": {r["imovel"]: mini_mapa(r, cob, msk, vet, transform) for _, r in imoveis.iterrows()},
            "caixa": {im: grafico_caixa(im, fluxos[im], mods[mods["imovel"] == im]) for im in imoveis["imovel"]}}
    relatorio(imoveis, areas, checks, mods, resumo, figs, OUT / "relatorio_previabilidade.html")
    log.info("\n%s", mods[["imovel", "modalidade", "area_elegivel_ha", "creditos_medios_ano", "vpl_baixo", "vpl_base", "vpl_alto",
                           "preco_equilibrio", "veredito"]].to_string(index=False))


if __name__ == "__main__":
    main()
