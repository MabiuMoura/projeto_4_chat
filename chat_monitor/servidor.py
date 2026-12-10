"""Servidor de sala compartilhada. Cada sessão tem leitura e saída independentes."""
from datetime import datetime, timezone
from queue import Full, Queue
import socket
from socketserver import BaseRequestHandler, ThreadingTCPServer
from threading import Lock, Thread
from uuid import uuid4

from .deteccao import count_keywords, normalize_keywords
from .protocolo import MAX_NAME, MAX_TEXT, read_frames, send_frame, text_field


def disconnect(sock):
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass
    sock.close()


class Session:
    def __init__(self, sock, name):
        self.sock = sock
        self.name = name
        self.outgoing = Queue(maxsize=128)

    def write(self):
        try:
            while (message := self.outgoing.get()) is not None:
                send_frame(self.sock, message)
        except OSError:
            disconnect(self.sock)

    def close(self):
        disconnect(self.sock)
        try:
            self.outgoing.put_nowait(None)
        except Full:
            pass  # O escritor sai ao tentar usar o socket já fechado.


class ChatHandler(BaseRequestHandler):
    def handle(self):
        session = None
        frames = read_frames(self.request)
        try:
            hello = next(frames, {})
            if hello.get("tipo") != "entrar":
                raise ValueError("O primeiro quadro deve identificar o usuário.")
            name = text_field(hello, "apelido", MAX_NAME)
            if any(not character.isprintable() for character in name):
                raise ValueError("Apelido contém caracteres de controle.")
            session = self.server.join(self.request, name)
            for message in frames:
                if message.get("tipo") != "mensagem":
                    raise ValueError("Tipo de mensagem desconhecido.")
                self.server.broadcast(session, text_field(message, "texto", MAX_TEXT))
        except ValueError as exc:
            if session is None:
                try:
                    send_frame(self.request, {"tipo": "erro", "texto": str(exc)})
                except OSError:
                    pass
            else:
                self.server.events.put(f"Sessão de {session.name} encerrada: {exc}")
        except OSError:
            pass
        finally:
            frames.close()
            if session is not None:
                self.server.leave(session)


class ChatServer(ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, address, notify, events=None):
        self.notify = notify
        self.events = events if events is not None else Queue()
        self.lock = Lock()
        self.sessions = {}
        self.sockets = set()
        self.keywords = []
        self.closing = False
        super().__init__(address, ChatHandler)

    def process_request(self, request, client_address):
        with self.lock:
            accepted = not self.closing and len(self.sockets) < 32
            if accepted:
                self.sockets.add(request)
        if accepted:
            super().process_request(request, client_address)
        else:
            self.shutdown_request(request)

    def shutdown_request(self, request):
        # O socket também pode pertencer a um cliente que ainda não enviou o apelido.
        super().shutdown_request(request)
        with self.lock:
            self.sockets.discard(request)

    def set_keywords(self, raw):
        terms = normalize_keywords(raw)
        if len(terms) > 40 or any(len(term) > 80 for term in terms):
            raise ValueError("Use até 40 termos com no máximo 80 caracteres cada.")
        with self.lock:
            self.keywords = terms
        return terms

    def join(self, sock, name):
        session = Session(sock, name)
        with self.lock:
            if self.closing or name.casefold() in self.sessions:
                raise ValueError("Servidor encerrando ou apelido já em uso.")
            session.outgoing.put_nowait({"tipo": "conectado"})
            self.sessions[name.casefold()] = session
        Thread(target=session.write, daemon=True).start()
        self.events.put(f"{name} entrou na sala.")
        return session

    def leave(self, session):
        with self.lock:
            self.sessions.pop(session.name.casefold(), None)
        session.close()
        self.events.put(f"{session.name} saiu da sala.")

    def broadcast(self, sender, text):
        message = {
            "id": uuid4().hex,
            "horario": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "remetente": sender.name,
            "texto": text,
        }
        slow = []
        with self.lock:
            terms = [term for term, count in count_keywords(text, self.keywords).items() if count]
            for peer in self.sessions.values():
                try:
                    peer.outgoing.put_nowait({"tipo": "mensagem", **message})
                except Full:
                    slow.append(peer)
        for peer in slow:
            peer.close()
        if terms:
            self.notify({**message, "termos": terms})

    def stop(self):
        with self.lock:
            self.closing = True
            sockets = list(self.sockets)
        self.shutdown()
        for sock in sockets:
            disconnect(sock)
        self.server_close()
