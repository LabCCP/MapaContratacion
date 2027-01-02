"""Genera tablero.json: el resumen de todos los años de SECOP II que usa secop2.html.

Uso: python3 generar.py SALIDA.json   (solo biblioteca estándar; corre a diario en .github/workflows/tablero.yml)

Por qué existe: pedir todos los años de una vez a datos.gov.co tarda cerca de un minuto o no contesta. Año por año sí
responde, y lo que se puede sumar (contratos, valor, meses, departamentos, modalidades, entidades) se guarda aquí por
año para que el navegador arme cualquier combinación. Lo que no se puede sumar (proveedores por número de entidades y
parejas que se repiten) se guarda ya calculado para cada año, para todos los años y para cada departamento.
Si un control no cuadra, el programa termina con error y queda publicada la versión anterior.
"""
import gzip, http.client, json, os, re, sys, threading, time, unicodedata, urllib.parse, urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOST, C2 = 'www.datos.gov.co', 'jbjy-vk9h'
HOY = (datetime.now(timezone.utc) - timedelta(hours=5)).date()
Y0 = 2015                                   # primer año con contratos firmados en SECOP II
TODOS = list(range(Y0, HOY.year + 1))
TOPE = 'valor_del_contrato < 1000000000000'  # mismo corte del tablero: de 1 billón en adelante casi siempre es error de digitación
DIRECTA = "modalidad_de_contratacion like 'Contrataci_n _irecta%'"   # la fuente escribe «Contratación directa» y «Contratación Directa (con ofertas)»
T0 = time.time()

# Nombre del grupo cuando un mismo NIT tiene muchas cuentas en SECOP II, y otros nombres con los que la gente busca.
GRUPOS = {'899999034': 'SENA', '899999061': 'Bogotá D.C. (secretarías, alcaldías locales y demás dependencias)', '899999239': 'ICBF',
          '899999067': 'Contraloría General de la República', '899999069': 'Instituto Colombiano Agropecuario, ICA',
          '890399011': 'Alcaldía de Santiago de Cali', '890399029': 'Gobernación del Valle del Cauca', '899999114': 'Gobernación de Cundinamarca',
          '830115226': 'Ministerio del Trabajo', '899999027': 'DANE', '800141644': 'Armada Nacional', '800072977': 'FONDANE', '899999004': 'IGAC'}
ALIAS = {'899999034': 'Servicio Nacional de Aprendizaje SENA', '899999239': 'Instituto Colombiano de Bienestar Familiar ICBF',
         '899999067': 'Contraloria General de la Republica CGR', '830115226': 'Mintrabajo', '899999027': 'Departamento Administrativo Nacional de Estadistica DANE',
         '899999004': 'Instituto Geografico Agustin Codazzi IGAC', '899999061': 'Alcaldia Mayor de Bogota Distrito Capital', '899999114': 'Departamento de Cundinamarca',
         '890399029': 'Departamento del Valle del Cauca', '800215807': 'Instituto Nacional de Vias'}


def log(*a): print(f'[{time.time() - T0:5.0f}s]', *a, flush=True)


hilo = threading.local()


def conexion():
    """Una conexión por hilo, que se reutiliza."""
    c = getattr(hilo, 'c', None)
    if c is None:
        proxy = urllib.request.getproxies().get('https')
        if proxy:
            u = urllib.parse.urlsplit(proxy); c = http.client.HTTPSConnection(u.hostname, u.port, timeout=15); c.set_tunnel(HOST, 443)
        else: c = http.client.HTTPSConnection(HOST, timeout=15)
        c.connect(); c.sock.settimeout(170); hilo.c = c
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
            log(f'reintento {i + 1} {ds} {type(e).__name__} {str(e)[:60]}'); time.sleep(4 * i)


# ---------- limpieza ----------
def nn(s):
    s = unicodedata.normalize('NFD', str(s or '')); s = ''.join(c for c in s if not unicodedata.combining(c)).upper()
    return re.sub(r'\s+', ' ', re.sub(r'[^A-Z ]', ' ', s)).strip()


def dv(n):
    s = sum(int(c) * p for c, p in zip(reversed(n), (3, 7, 13, 17, 19, 23, 29, 37, 41))) % 11
    return s if s < 2 else 11 - s


def nit(s):
    """NIT de 9 dígitos: muchas cuentas lo traen con el dígito de verificación pegado."""
    n = re.sub(r'\D', '', str(s or ''))
    return n[:9] if len(n) == 10 and n[0] in '89' and dv(n[:9]) == int(n[9]) else n


