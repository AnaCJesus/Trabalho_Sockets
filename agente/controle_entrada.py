import dbus
import dbus.mainloop.glib
import threading
import uuid
import ctypes
import os
from libei import ei
from dbus.types import UnixFd
import select
import time
PORTAL = "org.freedesktop.portal.Desktop"

CAMINHO_PORTAL = "/org/freedesktop/portal/desktop"

INTERFACE_REMOTA = "org.freedesktop.portal.RemoteDesktop"

def obter_interface_portal():

    dbus.mainloop.glib.DBusGMainLoop(
        set_as_default=True
    )

    barramento = dbus.SessionBus()

    objeto = barramento.get_object(
        PORTAL,
        CAMINHO_PORTAL
    )

    interface = dbus.Interface(
        objeto,
        dbus_interface=INTERFACE_REMOTA
    )

    propriedades = dbus.Interface(
        objeto,
        dbus_interface="org.freedesktop.DBus.Properties"
    )

    versao = propriedades.Get(
        INTERFACE_REMOTA,
        "version"
    )

    dispositivos = propriedades.Get(
        INTERFACE_REMOTA,
        "AvailableDeviceTypes"
    )

    return interface, versao, dispositivos



def executar_requisicao_portal(chamada, token):

    barramento = dbus.SessionBus()

    identificador = barramento.get_unique_name()
    identificador = identificador[1:].replace(".","_")

    caminho = (
        "/org/freedesktop/portal/desktop/request/"
        + identificador + "/" + token
    )

    evento_resposta = threading.Event()
    resultado = {}

    def receber_resposta(codigo, dados):

        resultado["codigo"] = int(codigo)
        resultado["dados"] = dados

        evento_resposta.set()

    receptor = barramento.add_signal_receiver(
        receber_resposta,
        signal_name="Response",
        dbus_interface="org.freedesktop.portal.Request",
        bus_name=PORTAL,
        path=caminho
    )

    try:
        caminho_retornado = chamada()

        if str(caminho_retornado) != caminho:
            raise RuntimeError(
                "O caminho da requisicao nao corresponde ao esperado."
            )

        if not evento_resposta.wait(timeout=120):
            raise TimeoutError("O Portal nao respondeu dentro do prazo. ")

    finally:
        receptor.remove()

    return resultado


def criar_sessao_portal():

    interface, versao, dispositivos = obter_interface_portal()

    token = uuid.uuid4().hex
    token_sessao = uuid.uuid4().hex

    opcoes = dbus.Dictionary(
        {
            "handle_token": dbus.String(token),
            "session_handle_token": dbus.String(token_sessao)
        },
        signature="sv"
    )

    resultado = executar_requisicao_portal(
        lambda: interface.CreateSession(opcoes),
        token
    )

    if resultado["codigo"] != 0:
        raise RuntimeError("Criacao da sessao cancelada ou recusada.")

    dados = resultado["dados"]

    return str(dados["session_handle"])


def selecionar_dispositivos(interface, session_handle):

    token = uuid.uuid4().hex

    opcoes = dbus.Dictionary(
        {
            "handle_token": dbus.String(token),
            "types": dbus.UInt32(3)
        },
        signature="sv"
    )

    resultado = executar_requisicao_portal(
        lambda: interface.SelectDevices(
            dbus.ObjectPath(session_handle),
            opcoes
        ),
        token
    )

    if resultado["codigo"] != 0:
        raise RuntimeError(
            "Selecao de dispositivos cancelada ou recusada."
        )

    return True


def iniciar_sessao_portal(interface, session_handle):

    token = uuid.uuid4().hex

    opcoes = dbus.Dictionary(
        {
            "handle_token": dbus.String(token)
        },
        signature="sv"
    )

    resultado = executar_requisicao_portal(
        lambda: interface.Start(
            dbus.ObjectPath(session_handle),
            dbus.String(""),
            opcoes
        ),
        token
    )

    if resultado["codigo"] != 0:
        raise RuntimeError(
            "Autorizacao da sessao recusada ou cancelada."
        )

    return resultado["dados"]


def conectar_eis(interface, session_handle):

    resultado = interface.ConnectToEIS(
        dbus.ObjectPath(session_handle),
        dbus.Dictionary({}, signature="sv")
    )

    descritor = resultado.take()

    try:
        emissor = ei.Sender.create_for_fd(descritor)
    except Exception:
        import os
        os.close(descritor)
        raise

    return emissor

