"""Vila dos Canais AO VIVO: servidor local (127.0.0.1:8766 ou porta configurada).

Recursos:
- SSE (/api/stream) + snapshot JSON (/api/estado) atualizados em thread daemon a cada 2 s
- Modo demonstração via --demo ou ?demo=1
- Streaming com HTTP Range (/api/midia/<token>) restrito à allowlist do vila_estado
- Leitura segura de roteiro/ficha/boletins/log (/api/texto/<token>)
- Ações interativas (/api/aprovar, /api/ajuste, /api/recado, /api/novo-video, /api/retomar, /api/portoes)
"""
import json
import mimetypes
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

AQUI = Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

import config_vila as cv
import vila_estado as ve
import vila_ordens as vo

UI_ARQ = AQUI / "vila_ui.html"
ESTEIRA_PY = AQUI / "esteira.py"
SPRITES_DIR = cv.SPRITES_DIR
ICONS_DIR = cv.ICONS_DIR
CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
MAX_POST_BYTES = 32768
MODO_DEMO = False

_CACHE_LOCK = threading.Lock()
_CACHE_ESTADO = None
_CACHE_JSON = b"{}"
_CACHE_HASH = ""
_CACHE_SEQ = 0
_COND = threading.Condition(_CACHE_LOCK)


def _atualizar_cache(incluir_sys: bool = False):
    global _CACHE_ESTADO, _CACHE_JSON, _CACHE_HASH, _CACHE_SEQ
    est = ve.demo_estado() if MODO_DEMO else ve.coletar(incluir_sistema_sync=incluir_sys)
    raw = json.dumps(est, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    with _CACHE_LOCK:
        mudou = (est["hash_estado"] != _CACHE_HASH) or (_CACHE_ESTADO is None)
        _CACHE_ESTADO = est
        _CACHE_JSON = raw
        _CACHE_HASH = est["hash_estado"]
        if mudou:
            _CACHE_SEQ += 1
            _COND.notify_all()
    return est


def _loop_coletor():
    ultimo_sys = 0.0
    while True:
        try:
            agora = time.time()
            incluir_sys = (agora - ultimo_sys) >= 8.0
            if incluir_sys:
                ultimo_sys = agora
            _atualizar_cache(incluir_sys=incluir_sys)
        except Exception:
            pass
        time.sleep(2.0)


def _obter_estado_cache():
    with _CACHE_LOCK:
        if _CACHE_ESTADO is not None:
            return _CACHE_ESTADO, _CACHE_JSON, _CACHE_HASH, _CACHE_SEQ
    _atualizar_cache(incluir_sys=True)
    with _CACHE_LOCK:
        return _CACHE_ESTADO, _CACHE_JSON, _CACHE_HASH, _CACHE_SEQ


def _validar_key_video(key: str) -> bool:
    if not key or not re.match(r"^[a-zA-Z0-9._-]{2,120}$", key):
        return False
    return (cv.VIDEOS_DIR / f"{key}.json").exists()


_ICONES_FIXOS = {
    "/apple-touch-icon.png": ("apple-touch-icon.png", "image/png"),
    "/apple-touch-icon-precomposed.png": ("apple-touch-icon.png", "image/png"),
    "/apple-touch-icon-180x180.png": ("apple-touch-icon.png", "image/png"),
    "/apple-touch-icon-180x180-precomposed.png": ("apple-touch-icon.png", "image/png"),
    "/favicon.ico": ("favicon.ico", "image/x-icon"),
    "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json; charset=utf-8"),
    "/manifest.json": ("manifest.webmanifest", "application/manifest+json; charset=utf-8"),
}
_ICONE_MIME = {
    "png": "image/png",
    "ico": "image/x-icon",
    "svg": "image/svg+xml",
    "webmanifest": "application/manifest+json; charset=utf-8",
}


