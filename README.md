# Portal DatherX

Web principal de la organización: **https://datherx.github.io/**

Presenta y enlaza los tres proyectos independientes de DatherX:

| Proyecto | Web | Repositorio |
| --- | --- | --- |
| DatherX OS | <https://datherx.github.io/datherx/> | <https://github.com/datherx/datherx> |
| DatherX Academia | <https://datherx.github.io/datherx/academia/> | <https://github.com/datherx/datherx> |
| MONARCA | <https://datherx.github.io/monarca/> | <https://github.com/datherx/monarca> |

Este portal no reemplaza ni mueve las webs de los proyectos: cada una sigue
viviendo en su propia ruta y este repositorio solo ocupa la raíz de la
organización.

## Identidad y contenido

- DatherX se presenta como **ecosistema independiente** de tecnología,
  conocimiento y arte, hecho en México y en español de México.
- Tres proyectos y tres dimensiones: **DatherX OS** (tecnológica, 0.4.0
  «Obsidiana» publicada y 0.5 «Ámbar» en desarrollo sobre LFS), **DatherX
  Academia** (conocimiento; catálogo abierto de fichas por materias, en
  construcción) y **MONARCA** (artística; Capítulo I «El despertar» jugable).
- Lema institucional: «Tecnología para construir. Conocimiento para comprender.
  Arte para trascender.» La sección «Filosofía» (`#principios`) desarrolla el
  lema y siete principios: Libertad, Privacidad, Autonomía, Excelencia,
  Conocimiento, Creatividad y Honestidad.
- La sección «Novedades» (`#novedades`) reúne avances fechados y
  comprobables de los tres proyectos (portal, MONARCA, Academia y OS, incluida
  la publicación del piloto de Informática y su auditoría CS2023 el 23-12-2026,
  y el avance de la 0.5 «Ámbar» sobre LFS el 22-12-2026, sin darla por
  publicada).
- Las tarjetas de proyecto y el arte de Academia no llevan conteos de fichas ni
  de materias: el catálogo crece y la portada no debe quedar desactualizada.
- La sección «Código y transparencia» (`#codigo`) declara el código propio
  GPL-3.0-or-later, las tipografías SIL OFL 1.1 y los recursos de terceros con
  sus licencias documentadas en cada proyecto.

## Diseño

- Paleta ónix (`#0B0B0C`), oro (`#C9A227`) y hueso (`#F2F0EB`).
- Tipografías Space Grotesk e Inter, embebidas localmente bajo SIL OFL 1.1 y
  precargadas las dos variantes principales.
- Sin frameworks, sin dependencias externas y sin peticiones de terceros en
  tiempo de ejecución: todo el HTML, CSS, JavaScript, fuentes e imágenes se
  sirve desde este mismo origen.
- Horizonte animado en `<canvas>` con partículas, mariposa SVG, cinta de
  principios, revelado al hacer scroll y luz que sigue al puntero en las
  tarjetas. Respeta `prefers-reduced-motion` y pausa la animación cuando la
  pestaña o el hero salen de pantalla.
- HTML semántico, enlace para saltar al contenido, foco visible, áreas
  táctiles de al menos 44 px y contraste cuidado.
- Menú móvil accesible a partir de 760 px: botón de 44×44 px con
  `aria-expanded` y `aria-controls`, panel con Proyectos, Filosofía, Novedades,
  Código y GitHub, cierre con Escape (devolviendo el foco al botón), con clic
  fuera y al elegir una sección.
- Sin cookies, sin analítica, sin `localStorage` y sin anuncios.

## Estructura

```text
portal/
├── index.html              Portada
├── 404.html                Página de error (rutas absolutas desde la raíz)
├── css/portal.css          Estilos y media queries
├── js/portal.js            Cabecera, menú móvil, revelado, spotlight y canvas
├── assets/
│   ├── isotipo.svg / horizontal.svg
│   ├── favicon-32.png / isotipo-180.png
│   ├── og.svg / og.png     Imagen social 1200×630
│   └── fuentes/            Space Grotesk, Inter y licencias OFL
├── pruebas/
│   ├── verifica.py         Revisión estática sin dependencias
│   └── navegador/          Pruebas reales en Firefox headless (Marionette)
├── robots.txt
├── sitemap.xml
├── .nojekyll               Evita el procesamiento de Jekyll en GitHub Pages
├── LICENSE                 GPL-3.0-or-later
└── README.md
```

