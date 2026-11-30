#!/usr/bin/env python3
"""Gera os arquivos da página da Biblioteca a partir do repositório do acervo.

Uso: python3 gerador/gerar.py <pasta do acervo> <pasta de saída>
Saída: index.html, meta.json, d/<id>/<n>.html (partes), d/<id>/toc.json, assets/.
"""
import glob, json, os, re, shutil, sys, unicodedata
import markdown, yaml

ACERVO, SAIDA = sys.argv[1], sys.argv[2]
PAGINA = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'pagina', 'index.html')
PARTE = 200_000  # bytes de HTML por parte

GRUPOS = {
    '01-legislacao-federal': 'Legislação federal',
    '02-legislacao-distrital': 'Legislação distrital',
    '03-portarias-ministeriais': 'Ministério da Saúde e Comissão Intergestores Tripartite',
    '03-resolucoes-cfm': 'Conselho Federal de Medicina',
    '04-resolucoes-anvisa': 'ANVISA',
    '05-referencias-internacionais': 'Referências internacionais',
    '06-resolucoes-conselhos-profissionais': 'Outros conselhos profissionais',
    '07-instrumentos-planejamento': 'Instrumentos de planejamento',
    '08-documentos-tecnicos': 'Documentos técnicos',
    '09-artigos': 'Artigos',
}
SEM_VIGENCIA = ('05-', '09-')
GESTAO = ('07-', '08-')

