import re
import socket
import ssl
import os
import select
import hmac
import hashlib
import logging
import platform
import getpass
from pathlib import Path
PASTA_BASE_ARQUIVOS = (
    Path.home() / "Trabalho_Sockets" / "arquivos_compartilhados"
).resolve()
PASTA_LOGS = (
    Path.home() / "Trabalho_Sockets" / "logs"
).resolve()

PASTA_LOGS.mkdir(parents=True, exist_ok=True)

ARQUIVO_LOG = PASTA_LOGS / "agente.log"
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
from agente.controle_entrada import (
    obter_interface_portal,
    criar_sessao_portal,
    selecionar_dispositivos,
    iniciar_sessao_portal,
    conectar_eis,
    inicializar_dispositivos_eis,
    testar_comunicacao_eis,
    fechar_sessao_portal,
    mover_mouse,
    clicar_mouse,
    clicar_mouse_direito,
    clicar_mouse_meio,
    rolar_mouse,
    pressionar_tecla,
    pressionar_combinacao,
    digitar_texto
)

logging.basicConfig(
    filename=ARQUIVO_LOG,
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    encoding="utf-8"
)

logger = logging.getLogger("agente")

import threading
evento_encerramento = threading.Event()
import subprocess

callback_controlador = None


def definir_callback_controlador(callback):
    global callback_controlador
    callback_controlador = callback

callback_autorizacao = None


def definir_callback_autorizacao(callback):
    global callback_autorizacao
    callback_autorizacao = callback

def resolver_caminho_autorizado(caminho_relativo=""):
    if not isinstance(caminho_relativo, str):
        raise ValueError("Caminho invalido.")

    caminho = Path(caminho_relativo)

    if caminho.is_absolute():
        raise PermissionError("Caminho fora da pasta autorizada.")

    destino = (PASTA_BASE_ARQUIVOS / caminho).resolve()

    try:
        destino.relative_to(PASTA_BASE_ARQUIVOS)
    except ValueError:
        raise PermissionError("Caminho fora da pasta autorizada.")

    return destino

def calcular_hash_arquivo(caminho):
    hash_arquivo = hashlib.sha256()

    with open(caminho, "rb") as arquivo:
        while True:
            bloco = arquivo.read(65536)

            if not bloco:
                break

            hash_arquivo.update(bloco)

    return hash_arquivo.hexdigest()

def preparar_download(caminho_relativo):

    try:
        caminho = resolver_caminho_autorizado(caminho_relativo)

        if not caminho.exists():
            return {
                "status": "ERRO",
                "mensagem": "Arquivo nao encontrado."
            }

        if not caminho.is_file():
            return {
                "status": "ERRO",
                "mensagem": "O caminho informado nao e um arquivo."
            }

        return {
            "status": "OK",
            "nome": caminho.name,
            "tamanho": caminho.stat().st_size,
            "sha256": calcular_hash_arquivo(caminho)
        }

    except (ValueError, PermissionError, OSError) as erro:
        return {
            "status": "ERRO",
            "mensagem": str(erro)
        }

def preparar_upload(caminho_relativo, tamanho, sha256):

    try:
        destino = resolver_caminho_autorizado(caminho_relativo)

        if destino.exists():
            return {
                "status": "ERRO",
                "mensagem": "Ja existe um arquivo com esse nome."
            }

        if destino.is_dir():
            return {
                "status": "ERRO",
                "mensagem": "O destino informado e um diretorio."
            }

        if not isinstance(tamanho, int) or isinstance(tamanho, bool) or tamanho < 0:
            return {
                "status": "ERRO",
                "mensagem": "Tamanho invalido."
            }

        if not isinstance(sha256, str) or len(sha256) != 64:
            return {
                "status": "ERRO",
                "mensagem": "Hash SHA-256 invalido."
            }

        return {
            "status": "OK",
            "mensagem": "Arquivo pronto para receber."
        }

    except (ValueError, PermissionError, OSError) as erro:
        return {
            "status": "ERRO",
            "mensagem": str(erro)
        }

