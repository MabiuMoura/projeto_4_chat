"""Aplicativo de conversa. A rede roda em threads próprias."""
from contextlib import closing
from queue import Empty, Full, Queue
import socket
from threading import Event, Lock, Thread
import tkinter as tk
from tkinter import ttk

from .config import CHAT_HOST, CHAT_PORT
from .interface import App, append, field, history
from .protocolo import MAX_NAME, MAX_TEXT, read_frames, send_frame, text_field
from .servidor import disconnect


class ChatConnection:
    def __init__(self, address, name):
        self.address = address
        self.name = name
        self.incoming = Queue()
        self.outgoing = Queue(maxsize=128)
        self.stopped = Event()
        self.lock = Lock()
        self.sock = None

    def start(self):
        Thread(target=self.read, daemon=True).start()

    def read(self):
        try:
            sock = socket.create_connection(self.address, timeout=4)
            with self.lock:
                if self.stopped.is_set():
                    sock.close()
                    return
                self.sock = sock
            send_frame(sock, {"tipo": "entrar", "apelido": self.name})
            frames = read_frames(sock)
            with closing(frames):
                first = next(frames, {"tipo": "erro", "texto": "Servidor fechou a conexão."})
                self.incoming.put(first)
                if first.get("tipo") != "conectado":
                    return
                sock.settimeout(None)
                Thread(target=self.write, args=(sock,), daemon=True).start()
                for message in frames:
                    self.incoming.put(message)
        except (OSError, ValueError) as exc:
            if not self.stopped.is_set():
                self.incoming.put({"tipo": "erro", "texto": str(exc)})
        finally:
            self.close()
            self.incoming.put({"tipo": "desconectado"})

    def write(self, sock):
        try:
            while not self.stopped.is_set():
                try:
                    message = self.outgoing.get(timeout=0.2)
                except Empty:
                    continue
                send_frame(sock, message)
        except OSError:
            self.close()

    def close(self):
        with self.lock:
            self.stopped.set()
            if self.sock is not None:
                disconnect(self.sock)
                self.sock = None


class ChatApp(App):
    def __init__(self):
        super().__init__("Chat", "Conversa em uma sala compartilhada")
        self.link = None
        self.body.rowconfigure(3, weight=1)
        bar = ttk.Frame(self.body)
        bar.grid(row=0, column=0, sticky="ew")
        bar.columnconfigure(0, weight=1)
        bar.columnconfigure(1, weight=2)
        self.name = field(bar, "Apelido", "", 14, 0)
        self.host = field(bar, "IP do servidor", CHAT_HOST, 17, 1)
        self.port = field(bar, "Porta", str(CHAT_PORT), 6, 2)
        actions = ttk.Frame(self.body)
        actions.grid(row=1, column=0, sticky="ew", pady=(12, 0))
        self.connect_button = ttk.Button(actions, text="Conectar", command=self.toggle,
                                         style="Primary.TButton")
        self.connect_button.pack(side="left")
        self.disconnect_button = ttk.Button(actions, text="Desconectar", command=self.toggle,
                                            state="disabled")
        self.disconnect_button.pack(side="left", padx=8)
        self.connection_state = tk.StringVar(self, value="Estado: desconectado")
        ttk.Label(actions, textvariable=self.connection_state).pack(side="right")
        self.status = tk.StringVar(self, value="Informe seu apelido para entrar.")
        self.wrapped_label(self.body, textvariable=self.status, style="Hint.TLabel").grid(
            row=2, column=0, sticky="ew")
        conversation = ttk.LabelFrame(self.body, text="Conversa", padding=1)
        conversation.grid(row=3, column=0, sticky="nsew", pady=(4, 12))
        self.log = history(conversation)
        self.log.master.grid(row=0, column=0, sticky="nsew")
        conversation.rowconfigure(0, weight=1)
        conversation.columnconfigure(0, weight=1)
        compose = ttk.Frame(self.body)
        compose.grid(row=4, column=0, sticky="ew")
        compose.columnconfigure(0, weight=1)
        ttk.Label(compose, text="Mensagem (Enter para enviar)").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 4))
        self.message = ttk.Entry(compose, font=("Segoe UI", 11))
        self.message.grid(row=1, column=0, sticky="ew", padx=(0, 8))
        self.message.bind("<Return>", lambda _: self.send())
        self.send_button = ttk.Button(compose, text="Enviar", command=self.send,
                                      style="Primary.TButton", state="disabled")
        self.send_button.grid(row=1, column=1)
        self.name.focus_set()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.after(60, self.poll)

    def toggle(self):
        if self.link is not None:
            self.link.close()
            return
        try:
            name = text_field({"apelido": self.name.get()}, "apelido", MAX_NAME)
            port = int(self.port.get())
            host = self.host.get().strip()
            if not host or not 1 <= port <= 65535:
                raise ValueError("Informe um servidor e uma porta válidos.")
        except ValueError as exc:
            self.status.set(str(exc))
            return
        self.link = ChatConnection((host, port), name)
        self.link.start()
        self.connect_button.configure(state="disabled")
        self.disconnect_button.configure(state="normal")
        for entry in (self.name, self.host, self.port):
            entry.configure(state="disabled")
        self.connection_state.set("Estado: conectando")
        self.status.set("Conectando…")

    def send(self):
        if self.link is None or self.send_button.instate(["disabled"]):
            return
        try:
            text = text_field({"texto": self.message.get()}, "texto", MAX_TEXT)
            self.link.outgoing.put_nowait({"tipo": "mensagem", "texto": text})
        except (ValueError, Full) as exc:
            self.status.set(str(exc) or "Fila de envio cheia.")
        else:
            self.message.delete(0, "end")

    def poll(self):
        for _ in range(100):
            if self.link is None:
                break
            try:
                message = self.link.incoming.get_nowait()
            except Empty:
                break
            kind = message.get("tipo")
            if kind == "conectado":
                self.connection_state.set("Estado: conectado")
                self.status.set("Conectado à sala.")
                self.send_button.configure(state="normal")
                self.message.focus_set()
            elif kind == "mensagem":
                append(self.log, f"{message.get('remetente', '?')}: {message.get('texto', '')}")
            elif kind == "erro":
                append(self.log, f"Conexão: {message.get('texto', '')}")
            elif kind == "desconectado":
                self.link = None
                self.status.set("Desconectado.")
                self.connection_state.set("Estado: desconectado")
                self.connect_button.configure(state="normal")
                self.disconnect_button.configure(state="disabled")
                for entry in (self.name, self.host, self.port):
                    entry.configure(state="normal")
                self.send_button.configure(state="disabled")
        self.after(60, self.poll)

    def close(self):
        if self.link is not None:
            self.link.close()
        self.destroy()


def main():
    ChatApp().mainloop()


if __name__ == "__main__":
    main()
