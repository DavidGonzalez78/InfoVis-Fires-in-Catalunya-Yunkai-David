import streamlit as st
import pandas as pd
import geopandas as gpd
import altair as alt
import math
from sklearn.cluster import DBSCAN
import streamlit.components.v1 as components

# Execute with: streamlit run dashboard.py


# Q0 - Import the data
@st.cache_data
def read_data(ruta=""):
    print("\nReading data files... ")
    ruta_geojson = ruta + "geoJSONs"
    geo_catalunya = gpd.read_file(ruta_geojson + "/catalunya-0.008-tolerance.geojson")
    geo_provincies = gpd.read_file(ruta_geojson + "/provincies-0.008-tolerance.geojson")
    geo_comarques = gpd.read_file(ruta_geojson + "/comarques-0.008-tolerance.geojson")
    df_gob = pd.read_excel(ruta + "gobierno_clean.xlsx")

    print("The data was read succesfully! ")
    return geo_catalunya, geo_provincies, geo_comarques, df_gob


# Q1 - Distribution of the fires
@st.cache_resource
def generate_q1_chart(_df_gob, _geo_comarques):
    print("\nGenerating chart for Q1")

    df = _df_gob.copy()
    geo = _geo_comarques.copy()

    ### GENERATING MERGED DATASET
    # Forest surface burned (wooded + non-wooded). min_count=1 keeps NaN only if both values are missing
    df["Superficie"] = df[["SuperficieArbolada", "SuperficieNoArbolada"]].sum(axis=1, min_count=1)

    grouped_by_comarca = (
        df.groupby("Comarca")
        .agg(
            n_fires=("Comarca", "size"),
            Superficie=("Superficie", "sum"),
        )
        .reset_index()
    )

    merged = geo.merge(
        grouped_by_comarca,
        left_on="NOMCOMAR_NORMALIZED",
        right_on="Comarca",
        how="left",
    ).drop(columns=["Comarca"])

    merged["n_fires"] = merged["n_fires"].fillna(0).astype(int)
    merged = merged.sort_values(by="n_fires", ascending=False)
    merged["n_fires_per_km2"] = merged["n_fires"] / merged["area_km2"]

    ### FIRST CHOROPLETH LAYER
    chart_fire_density = (
        alt.Chart(merged)
        .mark_geoshape(stroke="white", strokeWidth=0.5)
        .encode(
            color=alt.Color(
                "n_fires_per_km2:Q",
                title=["Fires per km² on the region"],
                scale=alt.Scale(scheme="reds"),
                legend=alt.Legend(orient="left"),
            ),
            tooltip=["nom_comar:N", "n_fires:Q"],
        )
        .project(type="mercator")
        .properties(width=500, height=600, title="Density of fires per comarca")
    )

    ### GENERATE SEGMENT
    # Compute longitude of 100km
    minx, miny, maxx, maxy = merged.total_bounds
    lat0 = (miny + maxy) / 2
    deg_100km = 50 / (111.32 * math.cos(math.radians(lat0)))

    # Coordinates of the segment
    x0 = minx + 0.3 * (maxx - minx)
    y0 = miny + 0.1 * (maxy - miny)
    segment_coords = pd.DataFrame({"lon": [x0, x0 + deg_100km], "lat": [y0, y0]})

    segment_line = (
        alt.Chart(segment_coords)
        .mark_line(color="black", strokeWidth=3)
        .encode(longitude="lon:Q", latitude="lat:Q")
    )

    segment_label = (
        alt.Chart(pd.DataFrame({
            "lon": [x0 + deg_100km / 2],
            "lat": [y0],
            "text": ["100 km"],
        }))
        .mark_text(dy=-10, fontSize=12)
        .encode(longitude="lon:Q", latitude="lat:Q", text="text:N")
    )

    segment = segment_line + segment_label

    ### CLUSTERING
    df_gob_dotplot = df[df["has_valid_coords"] == True].copy()
    EPS = 500

    cluster = DBSCAN(eps=EPS, min_samples=1)
    cluster.fit(df_gob_dotplot[["CoordenadaX", "CoordenadaY"]])

    df_gob_dotplot["cluster"] = cluster.labels_
    df_gob_clustered = df_gob_dotplot.groupby("cluster").agg(
        n_fires=("cluster", "size"),
        Superficie=("Superficie", "sum"),
        lon=("lon", "mean"),
        lat=("lat", "mean"),
        CoordenadaX=("CoordenadaX", "mean"),
        CoordenadaY=("CoordenadaY", "mean"),
    ).reset_index()

    # Filter clusters with few fires
    df_gob_clustered = df_gob_clustered[df_gob_clustered["n_fires"] > 3]

    ### DOTPLOT CHART
    dotplot_layer = (
        alt.Chart(df_gob_clustered)
        .mark_circle(color="#500000", opacity=0.25)
        .encode(
            longitude="lon:Q",
            latitude="lat:Q",
            size=alt.Size(
                "n_fires:Q",
                scale=alt.Scale(type="sqrt", range=[1, 200], domain=[3, df_gob_clustered["n_fires"].max()]),
                legend=alt.Legend(values=[5, 10, 20, 50, 100], title=["Quantity of fires", "grouped on the cluster"], orient="left"),
            ),
        )
    )

    ### MERGED CHART
    DISTRIBUTION_OF_FIRES_CHART = (
        alt.layer(chart_fire_density, dotplot_layer, segment)
        .project(type="mercator")
        .properties(
            width=500,
            height=500,
            title=alt.TitleParams(
                text="Distribution of fires in Catalonia",
                subtitle="Colour: fires per km² in each comarca (1998–2024). Dots: groups of fires with known coordinates (1998–2022)",
                fontSize=22,
                fontWeight="bold",
                anchor="middle",
                subtitleFontSize=13,
                subtitleColor="gray",
                offset=20,
            ),
        )
    )

    print("Chart for Q1 generated succesfully! ")
    return DISTRIBUTION_OF_FIRES_CHART


