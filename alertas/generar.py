"""Genera alertas.json: oferentes de SECOP II en procesos sin contrato firmado que tienen alguna señal por verificar.

Uso: python3 generar.py SALIDA.json [ANTERIOR.json]   (solo biblioteca estándar; corre a diario en .github/workflows/alertas.yml)

Niveles: A = posible inhabilidad o conflicto que la entidad debería descartar antes de contratar;
         M = patrón de red o antecedente; C = contexto, solo acompaña a una señal A o M.
"""
import gzip, http.client, json, os, re, sys, threading, time, unicodedata, urllib.parse, urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOST = 'www.datos.gov.co'
HOY = (datetime.now(timezone.utc) - timedelta(hours=5)).date()
GRANDES = {'MEDELLIN', 'CALI', 'SANTIAGO DE CALI', 'BARRANQUILLA', 'CARTAGENA', 'CARTAGENA DE INDIAS', 'CUCUTA', 'SAN JOSE DE CUCUTA', 'BUCARAMANGA', 'IBAGUE', 'SOLEDAD', 'SOACHA', 'BELLO',
           'PEREIRA', 'SANTA MARTA', 'VILLAVICENCIO', 'MONTERIA', 'VALLEDUPAR', 'MANIZALES', 'PASTO', 'SAN JUAN DE PASTO', 'NEIVA', 'ARMENIA', 'POPAYAN', 'SINCELEJO', 'PALMIRA', 'ITAGUI', 'ENVIGADO',
           'FLORIDABLANCA', 'TULUA', 'DOSQUEBRADAS', 'BUENAVENTURA', 'TUNJA', 'RIOHACHA', 'BARRANCABERMEJA', 'GIRON', 'YOPAL', 'CARTAGO', 'GUADALAJARA DE BUGA', 'BUGA', 'FLORENCIA', 'QUIBDO', 'SOGAMOSO',
           'DUITAMA', 'FUSAGASUGA', 'FACATATIVA', 'CHIA', 'ZIPAQUIRA', 'PIEDECUESTA', 'MALAMBO', 'RIONEGRO', 'APARTADO', 'TURBO', 'MAICAO', 'MAGANGUE', 'JAMUNDI', 'GIRARDOT', 'IPIALES', 'TUMACO', 'OCANA', 'LORICA', 'YUMBO'}
PISO_NAL = dict(S=26431298)  # 2 % del tope por candidato al Senado de 2026 en lista abierta de 100 (Resolución 203 de 2025 del CNE)
SOCIOS = 5                        # consorcios compartidos entre rivales (y un tercio de los de uno) para que sea señal y no solo contexto
VENTANA, MAXIMO = 30, 90          # días: vista normal y tope para procesos que siguen sin contrato
T0 = time.time()


def log(*a): print(f'[{time.time() - T0:5.0f}s]', *a, flush=True)


# ---------- consultas ----------
hilo = threading.local()


def conexion():
    """Una conexión por hilo, que se reutiliza: abrir cientos seguidas hace que datos.gov.co deje de contestar."""
    c = getattr(hilo, 'c', None)
    if c is None:
        proxy = urllib.request.getproxies().get('https')
        if proxy:
            u = urllib.parse.urlsplit(proxy); c = http.client.HTTPSConnection(u.hostname, u.port, timeout=15); c.set_tunnel(HOST, 443)
        else: c = http.client.HTTPSConnection(HOST, timeout=15)
        c.connect(); c.sock.settimeout(110); hilo.c = c
    return c


def soda(ds, **q):
    ruta = f'/resource/{ds}.json?' + urllib.parse.urlencode({'$' + k: v for k, v in q.items()})
    for i in range(6):
        try:
            c = conexion(); c.request('GET', ruta, headers={'Accept': 'application/json', 'Accept-Encoding': 'gzip'})
            r = c.getresponse(); b = r.read()
            if r.getheader('Content-Encoding') == 'gzip': b = gzip.decompress(b)
            if r.status in (400, 404): raise RuntimeError(b[:300])
            if r.status != 200: raise OSError(f'HTTP {r.status}')
            return json.loads(b)
        except (OSError, http.client.HTTPException, ValueError, EOFError) as e:
            if getattr(hilo, 'c', None): hilo.c.close()
            hilo.c = None
            if i == 5: raise
            if i: log(f'reintento {i} {ds} {type(e).__name__} {str(e)[:60]}'); time.sleep(2 * i)      # el primero suele ser una conexión que el servidor cerró por inactiva


POZO = ThreadPoolExecutor(8)


def varios(fs):
    return list(POZO.map(lambda f: f(), fs))


def lista(vals): return '(' + ','.join("'" + str(v).replace("'", "''") + "'" for v in vals) + ')'


def por_lotes(ds, campo, vals, select, extra='', n=100, group=None):
    vals = sorted(set(vals)); L = 50000
    def uno(lote):
        q = dict(select=select, where=f'{campo} in{lista(lote)}{extra}', limit=L)
        if group: q['group'] = group
        r = soda(ds, **q)
        if len(r) >= L:      # tope alcanzado: se parte el lote para no perder filas
            if len(lote) == 1: log('AVISO tope en', ds, lote); return r
            m = len(lote) // 2; return uno(lote[:m]) + uno(lote[m:])
        return r
    return [x for r in varios([lambda l=vals[i:i + n]: uno(l) for i in range(0, len(vals), n)]) for x in r]


# ---------- limpieza ----------
def nk(s):
    s = unicodedata.normalize('NFD', str(s or '')); s = ''.join(c for c in s if not unicodedata.combining(c))
    return re.sub(r'[^A-Z0-9]+', ' ', s.upper()).strip()


def limpio(s): return re.sub(r'\s+', ' ', str(s or '')).strip()


