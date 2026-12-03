---
name: "skill-transcricao-documental"
description: "Converte documentos PDF em arquivos Markdown estruturados, auditáveis e reutilizáveis, seguindo o padrão oficial de transcrição documental do ecossistema DTD/SETIS/SES-DF. Use sempre que for pedida a transcrição de um documento para arquivamento em Markdown."
---

# SKILL.md — skill-transcricao-documental

**Repositório:** skill-transcricao-documental
**Tipo:** S (Skill)
**Versão:** v1.16 — 2026-12-03
**Ecossistema:** DTD/SETIS/SES-DF — github.com/victorarimatea
**Mantenedor:** Victor Leonardo Arimatea Queiroz — Diretor Executivo do Centro Integrado de Comando em Saúde (CICS) da SES-DF

---

## Descrição

Esta skill converte documentos PDF em arquivos Markdown estruturados, auditáveis e reutilizáveis, seguindo o padrão oficial de transcrição documental do ecossistema DTD/SETIS/SES-DF.

Use esta skill sempre que Victor — ou qualquer operador do ecossistema — solicitar a transcrição de um documento para arquivamento em Markdown. Gatilhos típicos: "transcrever", "converter o PDF", "arquivar em markdown", "processar o documento", "próximo documento da fila", "Fase 1", "Fase 2", ou quando um arquivo PDF for mencionado no contexto de produção documental.

---

## Instruções de Execução

Ao ser ativada, esta skill conduz o processo completo de transcrição. Siga exatamente a sequência abaixo.

---

### ETAPA 0 — Leitura de Contexto

Antes de qualquer ação, verifique:

1. Qual documento será transcrito (nome do arquivo PDF).
2. Se há uma fila ativa (consulte `WORKFLOW-ESPECIFICACAO.md` §9 para o próximo pendente).
3. Se é um documento nacional (Fase 1) ou referência internacional (Fase 2).
4. Para Fase 2: confirme se o par EN+PT é necessário.

---

### ETAPA 1 — Extração do PDF

Use PyMuPDF (`fitz`) via shell. O arquivo pode estar em pasta com caracteres especiais (macOS NFD encoding) — sempre copie para `/tmp/` antes de abrir:

```python
import glob, shutil, fitz

src = glob.glob('/sessions/.../mnt/REGULAMENT*/NOME_DO_ARQUIVO.pdf')[0]
shutil.copy(src, '/tmp/doc.pdf')
doc = fitz.open('/tmp/doc.pdf')
```

**Diagnóstico inicial obrigatório:**

```python
for i, page in enumerate(doc):
    blocks = page.get_text("blocks")
    text = page.get_text()
    imgs = page.get_images()
    print(f"PAGE {i+1}: blocks={len(blocks)}, chars={len(text)}, images={len(imgs)}")
    if text.strip(): print(text[:300])
```

**Mapeamento de estrutura obrigatório (documentos com tabelas):**

Antes da extração principal, classifique todas as páginas para evitar omissões silenciosas. Documentos híbridos (planos de saúde, PDI, PAS) combinam tabelas de indicadores, tabelas orçamentárias LOA e seções narrativas — cada uma exige estratégia distinta:

```python
import re

struct_map = {}
for i, page in enumerate(doc):
    pg = i + 1
    raw = page.get_text("text")
    struct_map[pg] = {
        'loa':        bool(re.search(r'PROGRAMA DE TRABALHO', raw)),
        'indicator':  bool(re.search(r'IDX|Índice de Referência|Meta (PDS|2026)', raw)),
        'narrative':  len(raw.strip()) > 300 and not re.search(r'PROGRAMA DE TRABALHO|IDX', raw),
        'empty':      len(raw.strip()) < 100,
    }
    tipos = [k for k, v in struct_map[pg].items() if v]
    print(f"Page {pg}: {tipos}")
```

**Regra crítica:** páginas `'empty': True` devem ser investigadas (podem ser imagens, tabelas OCR ou páginas de transição). Páginas que não se enquadram em nenhum tipo são sinalizadas para revisão manual — **nunca ignorar páginas não mapeadas**. Seções de narrativa entre tabelas (ex: Diretriz de abertura de Eixo) são frequentemente omitidas se não houver mapeamento explícito.

---

**Escolha o método de extração conforme a fonte:**

| Fonte / Tipo | Método |
|---|---|
| Página oficial em HTML que o shell consegue baixar (Planalto, Saúde Legis) — rota preferida | Transcrever do HTML e gerar o PDF da mesma página — ver §HTML |
| RDC da ANVISA — rota preferida: AnvisaLegis (texto compilado) | Baixar o bloco do texto do ato, transcrever do HTML e gerar o PDF do mesmo bloco — ver §HTML, item 8 |
| Resolução do CFM em PDF do portal do CFM | `page.get_text("rawdict")` caractere a caractere, com detecção de riscado — ver §HTML, item 10 |
| Lei ou decreto do Distrito Federal — rota preferida: DFLegis (Casa Civil do GDF) | Abrir a página num Chrome sem interface, transcrever do HTML montado e imprimir o PDF pelo mesmo Chrome — ver §HTML, item 7 |
| Portal Planalto.gov.br | `page.get_text("dict")` — dict-mode |
| DOU / Imprensa Nacional — fac-símile da página do diário | `page.get_text("blocks")` + reflow |
| Página da internet impressa em PDF pelo navegador (DOU no portal in.gov.br, Saúde Legis, portais de secretarias) | `page.get_text("blocks")` + reflow — ver §WEB |
| SINJ-DF — fac-símile do DODF | `page.get_text("blocks")` + reflow |
| SINJ-DF — texto compilado (página HTML impressa em PDF pelo navegador) | `page.get_text("rawdict")` caractere a caractere — ver §SINJ (impresso pelo Safari do iPhone: regras 9 a 12) |
| DODF — edição completa baixada do portal do DODF (atos que não estão no SINJ-DF nem no DFLegis, como ordens de serviço das regiões de saúde) | `page.get_text("blocks")` + reflow — ver §DODF |
| Documento técnico gerado pelo Word (plano, relatório, manual, boletim) | `page.get_text("dict")` com linhas visuais — ver §WORD |
| BVS Saúde Legis | `page.get_text("blocks")` + reflow |
| Portais internacionais (WHO, IMDRF, OECD etc.) | `page.get_text("blocks")` + reflow |
| Tabelas de indicadores (PAS, PDI, planos de saúde) | `page.get_text("blocks")` com detecção de coluna por `x0` |
| Tabelas orçamentárias LOA (programas de trabalho) | `page.get_text("text")` com parsing sequencial — ver §LOA |

**Se o arquivo for inutilizável** (zero blocos, OCR < 50 palavras, ou capa visual identificada): ative o **Protocolo §3.1** — busque o documento na fonte oficial, não prossiga sem conteúdo verificável.

---

### §LOA — Padrão de Extração para Tabelas Orçamentárias (LOA)

Aplique quando o mapeamento identificar páginas do tipo `'loa': True`. Este padrão é recorrente em planos de saúde (PAS, PDS, PDI) e documentos de programação orçamentária.

**Estrutura de cada entrada LOA (sequência linear no PDF):**
```
<nº de linha>
<código — NOME DO PROGRAMA>
R$ <valor>
[R$ <valor FCDF>]       ← opcional: segunda linha de orçamento = parcela FCDF
<código(s) de fonte>    ← ex: 100 / 138 / FCDF (linhas com apenas esses tokens)
<texto de vinculação>   ← texto corrido até o próximo número de linha
```

**Técnicas obrigatórias:**

1. **Cabeçalhos repetidos em páginas de continuação** — tabelas multi-página repetem o cabeçalho de coluna (`# / PROGRAMA DE TRABALHO / LOA 2026 + FCDF / Fonte / Vinculação`) no topo de cada página. Strip obrigatório nas páginas 2+:
```python
col_header_pat = re.compile(
    r'#\s*\n\s*PROGRAMA DE TRABALHO[\s\S]*?Vinculação da Programação\s*\n',
    re.IGNORECASE
)
text = col_header_pat.sub('\n', text, count=1)  # apenas na 1ª ocorrência por página
```

2. **Números de página vs. números de linha** — números de linha da tabela aparecem sozinhos em linhas (`\n1\n`, `\n12\n`); o número da própria página (ex: `\n36\n`) também aparece assim. Filtro: descarte o número isolado cujo valor coincide com o número da página sendo processada.

3. **Orçamento duplo (regular + FCDF)** — quando dois valores `R$ ...` aparecem consecutivos para a mesma entrada, o primeiro é orçamento regular (GDF) e o segundo é a parcela FCDF. Combinar: `R$ X (regular) + R$ Y (FCDF)`.

4. **Delimitador de rodapé** — `SUBTOTAL` na forma `\n\s*SUBTOTAL` encerra o corpo da tabela. O que vem depois (`Nota¹`, `Fonte: Lei nº...`) é rodapé, não entrada de dados.

5. **Título de Diretriz vs. narrativa** — o bloco de título (multi-linha, sem parágrafo) é separado da narrativa real por uma linha em branco. Ao extrair a narrativa, descartar o primeiro bloco (antes do primeiro `\n\s*\n`) para evitar fragmentos do título como primeiro parágrafo.

**Formato Markdown de saída para cada entrada LOA:**
```markdown
**N.** `CÓDIGO — NOME DO PROGRAMA`
- **LOA 2026 + FCDF:** R$ VALOR | **Fonte:** 100, 138
- **Vinculação:** TEXTO DE VINCULAÇÃO
```

---

### §SINJ — Texto Compilado do SINJ-DF Impresso em PDF

Aplique quando o PDF for a página de uma norma no SINJ-DF salva pelo navegador ("Imprimir → Salvar como PDF"). É a fonte preferida para normas distritais, porque traz a redação vigente com as alterações anotadas. Validado em 13/10/2026 em 15 normas (portarias SES/DF, decretos distritais e o Regimento Interno da SES-DF, com 313 páginas), com zero palavra faltando ou sobrando na conferência.

**Como reconhecer:**
- logotipo "SINJ-DF" no canto superior esquerdo da página 1 (imagem de interface, não transcrever);
- rodapé de impressão em todas as páginas: `dd/mm/aaaa, hh:mm`, nome curto da norma (`Portaria 386 de 27/07/2017`), URL (às vezes truncada) e `n/N`;
- linhas de topo "Legislação correlata - …" e "Exibir mais...";
- frase final "Este texto não substitui o publicado no DODF nº …, seção …, de dd/mm/aaaa p. N, col. N".

**Regras:**

1. **Metadados vêm do próprio PDF.** Extraia número, data, página e coluna do DODF da frase "Este texto não substitui…" antes de removê-la do corpo. A URL do rodapé pode vir truncada (`….h`, `….ht`); nesse caso, use o endereço completo da norma no SINJ ou a ficha (`DetalhesDeNorma.aspx?id_norma=…`).
2. **Redação revogada ou alterada aparece tachada.** O SINJ desenha um traço horizontal fino (retângulo preenchido com altura < 2 pt) sobre o texto antigo e logo depois mostra a redação nova, seguida de "(Artigo Alterado(a) pelo(a) …)" ou similar. Detecte o traço caractere a caractere e marque o trecho com `~~ ~~`. Não confunda com o sublinhado de link: ele é azul e fica na linha de base, não no meio da letra.
3. **Hífen no fim da linha é hífen real.** O navegador não hifeniza: `ensino-` + `aprendizagem` vira `ensino-aprendizagem`, sem apagar o hífen. Isso é o oposto do DODF e do DOU, cuja hifenização tipográfica deve ser desfeita ("LE-GISLATIVA" → "LEGISLATIVA").
4. **Tabelas.** Os sublinhados de link e os traços de tachado confundem `find_tables()`, que passa a ver linhas de grade inexistentes. Por isso, primeiro colete os traços de tachado. Depois apague da página as linhas finas não cinzentas, preservando as bordas cinzentas da tabela, e só então detecte a grade. Atribua cada linha de texto a uma única célula, a de maior sobreposição, para não duplicar conteúdo. Células mescladas ficam vazias nas linhas seguintes.
5. **Anexos em imagem.** Grades e quadros às vezes são imagens, sem texto extraível (ex.: Anexos I a III da Portaria SES/DF nº 536/2018). Renderize em 200 dpi, transcreva por OCR ou leitura visual e marque o trecho com `> [Tabela em imagem na página N do PDF — transcrita por leitura visual]`. Nesse caso, o status é "Conversão Revisada".
6. **Redação antiga sem tachado.** Às vezes o SINJ mostra as duas redações de um dispositivo sem tachar a antiga (ex.: Portaria SES/DF nº 473/2023, arts. 5º e 7º). Detecte o par "mesmo dispositivo duas vezes, o segundo com nota de alteração" e registre-o nas Observações, sem alterar o texto.
7. **Continuação entre páginas.** Junte o primeiro parágrafo de uma página ao último da anterior quando este não terminar em pontuação final e o novo começar por minúscula ou "(".
8. **"Legislação correlata"** sai do corpo e é citada nas Observações; não é parte da norma.

