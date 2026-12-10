"""Interface de configuração do servidor intermediário."""
import os
from queue import Empty, Queue
from threading import Thread
import tkinter as tk
from tkinter import ttk

from .config import CHAT_HOST, CHAT_PORT, RPC_URL
from .interface import App, append, history
from .notificador import Notifier
from .servidor import ChatServer


class SpyApp(App):
    def __init__(self):
        super().__init__("Espião", "Servidor intermediário e regras de monitoramento")
        self.events = Queue()
        self.notifier = Notifier(RPC_URL, self.events)
        self.server = None
        self.closing = False
        self.body.rowconfigure(4, weight=1)
        self.status = tk.StringVar(self, value="Iniciando servidor…")
        self.wrapped_label(self.body, textvariable=self.status, style="Hint.TLabel").grid(
            row=0, column=0, sticky="ew")
        self.wrapped_label(self.body, text=f"Destino RPC: {RPC_URL}").grid(
            row=1, column=0, sticky="ew")
        ttk.Label(self.body, text="Termos suspeitos separados por vírgula").grid(
            row=2, column=0, sticky="w", pady=(14, 4))
        controls = ttk.Frame(self.body)
        controls.grid(row=3, column=0, sticky="ew")
        controls.columnconfigure(0, weight=1)
        self.terms = ttk.Entry(controls, font=("Segoe UI", 11))
        self.terms.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.terms.bind("<Return>", lambda _: self.apply())
        self.terms.insert(0, os.getenv("CHAT_TERMOS", "urgente, código secreto"))
        self.apply_button = ttk.Button(controls, text="Aplicar termos", command=self.apply,
                                       style="Primary.TButton")
        self.apply_button.grid(row=0, column=1)
        activity = ttk.LabelFrame(self.body, text="Atividade do servidor", padding=1)
        activity.grid(row=4, column=0, sticky="nsew", pady=(14, 0))
        activity.rowconfigure(0, weight=1)
        activity.columnconfigure(0, weight=1)
        self.log = history(activity)
        self.log.master.grid(row=0, column=0, sticky="nsew")
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.after(70, self.poll)
        try:
            self.server = ChatServer((CHAT_HOST, CHAT_PORT), self.notifier.submit, self.events)
        except OSError as exc:
            self.status.set("Falha ao abrir o servidor.")
            self.events.put(str(exc))
            self.apply_button.configure(state="disabled")
        else:
            self.apply()
            self.notifier.start()
            Thread(target=self.server.serve_forever, daemon=True).start()
            self.status.set(f"Escutando em {CHAT_HOST}:{self.server.server_address[1]}")

    def apply(self):
        if self.server is not None:
            try:
                terms = self.server.set_keywords(self.terms.get())
                self.events.put("Termos ativos: " + (", ".join(terms) or "nenhum"))
            except ValueError as exc:
                self.events.put(str(exc))

    def poll(self):
        for _ in range(100):
            try:
                event = self.events.get_nowait()
            except Empty:
                break
            if event is None:
                self.destroy()
                return
            append(self.log, event)
        self.after(70, self.poll)

    def close(self):
        if self.closing:
            return
        self.closing = True
        self.status.set("Encerrando servidor…")
        self.apply_button.configure(state="disabled")
        self.notifier.stop()

        def stop():
            try:
                if self.server is not None:
                    self.server.stop()
            finally:
                self.events.put(None)

        Thread(target=stop, daemon=True).start()


def main():
    SpyApp().mainloop()


if __name__ == "__main__":
    main()
