from contextlib import contextmanager
import os
from queue import Empty, Queue
from threading import Event, Thread
from uuid import uuid4
from xmlrpc.client import Fault

import pika
import pytest

from chat_monitor.config import amqp_connection, declare_alerts
from chat_monitor.mediador import consume_alerts
from chat_monitor.notificador import Notifier, send_alert
from chat_monitor.protocolo import send_frame
from chat_monitor.rpc_gateway import make_server, publish_alert
from chat_monitor.servidor import ChatServer
from test_chat import peer, running


def rpc_url(server):
    return f"http://127.0.0.1:{server.server_address[1]}/RPC2"


def test_chat_to_real_xmlrpc_and_payload_validation():
    received = Queue()
    with running(make_server(("127.0.0.1", 0), received.put)) as gateway:
        notifier = Notifier(rpc_url(gateway), Queue())
        notifier.start()
        try:
            spy = ChatServer(("127.0.0.1", 0), notifier.submit)
            spy.set_keywords("código secreto")
            with running(spy, spy.stop), peer(spy.server_address, "Ana") as a, peer(
                spy.server_address, "Bia"
            ) as b:
                send_frame(a[0], {"tipo": "mensagem", "texto": "Código secreto"})
                assert next(b[1])["id"] == received.get(timeout=3)["id"]
            with pytest.raises(Fault):
                send_alert(rpc_url(gateway), {"id": "inválido"})
            assert received.empty()
        finally:
            notifier.stop()
            notifier.thread.join(timeout=3)


def test_rpc_failure_does_not_block_chat():
    started = Event()
    release = Event()
    events = Queue()

    def unavailable(_url, _alert):
        started.set()
        release.wait(timeout=5)
        raise OSError("RPC indisponível")

    notifier = Notifier("", events, send=unavailable)
    notifier.start()
    try:
        spy = ChatServer(("127.0.0.1", 0), notifier.submit)
        spy.set_keywords("urgente")
        with running(spy, spy.stop), peer(spy.server_address, "Ana") as a, peer(
            spy.server_address, "Bia"
        ) as b:
            send_frame(a[0], {"tipo": "mensagem", "texto": "urgente"})
            assert started.wait(2)
            assert next(b[1])["texto"] == "urgente"
            send_frame(b[0], {"tipo": "mensagem", "texto": "recebido"})
            assert next(a[1])["texto"] == "urgente"
            assert next(a[1])["texto"] == "recebido"
            release.set()
            assert "Falha RPC" in events.get(timeout=2)
    finally:
        release.set()
        notifier.stop()
        notifier.thread.join(timeout=3)


@contextmanager
def isolated_queue(required=False):
    try:
        conn = amqp_connection()
    except pika.exceptions.AMQPConnectionError as exc:
        if type(exc) is not pika.exceptions.AMQPConnectionError or required:
            raise
        pytest.skip(f"RabbitMQ indisponível: {exc!r}")
    name = "chat.teste." + uuid4().hex
    try:
        declare_alerts(conn.channel(), name)
        yield name
    finally:
        if conn.is_open:
            try:
                conn.channel().queue_delete(queue=name)
            finally:
                conn.close()


def assert_full_flow(url, queue_name):
    received = Queue()
    stop = Event()
    notifier = Notifier(url, Queue())
    notifier.start()
    spy = ChatServer(("127.0.0.1", 0), notifier.submit)
    spy.set_keywords("urgente")
    worker = Thread(target=consume_alerts, args=(stop, received.put, lambda _: None),
                    kwargs={"queue_name": queue_name}, daemon=True)
    try:
        with running(spy, spy.stop), peer(spy.server_address, "Ana") as a, peer(
            spy.server_address, "Bia"
        ) as b:
            send_frame(a[0], {"tipo": "mensagem", "texto": "Olá"})
            assert next(b[1])["texto"] == "Olá"
            send_frame(a[0], {"tipo": "mensagem", "texto": "URGENTE, Bia!"})
            expected = next(b[1])
            assert "Alerta publicado via RPC" in notifier.events.get(timeout=10)
            worker.start()  # O alerta deve sobreviver ao intervalo sem Mediador.
            assert received.get(timeout=8) == {
                **{key: value for key, value in expected.items() if key != "tipo"},
                "termos": ["urgente"],
            }
            with pytest.raises(Empty):
                received.get(timeout=0.3)
    finally:
        notifier.stop()
        notifier.thread.join(timeout=9)
        stop.set()
        if worker.ident is not None:
            worker.join(timeout=8)
            assert not worker.is_alive()


@pytest.mark.integration
def test_chat_rpc_rabbitmq_and_mediator():
    with isolated_queue() as queue_name, running(make_server(
        ("127.0.0.1", 0), lambda alert: publish_alert(alert, queue_name=queue_name)
    )) as gateway:
        assert_full_flow(rpc_url(gateway), queue_name)


@pytest.mark.remote
def test_remote_gateway_and_broker():
    url = os.getenv("CHAT_TEST_REMOTE_RPC")
    if not url:
        pytest.skip("Configure CHAT_TEST_REMOTE_RPC e um RabbitMQ remoto de testes.")
    with isolated_queue(required=True) as queue_name:
        assert_full_flow(url, queue_name)