# Q2 - Evolution of causes of fires
@st.cache_resource
def generate_q2_chart(_df_gob):
    print("\nGenerating chart for Q2")

    GRUPOS_CAUSA = {1: "Lightning", 2: "Negligence", 3: "Accident", 4: "Intentional", 5: "Unknown", 6: "Rekindled"}
    ORDEN_CAUSAS = ["Negligence", "Intentional", "Accident", "Lightning", "Rekindled", "Unknown"]
    COLORES_CAUSA = ["#E69F00", "#D55E00", "#CC79A7", "#0072B2", "#56B4E9", "#999999"]
    escala_causa = alt.Scale(domain=ORDEN_CAUSAS, range=COLORES_CAUSA)

    # Only fires with a cause (1998–2022): the 2023–2024 rows from the Generalitat have no cause
    df = _df_gob.dropna(subset=["CausaCodigo"]).copy()
    df["Grupo"] = (df["CausaCodigo"] // 100).map(GRUPOS_CAUSA)

    # Fires per year and group (0 if a year has none of a group)
    causas_anio = (df.groupby(["Year", "Grupo"]).size()
                   .unstack(fill_value=0).stack().reset_index(name="Incendios"))
    causas_anio["Orden"] = causas_anio["Grupo"].map(ORDEN_CAUSAS.index)
    causas_anio["Porcentaje"] = causas_anio["Incendios"] / causas_anio.groupby("Year")["Incendios"].transform("sum")
    # 3-year moving average to smooth year-to-year noise
    causas_anio["Media3"] = (causas_anio.sort_values("Year")
                             .groupby("Grupo")["Incendios"].transform(lambda s: s.rolling(3, center=True, min_periods=1).mean()))

    ### PERIODS OF 5 YEARS
    ANIOS_POR_PERIODO = 5
    ANIO_MIN = int(causas_anio["Year"].min())

    def quinquenio(anio):
        inicio = ANIO_MIN + (anio - ANIO_MIN) // ANIOS_POR_PERIODO * ANIOS_POR_PERIODO
        return f"{inicio}–{inicio + ANIOS_POR_PERIODO - 1}"

    reparto = (causas_anio.assign(Periodo=causas_anio["Year"].map(quinquenio))
               .groupby(["Periodo", "Grupo"])["Incendios"].sum().reset_index())
    PERIODOS = sorted(reparto["Periodo"].unique())
    reparto["Orden"] = reparto["Grupo"].map(ORDEN_CAUSAS.index)
    reparto = reparto.sort_values(["Periodo", "Orden"])
    reparto["Pct"] = reparto["Incendios"] / reparto.groupby("Periodo")["Incendios"].transform("sum")
    reparto["Por_anio"] = reparto["Incendios"] / ANIOS_POR_PERIODO

    # Start, end and centre of each piece of the bar, so we can write the % in the middle of it
    for valor, sufijo in [("Pct", ""), ("Por_anio", "_abs")]:
        reparto["Fin" + sufijo] = reparto.groupby("Periodo")[valor].cumsum()
        reparto["Inicio" + sufijo] = reparto["Fin" + sufijo] - reparto[valor]
        reparto["Centro" + sufijo] = (reparto["Inicio" + sufijo] + reparto["Fin" + sufijo]) / 2
    reparto["Etiqueta"] = reparto["Pct"].map(lambda p: f"{p:.0%}")

    # Text colour: white on dark colours, dark grey on light ones
    COLORES_TEXTO = ["#333333", "white", "white", "white", "#333333", "#333333"]
    escala_texto = alt.Scale(domain=ORDEN_CAUSAS, range=COLORES_TEXTO)

    totales = reparto.groupby("Periodo")["Por_anio"].sum().reset_index(name="Total")
    totales["Texto"] = totales["Total"].map(lambda t: f"{t:.0f} fires/year")
    pct = reparto.set_index(["Periodo", "Grupo"])["Pct"]
    INI, FIN = PERIODOS[0], PERIODOS[-1]

    y = alt.Y("Periodo:N", sort=PERIODOS, title=None,
              axis=alt.Axis(labelFontSize=12, labelFontWeight="bold", ticks=False, domain=False, labelPadding=8))
    tooltip = [alt.Tooltip("Periodo:N", title="Period"), alt.Tooltip("Grupo:N", title="Cause"),
               alt.Tooltip("Pct:Q", format=".1%", title="% of the fires"),
               alt.Tooltip("Por_anio:Q", format=".0f", title="Fires per year")]

    barras = alt.Chart(reparto).mark_bar(stroke="white", strokeWidth=1.5).encode(
        alt.X("Inicio:Q", scale=alt.Scale(domain=[0, 1]), axis=None), alt.X2("Fin:Q"), y,
        alt.Color("Grupo:N", title=None, scale=escala_causa, sort=ORDEN_CAUSAS,
                  legend=alt.Legend(orient="top", direction="horizontal", symbolType="square", labelFontSize=12)),
        tooltip=tooltip)

    # We only write the % if the piece is wide enough (≥ 4%); Rekindled (~1%) is only in the tooltip
    textos = alt.Chart(reparto[reparto["Pct"] >= 0.04]).mark_text(fontSize=12, fontWeight="bold").encode(
        alt.X("Centro:Q"), y, alt.Text("Etiqueta:N"),
        alt.Color("Grupo:N", scale=escala_texto, legend=None))

    # Total fires per year of the period, on the right
    total = alt.Chart(totales).mark_text(align="left", dx=8, fontSize=11, color="#555555").encode(
        x=alt.datum(1), y=y, text="Texto:N")

    CAUSES_OVER_TIME_CHART = (
        alt.layer(barras, textos, total)
        .resolve_scale(color="independent")
        .properties(
            width=620,
            height=alt.Step(46),
            title=alt.TitleParams(
                text="Share of fires by cause over time",
                subtitle=f"Negligence goes from {pct[INI, 'Negligence']:.0%} to {pct[FIN, 'Negligence']:.0%} of the fires and accidents "
                         f"from {pct[INI, 'Accident']:.0%} to {pct[FIN, 'Accident']:.0%}. On the right, total fires per year.",
                fontSize=22, fontWeight="bold", anchor="middle", subtitleFontSize=13, subtitleColor="gray", offset=20,
            ),
        )
        .configure_view(stroke=None)
    )

    print("Chart for Q2 generated succesfully! ")
    return CAUSES_OVER_TIME_CHART


# Q3 - Fires per region over time
@st.cache_resource
def generate_q3_chart(_df_gob, _df_comarques):
    print("\nGenerating chart for Q3")

    # Official name of each comarca, with accents (taken from the geojson)
    NOMBRE_COMARCA = dict(zip(_df_comarques["NOMCOMAR_NORMALIZED"], _df_comarques["nom_comar"]))

    incendios = _df_gob[["Year", "Comarca"]].dropna(subset=["Comarca"]).copy()

    # Province of each comarca (the most frequent one; the 2023–2024 rows have no province)
    PROVINCIA = (_df_gob.dropna(subset=["Comarca", "Provincia"]).groupby("Comarca")["Provincia"]
                 .agg(lambda s: s.mode()[0]).str.title())
    incendios["Provincia"] = incendios["Comarca"].map(PROVINCIA)
    incendios["Nombre"] = incendios["Comarca"].map(NOMBRE_COMARCA)

    assert incendios["Comarca"].isin(NOMBRE_COMARCA.keys()).all(), "Some comarques are not in the geojson"
    ANIO_MIN, ANIO_MAX = int(incendios["Year"].min()), int(incendios["Year"].max())

    # Comarca × year table, with 0 where there were no fires
    comarca_anio = (incendios.groupby(["Comarca", "Year"]).size()
                    .unstack(fill_value=0).stack().reset_index(name="Incendios"))
    comarca_anio["Nombre"] = comarca_anio["Comarca"].map(NOMBRE_COMARCA)
    comarca_anio["Provincia"] = comarca_anio["Comarca"].map(PROVINCIA)

    print(f"{len(incendios)} fires, {incendios['Comarca'].nunique()} comarques, {ANIO_MIN}–{ANIO_MAX}")

    ### TREND
    MIN_INCENDIOS_ANIO = 3  # below this mean, the trend is not reliable

    def tendencia_lineal(grupo):
        # Least-squares slope = cov(year, fires) / var(year), computed by hand
        x = grupo["Year"] - grupo["Year"].mean()
        y = grupo["Incendios"] - grupo["Incendios"].mean()
        pendiente = (x * y).sum() / (x ** 2).sum()  # fires per year gained or lost each year
        media = grupo["Incendios"].mean()
        return pd.Series({"Media": media, "Pendiente": pendiente, "Tendencia_pct": pendiente * 10 / media * 100})

    tendencia = comarca_anio.groupby("Comarca")[["Year", "Incendios"]].apply(tendencia_lineal).reset_index()
    tendencia["Pocos_datos"] = tendencia["Media"] < MIN_INCENDIOS_ANIO

    ### PERIODS OF 3 YEARS
    ANIOS_POR_PERIODO = 3

    def etiqueta_periodo(anio):
        inicio = ANIO_MIN + (anio - ANIO_MIN) // ANIOS_POR_PERIODO * ANIOS_POR_PERIODO
        fin = min(inicio + ANIOS_POR_PERIODO - 1, ANIO_MAX)
        return f"{inicio}–{str(fin)[2:]}"  # e.g. "1998–00"

    comp = comarca_anio.copy()
    comp["Periodo"] = comp["Year"].map(etiqueta_periodo)
    comp = (comp.groupby(["Provincia", "Nombre", "Periodo"])["Incendios"]
            .agg(Media="mean", Total="sum").reset_index())  # mean fires per year in each period
    ORDEN_PERIODOS = sorted(comp["Periodo"].unique())

    escala_comp = alt.Scale(scheme="reds", domain=[0, float(comp["Media"].max())])
    umbral_texto = float(comp["Media"].max()) * 0.55  # above this value the cell is dark -> white text

    ### HEATMAP SORTED BY TREND
    validas = tendencia.loc[~tendencia["Pocos_datos"]].sort_values("Tendencia_pct").copy()    # from the one that falls most to the one that rises most
    orden_tendencia = validas["Comarca"].map(NOMBRE_COMARCA).tolist()

    calor = comp[comp["Nombre"].isin(orden_tendencia)]               # same table by periods as option C
    filas_y = alt.Y("Nombre:N", sort=orden_tendencia, title=None)

    base = alt.Chart(calor).encode(
        alt.X("Periodo:O", sort=ORDEN_PERIODOS, title=None, axis=alt.Axis(labelAngle=0, orient="top")), filas_y)
    celdas = base.mark_rect(stroke="white", strokeWidth=1).encode(
        alt.Color("Media:Q", title="Fires/year", scale=escala_comp, legend=alt.Legend(orient="bottom")),
        tooltip=[alt.Tooltip("Nombre:N", title="Comarca"), alt.Tooltip("Periodo:N", title="Period"), alt.Tooltip("Media:Q", format=".1f", title="Fires/year")])
    valores = base.mark_text(fontSize=10).encode(
        alt.Text("Media:Q", format=".0f"),
        color=alt.condition(alt.datum.Media > umbral_texto, alt.value("white"), alt.value("#333333")))
    # Column on the right with the trend, using the same colour scale as map G. It is a layer of the same chart
    # (not an hconcat) so that each number sits exactly on the row of its comarca.
    ANCHO = len(ORDEN_PERIODOS) * 48
    validas["Nombre"] = validas["Comarca"].map(NOMBRE_COMARCA)
    validas["Tend_txt"] = validas["Tendencia_pct"].map(lambda v: f"{v:+.0f}%/dec")
    # Text colour by direction (same classes and colours as option F). A continuous blue-white-red scale made the
    # values close to 0 almost white, so they could not be read on the white background.
    UMBRAL_ESTABLE = 10
    validas["Direccion"] = pd.cut(validas["Tendencia_pct"], [-float("inf"), -UMBRAL_ESTABLE, UMBRAL_ESTABLE, float("inf")],
                                labels=["Down", "Stable", "Up"]).astype(str)
    tend = alt.Chart(validas).mark_text(fontSize=11, fontWeight="bold", align="left").encode(
        filas_y, alt.Text("Tend_txt:N"),
        alt.Color("Direccion:N", scale=alt.Scale(domain=["Down", "Stable", "Up"], range=["#2166AC", "#616161", "#B2182B"]),
                legend=None),
        x=alt.value(ANCHO + 8))                                      # in pixels: just to the right of the last column

    Q3_FIRES_PER_REGION_OVER_TIME = alt.layer(celdas, valores, tend).resolve_scale(color="independent").properties(
        width=ANCHO, height=alt.Step(17),
        title=alt.TitleParams(
            text="Evolution of fires per comarca",
            subtitle="Fires per year in each 3-year period, and trend per decade (1998–2024)",
            fontSize=22, fontWeight="bold", anchor="middle", subtitleFontSize=13, subtitleColor="gray", offset=20))

    Q3_FIRES_PER_REGION_OVER_TIME.configure_view(stroke=None)

    print("Chart for Q3 generated succesfully! ")
    return Q3_FIRES_PER_REGION_OVER_TIME


# Q4 - Evolution of distribution
@st.cache_resource
def generate_q4_chart(_df_gob, _geo_provincies):
    print("\nGenerating chart for Q4")

    df = _df_gob.copy()

    provincia_comarca = df.dropna(subset=["Provincia"]).groupby("Comarca")["Provincia"].agg(lambda s: s.mode()[0])
    df["Provincia"] = df["Provincia"].fillna(df["Comarca"].map(provincia_comarca))

    # Reference point of each province (for the labels) and clean names for merging
    geo = _geo_provincies.to_crs(4326).copy()
    puntos = geo.geometry.representative_point()
    geo["ref_lon"] = puntos.x
    geo["ref_lat"] = puntos.y

    geo = geo.rename(columns={"NOMPROV": "Provincia"})
    geo["Provincia"] = geo["Provincia"].str.upper()
    geo = gpd.GeoDataFrame(geo, geometry="geometry", crs="EPSG:4326")

    # The Barcelona position is a little off
    geo.loc[geo["Provincia"] == "BARCELONA", "ref_lat"] = 41.599460

    def small_distribution_map_q4(year_start, year_end, df_gob, previous_data=None):
        """Small chart with the share of fires per provincia between year_start and year_end (both inclusive).
        If previous_data is given, it also shows the change in percentage points (pp)."""

        # Only fires with a province, so the shares add up to 100%
        data = df_gob[(df_gob["Year"] >= year_start) & (df_gob["Year"] <= year_end) & df_gob["Provincia"].notna()]
        total = data.shape[0]
        assert total > 0

        data = data.groupby("Provincia").size().reset_index(name="n_fires")
        data["proportion"] = data["n_fires"] / total
        data["percentage_text"] = (data["proportion"] * 100).round(1).astype(str) + "%"

        # Add the variation with respect to the previous interval
        if previous_data is not None:
            prev = previous_data[["Provincia", "proportion"]].rename(columns={"proportion": "old_proportion"})
            data = data.merge(prev, on="Provincia", how="left")
            data["increase_in_proportion"] = data["proportion"] - data["old_proportion"]
            data["increase_text"] = (data["increase_in_proportion"] * 100).round(1).map(
                lambda x: f"{x:+.1f}pp" if pd.notna(x) else ""
            )

        # Add the geometry of the provinces
        data = data.merge(geo, on="Provincia")
        data = gpd.GeoDataFrame(data, geometry="geometry", crs="EPSG:4326")

        # Table without geometry for the labels
        data_labels = data.drop(columns="geometry").to_dict("records")

        cloropleth_base = (
            alt.Chart(data)
            .mark_geoshape(stroke="white", strokeWidth=0.5)
            .encode(color=alt.Color("proportion:Q",
                                    # Domain = [0.1, 0.5] because all percentages are between 10% and 50%
                                    scale=alt.Scale(scheme="reds", domain=[0.1, 0.5]), legend=None))
            .project(type="mercator")
            .properties(width=175, height=175,
                        title=alt.TitleParams(text=f"From {year_start} to {year_end}", fontWeight="normal", orient="bottom"))
        )

        def label_layer(text_column, dy, font_size, font_weight):
            return (
                alt.Chart(alt.Data(values=data_labels))
                .mark_text(fontSize=font_size, fontWeight=font_weight, dy=dy, color="black")
                .encode(longitude="ref_lon:Q", latitude="ref_lat:Q", text=f"{text_column}:N")
            )

        dy = 7 if previous_data is not None else 0
        chart = cloropleth_base + label_layer("percentage_text", dy=-dy, font_size=14, font_weight="bold")

        if previous_data is not None:
            chart += label_layer("increase_text", dy=dy, font_size=12, font_weight="normal")

        # Return the chart, plus the table without geometry to use as "previous" in the next period
        return chart, data.drop(columns="geometry")

    charts = []
    previous_data = None

    for time_interval in [(1998, 2002), (2003, 2007), (2008, 2012), (2013, 2017), (2018, 2024)]:
        chart, previous_data = small_distribution_map_q4(
            year_start=time_interval[0],
            year_end=time_interval[1],
            df_gob=df,
            previous_data=previous_data,
        )
        charts.append(chart)

    DISTRIBUTION_OVER_TIME_CHART = alt.concat(*charts, columns=3).properties(
        title=alt.TitleParams(
            text="Distribution of fires over time",
            subtitle="Share of fires per provincia in each period, and variation with respect to the previous period",
            fontSize=22,
            fontWeight="bold",
            anchor="middle",
            subtitleFontSize=13,
            subtitleColor="gray",
            offset=20,
        )
    )

    print("Chart for Q4 generated succesfully! ")
    return DISTRIBUTION_OVER_TIME_CHART




def mostrar_grafico(chart, alto):
    estilo = (
        "<style>"
        "html,body{margin:0;padding:0;}"
        "body{text-align:center;}"
        ".vega-embed{display:inline-block !important;width:auto !important;text-align:left;}"
        "</style>"
    )
    html = chart.to_html().replace("</head>", estilo + "</head>")
    components.html(html, height=alto, scrolling=False)


def generate_streamlit(chart1, chart2, chart3, chart4):
    st.set_page_config(layout="wide")
    st.title("Fires in Catalunya")
    st.subheader("Developed by Yunkai Chen and David Gonzalez")

    for chart, alto in [(chart1, 680), (chart2, 420), (chart3, 850), (chart4, 500)]:
        _, centro, _ = st.columns([1, 6, 1])
        with centro:
            mostrar_grafico(chart, alto)


def main():
    geo_catalunya, geo_provincies, geo_comarques, df_gob = read_data()

    Q1_DISTRIBUTION_OF_FIRES_CHART = generate_q1_chart(df_gob.copy(), geo_comarques.copy())
    Q2_CAUSES_OVER_TIME = generate_q2_chart(df_gob.copy())
    Q3_FIRES_PER_REGION_OVER_TIME = generate_q3_chart(df_gob.copy(), geo_comarques.copy())
    Q4_DISTRIBUTION_OVER_TIME_CHART = generate_q4_chart(df_gob.copy(), geo_provincies.copy())

    # Saving to HTML happens here, outside the cached functions
    Q1_DISTRIBUTION_OF_FIRES_CHART.save("q1_distribution_of_fires.html")
    Q2_CAUSES_OVER_TIME.save("q2_causes_over_time.html")
    Q3_FIRES_PER_REGION_OVER_TIME.save("q3_fires_per_region_over_time.html")
    Q4_DISTRIBUTION_OVER_TIME_CHART.save("q4_distribution_over_time.html")

    generate_streamlit(
        Q1_DISTRIBUTION_OF_FIRES_CHART,
        Q2_CAUSES_OVER_TIME,
        Q3_FIRES_PER_REGION_OVER_TIME,
        Q4_DISTRIBUTION_OVER_TIME_CHART,
    )


if __name__ == "__main__":
    main()