def dv(n):
    s = sum(int(c) * p for c, p in zip(reversed(n), (3, 7, 13, 17, 19, 23, 29, 37, 41, 43))) % 11
    return str(s if s < 2 else 11 - s)


def doc(s):
    """Documento solo con dígitos, sin ceros iniciales ni dígito de verificación. '' si es relleno."""
    d = re.sub(r'\D', '', str(s or '').split('.0')[0] if re.fullmatch(r'\d+\.0', str(s or '')) else str(s or '')).lstrip('0')
    if len(d) == 10 and d[0] in '89' and dv(d[:9]) == d[9]: d = d[:9]
    if not 5 <= len(d) <= 10 or len(set(d)) <= 2 or d in '1234567890' or d.endswith('00000'): return ''
    if len(d) == 10 and d[0] != '1': return ''
    return d


def natural(d): return bool(d) and (len(d) <= 8 or len(d) == 10)


def variantes(d):
    p = f'{int(d):,}'.replace(',', '.'); v = [d, p, '0' + d]
    return v + ([d + dv(d), f'{d}-{dv(d)}', f'{p}-{dv(d)}'] if not natural(d) else [])


VACIAS = {'SAS', 'S', 'A', 'LTDA', 'DE', 'DEL', 'LA', 'LAS', 'LOS', 'EL', 'Y', 'E', 'BIC', 'SA', 'EN', 'PARA', 'POR', 'CON'}
def tk(s): return {t for t in nk(s).split() if len(t) > 1 and t not in VACIAS}
def sim(a, b):
    A, B = tk(a), tk(b)
    return len(A & B) / min(len(A), len(B)) if A and B else 0
def mismo_nombre(a, b): return nk(a) == nk(b) or (sim(a, b) >= .6 and len(tk(a) & tk(b)) >= min(2, len(tk(a)), len(tk(b))))


GRUPO = re.compile(r'^(CONSORCIO|CONSORCIOS|CONSOR|CONS|UNION TEMPORAL|UNION|UT|U T|PROMESA)\b')
PUBLICA = re.compile(r'^(ALCALDIA|MUNICIPIO|DEPARTAMENTO|GOBERNACION|MINISTERIO|SECRETARIA|EMPRESA SOCIAL DEL ESTADO|E S E|ESE|HOSPITAL|UNIVERSIDAD (NACIONAL|DE |DEL |DISTRITAL|TECNOLOGICA|PEDAGOGICA|MILITAR|POPULAR|SURCOLOMBIANA|INDUSTRIAL)|INSTITUTO (NACIONAL|DEPARTAMENTAL|MUNICIPAL|DISTRITAL|COLOMBIANO|GEOGRAFICO)|INSTITUCION EDUCATIVA|SERVICIOS POSTALES|IMPRENTA NACIONAL|FONDO (DE DESARROLLO LOCAL|NACIONAL|ROTATORIO)|UNIDAD (ADMINISTRATIVA|NACIONAL)|POLICIA|EJERCITO|ARMADA|FUERZA AEREA|AGENCIA|CORPORACION AUTONOMA|SENA|PERSONERIA|CONTRALORIA|EMPRESAS PUBLICAS|EMPRESA (DE SERVICIOS PUBLICOS|INDUSTRIAL Y COMERCIAL)|SOCIEDAD HOTELERA TEQUENDAMA|ASOCIACION DE MUNICIPIOS|RESGUARDO|CABILDO|CANAL REGIONAL|TELEVISION|RADIO TELEVISION|LOTERIA|COLOMBIA TELECOMUNICACIONES|CENTRAL DE INVERSIONES|FINANCIERA DE DESARROLLO|EMPRESA NACIONAL)\b')


# entidades que comparten ordenador por ley: pasar de una a otra no es un traslado
HERMANAS = re.compile(r'\b(PNNC|PARQUES NACIONALES|FONAM|ANLA|DANE|FONDANE)\b')


def fecha(s):
    s = str(s or ''); m = re.match(r'(\d\d)/(\d\d)/(\d{4})', s)
    try: return date(int(m[3]), int(m[2]), int(m[1])) if m else date.fromisoformat(s[:10])
    except ValueError: return None
def dia(d): return f'{d.day}/{d.month}/{d.year}'
def pesos(v):
    v = float(v or 0)
    return ('$' + f'{v / 1e6:,.1f}'.replace(',', '_').replace('.', ',').replace('_', '.').replace(',0', '') + ' millones') if v >= 1e6 else '$' + f'{v:,.0f}'.replace(',', '.')
def numero(x):
    try: return float(x)
    except (TypeError, ValueError): return 0.0
def pl(n, a, b=None): return f'{n:,}'.replace(',', '.') + ' ' + (a if n == 1 else b or a + 's')
SIGLAS = {'SAS', 'S.A.S', 'S.A.S.', 'S.A.', 'SA', 'BIC', 'ESE', 'E.S.E', 'E.S.E.', 'UT', 'II', 'III', 'IV', 'INVIAS', 'SENA', 'ICBF', 'LTDA', 'IDU', 'DIAN', 'ESAP', 'ANI', 'IGAC', 'UARIV', 'USPEC', 'INPEC', 'CENAC'}
def cap(s): return ' '.join(w.upper() if w.upper() in SIGLAS else w.lower() if i and w.upper() in {'DE', 'DEL', 'LA', 'LAS', 'LOS', 'EL', 'Y', 'E', 'EN', 'O', 'PARA', 'POR', 'CON'} else w.capitalize() for i, w in enumerate(limpio(s).split()))


