#!/usr/bin/env python3
"""Pruebas reales del portal DatherX en Firefox headless vía Marionette.

Uso:
    python3 pruebas/navegador/ejecutar.py
    python3 pruebas/navegador/ejecutar.py --solo movil
    python3 pruebas/navegador/ejecutar.py --capturas /tmp/opencode/portal-capturas
    python3 pruebas/navegador/ejecutar.py --conservar

No modifica el sitio: copia index.html a un directorio temporal con un
pequeño capturador de errores y enlaza css/, js/ y assets/. La prueba de la
página 404 levanta un servidor HTTP local efímero para comprobar sus rutas
absolutas desde la raíz.
"""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import shutil
import sys
import tempfile
import threading
import time
import traceback
import urllib.request
import webbrowser  # noqa: F401  (se importa solo para mantener el orden de stdlib)
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from marioneta import Cliente, ErrorMarioneta, preparar_app  # noqa: E402

PRUEBAS = []


def prueba(nombre):
    def deco(fn):
        PRUEBAS.append((nombre, fn))
        return fn
    return deco


class Ctx:
    def __init__(self, cliente: Cliente, url: str, tmp: Path, capturas: Path | None):
        self.c = cliente
        self.url = url
        self.tmp = tmp
        self.capturas = capturas

    def js(self, script, *args):
        return self.c.js(script, *args)

    def sleep(self, segundos):
        time.sleep(segundos)

    def check(self, cond, mensaje="condición fallida"):
        if not cond:
            raise AssertionError(mensaje)

    def igual(self, real, esperado, mensaje=""):
        if real != esperado:
            raise AssertionError(f"{mensaje + ': ' if mensaje else ''}esperado {esperado!r}, obtenido {real!r}")

    def wait_js(self, expresion, timeout=8.0, mensaje=None):
        limite = time.monotonic() + timeout
        ultimo = None
        while time.monotonic() < limite:
            try:
                if self.js("return !!(" + expresion + ")"):
                    return True
            except Exception as exc:
                ultimo = exc
            self.sleep(0.05)
        raise AssertionError(mensaje or f"tiempo agotado esperando: {expresion} ({ultimo})")

    def revisar_errores(self):
        errs = self.js("return (window.__erroresPrueba || []).slice()") or []
        if errs:
            raise AssertionError("errores de consola/página: " + " | ".join(str(e) for e in errs[:5]))

    def cargar(self, ancho=None, alto=None, url=None, timeout=8.0):
        if ancho and alto:
            self.c.ventana(ancho, alto)
            self.sleep(0.15)
        self.c.navegar(url or self.url)
        self.wait_js("document.readyState === 'complete'", timeout=timeout)
        self.sleep(0.1)
        try:
            self.wait_js(
                "document.fonts && document.fonts.status === 'loaded' "
                "&& document.fonts.check('16px \"Space Grotesk\"') "
                "&& document.fonts.check('16px \"Inter\"')",
                timeout=timeout,
            )
        except AssertionError:
            pass
        self.sleep(0.12)

    def foto(self, nombre):
        if self.capturas:
            self.capturas.mkdir(parents=True, exist_ok=True)
            self.c.captura(self.capturas / (nombre + ".png"))

    def scroll_instantaneo(self):
        self.js("""
          var st = document.getElementById('prueba-scroll-instantaneo');
          if (!st) {
            st = document.createElement('style');
            st.id = 'prueba-scroll-instantaneo';
            st.textContent = 'html { scroll-behavior: auto !important; }';
            document.head.appendChild(st);
          }
          return true;
        """)

    def ir(self, selector, bloque="center"):
        ok = self.js("""
          var e = document.querySelector(arguments[0]);
          if (!e) return false;
          e.scrollIntoView({ block: arguments[1], inline: 'nearest', behavior: 'instant' });
          return true;
        """, selector, bloque)
        self.check(ok, f"no existe {selector}")
        self.sleep(0.16)


# ---------------------------------------------------------------------------
# Pruebas
# ---------------------------------------------------------------------------

@prueba("carga, metadatos y tipografías locales")
def prueba_carga(ctx: Ctx):
    ctx.cargar(1440, 986)
    ctx.revisar_errores()
    datos = ctx.js("""
      var ld = document.querySelector('script[type="application/ld+json"]');
      var ldOk = false;
      try { ldOk = JSON.parse(ld.textContent)['@type'] === 'WebSite'; } catch (e) {}
      return {
        titulo: document.title,
        lang: document.documentElement.lang,
        canonical: (document.querySelector('link[rel=canonical]') || {}).href || '',
        desc: (document.querySelector('meta[name=description]') || {}).content || '',
        og: (document.querySelector('meta[property="og:image"]') || {}).content || '',
        tw: (document.querySelector('meta[name="twitter:card"]') || {}).content || '',
        ld: ldOk,
        h1: document.querySelectorAll('h1').length,
        h2: document.querySelectorAll('h2').length,
        main: document.querySelectorAll('main').length,
        fuentes: document.fonts.status,
        sg: document.fonts.check('16px "Space Grotesk"'),
        inter: document.fonts.check('16px "Inter"'),
        preloads: Array.prototype.map.call(document.querySelectorAll('link[rel=preload]'), function (l) { return l.getAttribute('href'); }),
        cargadas: Array.prototype.map.call(document.fonts, function (f) { return f.family + ' ' + f.weight + ' ' + f.status; }),
        dpr: window.devicePixelRatio,
        inner: [innerWidth, innerHeight]
      };
    """)
    ctx.check("DatherX" in datos["titulo"] and "Tres proyectos" in datos["titulo"], "título inesperado")
    ctx.igual(datos["lang"], "es-MX", "idioma")
    ctx.igual(datos["canonical"], "https://datherx.github.io/", "canonical")
    ctx.check(50 <= len(datos["desc"]) <= 170, "descripción vacía o muy larga")
    ctx.igual(datos["og"], "https://datherx.github.io/assets/og.png", "og:image")
    ctx.igual(datos["tw"], "summary_large_image", "twitter:card")
    ctx.check(datos["ld"], "JSON-LD inválido")
    ctx.igual(datos["h1"], 1, "un solo h1")
    ctx.igual(datos["main"], 1, "un solo main")
    ctx.check(datos["h2"] >= 4, "faltan h2")
    ctx.check(datos["fuentes"] == "loaded" and datos["sg"] and datos["inter"], "fuentes no cargadas")
    errores = [f for f in datos["cargadas"] if f.endswith("error")]
    ctx.check(not errores, f"fuentes con error: {errores}")
    ctx.igual(sorted(datos["preloads"]),
              ["assets/fuentes/Inter-Regular.woff2", "assets/fuentes/SpaceGrotesk-Medium.woff2"],
              "precarga de fuentes principales")
    ctx.check(datos["inner"][0] >= 1200, f"ventana de escritorio inesperada: {datos['inner']}")