def plain(t):
    t = re.sub(r'!\[[^\]]*\]\([^)]*\)', '', t)
    t = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', t)
    t = re.sub(r'<[^>]+>', ' ', t)
    t = re.sub(r'[*_`>#|~]+', ' ', t)
    t = re.sub(r'-{3,}', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()

def sem_acento(s):
    return unicodedata.normalize('NFD', s).encode('ascii', 'ignore').decode().lower()

def situacao(pasta, st):
    s = st.strip().strip('"\'').lower()
    if pasta.startswith(SEM_VIGENCIA):
        return 'referencia'
    if pasta.startswith(GESTAO):
        return 'gestao'
    if s.startswith('vigente'):
        return 'vigente'
    if s.startswith('revogad'):
        return 'revogada'
    return 'conferir'

def numeros(titulo, *anos):
    """Formas de busca do número do ato (só o nome, sem a ementa): '386/2017', '386', '9.262/2025' e '9262/2025'."""
    out = set()
    anos = {a for a in anos if a}
    for m in re.finditer(r'n[ºo°]\s*([\d.]+(?:-[A-Z])?)', titulo, re.I):
        n = m.group(1).rstrip('.')
        for x in {n, n.replace('.', '')}:
            out.add(x)
            for a in anos:
                out.add(f'{x}/{a}')
    for m in re.finditer(r'\b(\d[\d.]*)/(\d{4})\b', titulo):
        n = m.group(1)
        out.update({f'{n}/{m.group(2)}', f"{n.replace('.', '')}/{m.group(2)}", n.replace('.', '')})
    return sorted(out)

tax = yaml.safe_load(open(os.path.join(ACERVO, 'taxonomia-temas.yml'), encoding='utf-8'))
TEMAS = {t['slug']: t['nome'] for e in tax['eixos'] for t in e['temas']}

shutil.rmtree(SAIDA, ignore_errors=True)
os.makedirs(os.path.join(SAIDA, 'd'))
md = markdown.Markdown(extensions=['tables', 'sane_lists'])
meta = []
k = 0
arquivos = sorted(f for f in glob.glob(os.path.join(ACERVO, '0*', '**', '*.md'), recursive=True)
                  if not f.endswith('README.md'))
for path in arquivos:
    rel = os.path.relpath(path, ACERVO)
    pasta = rel.split(os.sep)[0]
    s = open(path, encoding='utf-8').read()
    if not s.startswith('---'):
        continue
    fm = yaml.safe_load(s.split('---', 2)[1]) or {}
    did = os.path.basename(path)[:-3]  # nome do arquivo: único mesmo nos pares EN/PT
    resto = s.split('---', 2)[2]
    if '# Conteúdo Integral Transcrito' in resto:
        corpo = resto.split('# Conteúdo Integral Transcrito', 1)[1]
    else:
        corpo = re.split(r'\n# Observações da Conversão', resto)[0]
    corpo = re.split(r'\n# Controle de Integridade', corpo)[0]
    k += 1
    chave_dir = str(k)  # pasta curta da página: d/<k>/ e a/<k>/
    corpo = corpo.replace('../../assets/', 'assets/').replace('../assets/', 'assets/')
    def troca_img(m):
        src = os.path.join(ACERVO, 'assets', m.group(1))
        nome = m.group(1).split('/')[-1]
        if os.path.exists(src):
            dst = os.path.join(SAIDA, 'a', chave_dir, nome)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
        return f'a/{chave_dir}/{nome}'
    corpo = re.sub(r'assets/([^)\s"]+)', troca_img, corpo)
    blocos = [b for b in re.split(r'\n\s*\n', corpo) if b.strip()]
    partes, pb, atual, n = [], [0], '', 0
    toc, arts = [], []
    pagina = None
    anexo = ''
    for b in blocos:
        bs = b.strip()
        m = re.match(r'<!--\s*página\s+(\d+)', bs)
        if m:
            pagina = int(m.group(1))
            continue
        if bs.startswith('<!--'):
            continue
        t = plain(bs)
        h = re.match(r'^(#{1,4})\s+(.+)', bs)
        chave = re.match(r'^(LIVRO|ANEXO|TÍTULO|CAPÍTULO|SEÇÃO|SUBSEÇÃO)\b', t.upper()) if len(t) < 200 else None
        if chave:
            nivel = {'LIVRO': 1, 'ANEXO': 1, 'TÍTULO': 2, 'CAPÍTULO': 3, 'SEÇÃO': 4, 'SUBSEÇÃO': 4}[chave.group(1)]
            toc.append([nivel, t[:160], n])
        elif h:
            toc.append([len(h.group(1)), plain(h.group(2))[:160], n])
        ma = re.match(r'^ANEXO\s+([IVXLCDM]+(?:-[A-Z])?)\b', t)
        if ma:
            anexo = 'Anexo ' + ma.group(1)
        mr = re.match(r'^Art\.?\s*(\d+)\s*([º°o])?(-[A-Z])?', t)
        if mr:
            num = mr.group(1) + ('º' if mr.group(2) else '') + (mr.group(3) or '')
            arts.append([num, anexo, n])
        md.reset()
        html = md.convert(bs).replace('<img ', '<img loading="lazy" ')
        atrib = f' data-p="{pagina}"' if pagina else ''
        atual += f'<div class="b" id="b{n}"{atrib}>{html}</div>\n'
        n += 1
        if len(atual) > PARTE:
            partes.append(atual)
            atual = ''
            pb.append(n)
    if atual:
        partes.append(atual)
    else:
        pb.pop()
    if not partes:
        partes, pb = ['<div class="b" id="b0"><p>Documento sem conteúdo transcrito.</p></div>'], [0]
    os.makedirs(os.path.join(SAIDA, 'd', chave_dir))
    for i, p in enumerate(partes):
        open(os.path.join(SAIDA, 'd', chave_dir, f'{i}.html'), 'w', encoding='utf-8').write(p)
    if toc:
        base = min(x[0] for x in toc) - 1
        for x in toc:
            x[0] = min(4, x[0] - base)
    json.dump({'toc': toc, 'arts': arts}, open(os.path.join(SAIDA, 'd', chave_dir, 'toc.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, separators=(',', ':'))
    titulo = str(fm.get('titulo') or did)
    curto, _, ementa = titulo.partition(' — ')
    pub = str(fm.get('data_publicacao') or '')
    ano = re.search(r'(\d{4})', pub).group(1) if re.search(r'(\d{4})', pub) else None
    st = str(fm.get('status_documental') or '')
    temas = fm.get('temas') or []
    meta.append({
        'id': did, 'k': chave_dir, 'grupo': pasta, 'curto': curto.strip(), 'ementa': ementa.strip(), 'titulo': titulo,
        'tipo': str(fm.get('tipo_documental') or ''), 'publicacao': pub, 'ano': ano,
        'status': st, 'vig': situacao(pasta, st), 'fonte': str(fm.get('fonte_externa') or ''),
        'temas': [[x, TEMAS.get(x, x)] for x in temas], 'idioma': str(fm.get('idioma') or ''),
        'versao': str(fm.get('versao_transcricao') or ''), 'transcricao': str(fm.get('data_transcricao') or ''),
        'partes': len(partes), 'pb': pb, 'palavras': len(corpo.split()),
        'nums': numeros(curto, ano, (re.search(r'(\d{4})\s*$', curto.strip()) or [None, None])[1] if re.search(r'(\d{4})\s*$', curto.strip()) else None), 'chave': sem_acento(f"{titulo} {did} {fm.get('tipo_documental','')}"),
    })
ordem = list(GRUPOS)
meta.sort(key=lambda d: (ordem.index(d['grupo']) if d['grupo'] in ordem else 99, d['curto']))
json.dump({'grupos': GRUPOS, 'docs': meta}, open(os.path.join(SAIDA, 'meta.json'), 'w', encoding='utf-8'),
          ensure_ascii=False, separators=(',', ':'))
shutil.copy2(PAGINA, os.path.join(SAIDA, 'index.html'))
nf = sum(len(f) for _, _, f in os.walk(SAIDA))
tam = sum(os.path.getsize(os.path.join(dp, x)) for dp, _, fs in os.walk(SAIDA) for x in fs)
print(f'{len(meta)} documentos, {nf} arquivos, {tam/1e6:.1f} MB')