def inicializar_dispositivos_eis(emissor):

    dispositivos = {}
    dispositivos_prontos = set()

    prazo = time.monotonic() + 15

    while time.monotonic() < prazo:

        select.select([emissor.fd], [], [], 1)

        emissor.dispatch()

        for evento in emissor.events:

            tipo = evento.event_type

            if tipo == ei.EventType.SEAT_ADDED:

                assento = evento.seat

                assento.bind((
                    ei.DeviceCapability.POINTER,
                    ei.DeviceCapability.BUTTON,
                    ei.DeviceCapability.KEYBOARD
                ))

            elif tipo == ei.EventType.DEVICE_ADDED:

                dispositivo = evento.device

                capacidades = dispositivo.capabilities

                if ei.DeviceCapability.POINTER in capacidades:
                    dispositivos["mouse"] = dispositivo

                if ei.DeviceCapability.KEYBOARD in capacidades:
                    dispositivos["teclado"] = dispositivo

            elif tipo == ei.EventType.DEVICE_RESUMED:

                dispositivo = evento.device

                capacidades = dispositivo.capabilities
                print("assento:",dispositivo.seat.name)
                print("capacidade do assento:", dispositivo.seat.capabilities)
                print("tipo do dispositivo:", dispositivo.device_type)
                print("Dispositivo:", dispositivo.name)
                print("Tipo:", dispositivo.device_type)
                print("Capacidades:",capacidades)
                print("largura:", dispositivo.width)
                print("altura:", dispositivo.height)
                print("regioes:", dispositivo.regions)

                if ei.DeviceCapability.POINTER in capacidades:
                    dispositivo.start_emulating()
                    dispositivos["mouse"] = dispositivo
                    dispositivos_prontos.add("mouse")


                if ei.DeviceCapability.KEYBOARD in capacidades:
                    dispositivos["teclado"] = dispositivo
                    dispositivos_prontos.add("teclado")

            if dispositivos_prontos == {"mouse", "teclado"}:
                return dispositivos

    raise TimeoutError(
        "O GNOME nao disponibilizou os dispositivos EIS dentro do prazo."
    )

def testar_comunicacao_eis(emissor):

    ping = emissor.new_ping()
    identificador = ping.id

    ping.send()

    prazo = time.monotonic() + 5

    while time.monotonic() < prazo:

        select.select([emissor.fd], [], [], 0.5)

        emissor.dispatch()

        for evento in emissor.events:

            if evento.event_type == ei.EventType.PONG:

                resposta_ping = evento.pong

                if resposta_ping.id == identificador:
                    print("Comunicacao EIS confirmada: PING/PONG.")
                    return True

    raise TimeoutError(
        "O compositor nao respondeu ao PING EIS."
    )
def fechar_sessao_portal(session_handle):

    barramento = dbus.SessionBus()

    objeto = barramento.get_object(
        PORTAL,
        dbus.ObjectPath(session_handle)
    )

    sessao = dbus.Interface(
        objeto,
        dbus_interface="org.freedesktop.portal.Session"
    )

    sessao.Close()

def mover_mouse(mouse, dx, dy):

    print("Movimento solicitado:", dx, dy)

    mouse.pointer_motion(
        float(dx),
        float(dy)
    )

    mouse.frame()

    print("Quadro de movimento enviado.")


def clicar_mouse(mouse):

    mouse.button(272, True)
    mouse.button(272, False)
    mouse.frame()


def clicar_mouse_direito(mouse):


    mouse.button(273, True)
    mouse.button(273, False)
    mouse.frame()

def clicar_mouse_meio(mouse):

    mouse.button(274, True)
    mouse.button(274, False)
    mouse.frame()


def rolar_mouse(mouse, dx, dy):

    mouse.scroll_delta(
        float(dx),
        float(dy)
    )

    mouse.frame()

def pressionar_tecla(teclado, codigo):

    teclado.start_emulating()

    try:
        teclado.keyboard_key(codigo, True)
        teclado.keyboard_key(codigo, False)
        teclado.frame()

    finally:
        teclado.stop_emulating()
        teclado.frame()


def obter_mapa_teclado(teclado):

    keymap = teclado.keymap

    if keymap is None:
        raise RuntimeError("Mapa de teclado indisponivel.")

    arquivo = keymap.fd

    try:
        dados = arquivo.read(keymap.size)

    finally:
        arquivo.close()

    if len(dados) != keymap.size:
        raise RuntimeError("Nao foi possivel ler o mapa completo.")

    return dados.decode("utf-8")