@prueba("recursos 100 % locales y privacidad")
def prueba_privacidad(ctx: Ctx):
    servidor = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(_ManejadorSilencioso, directory=str(RAIZ))
    )
    hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
    hilo.start()
    try:
        base = f"http://127.0.0.1:{servidor.server_address[1]}"
        ctx.cargar(1440, 986, url=base + "/index.html")
        datos = ctx.js("""
          var almacen = 0;
          try { almacen = localStorage.length + sessionStorage.length; } catch (e) { almacen = 0; }
          var anclas = Array.prototype.slice.call(document.querySelectorAll('a[href]'));
          var sinNombre = anclas.filter(function (a) {
            var t = (a.textContent || '').replace(/\\s+/g, ' ').trim();
            return !t && !(a.getAttribute('aria-label') || '').trim();
          }).length;
          var raros = anclas.filter(function (a) {
            var h = a.getAttribute('href') || '';
            return !h || h === '#';
          }).length;
          var svgs = Array.prototype.slice.call(document.querySelectorAll('svg'));
          var svgSinOcultar = svgs.filter(function (s) { return s.getAttribute('aria-hidden') !== 'true'; }).length;
          return {
            origen: location.origin,
            recursos: performance.getEntriesByType('resource').map(function (r) { return r.name; }),
            cookie: document.cookie, almacen: almacen,
            formularios: document.querySelectorAll('form, input, textarea, select').length,
            marcos: document.querySelectorAll('iframe, object, embed').length,
            imagenes: document.querySelectorAll('img').length,
            anclas: anclas.length, sinNombre: sinNombre, raros: raros,
            svgs: svgs.length, svgSinOcultar: svgSinOcultar,
            hojas: document.styleSheets.length,
            scripts: Array.prototype.map.call(document.scripts, function (s) { return s.src || '(inline)'; }),
            fuentesListas: document.fonts.status
          };
        """)
        origen = base
        ctx.igual(datos["origen"], origen, "origen local")
        ctx.check(len(datos["recursos"]) >= 6, f"pocos recursos locales: {len(datos['recursos'])}")
        externos = [r for r in datos["recursos"] if not (r.startswith(origen + "/") or r.startswith("data:"))]
        ctx.igual(externos, [], "recursos externos")
        ctx.check(datos["hojas"] >= 1, "CSS local no aplicado")
        ctx.igual(datos["fuentesListas"], "loaded", "fuentes locales cargadas")
        ctx.igual(datos["cookie"], "", "cookie")
        ctx.igual(datos["almacen"], 0, "almacenamiento web")
        ctx.igual(datos["formularios"], 0, "formularios")
        ctx.igual(datos["marcos"], 0, "marcos")
        ctx.igual(datos["imagenes"], 0, "imágenes raster en el documento")
        ctx.check(datos["anclas"] >= 15, "pocos enlaces")
        ctx.igual(datos["sinNombre"], 0, "enlaces sin nombre accesible")
        ctx.igual(datos["raros"], 0, "enlaces vacíos")
        ctx.igual(datos["svgSinOcultar"], 0, "SVG decorativos sin aria-hidden")
        ctx.check(all(s == "(inline)" or s.startswith(origen + "/") for s in datos["scripts"]), "scripts externos")
    finally:
        servidor.shutdown()
        servidor.server_close()
        hilo.join(timeout=3)


@prueba("tres proyectos con sus enlaces reales")
def prueba_proyectos(ctx: Ctx):
    ctx.cargar(1440, 986)
    datos = ctx.js("""
      var cards = Array.prototype.map.call(document.querySelectorAll('article.proyecto'), function (a) {
        var cta = a.querySelector('a.enlace-proyecto');
        var h3 = a.querySelector('h3');
        var tipo = a.querySelector('.proyecto-tipo');
        return {
          titulo: h3 ? h3.textContent.replace(/\\s+/g, ' ').trim() : '',
          dimension: tipo ? tipo.textContent.replace(/\\s+/g, ' ').trim() : '',
          href: cta ? cta.getAttribute('href') : '',
          cta: cta ? cta.textContent.replace(/\\s+/g, ' ').trim() : '',
          etiquetas: Array.prototype.map.call(a.querySelectorAll('.etiqueta'), function (e) { return e.textContent.trim(); }),
          texto: (a.querySelector('.proyecto-texto') || {}).textContent || ''
        };
      });
      var enlaces = Array.prototype.map.call(document.querySelectorAll('a[href^="http"]'), function (a) {
        return { href: a.getAttribute('href'), host: new URL(a.href).host, proto: new URL(a.href).protocol };
      });
      return {
        cards: cards,
        h1: document.querySelector('h1').textContent.replace(/\\s+/g, ' ').trim(),
        h2: Array.prototype.map.call(document.querySelectorAll('h2'), function (h) { return h.textContent.replace(/\\s+/g, ' ').trim(); }),
        navTexto: Array.prototype.map.call(document.querySelectorAll('.navegacion a[href^="#"]'), function (a) { return a.textContent.replace(/\\s+/g, ' ').trim(); }),
        textoPagina: document.body.innerText.toLowerCase(),
        enlaces: enlaces
      };
    """)
    esperado = [
        ("DatherX OS", "https://datherx.github.io/datherx/", "Conocer DatherX OS"),
        ("DatherX Academia", "https://datherx.github.io/datherx/academia/", "Explorar la Academia"),
        ("MONARCA", "https://datherx.github.io/monarca/", "Jugar MONARCA"),
    ]
    ctx.igual(len(datos["cards"]), 3, "tarjetas de proyecto")
    for card, (titulo, href, cta) in zip(datos["cards"], esperado):
        ctx.igual(card["titulo"], titulo, "título de tarjeta")
        ctx.igual(card["href"], href, f"CTA de {titulo}")
        ctx.check(cta in card["cta"], f"texto de CTA inesperado en {titulo}: {card['cta']}")
    ctx.igual([c["dimension"] for c in datos["cards"]],
              ["Dimensión tecnológica", "Dimensión de conocimiento", "Dimensión artística"],
              "dimensión de cada proyecto")
    ctx.igual(datos["h1"], "Tres proyectos. Un mismo horizonte.", "h1 inesperado")
    ctx.check(len(datos["h2"]) == 4, f"h2 inesperados: {datos['h2']}")
    ctx.check(any("Tecnología para construir." in h and "Conocimiento para comprender." in h and "Arte para trascender." in h
                  for h in datos["h2"]), "lema institucional ausente en Filosofía")
    ctx.check(any("Lo que ya está." in h for h in datos["h2"]), "título de Novedades ausente")
    ctx.igual(datos["navTexto"], ["Proyectos", "Filosofía", "Novedades", "Código"], "enlaces de navegación")
    ctx.check("productos" not in datos["textoPagina"], "la portada llama «productos» a los proyectos")

    hosts = {e["host"] for e in datos["enlaces"]}
    ctx.igual(hosts, {"datherx.github.io", "github.com"}, "hosts enlazados")
    ctx.check(all(e["proto"] == "https:" for e in datos["enlaces"]), "enlaces sin HTTPS")
    urls = [e["href"] for e in datos["enlaces"]]
    for url in ("https://datherx.github.io/datherx/", "https://datherx.github.io/datherx/academia/",
                "https://datherx.github.io/monarca/", "https://github.com/datherx/datherx",
                "https://github.com/datherx/monarca", "https://github.com/datherx/datherx.github.io",
                "https://github.com/datherx"):
        ctx.check(urls.count(url) >= 1, f"falta enlace {url}")
    ctx.check(urls.count("https://datherx.github.io/datherx/") == 2, "OS debe estar en tarjeta y pie")
    ctx.check(urls.count("https://datherx.github.io/monarca/") == 2, "MONARCA debe estar en tarjeta y pie")
    ctx.check("catálogo abierto" in datos["cards"][1]["texto"] and "por materias" in datos["cards"][1]["texto"]
              and "23 fichas" not in datos["cards"][1]["texto"],
              "Academia descrita sin cifras que caduquen")
    ctx.check("En construcción" in datos["cards"][1]["etiquetas"],
              "Academia sin su estado en construcción en la tarjeta")
    ctx.check("0.5 «Ámbar»" in datos["cards"][0]["texto"] and "Linux From Scratch" in datos["cards"][0]["texto"],
              "OS sin estado real de la 0.5")
    ctx.check("Capítulo I" in datos["cards"][2]["texto"], "MONARCA sin Capítulo I")


