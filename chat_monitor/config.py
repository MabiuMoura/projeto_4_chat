"""Endereços configuráveis por ambiente."""
import os

CHAT_HOST = os.getenv("CHAT_HOST", "127.0.0.1")
CHAT_PORT = int(os.getenv("CHAT_PORT", "5050"))
RPC_BIND = os.getenv("RPC_BIND", "127.0.0.1")
RPC_PORT = int(os.getenv("RPC_PORT", "8050"))
RPC_URL = os.getenv("RPC_URL", f"http://127.0.0.1:{RPC_PORT}/RPC2")
EXCHANGE = "chat.alertas"
ROUTING_KEY = "chat.suspeita"
ALERT_QUEUE = "chat.mediador"


def amqp_connection():
    import pika

    return pika.BlockingConnection(pika.ConnectionParameters(
        host=os.getenv("RABBITMQ_HOST", "127.0.0.1"),
        port=int(os.getenv("RABBITMQ_PORT", "5672")),
        virtual_host=os.getenv("RABBITMQ_VHOST", "/"),
        credentials=pika.PlainCredentials(
            os.getenv("RABBITMQ_USER", "chat_lab"),
            os.getenv("RABBITMQ_PASSWORD", "chat-local-dev"),
        ),
        socket_timeout=3,
        stack_timeout=6,
        blocked_connection_timeout=5,
        heartbeat=20,
    ))


def declare_alerts(channel, queue_name=ALERT_QUEUE):
    channel.exchange_declare(exchange=EXCHANGE, exchange_type="topic", durable=True)
    channel.queue_declare(queue=queue_name, durable=True)
    channel.queue_bind(queue=queue_name, exchange=EXCHANGE, routing_key=ROUTING_KEY)
