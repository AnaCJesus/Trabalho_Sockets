import json

# Tipos de mensagens do protocolo
IDENTIFICACAO = "IDENTIFICACAO"
COMANDO = "COMANDO"
RESPOSTA = "RESPOSTA"
ERRO = "ERRO"
AUTENTICACAO = "AUTENTICACAO"


def criar_mensagem(tipo, origem, conteudo):
    return {
        "tipo": tipo,
        "origem": origem,
        "conteudo": conteudo
    }


def codificar_mensagem(mensagem):
    dados = json.dumps(mensagem, ensure_ascii=False).encode("utf-8")

    tamanho = len(dados).to_bytes(4, byteorder="big")

    return tamanho + dados


def decodificar_mensagem(dados):
    texto = dados.decode("utf-8")
    return json.loads(texto)



def extrair_mensagens(buffer):
    mensagens = []

    while len(buffer) >= 4:

        tamanho = int.from_bytes(buffer[:4], byteorder="big")

        if len(buffer) < 4 + tamanho:
            break

        dados = buffer[4:4 + tamanho]

        buffer = buffer[4 + tamanho:]

        mensagens.append(decodificar_mensagem(dados))

    return mensagens, buffer