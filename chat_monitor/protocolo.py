"""Enquadramento do chat: um objeto JSON UTF-8 por linha."""
import json

MAX_FRAME = 16384
MAX_TEXT = 2000
MAX_NAME = 32


def send_frame(sock, message):
    frame = json.dumps(message, ensure_ascii=False).encode("utf-8")
    if len(frame) > MAX_FRAME:
        raise ValueError("Mensagem excede o limite do protocolo.")
    sock.sendall(frame + b"\n")


def read_frames(sock):
    with sock.makefile("rb") as stream:
        while frame := stream.readline(MAX_FRAME + 2):
            if len(frame) > MAX_FRAME + 1 or not frame.endswith(b"\n"):
                raise ValueError("Quadro TCP incompleto ou grande demais.")
            message = json.loads(frame.decode("utf-8"))
            if not isinstance(message, dict):
                raise ValueError("A mensagem deve ser um objeto JSON.")
            yield message


def text_field(message, field, limit):
    value = message.get(field)
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"Campo '{field}' vazio ou inválido (limite de {limit} caracteres).")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ValueError(f"Campo '{field}' contém Unicode inválido.") from exc
    return value.strip()


def validate_alert(alert):
    if not isinstance(alert, dict):
        raise ValueError("Alerta inválido.")
    for name, limit in (("id", 64), ("horario", 64), ("remetente", MAX_NAME), ("texto", MAX_TEXT)):
        text_field(alert, name, limit)
    terms = alert.get("termos")
    if not isinstance(terms, list) or not 1 <= len(terms) <= 40:
        raise ValueError("Lista de termos inválida.")
    if any(not isinstance(term, str) or not term.strip() or len(term) > 80 for term in terms):
        raise ValueError("Termo inválido.")
    return alert
