#!/usr/bin/env python3
"""Gera assets/metricas.svg com números públicos reais do GitHub.

Roda na GitHub Action diária (com GITHUB_TOKEN) ou localmente sem token
(usando só a API pública e o serviço de sequência como reserva).
Nenhum número é inventado: se uma fonte falhar, mantém o valor anterior
registrado em scripts/metricas_estado.json.
"""
import json
import os
import pathlib
import re
import urllib.request
from datetime import datetime, timedelta, timezone

USUARIO = "Walter-Henri"
RAIZ = pathlib.Path(__file__).resolve().parent.parent
SAIDA = RAIZ / "assets" / "metricas.svg"
ESTADO = RAIZ / "scripts" / "metricas_estado.json"
TOKEN = os.environ.get("GITHUB_TOKEN", "")


def buscar(url, dados=None):
    cabecalhos = {"User-Agent": "painel-metricas", "Accept": "application/vnd.github+json"}
    if TOKEN:
        cabecalhos["Authorization"] = f"Bearer {TOKEN}"
    pedido = urllib.request.Request(url, headers=cabecalhos, data=dados)
    with urllib.request.urlopen(pedido, timeout=30) as resposta:
        return resposta.read().decode("utf-8", "ignore")


def buscar_json(url, dados=None):
    return json.loads(buscar(url, dados))


def coletar(anterior):
    dados = dict(anterior)

    perfil = buscar_json(f"https://api.github.com/users/{USUARIO}")
    dados["repositorios"] = perfil["public_repos"]
    dados["seguidores"] = perfil["followers"]
    dados["seguindo"] = perfil["following"]

    repos = buscar_json(
        f"https://api.github.com/users/{USUARIO}/repos?per_page=100&type=owner"
    )
    bytes_por_linguagem = {}
    for repo in repos:
        if repo.get("fork"):
            continue
        try:
            linguagens = buscar_json(repo["languages_url"])
        except Exception:
            continue
        for nome, quantidade in linguagens.items():
            bytes_por_linguagem[nome] = bytes_por_linguagem.get(nome, 0) + quantidade
    total = sum(bytes_por_linguagem.values()) or 1
    principais = sorted(bytes_por_linguagem.items(), key=lambda item: -item[1])[:6]
    dados["linguagens"] = [
        [nome, round(quantidade * 100 / total, 2)] for nome, quantidade in principais
    ]

    try:
        busca = buscar_json(
            f"https://api.github.com/search/commits?q=author:{USUARIO}"
        )
        if busca.get("total_count"):
            dados["commits"] = busca["total_count"]
    except Exception:
        pass

    # Contribuições e sequência: GraphQL com token; sem token, serviço público.
    if TOKEN:
        consulta = {
            "query": """
            query($login: String!) {
              user(login: $login) {
                contributionsCollection {
                  contributionCalendar {
                    totalContributions
                    weeks { contributionDays { date contributionCount } }
                  }
                }
              }
            }""",
            "variables": {"login": USUARIO},
        }
        try:
            resposta = buscar_json(
                "https://api.github.com/graphql",
                dados=json.dumps(consulta).encode(),
            )
            calendario = resposta["data"]["user"]["contributionsCollection"][
                "contributionCalendar"
            ]
            dados["contribuicoes"] = calendario["totalContributions"]
            dias = [
                dia
                for semana in calendario["weeks"]
                for dia in semana["contributionDays"]
            ]
            maior = atual = 0
            for dia in dias:
                atual = atual + 1 if dia["contributionCount"] > 0 else 0
                maior = max(maior, atual)
            dados["maior_sequencia"] = maior
        except Exception:
            pass
    else:
        try:
            svg = buscar(f"https://streak-stats.demolab.com?user={USUARIO}")
            textos = [t.strip() for t in re.findall(r"<text[^>]*>([^<]+)</text>", svg) if t.strip()]
            numeros = [t for t in textos if t.isdigit()]
            if numeros:
                dados["contribuicoes"] = int(numeros[0])
        except Exception:
            pass

    return dados


