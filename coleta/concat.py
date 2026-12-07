from pathlib import Path
import pandas as pd

# coleta/concat.py -> sobe um nível pra chegar na raiz do repo
raiz = Path(__file__).resolve().parent.parent
pasta_brutos = raiz / "dados" / "brutos"
saida = raiz / "dados" / "dados_unificados.csv"

# arquivo -> rótulo da origem
arquivos = {
    "dados_brutos.csv": "antonio",
    "dados_brutos_maquina2.csv": "maquina2",
    "dados_brutos_maquina3.csv": "maquina3",
}

dfs = []
for nome, origem in arquivos.items():
    df = pd.read_csv(pasta_brutos / nome)
    df["origem"] = origem
    dfs.append(df)

unificado = pd.concat(dfs, ignore_index=True)
unificado.to_csv(saida, index=False)

print(unificado["origem"].value_counts())
print(unificado.dtypes)