#!/usr/bin/env python3
"""Gera os dados da página leve da Biblioteca (decisões D029 e D030; etapa E2a).

Uso: python3 gerador/gerar_leve.py <pasta do acervo> <pasta de saída>

A página leve guarda só o código e o catálogo. Texto, figuras, índice de busca e mapa de
dispositivos são lidos do GitHub sob demanda, pelo conector do leitor, em arquivos de até 1 MB.

Saída (gravada no ramo `dados` do repositório biblioteca, pasta `leve/`):
  catalogo.json      fichas dos documentos, fatias do índice e dos mapas, commit do acervo
  diretrizes.md      cópia de agente/DIRETRIZES.md (regras do agente da conversa, versão aprovada)
  sobre/*.md         metodologia e skill de transcrição do menu lateral (pasta sobre/, decisão D044)
  mapas/m<N>.json    por documento: dispositivos [rótulo, arquivo, início, fim]
  indice/f<N>.json   termo -> lista de dispositivos (ids globais, codificados por diferença)

Posições em unidades UTF-16 (as de uma string JavaScript) dentro do arquivo do acervo como o
conector o entrega; `arquivo` 0 é o próprio documento e k >= 1 é a parte k de um documento dividido.
Normalização dos termos: igual à função `termos` da página (sem acento, minúsculas, [a-z0-9]).
"""
import glob, hashlib, json, os, re, subprocess, sys, unicodedata
from datetime import datetime, timezone
import yaml

ACERVO, SAIDA = sys.argv[1], sys.argv[2]
FATIA = 900_000          # bytes por arquivo de índice (limite do GitHub: 1 MB)
MAPA = 200_000           # bytes por arquivo de mapas: menor, porque é lido a cada documento aberto
BLOCO = 3_500            # tamanho máximo de um dispositivo antes de ser dividido em continuações
TRECHO_INI, TRECHO_FIM = '<!-- >>> trecho -->\n', '<!-- <<< trecho -->\n'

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
    '10-protocolos-e-notas-tecnicas': 'Protocolos, manuais e notas técnicas da SES-DF',
    '11-atos-ordinatorios': 'Atos ordinatórios da SES-DF',
}
SEM_VIGENCIA, GESTAO = ('05-', '09-'), ('07-', '08-')
# títulos de capa que se repetem entre documentos: no catálogo, o nome curto passa a ser o que vem depois do travessão
GENERICOS = {'Protocolo de Atenção à Saúde', 'Manual Assistencial', 'Anexo III.A', 'Resolução de Diretoria Colegiada'}
PARADAS = set('''de da do das dos e em no na nos nas a o as os um uma uns umas por pelo pela pelos pelas para com sem
que se ao aos ou ser sua seu suas seus este esta estes estas esse essa isso nao mais como sobre entre ate apos sob
the of and to in for on is are be by with an or at from as this that it'''.split())


def sem_acento(s):
    return unicodedata.normalize('NFD', s).encode('ascii', 'ignore').decode().lower()


def termos(texto):
    texto = re.sub(r'!\[[^\]]*\]\([^)]*\)|\]\([^)]*\)|<!--.*?-->', ' ', texto)
    return [t for t in re.findall(r'[a-z0-9]+', sem_acento(texto)) if (len(t) > 1 or t.isdigit()) and t not in PARADAS]


def u16(s):
    return len(s.encode('utf-16-le')) // 2


def hierarquia_de(fm, H):
    """Camada, ramo e sub-ramo pela árvore da força normativa (hierarquia.yml do acervo, D050 a D056)."""
    if not H:
        return None, None, None
    casa = lambda v, c: c is None or v == c or (isinstance(c, list) and v in c)
    cam = next((r['camada'] for r in H['regras']
                if casa(fm.get('natureza'), r.get('natureza')) and casa(fm.get('especie'), r.get('especie'))), None)
    org = H.get('orgaos', {}).get(fm.get('orgao_emissor') or '')
    ramo = org['ramo'] if org else H.get('ramo_por_esfera', {}).get(fm.get('esfera'))
    sub = org.get('subramo') if org and cam == 'D' else None
    return cam, ramo, sub


