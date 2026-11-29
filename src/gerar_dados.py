"""Gera dados sintéticos de 3 imóveis rurais no Pará para a pré-viabilidade de projetos de carbono:

- data/cobertura_2014.tif, data/cobertura_2024.tif   uso e cobertura, 50 m (0,25 ha por pixel)
      1 floresta · 2 vegetação secundária · 3 pastagem · 4 agricultura · 5 água
- data/imoveis.geojson        limites (estilo CAR) e informações levantadas com o proprietário
- data/hidrografia.geojson    rios com largura (define a faixa de APP)
- data/restricoes.geojson     floresta pública não destinada (estilo Cadastro Nacional de Florestas Públicas)
- data/rodovias.geojson
"""
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.features import rasterize
from rasterio.transform import from_origin
from scipy.ndimage import distance_transform_edt, gaussian_filter
from shapely.geometry import LineString, Polygon

RNG = np.random.default_rng(16)
BASE = Path(__file__).resolve().parents[1] / "data"
UTM = "EPSG:31982"
PIXEL, N = 50, 600  # 30 x 30 km
X0, Y0 = 700_000, 9_560_000
FLORESTA, SECUNDARIA, PASTAGEM, AGRICULTURA, AGUA = 1, 2, 3, 4, 5
TRANSFORM = from_origin(X0, Y0, PIXEL, PIXEL)


def campo(sigma):
    z = gaussian_filter(RNG.normal(size=(N, N)), sigma)
    return (z - z.mean()) / z.std()


def linha(p0, p1, amplitude, n=25):
    t = np.linspace(0, 1, n)
    x, y = p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t
    desvio = np.cumsum(RNG.normal(0, amplitude, n))
    desvio -= np.linspace(desvio[0], desvio[-1], n)
    nx, ny = -(p1[1] - p0[1]), p1[0] - p0[0]
    norma = np.hypot(nx, ny)
    return LineString(zip(x + desvio * nx / norma, y + desvio * ny / norma))


def lote(x0, y0, x1, y1, ruido=250):
    """Retângulo com lados levemente irregulares, como um limite de CAR."""
    pts = []
    for (ax, ay), (bx, by) in zip([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], [(x1, y0), (x1, y1), (x0, y1), (x0, y0)]):
        for t in np.linspace(0, 1, 6, endpoint=False):
            pts.append((ax + (bx - ax) * t + RNG.normal(0, ruido) * (t > 0), ay + (by - ay) * t + RNG.normal(0, ruido) * (t > 0)))
    return Polygon(pts)


def raster(geoms, all_touched=True):
    return rasterize([(g, 1) for g in geoms], out_shape=(N, N), transform=TRANSFORM, all_touched=all_touched, dtype="uint8") == 1


def salvar(nome, arr):
    perfil = {"driver": "GTiff", "height": N, "width": N, "count": 1, "dtype": "uint8", "crs": UTM,
              "transform": TRANSFORM, "compress": "lzw", "nodata": 0}
    with rasterio.open(BASE / nome, "w", **perfil) as dst:
        dst.write(arr.astype("uint8"), 1)
        dst.update_tags(1, legenda="1 floresta, 2 vegetação secundária, 3 pastagem, 4 agricultura, 5 água")


