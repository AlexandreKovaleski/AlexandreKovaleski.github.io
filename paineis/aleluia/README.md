# Painel de uso do Aleluia!

Painel do app **Aleluia!** (livro de cantos da Arquidiocese de Passo Fundo):
downloads, aparelhos ativos, cantos mais escolhidos por tempo litúrgico, tons,
listas, equipes, visitas ao site e problemas relatados.

```
Supabase (Postgres) ──► painel_dados()  ─┐
GitHub Releases + downloads.csv  ────────┼─► gerar_dados.py ─► dados.json ─► index.html
catálogo de cantos do site  ─────────────┘   (GitHub Actions, diário)        (GitHub Pages)
```

| Arquivo | O que faz |
|---|---|
| `pipeline/painel_dados.sql` | Função no Supabase que devolve só agregados. Só a `service_role` executa. |
| `pipeline/gerar_dados.py` | Junta Supabase, downloads e catálogo; aplica os filtros de privacidade; grava `dados.json`. Só biblioteca padrão. |
| `../../.github/workflows/painel-aleluia.yml` | Roda o script todo dia às 6h30 (Brasília) e publica o JSON se mudou. |
| `index.html` | O painel: HTML estático + Chart.js, filtros e comparações no navegador. |

## Ligar o Supabase (uma vez)

1. Supabase → SQL Editor: colar e rodar `pipeline/painel_dados.sql`.
2. GitHub → este repositório → Settings → Secrets and variables → Actions →
   New repository secret: `SUPABASE_SERVICE_KEY` = a chave **service_role**
   (Supabase → Project Settings → API Keys).
3. Actions → "Painel Aleluia" → Run workflow.

A chave fica só nos Secrets: nunca no código nem no `dados.json`.

## Privacidade

O `dados.json` é público. Ele só tem contagens: nada de e-mail, nome, código de
aparelho, nome de lista, título de canto escrito pela pessoa nem texto de
problema relatado. Títulos de problemas só aparecem quando são de um canto do livro.

## Testar localmente

```
python3 pipeline/gerar_dados.py            # sem chave: só dados públicos
python3 -m http.server                     # na raiz do repositório
# abrir http://localhost:8000/paineis/aleluia/
```
