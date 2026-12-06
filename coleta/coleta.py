from scapy.all import IP, ICMP, sr
import csv
import os
import time
from datetime import datetime, timezone
from pathlib import Path

if os.geteuid() != 0:
    raise SystemExit(
        "Rode como root:\n"
        "  dentro de coleta/: sudo ../.venv/bin/python coleta.py\n"
        "  na raiz do projeto: sudo .venv/bin/python coleta/coleta.py"
    )
# Caminho fixo a partir da raiz do projeto, não importa de onde você rode
RAIZ = Path(__file__).resolve().parent.parent
ARQUIVO = RAIZ / "dados" / "brutos" / "dados_brutos.csv"
COLUNAS = ["timestamp", "host", "rtt_ms", "respondeu"]

# Teste cada um antes (ping -c 3 <host>): alguns sites bloqueiam ICMP
HOSTS = [
    "8.8.8.8",       # Google DNS
    "1.1.1.1",       # Cloudflare DNS
    "uol.com.br",    # Brasil
    "globo.com",     # Brasil
]

TIMEOUT = 2          # segundos esperando a resposta
INTERVALO = 5        # segundos entre uma rodada e outra


def ping_uma_vez(host, timeout=TIMEOUT):
    """Devolve o RTT em ms, ou None se não houve resposta (perda)."""
    try:
        pacote = IP(dst=host) / ICMP()
        respondidos, _ = sr(pacote, timeout=timeout, verbose=0)
    except Exception:
        # sem rede, DNS falhou, etc.: conta como perda
        return None

    if not respondidos:
        return None

    enviado, resposta = respondidos[0]
    return (resposta.time - enviado.sent_time) * 1000


def gravar_linha(linha):
    ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
    novo = not ARQUIVO.exists() or ARQUIVO.stat().st_size == 0

    with open(ARQUIVO, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLUNAS)
        if novo:
            writer.writeheader()
        writer.writerow(linha)

    # Como o script roda com sudo, devolve o arquivo pro seu usuário
    uid = os.environ.get("SUDO_UID")
    gid = os.environ.get("SUDO_GID")
    if uid and gid:
        os.chown(ARQUIVO, int(uid), int(gid))


def coletar():
    rodada = 0
    while True:
        rodada += 1
        for host in HOSTS:
            momento = datetime.now(timezone.utc).isoformat()
            rtt = ping_uma_vez(host)

            gravar_linha({
                "timestamp": momento,
                "host": host,
                "rtt_ms": "" if rtt is None else round(rtt, 3),
                "respondeu": 0 if rtt is None else 1,
            })

            if rtt is None:
                print(f"[{rodada}] {host}: sem resposta")
            else:
                print(f"[{rodada}] {host}: {rtt:.2f} ms")

        time.sleep(INTERVALO)


if __name__ == "__main__":
    print(f"Coletando em {ARQUIVO}")
    print("Ctrl+C para parar.\n")
    try:
        coletar()
    except KeyboardInterrupt:
        print("\nColeta encerrada.")