@prueba("horizonte en canvas: pintado, animado y pausado fuera de pantalla")
def prueba_canvas(ctx: Ctx):
    ctx.cargar(1440, 986)
    ctx.scroll_instantaneo()
    firma_js = """
      (function () {
        var l = document.getElementById('horizonte');
        var x = l.getContext('2d');
        var d = x.getImageData(0, 0, l.width, l.height).data;
        var suma = 0, pintados = 0, maxAlfa = 0, total = 0;
        for (var p = 0; p < d.length / 4; p += 197) {
          var i = p * 4;
          var a = d[i + 3];
          total++;
          if (a > 8) pintados++;
          if (a > maxAlfa) maxAlfa = a;
          suma = (suma + (d[i] + d[i + 1] + d[i + 2]) * a) % 1000000007;
        }
        return { suma: suma, pintados: pintados, total: total, maxAlfa: maxAlfa };
      })()
    """
    datos = ctx.js("""
      var l = document.getElementById('horizonte');
      var r = l.getBoundingClientRect();
      var s = """ + firma_js + """;
      s.ancho = l.width; s.alto = l.height;
      s.rect = [Math.round(r.width), Math.round(r.height)];
      s.dpr = window.devicePixelRatio || 1;
      return s;
    """)
    ctx.check(datos["ancho"] > 1000 and datos["alto"] > 500, f"canvas sin tamaño: {datos['ancho']}×{datos['alto']}")
    ctx.check(datos["rect"][1] >= 400, f"canvas muy bajo: {datos['rect']}")
    ctx.check(datos["pintados"] >= 100 and datos["maxAlfa"] >= 30,
              f"canvas sin contenido visible: {datos['pintados']}/{datos['total']} muestras, alfa máx {datos['maxAlfa']}")
    ratio = datos["ancho"] / max(1, datos["rect"][0])
    ctx.check(0.9 <= ratio <= 2.2, f"canvas no coincide con su caja ni DPR: ancho {datos['ancho']} rect {datos['rect'][0]}")

    ctx.sleep(0.45)
    f2 = ctx.js("return " + firma_js.strip())
    ctx.check(f2["suma"] != datos["suma"], "el canvas no se anima en el hero visible")

    ctx.js("window.scrollTo(0, document.documentElement.scrollHeight); return true;")
    ctx.sleep(0.75)
    f3 = ctx.js("return " + firma_js.strip())
    ctx.sleep(0.4)
    f4 = ctx.js("return " + firma_js.strip())
    ctx.check(f3["suma"] != 0 and f3["pintados"] >= 100, "el canvas quedó en blanco al salir")
    ctx.igual(f4["suma"], f3["suma"], "el canvas debe pausarse fuera de pantalla")

    ctx.js("window.scrollTo(0, 0); return true;")
    ctx.sleep(0.7)
    f5 = ctx.js("return " + firma_js.strip())
    ctx.check(f5["suma"] != f3["suma"], "el canvas no reanuda al volver al hero")


@prueba("revelado al scroll, cabecera, progreso y navegación activa")
def prueba_revelado_navegacion(ctx: Ctx):
    ctx.cargar(1440, 986)
    ctx.scroll_instantaneo()
    ctx.js("window.scrollTo(0, 0); return true;")
    ctx.sleep(0.25)
    inicial = ctx.js("""
      return {
        total: document.querySelectorAll('[data-reveal]').length,
        visibles: document.querySelectorAll('[data-reveal].visible').length,
        compacta: document.getElementById('cabecera').classList.contains('compacta'),
        activos: document.querySelectorAll('.navegacion a.activo').length,
        reduce: matchMedia('(prefers-reduced-motion: reduce)').matches
      };
    """)
    ctx.check(not inicial["reduce"], "el entorno de prueba tiene movimiento reducido activo")
    ctx.check(inicial["total"] >= 10, f"pocos elementos con data-reveal: {inicial['total']}")
    ctx.check(inicial["visibles"] < inicial["total"], "todo está visible antes de hacer scroll")
    ctx.check(not inicial["compacta"], "la cabecera inicia compacta")
    ctx.igual(inicial["activos"], 0, "ningún enlace activo al inicio")

    total = inicial["total"]
    for i in range(total):
        ctx.js("""
          var e = document.querySelectorAll('[data-reveal]')[arguments[0]];
          if (e) e.scrollIntoView({ block: 'center', behavior: 'instant' });
          return !!e;
        """, i)
        ctx.sleep(0.14)
    ctx.sleep(0.2)
    vistos = ctx.js("""
      var els = Array.prototype.slice.call(document.querySelectorAll('[data-reveal]'));
      return { visibles: els.filter(function (e) { return e.classList.contains('visible'); }).length };
    """)
    ctx.igual(vistos["visibles"], total, "elementos revelados")
    ctx.sleep(0.95)
    opacidades = ctx.js("""
      return Array.prototype.slice.call(document.querySelectorAll('[data-reveal]')).map(function (e) {
        return getComputedStyle(e).opacity;
      });
    """)
    ctx.check(all(o == "1" for o in opacidades), f"opacidades tras revelar: {opacidades}")

    def estado_seccion(hash_, etiqueta):
        ctx.ir(hash_, "start")
        ctx.sleep(0.2)
        r = ctx.js("""
          var activos = Array.prototype.slice.call(document.querySelectorAll('.navegacion a.activo'));
          var p = document.getElementById('progreso');
          var m = new DOMMatrixReadOnly(getComputedStyle(p).transform === 'none' ? 'matrix(1,0,0,1,0,0)' : getComputedStyle(p).transform);
          return {
            activos: activos.map(function (a) { return a.getAttribute('href'); }),
            aria: document.querySelectorAll('.navegacion a[aria-current="location"]').length,
            progreso: m.a,
            compacta: document.getElementById('cabecera').classList.contains('compacta'),
            y: Math.round(scrollY)
          };
        """)
        ctx.igual(r["activos"], [hash_], f"enlace activo en {etiqueta}")
        ctx.igual(r["aria"], 1, f"aria-current en {etiqueta}")
        ctx.check(r["compacta"], f"cabecera compacta en {etiqueta}")
        return r

    r1 = estado_seccion("#proyectos", "Proyectos")
    ctx.check(0.02 < r1["progreso"] < 0.98, f"progreso raro en Proyectos: {r1['progreso']}")
    estado_seccion("#principios", "Filosofía")
    estado_seccion("#novedades", "Novedades")
    estado_seccion("#codigo", "Código")
    ctx.js("window.scrollTo(0, document.documentElement.scrollHeight); return true;")
    ctx.sleep(0.25)
    fin = ctx.js("""
      var m = new DOMMatrixReadOnly(getComputedStyle(document.getElementById('progreso')).transform);
      var activo = document.querySelector('.navegacion a.activo');
      return { progreso: m.a, activos: document.querySelectorAll('.navegacion a.activo').length,
               activo: activo ? activo.getAttribute('href') : '' };
    """)
    ctx.check(fin["progreso"] >= 0.99, f"progreso al final: {fin['progreso']}")
    ctx.igual(fin["activos"], 1, "al pie debe seguir activa la última sección (Código)")
    ctx.igual(fin["activo"], "#codigo", "sección activa al pie")


