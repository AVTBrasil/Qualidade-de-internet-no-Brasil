from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

RAIZ = Path(__file__).resolve().parent.parent
MEUS_DADOS = RAIZ / "dados" / "processados" / "dados_tratados.csv"
ANATEL = RAIZ / "dados" / "anatel" / "Tabela_CSV_Indicadores_RQUAL.csv"
SAIDA_TABELA = RAIZ / "dados" / "processados" / "comparacao.csv"
SAIDA_FIG = RAIZ / "figuras" / "comparacao.png"

# ---- AJUSTE AQUI conforme a comparação desejada ----
FILTROS_ANATEL = {
    "Serviço": "Banda Larga Fixa",
    # "UF": "PB",          # descomente para filtrar por estado
    # "Prestadora": "CLARO",
}
HOSTS_COMPARACAO = None      # ex.: ["8.8.8.8", "1.1.1.1"] ou None para todos
LIMIARES_RQUAL = {
    "IND5": 80.0,            # latência bidirecional <= 80 ms
    "IND6": 40.0,            # jitter <= 40 ms
    "IND7": 2.0,             # perda de pacotes <= 2%
}
ROTULOS = {
    "IND5": "Latência ≤ 80 ms (IND5)",
    "IND6": "Jitter ≤ 40 ms (IND6)",
    "IND7": "Perda ≤ 2% (IND7)",
}
# ---------------------------------------------------


def media_ponderada(df, col, peso="n_pings"):
    """Média ponderada pelo peso informado (padrão: n_pings de cada hora)."""
    d = df.dropna(subset=[col])
    if d.empty:
        return np.nan
    return float(np.average(d[col], weights=d[peso]))


def resumir_coletor(caminho, hosts=None):
    """Lê dados_tratados.csv, calcula métricas horárias e conformidade RQUAL (%)."""
    df = pd.read_csv(caminho)

    # Remove linhas marcadas como problemáticas pelo tratamento, se as colunas existirem
    for flag in ("suspeita", "duplicada", "linha_cortada"):
        if flag in df.columns:
            df = df[~df[flag].fillna(False)]

    if hosts:
        df = df[df["host"].isin(hosts)]

    if df.empty:
        raise SystemExit("Nenhum dado válido restante no arquivo do coletor após os filtros.")

    df["timestamp"] = pd.to_datetime(df["timestamp"], format="ISO8601")
    df = df.sort_values(["host", "timestamp"])

    # Calcula jitter por host ignorando intervalos maiores que 30 s
    df["intervalo"] = df.groupby("host")["timestamp"].diff()
    df["jitter_ms"] = df.groupby("host")["rtt_ms"].diff().abs()
    df["jitter_ms"] = df["jitter_ms"].where(df["intervalo"] <= pd.Timedelta("30s"))

    df["hora"] = df["timestamp"].dt.floor("h")
    por_hora = (
        df.groupby(["hora", "host"])
        .agg(
            rtt_medio=("rtt_ms", "mean"),
            jitter_medio=("jitter_ms", "mean"),
            taxa_resposta=("respondeu", "mean"),
            n_pings=("respondeu", "size"),
        )
        .reset_index()
    )
    por_hora["perda_pct"] = (1 - por_hora["taxa_resposta"]) * 100

    resumo_bruto = {
        "Latência média (ms)": media_ponderada(por_hora, "rtt_medio"),
        "Jitter médio (ms)": media_ponderada(por_hora, "jitter_medio"),
        "Perda média (%)": media_ponderada(por_hora, "perda_pct"),
    }

    # Converte para a mesma escala (%) dos indicadores IND5, IND6 e IND7 do RQUAL
    por_hora["ok_ind5"] = (por_hora["rtt_medio"] <= LIMIARES_RQUAL["IND5"]).astype(float) * 100
    por_hora["ok_ind6"] = (por_hora["jitter_medio"] <= LIMIARES_RQUAL["IND6"]).astype(float) * 100
    por_hora["ok_ind7"] = (por_hora["perda_pct"] <= LIMIARES_RQUAL["IND7"]).astype(float) * 100

    conformidade = {
        ROTULOS["IND5"]: media_ponderada(por_hora.dropna(subset=["rtt_medio"]), "ok_ind5"),
        ROTULOS["IND6"]: media_ponderada(por_hora.dropna(subset=["jitter_medio"]), "ok_ind6"),
        ROTULOS["IND7"]: media_ponderada(por_hora, "ok_ind7"),
    }
    return resumo_bruto, conformidade