def limpio(s):
    """Quita los asteriscos, barras y puntos sueltos con que las entidades marcan sus cuentas."""
    s = re.sub(r'\s+', ' ', str(s or '').replace(';', ',')).strip()
    s = re.sub(r'[\s*+/_\-]+$', '', s); s = re.sub(r'(?<=\w{3})\.+$', '', s)
    m = re.fullmatch(r'\(([^()]*)\)', s)
    return m[1] if m else s


def firma(y): return f"fecha_de_firma between '{y}-01-01T00:00:00' and '{y}-12-31T23:59:59' and {TOPE}"


SUMA = f"count(*) as n,sum(valor_del_contrato) as v,sum(case({DIRECTA},1,true,0)) as nd,sum(case({DIRECTA},valor_del_contrato,true,0)) as vd"
PUB = re.compile(re.search(r'^const PUB=/(.+)/;$', open(f'{RAIZ}/secop2.html', encoding='utf-8').read(), re.M)[1])   # la misma lista de empresas públicas de la página
num = lambda x: int(round(float(x or 0)))


def por_ano(y):
    w = firma(y)
    for intento in range(3):
        ent = soda(C2, select='codigo_entidad,nombre_entidad,nit_entidad,departamento,ciudad,' + SUMA, where=w, group='codigo_entidad,nombre_entidad,nit_entidad,departamento,ciudad', limit=50000)
        mes = soda(C2, select='departamento,date_trunc_ym(fecha_de_firma) as m,count(*) as n,sum(valor_del_contrato) as v', where=w, group='departamento,m', limit=50000)
        mod = soda(C2, select='departamento,modalidad_de_contratacion as t,count(*) as n,sum(valor_del_contrato) as v', where=w, group='departamento,t', limit=50000)
        adi = soda(C2, select='departamento,count(*) as n', where=w + ' and dias_adicionados>0', group='departamento', limit=500)
        tot = soda(C2, select=SUMA, where=w)[0]
        # control: las tres tablas y el total deben sumar lo mismo (la fuente se recarga una vez al día y puede cambiar a mitad)
        n = {sum(int(r['n']) for r in t) for t in (ent, mes, mod)} | {int(tot['n'])}
        v = [sum(float(r.get('v') or 0) for r in t) for t in (ent, mes, mod)] + [float(tot.get('v') or 0)]
        if len(n) == 1 and max(v) - min(v) <= 1e-6 * max(v):
            log(y, 'contratos', tot['n']); return ent, mes, mod, adi, tot
        log(y, 'no cuadra, se repite', n, v)
    raise SystemExit(f'{y}: las tablas no cuadran entre sí')


def listas(w):
    """Lo que no se puede sumar entre años: se pide completo para cada alcance."""
    prov = soda(C2, select='documento_proveedor,proveedor_adjudicado,count(*) as n,sum(valor_del_contrato) as v,count(distinct nit_entidad) as ne', where=w + " and tipodocproveedor='NIT'",
                group='documento_proveedor,proveedor_adjudicado', order='ne DESC,n DESC', limit=60)
    par = soda(C2, select='n_mero_de_documento_ordenador_del_gasto as od,nombre_ordenador_del_gasto as o,documento_proveedor as d,proveedor_adjudicado as p,nombre_entidad as e,count(*) as n,sum(valor_del_contrato) as v',
               where=w + " and n_mero_de_documento_ordenador_del_gasto not in('No definido','','-')", group='od,o,d,p,e', having='count(*)>=3', order='n DESC,v DESC', limit=200)
    dig = lambda s: re.sub(r'\D', '', str(s or '')).lstrip('0')
    return dict(prov=[[dig(r['documento_proveedor']), r['proveedor_adjudicado'], int(r['ne']), int(r['n']), num(r.get('v'))] for r in prov if not PUB.search(nn(r['proveedor_adjudicado']))][:15],
                par=[[dig(r['od']), r.get('o', ''), dig(r['d']), r['p'], r['e'], int(r['n']), num(r.get('v'))] for r in par if not PUB.search(nn(r['p'])) and len(dig(r['od'])) >= 5][:15])