@prueba("foco visible, salto al contenido y áreas táctiles de 44 px")
def prueba_foco(ctx: Ctx):
    ctx.cargar(1440, 986)
    enfocado = ctx.js("""
      var s = document.querySelector('.saltar');
      s.focus();
      return document.activeElement === s;
    """)
    ctx.check(enfocado, "el enlace de salto no recibe foco")
    ctx.sleep(0.35)  # deja terminar su transición de entrada
    r = ctx.js("""
      var s = document.querySelector('.saltar');
      var cs = getComputedStyle(s);
      var rect = s.getBoundingClientRect();
      var anclas = Array.prototype.slice.call(document.querySelectorAll('a[href]'));
      var malas = [];
      anclas.forEach(function (a) {
        var r = a.getBoundingClientRect();
        var c = getComputedStyle(a);
        if (c.display === 'none' || c.visibility === 'hidden' || r.width === 0 || r.height === 0) return;
        if (r.height < 44 || r.width < 44) {
          malas.push({ texto: (a.textContent || a.getAttribute('aria-label') || '').replace(/\\s+/g, ' ').trim().slice(0, 32), w: Math.round(r.width), h: Math.round(r.height) });
        }
      });
      var primero = anclas.filter(function (a) { return a.tabIndex >= 0; })[0];
      return {
        enfocado: document.activeElement === s, top: Math.round(rect.top), height: Math.round(rect.height),
        transform: cs.transform, anclas: anclas.length, malas: malas,
        primero: primero ? (primero.getAttribute('class') || '') : '',
        totalFoco: anclas.filter(function (a) { return a.tabIndex >= 0; }).length
      };
    """)
    ctx.check(r["enfocado"], "el enlace de salto no conserva el foco")
    ctx.check(0 <= r["top"] <= 24 and r["height"] >= 44, f"enlace de salto fuera de vista: top {r['top']} alto {r['height']}")
    ctx.igual(r["malas"], [], "áreas táctiles menores a 44 px en escritorio")
    ctx.check(r["anclas"] >= 15 and r["totalFoco"] == r["anclas"], "todos los enlaces deben ser enfocables")
    ctx.check("saltar" in r["primero"], f"el primer enlace enfocable debe ser Saltar: {r['primero']}")


