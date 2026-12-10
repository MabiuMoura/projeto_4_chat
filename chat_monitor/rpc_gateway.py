"""Ponto de entrada XML-RPC para o MOM na máquina remota."""
import json
from xmlrpc.server import SimpleXMLRPCRequestHandler, SimpleXMLRPCServer

import pika

from .config import EXCHANGE, ROUTING_KEY, RPC_BIND, RPC_PORT, amqp_connection, declare_alerts
from .protocolo import validate_alert


class RequestHandler(SimpleXMLRPCRequestHandler):
    rpc_paths = ("/RPC2",)

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if not 0 < length <= 65536:
            self.send_error(400, "Tamanho de requisição inválido")
            return
        # O protocolo do laboratório não usa compressão.
        if self.headers.get("Content-Encoding", "identity") != "identity":
            self.send_error(415)
            return
        super().do_POST()


def publish_alert(alert, connection_factory=amqp_connection, queue_name=None):
    conn = connection_factory()
    try:
        channel = conn.channel()
        if queue_name is None:
            declare_alerts(channel)
        else:
            declare_alerts(channel, queue_name)
        channel.confirm_delivery()
        channel.basic_publish(
            exchange=EXCHANGE, routing_key=ROUTING_KEY,
            body=json.dumps(alert, ensure_ascii=False).encode("utf-8"),
            properties=pika.BasicProperties(
                delivery_mode=pika.DeliveryMode.Persistent,
                content_type="application/json", message_id=alert["id"],
            ),
            mandatory=True,
        )
    finally:
        if conn.is_open:
            conn.close()


class RpcServer(SimpleXMLRPCServer):
    def get_request(self):
        sock, address = super().get_request()
        sock.settimeout(5)
        return sock, address


def make_server(address, publish=publish_alert):
    server = RpcServer(address, requestHandler=RequestHandler, logRequests=False)

    def publicar_alerta(alerta):
        validate_alert(alerta)
        publish(alerta)
        print(f"Alerta confirmado pelo broker: {alerta['id']}", flush=True)
        return {"id": alerta["id"], "publicado": True}

    server.register_function(publicar_alerta)
    return server


def main():
    with make_server((RPC_BIND, RPC_PORT)) as server:
        print(f"XML-RPC disponível em {RPC_BIND}:{server.server_address[1]}/RPC2", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
