"""Subscriber RabbitMQ e interface de alertas."""
import json
from queue import Empty, Queue
from threading import Event, Thread
import tkinter as tk
from tkinter import ttk

from .config import ALERT_QUEUE, amqp_connection, declare_alerts
from .interface import App, append, history
from .protocolo import validate_alert


def consume_alerts(stop, on_alert, on_status, connection_factory=amqp_connection,
                   queue_name=ALERT_QUEUE):
    while not stop.is_set():
        conn = None
        try:
            conn = connection_factory()
            channel = conn.channel()
            declare_alerts(channel, queue_name)
            channel.basic_qos(prefetch_count=10)
            on_status("Conectado ao tópico de alertas.")
            for method, _, body in channel.consume(queue_name, inactivity_timeout=0.25):
                if stop.is_set():
                    break
                if method is None:
                    continue
                try:
                    alert = validate_alert(json.loads(body))
                except ValueError:
                    channel.basic_nack(method.delivery_tag, requeue=False)
                    on_status("Alerta inválido descartado.")
                    continue
                on_alert(alert)
                channel.basic_ack(method.delivery_tag)
            channel.cancel()
        except Exception as exc:
            if not stop.is_set():
                on_status(f"Reconectando ao RabbitMQ: {exc}")
        finally:
            if conn is not None and conn.is_open:
                try:
                    conn.close()
                except Exception:
                    pass
        stop.wait(2)


class MediatorApp(App):
    def __init__(self):
        super().__init__("Mediador", "Notificações recebidas pelo tópico de monitoramento")
        self.events = Queue()
        self.stop = Event()
        self.seen = {}
        self.body.rowconfigure(1, weight=1)
        self.status = tk.StringVar(self, value="Conectando ao RabbitMQ…")
        self.wrapped_label(self.body, textvariable=self.status, style="Hint.TLabel").grid(
            row=0, column=0, sticky="ew")
        alerts = ttk.LabelFrame(self.body, text="Alertas recebidos", padding=1)
        alerts.grid(row=1, column=0, sticky="nsew", pady=(10, 0))
        alerts.rowconfigure(0, weight=1)
        alerts.columnconfigure(0, weight=1)
        self.log = history(alerts)
        self.log.master.grid(row=0, column=0, sticky="nsew")
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.listener = Thread(target=consume_alerts, args=(
            self.stop,
            lambda alert: self.events.put(("alerta", alert)),
            lambda status: self.events.put(("status", status)),
        ), daemon=True)
        self.listener.start()
        self.after(70, self.poll)

    def poll(self):
        for _ in range(100):
            try:
                kind, event = self.events.get_nowait()
            except Empty:
                break
            if kind == "status":
                self.status.set(event)
            elif event["id"] not in self.seen:
                self.seen[event["id"]] = None
                if len(self.seen) > 3000:
                    del self.seen[next(iter(self.seen))]
                append(self.log, f"{event['horario']}  •  {event['remetente']}")
                append(self.log, event["texto"])
                append(self.log, f"Termos: {', '.join(event['termos'])}  |  ID: {event['id']}\n")
        self.after(70, self.poll)

    def close(self):
        self.stop.set()
        self.destroy()


def main():
    MediatorApp().mainloop()


if __name__ == "__main__":
    main()
