#!/usr/bin/env python3
"""Seguimiento del Laboratorio IA en el dashboard del mini.

Descarga tracker.json del repo público del laboratorio (si falla, usa la última copia),
y genera ~/trabajo/dashboard/laboratorio.html. Lo llama estado.py cada 5 minutos.
También deja ~/trabajo/laboratorio/proximo.txt para la tarjeta de la portada.
"""
import datetime as dt
import html
import json
import os
import subprocess

URL = "https://raw.githubusercontent.com/ignacio-depaz/local-vs-cloud-lab/main/seguimiento/tracker.json"
CASA = os.path.expanduser("~/trabajo")
DIR = os.path.join(CASA, "laboratorio")
CACHE = os.path.join(DIR, "tracker.json")
PROXIMO = os.path.join(DIR, "proximo.txt")
DASH = os.path.join(CASA, "dashboard")

ESTADOS = ["pendiente", "preparando", "lista", "ejecutada", "puntuada", "materiales", "programada", "publicada"]
ETIQ = {"pendiente": "Pendiente", "preparando": "Preparando", "lista": "Lista para ejecutar", "ejecutada": "Ejecutada",
        "puntuada": "Puntuada", "materiales": "Materiales listos", "programada": "Programada", "publicada": "Publicada"}
# Paso del plan -> estado a partir del cual se considera hecho
PASOS = [("preparar", "Preparar", "lista"), ("ejecutar", "Ejecutar", "ejecutada"),
         ("puntuar", "Puntuar", "puntuada"), ("materiales", "Materiales", "materiales")]
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
DIAS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
e = html.escape


def descargar():
    os.makedirs(DIR, exist_ok=True)
    try:
        out = subprocess.run(["/usr/bin/curl", "-fsSL", "--max-time", "15", URL], capture_output=True, timeout=20)
        if out.returncode == 0:
            datos = json.loads(out.stdout.decode("utf-8"))
            tmp = CACHE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(datos, fh, ensure_ascii=False, indent=1)
            os.replace(tmp, CACHE)
            return datos, True
    except Exception:
        pass
    with open(CACHE, encoding="utf-8") as fh:
        return json.load(fh), False


def fecha(s):
    return dt.date.fromisoformat(s) if s else None


PAUSAS = []