def situacao(pasta, fm):
    v = (fm.get('vigencia') or {}).get('situacao') if isinstance(fm.get('vigencia'), dict) else None
    if v:
        return str(v)
    s = str(fm.get('status_documental') or '').strip().strip('"\'').lower()
    if pasta.startswith(SEM_VIGENCIA) or pasta.startswith(GESTAO):
        return 'sem-vigencia-normativa'
    if s.startswith('vigente'):
        return 'vigente'
    if s.startswith('parcialmente revogad'):
        return 'parcialmente-revogada'
    if s.startswith('revogad'):
        return 'revogada'
    return 'nao-verificada'


def numeros(titulo, *anos):
    out, anos = set(), {a for a in anos if a}
    for m in re.finditer(r'n[ºo°]\s*([\d.]+(?:-[A-Z])?)', titulo, re.I):
        n = m.group(1).rstrip('.')
        for x in {n, n.replace('.', '')}:
            out.add(x)
            out.update(f'{x}/{a}' for a in anos)
    for m in re.finditer(r'\b(\d[\d.]*)/(\d{4})\b', titulo):
        n = m.group(1)
        out.update({f'{n}/{m.group(2)}', f"{n.replace('.', '')}/{m.group(2)}", n.replace('.', '')})
    return sorted(out)


R_ART = re.compile(r'^(?:~~|\*\*)*\s*Art\.?\s*(\d+)\s*([º°o])?(-[A-Z])?', re.I)
R_ROT = re.compile(r'^(?:~~|\*\*)*\s*(LIVRO|ANEXO|T[ÍI]TULO|CAP[ÍI]TULO|SE[ÇC][ÃA]O|SUBSE[ÇC][ÃA]O)\b(.*)', re.I)
R_ANEXO = re.compile(r'^(?:#+\s*)?(?:~~|\*\*)*\s*ANEXO\s+([0-9IVXLCDM]+(?:-[A-Z])?)(?:\s+DO\s+ANEXO\s+([IVXLCDM]+(?:-[A-Z])?))?', re.I)


def limpa(s, n=120):
    s = re.sub(r'^#+\s*', '', s.strip())
    s = re.sub(r'[*~_`]+', '', s).strip()
    return s[:n] + ('…' if len(s) > n else '')


def dispositivos(texto, base, arq, estado):
    """Divide `texto` (que começa na posição UTF-16 `base` do arquivo `arq`) em dispositivos."""
    linhas = texto.splitlines(keepends=True)
    out, pos, atual = [], base, None
    def fecha(fim):
        if atual and fim > atual[2]:
            out.append([atual[0], arq, atual[2], fim, atual[3]])
    cerca = False
    for l in linhas:
        if l.startswith('```'):
            cerca = not cerca
        novo = None
        if not cerca and not l.startswith('|'):
            ma = R_ANEXO.match(l)
            if ma and len(l) < 220:
                estado['anexo'] = 'Anexo ' + ma.group(1).upper() + (f' do Anexo {ma.group(2).upper()}' if ma.group(2) else '')
            m = R_ART.match(l)
            if m:
                num = m.group(1) + ('º' if m.group(2) and int(m.group(1)) < 10 else '') + (m.group(3) or '').upper()
                novo = (f"{estado['anexo']}, " if estado['anexo'] else '') + f'art. {num}'
            elif (re.match(r'^#{1,6} ', l) or (R_ROT.match(l) and len(l) < 220)):
                novo = limpa(l)
        if novo:
            fecha(pos)
            atual = [novo, arq, pos, '']
            estado['ultimo'] = novo
        elif atual is None:
            ult = estado.get('ultimo')
            atual = [(ult.split(' (cont.)')[0] + ' (cont.)') if ult else 'Preâmbulo', arq, pos, '']
        atual[3] += l
        pos += u16(l)
        if len(atual[3]) > BLOCO and l.strip() == '':
            fecha(pos)
            atual = [atual[0].split(' (cont.)')[0] + ' (cont.)', arq, pos, '']
    fecha(pos)
    return out  # [rótulo, arquivo, início, fim, texto]