def receber_arquivo(conexao, caminho_relativo, tamanho_esperado, hash_esperado):

    destino = resolver_caminho_autorizado(caminho_relativo)

    if not destino.parent.is_dir():
        raise ValueError("Diretorio de destino nao encontrado.")

    hash_calculado = hashlib.sha256()
    restante = tamanho_esperado
    arquivo_criado = False

    try:
        with open(destino, "xb") as arquivo:

            arquivo_criado = True

            while restante > 0:

                quantidade = min(65536, restante)
                bloco = conexao.recv(quantidade)

                if not bloco:
                    raise ConnectionError(
                        "Conexao interrompida durante o upload."
                    )

                arquivo.write(bloco)
                hash_calculado.update(bloco)

                restante -= len(bloco)

        hash_final = hash_calculado.hexdigest()

        if hash_final != hash_esperado:
            raise ValueError("Falha na verificacao SHA-256.")

        return {
            "status": "OK",
            "mensagem": "Arquivo recebido com sucesso.",
            "sha256": hash_final
        }

    except Exception:
        if arquivo_criado and destino.exists():
            destino.unlink()

        raise

def enviar_arquivo(conexao, caminho_relativo, tamanho_esperado):

    try:
        caminho = resolver_caminho_autorizado(caminho_relativo)

        if not caminho.is_file():
            raise ValueError("Arquivo nao encontrado.")

        if caminho.stat().st_size != tamanho_esperado:
            raise ValueError("O arquivo foi alterado antes da transferencia.")

        with open(caminho, "rb") as arquivo:

            while True:
                bloco = arquivo.read(65536)

                if not bloco:
                    break

                conexao.sendall(bloco)

    except (ValueError, PermissionError, OSError) as erro:
        print("Erro ao enviar arquivo:", erro)
        raise

def listar_diretorio(caminho_relativo=""):
    try:
        diretorio = resolver_caminho_autorizado(caminho_relativo)

        if not diretorio.exists():
            return {
                "status": "ERRO",
                "mensagem": "Diretorio nao encontrado."
            }

        if not diretorio.is_dir():
            return {
                "status": "ERRO",
                "mensagem": "O caminho informado nao e um diretorio."
            }

        itens = []

        for item in sorted(diretorio.iterdir()):
            destino = item.resolve()

            try:
                destino.relative_to(PASTA_BASE_ARQUIVOS)
            except ValueError:
                continue

            if destino.is_dir():
                tipo = "diretorio"
            elif destino.is_file():
                tipo = "arquivo"
            else:
                continue

            itens.append({
                "nome": item.name,
                "tipo": tipo,
                "tamanho": destino.stat().st_size if tipo == "arquivo" else 0
            })

        return {
            "status": "OK",
            "caminho": str(diretorio.relative_to(PASTA_BASE_ARQUIVOS)),
            "itens": itens
        }

    except (ValueError, PermissionError, OSError) as erro:
        return {
            "status": "ERRO",
            "mensagem": str(erro)
        }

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
     print("credencial carregada com sucesso!")
else:
    print("ERRO: credencial não encontrada!")

HOST = "0.0.0.0"
PORT = 5000
contador_conexoes = 0
controlador_conectado = False
conexao_controlador = None
lock = threading.Lock()

