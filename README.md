# Dados gerados da Biblioteca — não editar

Ramo de dados da página leve (decisões D029 e D030 do painel da Biblioteca). Tudo aqui é gerado por
`gerador/gerar_leve.py` do ramo `main` a partir do acervo `victorarimatea/doc-governanca-ses-df`
e lido pela página sob demanda, pelo conector do GitHub do leitor. Nenhum arquivo passa de 1 MB.

- `leve/catalogo.json`: fichas dos documentos, commit do acervo usado, fatias do índice e dos mapas.
- `leve/indice/f<N>.json`: termo normalizado → ids globais de dispositivo, codificados por diferença.
- `leve/diretrizes.md`: diretrizes de leitura normativa do agente (cópia de `agente/DIRETRIZES.md`, versão aprovada).
- `leve/mapas/m<N>.json`: por documento, dispositivos `[rótulo, arquivo, início, fim]` (posições UTF-16).

Geração atual: acervo `6083449daa9ecb73d0b73229042c7aa435566a1d`, gerador `ea8acdf4762ef06d91f9267108a647baba12a5d6`.
