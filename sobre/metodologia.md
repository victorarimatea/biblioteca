# Metodologia do acervo

Fontes: `ROADMAP-ACERVO.md`, `AUTONOMIA.md`, `REVISAO-CONTROLE.md` e `TAXONOMIA.md` do repositório do acervo (victorarimatea/doc-governanca-ses-df).

## Objetivo

Formar um domínio de normas amplo, completo e detalhado que sustente pesquisa, construção de documentos, respostas técnicas e estruturação de projetos de gestão em saúde, com cobertura especial da saúde pública do Distrito Federal.

## Camadas e definição de completo

Um tema está completo quando tem pelo menos uma norma vigente em cada camada que se aplica a ele.

1. **Base legal:** Constituição, leis federais e Lei Orgânica do DF.
2. **Regulamentação nacional do SUS:** decretos, portarias do Ministério da Saúde, resoluções da CIT e do CNS.
3. **Normas do DF:** leis distritais, decretos e portarias da SES-DF.
4. **Regulação profissional e sanitária:** CFM, COFEN, ANVISA e demais conselhos.
5. **Referências de apoio:** instrumentos de planejamento, documentos técnicos, artigos e marcos internacionais.

## Critérios de entrada e de ordem

1. Norma citada por obras do acervo, em ordem decrescente de citações.
2. Norma que preenche uma camada vazia de um tema.
3. Norma pedida por um projeto ativo.
4. Norma vigente antes da revogada; a revogada entra quando explica a evolução de um tema.

## Caminho de cada norma

Identificada → Fonte localizada → Baixada → Transcrita → Classificada → Vigência conferida.

A fonte oficial é a primeira que existir nesta ordem: Planalto ou DOU (federais), Saúde Legis (Ministério da Saúde), SINJ-DF ou DODF (Distrito Federal), site do conselho ou da ANVISA. O PDF original fica guardado no Google Drive com o mesmo nome do arquivo transcrito, para auditoria.

## Transcrição e conferência

- Transcrição integral pela skill de transcrição documental, sem resumo, interpretação ou opinião.
- Cada arquivo tem cinco seções: dados do documento (front matter), ficha técnica, observações da conversão, conteúdo integral transcrito e controle de integridade.
- Conferência palavra a palavra com o original, registrada nas observações; diferença sem explicação impede a publicação.
- Figuras com informação (gráficos, mapas, fluxogramas, quadros, formulários) são guardadas junto da transcrição, com o texto que contêm.

## Classificação

- **Temas:** taxonomia de gestão em saúde com 6 eixos e 40 temas; o primeiro tema é o principal e o documento pode ter até mais três. Três temas têm subtemas.
- **Campos analíticos:** esfera, espécie, natureza (normativa, assistencial, gestão, referência externa ou artigo), vigência, relações com outros atos (altera, revoga, regulamenta, fundamenta-se em e as inversas), publicação oficial e acesso.
- Tema novo, divisão, fusão ou troca de nome na taxonomia só com aprovação do responsável.

## Publicação

Cada entrega vai para um ramo próprio e um pedido de mesclagem no repositório. Antes de mesclar, são conferidos:

1. a conferência palavra a palavra registrada em cada transcrição;
2. o front matter válido, com temas e campos analíticos só de valores controlados e relações apontando para documentos existentes;
3. os totais do índice e do controle de revisão iguais ao número de arquivos;
4. nenhum arquivo apagado;
5. a entrada nova no histórico de versões do acervo.

Se uma checagem falhar, a entrega fica aberta e vira item da caixa de decisões.

## Revisão e vigilância

- **Controle de revisão:** uma linha por documento, com a versão da skill usada, o PDF-fonte e seu SHA-256, a data da última conferência de vigência e a próxima revisão.
- **Prazo da próxima revisão:** 3 meses para consolidações e normas alteradas com frequência; 6 meses para as demais; atos revogados e documentos não normativos ficam sem data.
- **Vigilância de vigência:** conferência na fonte compilada (Planalto, AnvisaLegis, Saúde Legis, ficha do DFLegis).
- **Vigilância temática:** busca mensal de atos novos por tema.

## Autonomia e decisões

- **Publicado sem esperar aprovação:** transcrição nova ou refeita com conferência sem diferença inexplicada, revisão de vigência, correção de metadados e índices, classificação em temas existentes, inclusão dos candidatos de prioridade alta da busca mensal e guarda de imagens.
- **Só com o responsável:** tema novo ou alterado na taxonomia, mudança nas regras da skill, exclusão de documento, qualquer gasto, credencial ou acesso a sistema interno, decisões de rumo da ferramenta e mudança na própria política.
- **Caixa de decisões:** o que depende do responsável vira item com contexto e recomendação; decisão não reservada sem resposta em 7 dias segue a recomendação.
- Tudo fica no histórico do Git e pode ser desfeito.