def main(salida):
    with ThreadPoolExecutor(3) as ex: datos = dict(zip(TODOS, ex.map(por_ano, TODOS)))
    # en los primeros días de enero el año nuevo aún no trae contratos: entra solo cuando aparezca el primero
    ANOS = [y for y in TODOS if int(datos[y][4]['n'])]
    faltan = set(TODOS) - set(ANOS)
    if faltan - ({HOY.year} if HOY.month == 1 else set()): raise SystemExit(f'Años sin contratos: {sorted(faltan)}. No se publica')
    if faltan: log('todavía sin contratos', sorted(faltan))
    dep = sorted({r['departamento'] for t in datos.values() for r in t[1]}); mods = sorted({r['t'] for t in datos.values() for r in t[2]})
    di, ti = {d: i for i, d in enumerate(dep)}, {t: i for i, t in enumerate(mods)}
    dir_ = [i for i, t in enumerate(mods) if re.match('Contrataci.n [Dd]irecta', t)]
    todo = f"fecha_de_firma between '{Y0}-01-01T00:00:00' and '{HOY.year}-12-31T23:59:59' and {TOPE}"
    alc = {str(y): firma(y) for y in ANOS} | {'': todo} | {'d%d' % i: todo + " and departamento='" + d.replace("'", "''") + "'" for d, i in di.items()}
    with ThreadPoolExecutor(3) as ex: lis = dict(zip(alc, ex.map(listas, alc.values())))
    log('listas', len(lis))

    # oficial: nombre de la entidad en Función Pública, para encontrarla aunque en SECOP II solo figure la sigla
    ofi = defaultdict(set)
    for r in soda('h8rs-jxum', select='nit,nombre_de_la_entidad', group='nit,nombre_de_la_entidad', limit=20000): ofi[nit(r.get('nit'))].add(r['nombre_de_la_entidad'])

    E = {}
    for k, y in enumerate(ANOS):
        for r in datos[y][0]:
            e = E.setdefault(r['codigo_entidad'], dict(nom=defaultdict(Counter), nit=Counter(), lug=Counter(), a=defaultdict(lambda: [0, 0, 0.0, 0.0])))
            n = int(r['n']); d = di[r['departamento']]
            e['nom'][k][r['nombre_entidad']] += n; e['nit'][nit(r['nit_entidad'])] += n; e['lug'][(d, r.get('ciudad', ''))] += n
            a = e['a'][(k, d)]; a[0] += n; a[1] += int(r['nd']); a[2] += float(r.get('v') or 0); a[3] += float(r.get('vd') or 0)
    ents, grupos = [], defaultdict(list)
    for cod, e in E.items():
        nombre = limpio(e['nom'][max(e['nom'])].most_common(1)[0][0]); t = e['nit'].most_common(1)[0][0]
        otros = {limpio(x) for c in e['nom'].values() for x in c} - {nombre}
        d, ciu = e['lug'].most_common(1)[0][0]
        grupos[t].append((sum(a[0] for a in e['a'].values()), cod))
        # filas: año, contratos, valor en miles, valor directo en miles y, si no es el departamento de la entidad, cuál
        ents.append([cod, nombre, t, d, '' if ciu == 'No Definido' else ciu, sorted(otros), [[k, a[0], round(a[2] / 1e3), round(a[3] / 1e3)] + ([dd] if dd != d else []) for (k, dd), a in sorted(e['a'].items())]])
    ents.sort(key=lambda e: nn(e[1]))
    alias = {}
    for t, L in grupos.items():
        x = ({ALIAS[t]} if t in ALIAS else set()) | (ofi[t] if len(ofi[t]) <= 2 else set())
        if x: alias[t] = ' '.join(sorted(x))
    out = dict(gen=datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), y=ANOS, dep=dep, mod=mods, dir=dir_,
               tot=[[int(datos[y][4]['n']), num(datos[y][4].get('v')), int(datos[y][4]['nd']), num(datos[y][4].get('vd'))] for y in ANOS],
               mes=[[k, di[r['departamento']], int(r['m'][5:7]), int(r['n']), num(r.get('v'))] for k, y in enumerate(ANOS) for r in datos[y][1]],
               tip=[[k, di[r['departamento']], ti[r['t']], int(r['n']), num(r.get('v'))] for k, y in enumerate(ANOS) for r in datos[y][2]],
               adi=[[k, di[r['departamento']], int(r['n'])] for k, y in enumerate(ANOS) for r in datos[y][3]],
               ent=ents, gru={t: GRUPOS.get(t, '') for t, L in grupos.items() if len(L) > 1}, ali=alias, lis=lis)
    if len(ents) < 5000 or sum(t[0] for t in out['tot']) < 5_500_000: raise SystemExit('Muy pocos datos: no se publica')
    json.dump(out, open(salida, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    log('entidades', len(ents), 'contratos', sum(t[0] for t in out['tot']), 'bytes', os.path.getsize(salida))


if __name__ == '__main__': main(sys.argv[1])