LOTES6 = {'1': 'Regulação e urgência', '2': 'Protocolos assistenciais vigentes', '3': 'Vigentes em atualização',
          '4': 'Demais notas da SES-DF', '5': 'Revogados', '6': 'Referências da CPPAS'}


def sem_md(t):
    t = re.sub(r'`([^`]*)`', r'\1', t)
    t = re.sub(r'\*\*([^*]*)\*\*', r'\1', t)
    t = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', t)
    return t.replace('*', '').strip()


def sobre(cat):
    """Menu lateral (D044): sobre a ferramenta, metodologia, skill de transcrição, rotinas e relatórios."""
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'sobre')
    if not os.path.exists(os.path.join(base, 'sobre.yml')):
        return
    y = yaml.safe_load(open(os.path.join(base, 'sobre.yml'), encoding='utf-8'))
    os.makedirs(os.path.join(SAIDA, 'sobre'), exist_ok=True)
    out = {'proposta': y['proposta'], 'autor': y['autor'], 'versoes': y['versoes'],
           'metodologia': y['metodologia'], 'arquivos': {}}
    for k in ('caminho', 'fontes', 'camadas', 'revisao', 'autonomia', 'skill_secoes'):
        if k in y:
            out[k] = y[k]
    for nome in ('metodologia.md', 'skill-transcricao.md'):
        if os.path.exists(os.path.join(base, nome)):
            txt = open(os.path.join(base, nome), encoding='utf-8').read()
            open(os.path.join(SAIDA, 'sobre', nome), 'w', encoding='utf-8').write(txt)
            out['arquivos'][nome.split('.')[0].split('-')[0]] = 'sobre/' + nome
    # skill: versão, estrutura pelos títulos, princípios e histórico
    sk = os.path.join(base, 'skill-transcricao.md')
    if os.path.exists(sk):
        linhas = open(sk, encoding='utf-8').read().split('\n')
        v = next((re.search(r'(v[0-9.]+)\s*—\s*(\d{4}-\d{2}-\d{2})', l) for l in linhas if l.startswith('**Versão:**')), None)
        est, hist, princ, cerca, sec, i = [], [], [], False, '', 0
        while i < len(linhas):
            l = linhas[i]
            if l.startswith('```'):
                cerca = not cerca
            elif not cerca and re.match(r'^#{2,4} ', l):
                nivel = len(l.split(' ')[0]); tit = sem_md(l[nivel + 1:]); sec = tit if nivel == 2 else sec
                if sec in ('Instruções de Execução', 'Protocolo de Exceção — Arquivo Original Inutilizável (§3.1)') and nivel >= 3 or nivel == 2 and tit.startswith('Protocolo de Exceção'):
                    res, j, c2 = '', i + 1, False
                    while j < len(linhas) and not re.match(r'^#{1,4} ', linhas[j]):
                        t = linhas[j].strip()
                        if t.startswith('```'):
                            c2 = not c2
                        elif not c2 and t and not t.startswith(('|', '-', '>', '<', '---')) and not re.match(r'^\d+\.', t):
                            res = sem_md(t); break
                        j += 1
                    if len(res) > 220:
                        res = res[:217].rsplit(' ', 1)[0] + '…'
                    est.append([nivel, tit, res])
            elif not cerca and sec == 'Histórico de Versões' and re.match(r'^\| v\d', l):
                c = [x.strip() for x in l.strip('|').split('|')]
                hist.append([c[0], '/'.join(c[1].split('-')[::-1]), sem_md(c[2])])
            elif not cerca and sec == 'Princípios Fundamentais' and l.startswith('| **'):
                c = [x.strip() for x in l.strip('|').split('|')]
                princ.append([sem_md(c[0]), sem_md(c[1])])
            i += 1
        hist.sort(key=lambda h: [int(x) for x in h[0][1:].split('.')], reverse=True)
        # tópicos expansíveis: cada passo e cada seção do arquivo apontam títulos da skill; a página mostra
        # o texto dessas seções ao abrir o tópico. Título que não existe mais na skill é avisado aqui.
        cerca, titulos = False, set()
        for l in linhas:
            if l.strip().startswith('```'):
                cerca = not cerca
            elif not cerca and re.match(r'^#{2,4} ', l):
                t = sem_md(l.split(' ', 1)[1])
                titulos.update((t, t.split(' — ')[0]))
        for k in ('skill_passos', 'skill_secoes'):
            for item in y.get(k, []):
                for t in (item[2] if len(item) > 2 else []):
                    if t not in titulos:
                        print(f'aviso: {k} "{item[0]}" aponta "{t}", que não existe na skill', file=sys.stderr)
        out['skill'] = {'versao': v.group(1) if v else '', 'data': '/'.join(v.group(2).split('-')[::-1]) if v else '',
                        'passos': y.get('skill_passos', []), 'estrutura': est, 'historico': hist, 'principios': princ}
    # rotinas: descrição do sobre.yml e situação da última leitura das tarefas agendadas
    rj = os.path.join(base, 'rotinas.json')
    sit = json.load(open(rj, encoding='utf-8')) if os.path.exists(rj) else {'tarefas': {}}
    out['rotinas'] = [dict(r, **sit['tarefas'].get(r['id'], {})) for r in y.get('rotinas', [])]
    out['rotinas_em'] = sit.get('situacao_em')
    # Onda 6: obras baixadas (sem anexos) por lote, transcritas e pendentes
    mf = os.path.join(ACERVO, 'revisoes', 'ONDA-6-MANIFESTO.tsv')
    if os.path.exists(mf):
        import csv
        lotes = {}
        for r in csv.DictReader(open(mf, encoding='utf-8'), delimiter='\t'):
            if r.get('anexo_de') or r.get('situacao') != 'baixado':
                continue
            t = r.get('transcricao') or ''
            k = lotes.setdefault(r.get('lote') or '?', [0, 0, 0])
            k[0] += 1
            if t.startswith('ja-no-acervo'):
                k[2] += 1
            elif t and t != 'pendente':
                k[1] += 1
        out['onda6'] = [[l, LOTES6.get(l, 'Lote ' + l), *lotes[l]] for l in sorted(lotes)]
    # relatórios de revisão, de busca temática e o inventário da Onda 6
    rel = []
    for f in sorted(glob.glob(os.path.join(ACERVO, 'revisoes', '*.md')), reverse=True):
        nome = os.path.basename(f)
        if not re.match(r'^(REVISAO-\d|BUSCA-TEMATICA-|INVENTARIO-)', nome):
            continue
        tit = next((sem_md(l[2:]) for l in open(f, encoding='utf-8') if l.startswith('# ')), nome)
        m = re.search(r'(\d{4})-(\d{2})-(\d{2})', nome)
        rel.append(['revisoes/' + nome, tit, f'{m.group(3)}/{m.group(2)}/{m.group(1)}' if m else ''])
    rel.sort(key=lambda r: r[2].split('/')[::-1] if r[2] else ['0'], reverse=True)
    out['relatorios'] = rel
    cat['sobre'] = out