def desplazar(d, publicacion=False):
    """Aplica las pausas: cada pausa que empieza en o antes de la fecha la retrasa sus días.
    En las fechas de publicación solo cuentan las pausas marcadas "publicacion": true,
    redondeadas a semanas enteras para mantener el mismo día de la semana."""
    if not d:
        return d
    extra = 0
    for p in PAUSAS:
        if fecha(p["desde"]) <= d + dt.timedelta(days=extra):
            if publicacion:
                if p.get("publicacion"):
                    extra += 7 * -(-int(p["dias"]) // 7)
            else:
                extra += int(p["dias"])
    return d + dt.timedelta(days=extra)


def ff(p, clave):
    return desplazar(fecha(p.get("fechas", {}).get(clave)))


def corta(d, dia=False):
    t = "%d %s" % (d.day, MESES[d.month - 1])
    return ("%s %s" % (DIAS[d.weekday()], t)) if dia else t


def idx(estado):
    return ESTADOS.index(estado) if estado in ESTADOS else 0


def faltan(d, hoy):
    n = (d - hoy).days
    if n < 0:
        return "vencido hace %d día%s" % (-n, "" if n == -1 else "s")
    if n == 0:
        return "hoy"
    if n == 1:
        return "mañana"
    return "en %d días" % n


def pendientes(D, hoy):
    """Lista de (fecha, paso, prueba) aún no hechos, ordenada."""
    res = []
    for p in D["pruebas"]:
        for clave, nombre, hecho in PASOS:
            f = ff(p, clave)
            if f and idx(p.get("estado")) < idx(hecho):
                res.append((f, nombre, p))
    return sorted(res, key=lambda x: (x[0], x[2]["n"]))


def chip(estado):
    i = idx(estado)
    cls = "c0" if i == 0 else "c1" if i < 3 else "c2" if i < 6 else "c3"
    return '<span class="chip %s">%s</span>' % (cls, e(ETIQ.get(estado, estado)))


def obsidian(nota):
    from urllib.parse import quote
    return "obsidian://open?vault=%s&file=%s" % (quote("Segundo Cerebro"), quote(nota))


def tarjeta(p, hoy):
    i = idx(p.get("estado"))
    filas = []
    for clave, nombre, hecho in PASOS:
        f = ff(p, clave)
        if not f:
            continue
        if i >= idx(hecho):
            cls, txt = "ok", "hecho"
        else:
            n = (f - hoy).days
            cls = "ko" if n < 0 else "warn" if n <= 3 else ""
            txt = faltan(f, hoy)
        filas.append('<li class="%s"><span>%s</span><b>%s</b><small>%s</small></li>' % (cls, nombre, corta(f), txt))
    nec = "".join("<li>%s</li>" % e(x) for x in p.get("necesita", []))
    enl = []
    if p.get("nota"):
        enl.append('<a href="%s">Nota en Obsidian</a>' % e(obsidian(p["nota"])))
    for x in p.get("enlaces", []):
        enl.append('<a href="%s">%s</a>' % (e(x["u"]), e(x["t"])))
    if p.get("hilo_url"):
        enl.append('<a href="%s">Hilo en Claude: «%s»</a>' % (e(p["hilo_url"]), e(p.get("hilo") or "abrir")))
    elif p.get("hilo"):
        enl.append('<span class="hilo">Hilo en Claude: «%s»</span>' % e(p["hilo"]))
    datos = p.get("datos") or "~/Laboratorio/resultados/"
    if idx(p.get("estado")) < idx("ejecutada"):
        enl.append('<span class="hilo">Datos en bruto: se guardarán en <code>%s</code> (M5)</span>' % e(datos))
    else:
        enl.append('<span class="hilo">Datos en bruto (M5): <code>%s</code>%s</span>' % (
            e(datos), " · ábrelos solo después de destapar" if idx(p.get("estado")) < idx("puntuada") else ""))
    coste = ("%.2f $" % p["coste"]) if p.get("coste") is not None else "—"
    return ('<article class="card prueba" id="p%d"><header><span class="num">%d</span><h3>%s</h3>%s</header>'
            '<p class="mide">%s</p>'
            '<div class="cols"><div><h4>Qué hace falta</h4><ul class="nec">%s</ul></div>'
            '<div><h4>Plazos</h4><ul class="plazos">%s</ul></div></div>'
            '<p class="sig"><b>Siguiente:</b> %s</p>'
            '<footer><span class="coste">Coste: %s</span>%s</footer></article>') % (
        p["n"], p["n"], e(p["titulo"]), chip(p.get("estado")), e(p.get("mide", "")), nec, "".join(filas),
        e(p.get("siguiente", "")), coste, "".join(enl))


def generar():
    D, fresco = descargar()
    hoy = dt.date.today()
    PAUSAS[:] = sorted(D.get("pausas", []), key=lambda x: x["desde"])
    pr = D["pruebas"]
    por_n = {p["n"]: p for p in pr}
    ejec = sum(1 for p in pr if idx(p.get("estado")) >= idx("ejecutada"))
    punt = sum(1 for p in pr if idx(p.get("estado")) >= idx("puntuada"))
    gasto = sum(p.get("coste") or 0 for p in pr)
    pend = pendientes(D, hoy)
    if pend:
        f, paso, p = pend[0]
        prox = "%s prueba %d · %s" % (paso, p["n"], corta(f))
        prox_href = "#p%d" % p["n"]
        prox_html = ('<span class="lab">Próximo plazo</span><span class="val">%s · P%d</span><span class="sub %s">%s · %s</span>'
                     % (e(paso), p["n"], "ko" if f < hoy else "", corta(f, True), faltan(f, hoy)))
    else:
        prox_href = "#plazos"
        prox, prox_html = "Sin plazos pendientes", '<span class="lab">Próximo plazo</span><span class="val">Nada pendiente</span>'
    with open(PROXIMO, "w", encoding="utf-8") as fh:
        fh.write(prox)

    tiles = ('<a class="card tile" href="%s">%s</a>' % (prox_href, prox_html) +
             '<a class="card tile" href="#pruebas"><span class="lab">Ejecutadas</span><span class="val">%d de %d</span><span class="bar"><i style="width:%d%%"></i></span></a>' % (ejec, len(pr), 100 * ejec // max(len(pr), 1)) +
             '<a class="card tile" href="#pruebas"><span class="lab">Puntuadas</span><span class="val">%d de %d</span><span class="bar"><i style="width:%d%%"></i></span></a>' % (punt, len(pr), 100 * punt // max(len(pr), 1)) +
             '<a class="card tile" href="#presupuesto"><span class="lab">Gasto en la nube</span><span class="val">%.2f $</span><span class="sub">hasta ahora · ver presupuesto</span></a>' % gasto)

    sem = []
    for s in D["semanas"]:
        base = fecha(s["fecha"])
        f = base if s.get("estado") in ("programada", "publicada") else desplazar(base, True)
        if s.get("estado"):
            est = s["estado"]
        elif s["pruebas"]:
            est = ESTADOS[min(idx(por_n[n].get("estado")) for n in s["pruebas"] if n in por_n)]
        else:
            est = "pendiente"
        if f < hoy and est == "programada":
            est = "publicada"
        refs = " ".join('<a href="#p%d">P%d</a>' % (n, n) for n in s["pruebas"])
        sem.append('<li class="%s"><span class="s">S%d</span><span class="f">%s</span><span class="t">%s %s</span>%s</li>'
                   % ("hoy" if 0 <= (f - hoy).days < 7 else "", s["semana"], corta(f, True), e(s["titulo"]), refs, chip(est)))

    agenda = "".join('<li class="%s"><b>%s</b><a href="#p%d">%s · P%d %s</a><small>%s</small></li>' % (
        "ko" if f < hoy else "warn" if (f - hoy).days <= 3 else "", corta(f, True), p["n"], e(paso), p["n"], e(p["titulo"]), faltan(f, hoy))
        for f, paso, p in pend[:8]) or '<li><span class="muted">Nada pendiente.</span></li>'

    pres = "".join('<li><b>%s</b><span>tope %d $ · %s</span></li>' % (e(x["proveedor"]), x["tope"], e(x.get("nota", ""))) for x in D.get("presupuesto", []))
    total = sum(int(x["dias"]) for x in PAUSAS)
    pausas = "".join('<li><b>%s</b><span>+%d día%s%s%s</span></li>' % (
        corta(fecha(x["desde"]), True), int(x["dias"]), "" if int(x["dias"]) == 1 else "s",
        " · también publicación" if x.get("publicacion") else "", (" · " + e(x["motivo"])) if x.get("motivo") else "")
        for x in PAUSAS)
    pausas_html = ('<section><h2>Pausas (%d día%s en total)</h2><ul class="card list pres">%s</ul>'
                   '<p class="muted nota">Los plazos pendientes ya incluyen estos retrasos. Las fechas de publicación solo se mueven si la pausa lo indica.</p></section>'
                   % (total, "" if total == 1 else "s", pausas)) if PAUSAS else ""
    aviso = "" if fresco else '<p class="aviso">No se ha podido descargar la versión nueva; se muestra la última copia guardada.</p>'

    page = (TEMPLATE.replace("{{TITULO}}", e(D.get("titulo", "Laboratorio IA")))
            .replace("{{OBJETIVO}}", e(D.get("objetivo", ""))).replace("{{PUBLICA}}", e(D.get("publicacion", "")))
            .replace("{{WEB}}", e(D.get("web", "#"))).replace("{{GUIA}}", e(D.get("guia", "#"))).replace("{{MANUAL}}", e(D.get("manual", D.get("guia", "#")))).replace("{{TILES}}", tiles).replace("{{AGENDA}}", agenda)
            .replace("{{SEMANAS}}", "".join(sem)).replace("{{PRUEBAS}}", "".join(tarjeta(p, hoy) for p in pr))
            .replace("{{PRES}}", pres).replace("{{PAUSAS}}", pausas_html).replace("{{AVISO}}", aviso)
            .replace("{{ACT}}", e(D.get("actualizado", ""))).replace("{{HOY}}", corta(hoy, True)))
    tmp = os.path.join(DASH, ".laboratorio.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(page)
    os.replace(tmp, os.path.join(DASH, "laboratorio.html"))


TEMPLATE = r'''<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta http-equiv="refresh" content="300">
<title>Laboratorio IA · seguimiento</title>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,600;12..96,800&family=Instrument+Sans:wght@400;500;600&family=JetBrains+Mono:wght@400;600&display=swap">
<style>
:root{--bg:#f3f5f7;--surface:#fff;--fg:#14202b;--muted:#5a6b7a;--line:#dde3e9;--grid:#e8edf1;--accent:#0f6e74;--accent-soft:#e1f0f0;
--good:#0a7d1c;--good-soft:#e3f4e5;--warning:#9a6700;--warning-soft:#fdf1d6;--critical:#c0302f;--critical-soft:#fbe4e4;
--display:"Bricolage Grotesque","Segoe UI",system-ui,sans-serif;--body:"Instrument Sans",system-ui,-apple-system,sans-serif;--mono:"JetBrains Mono",ui-monospace,Menlo,monospace;color-scheme:light}
@media (prefers-color-scheme: dark){:root{--bg:#0e151b;--surface:#16202a;--fg:#e6edf2;--muted:#93a4b3;--line:#26323d;--grid:#223039;--accent:#4cc3c4;--accent-soft:#163236;
--good:#5fd16f;--good-soft:#173322;--warning:#f2c14e;--warning-soft:#3a2f12;--critical:#f07a7a;--critical-soft:#3b1d1f;color-scheme:dark}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font-family:var(--body);font-size:15px;line-height:1.5}
.wrap{max-width:900px;margin:0 auto;padding:24px max(16px,env(safe-area-inset-right,0px)) 56px max(16px,env(safe-area-inset-left,0px));display:flex;flex-direction:column;gap:30px}
a{color:var(--accent);text-decoration:none} a:hover{text-decoration:underline}
.muted{color:var(--muted)}
.back{font-size:13.5px;font-weight:600}
.top .eyebrow{font-family:var(--mono);font-size:12px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);margin-top:14px}
.top h1{font-family:var(--display);font-weight:800;font-size:clamp(28px,7vw,42px);line-height:1.05;margin:8px 0 8px}
.top p{margin:0 0 4px;color:var(--muted)}
section h2{font-family:var(--display);font-weight:600;font-size:13px;letter-spacing:.1em;text-transform:uppercase;color:var(--muted);margin:0 0 12px}
.card{background:var(--surface);border:1px solid var(--line);border-radius:16px}
.grid4{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px}
@media (max-width:700px){.grid4{grid-template-columns:repeat(2,minmax(0,1fr))}}
.tile{color:inherit;text-decoration:none!important;transition:border-color .15s,transform .15s}
a.tile:hover{border-color:var(--accent);transform:translateY(-1px)}
.list li a{color:inherit} .list li a:hover{color:var(--accent)}
section{scroll-margin-top:16px}
html{scroll-behavior:smooth}
.tile{padding:14px;display:flex;flex-direction:column;gap:6px;min-width:0}
.tile .lab{font-size:13px;color:var(--muted)} .tile .val{font-weight:600;font-size:20px;line-height:1.15}
.tile .sub{font-size:12.5px;color:var(--muted)} .tile .sub.ko{color:var(--critical);font-weight:600}
.bar{height:6px;border-radius:3px;background:var(--grid);overflow:hidden;margin-top:4px} .bar i{display:block;height:100%;background:var(--accent)}
.list{list-style:none;margin:0;padding:6px 18px}
.list li{display:grid;grid-template-columns:110px 1fr auto;gap:10px;align-items:baseline;padding:10px 0;border-top:1px solid var(--line)}
.list li:first-child{border-top:0}
.list b{font-family:var(--mono);font-size:13px} .list small{color:var(--muted);font-size:12.5px}
.list li.ko small{color:var(--critical);font-weight:600} .list li.warn small{color:var(--warning);font-weight:600}
.sem li{grid-template-columns:34px 92px 1fr auto}
.sem .s{font-family:var(--mono);font-weight:600;color:var(--accent)} .sem .f{font-family:var(--mono);font-size:13px}
.sem .t a{font-family:var(--mono);font-size:12px;margin-left:4px}
.sem li.hoy{background:var(--accent-soft);margin:0 -18px;padding-left:18px;padding-right:18px}
.chip{font-family:var(--mono);font-size:11.5px;padding:3px 9px;border-radius:999px;white-space:nowrap;justify-self:end}
.chip.c0{background:var(--grid);color:var(--muted)} .chip.c1{background:var(--warning-soft);color:var(--warning)}
.chip.c2{background:var(--accent-soft);color:var(--accent)} .chip.c3{background:var(--good-soft);color:var(--good)}
.pruebas{display:flex;flex-direction:column;gap:12px}
.prueba{padding:18px 20px;scroll-margin-top:16px}
.prueba header{display:grid;grid-template-columns:34px 1fr auto;gap:10px;align-items:center}
.prueba .num{width:30px;height:30px;border-radius:9px;background:var(--accent-soft);color:var(--accent);display:grid;place-items:center;font-family:var(--mono);font-weight:600}
.prueba h3{font-family:var(--display);font-weight:600;font-size:19px;margin:0}
.prueba .mide{color:var(--muted);margin:8px 0 12px}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:18px} @media (max-width:640px){.cols{grid-template-columns:1fr}}
.prueba h4{font-size:12px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);margin:0 0 6px;font-weight:600}
.nec{margin:0;padding-left:18px;font-size:14px}
.plazos{list-style:none;margin:0;padding:0;font-size:14px}
.plazos li{display:grid;grid-template-columns:96px 64px 1fr;gap:8px;padding:3px 0;align-items:baseline}
.plazos b{font-family:var(--mono);font-size:13px} .plazos small{color:var(--muted)}
.plazos li.ok span,.plazos li.ok b{color:var(--muted);text-decoration:line-through} .plazos li.ok small{color:var(--good);font-weight:600}
.plazos li.ko small{color:var(--critical);font-weight:600} .plazos li.warn small{color:var(--warning);font-weight:600}
.sig{margin:12px 0 0;font-size:14px}
.prueba footer{display:flex;flex-wrap:wrap;gap:14px;align-items:center;border-top:1px solid var(--line);margin-top:12px;padding-top:10px;font-size:13.5px}
.prueba code{font-family:var(--mono);font-size:12.5px;background:var(--grid);padding:1px 6px;border-radius:6px}
.coste{font-family:var(--mono);font-size:12.5px;color:var(--muted)} .hilo{color:var(--muted)}
.pres li{grid-template-columns:1fr auto}
.aviso{background:var(--warning-soft);color:var(--warning);padding:8px 12px;border-radius:10px;margin:0;font-size:13.5px}
.nota{font-size:13px;margin:8px 2px 0}
.foot{font-size:12.5px;color:var(--muted);border-top:1px solid var(--line);padding-top:14px}
</style></head><body>
<div class="wrap">
  <div class="top">
    <a class="back" href="index.html">← Portada</a>
    <div class="eyebrow">Laboratorio IA · seguimiento · {{HOY}}</div>
    <h1>{{TITULO}}</h1>
    <p>{{OBJETIVO}}</p>
    <p>Publicación: {{PUBLICA}} · <a href="{{WEB}}">Web del laboratorio</a> · <a href="{{MANUAL}}">Manual práctico</a> · <a href="{{GUIA}}">Guía del método</a></p>
  </div>
  {{AVISO}}
  <section><div class="grid4">{{TILES}}</div></section>
  <section id="plazos"><h2>Próximos plazos</h2><ul class="card list">{{AGENDA}}</ul></section>
  <section><h2>Calendario de publicación</h2><ul class="card list sem">{{SEMANAS}}</ul></section>
  <section id="pruebas"><h2>Las 10 pruebas</h2><div class="pruebas">{{PRUEBAS}}</div></section>
  {{PAUSAS}}
  <section id="presupuesto"><h2>Presupuesto de las API</h2><ul class="card list pres">{{PRES}}</ul></section>
  <div class="foot">Datos: seguimiento/tracker.json en GitHub, actualizado el {{ACT}}. El mini lo descarga cada 5 minutos.</div>
</div>
</body></html>
'''

if __name__ == "__main__":
    generar()
