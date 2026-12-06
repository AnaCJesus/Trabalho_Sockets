
import socket
import ssl
import os
import time
import hashlib
import struct

from protocolo.mensagens import (
    IDENTIFICACAO,
    COMANDO,
    RESPOSTA,
    ERRO,
    AUTENTICACAO,
    criar_mensagem,
    codificar_mensagem,
    extrair_mensagens
)
def carregar_configuracoes():

    with open(".env", "r", encoding="utf-8") as arquivo:
        for linha in arquivo:
            linha = linha.strip()

            if linha and not linha.startswith("#"):
                chave, valor = linha.split("=", 1)
                os.environ[chave] = valor
carregar_configuracoes()

CHAVE_AUTENTICACAO = os.getenv("CHAVE_AUTENTICACAO")

if CHAVE_AUTENTICACAO:
    print("Credencial carregada com sucesso!")
else:
    print("ERRO: credencial não encontrada!")
HOST = "192.168.56.101"
PORT = 5000


def enviar_e_receber(cliente, mensagem, buffer):

    cliente.sendall(codificar_mensagem(mensagem))

    while True:

        dados = cliente.recv(4096)

        if not dados:
            raise ConnectionError("O servidor encerrou a conexão.")

        buffer += dados

        respostas, buffer = extrair_mensagens(buffer)

        if respostas:
            return respostas, buffer

def receber_bytes(cliente, quantidade, buffer=b""):

    dados_recebidos = bytearray()

    if buffer:
        quantidade_buffer = min(quantidade, len(buffer))

        dados_recebidos.extend(buffer[:quantidade_buffer])
        buffer = buffer[quantidade_buffer:]

    while len(dados_recebidos) < quantidade:

        restante = quantidade - len(dados_recebidos)

        bloco = cliente.recv(min(65536, restante))

        if not bloco:
            raise ConnectionError(
                "Conexao interrompida durante a transferencia."
            )

        dados_recebidos.extend(bloco)

    return bytes(dados_recebidos), buffer

def calcular_hash_arquivo(caminho):

    hash_arquivo = hashlib.sha256()

    with open(caminho, "rb") as arquivo:

        while True:

            bloco = arquivo.read(65536)

            if not bloco:
                break

            hash_arquivo.update(bloco)

    return hash_arquivo.hexdigest()

def preparar_upload(caminho_arquivo):

    caminho_arquivo = os.path.abspath(caminho_arquivo)

    if not os.path.isfile(caminho_arquivo):
        raise ValueError("Arquivo nao encontrado.")

    nome_arquivo = os.path.basename(caminho_arquivo)
    tamanho = os.path.getsize(caminho_arquivo)
    sha256 = calcular_hash_arquivo(caminho_arquivo)

    return {
        "nome": nome_arquivo,
        "tamanho": tamanho,
        "sha256": sha256,
        "caminho_local": caminho_arquivo
    }

def solicitar_preparacao_upload(cliente, buffer, caminho_arquivo, destino):

    try:
        arquivo = preparar_upload(caminho_arquivo)

    except (ValueError, OSError) as erro:
        print("Erro:", erro)
        return buffer

    mensagem = criar_mensagem(
        COMANDO,
        "WINDOWS",
        {
            "acao": "PREPARAR_UPLOAD",
            "parametros": {
                "caminho": destino,
                "tamanho": arquivo["tamanho"],
                "sha256": arquivo["sha256"]
            }
        }
    )

    respostas, buffer = enviar_e_receber(
        cliente,
        mensagem,
        buffer
    )

    resposta = respostas[0]["conteudo"]

    if resposta.get("status") != "OK":
        print("Erro:", resposta.get("mensagem"))
        return buffer

    print("\n===== ARQUIVO PREPARADO PARA UPLOAD =====")
    print("Nome:", arquivo["nome"])
    print("Tamanho:", arquivo["tamanho"], "bytes")
    print("SHA-256:", arquivo["sha256"])

    confirmacao = criar_mensagem(
        COMANDO,
        "WINDOWS",
        {
            "acao": "CONFIRMAR_UPLOAD",
            "parametros": {
                "caminho": destino,
                "tamanho": arquivo["tamanho"],
                "sha256": arquivo["sha256"]
            }
        }
    )

    cliente.sendall(codificar_mensagem(confirmacao))

    respostas, buffer = receber_resposta_upload(
        cliente,
        buffer
    )

    resposta = respostas[0]["conteudo"]

    if resposta.get("status") != "OK":
        print("Erro:", resposta.get("mensagem"))
        return buffer

    print("\nUbuntu pronto para receber o arquivo.")

    enviar_arquivo(cliente, arquivo["caminho_local"])

    respostas, buffer = receber_resposta_upload(cliente, buffer)

    resultado = respostas[0]["conteudo"]

    print("\nResultado:", resultado.get("mensagem"))

    if resultado.get("status") == "OK":
        print("SHA-256 confirmado:", resultado.get("sha256"))

    return buffer