LINGUAS = (('portugu', 'POR'), ('ingl', 'ENG'), ('espanh', 'ESP'), ('franc', 'FRA'))


def lingua(idioma):
    t = sem_acento(str(idioma or '')).lower()
    return next((c for k, c in LINGUAS if t.startswith(k)), '')


def obras_bilingues(docs):
    """Pares original e tradução (mesmo id_documento, documento_par recíproco) viram uma obra só.
    A versão em português fica como a obra (catálogo, filtros e busca por nome em português);
    a outra continua no catálogo, com 'par_de', para o texto, o mapa e o índice do texto integral."""
    por_arq = {d['arq']: d for d in docs}
    for d in docs:
        par = d.pop('_par')
        d['_alvo'] = por_arq.get(os.path.dirname(d['arq']) + '/' + par) if par else None
    for d in docs:
        o = d['_alvo']
        if not o or o.get('_alvo') is not d or d.get('par_de') or d.get('lg'):
            continue
        a, b = (d, o) if d['_lg'] == 'POR' or (o['_lg'] != 'POR' and d['_orig']) else (o, d)
        versoes = sorted([a, b], key=lambda x: (x['_lg'] != 'POR', x['_lg']))
        a['lg'] = [[x['_lg'] or '?', x['id'], 1 if x['_orig'] else 0] for x in versoes]
        b['par_de'] = a['id']
        a['chave'] = sem_acento(a['chave'] + ' ' + b['titulo'] + ' ' + b['id'])
        a['nums'] = sorted(set(a['nums']) | set(b['nums']))
    for d in docs:
        for k in ('_alvo', '_lg', '_orig'):
            d.pop(k, None)


