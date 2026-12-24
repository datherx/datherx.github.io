#!/usr/bin/env python3
"""Revisión estática del portal principal de DatherX.

Uso:
    python3 pruebas/verifica.py

Solo usa la biblioteca estándar. Comprueba estructura, metadatos, enlaces,
privacidad, recursos locales, licencias, CSS, JS y consistencia del sitemap.
No sustituye a pruebas/navegador/ejecutar.py.
"""

from __future__ import annotations

import json
import re
import shutil
import struct
import subprocess
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
FALLOS: list[str] = []
OK = 0


def ok(mensaje: str) -> None:
    global OK
    OK += 1
    print(f"ok    {mensaje}")


def fallo(mensaje: str) -> None:
    FALLOS.append(mensaje)
    print(f"FALLO {mensaje}")


def revisar(cond: bool, mensaje: str) -> bool:
    if cond:
        ok(mensaje)
    else:
        fallo(mensaje)
    return cond


class Documento(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.etiquetas: list[tuple[str, dict[str, str]]] = []
        self.ids: list[str] = []
        self.refs: list[tuple[str, str, str]] = []
        self.textos_por_tag: dict[str, list[str]] = {}
        self._pila: list[tuple[str, list[str]]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        d = {k.lower(): (v if v is not None else "") for k, v in attrs}
        self.etiquetas.append((tag, d))
        if "id" in d:
            self.ids.append(d["id"])
        for attr in ("href", "src", "action", "poster", "data"):
            if attr in d:
                self.refs.append((attr, d[attr], tag))
        if tag not in ("meta", "link", "br", "hr", "img", "input", "source", "path", "circle", "rect", "line", "stop", "use"):
            self._pila.append((tag, []))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        d = {k.lower(): (v if v is not None else "") for k, v in attrs}
        self.etiquetas.append((tag, d))
        if "id" in d:
            self.ids.append(d["id"])
        for attr in ("href", "src", "action", "poster", "data"):
            if attr in d:
                self.refs.append((attr, d[attr], tag))

    def handle_endtag(self, tag: str) -> None:
        for i in range(len(self._pila) - 1, -1, -1):
            if self._pila[i][0] == tag:
                nombre, partes = self._pila[i]
                del self._pila[i:]
                texto = re.sub(r"\s+", " ", " ".join(partes)).strip()
                self.textos_por_tag.setdefault(nombre, []).append(texto)
                if self._pila:
                    self._pila[-1][1].extend(partes)
                break

    def handle_data(self, data: str) -> None:
        if self._pila:
            self._pila[-1][1].append(data)


def leer_doc(ruta: Path) -> tuple[str, Documento]:
    crudo = ruta.read_text(encoding="utf-8")
    doc = Documento()
    doc.feed(crudo)
    doc.close()
    return crudo, doc


def atributos(doc: Documento, tag: str) -> list[dict[str, str]]:
    return [d for t, d in doc.etiquetas if t == tag]


def meta(doc: Documento, nombre: str, valor: str) -> str | None:
    for d in atributos(doc, "meta"):
        if d.get(nombre) == valor:
            return d.get("content", "")
    return None


def meta_prop(doc: Documento, prop: str) -> str | None:
    return meta(doc, "property", prop)


def resolver_local(ref: str, base: Path, html: bool = True) -> Path | None:
    if not ref or ref.startswith(("#", "mailto:", "tel:", "data:", "javascript:")):
        return None
    if re.match(r"^[a-z][a-z0-9+.-]*:", ref, re.I):
        return None
    limpio = ref.split("#", 1)[0].split("?", 1)[0]
    if not limpio:
        return None
    if limpio.startswith("/"):
        return (RAIZ / limpio.lstrip("/")).resolve()
    return (base / limpio).resolve()


def dimensiones_png(ruta: Path) -> tuple[int, int]:
    datos = ruta.read_bytes()[:24]
    if datos[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("no es PNG")
    ancho, alto = struct.unpack(">II", datos[16:24])
    return ancho, alto


# ---------------------------------------------------------------------------

def verificar_archivos() -> None:
    esperados = [
        "index.html", "404.html", "css/portal.css", "js/portal.js",
        "assets/isotipo.svg", "assets/horizontal.svg",
        "assets/favicon-32.png", "assets/isotipo-180.png",
        "assets/og.svg", "assets/og.png",
        "assets/fuentes/SpaceGrotesk-Light.ttf",
        "assets/fuentes/SpaceGrotesk-Regular.ttf",
        "assets/fuentes/SpaceGrotesk-Medium.ttf",
        "assets/fuentes/SpaceGrotesk-Bold.ttf",
        "assets/fuentes/Inter-Regular.ttf",
        "assets/fuentes/Inter-SemiBold.ttf",
        "assets/fuentes/OFL-SpaceGrotesk.txt",
        "assets/fuentes/OFL-Inter.txt",
        "LICENSE", "README.md", "robots.txt", "sitemap.xml",
        ".nojekyll", "pruebas/verifica.py",
    ]
    faltan = [r for r in esperados if not (RAIZ / r).is_file()]
    revisar(not faltan, "todos los archivos del portal existen" + (f" (faltan: {faltan})" if faltan else ""))


def verificar_png() -> None:
    pruebas = [
        ("assets/og.png", (1200, 630), 180_000),
        ("assets/isotipo-180.png", (180, 180), 20_000),
        ("assets/favicon-32.png", (32, 32), 5_000),
    ]
    for rel, dims, peso_max in pruebas:
        ruta = RAIZ / rel
        try:
            w, h = dimensiones_png(ruta)
            peso = ruta.stat().st_size
            revisar((w, h) == dims and 0 < peso <= peso_max,
                    f"{rel}: {w}×{h}, {peso} B (≤ {peso_max} B)")
        except Exception as exc:
            fallo(f"{rel}: {exc}")


def verificar_svg_fuentes() -> None:
    for rel in ("assets/isotipo.svg", "assets/horizontal.svg", "assets/og.svg"):
        try:
            raiz = ET.parse(RAIZ / rel).getroot()
            revisar(raiz.tag.endswith("svg") and bool(raiz.get("viewBox")), f"{rel}: SVG válido con viewBox")
        except Exception as exc:
            fallo(f"{rel}: SVG inválido ({exc})")

    for rel in (
        "assets/fuentes/SpaceGrotesk-Light.ttf",
        "assets/fuentes/SpaceGrotesk-Regular.ttf",
        "assets/fuentes/SpaceGrotesk-Medium.ttf",
        "assets/fuentes/SpaceGrotesk-Bold.ttf",
        "assets/fuentes/Inter-Regular.ttf",
        "assets/fuentes/Inter-SemiBold.ttf",
    ):
        ruta = RAIZ / rel
        cabecera = ruta.read_bytes()[:4]
        revisar(cabecera in (b"\x00\x01\x00\x00", b"true", b"OTTO") and ruta.stat().st_size > 80_000,
                f"{rel}: fuente TrueType/OpenType ({ruta.stat().st_size} B)")

    for rel in ("assets/fuentes/OFL-SpaceGrotesk.txt", "assets/fuentes/OFL-Inter.txt"):
        texto = (RAIZ / rel).read_text(encoding="utf-8")
        revisar("SIL OPEN FONT LICENSE" in texto.upper() and "Version 1.1" in texto,
                f"{rel}: SIL Open Font License 1.1")

    licencia = (RAIZ / "LICENSE").read_text(encoding="utf-8")
    revisar("GNU GENERAL PUBLIC LICENSE" in licencia and "Version 3" in licencia,
            "LICENSE: GPL-3.0")

    og_svg = (RAIZ / "assets/og.svg").read_text(encoding="utf-8")
    revisar("ECOSISTEMA INDEPENDIENTE" in og_svg and "TRES PRODUCTOS" not in og_svg,
            "og.svg: mensaje de ecosistema (sin «productos»)")


def verificar_index() -> None:
    ruta = RAIZ / "index.html"
    crudo, doc = leer_doc(ruta)

    revisar(re.search(r'<html lang="es-MX">', crudo) is not None, "index: lang=es-MX")
    revisar(re.search(r'<meta charset="utf-8">', crudo) is not None, "index: charset utf-8")
    revisar(meta(doc, "name", "viewport") is not None, "index: viewport")
    titulo = re.search(r"<title>(.*?)</title>", crudo, re.S)
    revisar(bool(titulo) and "DatherX" in titulo.group(1), "index: título de página")
    desc = meta(doc, "name", "description") or ""
    revisar(60 <= len(desc) <= 170, f"index: meta description ({len(desc)} caracteres)")
    revisar(re.search(r'<link rel="canonical" href="https://datherx\.github\.io/">', crudo) is not None,
            "index: canonical a https://datherx.github.io/")
    revisar(meta_prop(doc, "og:url") == "https://datherx.github.io/", "index: og:url correcto")
    revisar(meta_prop(doc, "og:image") == "https://datherx.github.io/assets/og.png", "index: og:image local")
    revisar(meta_prop(doc, "og:image:width") == "1200" and meta_prop(doc, "og:image:height") == "630",
            "index: dimensiones Open Graph 1200×630")
    revisar(meta(doc, "name", "twitter:card") == "summary_large_image", "index: twitter:card")
    revisar(meta_prop(doc, "og:locale") == "es_MX", "index: og:locale es_MX")
    revisar('hreflang="es-MX"' in crudo and 'hreflang="x-default"' in crudo, "index: hreflang es-MX y x-default")
    revisar('name="theme-color" content="#0B0B0C"' in crudo, "index: theme-color ónix")
    revisar(re.search(r'css/portal\.css\?v=5', crudo) is not None, "index: CSS versionado (?v=5)")
    preloads = [d.get("href", "") for t, d in doc.etiquetas if t == "link" and "preload" in d.get("rel", "").split()]
    revisar("assets/fuentes/SpaceGrotesk-Medium.ttf" in preloads and "assets/fuentes/Inter-Regular.ttf" in preloads,
            "index: precarga de las dos fuentes principales")

    # JSON-LD
    bloques = re.findall(r'<script type="application/ld\+json">(.*?)</script>', crudo, re.S)
    try:
        datos = json.loads(bloques[0]) if bloques else {}
        revisar(datos.get("@type") == "WebSite" and datos.get("@context") == "https://schema.org"
                and datos.get("url") == "https://datherx.github.io/",
                "index: JSON-LD WebSite válido")
    except Exception as exc:
        fallo(f"index: JSON-LD inválido ({exc})")

    # Estructura y jerarquía
    ids = doc.ids
    revisar(len(ids) == len(set(ids)), "index: sin id duplicados")
    for requerido in ("inicio", "proyectos", "principios", "novedades", "codigo", "cabecera", "progreso", "horizonte", "titulo-os", "titulo-academia", "titulo-monarca", "titulo-novedades"):
        if requerido not in ids:
            fallo(f"index: falta id #{requerido}")
    revisar({"inicio", "proyectos", "principios", "novedades", "codigo", "cabecera", "progreso", "horizonte"}.issubset(ids),
            "index: anclas principales presentes")
    h1 = doc.textos_por_tag.get("h1", [])
    revisar(len(h1) == 1, f"index: un solo h1 ({len(h1)})")
    revisar(h1 == ["Tres proyectos. Un mismo horizonte."], "index: texto del h1 con separación accesible")
    h2 = doc.textos_por_tag.get("h2", [])
    revisar(len(h2) >= 4, f"index: al menos 4 h2 ({len(h2)})")
    main = atributos(doc, "main")
    revisar(len(main) == 1 and main[0].get("id") == "contenido", "index: un landmark main#contenido")

    # Landmarks y etiquetas ARIA
    navs = atributos(doc, "nav")
    revisar(len(navs) >= 2 and all(n.get("aria-label") for n in navs), "index: navegaciones con aria-label")
    for etiqueta in ("header", "main", "footer"):
        revisar(len(atributos(doc, etiqueta)) >= 1, f"index: landmark <{etiqueta}>")

    # Menú móvil accesible
    botones_menu = [d for t, d in doc.etiquetas if t == "button" and d.get("id") == "menu-boton"]
    revisar(len(botones_menu) == 1 and botones_menu[0].get("type") == "button"
            and botones_menu[0].get("aria-expanded") == "false"
            and botones_menu[0].get("aria-controls") == "menu-movil"
            and bool(botones_menu[0].get("aria-label")),
            "index: botón de menú móvil con aria-expanded, aria-controls y etiqueta")
    revisar('id="menu-movil"' in crudo and 'class="navegacion"' in crudo,
            "index: panel de navegación móvil enlazado por aria-controls")
    revisar('class="navegacion-github"' in crudo, "index: GitHub presente dentro del menú móvil")

    # Referencias aria-labelledby -> id existente
    rotas = []
    for tag, attrs in doc.etiquetas:
        for attr in ("aria-labelledby", "aria-describedby"):
            if attr in attrs:
                for ref in attrs[attr].split():
                    if ref not in ids:
                        rotas.append(f"{tag}[{attr}={ref}]")
    revisar(not rotas, "index: aria-labelledby/describedby apuntan a ids válidos" + (f" ({rotas})" if rotas else ""))

    # Enlace de salto y foco
    saltar = [d for _, d in doc.etiquetas if "saltar" in d.get("class", "").split() and d.get("href", "").startswith("#")]
    revisar(bool(saltar) and saltar[0]["href"][1:] in ids, "index: enlace para saltar al contenido con destino válido")

    # SVG decorativos ocultos
    svgs = atributos(doc, "svg")
    revisar(all(s.get("aria-hidden") == "true" for s in svgs), f"index: los {len(svgs)} SVG son decorativos (aria-hidden)")
    revisar(not atributos(doc, "img"), "index: sin imágenes raster externas en el documento")

    # Enlaces y recursos
    locales_rotos = []
    externos = []
    anclas_rotas = []
    for attr, valor, tag in doc.refs:
        if valor.startswith("#"):
            if valor[1:] and valor[1:] not in ids:
                anclas_rotas.append(valor)
        elif valor.startswith(("http://", "https://")):
            externos.append(valor)
            if valor.startswith("http://"):
                fallo(f"index: enlace no HTTPS ({valor})")
        elif valor.startswith(("data:", "mailto:", "tel:")):
            continue
        else:
            destino = resolver_local(valor, ruta.parent)
            if destino is None or not destino.exists():
                locales_rotos.append(valor)
    revisar(not anclas_rotas, "index: anclas internas con destino" + (f" (rotas: {anclas_rotas})" if anclas_rotas else ""))
    revisar(not locales_rotos, "index: recursos locales existentes" + (f" (rotos: {locales_rotos})" if locales_rotos else ""))

    permitidos = {
        "https://datherx.github.io/datherx/",
        "https://datherx.github.io/datherx/academy/",
        "https://datherx.github.io/monarca/",
        "https://github.com/datherx",
        "https://github.com/datherx/datherx",
        "https://github.com/datherx/monarca",
        "https://github.com/datherx/datherx.github.io",
        "https://datherx.github.io/",
    }
    no_permitidos = sorted(set(externos) - permitidos)
    revisar(not no_permitidos, "index: todos los enlaces externos son de DatherX" + (f" (sobran: {no_permitidos})" if no_permitidos else ""))
    productos = {
        "DatherX OS": "https://datherx.github.io/datherx/",
        "DatherX Academia": "https://datherx.github.io/datherx/academy/",
        "MONARCA": "https://datherx.github.io/monarca/",
    }
    for nombre, url in productos.items():
        revisar(externos.count(url) >= 2, f"index: {nombre} enlazado en tarjeta y pie ({externos.count(url)} veces)")
    for repo in ("https://github.com/datherx/datherx", "https://github.com/datherx/monarca",
                 "https://github.com/datherx/datherx.github.io", "https://github.com/datherx"):
        revisar(externos.count(repo) >= 1, f"index: enlace a {repo}")

    articulos = re.findall(r'<article class="proyecto[^"]*"[^>]*>(.*?)</article>', crudo, re.S)
    revisar(len(articulos) == 3, f"index: tres tarjetas de proyecto ({len(articulos)})")
    esperados_articulos = [
        ("DatherX OS", "https://datherx.github.io/datherx/"),
        ("DatherX Academia", "https://datherx.github.io/datherx/academy/"),
        ("MONARCA", "https://datherx.github.io/monarca/"),
    ]
    for i, (bloque, (nombre, url)) in enumerate(zip(articulos, esperados_articulos), 1):
        revisar(url in bloque and 'class="enlace-proyecto"' in bloque,
                f"index: tarjeta {i} ({nombre}) tiene CTA a su web")
    revisar("catálogo abierto y en crecimiento" in crudo and "fichas organizadas por materias" in crudo,
            "index: Academia se describe sin cifras que caduquen")
    revisar("23 fichas" not in crudo and "8 materias" not in crudo,
            "index: sin conteos caducos de Academia")
    revisar(re.search(r'<span class="ac-chip[^"]*">[^<]*<b>', crudo) is None,
            "index: arte de Academia sin conteos por disciplina")
    revisar('<span class="etiqueta etiqueta-viva"><i aria-hidden="true"></i>En construcción</span>' in crudo,
            "index: Academia declara su estado en construcción")
    revisar("0.4.0 «Obsidiana»" in crudo and "0.5 «Ámbar»" in crudo and "en desarrollo" in crudo,
            "index: estado real de DatherX OS (0.4.0 publicada, 0.5 en desarrollo)")
    revisar("Capítulo I" in crudo and "jugable" in crudo, "index: MONARCA Capítulo I jugable")
    revisar("GPL-3.0" in crudo, "index: licencia GPL-3.0 visible")
    revisar("Sin anuncios" in crudo and "Sin telemetría" in crudo, "index: principios visibles")

    # Identidad institucional, dimensiones y filosofía
    revisar("productos" not in crudo.lower(), "index: no llama «productos» a los proyectos")
    for dimension in ("Dimensión tecnológica", "Dimensión de conocimiento", "Dimensión artística"):
        revisar(dimension in crudo, f"index: dimensión visible ({dimension})")
    revisar("Tecnología libre, conocimiento abierto y creación artística" in crudo,
            "index: hero integra tecnología, conocimiento y arte")
    revisar("Tecnología para construir." in crudo and "Conocimiento para comprender." in crudo
            and "Arte para trascender." in crudo, "index: lema institucional principal")
    revisar("Tecnología para construir · Conocimiento para comprender · Arte para trascender" in crudo,
            "index: línea breve de dimensiones en el hero")
    revisar("Un ecosistema." in crudo and "Una filosofía." in crudo and "Infinitas formas de crear." in crudo,
            "index: mensaje complementario")
    revisar("02 — Filosofía" in crudo and ">Filosofía</a>" in crudo,
            "index: sección y navegación Filosofía")
    revisar("03 — Novedades" in crudo and ">Novedades</a>" in crudo,
            "index: sección y navegación Novedades")
    revisar("04 — Código y transparencia" in crudo,
            "index: sección Código renumerada como 04")
    novedades = re.findall(r'<li class="novedad".*?</li>', crudo, re.S)
    revisar(len(novedades) == 7, f"index: siete novedades fechadas ({len(novedades)})")
    fechas_novedades = re.findall(r'<time class="novedad-fecha" datetime="(\d{4}-\d{2}-\d{2})">', crudo)
    revisar(fechas_novedades == ["2026-12-23", "2026-12-23", "2026-12-22", "2026-12-20", "2026-12-20", "2026-12-17", "2026-12-16"],
            f"index: fechas de Novedades verificables ({fechas_novedades})")
    proyectos_novedades = re.findall(r'<p class="novedad-proyecto">(.*?)</p>', crudo)
    revisar(proyectos_novedades == ["DatherX Academia", "DatherX Academia", "DatherX OS", "Portal DatherX", "MONARCA", "DatherX Academia", "DatherX OS"],
            f"index: Novedades cubre los proyectos ({proyectos_novedades})")
    revisar(all(m in novedades[0] for m in ("Historia", "Filosofía", "Arquitectura", "Economía"))
            and "Visión" in novedades[0] and "en construcción" in novedades[0],
            "index: novedad de las cuatro materias y el retiro de Visión, con estado en construcción")
    revisar("Piloto de Informática" in novedades[1] and "CS2023" in novedades[1]
            and "en construcción" in novedades[1],
            "index: novedad de Academia con publicación y estado en construcción")
    revisar("0.5 «Ámbar» arranca sobre Linux From Scratch" in novedades[2]
            and "BIOS y UEFI" in novedades[2] and "en desarrollo" in novedades[2],
            "index: novedad de OS 0.5 con estado real y sin declararla publicada")
    principios = re.findall(r'<li class="principio".*?<h3>(.*?)</h3>', crudo, re.S)
    nombres_principios = ["Libertad", "Privacidad", "Autonomía", "Excelencia", "Conocimiento", "Creatividad", "Honestidad"]
    revisar(principios == nombres_principios,
            f"index: siete principios completos ({len(principios)}: {', '.join(principios)})")
    revisar("recursos de terceros con sus licencias documentadas en cada proyecto" in crudo,
            "index: transparencia de licencias y recursos de terceros")
    revisar('aria-label="Proyectos y código"' in crudo and '<p class="pie-titulo">Proyectos</p>' in crudo,
            "index: pie nombrado como Proyectos")

    # Privacidad y ejecución
    prohibido = [
        "google-analytics", "googletagmanager", "gtag(", "plausible.io", "umami", "hotjar",
        "facebook.net", "clarity.ms", "document.cookie", "localStorage", "sessionStorage",
        "<form", "target=\"_blank\">", "eval(", "fetch(", "XMLHttpRequest",
    ]
    hallados = [p for p in prohibido if p.lower() in crudo.lower()]
    revisar(not hallados, "index: sin rastreadores, formularios, cookies ni peticiones" + (f" ({hallados})" if hallados else ""))

    scripts = re.findall(r"<script(?![^>]*type=\"application/ld\+json\")[^>]*>(.*?)</script>", crudo, re.S)
    revisar(len(scripts) == 2 and all(not s.strip() or "classList.add('js')" in s for s in scripts),
            "index: solo hay script mínimo de clase js + portal.js")
    revisar(re.search(r'<script src="js/portal\.js" defer></script>', crudo) is not None, "index: portal.js diferido y local")
    revisar("on" + "click=" not in crudo.lower() and re.search(r"\son[a-z]+\s*=\s*\"", crudo) is None,
            "index: sin manejadores inline on*=")


def verificar_404() -> None:
    ruta = RAIZ / "404.html"
    crudo, doc = leer_doc(ruta)
    revisar(re.search(r'<html lang="es-MX">', crudo) is not None, "404: lang=es-MX")
    revisar(meta(doc, "name", "robots") is not None and "noindex" in (meta(doc, "name", "robots") or ""),
            "404: meta robots noindex")
    h1 = doc.textos_por_tag.get("h1", [])
    revisar(h1 == ["Este horizonte no existe."], "404: h1 con mensaje claro y separación accesible")
    revisar(len(atributos(doc, "main")) == 1, "404: landmark main")
    ids = doc.ids
    revisar(len(ids) == len(set(ids)), "404: sin id duplicados")
    rotos = []
    anclas_index = []
    for attr, valor, tag in doc.refs:
        if valor.startswith("/"):
            if valor.startswith("/#"):
                anclas_index.append(valor[2:])
                continue
            if valor == "/":
                continue
            destino = RAIZ / valor.split("#", 1)[0].split("?", 1)[0].lstrip("/")
            if not destino.exists():
                rotos.append(valor)
        elif valor.startswith("#"):
            if valor[1:] not in ids:
                rotos.append(valor)
        elif valor.startswith("https://"):
            if not valor.startswith("https://github.com/datherx"):
                rotos.append(valor)
        elif valor.startswith(("http://", "mailto:", "tel:", "data:")):
            rotos.append(valor)
        else:
            destino = resolver_local(valor, ruta.parent)
            if destino is None or not destino.exists():
                rotos.append(valor)
    revisar(not rotos, "404: referencias locales válidas" + (f" (rotas: {rotos})" if rotos else ""))
    if anclas_index:
        _, doc_idx = leer_doc(RAIZ / "index.html")
        faltan = [a for a in anclas_index if a not in doc_idx.ids]
        revisar(not faltan, "404: anclas /#... existen en la portada" + (f" (faltan: {faltan})" if faltan else ""))
    revisar("Volver al inicio" in crudo and "Ver los proyectos" in crudo, "404: acciones de recuperación")
    revisar(not (RAIZ / "assets/favicon-32.png").exists() or '/assets/favicon-32.png' in crudo,
            "404: usa rutas absolutas para servirse en cualquier ruta")
    revisar("/css/portal.css?v=5" in crudo, "404: CSS versionado (?v=5)")
    revisar('>Filosofía</a>' in crudo, "404: navegación usa Filosofía")
    revisar('/#novedades' in crudo and '>Novedades</a>' in crudo, "404: navegación incluye Novedades")


def verificar_css() -> None:
    ruta = RAIZ / "css/portal.css"
    crudo = ruta.read_text(encoding="utf-8")
    sin_comentarios = re.sub(r"/\*.*?\*/", "", crudo, flags=re.S)
    revisar(sin_comentarios.count("{") == sin_comentarios.count("}") and sin_comentarios.count("{") > 40,
            f"css: llaves balanceadas ({sin_comentarios.count('{')} bloques)")
    for token in ("--onix: #0B0B0C;", "--oro: #C9A227;", "--hueso: #F2F0EB;", "--fuente-titulo:",
                  "--fuente-texto:", "prefers-reduced-motion: reduce", ":focus-visible"):
        revisar(token in crudo, f"css: contiene {token}")
    revisar("@font-face" in crudo and crudo.count("@font-face") == 6, "css: seis caras locales Space Grotesk/Inter")
    revisar("@import" not in crudo, "css: sin @import")
    revisar("http://" not in crudo and "https://" not in crudo, "css: sin recursos externos")
    urls = re.findall(r"url\(([^)]+)\)", sin_comentarios)
    faltan = []
    for u in urls:
        valor = u.strip().strip("\"'")
        if valor.startswith("data:"):
            continue
        destino = (ruta.parent / valor.split("#", 1)[0]).resolve()
        if not destino.exists():
            faltan.append(valor)
    revisar(not faltan and len(urls) == 6, f"css: las {len(urls)} fuentes referenciadas existen" + (f" (faltan: {faltan})" if faltan else ""))
    revisar(".saltar:focus" in crudo and "transform: none" in crudo, "css: enlace de salto visible al enfocar")
    revisar("@media (max-width: 760px)" in crudo and "@media (max-width: 520px)" in crudo, "css: puntos de corte móviles")
    revisar(".pie-nav a" in crudo and "min-height: 44px" in crudo, "css: áreas táctiles de 44 px en pie")
    for token in (".menu-boton {", ".menu-boton[aria-expanded=\"true\"]", ".navegacion.abierta", ".navegacion-github",
                  ".filosofia-lema", ".filosofia-eco", ".hero-dimensiones", ".novedades {", ".novedad-fecha",
                  ".sobrelinea::after"):
        revisar(token in crudo, f"css: contiene {token}")


def verificar_js() -> None:
    ruta = RAIZ / "js/portal.js"
    crudo = ruta.read_text(encoding="utf-8")
    revisar("use strict" in crudo, "js: modo estricto")
    revisar("http://" not in crudo and "https://" not in crudo, "js: sin URLs externas")
    for prohibido in ("fetch(", "XMLHttpRequest", "WebSocket", "sendBeacon", "localStorage",
                      "sessionStorage", "document.cookie", "eval(", "new Function", "innerHTML"):
        revisar(prohibido not in crudo, f"js: sin {prohibido}")
    revisar("prefers-reduced-motion: reduce" in crudo and "alCambiarMovimiento" in crudo,
            "js: respeta prefers-reduced-motion (inicial y en vivo)")
    revisar("requestAnimationFrame" in crudo and "cancelAnimationFrame" in crudo,
            "js: animación con requestAnimationFrame y cancelación")
    revisar("IntersectionObserver" in crudo, "js: revelado y pausa con IntersectionObserver")
    revisar("visibilitychange" in crudo, "js: pausa al ocultar la pestaña")
    revisar("aria-current" in crudo, "js: navegación activa con aria-current")
    for token in ("menu-boton", "menu-movil", "aria-expanded", "Escape", "pointerdown", "establecerMenu"):
        revisar(token in crudo, f"js: menú móvil con {token}")
    revisar("querySelectorAll('.navegacion a[href^=\"#\"]')" in crudo,
            "js: enlaces de sección separados del enlace externo del menú")
    revisar(re.search(r"Math\.min\(window\.devicePixelRatio \|\| 1, 2\)", crudo) is not None,
            "js: canvas adaptado a DPR")
    node = shutil.which("node")
    if node:
        res = subprocess.run([node, "--check", str(ruta)], capture_output=True, text=True)
        revisar(res.returncode == 0, "js: node --check sin errores" + (f" ({res.stderr.strip()})" if res.returncode else ""))
    else:
        print("nota  js: node no disponible; se omite node --check")


def verificar_sitio() -> None:
    robots = (RAIZ / "robots.txt").read_text(encoding="utf-8")
    revisar("Allow: /" in robots and "Sitemap: https://datherx.github.io/sitemap.xml" in robots,
            "robots.txt: permite indexar y declara sitemap")

    try:
        arbol = ET.parse(RAIZ / "sitemap.xml").getroot()
        ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
        locs = [e.text for e in arbol.findall(f"{ns}url/{ns}loc")]
        revisar(arbol.tag == f"{ns}urlset" and locs == ["https://datherx.github.io/"],
                f"sitemap.xml: {len(locs)} URL (https://datherx.github.io/)")
    except Exception as exc:
        fallo(f"sitemap.xml inválido ({exc})")

    revisar((RAIZ / ".nojekyll").exists(), ".nojekyll presente")
    readme = (RAIZ / "README.md").read_text(encoding="utf-8")
    revisar("datherx.github.io" in readme and "GPL-3.0" in readme and "OFL" in readme, "README: URLs, licencia y fuentes")
    revisar("datherx/datherx" in readme and "datherx/monarca" in readme, "README: enlaces a los repositorios")


def main() -> int:
    print("== Verificación estática del portal DatherX ==\n")
    verificar_archivos()
    verificar_png()
    verificar_svg_fuentes()
    verificar_index()
    verificar_404()
    verificar_css()
    verificar_js()
    verificar_sitio()
    print()
    if FALLOS:
        print(f"{OK} comprobaciones OK, {len(FALLOS)} FALLO(S):")
        for f in FALLOS:
            print(f"  - {f}")
        return 1
    print(f"{OK} comprobaciones OK, 0 fallos.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