`404.html` usa rutas absolutas (`/css/`, `/assets/`, `/`) porque GitHub Pages
lo sirve para cualquier ruta inexistente; `index.html` usa rutas relativas para
poder abrirse también desde un servidor local o `file://`.

## Desarrollo local

No necesita compilación ni instalación:

```sh
cd ~/Proyectos/datherx/portal
python3 -m http.server 8080
# abrir http://127.0.0.1:8080/
```

Para regenerar la imagen social (requiere `rsvg-convert` de `librsvg` y las
fuentes Space Grotesk/Inter instaladas en el sistema):

```sh
rsvg-convert -w 1200 -h 630 assets/og.svg -o assets/og.png
```

## Verificación

```sh
python3 pruebas/verifica.py                 # revisión estática
node --check js/portal.js
tidy -qe index.html 404.html                # 0 errores (avisos de SVG/empty)
python3 pruebas/navegador/ejecutar.py       # Firefox headless real
python3 pruebas/navegador/ejecutar.py --capturas /tmp/opencode/portal-capturas
```

Las pruebas de navegador usan un cliente Marionette propio (solo biblioteca
estándar de Python + Firefox) y cubren carga, ausencia de errores de consola,
canvas con píxeles pintados, enlaces de los tres proyectos, revelado al
scroll, cabecera/progreso, navegación activa, foco, áreas táctiles, móvil,
menú móvil accesible (apertura, cierre con botón, Escape, clic fuera y al
elegir enlace, sin desbordes a 390 y 320 px) y `prefers-reduced-motion`.

## Estado de publicación

Segunda pasada publicada en `main` el 2026-12-22 (autorizada por el usuario):
sección «Novedades» fechada —con la entrada del avance de OS 0.5 «Ámbar» sobre
LFS del 22-12, aún en desarrollo—, acentos finos y `portal.css?v=5`. Pruebas
ejecutadas: `verifica.py` 159 OK / 0 fallos; navegador Firefox/Marionette 9/9;
`node --check` sin errores; `tidy -qe` 0 errores (solo avisos de SVG/empty);
contraste WCAG AA real con muestreo de píxeles de la página renderizada 0
fallos (mínimo 5.11:1, 1440 px y 500 px con menú abierto; estilos sin cambios
desde esa medición).

Actualización publicada en `main` el 2026-12-23: la tarjeta, el sello y los
chips de Academia dejan de mostrar conteos de fichas y materias (para no quedar
desactualizados cuando crece el catálogo); el sello pasa a «Aprender
investigando» y la tarjeta indica «En construcción». Se añade la novedad del
piloto de Informática y la auditoría CS2023 del 23-12. Pruebas: `verifica.py`
163 OK / 0 fallos; navegador Firefox/Marionette 9/9; `node --check` sin
errores; `tidy -qe` 0 errores. Contraste sin cambios de estilos de texto.

Segunda actualización del 2026-12-23: se añade la novedad de las cuatro
materias nuevas de Academia (Historia, Filosofía, Arquitectura y Economía),
79 fichas en 12 materias, y el retiro de la página Visión; la lista de
Novedades pasa a siete entradas. Pruebas: `verifica.py` 164 OK / 0 fallos;
navegador Firefox/Marionette 9/9; `node --check` sin errores; `tidy -qe` 0
errores. Sin cambios de estilos.

## Publicación

GitHub Pages sirve la rama `main` desde la raíz (`/`) del repositorio
`datherx/datherx.github.io`. El flujo es directo:

1. Editar los archivos.
2. Pasar `pruebas/verifica.py` y `pruebas/navegador/ejecutar.py`.
3. `git add`, `git commit` y `git push origin main`.
4. GitHub Pages reconstruye el sitio automáticamente; comprobar con
   `gh api repos/datherx/datherx.github.io/pages` y `curl -I https://datherx.github.io/`.

Las webs de los proyectos no se tocan desde aquí.

## Licencia

Código bajo **GPL-3.0-or-later** (`LICENSE`). Las fuentes Space Grotesk e Inter
están bajo **SIL Open Font License 1.1**; sus licencias están en
`assets/fuentes/OFL-SpaceGrotesk.txt` y `assets/fuentes/OFL-Inter.txt`.