**PDF salvo pelo Safari do iPhone.** O SINJ-DF não abre no computador do Victor (o certificado não confere com o endereço), mas abre no Safari do iPhone; por isso as portarias da SES-DF costumam chegar impressas pelo celular. Nesse caso, valem as regras 1 a 8 e mais estas. Validado em 29/11/2026 nas Portarias SES-DF nº 632/2025, 188/2026 e 1.321/2018 e na Deliberação CGSES-DF nº 33/2021, sem diferença na conferência.

9. **Rodapé de impressão diferente.** Cada página termina com o endereço da norma, a data e a hora e "Página N de M". Retire as três linhas por padrão (`^https?://`, `^\d{2}/\d{2}/\d{4},? \d{2}:\d{2}`, `^Página \d+ de \d+$`) e registre a data e a hora nas Observações como momento da impressão.
10. **Parágrafo pelo espaço entre linhas.** O Safari não recua a primeira linha. Abra parágrafo novo quando o espaço entre o fim de uma linha e o começo da seguinte passar de 6 pt; o tachado continua sendo o traço preto fino detectado caractere a caractere (regra 2).
11. **Quebra de página.** A primeira linha da página abre parágrafo novo quando começa por dispositivo (`Art.`, `§`, `Parágrafo único`, inciso romano, alínea), `ANEXO`, `CAPÍTULO` ou `Seção`, ou quando a última linha da página anterior termina em `.`, `;` ou `:`, ou em `)` e a nova linha não começa por minúscula. Linha que termina em " -" (sigla ou trecho que continua) segue na linha seguinte, com espaço. Nos demais casos, a linha continua o parágrafo anterior. Exemplos que a regra resolve: "; e" seguido da alínea seguinte; "Secretaria de Estado de Saúde -" seguido da sigla na página nova.
12. **Rótulos colados ao nome.** No iPhone, "CAPÍTULO I", "Seção II" e "ANEXO III" vêm colados ao nome, sem separação. Separe-os com travessão no título (D11): `#### CAPÍTULO I — DAS DISPOSIÇÕES GERAIS`.

**Núcleo do código (detecção de tachado e limpeza para tabelas):**

```python
import pymupdf as fz

def tracos(page):                       # traços horizontais finos
    out = []
    for d in page.get_drawings():
        for it in d['items']:
            if it[0] == 're' and it[1].height < 2 and it[1].width > 2:
                r = it[1]; out.append((r.x0, r.x1, (r.y0 + r.y1) / 2))
            elif it[0] == 'l' and abs(it[1].y - it[2].y) < 1:
                out.append((min(it[1].x, it[2].x), max(it[1].x, it[2].x), (it[1].y + it[2].y) / 2))
    return out

def tachado(bbox, segs):                # traço passa no meio do caractere
    x0, y0, x1, y1 = bbox; h = y1 - y0; cx = (x0 + x1) / 2
    return any(a - .5 <= cx <= b + .5 and y0 + .30*h <= y <= y0 + .78*h for a, b, y in segs)

def limpar_para_tabelas(page):          # depois de extrair texto e traços
    for d in page.get_drawings():
        f = d.get('fill'); cinza = f and abs(f[0]-f[1]) < .01 and abs(f[1]-f[2]) < .01 and .2 < f[0] < .9
        for it in d['items']:
            if it[0] == 're' and it[1].height < 2 and not cinza:
                page.add_redact_annot(fz.Rect(it[1]) + (0, -.2, 0, .2))
    page.apply_redactions(images=fz.PDF_REDACT_IMAGE_NONE,
                          graphics=fz.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED,
                          text=fz.PDF_REDACT_TEXT_NONE)
    return page.find_tables().tables
```

Use `page.get_text("rawdict")` para ter a caixa de cada caractere e montar as marcas `~~` por trechos contíguos. Ao final, una marcas adjacentes (`~~a~~ ~~b~~` → `~~a b~~`).

---

### §WEB — Página da Internet Impressa em PDF pelo Navegador

Aplique quando o PDF for uma página de portal salva pelo navegador ("Imprimir → Salvar como PDF"), e não o fac-símile do diário oficial. É hoje o jeito mais comum de obter normas federais: a página da norma no portal da Imprensa Nacional (in.gov.br), o texto do Saúde Legis publicado em PDF pelo Ministério da Saúde, cópias guardadas por secretarias. O SINJ-DF é um caso particular, com regras próprias de tachado no §SINJ. Validado em 25/10/2026 na Portaria de Consolidação SAES/MS nº 1/2022 (página do DOU, 315 páginas, 137.490 palavras) e na Resolução de Consolidação CIT nº 1/2021 (Saúde Legis, 58 páginas, 38.055 palavras), as duas sem nenhuma palavra faltando ou sobrando.

**Como reconhecer:**
- metadados do PDF com `creator` de navegador (`Mozilla/5.0 … Chrome/…` ou `… Edg/…`) e `producer` `Skia/PDF`;
- cabeçalho ou rodapé de impressão em todas as páginas: data e hora (`31/03/2022 15:19`), título da página (no DOU, terminado em `- DOU - Imprensa Nacional`), endereço e numeração `n/N`;
- no DOU, a primeira página traz `DIÁRIO OFICIAL DA UNIÃO`, `Publicado em:`, `Edição:`, `Seção:`, `Página:` e `Órgão:`; a última, `Este conteúdo não substitui o publicado na versão certificada.`;
- no Saúde Legis, `ADVERTÊNCIA` e `Este texto não substitui o publicado no Diário Oficial da União` no topo e `Saúde Legis - Sistema de Legislação da Saúde` no fim, às vezes com letras trocadas por falha de fonte do arquivo ("nεo", "Saεde") — filtre a linha como aparece no PDF.

**Regras:**

1. **Hífen no fim da linha é hífen real.** O navegador não divide palavras; mantenha o hífen e junte as linhas sem espaço ("pós-" + "operatório" → "pós-operatório"). É o oposto do fac-símile do DOU e do DODF.
2. **Cabeçalho e rodapé de impressão saem do corpo**, linha a linha, por igualdade exata (título e endereço da página) e por padrão (`^\d{2}/\d{2}/\d{4},? \d{2}:\d{2}$`, `^\d{1,4}/\d{1,4}$`).
3. **Metadados de publicação vão para a ficha.** Os dados do DOU da primeira página (data, edição, seção, página, órgão) saem do corpo e entram na Ficha Técnica e no `data_publicacao`.
4. **A data de impressão é a data do texto.** A página mostra a redação do dia em que foi impressa (data do cabeçalho ou `creationDate` do PDF). Registre-a nas Observações e no `status_documental`; alterações posteriores ficam como pendência, salvo se a página for texto compilado com notas de alteração.
5. **Tabelas quebradas entre páginas** ficam como uma tabela por página. Na continuação, a primeira linha pode ter células que o detector deixa vazias: as palavras que caem dentro da tabela e fora de qualquer célula voltam para a célula da mesma linha e da mesma coluna (colunas tiradas da linha mais completa da tabela). A conferência palavra a palavra mostra quando isso acontece.
6. **Remissão não é artigo novo.** Linha que começa por `Art. N,` (ou `Art. N e`, `Art. N do`) continuando uma remissão ("conforme Art. 394, § 3º.") volta ao parágrafo anterior.
7. **Títulos de anexo quebrados.** Em consolidações, a continuação do título em caixa alta costuma vir junto com "(Origem: …)" na linha seguinte; reúna-a ao título.
8. **Anexos em imagem** seguem a regra 5 do §SINJ (leitura visual, marcação e status "Conversão Revisada").

---

### §HTML — Transcrição a Partir da Página Oficial em HTML

Aplique quando a norma tiver página oficial em HTML que o shell consegue baixar (Planalto, Saúde Legis e outros portais). É a rota preferida para essas fontes, porque o HTML traz a estrutura e o texto riscado sem depender da leitura do PDF. Validada em 29/11/2026 em 10 normas da Onda 1 do roadmap (CF, Leis 8.080 e 8.142, LC 141, Portarias de Consolidação GM/MS 2 a 6/2017 e Portaria GM/MS 9.262/2025; até 940 mil palavras e 1.612 páginas), com diferença zero em seis e diferenças residuais explicadas nas demais.

**1. Baixar e preparar o HTML**
- O Planalto exige `curl --http1.1`; se o `curl` esgotar o tempo, baixe pelo Chrome sem interface (Playwright, como no item 7). Guarde a data e a hora do download: é a data do texto.
- **Codificação:** tente ler a página como UTF-8 antes do conjunto declarado (há páginas em UTF-8 declaradas ISO-8859-1, como a da Lei nº 13.989/2020). Quando a página for mesmo de 8 bits e se declarar ISO-8859-1, leia como Windows-1252: os bytes 0x80 a 0x9F são aspas curvas, travessões e reticências, não caracteres de controle (no Saúde Legis, 0x91 e 0x92 são as aspas simples ‘ ’).
- Limpe o HTML antes de gerar o PDF: retire `<script>`, retire o sumário retrátil do Saúde Legis (`div.tgl`, "+ SUMÁRIO", oculto na página) e declare `<meta charset="utf-8">`.
- Nunca contorne erro de certificado (ex.: SINJ-DF). Nesse caso, a fonte é baixada pelo usuário e segue o §SINJ.

**2. Gerar o PDF da mesma página**
- Use WeasyPrint (`pip install --user weasyprint`) com a folha de estilo abaixo, sem cabeçalho nem rodapé de impressão. O PDF fica com o mesmo radical do `.md` na `00-entrada`.
- **Tabelas largas em página horizontal.** Antes de gerar, marque as tabelas pelo número de colunas da linha mais larga: classe `largo` a partir de 7 colunas (baixe para 5 se a conferência mostrar texto cortado) e `muitolargo` a partir de 15. Não use `overflow-wrap:anywhere` nem `table-layout:fixed`: quebram palavras e estragam a conferência.

```css
@page { size: A4; margin: 12mm 10mm; }
@page largo { size: A4 landscape; margin: 10mm 8mm; }
table { max-width: 100% !important; font-size: 7.5pt; }
img { max-width: 100%; height: auto; }
html, body, #corpo, div, p, span, blockquote { max-width: 100% !important; box-sizing: border-box; }
#corpo, body { width: auto !important; margin-left: 0 !important; margin-right: 0 !important; }
table.largo { page: largo; }
table.largo, table.largo * { font-size: 6pt !important; }
table.largo td, table.largo th { width: auto !important; }
table.muitolargo { page: largo; }
table.muitolargo, table.muitolargo * { font-size: 4pt !important; line-height: 1.1 !important; }
table.muitolargo td, table.muitolargo th { padding: 0 1px; }
```

- **Páginas muito extensas: gerar em partes.** Quando uma geração não cabe no limite de tempo de uma chamada (no shell do computador do Victor, 180 s por chamada, e processos em segundo plano são encerrados no fim dela), divida o maior contêiner da página em unidades, abrindo recursivamente qualquer elemento acima de ~300 kB (inclusive tabelas). Gere cada parte numa chamada, com o mesmo `<head>` e a mesma folha de estilo, retirando das partes seguintes à primeira o topo do portal (advertência, logotipo, legenda). Junte as partes com PyMuPDF (`insert_pdf`) e confira o total de páginas e o texto. Uma geração por chamada.

**3. Converter o HTML em Markdown**
- Percorra o documento inteiro, e não só o `<body>`: páginas antigas do Planalto têm conteúdo fora dele. Ignore Doctype e comentários e normalize o texto em NFC.
- Retire o topo e o fim do portal: no Planalto, o quadro com "Presidência da República" e "Casa Civil" ou "Secretaria-Geral" (páginas de 2014 a 2022), o brasão e os controles "Não remover", "Down", "Up", "Texto para impressão"; no Saúde Legis, as linhas "ADVERTÊNCIA", "Este texto não substitui o publicado no Diário Oficial da União" e "Saúde Legis - Sistema de Legislação da Saúde".
- Texto dentro de `<strike>`, `<s>` ou `<del>` vai entre `~~ ~~` (D9), unindo trechos riscados vizinhos. `<br>` vira quebra de linha. Itens de `<ol>` recebem "N. ", respeitando o atributo `start`.
- Títulos pela D11: TÍTULO, LIVRO e ANEXO com `###`, CAPÍTULO com `####`, Seção com `#####`. Linha só com o rótulo é reunida à linha seguinte com " — ". Quando houver uma anotação entre o rótulo e o nome ("CAPÍTULO IX" / "(Redação dada pela …)" / nome), reúna como "CAPÍTULO IX (Redação dada pela …) — NOME".
- Tabelas em Markdown: células mescladas (`colspan`) repetem a coluna vazia, vários parágrafos na mesma célula ficam unidos por ` <br> `, `|` é escapado e tabela de uma linha só vira parágrafo.
- Imagens: `> [Imagem identificada — arquivo NOME; conteúdo em imagem não transcrito nesta versão]` até a leitura visual (regra 5 do §SINJ). O brasão do topo é citado nas Observações, sem marcador no corpo.
- **Tabelas malformadas.** Quando uma tabela abre e não fecha, ou contém parágrafos, `div`s e outras tabelas fora das células, transcreva esse conteúdo como blocos normais, na ordem em que o navegador o mostra (o navegador o desloca para fora da tabela). Sem esse tratamento, partes inteiras do documento somem (caso da PRC GM/MS nº 5/2017, com uma tabela aberta que contém o restante do texto).
- Não use marcadores de página (D10): a paginação do PDF gerado não é oficial.