@prueba("móvil real 390 y 320 px: sin desbordes y todo legible/táctil")
def prueba_movil(ctx: Ctx):
    # Firefox headless no permite ventanas de menos de 500 px de ancho; para
    # probar anchos reales de teléfono se usa un <iframe> del ancho exacto,
    # cuyo viewport propio activa las media queries igual que un móvil.
    marco = ctx.tmp / "app" / "marco-movil.html"
    marco.write_text(
        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
        "<style>html,body{margin:0;padding:0;background:#000}"
        "iframe{border:0;display:block}</style></head><body>"
        "<iframe id='marco' src='index.html' width='390' height='844'></iframe>"
        "</body></html>",
        encoding="utf-8",
    )
    ctx.c.ventana(1200, 986)
    ctx.sleep(0.15)
    ctx.c.navegar(marco.as_uri())
    ctx.wait_js("document.readyState === 'complete'")
    ctx.wait_js(
        "(function () {"
        "var f = document.getElementById('marco');"
        "var w = f && f.contentWindow, d = f && f.contentDocument;"
        "return !!(w && d && d.readyState === 'complete' && w.document.fonts "
        "&& w.document.fonts.status === 'loaded' && w.__erroresPrueba);"
        "})()",
        timeout=8,
    )
    ctx.sleep(0.25)
    ctx.js("""
      var d = document.getElementById('marco').contentDocument;
      var st = d.createElement('style');
      st.id = 'prueba-marco';
      st.textContent = 'html { scroll-behavior: auto !important; scrollbar-width: none; }';
      d.head.appendChild(st);
      return true;
    """)

    datos = ctx.js("""
      var f = document.getElementById('marco'), w = f.contentWindow, d = f.contentDocument;
      var doc = d.documentElement, body = d.body;
      var nav = d.getElementById('menu-movil');
      var menuBtn = d.getElementById('menu-boton');
      var github = d.querySelector('.cabecera .boton-github');
      var rgh = github.getBoundingClientRect();
      var rmb = menuBtn.getBoundingClientRect();
      var navCS = w.getComputedStyle(nav);
      var menuCS = w.getComputedStyle(menuBtn);
      var cards = Array.prototype.map.call(d.querySelectorAll('article.proyecto'), function (p) {
        var r = p.getBoundingClientRect();
        var art = p.querySelector('.arte').getBoundingClientRect();
        var info = p.querySelector('.proyecto-info').getBoundingClientRect();
        return {
          left: Math.round(r.left), right: Math.round(r.right), width: Math.round(r.width),
          grid: w.getComputedStyle(p).gridTemplateColumns.split(' ').length,
          arteDentro: art.left >= r.left - 1 && art.right <= r.right + 1 && art.width >= 240,
          infoDentro: info.left >= r.left - 1 && info.right <= r.right + 1,
          ctaAlto: Math.round(p.querySelector('.enlace-proyecto').getBoundingClientRect().height)
        };
      });
      return {
        inner: [w.innerWidth, w.innerHeight],
        scrollW: doc.scrollWidth, bodyW: body.scrollWidth, clientW: doc.clientWidth,
        navDisplay: navCS.display, navVisibility: navCS.visibility, navAbierta: nav.classList.contains('abierta'),
        menuDisplay: menuCS.display, menuW: Math.round(rmb.width), menuH: Math.round(rmb.height),
        menuAria: menuBtn.getAttribute('aria-expanded'),
        menuControls: menuBtn.getAttribute('aria-controls'),
        menuLabel: menuBtn.getAttribute('aria-label'),
        githubVisible: w.getComputedStyle(github).display !== 'none' && rgh.width >= 44 && rgh.height >= 44,
        cards: cards
      };
    """)
    ctx.check(datos["inner"][0] == 390, f"ancho del iframe inesperado: {datos['inner']}")
    ctx.check(datos["scrollW"] <= 390 and datos["bodyW"] <= 390 and datos["clientW"] == 390,
              f"desborde horizontal a 390 px: scroll {datos['scrollW']} body {datos['bodyW']} cliente {datos['clientW']}")
    ctx.igual(datos["navDisplay"], "flex", "navegación móvil es panel desplegable")
    ctx.igual(datos["navVisibility"], "hidden", "panel móvil cerrado al inicio")
    ctx.check(not datos["navAbierta"], "panel móvil no debe iniciar abierto")
    ctx.check(datos["menuDisplay"] in ("inline-flex", "flex") and datos["menuW"] >= 44 and datos["menuH"] >= 44,
              f"botón de menú móvil oculto o pequeño: {datos['menuDisplay']} {datos['menuW']}×{datos['menuH']}")
    ctx.igual(datos["menuAria"], "false", "aria-expanded inicial del menú")
    ctx.igual(datos["menuControls"], "menu-movil", "aria-controls del botón de menú")
    ctx.check("Abrir" in datos["menuLabel"], f"etiqueta inicial del botón de menú: {datos['menuLabel']}")
    ctx.check(not datos["githubVisible"], "GitHub del encabezado debe estar dentro del menú en móvil")
    for i, c in enumerate(datos["cards"], 1):
        ctx.check(c["left"] >= 10 and c["right"] <= 390 - 10, f"tarjeta {i} fuera del viewport: {c}")
        ctx.check(c["grid"] == 1, f"tarjeta {i} no es de una columna")
        ctx.check(c["arteDentro"] and c["infoDentro"], f"contenido fuera de tarjeta {i}: {c}")
        ctx.check(c["ctaAlto"] >= 44, f"CTA pequeño en tarjeta {i}: {c['ctaAlto']}")

    # Menú móvil accesible: abrir, enlaces, Escape, clic fuera y cierre al elegir sección.
    ctx.js("""
      var d = document.getElementById('marco').contentDocument;
      var boton = d.getElementById('menu-boton');
      boton.focus();
      boton.click();
      return true;
    """)
    ctx.sleep(0.35)
    menu = ctx.js("""
      var f = document.getElementById('marco'), w = f.contentWindow, d = f.contentDocument;
      var boton = d.getElementById('menu-boton');
      var nav = d.getElementById('menu-movil');
      var r = nav.getBoundingClientRect();
      var enlaces = Array.prototype.map.call(nav.querySelectorAll('a'), function (a) {
        var ra = a.getBoundingClientRect();
        var cs = w.getComputedStyle(a);
        return {
          texto: a.textContent.replace(/\\s+/g, ' ').trim(),
          href: a.getAttribute('href'),
          w: Math.round(ra.width), h: Math.round(ra.height),
          visible: cs.display !== 'none' && cs.visibility !== 'hidden' && ra.width > 0 && ra.height > 0,
          dentro: ra.left >= r.left - 1 && ra.right <= r.right + 1 && ra.top >= r.top - 1 && ra.bottom <= r.bottom + 1
        };
      });
      return {
        aria: boton.getAttribute('aria-expanded'),
        label: boton.getAttribute('aria-label'),
        abierta: nav.classList.contains('abierta'),
        visibility: w.getComputedStyle(nav).visibility,
        opacity: parseFloat(w.getComputedStyle(nav).opacity),
        rect: { left: Math.round(r.left), right: Math.round(r.right), top: Math.round(r.top), bottom: Math.round(r.bottom) },
        enlaces: enlaces,
        scrollW: d.documentElement.scrollWidth,
        inner: [w.innerWidth, w.innerHeight]
      };
    """)
    ctx.igual(menu["aria"], "true", "aria-expanded al abrir menú")
    ctx.check("Cerrar" in menu["label"], f"etiqueta al abrir menú: {menu['label']}")
    ctx.check(menu["abierta"] and menu["visibility"] == "visible" and menu["opacity"] > 0.9,
              f"panel móvil no visible al abrir: {menu}")
    ctx.check(menu["rect"]["left"] >= 10 and menu["rect"]["right"] <= menu["inner"][0] - 10
              and menu["rect"]["top"] >= 60 and menu["rect"]["bottom"] <= menu["inner"][1],
              f"panel móvil fuera del viewport: {menu['rect']}")
    ctx.igual([e["texto"] for e in menu["enlaces"]], ["Proyectos", "Filosofía", "Novedades", "Código", "GitHub"],
              "enlaces del menú móvil")
    ctx.igual([e["href"] for e in menu["enlaces"]],
              ["#proyectos", "#principios", "#novedades", "#codigo", "https://github.com/datherx"],
              "destinos del menú móvil")
    for enlace in menu["enlaces"]:
        ctx.check(enlace["visible"] and enlace["h"] >= 44 and enlace["dentro"],
                  f"enlace de menú móvil mal dimensionado o fuera del panel: {enlace}")
    ctx.check(menu["scrollW"] <= menu["inner"][0], f"desborde con menú abierto: {menu['scrollW']}")

    cerrado = ctx.js("""
      var d = document.getElementById('marco').contentDocument;
      d.getElementById('menu-boton').click();
      var boton = d.getElementById('menu-boton');
      var nav = d.getElementById('menu-movil');
      return {
        aria: boton.getAttribute('aria-expanded'),
        label: boton.getAttribute('aria-label'),
        abierta: nav.classList.contains('abierta')
      };
    """)
    ctx.igual(cerrado, {"aria": "false", "label": "Abrir menú", "abierta": False},
              "el botón debe cerrar el menú y restaurar su etiqueta")

    escape = ctx.js("""
      var f = document.getElementById('marco'), w = f.contentWindow, d = f.contentDocument;
      var boton = d.getElementById('menu-boton');
      boton.focus();
      boton.click();
      var abierto = d.getElementById('menu-movil').classList.contains('abierta');
      d.dispatchEvent(new w.KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
      return {
        abierto: abierto,
        cerrado: !d.getElementById('menu-movil').classList.contains('abierta'),
        aria: boton.getAttribute('aria-expanded'),
        foco: d.activeElement === boton
      };
    """)
    ctx.igual(escape, {"abierto": True, "cerrado": True, "aria": "false", "foco": True},
              "Escape debe cerrar el menú y devolver el foco al botón")

    enlace_cierra = ctx.js("""
      var f = document.getElementById('marco'), w = f.contentWindow, d = f.contentDocument;
      var boton = d.getElementById('menu-boton');
      boton.click();
      var abierto = d.getElementById('menu-movil').classList.contains('abierta');
      d.querySelector('#menu-movil a[href="#proyectos"]').click();
      return {
        abierto: abierto,
        cerrado: !d.getElementById('menu-movil').classList.contains('abierta'),
        aria: boton.getAttribute('aria-expanded')
      };
    """)
    ctx.igual(enlace_cierra, {"abierto": True, "cerrado": True, "aria": "false"},
              "elegir una sección debe cerrar el menú")
    ctx.sleep(0.2)

    fuera_cierra = ctx.js("""
      var f = document.getElementById('marco'), w = f.contentWindow, d = f.contentDocument;
      var boton = d.getElementById('menu-boton');
      w.scrollTo(0, 0);
      boton.click();
      var abierto = d.getElementById('menu-movil').classList.contains('abierta');
      var Ev = w.PointerEvent || w.MouseEvent;
      d.querySelector('main').dispatchEvent(new Ev('pointerdown', { bubbles: true }));
      return {
        abierto: abierto,
        cerrado: !d.getElementById('menu-movil').classList.contains('abierta'),
        aria: boton.getAttribute('aria-expanded')
      };
    """)
    ctx.igual(fuera_cierra, {"abierto": True, "cerrado": True, "aria": "false"},
              "un clic fuera debe cerrar el menú")
    ctx.sleep(0.15)

    total = ctx.js("return document.getElementById('marco').contentDocument.querySelectorAll('[data-reveal]').length")
    ctx.check(total >= 10, f"pocos revelables en móvil: {total}")
    for i in range(total):
        ctx.js("""
          var d = document.getElementById('marco').contentDocument;
          var e = d.querySelectorAll('[data-reveal]')[arguments[0]];
          if (e) e.scrollIntoView({ block: 'center', inline: 'nearest', behavior: 'instant' });
          return !!e;
        """, i)
        ctx.sleep(0.12)
    ctx.sleep(0.2)
    movil = ctx.js("""
      var f = document.getElementById('marco'), w = f.contentWindow, d = f.contentDocument;
      var malas = [];
      Array.prototype.forEach.call(d.querySelectorAll('a[href]'), function (a) {
        var r = a.getBoundingClientRect();
        var c = w.getComputedStyle(a);
        if (c.display === 'none' || c.visibility === 'hidden' || r.width === 0 || r.height === 0) return;
        if (r.height < 44 || r.width < 44) {
          malas.push([(a.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 34), Math.round(r.width), Math.round(r.height)]);
        }
      });
      var fuera = Array.prototype.slice.call(d.querySelectorAll('.arte, .proyecto, .pie, .pie-nav a')).filter(function (e) {
        var r = e.getBoundingClientRect();
        return r.right > w.innerWidth + 1 || r.left < -1;
      }).length;
      return {
        visibles: d.querySelectorAll('[data-reveal].visible').length,
        total: d.querySelectorAll('[data-reveal]').length,
        malas: malas,
        scrollW: d.documentElement.scrollWidth,
        overflowExtra: fuera,
        errores: (w.__erroresPrueba || []).slice()
      };
    """)
    ctx.igual(movil["visibles"], movil["total"], "revelado en móvil")
    ctx.igual(movil["malas"], [], "áreas táctiles móviles < 44 px")
    ctx.check(movil["scrollW"] <= 390, f"desborde tras revelar: {movil['scrollW']}")
    ctx.igual(movil["overflowExtra"], 0, "elementos fuera del viewport tras revelar")
    ctx.igual(movil["errores"], [], "errores de consola en iframe móvil")

    # Ancho mínimo tipo iPhone SE / Android pequeño.
    ctx.js("""
      var f = document.getElementById('marco');
      f.style.width = '320px'; f.style.height = '700px';
      f.contentWindow.scrollTo(0, 0);
      return true;
    """)
    ctx.sleep(0.45)
    mini = ctx.js("""
      var f = document.getElementById('marco'), w = f.contentWindow, d = f.contentDocument;
      var overflow = d.documentElement.scrollWidth - w.innerWidth;
      var h1 = d.querySelector('h1').getBoundingClientRect();
      var arts = Array.prototype.map.call(d.querySelectorAll('.arte'), function (a) {
        var r = a.getBoundingClientRect(); return r.left >= 0 && r.right <= w.innerWidth + 1;
      });
      var malas = 0;
      Array.prototype.forEach.call(d.querySelectorAll('a[href]'), function (a) {
        var r = a.getBoundingClientRect();
        var c = w.getComputedStyle(a);
        if (c.display === 'none' || c.visibility === 'hidden' || r.width === 0 || r.height === 0) return;
        if (r.height < 44 || r.width < 44) malas++;
      });
      var boton = d.getElementById('menu-boton');
      var rb = boton.getBoundingClientRect();
      return { inner: w.innerWidth, overflow: overflow,
               h1Dentro: h1.left >= 0 && h1.right <= w.innerWidth + 1,
               artesDentro: arts.every(function (x) { return x; }), malas: malas,
               menuDisplay: w.getComputedStyle(boton).display,
               menuW: Math.round(rb.width), menuH: Math.round(rb.height),
               menuDentro: rb.right <= w.innerWidth + 1 && rb.left >= 0 };
    """)
    ctx.igual(mini["inner"], 320, "ancho mínimo del iframe")
    ctx.check(mini["overflow"] <= 0, f"desborde a 320 px: {mini['overflow']}")
    ctx.check(mini["h1Dentro"], "h1 desbordado a 320 px")
    ctx.check(mini["artesDentro"], "arte desbordado a 320 px")
    ctx.igual(mini["malas"], 0, "áreas táctiles < 44 px a 320")
    ctx.check(mini["menuDisplay"] in ("inline-flex", "flex") and mini["menuW"] >= 44 and mini["menuH"] >= 44
              and mini["menuDentro"], f"botón de menú a 320 px: {mini}")

    menu320 = ctx.js("""
      var f = document.getElementById('marco'), w = f.contentWindow, d = f.contentDocument;
      d.getElementById('menu-boton').click();
      var nav = d.getElementById('menu-movil');
      var r = nav.getBoundingClientRect();
      var alturas = Array.prototype.map.call(nav.querySelectorAll('a'), function (a) {
        return Math.round(a.getBoundingClientRect().height);
      });
      var res = {
        abierta: nav.classList.contains('abierta'),
        dentro: r.left >= 0 && r.right <= w.innerWidth + 1 && r.top >= 0 && r.bottom <= w.innerHeight + 1,
        overflow: d.documentElement.scrollWidth - w.innerWidth,
        alturas: alturas
      };
      d.getElementById('menu-boton').click();
      return res;
    """)
    ctx.check(menu320["abierta"] and menu320["dentro"] and menu320["overflow"] <= 0,
              f"menú móvil desbordado o fuera de 320 px: {menu320}")
    ctx.check(all(h >= 44 for h in menu320["alturas"]) and len(menu320["alturas"]) == 5,
              f"enlaces del menú a 320 px: {menu320['alturas']}")


