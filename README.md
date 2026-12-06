# Trabalho Final — Ferramenta de Administração Remota via Sockets

## 1. Descrição

Este projeto consiste em uma ferramenta de administração remota desenvolvida em Python, utilizando sockets TCP/IP para estabelecer a comunicação entre um computador controlador e um agente executado em outra máquina.

A aplicação permite realizar consultas ao sistema operacional, visualizar processos, monitorar recursos, transferir arquivos e executar operações de entrada em uma sessão visível e autorizada.

## 2. Tecnologias utilizadas

- Python
- Sockets TCP/IP
- JSON para estruturação das mensagens
- TLS para proteção da comunicação
- Threads e sincronização
- VirtualBox
- Windows e Ubuntu

## 3. Organização do projeto

- `controlador/`: interface e envio das solicitações.
- `agente/`: servidor responsável por receber e executar as operações autorizadas.
- `protocolo/`: criação e interpretação das mensagens trocadas entre as aplicações.
- `logs/`: registros de eventos do agente.
- `arquivos_compartilhados/`: diretório autorizado para operações com arquivos.

## 4. Requisitos

- Python instalado nas duas máquinas.
- Git, caso seja necessário clonar o repositório.
- Dependências listadas em `requirements.txt`.
- Conectividade entre o controlador e o agente pela rede local.

## 5. Instalação

Clone o repositório:

```bash
git clone URL_DO_REPOSITORIO
cd Trabalho_Sockets
```

Crie e ative um ambiente virtual.

No Windows:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

No Ubuntu:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Instale as dependências:

```bash
python -m pip install -r requirements.txt
```

Configure as variáveis de ambiente conforme o arquivo `.env.example`. Utilize credenciais próprias para o ambiente de teste.

## 6. Execução

### Agente — Ubuntu

Na máquina autorizada que executará o agente:

```bash
python -m agente.indicador
```

O agente deve ser iniciado manualmente. Durante a sessão, o indicador visual permanece ativo.

### Controlador — Windows

Na máquina que executará o controlador:

```powershell
python -m controlador.cliente
```

Informe o endereço do agente conforme a configuração da rede local.

## 7. Segurança e utilização

A aplicação deve ser utilizada somente em máquinas próprias ou com autorização explícita, em ambiente controlado.

O projeto utiliza autenticação e comunicação protegida por TLS. O agente apresenta um indicador visual durante a sessão, registra conexões e comandos e permite o encerramento local.

A execução de comandos é limitada a opções previamente autorizadas, e as operações com arquivos ficam restritas ao diretório definido pelo projeto.

## 8. Testes

Foram realizados testes de conexão, autenticação, troca de mensagens, consultas ao sistema, listagem de processos, monitoramento de CPU e memória, transferência de arquivos com verificação SHA-256 e operações de entrada.

O movimento do ponteiro não foi validado visualmente e, portanto, não é apresentado como funcionalidade comprovada.