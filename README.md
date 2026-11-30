# Biblioteca SES-DF

Ferramenta de consulta e análise do acervo técnico e normativo da saúde pública do DF, transcrito no repositório [`doc-governanca-ses-df`](https://github.com/victorarimatea/doc-governanca-ses-df).

**Versão:** 1.0 (etapa E1) — 2026-11-30
**Mantenedor:** victorarimatea

A página é publicada no Claude, com o acervo embutido (caminho A do descritivo da ferramenta). O descritivo completo — visão, jornadas, requisitos, arquitetura, escopo, critérios de aceite e plano — está na página "Biblioteca SES-DF — Descritivo da ferramenta (P-20)".

## Estrutura

| Pasta | Conteúdo |
|---|---|
| `gerador/gerar.py` | Lê o repositório do acervo e gera os arquivos da página: catálogo (`meta.json`), documentos em partes (`d/<n>/<parte>.html`), sumário e artigos de cada documento (`d/<n>/toc.json`) e figuras (`a/<n>/`) |
| `pagina/index.html` | A página, no Padrão das ferramentas HTML |

## Gerar

```
python3 gerador/gerar.py <pasta do acervo> <pasta de saída>
```

Dependências: `markdown`, `pyyaml`.

## Etapas da versão 1

| Etapa | Entrega | Situação |
|---|---|---|
| E1 | Catálogo e leitor com os 173 documentos | Publicada em 30/11/2026 |
| E2 | Busca no texto integral e pergunta ao Claude | — |
| E3 | Filtros e página do tema | — |
| E4 | Anotações, exportação, copiar com referência, baixar | — |
| E5 | Leitores convidados e aceite final | — |