def executar_operacao(acao, parametros=None, interface_portal=None,sessao_portal=None, dispositivos_eis = None):


    if acao == "MOVER_MOUSE":

        if not isinstance(parametros, dict):
            return {
                "status": "ERRO",
                "mensagem": "Parametros invalidos."
            }

        dx = parametros.get("dx")
        dy = parametros.get("dy")

        if (
            isinstance(dx, bool) or not isinstance(dx, (int, float))
            or isinstance(dy, bool) or not isinstance(dy, (int, float))
            or abs(dx) > 500 or abs(dy) > 500
        ):
            return {
                "status": "ERRO",
                "mensagem": "Movimento do mouse invalido."
            }

        if (dispositivos_eis is None or dispositivos_eis.get("mouse") is None):
            return {
                "status": "ERRO",
                "mensagem": "Dispositivo de mouse nao disponivel."
            }

        try:
            mover_mouse(
                dispositivos_eis["mouse"],
                dx,
                dy
            )

            return {
                "status": "OK",
                "mensagem": "Mouse movimentado."
            }

        except Exception as erro:
            return {
                "status": "ERRO",
                "mensagem": str(erro)
            }


    if acao == "CLICAR_MOUSE":


        if (dispositivos_eis is None or dispositivos_eis.get("mouse") is None):
            return {
                "status": "ERRO",
                "mensagem": "Dispositivo de mouse nao disponivel."
            }

        try:
            clicar_mouse(dispositivos_eis["mouse"])

            return {
                "status": "OK",
                "mensagem": "Clique esquerdo executado."
            }

        except Exception as erro:
            return {
                "status": "ERRO",
                "mensagem": str(erro)
            }


    if acao == "CLICAR_MOUSE_DIREITO":

        if (dispositivos_eis is None or dispositivos_eis.get("mouse") is None):
            return {
                "status": "ERRO",
                "mensagem": "Dispositivo de mouse nao disponivel."
            }

        try:
           clicar_mouse_direito(
               dispositivos_eis["mouse"]
           )

           return {
               "status": "OK",
               "mensagem": "Clique direito executado."
           }

        except Exception as erro:
            return {
                "status": "ERRO",
                "mensagem": str(erro)
            }



    if acao == "CLICAR_MOUSE_MEIO":

        if dispositivos_eis is None or dispositivos_eis.get("mouse") is None:
            return {
                "status": "ERRO",
                "mensagem": "Dispositivo de mouse nao disponivel."
            }

        try:
            clicar_mouse_meio(dispositivos_eis["mouse"])

            return {
                "status": "OK",
                "mensagem": "Clique do meio executado."
            }

        except Exception as erro:
            return {
                "status": "ERRO",
                "mensagem": str(erro)
            }

    if acao == "ROLAR_MOUSE":

        if not isinstance(parametros, dict):
            return {
                "status": "ERRO",
                "mensagem": "Parametros invalidos."
            }

        dx = parametros.get("dx", 0)
        dy = parametros.get("dy", 0)

        if (
            isinstance(dx, bool) or not isinstance(dx, (int, float))
            or isinstance(dy, bool) or not isinstance(dy, (int, float))
            or abs(dx) > 1000 or abs(dy) > 1000
        ):
            return {
                "status": "ERRO",
                "mensagem": "Valores de rolagem invalidos."
            }

        if dispositivos_eis is None or dispositivos_eis.get("mouse") is None:
            return {
                "status": "ERRO",
                "mensagem": "Dispositivo de mouse nao disponivel."
            }

        try:
            rolar_mouse(dispositivos_eis["mouse"], dx, dy)

            return {
                "status": "OK",
                "mensagem": "Rolagem executada."
            }

        except Exception as erro:
            return {
                "status": "ERRO",
                "mensagem": str(erro)
            }




    if acao == "PRESSIONAR_TECLA":

        if not isinstance(parametros, dict):
            return {
                "status": "ERRO",
                "mensagem": "Parametros invalidos."
            }

        codigo = parametros.get("codigo")

        if (
            isinstance(codigo, bool)
            or not isinstance(codigo, int)
            or codigo < 1
            or codigo > 255
        ):
            return {
                "status": "ERRO",
                "mensagem": "Codigo de tecla invalido."
            }

        if (
            dispositivos_eis is None
            or dispositivos_eis.get("teclado") is None
        ):
            return {
                "status": "ERRO",
                "mensagem": "Dispositivo de teclado nao disponivel."
            }

        try:
            pressionar_tecla(
                dispositivos_eis["teclado"],
                codigo
            )

            return {
                "status": "OK",
                "mensagem": "Tecla enviada."
            }

        except Exception as erro:
            return {
                "status": "ERRO",
                "mensagem": str(erro)
            }

    if acao == "PRESSIONAR_COMBINACAO":

        if not isinstance(parametros, dict):
            return {
                "status": "ERRO",
                "mensagem": "Parametros invalidos."
            }

        codigos = parametros.get("codigos")

        if (
            not isinstance(codigos, list)
            or not 2 <= len(codigos) <= 5
            or any(
                isinstance(codigo, bool)
                or not isinstance(codigo, int)
                or codigo < 1
                or codigo > 255
                for codigo in codigos
            )
            or len(set(codigos)) != len(codigos)
        ):
            return {
                "status": "ERRO",
                "mensagem": "Combinacao de teclas invalida."
            }

        if (
            dispositivos_eis is None
            or dispositivos_eis.get("teclado") is None
        ):
            return {
                "status": "ERRO",
                "mensagem": "Dispositivo de teclado nao disponivel."
            }

        try:
            pressionar_combinacao(
                dispositivos_eis["teclado"],
                codigos
            )

            return {
                "status": "OK",
                "mensagem": "Combinacao de teclas enviada."
            }

        except Exception as erro:
            return {
                "status": "ERRO",
                "mensagem": str(erro)
            }


    if acao == "DIGITAR_TEXTO":

        if not isinstance(parametros, dict):
            return {
                "status": "ERRO",
                "mensagem": "Parametros invalidos."
            }

        texto = parametros.get("texto")

        if not isinstance(texto, str) or len(texto) > 500:
            return {
                "status": "ERRO",
                "mensagem": "Texto invalido ou muito longo."
            }

        if (
            dispositivos_eis is None
            or dispositivos_eis.get("teclado") is None
        ):
            return {
                "status": "ERRO",
                "mensagem": "Dispositivo de teclado nao disponivel."
            }

        try:
            digitar_texto(
                dispositivos_eis["teclado"],
                texto
            )

            return {
                "status": "OK",
                "mensagem": "Texto enviado."
            }

        except Exception as erro:
            return {
                "status": "ERRO",
                "mensagem": str(erro)
            }


    if acao == "CONFIRMAR_DOWNLOAD":
        return {
            "status": "OK",
            "mensagem": "Pronto para iniciar a transferencia."
        }


    if acao == "PREPARAR_DOWNLOAD":

        if not isinstance(parametros, dict):
            return {
                "status": "ERRO",
                "mensagem": "Parametros invalidos."
            }

        caminho = parametros.get("caminho", "")

        return preparar_download(caminho)

    if acao == "PREPARAR_UPLOAD":

        if not isinstance(parametros, dict):
            return {
                "status": "ERRO",
                "mensagem": "Parametros invalidos."
            }

        caminho = parametros.get("caminho", "")
        tamanho = parametros.get("tamanho")
        sha256 = parametros.get("sha256")

        return preparar_upload(caminho, tamanho, sha256)


    if acao == "LISTAR_DIRETORIO":
        if parametros is None:
            parametros = {}

        caminho = parametros.get("caminho", "")

        return listar_diretorio(caminho)

    if acao == "INFORMACOES_SISTEMA":
        sistema = {
            "sistema_operacional": platform.system(),
            "versao_sistema": platform.release(),
            "usuario": getpass.getuser(),
            "hostname": socket.gethostname(),
            "arquitetura": platform.machine(),
            "processador": subprocess.run(
                ["bash", "-c", "lscpu | grep -m1 'Model name' | cut -d ':' -f2-"],
                capture_output=True,
                text=True,
                timeout=5
            ).stdout.strip()
        }

        resultado_memoria = subprocess.run(
            ["free", "-b"],
            capture_output=True,
            text=True,
            timeout=5
        )

        if resultado_memoria.returncode != 0:
            return {
                "status": "ERRO",
                "mensagem": "Nao foi possivel consultar a memoria RAM"
            }

        linhas_memoria = resultado_memoria.stdout.splitlines()
        linha_memoria = next(
            (linha.split() for linha in linhas_memoria if linha.startswith("Mem:")),
            None
        )

        if not linha_memoria or len(linha_memoria) < 7:
            return {
                "status": "ERRO",
                "mensagem": "Nao foi possivel interpretar a memoria RAM"
            }

        sistema["ram_total"] = int(linha_memoria[1])
        sistema["ram_disponivel"] = int(linha_memoria[6])

        resultado_disco = subprocess.run(
            ["df", "-B1", str(Path.home())],
            capture_output=True,
            text=True,
            timeout=5
        )

        if resultado_disco.returncode != 0:
            return {
                "status": "ERRO",
                "mensagem": "Nao foi possivel consultar o disco"
            }

        partes_disco = resultado_disco.stdout.splitlines()[-1].split()

        if len(partes_disco) < 4:
            return {
                "status": "ERRO",
                "mensagem": "Nao foi possivel interpretar os dados do disco"
            }

        sistema["disco_total"] = int(partes_disco[1])
        sistema["disco_disponivel"] = int(partes_disco[3])

        return {
            "status": "OK",
            "informacoes": sistema
        }


    elif acao == "EXECUTAR_COMANDO":
        comandos_permitidos = {
            "1": ["date"],
            "2": ["hostname"],
            "3": ["whoami"]
        }

        if not isinstance(parametros, dict):
            return {
                "status": "ERRO",
                "mensagem": "Parametros invalidos"
            }

        identificador = parametros.get("comando")

        if identificador not in comandos_permitidos:
            return {
                "status": "ERRO",
                "mensagem": "Comando nao autorizado"
            }

        comando = comandos_permitidos[identificador]


    elif acao == "USO_CPU":
        comando = [
            "bash",
            "-c",
            "top -bn1 | grep '%Cpu' "
        ]
        tipo_operacao = "CPU"

    elif acao == "USO_RAM":
        comando = ["free","-b"]
    elif acao == "TEMPO_ATIVIDADE":
        comando = ["uptime"]
    elif acao == "LISTAR_PROCESSOS":
        comando = ["ps", "-eo", "pid,comm"]
    elif acao == "DETALHAR_PROCESSO":
        pid = parametros.get("pid") if isinstance(parametros, dict) else None
        if isinstance(pid, bool) or not isinstance(pid, int) or pid <=0:
            return {
                "status": "ERRO",
                "mensagem": "PID invalido"
            }
        comando = [
            "ps",
            "-p",str(pid),
            "-o","pid=,stat=,etime=,comm="
        ]

    else:
        return {
            "status": "ERRO",
            "mensagem": "Operacao nao autorizada"
        }

    try:
        resultado = subprocess.run(
            comando,
            capture_output=True,
            text=True,
            timeout=5
        )
        if acao == "DETALHAR_PROCESSO":
            linha = resultado.stdout.strip()
            if resultado.returncode != 0 or not linha:
                return {
                    "status": "ERRO",
                    "mensagem": " Processo nao encontrado"
                }
            partes = linha.split(maxsplit=3)
            if len(partes) != 4:
                return {
                    "status": "ERRO",
                    "mensagem": "Nao foi possivel interpretar os dados"
                }
            return {
                "status": "OK",
                "processo": {
                    "pid": int(partes[0]),
                    "estado": partes[1],
                    "tempo_execucao": partes[2],
                    "nome": partes[3]
                }
            }




        if acao == "LISTAR_PROCESSOS":

           processos = []

           linhas = resultado.stdout.splitlines()

           for linha in linhas[1:]:

               partes = linha.split(maxsplit=1)

               if len(partes) == 2:

                  processos.append({
                      "pid": int(partes[0]),
                      "nome": partes[1]
                  })

           return {
               "status": "OK" if resultado.returncode == 0 else "ERRO",
               "processos": processos,
               "returncode": resultado.returncode
           }


        if acao == "USO_CPU":

            if resultado.returncode != 0:
                return {
                    "status": "ERRO",
                    "mensagem": "Nao foi possivel consultar a CPU"
                }

            correspondencia = re.search(
                r'(\d+(?:[.,]\d+)?)\s*id\b',
                resultado.stdout,
                re.IGNORECASE
            )

            if not correspondencia:
                return {
                    "status": "ERRO",
                    "mensagem": "Nao foi possivel interpretar os dados da CPU"
                }

            percentual_idle = float(
                correspondencia.group(1).replace(",", ".")
            )

            percentual_uso = round(100 - percentual_idle, 2)

            return {
                "status": "OK",
                "cpu_percentual": percentual_uso
            }

        if acao == "USO_RAM":

            if resultado.returncode != 0:
                return {
                    "status": "ERRO",
                    "mensagem": "Nao foi possivel consultar a memoria RAM"
                }

            linhas = resultado.stdout.splitlines()

            linha_memoria = None

            for linha in linhas:
                if linha.startswith("Mem:"):
                    linha_memoria = linha.split()
                    break

            if not linha_memoria or len(linha_memoria) < 7:
                return {
                    "status": "ERRO",
                    "mensagem": "Nao foi possivel interpretar os dados da memoria"
                }

            memoria_total = int(linha_memoria[1])
            memoria_disponivel = int(linha_memoria[6])

            percentual_uso = round(
                ((memoria_total - memoria_disponivel) / memoria_total) * 100,
                2
            )

            return {
                "status": "OK",
                "ram_total": memoria_total,
                "ram_disponivel": memoria_disponivel,
                "ram_percentual": percentual_uso
            }





        return {
            "status": "OK" if resultado.returncode == 0 else "ERRO",
            "stdout": resultado.stdout,
            "stderr": resultado.stderr,
            "returncode": resultado.returncode
        }
    except subprocess.TimeoutExpired:
        return {
            "status": "ERRO",
            "mensagem": "Tempo limite de execucao excedido"
        }