def main(salida, anterior):
    # ---------- 1. procesos que ya abrieron ofertas y siguen sin contrato ----------
    # En wi7w-2nvm la "fecha de registro" es la de publicación del proceso, no la de la oferta:
    # la ventana se cuenta desde la apertura efectiva de ofertas (o el cierre, si no hay apertura).
    ini, fin = HOY - timedelta(MAXIMO), HOY + timedelta(1)
    camposP = ('id_del_portafolio,entidad,nit_entidad,codigo_entidad,departamento_entidad,ciudad_entidad,ordenentidad,referencia_del_proceso,nombre_del_procedimiento,'
               'descripci_n_del_procedimiento,precio_base,modalidad_de_contratacion,tipo_de_contrato,estado_del_procedimiento,adjudicado,nombre_del_proveedor,'
               'nit_del_proveedor_adjudicado,numero_de_lotes,respuestas_al_procedimiento,fecha_de_recepcion_de,fecha_de_apertura_efectiva,urlproceso')
    filas = {}
    def pide(c, a):
        r = soda('p6dx-8zbt', select='id_del_proceso,' + camposP, where=f"{c}>='{a}' and {c}<'{a + timedelta(7)}'", limit=50000)
        if len(r) >= 50000: raise RuntimeError('tope de filas en procesos')
        return r
    for r in varios([lambda a=ini + timedelta(7 * i), c=c: pide(c, a) for i in range(MAXIMO // 7 + 1) for c in ('fecha_de_recepcion_de', 'fecha_de_apertura_efectiva')]):
        for x in r: filas[x['id_del_proceso']] = x
    P = {}
    for x in filas.values():
        ap = (x.get('fecha_de_apertura_efectiva') or x.get('fecha_de_recepcion_de') or '')[:10]
        if not str(ini) <= ap < str(fin) or x.get('modalidad_de_contratacion', '').startswith(('Solicitud', 'Subasta de prueba')): continue
        x['ap'] = ap; k = x['id_del_portafolio']; y = P.get(k)
        if y and (y['adjudicado'] == 'Si') == (x['adjudicado'] == 'Si') and y['ap'] >= ap or y and y['adjudicado'] == 'Si' != x['adjudicado']: continue
        P[k] = x
    log('procesos con ofertas abiertas', len(P))
    if len(P) < 5000: raise SystemExit('Muy pocos procesos: la fuente parece incompleta; no se reemplaza lo publicado.')
    prev = json.load(open(anterior, encoding='utf-8')) if anterior and os.path.exists(anterior) else {}
    firmados = {}
    for x in por_lotes('jbjy-vk9h', 'proceso_de_compra', set(P) | {c['id'] for c in prev.get('procesos', [])}, 'proceso_de_compra,fecha_de_firma,proveedor_adjudicado,documento_proveedor', ' and fecha_de_firma is not null', n=120):
        k = x['proceso_de_compra']
        if k not in firmados or x['fecha_de_firma'] < firmados[k]['fecha_de_firma']: firmados[k] = x
    vivos = [k for k, x in P.items() if k not in firmados and x.get('estado_del_procedimiento') not in ('Cancelado', 'Borrador')]
    log('con contrato firmado', len(firmados), 'sin contrato', len(vivos))

    # ---------- 2. ofertas: la fuente repite cada una por cada cuenta que comparte el NIT, se agrupa por identificador ----------
    O = {}; reservadas = set()
    for ds in ('wi7w-2nvm',):
        for x in por_lotes(ds, 'id_del_proceso_de_compra', vivos, 'identificador_de_la_oferta as i,id_del_proceso_de_compra as p,nombre_proveedor as n,nit_del_proveedor as d,max(valor_de_la_oferta) as v', n=60,
                           group='identificador_de_la_oferta,id_del_proceso_de_compra,nombre_proveedor,nit_del_proveedor'):
            if not x.get('n') or x['n'] == 'Confidencial': reservadas.add(x['p']); continue
            O[x['i']] = dict(id=x['i'], p=x['p'], n=limpio(x['n']), d=doc(x.get('d')), f=P[x['p']]['ap'], v=numero(x.get('v')))
    V = list(O.values()); corte = max(o['f'] for o in V)
    log('ofertas públicas en procesos sin contrato', len(V), 'procesos', len({o['p'] for o in V}), 'última apertura', corte)
    if len(V) < 1000: raise SystemExit('Muy pocas ofertas: la fuente parece incompleta; no se reemplaza lo publicado.')

    # ---------- 3. quién hay detrás de cada oferta ----------
    G = {}; porNombre = defaultdict(set); gruposDe = defaultdict(set)
    for x in soda('ceth-n4bn', select='codigo_grupo as c,nombre_grupo as g,nombre_representante_legal_grupo as r,nit_participante as d,nombre_participante as n,participacion as p,fecha_creaci_n_grupo as f', limit=3000000):
        g = G.setdefault(x['c'], dict(n=limpio(x.get('g')), r=limpio(x.get('r')), f=(x.get('f') or '')[:10], m={}))
        d = doc(x.get('d')); g['m'][d or nk(x.get('n'))] = (limpio(x.get('n')), d, numero(x.get('p')))
        if d: gruposDe[d].add(x['c'])
    for c, g in G.items(): porNombre[nk(g['n'])].add(c)
    log('consorcios', len(G))
    pub = {doc(x.get('nit')) for x in soda('h8rs-jxum', select='nit', limit=20000)} - {''}
    es_publica = lambda n, d: d in pub or bool(PUBLICA.match(nk(n)))
    sin_integrantes = 0
    for o in V:
        cs = porNombre.get(nk(o['n']), set()); o['g'] = bool(GRUPO.match(nk(o['n'])))
        if o['g'] or (len(cs) == 1 and not o['d']):
            # la composición se toma por nombre exacto, solo si un único grupo lo usa y ya existía al abrirse las ofertas
            cs = [c for c in cs if G[c]['f'] and G[c]['f'] <= o['f']]
            cs = [c for c in cs if G[c]['n'] == o['n']] or cs
            o['dudosa'] = len(cs) > 1      # varios grupos con el mismo nombre: se toma el reciente y se avisa
            if len(cs) > 1: cs = [c for c in cs if G[c]['f'] >= str(fecha(o['f']) - timedelta(180))]
            o['g'] = True
            if len(cs) == 1: g = G[cs[0]]; o['c'] = cs[0]; o['r'] = g['r']; o['q'] = list(g['m'].values()); o['d'] = ''
            else: o['q'] = []; o['d'] = ''; sin_integrantes += 1
        else: o['q'] = [(o['n'], o['d'], 0)]
        o['q'] = [(n, d, p) for n, d, p in o['q'] if not es_publica(n, d)]
    docs = {d for o in V for _, d, _ in o['q'] if d}
    log('partes con documento', len(docs), 'consorcios sin composición', sin_integrantes)

    # ---------- 4. historia contractual en SECOP II ----------
    campos = ('id_contrato,documento_proveedor,codigo_proveedor,proveedor_adjudicado,codigo_entidad,nit_entidad,nombre_entidad,fecha_de_firma,'
              'nombre_ordenador_del_gasto as onom,n_mero_de_documento_ordenador_del_gasto as od,nombre_supervisor as snom,n_mero_de_documento_supervisor as sd,'
              'nombre_representante_legal as rn,identificaci_n_representante_legal as rd')
    H = defaultdict(dict); rep = {}; nomDoc = defaultdict(Counter)
    def anota(d, x, grupo):
        f = (x.get('fecha_de_firma') or '')[:10]
        H[d][x['id_contrato']] = (f, str(x.get('codigo_entidad') or ''), doc(x.get('nit_entidad')), limpio(x.get('nombre_entidad')),
                                  doc(x.get('od')), limpio(x.get('onom')), doc(x.get('sd')), limpio(x.get('snom')))
        if not grupo:
            nomDoc[d][limpio(x.get('proveedor_adjudicado'))] += 1
            r = limpio(x.get('rn'))
            if not natural(d) and len(tk(r)) >= 2 and nk(r) not in ('NO DEFINIDO', 'SIN DESCRIPCION') and f > rep.get(d, ('',))[0]:
                rd = doc(x.get('rd')); rep[d] = (f, r, rd if natural(rd) else '')
    firmado = " and fecha_de_firma is not null and fecha_de_firma>='2019-01-01'"
    for x in por_lotes('jbjy-vk9h', 'documento_proveedor', [v for d in docs for v in variantes(d)], campos, firmado, n=300):
        d = doc(x.get('documento_proveedor'))
        if d in docs: anota(d, x, False)
    cod = defaultdict(set)
    for d in docs:
        for c in gruposDe.get(d, ()): cod[c].add(d)
    for x in por_lotes('jbjy-vk9h', 'codigo_proveedor', cod, campos, firmado, n=250):
        for d in cod.get(str(x.get('codigo_proveedor')), ()): anota(d, x, True)
    log('contratos leídos', sum(map(len, H.values())), 'representantes', len(rep), 'con cédula', sum(1 for r in rep.values() if r[2]))

    # funcionarios que firman o supervisan hoy en cada entidad que compra
    ce = {str(P[o['p']].get('codigo_entidad') or '') for o in V} - {''}; desde = HOY - timedelta(365)
    actual = defaultdict(dict)
    for rol, a, b in (('ordena el gasto', 'n_mero_de_documento_ordenador_del_gasto', 'nombre_ordenador_del_gasto'), ('supervisa contratos', 'n_mero_de_documento_supervisor', 'nombre_supervisor')):
        for x in por_lotes('jbjy-vk9h', 'codigo_entidad', ce, f'codigo_entidad as c,{a} as d,{b} as n,max(fecha_de_firma) as f,count(*) as k', f" and fecha_de_firma>='{desde}'", n=80, group=f'codigo_entidad,{a},{b}'):
            d = doc(x.get('d'))
            if natural(d): actual[str(x['c'])].setdefault(d, (rol, limpio(x.get('n')), x['f'][:10]))
    log('entidades con funcionarios actuales', len(actual))

    # ---------- 5. listas de cruce ----------
    reps = {r[2]: r[1] for r in rep.values() if r[2]}
    personas = {d for d in docs if natural(d)} | set(reps)
    siri = defaultdict(list)
    for x in soda('iaeu-rcn6', limit=200000):
        d = doc(x.get('numero_identificacion'))
        if d in personas: siri[d].append(x)
    multas = defaultdict(dict)       # documento -> {acto: (fecha, valor, entidad, caducidad, nombre)}
    for x in soda('4n4q-k399', limit=50000):
        d = doc(x.get('documento_contratista')); f = fecha(x.get('fecha_de_firmeza')) or fecha(x.get('fecha_de_publicacion'))
        if not d or not f or f > HOY or 'PRUEBA' in nk(x.get('nombre_entidad')) or numero(x.get('valor_sancion')) <= 0: continue
        multas[d][nk(x.get('numero_de_resolucion')) + nk(x.get('nombre_entidad'))] = (f, numero(x['valor_sancion']), limpio(x['nombre_entidad']), False, limpio(x.get('nombre_contratista')))
    S2 = [x for x in soda('it5q-hg94', limit=50000) if x.get('estado', '').startswith('Publicado') and x.get('id_contrato', '').startswith('CO1')]
    quien = {x['id_contrato']: x for x in por_lotes('jbjy-vk9h', 'id_contrato', [x['id_contrato'] for x in S2], 'id_contrato,documento_proveedor,codigo_proveedor,proveedor_adjudicado')}
    for x in S2:
        q = quien.get(x['id_contrato']); f = fecha(x.get('fecha_evento')) or fecha(x.get('fecha_carga'))
        cad = 'CADUCIDAD' in nk(x.get('descripcion_otro_tipo_de')); v = numero(x.get('valor'))
        if not q or not f or f > HOY or (v <= 0 and not cad) or not mismo_nombre(q.get('proveedor_adjudicado'), x.get('nombre_proveedor_objeto_de')): continue
        t = (f, v, limpio(x['nombre_entidad_creadora']), cad, limpio(q['proveedor_adjudicado'])); g = G.get(str(q.get('codigo_proveedor')))
        k = nk(x.get('numero_de_acto')) + nk(x['nombre_entidad_creadora'])
        if g:
            for n, d, _ in g['m'].values():
                if d: multas[d][k] = t[:4] + (n,)
        elif doc(q.get('documento_proveedor')): multas[doc(q['documento_proveedor'])][k] = t
    pep = defaultdict(list)
    for x in por_lotes('3qxn-uc22', 'numero_documento', personas, '*', n=200): pep[doc(x.get('numero_documento'))].append(x)
    F = json.load(open(RAIZ + '/funcionarios.json', encoding='utf-8')); func = {}
    for l in F['filas'].split('\n'):
        n, fl, f, d, j = l.split('|', 4); d = doc(d)
        if d not in personas: continue
        puestos = []
        for t in j.split(';'):
            e, c, a = (t.split(',') + ['', '', ''])[:3]
            puestos.append((F['entidades'][int(e, 36)] if e else '', F['cargos'][int(c, 36)] if c else '', 2020 + int(a[0]), 2020 + int(a[1])))
        func[d] = (n.replace('/', ' '), int(fl or 0), date(2000 + int(f[:2]), int(f[2:4]), int(f[4:6])), puestos)
    del F
    aportes = defaultdict(list)
    for arch, el, hasta in (('aportes2023.json', 'territoriales de 2023', 2027), ('aportes2026.json', 'Congreso de 2026', 2030), ('aportes-presidencia2026.json', 'Presidencia de 2026', 2030)):
        A = json.load(open(f'{RAIZ}/{arch}', encoding='utf-8'))
        suma = defaultdict(float); nom = {}
        for a in A['A']:
            c = A['C'][a[2]]; d = doc(a[0])
            if c[5] == 1 and c[2] in 'LGPSC' and a[6] in (0, 1) and d and HOY.year <= hasta: suma[d, a[2]] += a[4]; nom[d, a[2]] = a[1]
        for (d, i), v in suma.items(): aportes[d].append((nom[d, i], A['C'][i] + [''], v, el))
    U = json.load(open(RAIZ + '/utl.json', encoding='utf-8'))
    log('en listas: SIRI', len(siri), 'multas', len(multas), 'PEP', len(pep), 'funcionarios', len(func))

    # ---------- 6. señales ----------
    def ent_igual(a, b):
        gen = {'ALCALDIA', 'MUNICIPIO', 'MUNICIPAL', 'GOBERNACION', 'DEPARTAMENTO', 'ESE', 'EMPRESA', 'SOCIAL', 'ESTADO', 'COLOMBIA'}
        if nk(a) == nk(b): return True
        A, B = tk(a) - gen, tk(b) - gen
        c = A if len(A) <= len(B) else B
        # "alcaldía de X" no es lo mismo que "gobernación de X" ni que "hospital de X"
        t = lambda s: next((k for k, w in (('H', 'HOSPITAL'), ('G', 'GOBERNACION'), ('G', 'DEPARTAMENTO'), ('A', 'ALCALDIA'), ('A', 'MUNICIPIO')) if w in nk(s).split()), '')
        return bool(c) and A & B == c and t(a) == t(b) and (len(c) >= 2 or bool(t(a)))

    def s_siri(d, n, por, S):
        L = [x for x in siri.get(d, []) if mismo_nombre(n, ' '.join(x.get(k) or '' for k in ('primer_nombre', 'segundo_nombre', 'primer_apellido', 'segundo_apellido') if x.get(k) != 'NA'))]
        if not L: return
        vig = None; ult = max((fecha(x.get('fecha_efectos_juridicos')) or date(1990, 1, 1)) for x in L)
        for x in L:
            f = fecha(x.get('fecha_efectos_juridicos')); s = nk(x.get('sanciones'))
            if not f: continue
            dias = numero(x.get('duracion_anos')) * 365.25 + numero(x.get('duracion_mes')) * 30.44 if 'INHABILIDAD' in s else 0
            if 'DESTITUCION' in s: dias = max(dias, 5 * 365.25)
            fin = f + timedelta(dias)
            if dias and fin > HOY and (not vig or fin > vig): vig = fin
        que = ', '.join(sorted({limpio(x['sanciones']).split(' ART')[0].lower() for x in L}))
        S.append(('sancion', 'A' if vig else 'M' if ult > HOY - timedelta(3653) else 'C', 'R', f'{por} tiene sanción disciplinaria en la Procuraduría ({que}), con efectos desde el {dia(ult)}. ' +
                  (f'Según las fechas publicadas, la inhabilidad iría hasta el {dia(vig)}.' if vig else 'Según las fechas publicadas, no se ve una inhabilidad vigente.')))

    def s_multas(d, n, por, S):
        L = sorted((m for m in multas.get(d, {}).values() if mismo_nombre(n, m[4])), reverse=True)
        if not L: return
        cad = [m for m in L if m[3] and m[0] > HOY - timedelta(1826)]
        if cad: S.append(('sancion', 'A', 'R', f'A {por} le figura una caducidad registrada en SECOP II por {cap(cad[0][2])} el {dia(cad[0][0])}. La ley inhabilita cinco años desde la ejecutoria.'))
        L = [m for m in L if m not in cad]
        if L: S.append(('sancion', 'M' if L[0][0] > HOY - timedelta(3653) else 'C', 'R', f'{por} registra {pl(len(L), "multa o sanción contractual", "multas o sanciones contractuales")} en SECOP; la última, de {cap(L[0][2])}, el {dia(L[0][0])}, por {pesos(L[0][1])}.'))

    def s_func(d, n, por, S, pr):
        x = func.get(d)
        if not x or not mismo_nombre(n, x[0]): return
        _, fl, f, J = x; aqui = [j for j in J if ent_igual(j[0], pr['entidad'])]; j = (aqui or sorted(J, key=lambda j: -j[3]))[0]
        rec = f > HOY - timedelta(400); contratista = fl & 2 or any(f.replace(year=f.year - 2) < (fecha(c[0]) or date(1990, 1, 1)) for c in H.get(d, {}).values()) if f.day != 29 else bool(fl & 2)
        cargo = f'{cap(j[1]) or "servidor"} en {cap(j[0])}'
        if fl & 1:
            if aqui and f > HOY - timedelta(731): S.append(('funcionario', 'A', 'R', f'{por} declaró su retiro el {dia(f)} como {cargo}, la misma entidad que ahora compra. La ley limita contratar con ella si el cargo era directivo, asesor o ejecutivo.'))
            else: S.append(('funcionario', 'C', 'R', f'{por} fue servidor público: {cargo}, con retiro declarado el {dia(f)}.'))
        elif rec and not contratista: S.append(('funcionario', 'A', 'R', f'{por} declaró como servidor público el {dia(f)}: {cargo}{", la misma entidad que ahora compra" if aqui else ""}. Quien sigue en el cargo no puede contratar con el Estado.'))
        elif aqui and f > HOY - timedelta(731): S.append(('funcionario', 'M', 'R', f'{por} declaró el {dia(f)} como servidor de la entidad que ahora compra ({cargo}). También figura como contratista: hay que confirmar cuál era su vínculo.'))
        else: S.append(('funcionario', 'C', 'R', f'{por} declaró como servidor público: {cargo} ({j[2] if j[2] == j[3] else f"{j[2]} a {j[3]}"}).'))

    def s_pep(d, n, por, S, pr):
        L = [x for x in pep.get(d, []) if mismo_nombre(n, x.get('nombre_pep') or ' '.join(str(v) for k, v in x.items() if 'nombre' in k and 'entidad' not in k))]
        if not L: return
        aqui = [x for x in L if ent_igual(x.get('nombre_entidad', ''), pr['entidad'])]; x = (aqui or L)[0]
        S.append(('funcionario', 'M' if aqui else 'C', 'R', f'{por} figura en la lista de personas expuestas políticamente: {cap(x.get("denominacion_cargo") or x.get("cargo") or "cargo público")} en {cap(x.get("nombre_entidad"))}{", la entidad que ahora compra" if aqui else ""}.'))

    CAR = dict(L='la Alcaldía', G='la Gobernación', P='la Presidencia', S='un escaño en el Senado', C='un escaño en la Cámara')
    def limite2(c):
        """2 % del tope de gastos (CNE, Resoluciones 0669 y 0670 de 2023): el menor y el mayor que podría tocarle a esa campaña.

        El tope depende del censo electoral, que ninguna fuente de este sitio trae: por debajo del piso no hay inhabilidad;
        por encima del techo sí puede haberla. El techo de alcaldías es el de 100.000 votantes, salvo capitales y ciudades grandes."""
        if c[2] == 'L':
            m = nk(c[6] or c[3])
            return (105149267, 105149267) if m.startswith('BOGOTA') else (2886391, 52615280 if m in GRANDES else 16493668)
        return dict(G=(27845305, 108282095)).get(c[2], (PISO_NAL[c[2]], float('inf')) if c[2] in PISO_NAL else (0, float('inf')))

    def s_aportes(d, n, por, S, pr):
        dep = nk(pr.get('departamento_entidad')).replace('DISTRITO CAPITAL DE ', '').replace(' D C', ''); ciu = nk(pr.get('ciudad_entidad')); ent = nk(pr['entidad'])
        ter = nk(pr.get('ordenentidad')).startswith('TERRITORIAL')
        nac = nk(pr.get('ordenentidad')).startswith('NACIONAL'); deptal = bool(re.search(r'\b(GOBERNACION|DEPARTAMENTO|DEPARTAMENTAL)\b', ent))
        T = []
        for nom, c, v, el in sorted(aportes.get(d, []), key=lambda a: -a[2]):
            if not mismo_nombre(n, nom): continue
            cd = nk(c[3]).replace(' D C', '')
            nivel = {'L': ter and not deptal and cd == dep and nk(c[6] or c[3]).replace(' D C', '') in (ciu, dep if dep == 'BOGOTA' else ciu),
                     'G': ter and deptal and cd == dep, 'P': nac, 'S': nac, 'C': nac}[c[2]]
            prof = 'PRESTACION DE SERVICIOS PROFESIONALES' in nk(pr.get('tipo_de_contrato'))
            piso, techo = limite2(c)
            niv = 'C' if not nivel else 'A' if v >= techo and not prof else 'M'
            lugar = {'L': ' de ' + cap(c[6] or c[3]), 'G': ' de ' + cap(c[3])}.get(c[2], '')
            if v < 1e6: continue
            nota = ('' if niv == 'C' else ' El monto no llega al 2 % del tope de gastos de esa campaña, que es lo que inhabilita; importa por el vínculo.' if v < piso else
                    ' Los contratos de servicios profesionales están exceptuados de la inhabilidad por aportes.' if prof else
                    ' Por el monto, pudo superar el 2 % del tope de gastos de esa campaña, que inhabilita para contratar.' if niv == 'A' else
                    ' La ley inhabilita si superó el 2 % del tope de gastos de esa campaña: hay que confirmar ese tope.')
            T.append((niv, f'{por} aportó {pesos(v)} a la campaña de {cap(c[1])}, candidatura que ganó {CAR[c[2]]}{lugar} ({el})', nota))
        if not T: return
        T.sort(key=lambda t: 'AMC'.index(t[0])); niv, t, nota = T[0]
        S.append(('campana', niv, 'R', t + (f', y a {pl(len(T) - 1, "campaña ganadora más", "campañas ganadoras más")}' if len(T) > 1 else '') + '.' + nota))

    def s_utl(d, n, por, S):
        x = U['personas'].get(d)
        if x and mismo_nombre(n, x[0]):
            v = max(x[1], key=lambda r: r[3] or '9'); S.append(('funcionario', 'C', 'R', f'{por} trabajó en la unidad legislativa de {cap(U["congresistas"][v[0]][0])}{" hasta " + dia(fecha(v[3])) if fecha(v[3]) else ""}.'))

    def s_red(d, n, por, S, o, pr):
        h = H.get(d)
        if not h: return
        if not natural(d) and nomDoc.get(d) and not any(mismo_nombre(n, m) for m in nomDoc[d]): return
        cod, nit = str(pr.get('codigo_entidad') or ''), doc(pr.get('nit_entidad')); f2 = str(HOY - timedelta(730)); par = defaultdict(list)
        for f, c, e, en, od, on, sd, sn in h.values():
            for x, y in {(od, on), (sd, sn)}:
                if x and x != d and x in actual.get(cod, {}): par[x].append((f, c, e, en, y))
        best = []
        for x, L in par.items():
            rol, y, _ = actual[cod][x]; L = [l for l in L if mismo_nombre(y, l[4])]
            if not L or max(L)[0] < f2: continue
            otras = [l for l in L if l[2] != nit and not (HERMANAS.search(nk(l[3])) and HERMANAS.search(nk(pr['entidad'])))]
            if len(otras) >= 3 and nit: best.append((1, len(L), f'{por} tuvo {pl(len(otras), "contrato")} con {cap(y)} en {cap(max(otras)[3])}{" y otras entidades" if len({l[2] for l in otras}) > 1 else ""}. Esa persona ahora {rol} en la entidad que compra.', 'traslado'))
            elif len(L) >= (5 if natural(d) else 10): best.append((0, len(L), f'{por} suma {pl(len(L), "contrato")} firmados o supervisados por {cap(y)}, que hoy {rol} en la entidad que compra; el último, del {dia(fecha(max(L)[0]))}.', 'repite'))
        best.sort(reverse=True)
        for _, _, t, k in best[:2]: S.append((k, 'M', 'R', t))
        aqui = [c for c in h.values() if c[1] == cod and c[0] >= f2]; comp = not re.search(r'DIRECTA|REGIMEN ESPECIAL', nk(pr.get('modalidad_de_contratacion')))
        if len(aqui) >= 5 and comp and o['unica']: S.append(('repite', 'M', 'R', f'{por} es la única oferta que se conoce del proceso y ya firmó {pl(len(aqui), "contrato")} con esta entidad en los últimos dos años.'))
        elif len(aqui) >= 10: S.append(('repite', 'C', 'R', f'{por} firmó {pl(len(aqui), "contrato")} con esta entidad en los últimos dos años.'))

    porP = defaultdict(list)
    for o in V: porP[o['p']].append(o)
    casos = []
    vista = {(c['id'], o['id']): o.get('d1') for c in prev.get('procesos', []) for o in c['o']}
    for p, L in porP.items():
        pr = P[p]; S = {o['id']: [] for o in L}; lotes = numero(pr.get('numero_de_lotes')) > 1
        for o in L: o['unica'] = len(L) == 1 and numero(pr.get('respuestas_al_procedimiento')) <= 1
        for o in L:
            for n, d, _ in o['q']:
                if not d: continue
                por = cap(n); s = S[o['id']]
                if natural(d): s_siri(d, n, por, s); s_func(d, n, por, s, pr); s_pep(d, n, por, s, pr); s_utl(d, n, por, s)
                s_multas(d, n, por, s); s_aportes(d, n, por, s, pr); s_red(d, n, por, s, o, pr)
                r = rep.get(d)
                if r and r[2] and any(mismo_nombre(n, m) for m in nomDoc[d]):
                    por = f'{cap(r[1])}, representante legal de {cap(n)} en su último contrato,'
                    s_siri(r[2], r[1], por, s); s_func(r[2], r[1], por, s, pr); s_pep(r[2], r[1], por, s, pr); s_aportes(r[2], r[1], por, s, pr); s_utl(r[2], r[1], por, s)
        # cruces entre rivales del mismo proceso
        socios = defaultdict(list)
        for i, a in enumerate(L):
            for b in L[i + 1:]:
                A = {d: n for n, d, _ in a['q'] if d}; B = {d: n for n, d, _ in b['q'] if d}
                if nk(a['n']) == nk(b['n']) or (not a['g'] and not b['g'] and A.keys() & B.keys()): continue      # misma oferta corregida o por lotes
                com = A.keys() & B.keys()
                def par(t, niv, reg, f):
                    S[a['id']].append((t, niv, reg, f(b['n']))); S[b['id']].append((t, niv, reg, f(a['n'])))
                if com:
                    q = cap(A[min(com)]); x = 'M' if lotes else 'A'
                    dud = a.get('dudosa') or b.get('dudosa')
                    par('rivales', x, 'I' if dud else 'R', lambda r: f'{q} participa en esta oferta y también en la de {cap(r)}, en el mismo proceso.' + (' Hay varios consorcios con ese nombre: se tomó el más reciente.' if dud else '') + (' El proceso tiene varios lotes: puede ser válido si no compiten por el mismo.' if lotes else ''))
                    continue
                ra = {nk(r): (r, i2) for r, i2 in ([(a.get('r'), '')] if a.get('r') else []) + [rep[d][1:] for d in A if d in rep] + [(n, d) for d, n in A.items() if natural(d)]}
                rb = {nk(r): (r, i2) for r, i2 in ([(b.get('r'), '')] if b.get('r') else []) + [rep[d][1:] for d in B if d in rep] + [(n, d) for d, n in B.items() if natural(d)]}
                mis = [k for k in ra.keys() & rb.keys() if len(k.split()) >= 3 and not (ra[k][1] and rb[k][1] and ra[k][1] != rb[k][1])]
                if mis:
                    k = mis[0]; seguro = ra[k][1] and ra[k][1] == rb[k][1]
                    par('rivales', 'M' if lotes else 'A', 'R' if seguro else 'I', lambda r: f'{cap(ra[k][0])} aparece como representante o titular de esta oferta y de la de {cap(r)}, en el mismo proceso.' + ('' if seguro else ' El cruce es por nombre completo: hay que confirmar la identidad.'))
                    continue
                viejo = str(HOY - timedelta(1826))
                jun = {c for x in A for y in B for c in gruposDe[x] & gruposDe[y] if G[c]['f'] >= viejo}
                if len(jun) >= 2:
                    # fuerza del vínculo: qué parte de los consorcios de uno fueron con el otro (en obra pública casi todos se han cruzado alguna vez)
                    nx = lambda X: len({c for x in X for c in gruposDe[x] if G[c]['f'] >= viejo})
                    z = (len(jun) >= SOCIOS and len(jun) >= min(nx(A), nx(B)) / 3, len(jun))
                    socios[a['id']].append(z + (b['n'],)); socios[b['id']].append(z + (a['n'],))
        for i, q in socios.items():
            q = sorted({cap(n): (z, k, cap(n)) for z, k, n in sorted(q)}.values(), reverse=True); t = '; '.join(f'{n} ({k})' for _, k, n in q[:3]); mas = len(q) - 3
            S[i].append(('socios', 'M' if q[0][0] else 'C', 'R', f'Compite con quienes han sido sus socios en consorcios o uniones temporales de los últimos cinco años (entre paréntesis, cuántos han compartido): {t}{f" y {mas} más" if mas > 0 else ""}.'))
        of = []
        for o in L:
            s = sorted({x[3]: x for x in S[o['id']]}.values(), key=lambda x: 'AMC'.index(x[1]))
            if not s or s[0][1] == 'C': continue
            k = {}; r = []
            for x in s:                                  # máximo cuatro por tipo, para que se lea
                k[x[0]] = k.get(x[0], 0) + 1
                if k[x[0]] <= 4: r.append(list(x))
            gan = pr.get('adjudicado') == 'Si' and (doc(pr.get('nit_del_proveedor_adjudicado')) == o['d'] != '' or nk(pr.get('nombre_del_proveedor')) == nk(o['n']))
            of.append(dict(id=o['id'], n=o['n'], d=o['d'], v=round(o['v']), f=o['f'], w=int(gan), q=[[n, d, round(x, 1)] for n, d, x in o['q']] if o['g'] else [],
                           s=r, l=s[0][1], d1=vista.get((p, o['id'])) or str(HOY)))
        if of:
            of.sort(key=lambda o: ('AM'.index(o['l']), -len(o['s'])))
            casos.append(dict(id=p, r=limpio(pr.get('referencia_del_proceso')), t=limpio(pr.get('descripci_n_del_procedimiento') or pr.get('nombre_del_procedimiento'))[:260], e=limpio(pr['entidad']),
                dep=limpio(pr.get('departamento_entidad')).replace('Distrito Capital de ', ''), c=limpio(pr.get('ciudad_entidad')), m=limpio(pr.get('modalidad_de_contratacion')), b=round(numero(pr.get('precio_base'))),
                a=int(pr.get('adjudicado') == 'Si'), k=len({nk(o['n']) for o in L}), f=max(o['f'] for o in L), u=(pr.get('urlproceso') or {}).get('url', ''), o=of))
    casos.sort(key=lambda c: c['f'], reverse=True)

    # ---------- 7. casos que salen porque ya hay contrato ----------
    sal = {(s['id']): s for s in prev.get('salidas', []) if s['x'] >= str(HOY - timedelta(VENTANA))}
    siguen = {c['id'] for c in casos}
    for c in prev.get('procesos', []):
        x = firmados.get(c['id'])
        if c['id'] in siguen or not x: continue
        gano = [o['n'] for o in c['o'] if nk(o['n']) == nk(x.get('proveedor_adjudicado')) or (o['d'] and o['d'] == doc(x.get('documento_proveedor')))]
        sal[c['id']] = dict(id=c['id'], r=c['r'], e=c['e'], u=c['u'], x=str(HOY), f=x['fecha_de_firma'][:10], n=limpio(x.get('proveedor_adjudicado')), g=int(bool(gano)))
    v30 = str(HOY - timedelta(VENTANA)); rv = [o for o in V if o['f'] >= v30]
    D = dict(hecho=datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), corte=corte, ventana=VENTANA, maximo=MAXIMO,
             revisados=dict(ofertas=len(rv), procesos=len({o['p'] for o in rv}), ofertas_max=len(V), procesos_max=len(porP), sin_composicion=sin_integrantes, reservadas=len(reservadas)),
             procesos=casos, salidas=sorted(sal.values(), key=lambda s: s['x'], reverse=True))
    with open(salida, 'w', encoding='utf-8') as f: json.dump(D, f, ensure_ascii=False, separators=(',', ':'))
    log('casos', len(casos), 'ofertas con alerta', sum(len(c['o']) for c in casos), 'altas', sum(o['l'] == 'A' for c in casos for o in c['o']), 'peso', os.path.getsize(salida))
    log(Counter((s[0], s[1]) for c in casos for o in c['o'] for s in o['s']))
    return D


if __name__ == '__main__': main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
