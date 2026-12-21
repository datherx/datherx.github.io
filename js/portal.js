/* DatherX — portal principal
   Interacciones sin dependencias: cabecera, revelado, foco y horizonte. */
(function () {
  'use strict';

  var reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
  var cabecera = document.getElementById('cabecera');
  var progreso = document.getElementById('progreso');
  var hero = document.getElementById('inicio');
  var menuBoton = document.getElementById('menu-boton');
  var menu = document.getElementById('menu-movil');
  var enlacesNav = Array.prototype.slice.call(document.querySelectorAll('.navegacion a[href^="#"]'));
  var secciones = enlacesNav.map(function (enlace) {
    return document.querySelector(enlace.getAttribute('href'));
  });
  var menuAbierto = false;
  var consultaMovil = window.matchMedia('(max-width: 760px)');

  function actualizarCabecera() {
    var desplazamiento = window.scrollY || window.pageYOffset || 0;
    var altoDocumento = document.documentElement.scrollHeight;
    var maximo = altoDocumento - window.innerHeight;

    if (cabecera) {
      cabecera.classList.toggle('compacta', desplazamiento > 24);
    }
    if (progreso) {
      var valor = maximo > 0 ? Math.min(1, Math.max(0, desplazamiento / maximo)) : 0;
      progreso.style.transform = 'scaleX(' + valor.toFixed(4) + ')';
    }

    var punto = window.innerHeight * 0.38;
    var activo = -1;
    for (var i = 0; i < secciones.length; i += 1) {
      var seccion = secciones[i];
      if (!seccion) continue;
      var caja = seccion.getBoundingClientRect();
      if (caja.top <= punto && caja.bottom > punto) {
        activo = i;
        break;
      }
    }
    for (var j = 0; j < enlacesNav.length; j += 1) {
      var esActivo = j === activo;
      enlacesNav[j].classList.toggle('activo', esActivo);
      if (esActivo) {
        enlacesNav[j].setAttribute('aria-current', 'location');
      } else {
        enlacesNav[j].removeAttribute('aria-current');
      }
    }
  }

  var cuadroPendiente = false;
  function alDesplazar() {
    if (cuadroPendiente) return;
    cuadroPendiente = true;
    window.requestAnimationFrame(function () {
      cuadroPendiente = false;
      actualizarCabecera();
    });
  }

  window.addEventListener('scroll', alDesplazar, { passive: true });
  window.addEventListener('resize', alDesplazar, { passive: true });
  actualizarCabecera();

  /* Menú móvil accesible: botón, panel, Escape, clic fuera y retorno de foco. */
  function establecerMenu(abierto, devolverFoco) {
    if (!menu || !menuBoton) return;
    menuAbierto = !!abierto;
    menu.classList.toggle('abierta', menuAbierto);
    menuBoton.setAttribute('aria-expanded', menuAbierto ? 'true' : 'false');
    menuBoton.setAttribute('aria-label', menuAbierto ? 'Cerrar menú' : 'Abrir menú');
    if (!menuAbierto && devolverFoco) menuBoton.focus();
  }

  if (menuBoton && menu) {
    menuBoton.addEventListener('click', function () {
      establecerMenu(!menuAbierto, false);
    });
    Array.prototype.forEach.call(menu.querySelectorAll('a'), function (enlace) {
      enlace.addEventListener('click', function () {
        if (menuAbierto) establecerMenu(false, false);
      });
    });
    document.addEventListener('keydown', function (evento) {
      if ((evento.key === 'Escape' || evento.key === 'Esc') && menuAbierto) {
        establecerMenu(false, true);
      }
    });
    document.addEventListener('pointerdown', function (evento) {
      if (!menuAbierto) return;
      var objetivo = evento.target;
      if (menu.contains(objetivo) || menuBoton.contains(objetivo)) return;
      establecerMenu(false, false);
    });
    window.addEventListener('resize', function () {
      if (menuAbierto && !consultaMovil.matches) establecerMenu(false, false);
    }, { passive: true });
  }

  /* Revelado suave al entrar en pantalla. */
  var revelables = Array.prototype.slice.call(document.querySelectorAll('[data-reveal]'));
  var observadorRevelado = null;

  function mostrarTodo() {
    revelables.forEach(function (elemento) {
      elemento.classList.add('visible');
    });
  }

  if (revelables.length) {
    if ('IntersectionObserver' in window && !reduceMotion.matches) {
      observadorRevelado = new IntersectionObserver(function (entradas) {
        entradas.forEach(function (entrada) {
          if (entrada.isIntersecting) {
            entrada.target.classList.add('visible');
            observadorRevelado.unobserve(entrada.target);
          }
        });
      }, { threshold: 0.12, rootMargin: '0px 0px -6% 0px' });
      revelables.forEach(function (elemento) {
        observadorRevelado.observe(elemento);
      });
    } else {
      mostrarTodo();
    }
  }

  /* Luz que sigue al puntero en las tarjetas de proyecto. */
  if (window.matchMedia('(hover: hover) and (pointer: fine)').matches) {
    Array.prototype.forEach.call(document.querySelectorAll('.proyecto'), function (proyecto) {
      proyecto.addEventListener('pointermove', function (evento) {
        var caja = proyecto.getBoundingClientRect();
        proyecto.style.setProperty('--mx', (evento.clientX - caja.left) + 'px');
        proyecto.style.setProperty('--my', (evento.clientY - caja.top) + 'px');
      }, { passive: true });
    });
  }

  /* Horizonte animado del hero. */
  function crearHorizonte() {
    var lienzo = document.getElementById('horizonte');
    if (!lienzo || !lienzo.getContext) return;

    var contexto = lienzo.getContext('2d');
    if (!contexto) return;

    var reducido = reduceMotion.matches;
    var ancho = 0;
    var alto = 0;
    var dpr = 1;
    var particulas = [];
    var tiempo = 0;
    var ultimo = 0;
    var cuadro = 0;
    var activo = false;
    var enPantalla = true;
    var punteroX = 0;
    var punteroY = 0;
    var punteroSuaveX = 0;
    var punteroSuaveY = 0;

    function azar(minimo, maximo) {
      return minimo + Math.random() * (maximo - minimo);
    }

    function crearParticulas(cantidad) {
      particulas = [];
      for (var i = 0; i < cantidad; i += 1) {
        var brillante = Math.random() < 0.12;
        particulas.push({
          x: Math.random(),
          y: Math.random(),
          r: brillante ? azar(2.2, 3.2) : azar(0.55, 1.9),
          vx: azar(-4, 5),
          vy: azar(-13, -3),
          alfa: brillante ? azar(0.35, 0.7) : azar(0.16, 0.62),
          fase: Math.random() * Math.PI * 2,
          titileo: azar(0.35, 1.35),
          profundidad: azar(0.25, 1),
          color: Math.random() < 0.3 ? '240, 213, 138' : '242, 240, 235'
        });
      }
    }

    function dibujar(t) {
      if (!ancho || !alto) return;
      contexto.clearRect(0, 0, ancho, alto);

      var centroX = ancho * 0.76 + punteroSuaveX * 18;
      var centroY = alto * 0.70 + punteroSuaveY * 10;
      var radio = Math.max(82, Math.min(ancho, alto) * 0.24);
      var pulso = 0.5 + 0.5 * Math.sin(t * 0.35);

      var halo = contexto.createRadialGradient(centroX, centroY, 0, centroX, centroY, radio * 2.1);
      halo.addColorStop(0, 'rgba(240, 213, 138, ' + (0.18 + pulso * 0.07).toFixed(3) + ')');
      halo.addColorStop(0.28, 'rgba(201, 162, 39, 0.11)');
      halo.addColorStop(0.62, 'rgba(201, 162, 39, 0.035)');
      halo.addColorStop(1, 'rgba(201, 162, 39, 0)');
      contexto.fillStyle = halo;
      contexto.fillRect(0, 0, ancho, alto);

      var orbe = contexto.createRadialGradient(centroX, centroY, 0, centroX, centroY, radio * 0.34);
      orbe.addColorStop(0, 'rgba(255, 240, 195, 0.9)');
      orbe.addColorStop(0.35, 'rgba(240, 213, 138, 0.68)');
      orbe.addColorStop(0.72, 'rgba(201, 162, 39, 0.18)');
      orbe.addColorStop(1, 'rgba(201, 162, 39, 0)');
      contexto.fillStyle = orbe;
      contexto.beginPath();
      contexto.arc(centroX, centroY, radio * 0.34, 0, Math.PI * 2);
      contexto.fill();

      contexto.lineWidth = 1;
      var anillos = [
        { radio: 0.62, alfa: 0.12 },
        { radio: 0.88, alfa: 0.075 },
        { radio: 1.18, alfa: 0.045 }
      ];
      for (var a = 0; a < anillos.length; a += 1) {
        contexto.beginPath();
        contexto.strokeStyle = 'rgba(240, 213, 138, ' + anillos[a].alfa + ')';
        contexto.arc(
          centroX,
          centroY,
          radio * anillos[a].radio + Math.sin(t * 0.2 + a) * 3,
          0,
          Math.PI * 2
        );
        contexto.stroke();
      }

      contexto.globalCompositeOperation = 'lighter';
      for (var i = 0; i < particulas.length; i += 1) {
        var p = particulas[i];
        var px = p.x * ancho - punteroSuaveX * 24 * p.profundidad;
        var py = p.y * alto - punteroSuaveY * 14 * p.profundidad;
        var alfa = p.alfa * (0.55 + 0.45 * Math.sin(t * p.titileo + p.fase));
        if (alfa <= 0) continue;

        contexto.fillStyle = 'rgba(' + p.color + ', ' + (alfa * 0.14).toFixed(3) + ')';
        contexto.beginPath();
        contexto.arc(px, py, p.r * 3.4, 0, Math.PI * 2);
        contexto.fill();

        contexto.fillStyle = 'rgba(' + p.color + ', ' + alfa.toFixed(3) + ')';
        contexto.beginPath();
        contexto.arc(px, py, p.r, 0, Math.PI * 2);
        contexto.fill();
      }
      contexto.globalCompositeOperation = 'source-over';
    }

    function actualizarParticulas(dt) {
      for (var i = 0; i < particulas.length; i += 1) {
        var p = particulas[i];
        p.x += (p.vx * dt) / ancho;
        p.y += (p.vy * dt) / alto;
        if (p.y < -0.05) {
          p.y = 1.05;
          p.x = Math.random();
        }
        if (p.x < -0.05) p.x = 1.05;
        if (p.x > 1.05) p.x = -0.05;
      }
    }

    function animar(ahora) {
      if (!activo) return;
      if (!ultimo) ultimo = ahora;
      var dt = Math.min(0.05, (ahora - ultimo) / 1000);
      ultimo = ahora;
      tiempo += dt;

      punteroSuaveX += (punteroX - punteroSuaveX) * 0.045;
      punteroSuaveY += (punteroY - punteroSuaveY) * 0.045;
      actualizarParticulas(dt);
      dibujar(tiempo);
      cuadro = window.requestAnimationFrame(animar);
    }

    function iniciar() {
      if (reducido) {
        dibujar(0);
        return;
      }
      if (activo) return;
      activo = true;
      ultimo = 0;
      cuadro = window.requestAnimationFrame(animar);
    }

    function detener() {
      activo = false;
      if (cuadro) {
        window.cancelAnimationFrame(cuadro);
        cuadro = 0;
      }
    }

    function redimensionar() {
      var caja = lienzo.getBoundingClientRect();
      var nuevoAncho = Math.max(1, Math.round(caja.width));
      var nuevoAlto = Math.max(1, Math.round(caja.height));
      if (nuevoAncho === ancho && nuevoAlto === alto && lienzo.width > 0) return;

      ancho = nuevoAncho;
      alto = nuevoAlto;
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      lienzo.width = Math.round(ancho * dpr);
      lienzo.height = Math.round(alto * dpr);
      contexto.setTransform(dpr, 0, 0, dpr, 0, 0);

      var cantidad = Math.max(40, Math.min(100, Math.round((ancho * alto) / 17000)));
      if (particulas.length !== cantidad) crearParticulas(cantidad);
      dibujar(reducido ? 0 : tiempo);
    }

    if (hero && window.matchMedia('(hover: hover) and (pointer: fine)').matches) {
      hero.addEventListener('pointermove', function (evento) {
        var caja = hero.getBoundingClientRect();
        punteroX = (evento.clientX - caja.left) / caja.width - 0.5;
        punteroY = (evento.clientY - caja.top) / caja.height - 0.5;
      }, { passive: true });
      hero.addEventListener('pointerleave', function () {
        punteroX = 0;
        punteroY = 0;
      }, { passive: true });
    }

    window.addEventListener('resize', function () {
      redimensionar();
      if (!reducido && enPantalla && !document.hidden) iniciar();
    }, { passive: true });

    if ('IntersectionObserver' in window && hero) {
      var observadorHero = new IntersectionObserver(function (entradas) {
        enPantalla = entradas[0].isIntersecting;
        if (enPantalla && !document.hidden) {
          iniciar();
        } else {
          detener();
        }
      }, { threshold: 0 });
      observadorHero.observe(hero);
    } else {
      iniciar();
    }

    document.addEventListener('visibilitychange', function () {
      if (document.hidden) {
        detener();
      } else if (enPantalla) {
        iniciar();
      }
    });

    function alCambiarMovimiento(evento) {
      reducido = evento.matches;
      if (reducido) {
        detener();
        dibujar(0);
      } else if (enPantalla && !document.hidden) {
        iniciar();
      }
    }
    if (typeof reduceMotion.addEventListener === 'function') {
      reduceMotion.addEventListener('change', alCambiarMovimiento);
    } else if (typeof reduceMotion.addListener === 'function') {
      reduceMotion.addListener(alCambiarMovimiento);
    }

    redimensionar();
    window.addEventListener('load', redimensionar);
    if (document.fonts && document.fonts.ready && typeof document.fonts.ready.then === 'function') {
      document.fonts.ready.then(redimensionar);
    }
  }

  crearHorizonte();

  if (typeof reduceMotion.addEventListener === 'function') {
    reduceMotion.addEventListener('change', function (evento) {
      if (evento.matches && observadorRevelado) {
        mostrarTodo();
      }
    });
  }
}());