**4. Conferir**
Compare palavra a palavra o texto do PDF gerado com o Markdown, em minúsculas (o CSS do portal põe títulos em caixa alta) e em NFC, sem o topo e o fim do portal. Diferenças residuais conhecidas, que vêm do gerador de PDF e são explicadas nas Observações:
- números de lista que o WeasyPrint reinicia em 1, ignorando `start`;
- cabeçalho de tabela repetido no alto das páginas de continuação;
- cadeias muito longas (linhas de sublinhado, códigos) quebradas no fim da linha.

**5. Observações da Conversão** (redação padrão):
- **Fonte:** página oficial da norma no portal X (endereço), baixada em dd/mm/aaaa, às hh:mm. O PDF guardado na pasta `00-entrada` foi gerado a partir dessa mesma página (HTML convertido em PDF com WeasyPrint, sem cabeçalho nem rodapé de impressão); não é o fac-símile do Diário Oficial.
- **Método:** transcrição feita do código HTML da página, mesma fonte do PDF; texto riscado com `~~ ~~` (D9); títulos pela D11; sem marcadores de página.
- Depois: o que saiu do corpo, o texto compilado (trechos riscados e a alteração mais recente anotada), as tabelas, as imagens e o resultado da conferência, com as diferenças residuais explicadas.

**6. Ficha e front matter:** `fonte_externa` é o endereço da página; o número de páginas é o do PDF gerado; `status_documental` traz a data do download e a alteração mais recente anotada no texto. Datas estranhas na fonte (ex.: nota de alteração com data posterior à consulta) são mantidas e registradas, nunca corrigidas.

**7. Páginas montadas pelo navegador — DFLegis**