def enviar_arquivo(cliente, caminho_arquivo):

    with open(caminho_arquivo, "rb") as arquivo:

        while True:

            bloco = arquivo.read(65536)

            if not bloco:
                break

            cliente.sendall(bloco)

def receber_resposta_upload(cliente, buffer):

    while True:

        dados = cliente.recv(4096)

        if not dados:
            raise ConnectionError(
                "Conexao encerrada durante a confirmacao do upload."
            )

        buffer += dados

        respostas, buffer = extrair_mensagens(buffer)

        if respostas:
            return respostas, buffer

def salvar_arquivo_recebido(cliente,nome_arquivo,tamanho,hash_esperado,buffer=b""):

    pasta_downloads = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "downloads"
    )

    os.makedirs(pasta_downloads, exist_ok=True)

    nome_arquivo = os.path.basename(nome_arquivo)

    if not nome_arquivo:
        raise ValueError("Nome de arquivo invalido.")

    if nome_arquivo in (".", "..") or "/" in nome_arquivo or "\\" in nome_arquivo:
        raise ValueError("Nome de arquivo invalido.")
    caminho_arquivo = os.path.join(
        pasta_downloads,
        nome_arquivo
    )

    hash_calculado = hashlib.sha256()
    restante = tamanho
    arquivo_criado = False

    try:
        with open(caminho_arquivo, "xb") as arquivo:

            arquivo_criado = True

            while restante > 0:

                quantidade = min(65536, restante)

                bloco, buffer = receber_bytes(
                    cliente,
                    quantidade,
                    buffer
                )

                arquivo.write(bloco)
                hash_calculado.update(bloco)

                restante -= len(bloco)

        hash_final = hash_calculado.hexdigest()

        if hash_final != hash_esperado:
            os.remove(caminho_arquivo)

            raise ValueError(
                "Falha na verificacao SHA-256. Arquivo removido."
            )

        print("\nArquivo recebido com sucesso!")
        print("Local:", caminho_arquivo)
        print("SHA-256:", hash_final)

        return buffer

    except Exception:
        if arquivo_criado and os.path.exists(caminho_arquivo):
            os.remove(caminho_arquivo)

        raise

def exibir_processos(conteudo):

    processos = conteudo.get("processos", [])

    print("\n===== PROCESSOS DO UBUNTU =====")
    print(f"{'PID':<10} {'NOME'}")
    print("-" * 35)

    for processo in processos:
        print(
            f"{processo['pid']:<10} "
            f"{processo['nome']}"
        )

    print("-" * 35)
    print(f"Total de processos: {len(processos)}")

def exibir_detalhes_processo(conteudo):

    processo = conteudo.get("processo", {})

    print("\n===== DETALHES DO PROCESSO =====")
    print(f"PID:               {processo.get('pid')}")
    print(f"Nome:              {processo.get('nome')}")
    print(f"Estado:            {processo.get('estado')}")
    print(f"Tempo de execução: {processo.get('tempo_execucao')}")
    print("=" * 35)