def _resolver_icone(rota: str):
    if rota in _ICONES_FIXOS:
        arq, mime = _ICONES_FIXOS[rota]
        return ICONS_DIR / arq, mime
    if rota.startswith("/icons/"):
        nome = urllib.parse.unquote(rota[len("/icons/") :])
        m = re.match(r"^[A-Za-z0-9_.-]+\.(png|ico|svg|webmanifest)$", nome)
        if not m:
            return None, None
        return ICONS_DIR / nome, _ICONE_MIME[m.group(1)]
    return None, None


class VilaHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _enviar_bytes(self, dados: bytes, tipo: str, code: int = 200, extra_headers=None):
        self.send_response(code)
        self.send_header("Content-Type", tipo)
        tem_cache = bool(extra_headers and any(k.lower() == "cache-control" for k in extra_headers))
        if not tem_cache:
            self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(dados)))
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(dados)

    def _enviar_json(self, obj: dict, code: int = 200):
        b = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self._enviar_bytes(b, "application/json; charset=utf-8", code=code)

    def _ler_json_post(self):
        try:
            cl = int(self.headers.get("Content-Length", "0"))
        except Exception:
            return None, "Content-Length inválido"
        if cl <= 0 or cl > MAX_POST_BYTES:
            return None, "corpo vazio ou maior que 32 KB"
        raw = self.rfile.read(cl)
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception:
            return None, "JSON inválido"
        if not isinstance(data, dict):
            return None, "esperado objeto JSON"
        return data, None

    def _servir_arquivo_range(self, path: Path, head_only: bool = False):
        sz = path.stat().st_size
        mime, _ = mimetypes.guess_type(str(path))
        if not mime:
            ext = path.suffix.lower()
            mime = {
                ".mp4": "video/mp4", ".mp3": "audio/mpeg", ".wav": "audio/wav",
                ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
                ".webp": "image/webp",
            }.get(ext, "application/octet-stream")
        rng = self.headers.get("Range")
        start, end = 0, sz - 1
        code = 200
        headers = {"Accept-Ranges": "bytes", "Cache-Control": "no-store"}
        if rng and sz > 0:
            m = re.match(r"bytes=(\d*)-(\d*)", rng.strip())
            if m:
                s_str, e_str = m.groups()
                if s_str:
                    start = int(s_str)
                    end = int(e_str) if e_str else sz - 1
                elif e_str:
                    suf = int(e_str)
                    start = max(0, sz - suf)
                    end = sz - 1
                if start >= sz or start > end:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{sz}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                end = min(end, sz - 1)
                code = 206
                headers["Content-Range"] = f"bytes {start}-{end}/{sz}"
        comp = max(0, end - start + 1)
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(comp))
        for k, v in headers.items():
            self.send_header(k, v)
        self.end_headers()
        if head_only:
            return
        try:
            with path.open("rb") as f:
                f.seek(start)
                rest = comp
                while rest > 0:
                    chunk = f.read(min(65536, rest))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    rest -= len(chunk)
        except (BrokenPipeError, ConnectionResetError, OSError):
            return

    def _servir_sse(self):
        self.close_connection = True
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()

        _, raw, _, seq = _obter_estado_cache()
        self.wfile.write(b"data: " + raw + b"\n\n")
        self.wfile.flush()
        ultimo_ping = time.time()

        while True:
            with _COND:
                _COND.wait(timeout=10.0)
                novo_seq = _CACHE_SEQ
                nova_raw = _CACHE_JSON
            agora = time.time()
            try:
                if novo_seq != seq:
                    seq = novo_seq
                    self.wfile.write(b"data: " + nova_raw + b"\n\n")
                    self.wfile.flush()
                    ultimo_ping = agora
                elif agora - ultimo_ping >= 15.0:
                    self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
                    ultimo_ping = agora
            except (BrokenPipeError, ConnectionResetError, OSError):
                break

    def do_HEAD(self):
        try:
            u = urllib.parse.urlparse(self.path)
            rota = u.path
            if rota.startswith("/api/midia/"):
                tok = rota[len("/api/midia/") :].strip("/")
                _obter_estado_cache()
                p = ve.resolver_midia(tok)
                if not p:
                    self.send_response(404)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                return self._servir_arquivo_range(p, head_only=True)
            ico, mime = _resolver_icone(rota)
            if ico is not None or rota.startswith("/icons/"):
                if not ico or not ico.exists():
                    self.send_response(404)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", mime)
                self.send_header("Cache-Control", "public, max-age=3600")
                self.send_header("Content-Length", str(ico.stat().st_size))
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()
        except Exception:
            pass

    def do_GET(self):
        try:
            u = urllib.parse.urlparse(self.path)
            rota = u.path
            qs = urllib.parse.parse_qs(u.query)

            if rota in ("/", "/index.html"):
                html_bytes = UI_ARQ.read_bytes()
                return self._enviar_bytes(html_bytes, "text/html; charset=utf-8")

            if rota == "/api/estado":
                if "demo" in qs or MODO_DEMO:
                    b = json.dumps(ve.demo_estado(), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
                    return self._enviar_bytes(b, "application/json; charset=utf-8")
                _, raw, _, _ = _obter_estado_cache()
                return self._enviar_bytes(raw, "application/json; charset=utf-8")

            if rota == "/api/stream":
                return self._servir_sse()

            if rota == "/versao":
                _, _, h, _ = _obter_estado_cache()
                return self._enviar_bytes(h.encode("utf-8"), "text/plain; charset=utf-8")

            if rota.startswith("/sprites/"):
                nome = urllib.parse.unquote(rota[len("/sprites/") :])
                if not re.match(r"^[A-Za-z0-9_.-]+\.png$", nome):
                    return self._enviar_json({"ok": False, "erro": "sprite inválido"}, 404)
                p = SPRITES_DIR / nome
                if not p.exists():
                    return self._enviar_json({"ok": False, "erro": "sprite não encontrado"}, 404)
                return self._enviar_bytes(p.read_bytes(), "image/png", extra_headers={"Cache-Control": "public, max-age=3600"})

            if rota.startswith("/api/midia/"):
                tok = rota[len("/api/midia/") :].strip("/")
                _obter_estado_cache()
                p = ve.resolver_midia(tok)
                if not p:
                    return self._enviar_json({"ok": False, "erro": "mídia não autorizada"}, 404)
                return self._servir_arquivo_range(p)

            if rota.startswith("/api/texto/"):
                tok = rota[len("/api/texto/") :].strip("/")
                _obter_estado_cache()
                p = ve.resolver_midia(tok)
                if not p:
                    return self._enviar_json({"ok": False, "erro": "arquivo não autorizado"}, 404)
                raw = p.read_bytes()[:250000]
                try:
                    txt = raw.decode("utf-8")
                except UnicodeDecodeError:
                    txt = raw.decode("latin-1", errors="replace")
                return self._enviar_json({"ok": True, "nome": p.name, "tamanho": p.stat().st_size, "texto": txt})

            ico, mime = _resolver_icone(rota)
            if ico is not None or rota.startswith("/icons/"):
                if not ico or not ico.exists():
                    return self._enviar_json({"ok": False, "erro": "ícone não encontrado"}, 404)
                return self._enviar_bytes(ico.read_bytes(), mime, extra_headers={"Cache-Control": "public, max-age=3600"})

            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
        except Exception as ex:
            try:
                self._enviar_json({"ok": False, "erro": str(ex)}, 500)
            except Exception:
                pass

    def do_POST(self):
        try:
            u = urllib.parse.urlparse(self.path)
            rota = u.path
            data, err = self._ler_json_post()
            if err:
                return self._enviar_json({"ok": False, "erro": err}, 400)

            if rota == "/api/aprovar":
                key = str(data.get("key") or "").strip()
                etapa = str(data.get("etapa") or "").strip()
                if not _validar_key_video(key):
                    return self._enviar_json({"ok": False, "erro": "vídeo inválido"}, 400)
                if etapa not in ("aprovacao_roteiro", "aprovacao_voz", "aprovacao_final", "pauta"):
                    return self._enviar_json({"ok": False, "erro": "etapa não aprovável por aqui"}, 400)

                tit = str(data.get("titulo") or "").strip()
                th = str(data.get("thumb") or "").strip()
                obs = str(data.get("obs") or "").strip()
                partes = []
                if etapa == "aprovacao_final":
                    if tit:
                        partes.append(f"título {tit}")
                    if th:
                        partes.append(f"thumb {th}")
                if obs:
                    partes.append(obs)
                detalhe = "aprovado pela Vila" + (" — " + ", ".join(partes) if partes else "")

                kw = {"creationflags": CREATE_NO_WINDOW} if os.name == "nt" else {}
                r = subprocess.run(
                    [sys.executable, "-I", "-X", "utf8", str(ESTEIRA_PY), "marcar", key, etapa, "ok", detalhe],
                    capture_output=True, text=True, timeout=30, encoding="utf-8", errors="ignore", env=os.environ.copy(), **kw
                )
                if r.returncode != 0 or "RESULTADO ok" not in (r.stdout or ""):
                    msg_err = (r.stdout or r.stderr or "falha no esteira.py").strip().splitlines()[-1]
                    return self._enviar_json({"ok": False, "erro": msg_err}, 400)

                texto_ordem = f"Criador aprovou {etapa} de {key}: {detalhe}. Rode E sync, E checar {key} e siga."
                ordem = vo.adicionar_ordem("aprovacao", texto_ordem, agente="Diretor", key=key, etapa=etapa, ja_marcado=True)
                _atualizar_cache(incluir_sys=False)
                return self._enviar_json({"ok": True, "resultado_esteira": r.stdout.strip(), "ordem": ordem, "texto_copiar": texto_ordem})

            if rota == "/api/ajuste":
                key = str(data.get("key") or "").strip()
                etapa = str(data.get("etapa") or "").strip()
                txt = str(data.get("texto") or "").strip()
                if not _validar_key_video(key) or not txt:
                    return self._enviar_json({"ok": False, "erro": "vídeo e descrição do ajuste são obrigatórios"}, 400)
                texto_ordem = f"Pedido de ajuste em {key} ({etapa or 'etapa atual'}): {txt}"
                ordem = vo.adicionar_ordem("ajuste", texto_ordem, agente="Diretor", key=key, etapa=etapa, ja_marcado=False)
                _atualizar_cache(incluir_sys=False)
                return self._enviar_json({"ok": True, "ordem": ordem, "texto_copiar": texto_ordem})

            if rota == "/api/recado":
                txt = str(data.get("texto") or "").strip()
                agente = str(data.get("agente") or "").strip()
                key = str(data.get("key") or "").strip()
                if key and not _validar_key_video(key):
                    return self._enviar_json({"ok": False, "erro": "vídeo inválido"}, 400)
                if not txt:
                    return self._enviar_json({"ok": False, "erro": "escreva um recado"}, 400)
                prefixo = f"Recado para {agente}" if agente else "Recado"
                if key:
                    prefixo += f" sobre {key}"
                texto_ordem = f"{prefixo}: {txt}"
                ordem = vo.adicionar_ordem("recado", texto_ordem, agente=agente or "Diretor", key=key)
                _atualizar_cache(incluir_sys=False)
                return self._enviar_json({"ok": True, "ordem": ordem, "texto_copiar": texto_ordem})

            if rota == "/api/retomar":
                key = str(data.get("key") or "").strip()
                if not _validar_key_video(key):
                    return self._enviar_json({"ok": False, "erro": "vídeo inválido"}, 400)
                texto_ordem = f"Pedido para retomar o vídeo {key}: rode E checar {key} e faça o PROXIMO."
                ordem = vo.adicionar_ordem("retomar", texto_ordem, agente="Diretor", key=key)
                _atualizar_cache(incluir_sys=False)
                return self._enviar_json({"ok": True, "ordem": ordem, "texto_copiar": texto_ordem})

            if rota == "/api/novo-video":
                canal = str(data.get("canal") or "").strip()
                formato = str(data.get("formato") or "longo").strip()
                tema = str(data.get("tema") or "").strip()
                ref = str(data.get("ref") or "").strip()
                if canal not in ve.CANAIS_DIRS:
                    return self._enviar_json({"ok": False, "erro": "canal inválido"}, 400)
                if formato not in ("longo", "short"):
                    return self._enviar_json({"ok": False, "erro": "formato inválido"}, 400)
                if not tema:
                    return self._enviar_json({"ok": False, "erro": "informe o tema do vídeo"}, 400)
                texto_ordem = f"Novo vídeo na fila ({canal}, {formato}): {tema}" + (f" | Ref: {ref}" if ref else "")
                ordem = vo.adicionar_ordem("novo_video", texto_ordem, agente="Diretor", canal=canal)
                _atualizar_cache(incluir_sys=False)
                return self._enviar_json({"ok": True, "ordem": ordem, "texto_copiar": texto_ordem})

            if rota == "/api/portoes":
                if not isinstance(data.get("aprovacao_roteiro"), bool) or not isinstance(data.get("aprovacao_voz"), bool):
                    return self._enviar_json({"ok": False, "erro": "valores booleanos obrigatórios"}, 400)
                novo = {
                    "aprovacao_roteiro": data["aprovacao_roteiro"],
                    "aprovacao_voz": data["aprovacao_voz"],
                    "_leia": "Portões humanos: quando true, roteiro e voz passam por aprovação manual. Ponha false quando quiser automatizar direto pelo Fiscal.",
                }
                vo._escrever_atomico(ve.PORTOES_ARQ, json.dumps(novo, ensure_ascii=False, indent=2) + "\n")
                _atualizar_cache(incluir_sys=False)
                return self._enviar_json({"ok": True, "portoes": {"aprovacao_roteiro": novo["aprovacao_roteiro"], "aprovacao_voz": novo["aprovacao_voz"]}})

            return self._enviar_json({"ok": False, "erro": "rota desconhecida"}, 404)
        except Exception as ex:
            return self._enviar_json({"ok": False, "erro": str(ex)}, 500)


def no_ar(porta: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", porta), timeout=1):
            return True
    except OSError:
        return False


def ip_local() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "?"


if __name__ == "__main__":
    porta = int(sys.argv[sys.argv.index("--porta") + 1]) if "--porta" in sys.argv else cv.PORTA_PADRAO
    rede = "--rede" in sys.argv or cv.ACESSO_REDE_LOCAL
    MODO_DEMO = "--demo" in sys.argv
    if "--garantir" in sys.argv:
        if not no_ar(porta):
            if os.name == "nt":
                flags_base = 0x00000008 | 0x00000200 | CREATE_NO_WINDOW
                for flags in (flags_base | 0x01000000, flags_base):
                    try:
                        subprocess.Popen(
                            [sys.executable, "-I", "-X", "utf8", os.path.abspath(__file__), "--porta", str(porta)],
                            creationflags=flags, close_fds=True, cwd=str(AQUI), env=os.environ.copy(),
                        )
                        break
                    except OSError:
                        continue
            else:
                subprocess.Popen(
                    [sys.executable, "-X", "utf8", os.path.abspath(__file__), "--porta", str(porta)],
                    start_new_session=True, close_fds=True, cwd=str(AQUI), env=os.environ.copy(),
                )
        sys.exit(0)

    _atualizar_cache(incluir_sys=True)
    t = threading.Thread(target=_loop_coletor, daemon=True)
    t.start()
    host = "0.0.0.0" if rede else "127.0.0.1"
    srv = VilaHTTPServer((host, porta), H)
    print(
        f"Vila ao vivo: http://127.0.0.1:{porta}"
        + ("  [DEMO]" if MODO_DEMO else "")
        + (f"  |  Wi-Fi: http://{ip_local()}:{porta}" if rede else ""),
        flush=True,
    )
    srv.serve_forever()