def atender_cliente(conexao, endereco):

    print(f"Cliente conectado: {endereco}")
    logger.info("Nova conexão recebida de %s", endereco[0])
    global contador_conexoes, controlador_conectado, conexao_controlador

    with lock:
        contador_conexoes += 1
        print(f"Conexoes ativas: {contador_conexoes}")

    buffer = b""
    autenticado = False
    sessao_portal = None
    interface_portal = None
    emissor_eis = None
    dispositivos_eis = {}

    conexao.settimeout(0.1)

    try:
        while True:

            try:
                dados = conexao.recv(4096)
            except socket.timeout:
                if emissor_eis is not None:
                    prontos, _, _ = select.select(
                        [emissor_eis.fd], [], [], 0
                    )

                    if prontos:
                        emissor_eis.dispatch()

                        for evento in emissor_eis.events:
                            logger.debug(
                                "Evento EIS recebido: %s",
                                 evento.event_type
                            )

                continue




            # Cliente desconectou
            if not dados:
                print("Cliente desconectado.")
                break

            buffer += dados

            mensagens, buffer = extrair_mensagens(buffer)

            for mensagem in mensagens:


                tipo = mensagem.get("tipo")
                conteudo = mensagem.get("conteudo", {})
                print(
                    f"Mensagem recebida: tipo={tipo}, origem={mensagem.get('origem')}"
                )

                # Autenticacao do cliente
                if tipo == AUTENTICACAO:

                    chave_recebida = conteudo.get("chave", "")

                    if hmac.compare_digest(
                        chave_recebida,
                        CHAVE_AUTENTICACAO or ""
                    ):

                        with lock:
                            if not controlador_conectado:
                                controlador_conectado = True
                                autenticado = True
                                conexao_controlador = conexao

                        if not autenticado:

                            resposta = criar_mensagem(
                                ERRO,
                                "UBUNTU",
                                {
                                    "status": "ERRO",
                                    "mensagem": "Ja existe um controlador conectado."
                                }
                            )

                            conexao.sendall(codificar_mensagem(resposta))
                            return

                        if callback_autorizacao is None or not callback_autorizacao(endereco):

                            with lock:
                                controlador_conectado = False
                                logger.warning(
                                    "Acesso remoto recusado para o controlador %s",
                                    endereco[0]
                                )
                            resposta = criar_mensagem(
                                ERRO,
                                "UBUNTU",
                                {
                                    "status": "ERRO",
                                    "mensagem": "Acesso remoto recusado pelo usuario local."
                                }
                            )

                            conexao.sendall(codificar_mensagem(resposta))
                            return
                        try:


                            interface_portal, versao, dispositivos = obter_interface_portal()
                            sessao_portal = criar_sessao_portal()
                            selecionar_dispositivos(interface_portal, sessao_portal)
                            dados_sessao = iniciar_sessao_portal(interface_portal,sessao_portal)
                            emissor_eis = conectar_eis(interface_portal, sessao_portal)
                            dispositivos_eis = inicializar_dispositivos_eis(emissor_eis)
                            testar_comunicacao_eis(emissor_eis)
                            print("Fluxos disponiveis",dados_sessao.get("streams"))
                            print("Resposta completa do portal:",repr(dados_sessao))


                        except Exception as erro:
                            import traceback
                            traceback.print_exc()
                            print("erro real na autorização:",repr(erro))

                            logger.warning(
                                "Autorização do GNOME Portal recusada ou falhou: %s",
                                erro
                            )

                            if sessao_portal is not None:
                                try:
                                    fechar_sessao_portal(sessao_portal)
                                except Exception:
                                    pass

                            with lock:
                                controlador_conectado = False
                                autenticado = False

                            resposta = criar_mensagem(
                                ERRO,
                                "UBUNTU",
                                {
                                    "status": "ERRO",
                                    "mensagem": "Autorização de teclado e mouse não concedida."
                                }
                            )

                            conexao.sendall(codificar_mensagem(resposta))
                            return


                        if callback_controlador is not None:
                            callback_controlador(endereco)
                        logger.info(
                            "Acesso remoto autorizado para o controlador %s",
                            endereco[0]
                        )


                        resposta = criar_mensagem(
                            RESPOSTA,
                            "UBUNTU",
                            {
                                "status": "OK",
                                "mensagem": "Autenticacao autorizada"
                            }
                        )

                    else:

                        logger.warning(
                            "Falha de autenticação: credencial inválida recebida de %s",
                            endereco[0]
                        )
                        resposta = criar_mensagem(
                            ERRO,
                            "UBUNTU",
                            {
                                "status": "ERRO",
                                "mensagem": "Autenticacao recusada"
                            }
                        )


                        conexao.sendall(codificar_mensagem(resposta))
                        return

                # Bloqueia mensagens antes da autenticacao
                elif not autenticado:

                    resposta = criar_mensagem(
                        ERRO,
                        "UBUNTU",
                        {
                            "status": "ERRO",
                            "mensagem": "Cliente nao autenticado"
                        }
                    )

                # Operacoes permitidas
                else:

                    if tipo == IDENTIFICACAO:

                        nome = conteudo.get("nome", "Desconhecido")

                        resposta = criar_mensagem(
                            RESPOSTA,
                            "UBUNTU",
                            {
                                "status": "OK",
                                "mensagem": f"Agente identificado: {nome}"
                            }
                        )

                    elif tipo == COMANDO:

                        acao = conteudo.get("acao")
                        parametros = conteudo.get("parametros",{})

                        if acao == "EXECUTAR_COMANDO":
                            logger.info(
                                "Comando recebido do controlador %s: %s (comando autorizado: %s)",
                                endereco[0],
                                acao,
                                parametros.get("comando") if isinstance(parametros, dict) else "invalido"
                            )
                        else:
                            logger.info(
                                "Comando recebido do controlador %s: %s",
                                endereco[0],
                                acao
                            )


                        if acao == "PING":

                            resposta = criar_mensagem(
                                RESPOSTA,
                                "UBUNTU",
                                {
                                    "status": "OK",
                                    "mensagem": "Agente ativo"
                                }
                            )


                        elif acao == "CONFIRMAR_DOWNLOAD":

                            caminho = parametros.get("caminho")

                            try:
                                enviar_arquivo(conexao, caminho, parametros.get("tamanho"))

                            except Exception as erro:
                                print("Falha na transferencia do arquivo:", erro)
                                conexao.close()
                                return

                            continue

                        elif acao == "CONFIRMAR_UPLOAD":

                            caminho = parametros.get("caminho")
                            tamanho = parametros.get("tamanho")
                            sha256 = parametros.get("sha256")

                            resposta = criar_mensagem(
                                RESPOSTA,
                                "UBUNTU",
                                {
                                    "status": "OK",
                                    "mensagem": "Pronto para receber o arquivo."
                                }
                            )

                            conexao.sendall(codificar_mensagem(resposta))

                            try:
                                resultado = receber_arquivo(
                                    conexao,
                                    caminho,
                                    tamanho,
                                    sha256
                                )

                                resposta = criar_mensagem(
                                    RESPOSTA,
                                    "UBUNTU",
                                    resultado
                                )

                            except Exception as erro:
                                resposta = criar_mensagem(
                                    ERRO,
                                    "UBUNTU",
                                    {
                                        "status": "ERRO",
                                        "mensagem": str(erro)
                                    }
                                )

                            conexao.sendall(codificar_mensagem(resposta))

                            continue

                        else:

                            resultado = executar_operacao(acao,parametros,interface_portal,sessao_portal, dispositivos_eis)
                            if emissor_eis is not None:
                                emissor_eis.dispatch()
                                for evento in emissor_eis.events:
                                    logger.debug(
                                        "Evento EIS recebido: %s",
                                        evento.event_type
                                    )
                            if resultado.get("status") == "ERRO":
                                logger.warning(
                                    "Falha na operação %s solicitada pelo controlador %s: %s",
                                    acao,
                                    endereco[0],
                                    resultado.get("mensagem", "Erro não especificado")
                                )

                            resposta = criar_mensagem(
                                RESPOSTA if resultado.get("status") == "OK" else ERRO,
                                "UBUNTU",
                                resultado
                            )


                    else:

                        resposta = criar_mensagem(
                            ERRO,
                            "UBUNTU",
                            {
                                "mensagem": "Solicitacao nao reconhecida"
                            }
                        )

                conexao.sendall(codificar_mensagem(resposta))

    except (ConnectionResetError, BrokenPipeError,OSError):
        print("Conexao interrompida pelo cliente.")

    finally:
        with lock:
            contador_conexoes -= 1

            if autenticado:
                controlador_conectado = False
                conexao_controlador = None

            print(f"Conexoes ativas: {contador_conexoes}")

        if autenticado and callback_controlador is not None:
            callback_controlador(None)

        try:
            if emissor_eis is not None:
                try:
                    mouse = dispositivos_eis.get("mouse")
                    if mouse is not None:
                        mouse.stop_emulating()
                    emissor_eis.disconnect()
                    emissor_eis.release()
                except Exception as erro:
                    logger.warning(
                        "Erro ao encerrar conexao EIS: %s",
                        erro
                    )

            if sessao_portal is not None:
                fechar_sessao_portal(sessao_portal)

        except Exception as erro:
            logger.warning(
                "Erro ao encerrar sessão do Portal: %s",
                erro
            )

        finally:
            conexao.close()

        print("Sessao finalizada.")
        logger.info("Sessão encerrada com o controlador %s", endereco[0])

