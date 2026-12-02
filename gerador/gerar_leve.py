#!/usr/bin/env python3
"""Gera os dados da página leve da Biblioteca (decisões D029 e D030; etapa E2a).

Uso: python3 gerador/gerar_leve.py <pasta do acervo> <pasta de saída>

A página leve guarda só o código e o catálogo. Texto, figuras, índice de busca e mapa de
dispositivos são lidos do GitHub sob demanda, pelo conector do leitor, em arquivos de até 1 MB.

Saída (gravada no ramo `dados` do repositório biblioteca, pasta `leve/`):
  catalogo.json      fichas dos documentos, fatias do índice e dos mapas, commit do acervo
  diretrizes.md      cópia de agente/DIRETRIZES.md (regras do agente da conversa, versão aprovada)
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


def main():
    commit = subprocess.run(['git', '-C', ACERVO, 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
    tax = yaml.safe_load(open(os.path.join(ACERVO, 'taxonomia-temas.yml'), encoding='utf-8'))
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
        docs.append({
            'id': did, 'arq': rel, 'partes': partes_cat, 'grupo': pasta,
            'curto': curto.strip(), 'ementa': ementa.strip(), 'titulo': titulo,
            'tipo': str(fm.get('tipo_documental') or ''), 'publicacao': pub, 'ano': ano,
            'status': str(fm.get('status_documental') or ''), 'vig': situacao(pasta, fm),
            'esfera': fm.get('esfera'), 'especie': fm.get('especie'), 'natureza': fm.get('natureza'),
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
        })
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
    # diretrizes de leitura normativa do agente: a página as lê do mesmo commit dos dados
    dz = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'agente', 'DIRETRIZES.md')
    if os.path.exists(dz):
        txt = open(dz, encoding='utf-8').read()
        open(os.path.join(SAIDA, 'diretrizes.md'), 'w', encoding='utf-8').write(txt)
        v = re.search(r'\*\*Versão:\*\*\s*([0-9.]+)', txt)
        cat['diretrizes'] = {'arquivo': 'diretrizes.md', 'versao': v.group(1) if v else '',
                             'sha256': hashlib.sha256(txt.encode()).hexdigest()}
    json.dump(cat, open(os.path.join(SAIDA, 'catalogo.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    maior = max(os.path.getsize(os.path.join(dp, x)) for dp, _, fs in os.walk(SAIDA) for x in fs)
    tot = sum(os.path.getsize(os.path.join(dp, x)) for dp, _, fs in os.walk(SAIDA) for x in fs)
    print(f'{len(docs)} documentos, {len(todos)} dispositivos, {len(inv)} termos; '
          f'{len(fatias)} fatias de índice, {len(set(d["mapa"] for d in docs))} de mapas; '
          f'catálogo {os.path.getsize(os.path.join(SAIDA, "catalogo.json")) // 1024} KB; '
          f'total {tot / 1e6:.1f} MB; maior arquivo {maior // 1024} KB')


if __name__ == '__main__':
    main()
