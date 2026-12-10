"""O Espião envia alertas ao gateway somente via XML-RPC."""
from queue import Empty, Full, Queue
from threading import Event, Thread
from xmlrpc.client import ServerProxy, Transport


class TimedTransport(Transport):
    def make_connection(self, host):
        connection = super().make_connection(host)
        connection.timeout = 8
        return connection


def send_alert(url, alert):
    with ServerProxy(url, transport=TimedTransport()) as remote:
        result = remote.publicar_alerta(alert)
    if result != {"id": alert["id"], "publicado": True}:
        raise ValueError("Resposta RPC inesperada.")


class Notifier:
    def __init__(self, url, events, send=send_alert):
        self.url = url
        self.events = events
        self.send = send
        self.pending = Queue(maxsize=100)
        self.stopped = Event()
        self.thread = Thread(target=self.run, daemon=True)

    def submit(self, alert):
        try:
            self.pending.put_nowait(alert)
        except Full:
            self.events.put(f"Fila de alertas cheia. Alerta descartado: {alert['id']}.")

    def run(self):
        while not self.stopped.is_set():
            try:
                alert = self.pending.get(timeout=0.2)
            except Empty:
                continue
            for attempt in range(3):
                try:
                    self.send(self.url, alert)
                    self.events.put(f"Alerta publicado via RPC: {alert['id']}.")
                    break
                except Exception as exc:
                    status = "Alerta não publicado" if attempt == 2 else "Falha RPC, nova tentativa"
                    self.events.put(f"{status} ({alert['id']}): {exc}")
                    if self.stopped.wait(0.5):
                        break

    def start(self):
        self.thread.start()

    def stop(self):
        self.stopped.set()
