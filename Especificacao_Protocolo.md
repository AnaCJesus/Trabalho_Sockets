# ESPECIFICAÇÃO DO PROTOCOLO DE COMUNICAÇÃO
## Trabalho Final — Ferramenta de Administração Remota via Sockets

### 1. Objetivo

O protocolo estabelece as regras de comunicação entre o controlador e o agente da ferramenta de administração remota. Ele define o formato das mensagens, os tipos de solicitações, as respostas e o procedimento de estabelecimento e autenticação da conexão.

### 2. Transporte e estrutura das mensagens

A comunicação entre as aplicações utiliza sockets TCP, com proteção por TLS.

As mensagens são estruturadas no formato JSON, codificadas em UTF-8 e transmitidas por meio de um mecanismo de enquadramento (*message framing*) baseado em tamanho.

Cada mensagem é composta por duas partes:

1. **Cabeçalho:** 4 bytes que representam o tamanho, em bytes, do conteúdo JSON.
2. **Corpo:** conteúdo da mensagem serializado em JSON e codificado em UTF-8.

O tamanho é armazenado em ordem de bytes big-endian.

Esse mecanismo permite identificar o início e o fim de cada mensagem, mesmo quando os dados são recebidos em partes diferentes pela conexão TCP.

### 3. Campos das mensagens

Todas as mensagens seguem uma estrutura comum com três campos:

| Campo | Tipo | Descrição |
|---|---|---|
| `tipo` | String | Identifica a categoria da mensagem. |
| `origem` | String | Identifica a origem da mensagem. |
| `conteudo` | Objeto ou dado | Armazena as informações da operação. |

Exemplo de mensagem:

```json
{
  "tipo": "COMANDO",
  "origem": "controlador",
  "conteudo": {
    "acao": "PING",
    "parametros": {}
  }
}
```

### 4. Tipos de mensagens

O protocolo define cinco tipos de mensagens:

- **AUTENTICACAO:** utilizada no processo de autenticação da comunicação.
- **IDENTIFICACAO:** utilizada para identificar o agente.
- **COMANDO:** transporta solicitações de operações enviadas pelo controlador.
- **RESPOSTA:** transporta os resultados das operações executadas.
- **ERRO:** informa falhas ocorridas durante a comunicação ou execução das operações.

### 5. Ações disponíveis

As mensagens do tipo `COMANDO` transportam o nome da ação e os parâmetros necessários para sua execução.

As operações disponibilizadas pelo sistema incluem:

- Identificação do agente e teste de comunicação.
- Consulta de informações do sistema operacional.
- Consulta do tempo de atividade.
- Listagem de processos e consulta de detalhes por PID.
- Consulta de utilização da CPU e memória RAM.
- Monitoramento contínuo de CPU e RAM.
- Listagem de arquivos e diretórios na área autorizada.
- Envio e recebimento de arquivos.
- Movimentação do mouse, cliques e rolagem.
- Pressionamento de teclas, combinações de teclas e digitação de texto.
- Execução de comandos previamente autorizados: `date`, `hostname` e `whoami`.

### 6. Codificação e decodificação

A implementação do protocolo está no módulo `protocolo/mensagens.py`.

A função `criar_mensagem()` constrói o objeto com os campos `tipo`, `origem` e `conteudo`.

A função `codificar_mensagem()` converte o objeto para JSON, codifica o conteúdo em UTF-8, calcula seu tamanho e adiciona o cabeçalho de 4 bytes.

A função `decodificar_mensagem()` transforma os bytes recebidos em texto UTF-8 e, em seguida, reconstrói o objeto JSON.

A função `extrair_mensagens()` verifica o cabeçalho, identifica o tamanho esperado e extrai as mensagens completas do buffer. Caso uma mensagem ainda esteja incompleta, os dados restantes são preservados para a próxima leitura.

### 7. Handshake, autenticação e autorização

O estabelecimento da comunicação entre controlador e agente ocorre por meio de TCP e TLS, seguido das etapas de autenticação e autorização local.

O processo funciona da seguinte forma:

1. O agente é iniciado manualmente e aguarda conexões.
2. O controlador estabelece uma conexão TCP com o agente.
3. A conexão é protegida por TLS por meio da função `contexto_tls.wrap_socket()`.
4. Após o estabelecimento do canal seguro, o controlador envia uma mensagem do tipo `AUTENTICACAO`, contendo a chave no campo `conteudo.chave`.
5. O agente compara a chave recebida com a credencial configurada na variável de ambiente `CHAVE_AUTENTICACAO`, utilizando a função `hmac.compare_digest()`.
6. Se a chave estiver correta, o agente verifica se já existe outro controlador conectado. O sistema permite apenas um controlador conectado por vez.
7. Em seguida, o agente solicita autorização local por meio da interface de autorização. A sessão somente pode prosseguir após a aprovação.
8. Com a autenticação e a autorização concluídas, o controlador pode enviar as operações disponibilizadas pelo agente.
9. Se a chave estiver incorreta, já existir outro controlador conectado ou a autorização local não for concedida, a sessão não é liberada.

### 8. Segurança e tratamento de falhas

A comunicação utiliza TLS para proteger os dados transmitidos e autenticação para impedir que solicitações não autorizadas sejam executadas.

As operações disponíveis são limitadas pelas funcionalidades implementadas no agente. A execução de comandos do sistema operacional utiliza uma lista de opções previamente autorizadas.

O acesso aos arquivos é restrito à pasta compartilhada definida pelo projeto.

O protocolo também considera a possibilidade de recebimento parcial de dados, preservando mensagens incompletas no buffer até que todos os bytes necessários sejam recebidos.

As conexões e operações são registradas nos arquivos de log do agente.

### 9. Considerações finais

O protocolo padroniza a comunicação entre controlador e agente, permitindo o envio de solicitações e o recebimento de resultados de forma estruturada.

A utilização de TCP, TLS, mensagens JSON e enquadramento por tamanho permite organizar a troca de dados, proteger a comunicação e tratar corretamente o recebimento de mensagens pela rede.