socket_servidor = None


def encerrar_servidor():
    evento_encerramento.set()

    with lock:
        conexao = conexao_controlador

    if conexao is not None:
        try:
            conexao.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

        try:
            conexao.close()
        except OSError:
            pass

    servidor = socket_servidor

    if servidor is not None:
        try:
            servidor.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

        try:
            servidor.close()
        except OSError:
            pass

def iniciar_servidor():
    global socket_servidor
    evento_encerramento.clear()
    contexto_tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    contexto_tls.load_cert_chain(
        certfile="certificados/servidor.crt",
        keyfile="certificados/servidor.key"
    )


    servidor = socket.socket(
        socket.AF_INET,
        socket.SOCK_STREAM
    )

    socket_servidor = servidor

    servidor.setsockopt(
        socket.SOL_SOCKET,
        socket.SO_REUSEADDR,
        1
    )

    servidor.bind((HOST, PORT))
    servidor.listen(5)
    servidor.settimeout(1.0)

    print(f"Servidor aguardando conexoes na porta {PORT}...")

    try:
        while not evento_encerramento.is_set():

            try:
                conexao_bruta, endereco = servidor.accept()
            except socket.timeout:
                continue

            try:
                conexao = contexto_tls.wrap_socket(
                    conexao_bruta,
                    server_side=True
                )
            except (ssl.SSLError, OSError):
                conexao_bruta.close()
                continue

            thread = threading.Thread(
                target=atender_cliente,
                args=(conexao, endereco)
            )
            thread.start()

    except (KeyboardInterrupt, OSError):
        if not evento_encerramento.is_set():
            print("\nServidor interrompido pelo administrador.")

    finally:
        servidor.close()
        socket_servidor = None


if __name__ == "__main__":
    iniciar_servidor()
