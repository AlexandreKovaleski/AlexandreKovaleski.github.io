"""Gera paineis/aleluia/dados.json, que o painel lê.

Fontes:
  - downloads.csv (ramo "dados" do site do Aleluia!): downloads por dia;
  - API de Releases do GitHub: total por versão e data de publicação;
  - songs_seed.json e textos.json do site: nomes dos cantos e textos;
  - Supabase, função public.painel_dados(): uso do app, contas, listas,
    equipes, problemas e visitas ao site, já agregados no banco.

Sem as variáveis SUPABASE_URL e SUPABASE_SERVICE_KEY, gera só a parte pública
(downloads e catálogo). A chave nunca vai para o arquivo gerado.

Uso: python3 gerar_dados.py [saida.json]
"""

import csv
import io
import json
import os
import sys
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone

SITE = "partitura-arquipf/partitura-arquipf.github.io"
REPO_TESTE = "AlexandreKovaleski/aleluia-app"
CSV_URL = f"https://raw.githubusercontent.com/{SITE}/dados/downloads.csv"
DADOS_SITE = f"https://raw.githubusercontent.com/{SITE}/main/app/assets/assets/data"
SAIDA = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
    os.path.dirname(__file__), "..", "dados.json")


def baixar(url, dados=None, cabecalhos=None):
    req = urllib.request.Request(url, data=dados, headers=cabecalhos or {})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8")


# ---------------------------------------------------------------- downloads
def downloads():
    """Total por versão (API) e downloads do dia (diferença no CSV)."""
    gh = {"Accept": "application/vnd.github+json"}
    if os.environ.get("GITHUB_TOKEN"):
        gh["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    versoes = []
    for repo in (SITE, REPO_TESTE):
        try:
            releases = json.loads(baixar(f"https://api.github.com/repos/{repo}/releases?per_page=100", cabecalhos=gh))
        except OSError as erro:  # sem a API, o total sai do CSV (abaixo)
            print(f"aviso: releases de {repo}: {erro}", file=sys.stderr)
            releases = []
        for r in releases:
            linha = {"versao": r["tag_name"], "publicada": r["published_at"][:10],
                     "teste": repo == REPO_TESTE, "android": 0, "windows": 0}
            for a in r["assets"]:
                plat = "android" if a["name"].endswith(".apk") else "windows" if a["name"].endswith(".exe") else None
                if plat:
                    linha[plat] += a["download_count"]
            versoes.append(linha)

    linhas = list(csv.DictReader(io.StringIO(baixar(CSV_URL))))
    linhas.sort(key=lambda l: l["dia"])
    anterior, diario = {}, defaultdict(int)
    inicio = linhas[0]["dia"] if linhas else None
    for l in linhas:
        chave = (l["repositorio"], l["versao"], l["arquivo"])
        total = int(l["downloads"])
        # 1º dia de uma versão: o que já existia conta no dia da leitura
        novo = total - anterior.get(chave, 0)
        anterior[chave] = total
        plat = "android" if l["arquivo"].endswith(".apk") else "windows"
        # na 1ª leitura do CSV o total inclui tudo o que veio antes do histórico
        dia = "antes" if l["dia"] == inicio else l["dia"]
        diario[(dia, l["versao"], plat, l["repositorio"] == REPO_TESTE)] += max(novo, 0)
    if not versoes:  # sem a API: último total de cada arquivo no CSV, sem data
        por_versao = {}
        for (repo, versao, arquivo), total in anterior.items():
            v = por_versao.setdefault((repo, versao), {"versao": versao, "publicada": None,
                                                       "teste": repo == REPO_TESTE, "android": 0, "windows": 0})
            v["android" if arquivo.endswith(".apk") else "windows"] += total
        versoes = list(por_versao.values())
    diario = [{"dia": d, "versao": v, "plataforma": p, "teste": t, "n": n}
              for (d, v, p, t), n in sorted(diario.items())]
    return versoes, diario


# ------------------------------------------------------------------ catálogo
def catalogo():
    cantos = json.loads(baixar(f"{DADOS_SITE}/songs_seed.json"))
    textos = json.loads(baixar(f"{DADOS_SITE}/textos.json")).get("textos", [])
    return (
        [{"id": c["id"], "num": c.get("label") or str(c.get("num", "")), "titulo": c["title"],
          "tom": c.get("key", ""), "tempos": c.get("tempos", []), "video": bool(c.get("video"))}
         for c in cantos],
        {t["id"]: t["title"] for t in textos if "id" in t},
    )


# ------------------------------------------------------------------ supabase
def supabase():
    url, chave = os.environ.get("SUPABASE_URL"), os.environ.get("SUPABASE_SERVICE_KEY")
    if not url or not chave:
        return None
    corpo = baixar(url.rstrip("/") + "/rest/v1/rpc/painel_dados", dados=b"{}", cabecalhos={
        "apikey": chave, "Authorization": "Bearer " + chave, "Content-Type": "application/json"})
    return json.loads(corpo)


def tratar_supabase(sb, titulos_conhecidos):
    """Filtro de privacidade final (o tempo litúrgico é calculado no painel)."""
    # o "canto" do problema pode ser um canto que a pessoa escreveu:
    # só fica o título se ele existir no livro
    for p in sb["problemas"]:
        if p.get("canto") not in titulos_conhecidos:
            p["canto"] = None
    # alvo de um canto adicionado pela pessoa (id >= 1.000.000) vira só "adicionado"
    for e in sb["uso_evento"]:
        alvo = e.get("alvo") or ""
        if alvo.startswith("s:") and alvo[2:].isdigit() and int(alvo[2:]) >= 1_000_000:
            e["alvo"] = "s:adicionado"
    # o RPC já agrega; garante que nada inesperado foi junto
    permitido = {"gerado", "hoje", "uso_dia", "uso_semana", "uso_mes", "uso_janela", "uso_versao",
                 "uso_evento", "contas_dia", "contas", "listas", "listas_mes", "listas_por_conta",
                 "contas_com_lista", "contas_adicionaram", "itens", "adicionados", "equipes", "problemas", "site"}
    return {k: v for k, v in sb.items() if k in permitido}


def main():
    versoes, diario = downloads()
    cantos, textos = catalogo()
    sb = supabase()
    if sb is not None:
        titulos = {c["titulo"] for c in cantos} | set(textos.values())
        sb = tratar_supabase(sb, titulos)
    saida = {
        "atualizado": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "downloads": {"versoes": versoes, "diario": diario},
        "cantos": cantos,
        "textos": textos,
        "supabase": sb,
    }
    with open(SAIDA, "w", encoding="utf-8") as f:
        json.dump(saida, f, ensure_ascii=False, separators=(",", ":"), default=str)
    print(f"{SAIDA}: {len(cantos)} cantos, {len(versoes)} versões, "
          f"Supabase {'ok' if sb is not None else 'sem chave (só dados públicos)'}")


if __name__ == "__main__":
    main()
