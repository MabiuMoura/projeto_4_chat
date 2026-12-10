from contextlib import closing, contextmanager
from queue import Empty, Queue
import socket
from threading import Thread

import pytest

from chat_monitor.deteccao import count_keywords, normalize_keywords
from chat_monitor.protocolo import MAX_FRAME, read_frames, send_frame
from chat_monitor.servidor import ChatServer


@contextmanager
def running(server, stop=None):
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        if stop is None:
            server.shutdown()
            server.server_close()
        else:
            stop()
        thread.join(timeout=3)
        assert not thread.is_alive()


@contextmanager
def peer(address, name):
    with socket.create_connection(address, timeout=3) as sock:
        send_frame(sock, {"tipo": "entrar", "apelido": name})
        with closing(read_frames(sock)) as frames:
            assert next(frames) == {"tipo": "conectado"}
            yield sock, frames


def test_detection_preserves_boundaries_case_accents_and_phrases():
    terms = normalize_keywords(" Java, JAVA, código secreto, ação, ")
    assert terms == ["Java", "código secreto", "ação"]
    assert count_keywords("JavaScript java; CÓDIGO SECRETO. acao", terms) == {
        "Java": 1, "código secreto": 1, "ação": 0,
    }


def test_tcp_framing_split_coalesced_and_utf8():
    left, right = socket.socketpair()
    with left, right, closing(read_frames(right)) as frames:
        right.settimeout(2)
        left.sendall(b'{"texto":"a\xc3')
        left.sendall(b'\xa7\xc3\xa3o"}\n{"texto":"outro"}\n')
        assert [next(frames), next(frames)] == [{"texto": "ação"}, {"texto": "outro"}]


@pytest.mark.parametrize("payload", [b"[]\n", b"bad\n"])
def test_invalid_frames(payload):
    left, right = socket.socketpair()
    with left, right, closing(read_frames(right)) as frames:
        right.settimeout(2)
        left.sendall(payload)
        with pytest.raises(ValueError):
            next(frames)


def test_oversized_frame_is_refused():
    left, right = socket.socketpair()
    with left, right, closing(read_frames(right)) as frames:
        right.settimeout(2)
        left.sendall(b"a" * (MAX_FRAME + 2))
        with pytest.raises(ValueError, match="grande"):
            next(frames)


def test_bidirectional_chat_hot_reload_and_alert_identity():
    alerts = Queue()
    server = ChatServer(("127.0.0.1", 0), alerts.put)
    with running(server, server.stop), peer(server.server_address, "Ana") as a, peer(
        server.server_address, "Bia"
    ) as b:
        send_frame(a[0], {"tipo": "mensagem", "texto": "Olá, Bia!", "remetente": "falso"})
        first = next(b[1])
        assert first == next(a[1])
        assert first["remetente"] == "Ana"
        with pytest.raises(Empty):
            alerts.get(timeout=0.15)
        server.set_keywords("urgente")
        send_frame(b[0], {"tipo": "mensagem", "texto": "URGENTE!"})
        second = next(a[1])
        assert second == next(b[1])
        assert alerts.get(timeout=2) == {
            **{k: v for k, v in second.items() if k != "tipo"}, "termos": ["urgente"],
        }
