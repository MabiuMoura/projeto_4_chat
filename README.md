# Projeto 4 — Monitoramento de mensagens de um chat

Projeto final de Programação Paralela e Distribuída. Dois ou mais usuários
conversam em uma sala compartilhada. O Espião recebe e examina cada mensagem
e encaminha todas as mensagens válidas. Mensagens com termos suspeitos também
geram alertas para o Mediador.

## Arquitetura

```text
Clientes Tkinter ── TCP/JSON ── Espião Tkinter ── XML-RPC ──┐
                                                          │ máquina do MOM
                                      rpc_gateway ── AMQP ── RabbitMQ
                                                             chat.alertas (topic)
                                                             chat.suspeita (chave)
                                                             chat.mediador (fila)
                                                                   │ AMQP
                                                                   ▼
                                                            Mediador Tkinter
```

- **Cliente:** identifica-se por um apelido e envia texto ao servidor via TCP.
  O servidor devolve cada mensagem aos participantes da sala, inclusive ao remetente.
- **Espião:** mantém as sessões TCP e oferece um campo de termos separados por vírgula.
  **Aplicar termos** troca as regras para as próximas mensagens. A regra reaproveitada
  do Projeto 3 reconhece palavras e expressões completas, ignora caixa e preserva acentos.
- **Gateway:** recebe a chamada `publicar_alerta(alerta)` em `/RPC2`. Valida o alerta e
  publica com Pika no exchange `chat.alertas` usando a chave `chat.suspeita`.
  Retorna o ID depois da confirmação do RabbitMQ e usa publicação obrigatória
  para detectar mensagens sem rota.
- **Mediador:** subscreve o exchange por meio da fila durável `chat.mediador`.
  Exibe remetente, horário UTC, texto, termos e ID. O subscriber confirma a mensagem
  após validá-la e colocá-la na fila interna da interface.

O chat usa objetos JSON UTF-8 delimitados por quebra de linha. A primeira mensagem
identifica a sessão. As seguintes trazem o texto. O Espião atribui remetente, ID e
horário, e envia ao gateway apenas os alertas. Cada alerta tem `id`, `horario`,
`remetente`, `texto` e `termos`. As operações de rede rodam fora do loop Tkinter.

## Instalação no Windows

Requisitos: Python 3.10+ com Tkinter e, para hospedar o broker, Docker Desktop
com Compose ou uma instalação RabbitMQ disponível. Em PowerShell, na raiz:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Execução local

Abra o Docker Desktop e aguarde o engine ficar pronto. Inicie o broker:

```powershell
docker compose up -d --wait
```

Em terminais PowerShell separados, na raiz do projeto:

```powershell
.\iniciar.ps1 rpc_gateway
.\iniciar.ps1 espiao
.\iniciar.ps1 mediador
.\iniciar.ps1 cliente
.\iniciar.ps1 cliente
```

Se a execução de scripts estiver bloqueada, use diretamente
`.\.venv\Scripts\python.exe -m chat_monitor.<componente>`, substituindo
`<componente>` por `cliente`, `espiao`, `mediador` ou `rpc_gateway`.
Ao abrir os clientes, use apelidos diferentes. Por padrão, o TCP usa
`127.0.0.1:5050`, o gateway usa `127.0.0.1:8050` e o RabbitMQ usa
`127.0.0.1:5672`. O painel local do RabbitMQ fica em
`http://127.0.0.1:15672`. Os valores padrão de credenciais do Compose são
apenas para teste local. `docker compose down` encerra o broker e mantém o volume.

No cliente, preencha **Apelido**, **IP do servidor** e **Porta**, e clique em
**Conectar**. O estado da conexão aparece ao lado dos botões. Digite no campo
**Mensagem**, sempre na parte inferior, e pressione **Enter** ou clique em
**Enviar**. Cada mensagem do histórico identifica seu remetente. Use
**Desconectar** para encerrar a sessão e liberar os campos de conexão.

As três janelas permitem redimensionamento a partir de 640×500, mantendo os
controles visíveis e expandindo a área de histórico, que possui barra de rolagem.
No Espião, **Aplicar termos** ou **Enter** no campo de termos atualiza as regras.
O Mediador apresenta o estado da conexão acima do histórico de alertas.

## Execução em duas máquinas

Exemplo com A executando os dois clientes, Espião e Mediador, e B hospedando
RabbitMQ e gateway. Substitua `192.168.1.50` pelo IP privado de B.
Instale as dependências Python em A e B. Use rede de laboratório ou VPN e
autorize no firewall de B apenas o acesso de A às portas TCP 8050 e 5672.

**Máquina B — broker e gateway.** Num PowerShell em B, com um volume de broker
novo ou usuário já provisionado:

```powershell
$env:RABBITMQ_BIND = '192.168.1.50'
$env:RABBITMQ_HOST = '192.168.1.50'
$env:RABBITMQ_USER = 'chat_lab'
$env:RABBITMQ_PASSWORD = Read-Host 'Senha do usuário RabbitMQ'
$env:RPC_BIND = '192.168.1.50'
docker compose up -d --wait
.\iniciar.ps1 rpc_gateway
```