def monitorar_sistema(cliente, buffer):

    print("\n===== MONITORAMENTO CONTÍNUO =====")
    print("Atualização a cada 2 segundos")
    print("Pressione Ctrl+C para interromper")

    try:

        while True:

            # Consultar CPU
            mensagem_cpu = criar_mensagem(
                COMANDO,
                "WINDOWS",
                {"acao": "USO_CPU"}
            )

            respostas_cpu, buffer = enviar_e_receber(
                cliente,
                mensagem_cpu,
                buffer
            )

            # Consultar RAM
            mensagem_ram = criar_mensagem(
                COMANDO,
                "WINDOWS",
                {"acao": "USO_RAM"}
            )

            respostas_ram, buffer = enviar_e_receber(
                cliente,
                mensagem_ram,
                buffer
            )

            conteudo_cpu = respostas_cpu[0].get("conteudo", {})
            conteudo_ram = respostas_ram[0].get("conteudo", {})

            print("\n===== MONITORAMENTO DO UBUNTU =====")

            if respostas_cpu[0].get("tipo") == ERRO:
                print("Erro na consulta da CPU:", conteudo_cpu)
            else:
                print(
                    f"CPU: {conteudo_cpu.get('cpu_percentual')}%"
                )

            if respostas_ram[0].get("tipo") == ERRO:
                print("Erro na consulta da RAM:", conteudo_ram)
            else:
                total = conteudo_ram.get("ram_total", 0)
                disponivel = conteudo_ram.get("ram_disponivel", 0)

                print(f"RAM total: {total / (1024 ** 3):.2f} GB")
                print(f"RAM disponível: {disponivel / (1024 ** 3):.2f} GB")
                print(f"RAM utilizada: {conteudo_ram.get('ram_percentual')}%")

            print("Horário:", time.strftime("%H:%M:%S"))
            print("=" * 36)

            time.sleep(2)

    except KeyboardInterrupt:
        print("\nMonitoramento interrompido pelo usuário.")

    return buffer

def navegar_arquivos(cliente, buffer):
    caminho_atual = ""

    while True:
        mensagem = criar_mensagem(
            COMANDO,
            "WINDOWS",
            {
                "acao": "LISTAR_DIRETORIO",
                "parametros": {
                    "caminho": caminho_atual
                }
            }
        )

        respostas, buffer = enviar_e_receber(
            cliente, mensagem, buffer
        )

        conteudo = respostas[0].get("conteudo", {})

        if conteudo.get("status") != "OK":
            print("Erro:", conteudo.get("mensagem"))
            return buffer

        print("\n===== ARQUIVOS DO AGENTE =====")
        print("Diretorio:", conteudo.get("caminho", "."))

        for item in conteudo.get("itens", []):
            if item["tipo"] == "diretorio":
                print("[DIR] ", item["nome"])
            else:
                print("[ARQ] ", item["nome"], "-", item["tamanho"], "bytes")

        print("\nDigite o nome de uma pasta para acessa-la.")
        print(".. - Voltar para a pasta anterior")
        print("0 - Sair da navegacao")

        escolha = input("Escolha: ")

        if escolha == "0":
            return buffer

        elif escolha == "..":
            partes = caminho_atual.split("/")
            caminho_atual = "/".join(partes[:-1])

        else:
            item_encontrado = next(
                (
                    item for item in conteudo.get("itens", [])
                    if item["nome"] == escolha
                ),
                None
            )

            if item_encontrado:

                if item_encontrado["tipo"] == "diretorio":

                    if caminho_atual:
                        caminho_atual += "/" + escolha
                    else:
                        caminho_atual = escolha

                elif item_encontrado["tipo"] == "arquivo":

                    if caminho_atual:
                        caminho_arquivo = caminho_atual + "/" + escolha
                    else:
                        caminho_arquivo = escolha

                    buffer = solicitar_preparacao_download(
                        cliente,
                        buffer,
                        caminho_arquivo
                    )

            else:
                print("Arquivo ou pasta nao encontrado.")