def criar_contexto_xkb(texto_mapa):

    xkb = ctypes.CDLL("libxkbcommon.so.0")

    xkb.xkb_context_new.argtypes = [ctypes.c_int]
    xkb.xkb_context_new.restype = ctypes.c_void_p

    xkb.xkb_keymap_new_from_string.argtypes = [
        ctypes.c_void_p,
        ctypes.c_char_p,
        ctypes.c_int,
        ctypes.c_int
    ]
    xkb.xkb_keymap_new_from_string.restype = ctypes.c_void_p

    contexto = xkb.xkb_context_new(0)

    if not contexto:
        raise RuntimeError("Falha ao criar contexto XKB.")

    mapa = xkb.xkb_keymap_new_from_string(
        contexto,
        texto_mapa.encode("utf-8"),
        1,
        0
    )

    if not mapa:
        xkb.xkb_context_unref(contexto)
        raise RuntimeError("Falha ao carregar mapa de teclado.")

    return xkb, contexto, mapa



def localizar_tecla(xkb, contexto, mapa, caractere):

    xkb.xkb_state_new.argtypes = [ctypes.c_void_p]
    xkb.xkb_state_new.restype = ctypes.c_void_p

    xkb.xkb_state_unref.argtypes = [ctypes.c_void_p]

    xkb.xkb_keymap_min_keycode.argtypes = [ctypes.c_void_p]
    xkb.xkb_keymap_min_keycode.restype = ctypes.c_uint

    xkb.xkb_keymap_max_keycode.argtypes = [ctypes.c_void_p]
    xkb.xkb_keymap_max_keycode.restype = ctypes.c_uint

    xkb.xkb_keymap_mod_get_index.argtypes = [
        ctypes.c_void_p,
        ctypes.c_char_p
    ]
    xkb.xkb_keymap_mod_get_index.restype = ctypes.c_uint

    xkb.xkb_state_update_mask.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint,
        ctypes.c_uint,
        ctypes.c_uint,
        ctypes.c_uint,
        ctypes.c_uint,
        ctypes.c_uint
    ]

    xkb.xkb_state_key_get_one_sym.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint
    ]
    xkb.xkb_state_key_get_one_sym.restype = ctypes.c_uint

    xkb.xkb_keysym_to_utf32.argtypes = [ctypes.c_uint]
    xkb.xkb_keysym_to_utf32.restype = ctypes.c_uint

    estado = xkb.xkb_state_new(mapa)

    if not estado:
        raise RuntimeError("Falha ao criar estado XKB.")

    try:
        minimo = xkb.xkb_keymap_min_keycode(mapa)
        maximo = xkb.xkb_keymap_max_keycode(mapa)

        indice_shift = xkb.xkb_keymap_mod_get_index(
            mapa,
            b"Shift"
        )

        if indice_shift == 0xFFFFFFFF:
            raise RuntimeError("Modificador Shift nao encontrado.")

        mascara_shift = 1 << indice_shift

        for usar_shift in (False, True):

            xkb.xkb_state_update_mask(
                estado,
                mascara_shift if usar_shift else 0,
                0, 0, 0, 0, 0
            )

            for codigo in range(minimo, maximo + 1):

                simbolo = xkb.xkb_state_key_get_one_sym(
                    estado,
                    codigo
                )

                unicode = xkb.xkb_keysym_to_utf32(simbolo)

                if unicode == ord(caractere):
                    return codigo - 8, usar_shift

    finally:
        xkb.xkb_state_unref(estado)

    raise ValueError(
        f"Caractere nao encontrado no mapa: {caractere}"
    )


def digitar_texto(teclado, texto):

    if not isinstance(texto, str) or len(texto) > 500:
        raise ValueError("Texto invalido ou muito longo.")

    mapa_texto = obter_mapa_teclado(teclado)

    xkb, contexto, mapa = criar_contexto_xkb(mapa_texto)

    xkb.xkb_keymap_unref.argtypes = [ctypes.c_void_p]
    xkb.xkb_context_unref.argtypes = [ctypes.c_void_p]

    SHIFT = 42

    try:
        teclado.start_emulating()

        try:
            for caractere in texto:

                codigo, usar_shift = localizar_tecla(
                    xkb,
                    contexto,
                    mapa,
                    caractere
                )

                if usar_shift:
                    teclado.keyboard_key(SHIFT, True)

                teclado.keyboard_key(codigo, True)
                teclado.keyboard_key(codigo, False)

                if usar_shift:
                    teclado.keyboard_key(SHIFT, False)

                teclado.frame()

        finally:
            teclado.stop_emulating()
            teclado.frame()

    finally:
        xkb.xkb_keymap_unref(mapa)
        xkb.xkb_context_unref(contexto)

def pressionar_combinacao(teclado, codigos):

    teclado.start_emulating()

    pressionadas = []

    try:
        for codigo in codigos:
            teclado.keyboard_key(codigo, True)
            pressionadas.append(codigo)

        teclado.frame()

    finally:
        for codigo in reversed(pressionadas):
            teclado.keyboard_key(codigo, False)

        teclado.frame()
        teclado.stop_emulating()
        teclado.frame()