@prueba("prefers-reduced-motion: sin animaciones y canvas estático")
def prueba_reducido(ctx: Ctx):
    cliente = Cliente(prefs={"ui.prefersReducedMotion": 1})
    try:
        sub = Ctx(cliente, ctx.url, ctx.tmp, ctx.capturas)
        sub.cargar(1440, 986)
        reduce = sub.js("return matchMedia('(prefers-reduced-motion: reduce)').matches")
        sub.check(reduce, "la preferencia de movimiento reducido no se activó")
        datos = sub.js("""
          function anim(sel, pseudo) {
            var e = document.querySelector(sel);
            return e ? getComputedStyle(e, pseudo || null).animationName : '(ausente)';
          }
          var revelables = Array.prototype.slice.call(document.querySelectorAll('[data-reveal]'));
          var canvas = document.getElementById('horizonte');
          var ctx2 = canvas.getContext('2d');
          var d = ctx2.getImageData(0, 0, canvas.width, canvas.height).data;
          var pintados = 0;
          for (var p = 0; p < d.length / 4; p += 197) {
            if (d[p * 4 + 3] > 8) pintados++;
          }
          return {
            visibles: revelables.filter(function (e) { return e.classList.contains('visible'); }).length,
            total: revelables.length,
            opacidades: revelables.map(function (e) { return getComputedStyle(e).opacity; }),
            entrada: anim('.hero h1'),
            mariposa: anim('.hero-mariposa'),
            alas: anim('.hero-mariposa-alas'),
            cinta: anim('.cinta-pista'),
            chip: anim('.ac-chip'),
            moAlas: anim('.mo-alas'),
            bajar: anim('.hero-bajar-linea', '::after'),
            pintados: pintados,
            scrollW: document.documentElement.scrollWidth,
            innerW: innerWidth
          };
        """)
        sub.igual(datos["visibles"], datos["total"], "todo debe estar visible sin animación")
        sub.check(all(o == "1" for o in datos["opacidades"]), "opacidades bajo movimiento reducido")
        for clave in ("entrada", "mariposa", "alas", "cinta", "chip", "moAlas", "bajar"):
            sub.igual(datos[clave], "none", f"animación {clave} bajo movimiento reducido")
        sub.check(datos["pintados"] >= 100, f"canvas vacío bajo movimiento reducido: {datos['pintados']}")
        sub.check(datos["scrollW"] <= datos["innerW"], "desborde bajo movimiento reducido")

        f1 = sub.js("""
          var l = document.getElementById('horizonte'), x = l.getContext('2d');
          var d = x.getImageData(0, 0, l.width, l.height).data, s = 0;
          for (var p = 0; p < d.length / 4; p += 197) s = (s + (d[p*4]+d[p*4+1]+d[p*4+2])*d[p*4+3]) % 1000000007;
          return s;
        """)
        sub.sleep(0.45)
        f2 = sub.js("""
          var l = document.getElementById('horizonte'), x = l.getContext('2d');
          var d = x.getImageData(0, 0, l.width, l.height).data, s = 0;
          for (var p = 0; p < d.length / 4; p += 197) s = (s + (d[p*4]+d[p*4+1]+d[p*4+2])*d[p*4+3]) % 1000000007;
          return s;
        """)
        sub.igual(f2, f1, "el canvas debe permanecer estático con movimiento reducido")

        sub.js("var b = document.getElementById('cabecera'); window.scrollTo(0, document.documentElement.scrollHeight); return true;")
        sub.sleep(0.25)
        estado = sub.js("""
          var m = new DOMMatrixReadOnly(getComputedStyle(document.getElementById('progreso')).transform);
          return { compacta: document.getElementById('cabecera').classList.contains('compacta'), progreso: m.a };
        """)
        sub.check(estado["compacta"] and estado["progreso"] >= 0.99, f"cabecera/progreso con movimiento reducido: {estado}")

        sub.c.ventana(390, 930)
        sub.sleep(0.4)
        sub.js("window.scrollTo(0, 0); return true;")
        sub.sleep(0.25)
        movil = sub.js("""
          var l = document.getElementById('horizonte'), x = l.getContext('2d');
          var d = x.getImageData(0, 0, l.width, l.height).data, s = 0, pinta = 0;
          for (var p = 0; p < d.length / 4; p += 197) {
            if (d[p*4+3] > 8) pinta++;
            s = (s + (d[p*4]+d[p*4+1]+d[p*4+2])*d[p*4+3]) % 1000000007;
          }
          return { w: l.width, pintados: pinta, overflow: document.documentElement.scrollWidth - innerWidth, firma: s };
        """)
        sub.check(movil["w"] > 300 and movil["pintados"] >= 40, f"canvas móvil no redibujado: {movil['w']} / {movil['pintados']}")
        sub.check(movil["overflow"] <= 0, f"desborde móvil con movimiento reducido: {movil['overflow']}")
        sub.sleep(0.35)
        firma3 = sub.js("""
          var l = document.getElementById('horizonte'), x = l.getContext('2d');
          var d = x.getImageData(0, 0, l.width, l.height).data, s = 0;
          for (var p = 0; p < d.length / 4; p += 197) s = (s + (d[p*4]+d[p*4+1]+d[p*4+2])*d[p*4+3]) % 1000000007;
          return s;
        """)
        sub.igual(firma3, movil["firma"], "el canvas móvil debe permanecer estático")
        sub.revisar_errores()
    finally:
        try:
            cliente.cerrar()
        finally:
            cliente.limpiar()