As variáveis de usuário, senha e vhost do Compose inicializam um novo volume.
Em um broker já existente, crie ou configure o usuário e as permissões no
vhost correspondente. Evite colocar senhas reais em arquivos versionados.

**Máquina A — Espião.** Abra um PowerShell e execute:

```powershell
$env:RPC_URL = 'http://192.168.1.50:8050/RPC2'
.\iniciar.ps1 espiao
```

**Máquina A — Mediador.** Em outro PowerShell:

```powershell
$env:RABBITMQ_HOST = '192.168.1.50'
$env:RABBITMQ_USER = 'chat_lab'
$env:RABBITMQ_PASSWORD = Read-Host 'Senha do usuário RabbitMQ'
.\iniciar.ps1 mediador
```

Abra dois clientes em A com `.\iniciar.ps1 cliente` e conecte ambos em
`127.0.0.1:5050`. Para colocar um cliente em B, configure `CHAT_HOST` no
terminal do Espião com o IP privado de A e permita a porta TCP 5050 no firewall
de A para B. Preencha o IP de A no campo **Servidor** do cliente em B.

| Variável | Onde usar |
|---|---|
| `CHAT_HOST`, `CHAT_PORT` | Bind do Espião e valores iniciais do campo de conexão do cliente |
| `CHAT_TERMOS` | Termos iniciais do Espião |
| `RPC_URL` | Espião, endereço HTTP do serviço XML-RPC com `/RPC2` |
| `RPC_BIND`, `RPC_PORT` | Gateway, endereço e porta de escuta |
| `RABBITMQ_HOST`, `RABBITMQ_PORT`, `RABBITMQ_VHOST` | Gateway e Mediador |
| `RABBITMQ_USER`, `RABBITMQ_PASSWORD` | Broker, gateway e Mediador |
| `RABBITMQ_BIND` | Compose, IP privado para exposição da porta AMQP |

## Testes

```powershell
.\.venv\Scripts\python.exe -m pip install pytest
.\.venv\Scripts\python.exe -m pytest -q -rs
```

A suíte cobre detecção, protocolo, sockets reais, mudança de termos, XML-RPC
real com publicador substituto e falha do gateway sem travar o chat.
Com o RabbitMQ local ativo, `-m integration` valida TCP, RPC, publicação
persistente e consumo iniciado depois da publicação. Broker local inacessível
gera skip. Para aceitação remota, use um vhost de testes e configure no terminal
de A as mesmas variáveis AMQP do Mediador, mais:

```powershell
$env:CHAT_TEST_REMOTE_RPC = 'http://192.168.1.50:8050/RPC2'
.\.venv\Scripts\python.exe -m pytest -q -rs -m remote
```

O teste remoto cria e remove uma fila auxiliar. Use um gateway ligado ao mesmo
vhost de testes, pois o tópico também pode encaminhar o alerta à fila permanente
do Mediador. Teste ignorado deixa a verificação pendente. A interface é validada
manualmente pelo roteiro.

## Executáveis para Windows

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller
.\gerar-executaveis.ps1
```

Os executáveis `cliente.exe`, `espiao.exe`, `mediador.exe` e
`rpc_gateway.exe` são gerados em `dist\`. Inicie pelo PowerShell já com
as variáveis aplicáveis ao componente. O broker continua sendo um serviço
separado. Gere os binários na plataforma em que serão usados.

## Roteiro de apresentação

1. Mostre o RabbitMQ e o gateway rodando em B. Em A, abra Espião, Mediador e
   dois clientes conectados com apelidos distintos.
2. Configure o termo **urgente**. Envie **Olá, tudo bem?** e mostre que a
   mensagem aparece nas duas janelas sem gerar alerta.
3. Envie **É urgente!**. Mostre a mesma mensagem no chat, o registro da
   publicação RPC no Espião e o alerta com os termos no Mediador.
   Compare o ID do alerta com a confirmação no terminal do gateway.
4. Troque o termo para **restrito**, aplique e envie **urgente** e depois
   **restrito**. Apenas a segunda mensagem gera alerta com a nova regra.
5. Feche o Mediador, envie outra mensagem suspeita e reabra a janela. O alerta
   publicado enquanto o Mediador estava offline deve aparecer.
6. Interrompa a RPC e envie mensagem comum e suspeita. O chat continua.
   Mostre as tentativas limitadas e a falha de publicação no Espião.

## Limites do protótipo

Sala única, apelidos de sessão e sem histórico persistente no chat. TCP, HTTP/XML-RPC
e AMQP são usados em rede confiável e isolada, sem autenticação de usuários
do chat ou TLS nesta versão. Use mensagens fictícias ou participantes informados.

A fila RabbitMQ é durável e os alertas são persistentes. Antes da confirmação do
broker, alertas pendentes ficam apenas na memória do Espião, com até três tentativas
e fila limitada. Uma falha depois que o broker aceitou a publicação pode causar
duplicatas. O Mediador deduplica IDs recentes na sessão. ACK após enfileiramento
interno não equivale a exibição definitiva em caso de fechamento imediato.