def main():
    commit = subprocess.run(['git', '-C', ACERVO, 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
    tax = yaml.safe_load(open(os.path.join(ACERVO, 'taxonomia-temas.yml'), encoding='utf-8'))
    hq_arq = os.path.join(ACERVO, 'hierarquia.yml')
    H = yaml.safe_load(open(hq_arq, encoding='utf-8')) if os.path.exists(hq_arq) else None
    sem_camada = []
    temas_nome = {t['slug']: t['nome'] for e in tax['eixos'] for t in e['temas']}
    arquivos = sorted(f for f in glob.glob(os.path.join(ACERVO, '[0-9][0-9]-*', '**', '*.md'), recursive=True)
                      if not f.endswith('README.md') and '--PARTE-' not in os.path.basename(f))
    docs, todos = [], []          # todos: dispositivos de todos os documentos, em ordem (id global = posição)
    for path in arquivos:
        rel = os.path.relpath(path, ACERVO).replace(os.sep, '/')
        pasta = rel.split('/')[0]
        s = open(path, encoding='utf-8', newline='').read()
        if not s.startswith('---'):
            continue
        fm = yaml.safe_load(s.split('---', 2)[1]) or {}
        did = os.path.basename(path)[:-3]
        estado = {'anexo': ''}
        div = fm.get('divisao') if isinstance(fm.get('divisao'), dict) else None
        lista = []
        if div and div.get('dividido'):
            partes = [p['arquivo'] for p in div['partes']]
            for k, p in enumerate(partes, 1):
                t = open(os.path.join(os.path.dirname(path), p), encoding='utf-8', newline='').read()
                a = t.index(TRECHO_INI) + len(TRECHO_INI)
                b = t.index(TRECHO_FIM, a)
                if k == 1:
                    estado['base0'] = u16(t[:a])
                lista += dispositivos(t[a:b], u16(t[:a]), k, estado)
            partes_cat = [{'arq': os.path.dirname(rel) + '/' + p['arquivo'], 'abr': p['abrangencia']} for p in div['partes']]
        else:
            marca = '# Conteúdo Integral Transcrito'
            if marca in s:
                a = s.index(marca)
                a = s.index('\n', a) + 1
            else:
                a = s.index('\n---', 3) + 5
            b = s.find('\n# Controle de Integridade', a)
            b = len(s) if b < 0 else b + 1
            estado['base0'] = u16(s[:a])
            lista = dispositivos(s[a:b], u16(s[:a]), 0, estado)
            partes_cat = None
        u0 = len(todos)
        todos += lista
        titulo = str(fm.get('titulo') or did)
        curto, _, ementa = titulo.partition(' — ')
        if curto.strip() in GENERICOS and ementa.strip():   # rótulo genérico da capa: o nome está depois do travessão
            curto, ementa = ementa, curto
        pub = str(fm.get('data_publicacao') or '')
        ano = (re.search(r'(\d{4})', pub) or [None, None])[1] if re.search(r'(\d{4})', pub) else None
        ano_t = re.search(r'(\d{4})\s*$', curto.strip())
        po = fm.get('publicacao_oficial') if isinstance(fm.get('publicacao_oficial'), dict) else {}
        cam, ramo, sub = hierarquia_de(fm, H)
        if H and not cam:
            sem_camada.append(rel)
        docs.append({
            'id': did, 'arq': rel, 'partes': partes_cat, 'grupo': pasta,
            'curto': curto.strip(), 'ementa': ementa.strip(), 'titulo': titulo,
            'tipo': str(fm.get('tipo_documental') or ''), 'publicacao': pub, 'ano': ano,
            'status': str(fm.get('status_documental') or ''), 'vig': situacao(pasta, fm),
            'esfera': fm.get('esfera'), 'especie': fm.get('especie'), 'natureza': fm.get('natureza'),
            'cam': cam, 'ramo': ramo, 'sub': sub,
            'orgao': fm.get('orgao_emissor') if fm.get('orgao_emissor') in ((H or {}).get('orgaos') or {}) else None,
            'unid': str(fm.get('unidade_emissora') or ''),
            'publicado': po.get('publicado') if po else None,
            'fonte': str(fm.get('fonte_externa') or ''),
            'temas': [[x, temas_nome.get(x, x)] for x in (fm.get('temas') or [])],
            'subtemas': list(fm.get('subtemas') or []),
            'rel': [[r.get('tipo'), r.get('referencia'), r.get('alvo'), r.get('dispositivo')]
                    for r in (fm.get('relacoes') or []) if isinstance(r, dict)],
            'conf': ([str((fm.get('vigencia') or {}).get('verificada_em') or ''), str((fm.get('vigencia') or {}).get('fonte_verificacao') or '')]
                     if isinstance(fm.get('vigencia'), dict) else None),
            'idioma': str(fm.get('idioma') or ''), 'versao': str(fm.get('versao_transcricao') or ''),
            'transcricao': str(fm.get('data_transcricao') or ''),
            'nums': numeros(curto, ano, ano_t.group(1) if ano_t else None),
            'chave': sem_acento(f"{titulo} {did} {fm.get('tipo_documental', '')}"),
            'u0': u0, 'nu': len(lista),
            '_par': str(fm.get('documento_par') or '').strip(), '_lg': lingua(fm.get('idioma')),
            '_orig': str(fm.get('versao_idioma') or '').strip().lower().startswith('original'),
        })
    obras_bilingues(docs)
    # índice invertido: termo -> ids globais
    inv = {}
    for g, d in enumerate(todos):
        for t in set(termos(d[0] + ' ' + d[4])):
            inv.setdefault(t, []).append(g)
    os.makedirs(os.path.join(SAIDA, 'indice'), exist_ok=True)
    os.makedirs(os.path.join(SAIDA, 'mapas'), exist_ok=True)
    fatias, atual, tam, n = [], {}, 0, 0
    def grava_f():
        nonlocal atual, tam, n
        if atual:
            nome = f'indice/f{n}.json'
            json.dump(atual, open(os.path.join(SAIDA, nome), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
            ks = sorted(atual)
            fatias.append([ks[0], ks[-1], nome])
            n += 1
        atual, tam = {}, 0
    for t in sorted(inv):
        ids = inv[t]
        dif = [ids[0]] + [ids[i] - ids[i - 1] for i in range(1, len(ids))]
        tamanho = len(json.dumps({t: dif}, separators=(',', ':')).encode())
        if atual and tam + tamanho > FATIA:
            grava_f()
        atual[t] = dif
        tam += tamanho
    grava_f()
    # mapas de dispositivos, agrupados por documento em arquivos de até FATIA
    mapas, atual, tam, n = [], {}, 0, 0
    def grava_m():
        nonlocal atual, tam, n
        if atual:
            nome = f'mapas/m{n}.json'
            json.dump(atual, open(os.path.join(SAIDA, nome), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
            n += 1
        atual, tam = {}, 0
    for i, d in enumerate(docs):
        m = [x[:4] for x in todos[d['u0']:d['u0'] + d['nu']]]
        tamanho = len(json.dumps(m, ensure_ascii=False).encode())
        if atual and tam + tamanho > MAPA:
            grava_m()
        atual[d['id']] = m
        d['mapa'] = f'mapas/m{n}.json'
        tam += tamanho
    grava_m()
    ordem = list(GRUPOS)
    cat = {
        'versao': 'leve-1', 'gerado_em': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'acervo': {'repo': 'victorarimatea/doc-governanca-ses-df', 'commit': commit},
        'grupos': GRUPOS, 'documentos': docs, 'dispositivos': len(todos), 'termos': len(inv),
        'indice': fatias, 'paradas': sorted(PARADAS),
        # taxonomia: eixos e temas na ordem do acervo (filtros e página do tema, etapa E3)
        'taxonomia': {'versao': str(tax.get('versao') or ''),
                      'eixos': [{'codigo': e.get('codigo'), 'nome': e.get('nome'),
                                 'temas': [[t['slug'], t['nome'], t.get('codigo', ''),
                                            [[u['slug'], u['nome'], u.get('codigo', '')] for u in t.get('subtemas') or []]]
                                           for t in e['temas']]}
                                for e in tax['eixos']]},
    }
    # árvore da força normativa (D050 a D056): a página agrupa, filtra e explica por ela
    if H:
        cat['hierarquia'] = {
            'versao': str(H.get('versao') or ''),
            'camadas': [[c['codigo'], c['nome'], c.get('descricao', ''), bool(c.get('lateral')), c.get('forca', '')] for c in H['camadas']],
            'ramos': [[r['codigo'], r['nome']] for r in H['ramos']],
            'subramos': H.get('subramos') or {},
            'orgaos': {k: v['nome'] for k, v in (H.get('orgaos') or {}).items()},
        }
        for r in sem_camada:
            print('AVISO: documento sem camada na árvore da força normativa:', r)
    # diretrizes de leitura normativa do agente: a página as lê do mesmo commit dos dados
    dz = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'agente', 'DIRETRIZES.md')
    if os.path.exists(dz):
        txt = open(dz, encoding='utf-8').read()
        open(os.path.join(SAIDA, 'diretrizes.md'), 'w', encoding='utf-8').write(txt)
        v = re.search(r'\*\*Versão:\*\*\s*([0-9.]+)', txt)
        cat['diretrizes'] = {'arquivo': 'diretrizes.md', 'versao': v.group(1) if v else '',
                             'sha256': hashlib.sha256(txt.encode()).hexdigest()}
    sobre(cat)
    json.dump(cat, open(os.path.join(SAIDA, 'catalogo.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    maior = max(os.path.getsize(os.path.join(dp, x)) for dp, _, fs in os.walk(SAIDA) for x in fs)
    tot = sum(os.path.getsize(os.path.join(dp, x)) for dp, _, fs in os.walk(SAIDA) for x in fs)
    print(f'{len(docs)} documentos, {len(todos)} dispositivos, {len(inv)} termos; '
          f'{len(fatias)} fatias de índice, {len(set(d["mapa"] for d in docs))} de mapas; '
          f'catálogo {os.path.getsize(os.path.join(SAIDA, "catalogo.json")) // 1024} KB; '
          f'total {tot / 1e6:.1f} MB; maior arquivo {maior // 1024} KB')


if __name__ == '__main__':
    main()