class _ManejadorSilencioso(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):  # noqa: A002
        pass


@prueba("404 con rutas absolutas y estilos cargados")
def prueba_404(ctx: Ctx):
    handler = functools.partial(_ManejadorSilencioso, directory=str(RAIZ))
    servidor = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
    hilo.start()
    try:
        puerto = servidor.server_address[1]
        base = f"http://127.0.0.1:{puerto}"
        ctx.c.navegar(base + "/404.html")
        ctx.wait_js("document.readyState === 'complete'")
        ctx.sleep(0.3)
        try:
            ctx.wait_js("document.fonts && document.fonts.status === 'loaded'", timeout=2.0)
        except AssertionError:
            pass
        datos = ctx.js("""
          function cs(sel, prop) { return getComputedStyle(document.querySelector(sel))[prop]; }
          var h1 = document.querySelector('h1');
          return {
            lang: document.documentElement.lang,
            robots: (document.querySelector('meta[name=robots]') || {}).content || '',
            bg: cs('body', 'backgroundColor'),
            h1: h1.textContent.replace(/\\s+/g, ' ').trim(),
            fuente: cs('h1', 'fontFamily'),
            color: cs('.error-codigo', 'color'),
            codigoSize: parseFloat(cs('.error-codigo', 'fontSize')),
            hide: Array.prototype.map.call(document.querySelectorAll('link[rel=icon], link[rel="apple-touch-icon"], link[rel=stylesheet]'), function (l) { return l.href; }),
            enlaces: Array.prototype.map.call(document.querySelectorAll('a[href]'), function (a) { return a.getAttribute('href'); }),
            fuentesError: Array.prototype.filter.call(document.fonts, function (f) { return f.status === 'error'; }).length,
            recursos: performance.getEntriesByType('resource').map(function (r) { return r.name; }),
            overflow: document.documentElement.scrollWidth - innerWidth,
            innerW: innerWidth
          };
        """)
        ctx.igual(datos["lang"], "es-MX", "lang de 404")
        ctx.check("noindex" in datos["robots"], "404 debe ser noindex")
        ctx.igual(datos["bg"], "rgb(11, 11, 12)", "fondo ónix en 404")
        ctx.igual(datos["h1"], "Este horizonte no existe.", "h1 de 404 inesperado")
        ctx.check("Space Grotesk" in datos["fuente"], f"tipografía de 404 no aplicada: {datos['fuente']}")
        ctx.check(datos["codigoSize"] >= 70, f"404 decorativo pequeño: {datos['codigoSize']}px")
        ctx.check(datos["color"] != "rgb(0, 0, 0)", "color del 404 decorativo")
        ctx.igual(datos["fuentesError"], 0, "fuentes con error en 404")
        ctx.check(datos["overflow"] <= 0, f"desborde horizontal en 404: {datos['overflow']}")
        for href in datos["enlaces"]:
            if href.startswith("https://"):
                ctx.check(href.startswith("https://github.com/datherx"), f"enlace externo inesperado en 404: {href}")
            elif href.startswith("#"):
                existe = ctx.js("return !!document.getElementById(arguments[0])", href[1:])
                ctx.check(existe, f"ancla rota en 404: {href}")
            elif href.startswith("/"):
                ruta = href.split("#", 1)[0] or "/"
                url = base + ruta
                try:
                    with urllib.request.urlopen(url, timeout=5) as resp:
                        ctx.igual(resp.status, 200, f"destino {href}")
                except Exception as exc:
                    raise AssertionError(f"no responde {url}: {exc}") from exc
            else:
                raise AssertionError(f"enlace inesperado en 404: {href}")
        for recurso in datos["recursos"]:
            ctx.check(recurso.startswith(base + "/"), f"recurso fuera del origen en 404: {recurso}")
        for recurso in sorted(set(datos["hide"])):
            with urllib.request.urlopen(recurso, timeout=5) as resp:
                ctx.igual(resp.status, 200, f"recurso de 404 {recurso}")
        ctx.foto("404")
    finally:
        servidor.shutdown()
        servidor.server_close()
        hilo.join(timeout=3)