O DFLegis (https://dflegis.df.gov.br), portal de legislação da Casa Civil do GDF, é a fonte preferida para **leis e decretos do Distrito Federal**: traz o texto compilado e abre do shell do computador do Victor, ao contrário do SINJ-DF, cujo certificado não confere com o endereço (o SINJ-DF abre no Safari do iPhone e segue o §SINJ). O DFLegis não traz as portarias da SES-DF; essas vêm do SINJ-DF. Validado em 29/11/2026 em 13 leis e decretos distritais da Onda 2, sem diferença na conferência.

- **Encontrar a norma:** `https://dflegis.df.gov.br/ato.php?tipo=busca-exata&ds_titulo=<TÍTULO>` abre direto a página do ato. Use o título completo com a data (`LEI Nº 4.990, DE 12 DE DEZEMBRO DE 2012`): só com o número, a busca pode devolver outro ato de mesmo número. Confira o título da página antes de seguir. O endereço permanente é `ato.php?p=<slug>`, presente na página.
- **O texto compilado é montado por código da página.** O HTML baixado com `curl` não traz os riscados nem as notas de alteração: o portal os aplica depois do carregamento. Abra a página num Chrome sem interface (Playwright: `pip install --user playwright` e `python3 -m playwright install chromium`; no Linux ARM do computador do Victor faltou só a `libXdamage.so.1`, obtida com `apt-get download libxdamage1`, extraída com `dpkg -x` e apontada por `LD_LIBRARY_PATH`). Espere `networkidle` e mais 2 s, salve `page.content()` como fonte da transcrição e imprima o PDF com `page.pdf(format='A4')` a partir da mesma página.
- **Estrutura do HTML montado:** o corpo fica em `.areaConteudoAnalise`, e o título do ato em `.titulo-do-ato`. Cada dispositivo é um `div` com classe `tpN` e o tipo em outra classe (`Ementa`, `Preâmbulo`, `Artigo`, `Parágrafo`, `Inciso`, `Alínea`, `Capítulo`, `Seção`, `Subseção`, `Descrição`, `Modificador`, `Vinculado`, `Data`, `Fecho`, `Assinante`). O texto está nos `div.p` filhos diretos; os subordinados, em `div.grupo`. Um dispositivo alterado tem dois `div.p`: a redação anterior dentro de `<del>` e a nova com o link "(… alterado(a) pelo(a) …)". Um ato revogado inteiro tem cada `div.p` dentro de `<del class="atoCancelado">` e a nota de revogação num `div.text-center` no topo de `.areaConteudoAnalise`. Os rótulos de `Capítulo`, `Seção` e `Subseção` se juntam à `Descrição` seguinte com travessão (D11).
- **Sai do corpo:** "Versão Digital", o cabeçalho "GOVERNO DO DISTRITO FEDERAL / CASA CIVIL", os botões e a frase "Este texto não substitui o publicado no Diário Oficial do Distrito Federal." (inserida por CSS). A lista "Legislação Correlata" do fim da página vai para as Observações (regra 8 do §SINJ).
- **Publicação e situação:** a página do ato não informa o DODF. Abra a ficha (`ato.php?tipo=ficha&p=<slug>`, também pelo Chrome sem interface) e tire dela "DATA DE PUBLICAÇÃO", "FONTE" (`DODF 075 - Seção I`), "SITUAÇÃO" e a lista "ALTERAÇÃO". Se a ficha e a página divergirem (ex.: ficha "Sem revogação expressa" e página com nota de revogação), registre as duas nas Observações e use a da página no `status_documental`. Título com "(*)" indica republicação: a data da ficha é a da republicação.
- **PDF impresso pelo Safari do iPhone:** se o Victor enviar a página do DFLegis salva no celular, o texto em negrito vem desenhado quatro vezes com pequeno deslocamento. Elimine as cópias caractere a caractere (mesmo caractere na mesma linha a menos de 1,6 pt), extraia com `TEXT_MEDIABOX_CLIP` desligado (as linhas longas passam da borda) e confira linha a linha contra a linha completa do PDF.
- **Conferência de vigência pelo DFLegis:** para uma norma transcrita do SINJ-DF, compare as notas "(… alterado(a) pelo(a) DECRETO Nº …)" da página e a lista "ALTERAÇÃO" da ficha com as notas da transcrição (o SINJ-DF escreve "Decreto 47780 de 07/10/2025"; compare pelo número). Se o ato mais recente for o mesmo, a transcrição está em dia.
- **Observações (redação padrão da fonte):** "página da norma no DFLegis, portal de legislação da Casa Civil do Governo do Distrito Federal (endereço), aberta em dd/mm/aaaa, às hh:mm, num navegador Chrome sem interface. O DFLegis monta o texto compilado no navegador; por isso, a página foi transcrita do HTML já montado, e o PDF guardado na pasta `00-entrada` foi impresso pelo próprio Chrome a partir dessa mesma página."

---

**8. AnvisaLegis — RDCs da ANVISA**

A AnvisaLegis (https://anvisalegis.datalegis.net) é a fonte preferida das RDCs: traz o texto compilado, com as notas "(Redação dada pela …)", "(Incluído pela …)" e "(Revogado pela …)" e o texto antigo riscado. Validada em 29/11/2026 nas 16 RDCs do acervo.

- **Endereço:** `ActionDatalegis.php?acao=abrirTextoAto&tipo=RDC&numeroAto=000000NN&seqAto=000&valorAno=AAAA&orgao=RDC/DC/ANVISA/MS&cod_menu=9434&cod_modulo=310&pesquisa=true`. Se a página disser que o texto está "sendo processado", procure o ato na busca de normas do portal: o texto compilado pode estar em `seqAto=002` (caso das RDC nº 50/2002 e 307/2002).
- **Leitura:** a página é Windows-1252. O texto fica em `div.ato`; a situação ("Vigente", "Vigente com Alterações", "Revogado", "Alterador") em `.tab_menor .ico-situacao`. Retire os links "Redações Anteriores" (abrem a redação antiga em outra janela), o aviso "Este texto não substitui a Publicação Oficial." e os links `javascript:`. A linha "PUB D.O.U., dd/mm/aaaa - Seção 1" (e "REP., …" na republicação) fica no corpo e dá a data de publicação.
- **PDF:** gere só do bloco do texto do ato, sem o menu do portal.

**9. Saúde Legis: compilado ou não**

As Portarias de Consolidação no Saúde Legis são texto compilado (riscados e notas datadas); a mesma página é a fonte da versão atual. Já a página da Resolução de Consolidação CIT nº 1/2021 e a de portarias comuns trazem o texto original, sem notas. Nesses casos, procure os atos que "Altera a Resolução/Portaria …" (Saúde Legis, Conass, DOU), registre-os nas Observações e no `status_documental` ("Vigente com alterações — texto original …") e transcreva cada ato alterador à parte. Não monte a compilação à mão.

**10. PDFs de resoluções do CFM**

O portal do CFM só oferece PDF. Extraia caractere a caractere (`rawdict`), marque o riscado pelo traço que passa no meio da letra (como no §SINJ) e retire o rodapé do CFM ("SGAS 915 …", "CEP 70.200-760 |", "Bairro: Asa Sul") e o cabeçalho "CONSELHO FEDERAL DE MEDICINA" no alto da página. Linhas de assinatura: nome seguido de "Presidente", "Secretário-Geral", "Relator(a)", "Conselheiro(a)-relator(a)" (inclusive "de vistas") ou "Corregedor". Novo parágrafo pelo recuo só quando a linha anterior for curta (no texto justificado com recuo pendente dos anexos, o recuo sozinho não abre parágrafo). EXPOSIÇÃO DE MOTIVOS e ANEXO com `###`; REFERÊNCIAS com `####`.

---

### §DODF — Edição Completa do Diário Oficial do Distrito Federal

Aplique quando o ato não estiver no SINJ-DF nem no DFLegis (ordens de serviço de superintendências e hospitais, anexos que o SINJ-DF só traz como link quebrado) ou quando for preciso conferir o texto publicado. Validado em 29/11/2026 nas Ordens de Serviço SRSSU nº 956/2020 e SRSNO nº 147 e 148/2020 (NIR do HRG, HRS e HRPL) e na conferência do Anexo III.A da Portaria SES/DF nº 386/2017, sem diferença na conferência.

1. **Endereço da edição completa:** `https://dodf.df.gov.br/index/visualizar-arquivo/?pasta=AAAA|MM_Mês|DODF%20NNN%20DD-MM-AAAA|&arquivo=DODF%20NNN%20DD-MM-AAAA%20INTEGRA.pdf`, com o mês por extenso em português (ex.: `07_Julho`) e espaços como `%20`. O portal abre do shell do computador do Victor.
2. **Número da edição:** a numeração é corrida nos dias úteis do ano; edições extras e suplementos têm arquivo próprio. Sem o número exato, estime-o a partir de uma data conhecida contando os dias úteis, baixe as edições vizinhas e confira o número e a data na primeira página.
3. **Achar o ato:** procure o número do ato e o nome da unidade nas edições baixadas (`page.search_for()` ou o texto de cada página) e anote página e coluna. Peça ao Victor aprovação antes de baixar, informando quantas edições e o tamanho.
4. **Extração:** é fac-símile do diário, em colunas. Use `get_text("blocks")` só na área da coluna do ato, siga a ordem das colunas e desfaça a hifenização tipográfica ("LE-GISLATIVA" → "LEGISLATIVA"), ao contrário do §SINJ e do §WEB.
5. **Arquivo e metadados:** guarde a edição inteira na `00-entrada` com o nome da ETAPA 6 (ex.: `DODF-GDF-148-2017-INTEGRA-2017-08-03.pdf`) e cite número, data, seção, página e coluna na Ficha Técnica e nas Observações. Um arquivo da edição serve a todos os atos dela.

---

### §WORD — Documento Técnico Gerado pelo Word

Aplique a planos, relatórios, manuais e boletins exportados do Word para PDF (`creator` `Microsoft® Word …`), sem força normativa, com texto justificado, figuras, gráficos e tabelas. Validado em 29/11/2026 no Plano de Ação Regional da RUE do DF de 2018 (119 páginas, 29.185 palavras, 35 tabelas e quadros), com todas as palavras presentes exceto as escalas dos eixos dos gráficos. Itens 11 a 15 validados na PAS SES-DF 2026 (88 páginas; 22 tabelas de Objetivos Estratégicos com 82 indicadores, 194 ações e 588 atividades; 104 linhas de Programas de Trabalho), sem palavra do PDF faltando.

1. **Linhas visuais.** No texto justificado, o PyMuPDF devolve as palavras de uma linha como linhas separadas. Junte os trechos pela posição vertical (mesma base, a menos de 3 pt) e ordene por `x0` antes de qualquer outra regra.
2. **Parágrafo e título.** A margem de cada página é o menor `x0` das linhas de corpo. Abra parágrafo novo no recuo da primeira linha (`x0` acima da margem + 10 pt), em linha que começa por marcador ("•", "●", "- ", "a)", "1)", inciso romano), em linha curta toda em maiúsculas sem pontuação final ("OBJETIVOS"), em "*Fonte" e na troca para fonte menor; nos outros casos, junte. Hífen colado no fim da linha é hífen real ("destaca-" + "se"). Título é linha em negrito com numeração (`1.` → `###`, `1.1` → `####`), conferida contra o Sumário: título que está no Sumário mas não está em negrito no corpo também é título. Títulos e legendas quebrados em duas linhas em negrito são unidos; uma legenda nova ("Tabela", "Figura", "Gráfico") nunca se junta à linha anterior.
3. **Quebra de página.** A primeira linha na margem continua o último parágrafo da página anterior, salvo se começar por "Tabela"/"TABELA" ou por marcador.
4. **Ordem de leitura.** Monte cada página como uma lista ordenada pela posição vertical de linhas de texto, tabelas, imagens e gráficos, retirando do texto tudo o que estiver dentro da área de uma tabela ou de um gráfico.
5. **Tabelas.** Use `find_tables()` e reúna num só cabeçalho as linhas de cabeçalho quebradas ("Nº em horas de" + "médicos disponíveis"). Quando o detector juntar colunas, monte a tabela à mão a partir da página e registre isso. Tabela do Word que continua na página seguinte vira uma só tabela, sem repetir o cabeçalho (diferente do §WEB, regra 5, em que cada página é uma impressão). Em células com várias entidades (responsável, co-responsável), separe as linhas com `<br>`; nas outras, junte com espaço.
6. **Células só com cor.** Quando a informação estiver só no preenchimento da célula (matriz de oferta por especialidade), leia os retângulos coloridos com `get_drawings()`, marque as células com "■" e confira contra a imagem da página.
7. **Gráficos vetoriais.** Os rótulos de dados, as categorias e a legenda são texto do PDF: reúna-os numa tabela na ordem do gráfico, com marcador `> [Gráfico identificado na página N — …]`. As escalas dos eixos ficam só no marcador e são declaradas na conferência. Em gráfico sem legenda, deixe o cabeçalho vazio e explique as séries no marcador; em rosca ou setores, associe valor e categoria pela cor, conferida na imagem.
8. **Imagens.** Figuras sem dados (mapas, pirâmides, logotipos) viram marcador com a descrição e os rótulos legíveis. Tabela ou gráfico em imagem são transcritos por leitura visual da imagem ampliada (regra 5 do §SINJ), e o status passa a "Conversão Revisada". Fluxogramas: textos das caixas transcritos dentro do marcador, na ordem do fluxo.
9. **Listas e Sumário.** Listas de figuras, gráficos e tabelas e o Sumário viram tabelas Item | Página (PDF) (D3). "Erro! Indicador não definido." (campo quebrado do Word) fica na coluna da página; sem número nem aviso, use "—". Divergências entre listas, Sumário e corpo (item ausente, numeração diferente, gráfico listado e inexistente) são mantidas e registradas.
10. **Conferência.** Compare palavra a palavra o PDF (sem número de página) com a transcrição sem marcadores e sem as tabelas lidas de imagem. As diferenças esperadas são as escalas dos eixos (faltando) e os cabeçalhos editoriais "Item", "Página" e "PDF" (sobrando); qualquer outra deve ser explicada ou corrigida. Quando o cabeçalho de uma tabela que se repete em cada página vira rótulo dos campos (D1), tire do PDF as palavras desses cabeçalhos e da transcrição os rótulos antes de comparar. Palavras reunidas pela regra 13 aparecem como partes faltando e palavra inteira sobrando: confira que cada palavra sobrando é a soma de duas ou três partes faltando, e só então dê a diferença por explicada.
11. **Grade pelos traços (tabelas grandes ou mescladas).** Quando `find_tables()` devolver número de colunas diferente do que a página mostra, juntar colunas ou partir células mescladas, leia a grade dos traços desenhados: colete os segmentos verticais e horizontais finos (`get_drawings()`, retângulos com largura ou altura menor que 2,5 pt e linhas), agrupe os verticais em colunas (tolerância de 2,5 pt), tire as linhas de cada coluna dos segmentos horizontais que a cruzam e junte células vizinhas quando não houver traço vertical entre elas. Cada palavra (`get_text("words")`) vai para a célula que contém o seu centro. Uma célula com vários itens numerados (atividades) é dividida nas linhas que começam por `N.` (com ou sem espaço depois do ponto). Cada registro (ação, linha da LOA) leva as células das outras colunas que estão na mesma faixa vertical.
12. **Registros que atravessam a página.** Na página nova, a primeira linha de dados continua o registro anterior quando a célula do número está vazia ou o texto não começa pelo padrão de número do registro (`01.1 `, `52. `). Junte texto, atividades e áreas ao registro anterior. Se a célula do topo trouxer o fim do registro anterior seguido do começo de outro (ex.: "." e depois "81. Número de vagas…"), divida-a na primeira linha que começa por número.
13. **Palavras partidas pela coluna.** Em colunas estreitas o Word parte a palavra sem hífen ("vinculad" / "a", "Multiprofission" / "ais"). A linha foi quebrada pela largura quando o fim dela mais a largura da primeira palavra da linha seguinte passa da borda da célula (menos ~6 pt de margem). Nesse caso, junte sem espaço quando o pedaço final nunca aparece no meio de uma linha no documento e a junção é palavra do próprio documento ou do dicionário português (`pyspellchecker`, `language='pt'`); a linha que termina em "/" também segue sem espaço. Siglas de unidade (`SES/SEAS/SAIS/DUAEC/GASFUR` / `E`): junte quando o último segmento mais o pedaço seguinte formam um segmento conhecido do documento ou um dos dois tem até 2 letras; abra entrada nova quando a linha seguinte começa por uma raiz de unidade (`SES/`, `SEEC/`, `FEPECS/`…). Linha que termina em " -" continua com espaço.
14. **Notas sobrescritas.** Trechos com fonte menor que 7,5 pt no corpo são chamadas de nota: viram ¹ ² ³ colados à palavra anterior. As notas do pé da página vêm depois do trecho da página, em `<sub>`; uma nota nova só começa em linha com número, espaço e maiúscula ("03 dez. 2025" continua a nota anterior). Leia o texto com `TEXT_MEDIABOX_CLIP` desligado quando o Sumário tiver números de página fora da área da página.
15. **Elementos repetidos de layout.** Logotipo do rodapé e faixas decorativas que se repetem em todas as páginas não recebem marcador; a capa em imagem de página inteira recebe só o marcador. Registre a exclusão uma vez nas Observações.

---

### §SEI — Documento Assinado no SEI-GDF (memorando circular, circular, ofício circular)

Aplique a documentos gerados e assinados no SEI-GDF e exportados em PDF, sem publicação no DODF (atos ordinatórios da camada F de `HIERARQUIA.md` do acervo). A validar no Memorando Circular nº 27/2026 - SES/SETIS (pendência B082 do painel da Biblioteca).

1. **Escopo (D053).** Só entram documentos de circulação ampla (dirigidos a toda a SES-DF ou a todas as unidades, ou com pedido de ampla divulgação) e sem caráter restrito. Documento com dado de paciente, informação sigilosa ou classificação de acesso restrito no SEI não é transcrito no acervo público.
2. **Cabeçalho.** As linhas "Governo do Distrito Federal", "Secretaria de Estado de Saúde do Distrito Federal" e a unidade emissora abrem o corpo, como no documento. A linha de identificação ("Memorando Circular Nº 27/2026 - SES/SETIS"), o local e a data, o destinatário ("À SES,") e o Assunto vêm em seguida, cada um em sua linha. O brasão é citado só nas Observações.
3. **Corpo.** Itens numerados ("1.", "2.") são parágrafos numerados; listas com marcador viram listas Markdown, com o termo em negrito preservado. Links do SEI no corpo (por exemplo, para um decreto) ficam como texto; o endereço vai para as Observações.
4. **Assinatura (D054).** Transcreva o bloco de assinatura eletrônica por inteiro: nome completo, matrícula, cargo ou função (com "substituto(a)" quando houver), data e hora e a norma citada (art. 6º do Decreto nº 36.756/2015). Nome e matrícula de servidor que assina ato oficial são informação pública.
5. **Autenticidade.** O código verificador e o código CRC vão para a Ficha Técnica (Link Externo de Acesso: endereço de conferência do SEI) e para as Observações; o QR code não recebe marcador.
6. **Sai do corpo:** o rodapé repetido de cada página ("Memorando Circular 27 (219622679) SEI 00060-00548764/2026-13 / pg. 1"), o lema "Brasília - Patrimônio Cultural da Humanidade", o endereço, o telefone e o sítio da unidade e a linha final "00060-… Doc. SEI/GDF …". O número do processo SEI e o número do documento SEI vão para a Ficha Técnica e as Observações.
7. **Cabeçalho YAML.** `especie`: `memorando-circular`, `circular`, `oficio-circular` ou `comunicado`; `natureza`: `ordinatoria`; `esfera`: `distrital`; `orgao_emissor`: `sesdf-unidade` (ou `sesdf-gabinete` quando o Secretário assina); `unidade_emissora`: a sigla do documento (ex.: `SES/SETIS`); `publicacao_oficial`: `publicado: false`, `veiculo: documento-interno`; `acesso`: `publico`; `vigencia.situacao`: `vigente` até que outro ato o substitua ou revogue. Registre em `relacoes` (`fundamenta-se-em`) as normas e os memorandos que o documento cita como base.
8. **Conferência.** Palavra a palavra, sem os elementos do item 6.

---

### ETAPA 2 — Limpeza e Reflow

Aplique os filtros de artefatos antes de qualquer processamento. Remova linha a linha:

**Filtros exatos (`SKIP_EXACT`):**
- `DIÁRIO OFICIAL DA UNIÃO`
- `Este conteúdo não substitui o publicado na versão certificada.`
- `Saúde Legis - Sistema de Legislação da Saúde`
- `Este texto não substitui o publicado no Diário Oficial.`
- `Exibir mais...` (SINJ-DF)
- `ADVERTÊNCIA` (topo do Saúde Legis impresso pelo navegador; ver §WEB)

**Filtros regex (`SKIP_RE`):**
- `^\d{2}/\d{2}/\d{4},\s+\d{2}:\d{2}` — timestamps DOU
- `^https?://` — URLs soltas
- `^\d+/\d+$` — numeração de página
- `^Publicado em:|^Órgão:|^Edição:|^Seção:|^Página:` — metadados DOU
- `^(Lei|Lei Complementar|Decreto|Portaria|Portaria Conjunta|Instrução Normativa|Resolução|Ordem de Serviço)\s+\d+\s+de\s+\d{2}/\d{2}/\d{4}$` — cabeçalhos de impressão do SINJ-DF (antes só `Lei`)
- `^Este texto não substitui o publicado no DODF` — advertência do SINJ-DF (extrair a publicação antes de remover)
- `^Legisla[çc][ãa]o [Cc]orrelata\s*-` — remissões do topo da página do SINJ-DF (mover para as Observações)

**Reflow intra-bloco:** junte linhas com espaço dentro de cada bloco, exceto quando a linha seguinte inicia marcador jurídico. Hifenização (palavra terminada em `-`) = juntar sem espaço. **Exceção:** em PDF impresso de página da internet (SINJ-DF, DOU no portal in.gov.br, Saúde Legis e outros portais), o hífen no fim da linha é real e deve ser mantido (§SINJ, regra 3; §WEB, regra 1).

---

### ETAPA 3 — Estrutura Jurídica

Para documentos nacionais, garanta que os marcadores abaixo iniciem **sempre em novo parágrafo** (linha em branco antes):

| Marcador | Regex |
|---|---|
| Artigo | `^Art\.\s+\d+` |
| Parágrafo numerado | `^§\s*\d+` |
| Parágrafo único | `^Parágrafo\s+[Úú]nico` |
| Inciso | `^[IVX]+\s+[-–—]` |
| Alínea | `^[a-z]\)\s` |
| Capítulo | `^CAPÍTULO\s` |
| Seção | `^SEÇÃO\s` ou `^Seção\s` |
| Subseção | `^SUBSEÇÃO\s` |
| Título | `^TÍTULO\s` |
| Livro | `^LIVRO\s` |
| Anexo | `^ANEXO\s[IVX]+` |

**Bloco de assinaturas:** detecte data no padrão `Brasília, \d+ de \w+ de \d{4}`. Não quebre o sufixo de datação ("; 193º da Independência..."). Divida nomes apenas por espaços duplos (`\s{2,}`), nunca por transição de caixa.

---

### ETAPA 4 — Montagem do Arquivo Markdown

Todo arquivo transcrito deve seguir exatamente esta estrutura de 5 seções:

#### Seção 1 — Front Matter YAML

```yaml
---
id_documento:
titulo:
tipo_documental:
instituicao_origem:
autor:
data_criacao:
data_publicacao:
idioma:
status_documental:
arquivo_original:
fonte_externa:
data_transcricao:
versao_transcricao:
temas: []
subtemas: []
esfera:
orgao_emissor:
unidade_emissora:
especie:
natureza:
vigencia:
  situacao:
  inicio:
  fim:
  verificada_em:
  fonte_verificacao:
relacoes: []
publicacao_oficial:
  publicado:
  veiculo:
acesso:
---
```

Campos desconhecidos recebem `"Não identificado"`. Nunca deixar campo vazio sem justificativa.

**Campos analíticos** (aprovados pelo Victor em 30/11/2026). Servem às análises de coerência normativa, vazios normativos e evolução de um assunto na ferramenta Biblioteca. Valores controlados, sempre em minúsculas e sem acento:

| Campo | Valores | Regra |
|---|---|---|
| `temas` | slugs de `taxonomia-temas.yml` | O primeiro é o tema principal |
| `subtemas` | slugs de subtema de `taxonomia-temas.yml` (taxonomia v2.0) | Opcional; pode ter mais de um. Só para temas que têm subtemas (hoje `regulacao-do-acesso`, `urgencia-e-emergencia` e `transferencias-e-capacidade`), e cada subtema tem de pertencer a um dos `temas` do documento. Se nenhum couber, grave `[]`: o documento aparece em "Outros documentos do tema" (regras 11 a 15 de `TAXONOMIA.md`) |
| `esfera` | `federal`, `distrital`, `institucional`, `internacional` | Quem emitiu. Conselhos profissionais federais, ANVISA e CIT são `federal`; GDF, CLDF, SES-DF e CGSES-DF são `distrital`; entidades sem poder normativo geral (IGESDF, hospitais) são `institucional`; OMS, OPAS, IMDRF, OCDE, União Europeia e órgãos estrangeiros são `internacional`. O ramo da árvore da força normativa vem de `orgao_emissor`; sem ele, da esfera (`HIERARQUIA.md`) |
| `orgao_emissor` | `congresso-nacional`, `presidencia-da-republica`, `ministerio-da-saude`, `cit`, `cns`, `anvisa`, `cfm`, `cofen`, `outro-conselho-profissional`, `cldf`, `governo-do-df`, `sesdf-gabinete`, `cgsesdf`, `csdf`, `sesdf-unidade`, `igesdf`, `organismo-internacional`, `periodico` (lista em `hierarquia.yml` do acervo) | Quem assina ou aprova o ato. `sesdf-gabinete` é o Secretário de Saúde; `sesdf-unidade` são subsecretarias, superintendências, diretorias e comissões (como a CPPAS). Conselhos profissionais formam o ramo próprio dos conselhos de classe (D051) |
| `unidade_emissora` | texto livre, opcional | Sigla exata da unidade, como está no documento (ex.: `SES/SETIS`, `SES/SAIS/CPPAS`, `SRSNO`) |
| `especie` | `constituicao`, `lei-organica`, `lei-complementar`, `lei`, `decreto`, `resolucao`, `portaria`, `instrucao-normativa`, `ordem-de-servico`, `deliberacao`, `nota-tecnica`, `protocolo`, `plano`, `relatorio`, `guia`, `artigo`, `outro`, `emenda-constitucional`, `medida-provisoria`, `decreto-legislativo`, `pcdt`, `manual`, `linha-de-cuidado`, `pop`, `parecer`, `memorando-circular`, `circular`, `oficio-circular`, `comunicado` | Espécie do ato; com a `natureza` e o `orgao_emissor`, calcula a camada e o ramo da árvore da força normativa (`HIERARQUIA.md` e `hierarquia.yml` do acervo). O nome livre continua em `tipo_documental`. `manual` é o manual assistencial ou técnico da SES-DF ou do MS; `guia` fica para documentos de orientação de outras instituições e países |
| `natureza` | `normativa`, `assistencial`, `ordinatoria`, `gestao`, `referencia-externa`, `artigo` | `normativa` obriga (ato publicado com força de norma); `assistencial` orienta a prática clínica (nota técnica, protocolo); `ordinatoria` organiza o serviço e orienta condutas, sem criar obrigação para terceiros (memorando circular, circular, ofício circular, comunicado; §SEI); `gestao` são planos, relatórios e instrumentos; `referencia-externa` é orientação de outra instituição ou país |
| `vigencia.situacao` | `vigente`, `parcialmente-revogada`, `revogada`, `exaurida`, `sem-vigencia-normativa`, `nao-verificada` | `sem-vigencia-normativa` para planos, artigos e referências; `nao-verificada` só enquanto a fonte de vigência não for consultada |
| `vigencia.inicio` / `fim` | data `AAAA-MM-DD` ou `null` | `fim` só se revogada ou exaurida |
| `vigencia.verificada_em` / `fonte_verificacao` | data e fonte (ex.: ficha do DFLegis, Saúde Legis compilado) | Toda revisão que confere a vigência atualiza os dois |
| `relacoes` | lista de `{tipo, referencia, alvo, dispositivo}` | `tipo`: `altera`, `revoga`, `regulamenta`, `fundamenta-se-em`, `alterada-por`, `revogada-por`, `regulamentada-por`, `aprova`, `aprovado-por`. `aprovado-por` registra o ato que aprova ou torna obrigatório um protocolo, nota técnica, manual ou POP (força emprestada, D052); só quando o próprio documento ou o ato o diz expressamente. `referencia` identifica o ato ("Lei nº 4.990/2012"); `alvo` é o `id_documento` se o ato estiver no acervo, senão `null`; `dispositivo` é opcional e é sempre a parte atingida pela alteração, revogação ou regulamentação (em `revogada-por`, a parte deste documento que foi revogada; em `revoga`, a parte do outro ato), nunca o artigo do ato que age; `null` quando o ato inteiro é atingido. Registre só relações expressas no próprio texto, na ementa ou na ficha oficial; `fundamenta-se-em` só para a base legal citada no preâmbulo, não para cada considerando |
| `publicacao_oficial.publicado` / `veiculo` | `true` com o veículo (ex.: "DODF nº 70, de 12/04/2013, p. 1"), ou `false` com `rascunho`, `documento-interno` ou `publicacao-institucional` | Documento não publicado nunca entra como norma vigente numa análise |
| `acesso` | `publico`, `restrito` | `restrito` só com a ficha no acervo público; o texto vai para repositório privado |

Preencha os campos analíticos em toda transcrição nova. Em transcrição antiga, eles são preenchidos pela revisão (ETAPA 9), em lotes, sem mudar a `versao_transcricao` só por isso; registre o lote em `backlog-versoes.md`.

**Para documentos bilíngues (Fase 2), adicionar:**
```yaml
idioma_original:
versao_idioma:          # "Original" ou "Tradução integral PT-BR"
documento_par:          # nome do arquivo par
```

#### Seção 2 — Ficha Técnica Documental

Tabela Markdown com 12 campos obrigatórios:

```markdown
| Campo | Valor |
|---|---|
| Título do Documento | |
| Tipo Documental | |
| Instituição de Origem | |
| Autor(es) | |
| Data de Criação | |
| Data de Publicação | |
| Data de Transcrição | |
| Idioma | |
| Número de Páginas | |
| Nome do Arquivo Original | |
| Link Externo de Acesso | |
| Versão da Transcrição | |
```

#### Seção 3 — Observações da Conversão

Registre: método de extração, fonte do PDF, OCR utilizado (sim/não), páginas ilegíveis, imagens e tabelas identificadas, limitações técnicas. Use a redação padronizada conforme o tipo de fonte (§2.3 do WORKFLOW-ESPECIFICACAO.md).

Se não houver observações: `> Nenhuma observação relevante.`

#### Seção 4 — Conteúdo Integral Transcrito

Reprodução integral do documento. Preserve:
- Todos os títulos, subtítulos, capítulos, seções, artigos, incisos, alíneas
- Tabelas → converter para Markdown; se inviável, preservar texto e registrar limitação
- Imagens → `> [Imagem identificada na página N]`, seguido da imagem guardada no repositório: `![<legenda do documento>](../assets/<id_documento>/pNNN-<tipo>-N.<ext>)`, com `<tipo>` figura, grafico ou tabela. Imagem embutida é extraída no formato e na resolução originais (`extract_image`; se tiver máscara de transparência, aplique-a e salve em PNG); gráfico ou tabela desenhados no PDF são recortados da página em 200 dpi, sem a legenda. Ficam de fora capa, logotipos, brasões e elementos decorativos. **Critério de guarda** (aprovado pelo Victor em 29/11/2026, a partir do piloto da Trilha I): guarde só a imagem que traz informação para consulta — gráficos, mapas, fluxogramas, diagramas, tabelas e quadros em imagem, formulários, telas de sistemas e painéis, documentos reproduzidos e figuras com texto. Ficam de fora também fotos (fachadas, equipes, eventos, pacientes) e ilustrações sem dado; o marcador fica no corpo, com a anotação "foto ou elemento ilustrativo, não guardado". O texto desenhado dentro da figura (etapas, caixas de fluxograma, rótulos, fórmulas, rótulos de dados) é transcrito por leitura visual logo abaixo da imagem, precedido de `_Texto da figura:_`, em lista na ordem do fluxo ou em tabela, para entrar na busca; se o texto for extenso (formulário inteiro, calendário em grade), a imagem é guardada e a leitura visual fica registrada como pendência da Trilha I. Esse texto sai da conferência palavra a palavra, como as tabelas lidas de imagem. Em fonte HTML (Saúde Legis, Planalto), baixe a imagem do mesmo endereço da página, no formato original, e nomeie-a `<tipo>-N.<ext>` na ordem do documento. Confira cada recorte de gráfico contra a página: se pegou elemento vizinho ou texto cortado, ajuste a área. Registre nas Observações quantas imagens foram guardadas, quantas ficaram de fora, o tamanho e as leituras visuais pendentes. A linha da imagem sai da conferência palavra a palavra, como os marcadores. Validado no Plano de Ação Regional da RUE (13 imagens, 0,7 MB) e na PAS 2026 (3 figuras, 0,4 MB)
- Diagramas → `> [Diagrama identificado na página N]`
- Notas de rodapé, anexos, apêndices, referências bibliográficas

**Proibido:** resumir, reorganizar, corrigir, complementar ou comentar o conteúdo.

---

#### Convenção especial — Sumário / Índice / Table of Contents

Quando o documento contiver um Sumário (ou equivalente — Índice, Table of Contents, Summary of Contents), **não transcrever como texto corrido com pontilhados**. Converter obrigatoriamente para **tabela Markdown de duas colunas**:

1. **Coluna "Item":** texto do item de sumário, formatado como link de âncora para o header correspondente no próprio arquivo Markdown.
2. **Coluna "Página (PDF)":** número de página do documento original — preserva rastreabilidade ao arquivo físico.

Formato padrão:

```markdown
| Item | Página (PDF) |
|---|---|
| [Apresentação](#apresentação) | 5 |
| [Capítulo 1 — Contexto](#capítulo-1--contexto) | 8 |
```

**Regras de âncora Markdown:**
- Headers são convertidos para âncoras em minúsculas; espaços viram hífens; caracteres especiais são removidos (acentos são preservados na maioria dos renderers).
- Travessão (`—`) gera `--` na âncora: `### Anexo I — Título` → `#anexo-i--título`.
- Em caso de dúvida, usar a versão simplificada do texto como âncora.

**Por que esta convenção:** Markdown não possui paginação. Transcrição literal com pontilhados (`........... 12`) produz visualização degradada em todos os renderers. A tabela com âncoras resolve: (a) visual limpo e legível; (b) navegação funcional no arquivo (GitHub, visualizadores Markdown, sistemas RAG); (c) rastreabilidade ao documento original via número de página.

---

#### Seção 5 — Controle de Integridade

```markdown
## Resultado da Conversão

- Total de páginas identificadas: N
- Total de páginas processadas: N
- OCR utilizado: Sim/Não
- Falhas de leitura: Sim/Não
- Conteúdo parcialmente recuperado: Sim/Não

## Status da Conversão

**Conversão Completa** | **Conversão Parcial** | **Conversão Revisada** | **Conversão com OCR**
```

---

### ETAPA 5 — Auto-Verificação

Antes de considerar a transcrição concluída, verifique programaticamente:

| Critério | Verificação |
|---|---|
| Front Matter YAML válido | Parse YAML + todos os campos presentes |
| 5 seções obrigatórias | Headers `#` presentes |
| Conteúdo substantivo | Seção 4 > 200 caracteres |
| Marcadores jurídicos (Fase 1) | Regex — ausência total = alerta |
| Ausência de artefatos | Busca pelos padrões de `SKIP_EXACT` e `SKIP_RE` |
| Quebras espúrias | > 3 linhas consecutivas com < 40 caracteres = alerta |
| Assinatura presente (Fase 1) | Data no padrão `SIG_PATTERN` |
| **Cobertura palavra a palavra** | Contagem de palavras (`Counter(re.findall(r'\w+', …))`) do PDF, sem o rodapé de impressão, contra a Seção 4 sem marcações Markdown: o resultado esperado é zero faltando e zero sobrando. Toda diferença é investigada (hífen apagado indevidamente, linha atribuída a duas células, página perdida). Trechos transcritos de imagem saem da comparação e são conferidos visualmente |

**Resultado:**
- **PASSOU** → status "Conversão Completa"
- **ALERTA** → status "Conversão Completa com ressalva" + descrição
- **FALHOU** → tentar correção autônoma; se não resolver, registrar falha detalhada

---

**Verificação de Campos Não Resolvidos:**

Após a extração, varra o arquivo produzido em busca de todos os campos com valor `"Não identificado"`:

```python
with open(md_path) as f:
    lines = f.readlines()

nao_id = [(i+1, l.rstrip()) for i, l in enumerate(lines) if 'Não identificado' in l]
print(f"Campos não resolvidos: {len(nao_id)}")
for lineno, line in nao_id:
    print(f"  Linha {lineno}: {line}")
```

Para cada campo não resolvido, tente **re-extração automática com estratégia alternativa**: se o método original foi `get_text("blocks")`, tente `get_text("text")` para a página correspondente; se o campo era de uma coluna, tente a coluna adjacente com margem de x0 expandida. Registre o valor anterior e o valor aplicado.

Campos que permanecem sem valor após re-extração (ex: campo genuinamente ausente no PDF, campo de template sem dado real, campo que requer julgamento contextual) devem ser marcados como `"Campo não encontrado no documento"` — **nunca manter "Não identificado" no arquivo final**.

**Entrega com destaque obrigatório — sempre que campos forem auto-resolvidos:**

Inclua o bloco abaixo como **primeiro elemento da resposta de entrega**, antes do link do arquivo:

> ⚠️ **Campos auto-resolvidos na verificação — confirme antes de finalizar**
>
> | Linha | Campo | Valor Anterior | Valor Aplicado |
> |---|---|---|---|
> | 514 | Área — Desempenho/Entrega | Não identificado | SES/SEGEA/SUGEP |
> | 2804 | Meta 2026 (Ind. 69) | Não identificado | 75% |
>
> Estes valores foram resolvidos automaticamente por re-extração. Verifique se correspondem ao documento original antes de considerar a transcrição finalizada.

Se nenhum campo foi auto-resolvido: omitir o bloco de destaque.

---

### §DESIGN — Cardápio de Estratégias Validadas

Esta seção registra decisões de design tomadas em transcrições reais que demonstraram ser boas saídas para desafios recorrentes. **Não são padrões obrigatórios** — são alternativas a apresentar ao usuário quando a situação for análoga, deixando clara a diferença em relação à transcrição literal.

> Ao apresentar uma opção deste cardápio ao usuário, sempre explicitar: *"Esta estratégia adapta a forma de representação, preservando o conteúdo integral. Não é uma transcrição literal — exige sua aprovação antes de aplicar."*

---

#### Estratégia D1 — Blocos Verticais por Registro (tabelas densas multi-coluna)

**Situação:** tabela original com 5+ colunas, células com conteúdo longo (textos de ação, listas de atividades, nomes de área), que colapsaria em Markdown horizontal.

**Decisão:** converter cada linha da tabela em um bloco vertical estruturado por campo:

```markdown
**Meta PDS:** valor
**Meta 2026:** valor
**Área — Monitoramento e Prestação de Contas:** valor
**Área — Desempenho/Entrega:** valor
**Índice de Referência:** valor
```

**Pontos fortes:** conteúdo integral preservado; legível por humanos e sistemas RAG; células longas renderizam sem truncamento; estrutura lógica mantida.

**Pontos de fragilidade:** perde a visão consolidada de múltiplos registros lado a lado; cada bloco é uma unidade isolada — o leitor não consegue comparar registros em paralelo.

**Mitigação desenvolvida:** → ver Estratégia D2 (contador posicional).

**Referência:** PAS SES-DF 2026 — tabelas de indicadores por Objetivo Estratégico.

---

#### Estratégia D2 — Contador Posicional `(X de N)` por Grupo

**Situação:** registros convertidos em blocos verticais (D1) perdem a visão de conjunto. O usuário não sabe quantos itens existem no grupo nem onde está na sequência.

**Decisão:** incluir contador no header do registro: `#### Indicador (1 de 4) — Nome do Indicador`

**Pontos fortes:** reintroduz a visão de conjunto sem exigir tabela; o leitor sabe onde está na sequência; útil para navegação e auditoria.

**Pontos de fragilidade:** requer atualização manual do `N` se registros forem adicionados ou removidos em versões futuras do documento.

**Referência:** PAS SES-DF 2026 — indicadores por OE.

---

#### Estratégia D3 — Sumário como Tabela com Âncoras e Página PDF

**Situação:** documento com Sumário/Índice/Table of Contents em formato texto com pontilhados (`Capítulo 1 ......... 12`).

**Decisão:** converter para tabela Markdown de duas colunas — coluna "Item" com link de âncora para o header correspondente no próprio arquivo; coluna "Página (PDF)" com número da página original.

**Pontos fortes:** navegação funcional no arquivo (GitHub, visualizadores Markdown, RAG); visual limpo; rastreabilidade ao documento físico pela coluna de página.

**Pontos de fragilidade:** âncoras exigem regras específicas (travessão `—` → `--` na âncora, acentos preservados na maioria dos renderers); erro na âncora quebra a navegação silenciosamente.

**Referência:** PAS SES-DF 2026 — Sumário páginas 3–4. Regras de âncora documentadas em §ETAPA 4.

---

#### Estratégia D4 — Código de Programa em Monospace com Backtick

**Situação:** tabelas LOA com códigos de programa de trabalho longos (ex: `10.302.6202.4056.0001`) misturados com nomes descritivos.

**Decisão:** formatar código + nome em monospace: `` `10.302.6202.4056.0001 — NOME DO PROGRAMA` ``

**Pontos fortes:** código visualmente distinto do texto descritivo; facilita extração por regex em sistemas downstream; sem ambiguidade entre código e nome.

**Pontos de fragilidade:** nenhum relevante identificado.

**Referência:** PAS SES-DF 2026 — todas as seções LOA.

---

#### Estratégia D5 — Hierarquia Ação → Atividades como Lista Subordinada

**Situação:** tabela com coluna de Ação (texto de objetivo) e coluna de Atividades (lista de itens sob a ação).

**Decisão:**
```markdown
**Ação N.** Texto descritivo da ação.

- Atividade 1; descrição completa.
- Atividade 2; descrição completa.
```

**Pontos fortes:** estrutura hierárquica preservada; navegação clara; ações indexáveis separadamente das atividades.

**Pontos de fragilidade:** atividades sem pontuação final no PDF original exigem normalização (ponto e vírgula ou ponto final) — decisão que deve ser apresentada ao usuário antes de aplicar em lote.

**Referência:** PAS SES-DF 2026 — colunas AÇÃO e ATIVIDADES das tabelas de indicadores.

---

#### Estratégia D6 — ID Composto para Registros Hierárquicos (`X.Y`)

**Situação:** registros organizados em grupos numerados (ex: indicadores dentro de Objetivos Estratégicos), onde o grupo pai também é numerado.

**Decisão:** ID composto `X.Y` — X = número do grupo pai (OE), Y = sequência do registro no grupo: `Indicador 03.2`.

**Pontos fortes:** rastreabilidade direta ao grupo pai; útil para referência cruzada em sistemas downstream e em citações no texto.

**Pontos de fragilidade:** registros que pertencem a múltiplos grupos geram ambiguidade de ID; requer decisão explícita sobre qual grupo é o principal.

**Referência:** PAS SES-DF 2026 — sistema de numeração de indicadores por OE.

---

#### Estratégia D7 — Seção LOA como Header Nomeado com Página

**Situação:** tabelas orçamentárias LOA intercaladas no documento, sem header próprio no PDF original.

**Decisão:** criar header explícito com referência de página: `#### Programas de Trabalho — LOA 2026 (Página 19)` ou `(Páginas 35–36)` para tabelas multi-página.

**Pontos fortes:** seção navegável com âncora; página do PDF explícita para auditoria e rastreabilidade; estrutura consistente entre todas as diretrizes.

**Pontos de fragilidade:** nenhum relevante identificado.

**Referência:** PAS SES-DF 2026 — 8 seções LOA (Diretrizes 1–8).

---

#### Estratégia D8 — Rodapé de Tabela como Texto Estilizado

**Situação:** tabela com linha de rodapé contendo SUBTOTAL, notas explicativas e referência à lei orçamentária — que não são dados da tabela, mas metadados da seção.

**Decisão:** separar do corpo da tabela e renderizar como texto estilizado:
```markdown
**SUBTOTAL¹ R$ 62.827.258,00**
_Nota¹: Valores do Fundo Constitucional do DF – FCDF conforme 04044-00024609/2025-67._
_Fonte: Lei nº 7.842, 30.12.2025, publicada no DODF n° 247 (suplemento) de 31/12/2025._
```

**Pontos fortes:** visualmente separado do corpo; semanticamente correto (rodapé não é dado); negrito e itálico comunicam hierarquia sem tabela adicional.

**Pontos de fragilidade:** nenhum relevante identificado.

**Referência:** PAS SES-DF 2026 — rodapés de todas as seções LOA.

---

#### Estratégia D9 — Tachado para Redação Revogada

**Situação:** texto compilado (SINJ-DF, Planalto) que mostra a redação antiga riscada ao lado da nova.

**Decisão:** reproduzir o risco com `~~ ~~`, na mesma ordem da fonte (antiga riscada, depois a vigente com a nota de alteração).

**Pontos fortes:** o leitor vê o histórico do dispositivo; buscas por texto vigente podem filtrar o que está entre `~~`.

**Pontos de fragilidade:** renderers sem suporte a tachado mostram os `~~` literais.

**Referência:** normas do guia "Rotina que Gera Resultado" (lote 1, 13/10/2026).

---

#### Estratégia D10 — Marcadores de Página em Comentário

**Situação:** documentos longos em que a auditoria precisa voltar à página do PDF.

**Decisão:** inserir `<!-- página N do PDF -->` no início de cada página. O comentário não aparece na renderização.

**Pontos fortes:** rastreabilidade sem poluir o texto; facilita citar "p. N".

**Pontos de fragilidade:** nenhum relevante identificado.

**Referência:** Regimento Interno da SES-DF (313 páginas), 13/10/2026.

---

#### Estratégia D11 — Títulos Markdown só para Navegação

**Situação:** normas longas com TÍTULO, CAPÍTULO, SEÇÃO e ANEXO, que no PDF são apenas linhas em caixa alta.

**Decisão:** marcar TÍTULO e ANEXO com `###`, CAPÍTULO com `####` e SEÇÃO com `#####`, sem mudar o texto. Registrar a marcação nas Observações.

**Pontos fortes:** sumário navegável e recortes por capítulo para RAG.

**Pontos de fragilidade:** títulos quebrados em duas linhas no PDF precisam ser unidos à mão.

**Referência:** lote 1 do guia "Rotina que Gera Resultado", 13/10/2026.

---

### ETAPA 6 — Nomenclatura e Salvamento

**Convenção de nome de arquivo:**
```
[TIPO]-[ORGAO]-[NUMERO]-[ANO]-[DESCRICAO-CURTA].md
```

Exemplos:
- `LEI-FEDERAL-12965-2014-MARCO-CIVIL-DA-INTERNET.md`
- `RESOLUCAO-CFM-2454-2026-INTELIGENCIA-ARTIFICIAL.md`
- `IMDRF-SAMD-RISK-CATEGORIZATION-2014-EN.md`
- `PORTARIA-SESDF-1357-2018-ATENCAO-HOSPITALAR.md`
- `DECRETO-DISTRITAL-39546-2018-REGIMENTO-INTERNO-SESDF.md`
- `PORTARIA-CONJUNTA-SESDF-FEPECS-2-2023-PRATICAS-CURRICULARES.md`

**Regras de composição:**
- Tudo em maiúsculas, sem acentos, palavras separadas por hífen.
- **TIPO** pode ser composto (`PORTARIA-CONJUNTA`, `INSTRUCAO-NORMATIVA`).
- **ORGAO:** `FEDERAL` ou `DISTRITAL` para leis e decretos; sigla do órgão sem barra para os demais atos (`SESDF`, `GMMS`, `SAESMS`, `ANVISA`, `CFM`).
- **NUMERO** sem ponto de milhar (`39546`, não `39.546`).
- **O PDF-fonte usa o mesmo radical** do Markdown (`…-ATENCAO-HOSPITALAR.pdf` ↔ `…-ATENCAO-HOSPITALAR.md`), para ligar os dois arquivos sem tabela auxiliar.
- **Duas redações do mesmo ato** (original e republicada "por ter saído com incorreção", ou retificação publicada como novo texto integral): um par PDF + Markdown para cada redação, com o mesmo nome-base e os sufixos `-ORIGINAL` e `-REPUBLICADA` (ex.: `PORTARIA-SASMS-118-2014-DESATIVACAO-CNES-ORIGINAL.md` e `PORTARIA-SASMS-118-2014-DESATIVACAO-CNES-REPUBLICADA.md`). Nas Observações de cada uma: qual redação é, a publicação de cada redação (diário, data, seção, página), que a republicada é a que vale para o conteúdo, o nome do arquivo da outra e as diferenças entre elas. Nunca combinar dispositivos das duas. O `status_documental` da original diz que ela foi substituída pela republicação. Errata que corrige só um trecho, sem republicar o texto inteiro, não gera par: registra-se nas Observações da transcrição do ato.
- **Diário oficial em íntegra** (fac-símile da edição): `DODF-GDF-[NNN]-[ANO]-INTEGRA-[AAAA-MM-DD].pdf`; edição extra: `DODF-GDF-[NNN]-[ANO]-EDICAO-EXTRA-[AAAA-MM-DD].pdf`. Número com três dígitos, data em ISO para ordenar.

**Pasta de destino** (conforme tipo de documento; um projeto pode definir pasta própria, como `normas/`, desde que mantenha um índice que ligue cada transcrição ao seu PDF):

| Tipo | Pasta |
|---|---|
| Legislação federal | `01-legislacao-federal/` |
| Legislação distrital / portarias SES-DF / INs | `02-legislacao-distrital/` |
| Portarias ministeriais (GM/MS, SAES/MS) | `03-portarias-ministeriais/` |
| Resoluções CFM | `03-resolucoes-cfm/` |
| Resoluções ANVISA (RDC) | `04-resolucoes-anvisa/` |
| Referências internacionais (Fase 2) | `05-referencias-internacionais/` |

**Arquivo acima de 1 MB — divisão em partes** (aprovada pelo Victor em 01/12/2026):

O GitHub não entrega pela leitura comum (API de conteúdo, conectores e ferramentas de agentes) arquivos acima de 1 MB (1.048.576 bytes). Nenhum arquivo do acervo passa desse limite.

1. Monte e confira a transcrição inteira num arquivo só, como sempre (ETAPAS 1 a 5). A divisão é o último passo antes do commit e não muda nenhuma palavra.
2. Se o arquivo final passar de 1 MB, rode `python3 ferramentas/dividir.py <arquivo.md>` no repositório do acervo. O script corta só antes de uma unidade inteira (título Markdown ou rótulo TÍTULO, CAPÍTULO ou ANEXO, inclusive tachado), nunca dentro de tabela ou bloco de código, em partes de até cerca de 800 KB.
3. O arquivo do documento mantém nome, cabeçalho YAML, ficha, observações e controle de integridade e vira o índice: ganha o bloco `divisao:` no cabeçalho (partes, abrangência, tamanho e SHA-256 de cada trecho e do original) e avisos de documento dividido. As partes ficam na mesma pasta, com o nome `[NOME]--PARTE-NN-DE-MM.md`, para manter válidos os caminhos das figuras.
4. Cada parte traz no cabeçalho `parte_de`, `parte`, `total_partes`, `abrangencia`, `aviso` e `sha256_trecho`, sem `id_documento`, e o trecho entre `<!-- >>> trecho -->` e `<!-- <<< trecho -->`. Uma parte nunca é contada como documento.
5. Confira com `python3 ferramentas/reintegrar.py --verificar-todos`: o original tem de ser refeito byte a byte, com o SHA-256 registrado. Registre a divisão nas Observações da Conversão do documento e em `backlog-versoes.md`.
6. Para corrigir um documento dividido, reintegre (`ferramentas/reintegrar.py <índice> <saída>`), corrija o original, confira e divida de novo.
7. As regras de leitura para agentes (uma parte nunca é o documento; como reintegrar) estão em `AGENTS.md`, na raiz do acervo.

**Convenção de versão:**
- `1.0` — primeira transcrição
- `1.1`, `1.2`... — correções de extração
- `2.0` — reprocessamento completo

**Para documentos bilíngues (Fase 2):** gerar dois arquivos com sufixo `-EN.md` e `-PT.md`. O par PT-BR é tradução integral fiel ao original, sem omissões, com mesmo campo `id_documento` e campos `idioma`, `versao_idioma`, `documento_par` diferenciados.

---

### ETAPA 7 — Atualização do Workflow

Após cada transcrição concluída:

1. Atualizar status do documento no `WORKFLOW-ESPECIFICACAO.md` §9 (🔄 Pendente → ✅ vX.X).
2. Se um novo problema foi encontrado e resolvido, documentar como P0N na seção §3.
3. Se o protocolo §3.1 foi ativado, registrar a ocorrência no histórico de P08.

---

### ETAPA 7.5 — Verificação de Consistência Estrutural por Modelo Externo

Executar **antes do push para o repositório**, após o documento estar salvo e nomeado (ETAPA 6). Esta etapa é opcional, mas recomendada para documentos longos, tabelados ou de estrutura complexa — exatamente os casos em que erros de extração mais escapam às verificações programáticas da ETAPA 5.

**Por que esta etapa existe:** a ETAPA 5 verifica conformidade com regras conhecidas a priori (YAML válido, seções presentes, marcadores jurídicos). Mas alguns erros só aparecem quando se compara o documento **contra si mesmo** — uma seção ausente, uma contagem que não fecha, um header truncado. Esse tipo de inconsistência é mais bem detectado por um segundo modelo, em sessão separada, sem o contexto e os pressupostos acumulados durante a produção do documento.

**Isto não é um checklist.** Não existe uma lista fixa de critérios a verificar (não é "documentos PAS devem ter 22 OEs e 82 indicadores"). É um **método**: o modelo revisor infere a gramática estrutural que o próprio documento declara — hierarquia de headers, campos rotulados recorrentes, contadores posicionais, referências cruzadas internas — e then verifica se o documento é consistente com as próprias regras que ele estabelece. Os números específicos (quantos OEs, quantos indicadores, quais campos) são propriedades do documento, não da técnica; eles emergem da leitura, não são impostos por ela.

**Protocolo:**

1. Salvar o documento finalizado.
2. Abrir uma sessão separada (idealmente com um modelo de maior capacidade) e fornecer o arquivo Markdown completo.
3. Solicitar, com este prompt-base (adaptar o domínio, não os princípios):

> "Leia a íntegra deste documento Markdown. Identifique a gramática estrutural que ele mesmo estabelece: níveis de cabeçalho, campos rotulados que se repetem em blocos semelhantes, contadores posicionais, referências internas (ex: um campo que aponta para uma seção). Em seguida, verifique se o documento é consistente com essa própria gramática — onde uma contagem diverge de outra forma de contar a mesma coisa; onde uma referência interna aponta para algo que não existe como cabeçalho; onde um título termina de forma sintaticamente incompleta; onde a hierarquia anunciada é violada. Reporte cada divergência com referência de linha. Distinga divergências estruturais (prováveis erros de extração) de conteúdo fielmente transcrito de um original imperfeito (não corrigir, apenas observar)."

4. Para cada divergência reportada, classificar:
   - **Erro estrutural objetivo** (ex: cabeçalho ausente, contagens que deveriam coincidir e não coincidem) → corrigir diretamente.
   - **Decisão de conteúdo que requer julgamento** (ex: um item ambíguo pode ou não contar como parte de uma categoria) → apresentar ao usuário como decisão, não resolver sozinho.
   - **Fidelidade ao original imperfeito** (ex: erro que já existe no PDF fonte) → não corrigir; documentar como achado, conforme Princípio da Fidelidade.
5. Aplicar as correções aprovadas e repetir a verificação se as mudanças foram extensas.

**Registro de uso (PAS SES-DF 2026 — exemplos ilustrativos do método, não critérios a replicar):**

| Achado | Tipo de divergência | Resolução |
|---|---|---|
| Seção `#### OE 08` ausente, mas indicadores internos declaravam `**Objetivo Estratégico:** OE 08` | Erro estrutural objetivo | Header inserido na posição correta |
| 5 títulos de OE terminavam em cláusula sintaticamente incompleta | Erro estrutural objetivo | Títulos completados a partir do PDF fonte |
| 83 headers de registro vs. metadata declarando 82 | Decisão de conteúdo (um bloco era uma ação administrativa, não um indicador numerado do PDS) | Decisão solicitada ao usuário; header do bloco ambíguo renomeado para categoria distinta |
| Texto de template não substituído ("Ação vinculada ao OE") em campos de indicador | Fidelidade ao original imperfeito | Não corrigido — já documentado como achado AT-001 |

---

### ETAPA 8 — Mineração de Aprimoramentos

Esta etapa é executada **ao final de cada transcrição concluída**, antes de encerrar a sessão. Seu propósito é garantir que aprendizados desenvolvidos durante a execução não se percam — eles são capturados, apresentados ao usuário e, se aprovados, integrados à própria skill.

**Por que esta etapa existe:** decisões de design, soluções para problemas novos e preferências do usuário emergem naturalmente durante o trabalho. Sem um protocolo explícito de captura, essas sementes se perdem com o tempo. Esta etapa institucionaliza o aprimoramento contínuo.

---

**Protocolo de mineração:**

Ao concluir a transcrição, reflita sobre a execução e identifique candidatos a aprimoramento respondendo a estas perguntas:

1. **Desvios documentados:** tomei alguma decisão de design ou adaptação que não está descrita na skill atual?
2. **Workarounds inventados:** criei alguma solução técnica nova (regex, estratégia de extração, formato de saída) para resolver um problema não previsto?
3. **Preferências reveladas:** o usuário fez alguma escolha ou correção que revela um princípio ou preferência que deveria estar documentado?
4. **Padrões reconhecidos:** identifiquei alguma estrutura de documento (formato, layout, tipo de tabela) que pode se repetir e merece uma estratégia nomeada no §DESIGN?
5. **Fricções encontradas:** alguma etapa gerou retrabalho, ambiguidade ou incerteza que poderia ser endereçada com uma instrução mais clara na skill?

---

**Apresentação ao usuário:**

Se houver candidatos identificados, apresentar ao final da entrega:

> 💡 **Aprimoramentos identificados nesta sessão**
>
> Durante a execução, identifiquei as seguintes oportunidades de melhoria para a skill:
>
> **1.** [Descrição concisa do aprimoramento — o que mudaria e por quê]
> **2.** [Próximo candidato]
>
> Autoriza implementar algum desses aprimoramentos na skill agora?

Se o usuário autorizar: implementar imediatamente em SKILL.md e registrar no Histórico de Versões com a versão incrementada.

Se o usuário adiar: registrar o candidato no **§BACKLOG** abaixo para não perder a ideia.

Se não houver candidatos: omitir o bloco — não apresentar aviso vazio.

---

### ETAPA 9 — Revisão de Transcrições Existentes

Aplique quando uma transcrição do acervo for revista: a pedido, quando chegar o PDF-fonte de um documento antigo ou na revisão periódica do roadmap (Trilha M). Validado em 29/11/2026 na PAS SES-DF 2026, transcrita em junho como "Conversão Completa": a conferência achou 27 de 194 ações ausentes, vinculações deslocadas para a linha errada, siglas cortadas no meio das frases e áreas responsáveis agrupadas no nível errado.

1. **Prioridade:** primeiro as transcrições feitas antes da v1.4 (sem conferência palavra a palavra) e as que não têm PDF-fonte guardado na `00-entrada`.
2. **Mesma edição:** confira se o PDF é a edição transcrita (data de geração, número de páginas, controle de versões do próprio documento) e guarde-o com o nome-base do Markdown, registrando tamanho e SHA-256.
3. **Conferência da versão existente:** compare palavra a palavra o PDF com a transcrição atual e procure também perdas de estrutura (registros numerados faltando, sequência de números com buracos, texto associado à linha errada).
4. **Decisão:** diferenças de forma ou pontuais geram versão `x.y` com correções; perda de conteúdo gera transcrição refeita por inteiro (`x.0`), mantendo os formatos que o Victor já aprovou para aquele documento. Avise o Victor assim que a perda for confirmada, antes de refazer.
5. **Registro:** nas Observações, diga o que a versão anterior tinha de errado (com exemplos e números), o que mudou de formato e o que da fonte ficou como está; no `backlog-versoes.md`, a lição para as próximas revisões.
6. **Vigência:** na mesma revisão, confira a situação na fonte compilada (Planalto, AnvisaLegis, Saúde Legis, ficha do DFLegis). Sem alteração anotada, gere versão `x.y` só com a linha "Conferência de vigência (versão x.y, data)" nas Observações e o `status_documental` atualizado.
7. **Problemas que a revisão de 29/11/2026 achou nas transcrições antigas:** texto riscado da página transcrito como texto comum; letras perdidas por codificação ("Minist rio da Sa de"); título de impressão do navegador repetido no corpo; tabelas achatadas com valores "N/I"; texto compilado de anos atrás; front matter YAML que não abre (valor com dois-pontos sem aspas). Procure esses sinais primeiro.
8. **Número na linha de conferência:** escreva o ponto de milhar só no número (`format(n, ',').replace(',', '.')`). Trocar vírgula por ponto na frase inteira estraga a pontuação ("palavra a palavra. o PDF").

---

### §BACKLOG — Aprimoramentos Pendentes de Aprovação

Ideias identificadas durante execuções anteriores, ainda não implementadas. Revisar a cada nova sessão.

> *(Nenhum item pendente no momento)*

---

## Protocolo de Exceção — Arquivo Original Inutilizável (§3.1)

Ative quando qualquer condição for verdadeira:
- `get_text("blocks")` retorna zero blocos em todas as páginas
- OCR retorna < 50 palavras no documento completo
- 1 página com dimensões de banner/capa (largura/altura > 1,5 ou < 0,3)
- Inspeção visual confirma capa/logo/infográfico sem corpo textual

**Passos obrigatórios:**
1. Registrar a limitação nas Observações da Conversão
2. Buscar o documento na fonte oficial (DOI → portal do órgão → repositório citado na capa)
3. Verificar autenticidade — apenas fontes oficiais são aceitas
4. Atualizar `arquivo_original` (manter nome local) e `fonte_externa` (URL real de extração)
5. Não prosseguir sem conteúdo verificável
6. Se fonte oficial inacessível: status "Conversão Pendente — Fonte Indisponível"

---

## Princípios Fundamentais

| Princípio | Definição |
|---|---|
| **Fidelidade** | Conteúdo original preservado integralmente — nenhum trecho omitido |
| **Neutralidade** | Nenhuma interpretação, análise, opinião ou conclusão própria |
| **Rastreabilidade** | Paginação e estrutura original preservadas; `fonte_externa` sempre real |
| **Reprodutibilidade** | Nova transcrição do mesmo documento produz resultado equivalente |
| **Separação de camadas** | Esta é exclusivamente a camada documental — enriquecimentos semânticos em camadas próprias |

---

## Dependências Técnicas

- **Python 3.8+**
- **PyMuPDF:** `pip install pymupdf` (importar como `pymupdf`; o nome `fitz` está obsoleto). Versão 1.24 ou superior para `find_tables()` e `apply_redactions(text=…)`
- **Tesseract 4.x** (apenas para OCR): `/usr/bin/tesseract` — modo `psm 6`, zoom 3x
- **pyspellchecker** (`pip install pyspellchecker`, dicionário `pt`): conferir se a junção de palavras partidas pela coluna forma palavra (§WORD, regra 13)
- **Glob workaround para NFD (macOS):** usar `glob.glob('...REGULAMENT*/')` e `shutil.copy()` para `/tmp/` antes de abrir com fitz

---

## Arquivos Relacionados

| Arquivo | Propósito |
|---|---|
| `WORKFLOW-ESPECIFICACAO.md` | Especificação técnica completa com histórico de problemas e soluções |
| `RELATORIO-MIGRACAO-GITHUB.md` | Inventário completo dos documentos produzidos + estado da migração |
| `governanca-ses-df/` | Repositório de destino dos documentos transcritos |

---

## Histórico de Versões

| Versão | Data | Alteração |
|---|---|---|
| v1.0 | 2026-06-02 | Criação — formalização do pipeline desenvolvido ao longo das Fases 1 e 2 Tier 1 |
| v1.1 | 2026-06-18 | Convenção de Sumário — tabela Markdown com âncoras + página PDF (disparada pela PAS SES-DF 2026) |
| v1.2 | 2026-06-19 | Aprendizados da PAS SES-DF 2026: mapeamento de estrutura híbrida obrigatório; §LOA com extração adaptiva por get_text("text"); verificação de campos não resolvidos com re-extração e entrega destacada; §DESIGN com 8 estratégias de design validadas (D1–D8); ETAPA 8 — protocolo de mineração e auto-aprimoramento contínuo da skill; §BACKLOG para ideias pendentes |
| v1.3 | 2026-06-21 | ETAPA 7.5 — verificação de consistência estrutural por modelo externo, antes do push para o repositório. Framing de método (inferir gramática estrutural própria do documento + verificar consistência cruzada entre sinais internos), não checklist fixo — validado com 3 achados reais na PAS SES-DF 2026 (OE 08 ausente, títulos truncados, contagem de indicadores reconciliada via AT-001 recategorizado como Ação Administrativa) |
| v1.4 | 2026-10-13 | §SINJ: texto compilado do SINJ-DF impresso em PDF. Inclui tachado da redação revogada, hífen real no fim da linha, limpeza de sublinhados antes de detectar tabelas, anexos em imagem, metadados extraídos da advertência final, redação antiga sem tachado e continuação entre páginas. Mais: SKIP_RE ampliado aos cabeçalhos de Decreto, Portaria e outros atos; verificação de cobertura palavra a palavra na ETAPA 5; regras de composição do nome de arquivo (ORGAO, TIPO composto, PDF com o mesmo radical, DODF em íntegra); estratégias D9 a D11; correção do nome do pacote PyMuPDF. Validado em 15 normas do guia "Rotina que Gera Resultado" |
| v1.5 | 2026-10-25 | ETAPA 6: regra de nomes para duas redações do mesmo ato (sufixos `-ORIGINAL` e `-REPUBLICADA`, um par PDF + Markdown por redação, referência cruzada nas Observações, sem combinar dispositivos), aprovada pelo Victor. Validada na Portaria SAS/MS nº 118/2014 |
| v1.6 | 2026-10-25 | §WEB: página da internet impressa em PDF pelo navegador (DOU no portal in.gov.br, Saúde Legis e outros portais), com hífen real no fim da linha, retirada do cabeçalho e rodapé de impressão, metadados do DOU para a ficha, data de impressão como data do texto, células órfãs em tabelas quebradas entre páginas, remissões "Art. N," e títulos de anexo quebrados. Exceção de hífen da ETAPA 2 generalizada. Aprovado pelo Victor; validado na Portaria de Consolidação SAES/MS nº 1/2022 e na Resolução de Consolidação CIT nº 1/2021 |
| v1.7 | 2026-11-29 | §HTML: transcrição a partir da página oficial em HTML (Planalto, Saúde Legis), com PDF gerado da mesma página pelo WeasyPrint; tabelas largas em páginas na horizontal (classes `largo` e `muitolargo`); geração em partes para páginas muito extensas, juntadas com PyMuPDF; conteúdo de tabelas malformadas transcrito na ordem em que o navegador o mostra; conferência e diferenças residuais conhecidas; redação padrão das Observações. Linha nova na tabela de métodos da ETAPA 1. Aprovado pelo Victor; validado em 10 normas da Onda 1 do roadmap do acervo |
| v1.8 | 2026-11-29 | §HTML, item 7: DFLegis como fonte preferida de leis e decretos do DF; busca exata pelo título completo; página aberta num Chrome sem interface (Playwright), transcrita do HTML montado e impressa em PDF pelo mesmo Chrome; estrutura do HTML (classes, `<del>`, ato cancelado); ficha da norma como fonte de publicação no DODF e de situação; negrito quádruplo no PDF do Safari do iPhone. Linha nova na tabela de métodos da ETAPA 1. Aprovado pelo Victor; validado em 13 leis e decretos distritais da Onda 2 e na LC distrital 840/2011 |
| v1.9 | 2026-11-29 | §SINJ, regras 9 a 12: PDF do SINJ-DF salvo pelo Safari do iPhone (rodapé "Página N de M", parágrafo pelo espaço entre linhas, regra de quebra de página, rótulos de capítulo, seção e anexo colados ao nome). §DODF: edição completa do DODF baixada do portal (endereço, numeração por dias úteis, busca do ato, extração por coluna, nome do arquivo). §WORD: documento técnico gerado pelo Word (linhas visuais do texto justificado, parágrafo pelo recuo, títulos conferidos com o Sumário, ordem de leitura, tabelas continuadas unidas, células só com cor, gráficos vetoriais em tabela, imagens, campos quebrados nas listas e conferência). Duas linhas novas na tabela de métodos da ETAPA 1. Validado nas Portarias SES-DF 632/2025, 188/2026 e 1.321/2018, na Deliberação CGSES-DF 33/2021, nas Ordens de Serviço de NIR de 2020 e no Plano de Ação Regional da RUE de 2018 |
| v1.10 | 2026-11-29 | §WORD, regras 11 a 15: grade das tabelas lida dos traços desenhados, registros que atravessam a página, palavras e siglas partidas pela coluna (com dicionário português), notas sobrescritas e elementos repetidos de layout; conferência com cabeçalhos convertidos em rótulos e junções explicadas. ETAPA 4: guarda das imagens em `assets/<id_documento>/` ligadas ao marcador. ETAPA 9: revisão de transcrições existentes (prioridade, mesma edição, conferência, versão `x.y` ou `x.0`, registro). Dependência nova: pyspellchecker. Validado na PAS SES-DF 2026 (v2.0) e no Plano de Ação Regional da RUE (v1.1) |
| v1.11 | 2026-11-29 | §HTML: Planalto pelo Chrome sem interface quando o `curl` falha; leitura em UTF-8 antes do conjunto declarado e Windows-1252 para ISO-8859-1; quadro de topo com "Secretaria-Geral" e controles da página; título com anotação entre rótulo e nome; conferência de vigência pela ficha do DFLegis. Itens novos: 8 (AnvisaLegis), 9 (Saúde Legis compilado ou não; atos alteradores à parte) e 10 (PDFs do CFM). ETAPA 9, regras 6 a 8: vigência na revisão, sinais de problema nas transcrições antigas e número da linha de conferência. Duas linhas novas na tabela de métodos da ETAPA 1. Validado na revisão das pastas 01 a 05 do acervo (v1.37.0 e v1.38.0) e nas RDC 918/2024 e 38/2008 |
| v1.12 | 2026-11-29 | ETAPA 4, imagens: critério de guarda aprovado pelo Victor a partir do piloto da Trilha I (guardar gráficos, mapas, fluxogramas, diagramas, quadros, formulários, telas e figuras com texto; deixar de fora fotos e ilustrações sem dado), texto desenhado na figura transcrito abaixo da imagem e fora da conferência, imagens de fontes HTML baixadas do mesmo endereço, conferência de cada recorte contra a página e registro nas Observações. Histórico reordenado (v1.11 depois da v1.10). Validado no Relatório de Gestão do IgesDF (v1.2, 120 fotos retiradas), nas Portarias de Consolidação GM/MS 2 a 5 (18 imagens guardadas, 8 com texto transcrito) e na PAS 2026 (v2.2) |
| v1.13 | 2026-11-30 | ETAPA 4, Seção 1: campos analíticos do front matter (`temas`, `esfera`, `especie`, `natureza`, `vigencia`, `relacoes`, `publicacao_oficial`, `acesso`) com valores controlados, para as análises de coerência, vazios e evolução da ferramenta Biblioteca; documento não publicado identificado e nunca contado como norma vigente; preenchimento das transcrições antigas em lotes pela ETAPA 9. Aprovado pelo Victor |
| v1.15 | 2026-12-02 | ETAPA 4, Seção 1: campo `subtemas` (taxonomia v2.0, decisões D037 e D038 do painel da Biblioteca), opcional e restrito aos temas com subtemas; convenção do `dispositivo` em `relacoes` (sempre a parte atingida), usada no preenchimento dos 173 documentos antigos (acervo v1.59.0). Aprovado pelo Victor |
| v1.16 | 2026-12-03 | Árvore da força normativa (decisões D050 a D056 do painel da Biblioteca; `HIERARQUIA.md` do acervo): campos `orgao_emissor` e `unidade_emissora`; espécies novas (emenda constitucional, medida provisória, decreto legislativo, PCDT, manual, linha de cuidado, POP, parecer, memorando circular, circular, ofício circular, comunicado); natureza `ordinatoria`; relações `aprova` e `aprovado-por`. §SEI novo para documentos assinados no SEI-GDF, com nome, matrícula e cargo do signatário (D054), a validar no Memorando Circular nº 27/2026 - SES/SETIS. Mantenedor: Diretor Executivo do CICS (B072). Aprovado pelo Victor |
| v1.14 | 2026-12-01 | ETAPA 6: arquivo acima de 1 MB dividido em partes pelo `ferramentas/dividir.py` do acervo (corte só antes de unidade inteira, arquivo do documento vira índice com o bloco `divisao:`, partes `--PARTE-NN-DE-MM` na mesma pasta, reintegração conferida por SHA-256, regras de leitura em `AGENTS.md`). Aprovado pelo Victor; aplicado nas Portarias de Consolidação GM/MS 1 a 6/2017 e SAES/MS 1/2022 (31 partes) |

---

*Skill mantida pelo ecossistema DTD/SETIS/SES-DF. Consulte o CONTEXTO.md em github.com/victorarimatea/ecossistema-sumario para visão completa do ecossistema.*