def resumir_anatel(caminho, filtros):
    """Lê o CSV RQUAL da Anatel em blocos (arquivo grande) e retorna médias (%) de IND5/6/7."""
    indicadores = list(ROTULOS.keys())
    colunas = sorted({"Indicador", "Resultado", *filtros.keys()})

    somas = {ind: 0.0 for ind in indicadores}
    contagens = {ind: 0 for ind in indicadores}

    for chunk in pd.read_csv(
        caminho,
        sep=";",
        encoding="utf-8-sig",
        usecols=colunas,
        chunksize=300_000,
        dtype=str,
    ):
        for col, val in filtros.items():
            chunk = chunk[chunk[col] == val]
        chunk = chunk[chunk["Indicador"].isin(indicadores)]
        if chunk.empty:
            continue

        valores = pd.to_numeric(
            chunk["Resultado"].str.replace(",", ".", regex=False),
            errors="coerce",
        )
        chunk = chunk.assign(_val=valores).dropna(subset=["_val"])
        for ind, serie in chunk.groupby("Indicador")["_val"]:
            somas[ind] += float(serie.sum())
            contagens[ind] += int(serie.count())

    if sum(contagens.values()) == 0:
        raise SystemExit(
            f"Nenhum registro numérico encontrado na Anatel com os filtros: {filtros}"
        )

    return {
        ROTULOS[ind]: (somas[ind] / contagens[ind] if contagens[ind] > 0 else np.nan)
        for ind in indicadores
    }


def main():
    if not MEUS_DADOS.exists():
        raise SystemExit(f"Arquivo do coletor não encontrado: {MEUS_DADOS}")
    if not ANATEL.exists():
        raise SystemExit(f"Arquivo da Anatel não encontrado: {ANATEL}")

    bruto_coletor, meu_rqual = resumir_coletor(MEUS_DADOS, hosts=HOSTS_COMPARACAO)
    anatel_rqual = resumir_anatel(ANATEL, FILTROS_ANATEL)

    print("=== Resumo bruto do meu coletor ===")
    for k, v in bruto_coletor.items():
        print(f"  {k}: {v:.2f}")

    # Tabela comparativa na mesma unidade (% de conformidade RQUAL)
    tabela = pd.DataFrame({
        "Meu coletor (%)": meu_rqual,
        "Anatel RQUAL (%)": anatel_rqual,
    })
    tabela["Diferença (p.p.)"] = tabela["Meu coletor (%)"] - tabela["Anatel RQUAL (%)"]

    print("\n=== Comparação de conformidade RQUAL (% dentro da meta) ===")
    print(tabela.round(2))

    SAIDA_TABELA.parent.mkdir(parents=True, exist_ok=True)
    tabela.round(3).to_csv(SAIDA_TABELA)
    print(f"\nTabela salva em: {SAIDA_TABELA}")

    # Gráfico: barras comparando % de conformidade por indicador
    SAIDA_FIG.parent.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 3, figsize=(12, 4.2), sharey=True)
    cores = ["#2b7bba", "#e07b39"]

    for ax, metrica in zip(axes, tabela.index):
        valores = tabela.loc[metrica, ["Meu coletor (%)", "Anatel RQUAL (%)"]]
        barras = ax.bar(["Meu coletor", "Anatel RQUAL"], valores, color=cores)
        ax.bar_label(barras, fmt="%.1f%%", padding=3, fontsize=9)
        ax.set_title(metrica, fontsize=10)
        ax.set_ylim(0, 112)
        ax.grid(True, axis="y", linestyle="--", alpha=0.5)

    axes[0].set_ylabel("Conformidade (% dentro da meta)")
    plt.suptitle("Coleta própria vs Anatel RQUAL (Banda Larga Fixa — % dentro da meta)", fontweight="bold")
    plt.tight_layout()
    plt.savefig(SAIDA_FIG, dpi=150)
    print(f"Gráfico salvo em: {SAIDA_FIG}")
    plt.show()


if __name__ == "__main__":
    main()