def solicitar_preparacao_download(cliente, buffer, caminho):

    mensagem = criar_mensagem(
        COMANDO,
        "WINDOWS",
        {
            "acao": "PREPARAR_DOWNLOAD",
            "parametros": {
                "caminho": caminho
            }
        }
    )

    respostas, buffer = enviar_e_receber(
        cliente,
        mensagem,
        buffer
    )

    resposta = respostas[0]["conteudo"]

    if resposta.get("status") != "OK":
        print("Erro:", resposta.get("mensagem"))
        return buffer

    print("\n===== ARQUIVO PREPARADO PARA DOWNLOAD =====")
    print("Nome:", resposta["nome"])
    print("Tamanho:", resposta["tamanho"], "bytes")
    print("SHA-256:", resposta["sha256"])

    confirmacao = criar_mensagem(
        COMANDO,
        "WINDOWS",
        {
            "acao": "CONFIRMAR_DOWNLOAD",
            "parametros": {
                "caminho": caminho,
                "tamanho": resposta["tamanho"]
            }
        }
    )

    cliente.sendall(codificar_mensagem(confirmacao))

    try:
        buffer = salvar_arquivo_recebido(
            cliente,
            resposta["nome"],
            resposta["tamanho"],
            resposta["sha256"],
            buffer
        )

    except Exception as erro:
        print("Erro durante o download:", erro)

    return buffer


def exibir_menu():

    print("\n========== ADMINISTRADOR REMOTO ==========")
    print("1 - Identificar agente")
    print("2 - Verificar se o agente está ativo")
    print("3 - Consultar informações do sistema")
    print("4 - Consultar tempo de atividade")
    print("5 - Listar processos")
    print("6 - Consultar detalhes de um processo")
    print("7 - Consultar uso da CPU")
    print("8 - Consultar uso da memória RAM")
    print("9 - Monitoramento contínuo de CPU e RAM")
    print("10 - Listar arquivos do agente")
    print("11 - Baixar arquivo do agente")
    print("12 - Enviar arquivo para o agente")
    print("13 - Mover mouse")
    print("14 - Clique esquerdo")
    print("15 - Clique direito")
    print("16 - Teclado")
    print("17 - Clique do botão do meio")
    print("18 - Rolagem do mouse")
    print("19 - Combinação de teclas")
    print("20 - Digitar texto")
    print("21 - Executar comando autorizado")
    print("0 - Encerrar conexão")
    print("==========================================")

    opcao = input("Escolha uma opção: ")

    return opcao