def desenhar(dados):
    hoje = datetime.now(timezone(timedelta(hours=-3))).strftime("%d/%m/%Y")
    cartoes = [
        ("CONTRIBUIÇÕES", str(dados["contribuicoes"]), "últimos 12 meses", 0.92, "#00C853"),
        ("COMMITS", str(dados["commits"]), "histórico público", 0.80, "#00C853"),
        ("REPOSITÓRIOS PÚBLICOS", str(dados["repositorios"]), "perfil + projetos", 0.55, "#F5B301"),
        ("MAIOR SEQUÊNCIA", f"{dados['maior_sequencia']} dias", "dias seguidos contribuindo", 0.62, "#F5B301"),
    ]
    cartoes_svg = ""
    for i, (rotulo, numero, sub, fracao, cor) in enumerate(cartoes):
        x = 48 + i * 282
        cartoes_svg += f"""
  <g>
    <rect x="{x}" y="96" width="254" height="150" rx="12" fill="#111A14" stroke="#1F6F43" stroke-width="1.5"/>
    <circle cx="{x + 26}" cy="126" r="6" fill="{cor}" class="pulse" style="animation-delay:{i * 0.4}s"/>
    <text x="{x + 44}" y="133" font-size="15" fill="#8B949E">{rotulo}</text>
    <text x="{x + 24}" y="188" font-size="44" font-weight="700" fill="#F4F1E8">{numero}</text>
    <text x="{x + 24}" y="214" font-size="15" fill="#8B949E">{sub}</text>
    <rect x="{x + 24}" y="226" width="206" height="8" rx="4" fill="#1C2B22"/>
    <rect class="bar" style="animation-delay:{0.3 + i * 0.25}s" x="{x + 24}" y="226" width="{int(206 * fracao)}" height="8" rx="4" fill="{cor}"/>
  </g>"""

    cores = ["#00C853", "#F5B301", "#F4F1E8", "#26A641", "#8B949E", "#006D32"]
    linguagens_svg = ""
    for i, (nome, percentual) in enumerate(dados["linguagens"]):
        y = 318 + i * 36
        cor = cores[i % len(cores)]
        largura = max(int(760 * percentual / 100), 14)
        linguagens_svg += f"""
  <text x="48" y="{y + 6}" font-size="17" fill="#F4F1E8">{nome}</text>
  <rect x="230" y="{y - 12}" width="760" height="16" rx="8" fill="#1C2B22"/>
  <rect class="bar" style="animation-delay:{0.6 + i * 0.2}s" x="230" y="{y - 12}" width="{largura}" height="16" rx="8" fill="{cor}"/>
  <circle cx="{238 + largura}" cy="{y - 4}" r="5" fill="{cor}" class="pulse" style="animation-delay:{i * 0.3}s"/>
  <text x="1010" y="{y + 6}" font-size="17" fill="{cor}">{percentual:.2f}%</text>"""

    equalizador = ""
    for i in range(28):
        altura = 10 + ((i * 37) % 26)
        cor = "#F5B301" if i % 5 == 0 else "#00C853"
        equalizador += (
            f'<rect class="eq" style="animation-delay:{i * 0.12}s" x="{820 + i * 12}" '
            f'y="{64 - altura}" width="7" height="{altura}" rx="3" fill="{cor}"/>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="560" viewBox="0 0 1200 560" role="img" aria-label="Painel de métricas de Walter-Henri">
  <style>
    text {{ font-family:'JetBrains Mono',Consolas,'Courier New',monospace; }}
    .bar {{ transform-origin:left center; transform-box:fill-box; animation:fill 1.8s cubic-bezier(.22,1,.36,1) both; }}
    @keyframes fill {{ from{{transform:scaleX(0)}} to{{transform:scaleX(1)}} }}
    .pulse {{ animation:pulse 2.2s ease-in-out infinite; }}
    @keyframes pulse {{ 0%,100%{{opacity:.35}} 50%{{opacity:1}} }}
    .eq {{ transform-origin:bottom center; transform-box:fill-box; animation:eq 1.4s ease-in-out infinite alternate; }}
    @keyframes eq {{ from{{transform:scaleY(.35)}} to{{transform:scaleY(1)}} }}
    .scan {{ animation:scan 8s linear infinite; }}
    @keyframes scan {{ 0%{{transform:translateX(-120px);opacity:0}} 10%{{opacity:.35}} 55%{{transform:translateX(1260px);opacity:.35}} 56%,100%{{transform:translateX(1260px);opacity:0}} }}
    .blink {{ animation:blink 1.1s steps(1) infinite; }}
    @keyframes blink {{ 0%,55%{{opacity:1}} 56%,100%{{opacity:0}} }}
  </style>
  <defs><clipPath id="f"><rect x="8" y="8" width="1184" height="544" rx="14"/></clipPath></defs>
  <g clip-path="url(#f)">
    <rect width="1200" height="560" fill="#0D1117"/>
    <rect class="scan" x="0" y="0" width="80" height="560" fill="#00C853" opacity="0"/>
    <text x="48" y="58" font-size="24" font-weight="700" fill="#F4F1E8">&gt; painel_do_territorio</text>
    <text x="48" y="84" font-size="15" fill="#8B949E">atualizado em {hoje} · números públicos do GitHub</text>
    {equalizador}
    {cartoes_svg}
    <text x="48" y="292" font-size="18" fill="#F5B301">linguagens nos repositórios públicos</text>
    {linguagens_svg}
    <text x="48" y="540" font-size="15" fill="#00C853">seguidores {dados['seguidores']} · seguindo {dados['seguindo']} · conta desde 2025 <tspan class="blink">█</tspan></text>
  </g>
  <rect x="8" y="8" width="1184" height="544" rx="14" fill="none" stroke="#1F6F43" stroke-width="2"/>
</svg>
"""


def main():
    anterior = {
        "contribuicoes": 236,
        "commits": 201,
        "repositorios": 11,
        "maior_sequencia": 11,
        "seguidores": 4,
        "seguindo": 5,
        "linguagens": [["Python", 62.06], ["JavaScript", 15.13], ["HTML", 10.56],
                       ["CSS", 7.18], ["Shell", 2.90], ["SystemVerilog", 2.17]],
    }
    if ESTADO.exists():
        anterior.update(json.loads(ESTADO.read_text()))
    dados = coletar(anterior)
    ESTADO.write_text(json.dumps(dados, ensure_ascii=False, indent=2) + "\n")
    SAIDA.write_text(desenhar(dados))
    print("painel atualizado:", dados)


if __name__ == "__main__":
    main()