# ---------------------------------------------------------------------------
# Capturas de evidencia (opcional)
# ---------------------------------------------------------------------------

def tomar_capturas(ctx: Ctx) -> None:
    ctx.cargar(1440, 986)
    ctx.scroll_instantaneo()
    ctx.js("window.scrollTo(0, 0); return true;")
    ctx.sleep(0.7)
    ctx.foto("escritorio-hero")
    ctx.ir("#proyectos", "start")
    ctx.sleep(0.5)
    ctx.foto("escritorio-proyectos")
    for selector, nombre in (("article.proyecto:nth-of-type(1)", "escritorio-os"),
                             ("article.proyecto:nth-of-type(2)", "escritorio-academia"),
                             ("article.proyecto:nth-of-type(3)", "escritorio-monarca"),
                             ("#principios", "escritorio-principios"),
                             ("#novedades", "escritorio-novedades"),
                             ("#codigo", "escritorio-codigo")):
        ctx.ir(selector, "center")
        ctx.sleep(0.5)
        ctx.foto(nombre)
    ctx.js("window.scrollTo(0, document.documentElement.scrollHeight); return true;")
    ctx.sleep(0.7)
    ctx.foto("escritorio-pie")

    ctx.cargar(500, 930)
    ctx.scroll_instantaneo()
    ctx.js("window.scrollTo(0, 0); return true;")
    ctx.sleep(0.6)
    ctx.foto("movil-hero")
    ctx.js("document.getElementById('menu-boton').click(); return true;")
    ctx.sleep(0.4)
    ctx.foto("movil-menu")
    ctx.js("document.getElementById('menu-boton').click(); return true;")
    ctx.sleep(0.25)
    ctx.ir("#proyectos", "start")
    ctx.sleep(0.4)
    ctx.foto("movil-proyectos")
    for selector, nombre in (("article.proyecto:nth-of-type(1)", "movil-os"),
                             ("article.proyecto:nth-of-type(2)", "movil-academia"),
                             ("article.proyecto:nth-of-type(3)", "movil-monarca"),
                             ("#principios", "movil-principios"),
                             ("#novedades", "movil-novedades"),
                             ("#codigo", "movil-codigo")):
        ctx.ir(selector, "center")
        ctx.sleep(0.45)
        ctx.foto(nombre)
    ctx.js("window.scrollTo(0, document.documentElement.scrollHeight); return true;")
    ctx.sleep(0.7)
    ctx.foto("movil-pie")


# ---------------------------------------------------------------------------
# Ejecutor
# ---------------------------------------------------------------------------

def main() -> int:
    parser = argparse.ArgumentParser(description="Pruebas de navegador del portal DatherX")
    parser.add_argument("--solo", default="", help="ejecuta solo pruebas cuyo nombre contenga este texto")
    parser.add_argument("--capturas", default="", help="directorio donde guardar capturas de evidencia")
    parser.add_argument("--conservar", action="store_true", help="conserva el directorio temporal y el perfil")
    args = parser.parse_args()

    tmp = Path(tempfile.mkdtemp(prefix="portal-navegador-"))
    url = preparar_app(RAIZ, tmp)
    capturas = Path(args.capturas) if args.capturas else None
    if capturas:
        capturas.mkdir(parents=True, exist_ok=True)
        for viejo in capturas.glob("*.png"):
            viejo.unlink()
    cliente = None
    fallos = 0
    ejecutadas = 0
    inicio = time.monotonic()
    try:
        cliente = Cliente()
        ctx = Ctx(cliente, url, tmp, capturas)
        seleccion = [(n, f) for n, f in PRUEBAS if args.solo.lower() in n.lower()]
        if not seleccion:
            print("No hay pruebas que coincidan con --solo.")
            return 2
        for nombre, fn in seleccion:
            ejecutadas += 1
            t0 = time.monotonic()
            try:
                fn(ctx)
            except AssertionError as exc:
                fallos += 1
                print(f"FALLO {ejecutadas:02d} — {nombre} ({time.monotonic() - t0:.2f}s)")
                print(f"       {exc}")
            except Exception as exc:  # error inesperado del harness
                fallos += 1
                print(f"ERROR {ejecutadas:02d} — {nombre} ({time.monotonic() - t0:.2f}s): {exc}")
                traceback.print_exc()
            else:
                try:
                    ctx.revisar_errores()
                except AssertionError as exc:
                    fallos += 1
                    print(f"FALLO {ejecutadas:02d} — {nombre} ({time.monotonic() - t0:.2f}s)")
                    print(f"       {exc}")
                else:
                    print(f"ok    {ejecutadas:02d} — {nombre} ({time.monotonic() - t0:.2f}s)")
        if capturas and not args.solo:
            try:
                tomar_capturas(ctx)
                print("Capturas guardadas en", capturas)
            except Exception as exc:
                fallos += 1
                print("FALLO capturas:", exc)
    finally:
        if cliente:
            cliente.cerrar()
        if args.conservar:
            print(f"Temporal conservado: {tmp}")
        else:
            shutil.rmtree(tmp, ignore_errors=True)
            if cliente:
                cliente.limpiar()
    print(f"\n{ejecutadas - fallos}/{ejecutadas} pruebas de navegador OK en {time.monotonic() - inicio:.1f}s")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