def main() -> None:
    BASE.mkdir(exist_ok=True)
    X, Y = lambda km: X0 + km * 1000, lambda km: Y0 - km * 1000  # noqa: E731
    imoveis = gpd.GeoDataFrame({
        "imovel": ["F1", "F2", "F3"],
        "nome": ["Fazenda Santa Luzia", "Fazenda Rio Branco", "Fazenda Boa Vista"],
        "cod_car": [f"PA-1505000-{RNG.integers(0, 16**8):08X}{RNG.integers(0, 16**8):08X}" for _ in range(3)],
        "situacao_car": ["Ativo", "Ativo", "Pendente"],
        "documento_terra": ["Título definitivo", "Título definitivo", "Posse (sem título)"],
        "rl_exigida_pct": [50, 80, 50],                # 50% onde o ZEE permite a redução para área consolidada
        "pmfs_aprovado": [False, True, False],          # Plano de Manejo Florestal Sustentável
        "volume_manejo_m3_ha": [0.0, 21.0, 0.0],        # volume autorizado por ciclo
        "estoque_tco2e_ha": [690.0, 735.0, 640.0],      # inventário, acima + abaixo do solo
        "taxa_risco_pct_ano": [2.6, 0.15, 1.4],         # do mapa de risco jurisdicional (ver projeto 15)
        "pasto_disponivel_pct": [70, 100, 60],           # parte do pasto que o dono aceita restaurar
    }, geometry=[lote(X(18), Y(11.5), X(28), Y(20.5)), lote(X(1), Y(1), X(17), Y(16.5)), lote(X(5.5), Y(20.5), X(12), Y(27))],
        crs=UTM)

    rodovias = gpd.GeoDataFrame({"nome": ["BR-000", "Vicinal Santa Luzia"], "tipo": ["federal", "vicinal"]}, geometry=[
        linha((X0, Y(22.5)), (X(30), Y(21)), 250), linha((X(24), Y(21.6)), (X(23), Y(9)), 150, 10)], crs=UTM)
    rios = gpd.GeoDataFrame({"nome": ["Rio Anapuzinho", "Igarapé Grota Funda", "Igarapé do Lago", "Igarapé Boa Vista"],
                             "largura_m": [45, 8, 6, 5]}, geometry=[
        linha((X(16), Y0), (X(18), Y(30)), 500, 40), linha((X(3), Y(3)), (X(16.5), Y(9)), 400),
        linha((X(28), Y(13)), (X(17.5), Y(17)), 300), linha((X(6), Y(26)), (X(17.3), Y(25)), 250)], crs=UTM)
    publica = gpd.GeoDataFrame({"nome": ["Gleba Federal Anapu II"], "tipo": ["Floresta pública não destinada"]},
                               geometry=[lote(X(9.8), Y(18), X(16), Y(24.5), 150)], crs=UTM)

    # 2014: o pasto se abre a partir da rodovia; cada imóvel tem uma fração de floresta própria
    d_rod = distance_transform_edt(~raster(rodovias.geometry)) * PIXEL
    pressao = 2.2 * np.exp(-d_rod / 3_500) + 0.7 * campo(14) + 0.25 * campo(3)
    cob14 = np.full((N, N), FLORESTA)
    alvos = {"F1": 0.66, "F2": 0.965, "F3": 0.24}
    dentro = np.zeros((N, N), bool)
    for _, im in imoveis.iterrows():
        m = raster([im.geometry])
        dentro |= m
        corte = np.quantile(pressao[m], alvos[im["imovel"]])
        cob14[m & (pressao > corte)] = PASTAGEM
    cob14[~dentro & (pressao > np.quantile(pressao[~dentro], 0.78))] = PASTAGEM
    f3 = raster([imoveis.geometry[2]])
    cob14[f3 & (cob14 == PASTAGEM) & (campo(8) > 0.5)] = AGRICULTURA

    # 2024: a frente avança pela borda (mais forte em F1) e parte do pasto de F3 começa a regenerar
    cob24 = cob14.copy()
    borda = distance_transform_edt(cob14 == FLORESTA) * PIXEL
    perda = {"F1": 0.09, "F2": 0.008, "F3": 0.05}
    ruido = campo(2) - borda / 600
    for _, im in imoveis.iterrows():
        m = raster([im.geometry]) & (cob14 == FLORESTA)
        n = int(raster([im.geometry]).sum() * perda[im["imovel"]])
        if n:
            cob24[m & (ruido >= np.sort(ruido[m])[-n])] = PASTAGEM
    cob24[~dentro & (cob14 == FLORESTA) & (ruido > np.quantile(ruido[~dentro & (cob14 == FLORESTA)], 0.9))] = PASTAGEM
    cob24[(cob14 == PASTAGEM) & (campo(4) > 1.7)] = SECUNDARIA
    for cob in (cob14, cob24):
        cob[raster(rios.buffer(rios["largura_m"] / 2).geometry, all_touched=False)] = AGUA

    salvar("cobertura_2014.tif", cob14)
    salvar("cobertura_2024.tif", cob24)
    imoveis.to_file(BASE / "imoveis.geojson")
    rios.to_file(BASE / "hidrografia.geojson")
    rodovias.to_file(BASE / "rodovias.geojson")
    publica.to_file(BASE / "restricoes.geojson")
    for _, im in imoveis.iterrows():
        m = raster([im.geometry])
        print(im["nome"], f"{m.sum() * 0.25:,.0f} ha; floresta 2014 {np.mean(cob14[m] == 1):.0%}, 2024 {np.mean(cob24[m] == 1):.0%}")


if __name__ == "__main__":
    main()