def iniciar_cliente():

    cliente = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    contexto_tls = ssl.create_default_context(
        ssl.Purpose.SERVER_AUTH,
        cafile="certificados/servidor.crt"
    )
    try:
        cliente.connect((HOST, PORT))
        cliente = contexto_tls.wrap_socket(
            cliente,
            server_hostname=HOST
        )
        print("Conectado ao servidor com TLS")



        buffer = b""


        mensagem_autenticacao = criar_mensagem(
            AUTENTICACAO,
            "WINDOWS",
            {
                "chave": CHAVE_AUTENTICACAO
            }
        )

        respostas, buffer = enviar_e_receber(
            cliente,
            mensagem_autenticacao,
            buffer
        )

        if respostas[0].get("tipo") == ERRO or respostas[0].get("conteudo", {}).get("status") != "OK":
            conteudo_erro = respostas[0].get("conteudo", {})
            mensagem_erro = conteudo_erro.get(
                "mensagem",
                "Autenticacao recusada."
            )

            print(mensagem_erro)
            print("Encerrando conexao.")
            return

        print("Autenticacao realizada com sucesso!")

        while True:

            opcao = exibir_menu()

            if opcao == "0":
                print("Encerrando conexão...")
                break

            elif opcao == "1":
                mensagem = criar_mensagem(
                    IDENTIFICACAO,
                    "WINDOWS",
                    {"nome": "Nitro"}
                )

            elif opcao == "2":
                mensagem = criar_mensagem(
                    COMANDO,
                    "WINDOWS",
                    {"acao": "PING"}
                )

            elif opcao == "3":
                mensagem = criar_mensagem(
                    COMANDO,
                    "WINDOWS",
                    {"acao": "INFORMACOES_SISTEMA"}
                )

            elif opcao == "4":
                mensagem = criar_mensagem(
                    COMANDO,
                    "WINDOWS",
                    {"acao": "TEMPO_ATIVIDADE"}
                )

            elif opcao == "5":
                mensagem = criar_mensagem(
                    COMANDO,
                    "WINDOWS",
                    {"acao": "LISTAR_PROCESSOS"}
                )

            elif opcao == "6":

                try:
                    pid = int(input("Digite o PID do processo: "))

                except ValueError:
                    print("Erro: digite um PID numerico.")
                    continue

                mensagem = criar_mensagem(
                    COMANDO,
                    "WINDOWS",
                    {
                        "acao": "DETALHAR_PROCESSO",
                        "parametros": {
                            "pid": pid
                        }
                    }
                )

            elif opcao == "7":

                mensagem = criar_mensagem(
                    COMANDO,
                    "WINDOWS",
                    {"acao": "USO_CPU"}
                )

            elif opcao == "8":

                mensagem = criar_mensagem(
                    COMANDO,
                    "WINDOWS",
                    {"acao": "USO_RAM"}
                )

            elif opcao == "9":

                buffer = monitorar_sistema(cliente, buffer)

                continue

            elif opcao == "10":

                buffer = navegar_arquivos(cliente, buffer)

                continue

            elif opcao == "11":

                caminho = input(
                    "Digite o caminho do arquivo no Ubuntu: "
                )

                buffer = solicitar_preparacao_download(
                    cliente,
                    buffer,
                    caminho
                )

                continue

            elif opcao == "12":

                caminho_arquivo = input(
                    "Digite o caminho do arquivo no Windows: "
                )

                destino = input(
                    "Digite o nome/caminho de destino no Ubuntu: "
                )

                buffer = solicitar_preparacao_upload(
                    cliente,
                    buffer,
                    caminho_arquivo,
                    destino
                )

                continue


            elif opcao == "13":

                try:
                    dx = float(input("Deslocamento horizontal (ex.: 20 ou -20): "))
                    dy = float(input("Deslocamento vertical (ex.: 20 ou -20): "))

                except ValueError:
                    print("Digite valores numericos validos.")
                    continue

                mensagem = criar_mensagem(
                    COMANDO,
                    "WINDOWS",
                    {
                        "acao": "MOVER_MOUSE",
                        "parametros": {
                            "dx": dx,
                            "dy": dy
                        }
                    }
                )

            elif opcao == "14":

                mensagem = criar_mensagem(
                    COMANDO,
                    "WINDOWS",
                    {
                        "acao": "CLICAR_MOUSE"
                    }
                )

            elif opcao == "15":

                mensagem = criar_mensagem(
                    COMANDO,
                    "WINDOWS",
                    {
                        "acao": "CLICAR_MOUSE_DIREITO"
                    }
                )

            elif opcao == "16":

                try:
                    codigo = int(input(
                        "Codigo Linux da tecla (A=30, B=48, C=46, Enter=28, Espaco=57): "
                    ))

                except ValueError:
                    print("Digite um codigo numerico valido.")
                    continue

                if codigo < 1 or codigo > 255:
                    print("Codigo fora do intervalo permitido.")
                    continue

                mensagem = criar_mensagem(
                    COMANDO,
                    "WINDOWS",
                    {
                        "acao": "PRESSIONAR_TECLA",
                        "parametros": {
                            "codigo": codigo
                        }
                    }
                )


            elif opcao == "17":

                mensagem = criar_mensagem(
                    COMANDO,
                    "WINDOWS",
                    {
                        "acao": "CLICAR_MOUSE_MEIO"
                    }
                )

            elif opcao == "18":

                try:
                    dx = float(input("Rolagem horizontal: "))
                    dy = float(input("Rolagem vertical: "))

                except ValueError:
                    print("Digite valores numericos validos.")
                    continue

                mensagem = criar_mensagem(
                    COMANDO,
                    "WINDOWS",
                    {
                        "acao": "ROLAR_MOUSE",
                        "parametros": {
                            "dx": dx,
                            "dy": dy
                        }
                    }
                )


            elif opcao == "19":

                entrada = input(
                    "Digite os codigos separados por virgula (ex.: 29,46 para Ctrl+C): "
                )

                try:
                    codigos = [
                        int(codigo.strip())
                        for codigo in entrada.split(",")
                    ]

                except ValueError:
                    print("Digite apenas codigos numericos separados por virgula.")
                    continue

                if (
                    len(codigos) < 2
                    or len(codigos) > 5
                    or any(codigo < 1 or codigo > 255 for codigo in codigos)
                    or len(set(codigos)) != len(codigos)
                ):
                    print("Combinacao invalida.")
                    continue

                mensagem = criar_mensagem(
                    COMANDO,
                    "WINDOWS",
                    {
                        "acao": "PRESSIONAR_COMBINACAO",
                        "parametros": {
                            "codigos": codigos
                        }
                    }
                )


            elif opcao == "20":

                texto = input("Digite o texto que deseja enviar: ")

                if len(texto) > 500:
                    print("O texto deve ter no maximo 500 caracteres.")
                    continue

                mensagem = criar_mensagem(
                    COMANDO,
                    "WINDOWS",
                    {
                        "acao": "DIGITAR_TEXTO",
                        "parametros": {
                            "texto": texto
                        }
                    }
                )

            elif opcao == "21":

                print("\nComandos autorizados:")
                print("1 - Consultar data e hora")
                print("2 - Consultar nome do computador")
                print("3 - Consultar usuario atual")

                escolha_comando = input("Escolha o comando: ")

                comandos_autorizados = {
                    "1": "date",
                    "2": "hostname",
                    "3": "whoami"
                }

                if escolha_comando not in comandos_autorizados:
                    print("Comando nao autorizado.")
                    continue

                mensagem = criar_mensagem(
                    COMANDO,
                    "WINDOWS",
                    {
                        "acao": "EXECUTAR_COMANDO",
                        "parametros": {
                            "comando": escolha_comando
                        }
                    }
                )


            else:
                print("Opcao invalida. Tente novamente.")
                continue

            respostas, buffer = enviar_e_receber(
                cliente,
                mensagem,
               buffer
            )

            for resposta in respostas:

                tipo = resposta.get("tipo")
                conteudo = resposta.get("conteudo", {})

                if tipo == ERRO:
                    print(f"\nErro: {conteudo.get('mensagem', 'Erro desconhecido')}")

                elif opcao == "5":
                    exibir_processos(conteudo)

                elif opcao == "6":
                    exibir_detalhes_processo(conteudo)

                elif opcao == "7":
                    print("\n===== USO DA CPU =====")
                    print(f"Utilização: {conteudo.get('cpu_percentual')}%")
                    print("======================")

                elif opcao == "8":

                    print("\n===== USO DA MEMÓRIA RAM =====")

                    total = conteudo.get("ram_total", 0)
                    disponivel = conteudo.get("ram_disponivel", 0)
                    percentual = conteudo.get("ram_percentual", 0)

                    print(f"Memória total: {total / (1024 ** 3):.2f} GB")
                    print(f"Memória disponível: {disponivel / (1024 ** 3):.2f} GB")
                    print(f"Utilização: {percentual}%")

                    print("==============================")

                else:
                     print("\nResposta do Ubuntu:")
                     print(conteudo)





    except ConnectionRefusedError:
        print("Não foi possível conectar ao servidor.")

    except (ConnectionError, OSError) as erro:
        print("Erro na comunicação:", erro)

    finally:
        cliente.close()
        print("Conexão encerrada.")


if __name__ == "__main__":
    iniciar_cliente()
