"""Cliente mínimo del protocolo Marionette de Firefox (sin geckodriver).

Solo usa la biblioteca estándar. Lanza un Firefox propio con un perfil
temporal, se conecta por TCP al puerto Marionette indicado en el perfil y
expone los comandos WebDriver que necesita la suite de navegador del portal.
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path


class ErrorMarioneta(RuntimeError):
    pass


class Cliente:
    def __init__(self, tiempo_espera: float = 30.0, prefs: dict | None = None):
        self.firefox = shutil.which("firefox")
        if not self.firefox:
            raise ErrorMarioneta("No se encontró `firefox` en PATH.")
        self.tmp = Path(tempfile.mkdtemp(prefix="portal-marioneta-"))
        self.prefs_extra = dict(prefs or {})
        self.perfil = self.tmp / "perfil"
        self.descargas = self.tmp / "descargas"
        self.perfil.mkdir(parents=True, exist_ok=True)
        self.descargas.mkdir(parents=True, exist_ok=True)
        self.puerto = self._puerto_libre()
        self._escribir_perfil()
        entorno = dict(os.environ)
        entorno["MOZ_HEADLESS"] = "1"
        # El navegador no debe abrir ventanas ni pedir foco.
        entorno.setdefault("MOZ_CRASHREPORTER_DISABLE", "1")
        self.proc = subprocess.Popen(
            [
                self.firefox, "--headless", "--marionette", "--no-remote",
                "--profile", str(self.perfil), "about:blank",
            ],
            env=entorno,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.sock = None
        self.buf = b""
        self.id = 0
        self.session = None
        limite = time.monotonic() + tiempo_espera
        ultimo_error = None
        while time.monotonic() < limite:
            if self.proc.poll() is not None:
                raise ErrorMarioneta(f"Firefox terminó antes de tiempo (rc={self.proc.returncode}).")
            try:
                self.sock = socket.create_connection(("127.0.0.1", self.puerto), timeout=0.5)
                ultimo_error = None
                break
            except OSError as exc:
                ultimo_error = exc
                time.sleep(0.15)
        if self.sock is None:
            self.cerrar()
            raise ErrorMarioneta(f"No se pudo conectar a Marionette en {self.puerto}: {ultimo_error}")
        self.sock.settimeout(10)
        try:
            # Saludo del servidor Marionette (objeto JSON con applicationType).
            self._recv_msg()
        except (socket.timeout, TimeoutError, ErrorMarioneta, ValueError):
            pass
        self.sock.settimeout(30)
        r = self.cmd("WebDriver:NewSession", {
            "capabilities": {"alwaysMatch": {"browserName": "firefox"}},
        })
        self.session = r.get("sessionId") if isinstance(r, dict) else None

    def _puerto_libre(self) -> int:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            return s.getsockname()[1]

    def _escribir_perfil(self) -> None:
        prefs = {
            "marionette.port": self.puerto,
            "security.fileuri.strict_origin_policy": False,
            "browser.shell.checkDefaultBrowser": False,
            "browser.startup.homepage_override.mstone": "ignore",
            "app.update.auto": False,
            "datareporting.policy.dataSubmissionEnabled": False,
            "datareporting.healthreport.uploadEnabled": False,
            "toolkit.telemetry.enabled": False,
            "toolkit.telemetry.unified": False,
            "toolkit.telemetry.reportingpolicy.firstRun": False,
            "app.shield.optoutstudies.enabled": False,
            "app.normandy.enabled": False,
            "browser.download.folderList": 2,
            "browser.download.dir": str(self.descargas),
            "browser.download.useDownloadDir": True,
            "browser.download.always_ask_before_handling_new_types": False,
            "browser.download.improvements_to_download_panel": False,
            "browser.download.manager.showWhenStarting": False,
            "browser.helperApps.neverAsk.saveToDisk": "application/json,text/plain",
            "media.autoplay.default": 0,
        }
        prefs.update(self.prefs_extra)
        lineas = []
        for clave, valor in prefs.items():
            if isinstance(valor, bool):
                v = "true" if valor else "false"
            elif isinstance(valor, (int, float)):
                v = str(valor)
            else:
                v = json.dumps(str(valor))
            lineas.append(f'user_pref({json.dumps(clave)}, {v});')
        (self.perfil / "user.js").write_text("\n".join(lineas) + "\n", encoding="utf-8")

    def _recv_msg(self):
        while b":" not in self.buf:
            d = self.sock.recv(65536)
            if not d:
                raise ErrorMarioneta("socket cerrado")
            self.buf += d
        idx = self.buf.index(b":")
        n = int(self.buf[:idx])
        while len(self.buf) < idx + 1 + n:
            d = self.sock.recv(65536)
            if not d:
                raise ErrorMarioneta("socket cerrado")
            self.buf += d
        payload = self.buf[idx + 1: idx + 1 + n]
        self.buf = self.buf[idx + 1 + n:]
        return json.loads(payload)

    def cmd(self, nombre: str, params: dict | None = None, timeout: float = 60):
        if self.sock is None:
            raise ErrorMarioneta("Marionette no está conectado.")
        self.id += 1
        mid = self.id
        data = json.dumps([0, mid, nombre, params or {}]).encode("utf-8")
        self.sock.sendall(str(len(data)).encode("ascii") + b":" + data)
        self.sock.settimeout(timeout)
        limite = time.monotonic() + timeout + 2
        while True:
            if time.monotonic() > limite:
                raise ErrorMarioneta(f"tiempo agotado esperando {nombre}")
            msg = self._recv_msg()
            # Los eventos (tipo 0/2) se ignoran; la respuesta es tipo 1.
            if len(msg) >= 2 and msg[0] == 1 and msg[1] == mid:
                if msg[2]:
                    raise ErrorMarioneta(f"{nombre}: {msg[2]}")
                return msg[3]

    def js(self, script: str, *args):
        r = self.cmd("WebDriver:ExecuteScript", {"script": script, "args": list(args)})
        return r.get("value") if isinstance(r, dict) else r

    def js_async(self, script: str, *args):
        r = self.cmd("WebDriver:ExecuteAsyncScript", {
            "script": script, "args": list(args), "scriptTimeout": 20000,
        })
        return r.get("value") if isinstance(r, dict) else r

    def navegar(self, url: str):
        return self.cmd("WebDriver:Navigate", {"url": url})

    def ventana(self, ancho: int, alto: int):
        return self.cmd("WebDriver:SetWindowRect", {"width": ancho, "height": alto})

    def captura(self, ruta: str | Path):
        r = self.cmd("WebDriver:TakeScreenshot", {"full": False})
        b64 = r.get("value") if isinstance(r, dict) else r
        Path(ruta).write_bytes(base64.b64decode(b64))
        return Path(ruta)

    def cerrar(self) -> None:
        try:
            if self.proc.poll() is None:
                self.cmd("Marionette:Quit", {"flags": ["eForceQuit"]}, timeout=5)
        except Exception:
            pass
        try:
            if self.sock:
                self.sock.close()
        except Exception:
            pass
        try:
            if self.proc.poll() is None:
                self.proc.wait(timeout=5)
        except Exception:
            try:
                self.proc.kill()
            except Exception:
                pass

    def limpiar(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)


def preparar_app(raiz: Path, destino: Path) -> str:
    """Crea una copia de trabajo con index.html instrumentado y devuelve su URL file://."""
    app = destino / "app"
    app.mkdir(parents=True, exist_ok=True)
    for nombre in ("js", "css", "assets"):
        origen = raiz / nombre
        if not (app / nombre).exists():
            os.symlink(origen, app / nombre)
    html = (raiz / "index.html").read_text(encoding="utf-8")
    inyectar = """<script>
window.__erroresPrueba = [];
window.addEventListener('error', function (e) {
  if (e && e.target && e.target !== window && (e.target.src || e.target.href)) {
    window.__erroresPrueba.push('recurso: ' + (e.target.src || e.target.href));
  } else {
    window.__erroresPrueba.push(String(e.message || e) + ' @' + (e.filename || '') + ':' + (e.lineno || 0));
  }
}, true);
window.addEventListener('unhandledrejection', function (e) {
  window.__erroresPrueba.push('rechazo: ' + String(e.reason));
});
(function () {
  var original = console.error;
  console.error = function () {
    try {
      window.__erroresPrueba.push('console.error: ' + Array.prototype.slice.call(arguments).join(' '));
    } catch (e) { /* sin acción */ }
    return original.apply(console, arguments);
  };
})();
</script>"""
    if "<head>" not in html:
        raise ErrorMarioneta("index.html no contiene <head>")
    html = html.replace("<head>", "<head>\n" + inyectar, 1)
    (app / "index.html").write_text(html, encoding="utf-8")
    return (app / "index.html").as_uri()
