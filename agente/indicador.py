import gi
import threading

gi.require_version("Gtk", "4.0")

from gi.repository import Gtk, GLib
from agente.servidor import (
    iniciar_servidor,
    encerrar_servidor,
    definir_callback_controlador,
    definir_callback_autorizacao
)

class IndicadorControle(Gtk.Application):

    def __init__(self):
        super().__init__(
            application_id="br.unochapeco.TrabalhoSockets"
        )
        self.thread_servidor = None
        self.rotulo_controlador = None
        self.rotulo_aviso = None
        self.autorizacao_pendente = False
        self.evento_autorizacao = threading.Event()
        self.resultado_autorizacao = False
        self.dialogo_autorizacao = None

    def do_activate(self):
        definir_callback_controlador(
            self.atualizar_controlador
        )
        definir_callback_autorizacao(
            self.solicitar_autorizacao
        )

        janela = Gtk.ApplicationWindow(
            application=self
        )

        janela.set_title("Administração Remota")
        janela.set_default_size(450, 200)

        self.janela = janela

        caixa = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=15
        )

        caixa.set_margin_top(25)
        caixa.set_margin_bottom(25)
        caixa.set_margin_start(20)
        caixa.set_margin_end(20)

        self.rotulo_aviso = Gtk.Label(
            label="Esta máquina está sob controle remoto -Trabalho de SO"
        )

        self.rotulo_aviso.set_wrap(True)

        caixa.append(self.rotulo_aviso)

        self.rotulo_controlador = Gtk.Label(
            label="Nenhum controlador conectado"
        )

        self.rotulo_controlador.set_wrap(True)

        caixa.append(self.rotulo_controlador)

        janela.set_child(caixa)


        janela.connect(
            "close-request",
            self.ao_fechar
        )

        janela.present()

        self.thread_servidor = threading.Thread(
            target=iniciar_servidor,
            daemon=True
        )

        self.thread_servidor.start()


    def mostrar_dialogo_autorizacao(self, endereco):

        ip = endereco[0]

        dialogo = Gtk.Window(
            title="Solicitação de controle remoto"
        )

        dialogo.set_transient_for(self.janela)
        dialogo.set_modal(True)
        dialogo.set_default_size(400, 180)

        caixa = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=15
        )

        caixa.set_margin_top(20)
        caixa.set_margin_bottom(20)
        caixa.set_margin_start(20)
        caixa.set_margin_end(20)

        mensagem = Gtk.Label(
            label=f"O computador {ip} deseja controlar esta máquina. Você autoriza?"
        )

        mensagem.set_wrap(True)
        caixa.append(mensagem)

        botoes = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=10
        )

        botao_aceitar = Gtk.Button(label="Permitir")
        botao_recusar = Gtk.Button(label="Recusar")

        botao_aceitar.connect(
            "clicked",
            self.responder_autorizacao,
            True
        )

        botao_recusar.connect(
            "clicked",
            self.responder_autorizacao,
            False
        )


        botoes.append(botao_aceitar)
        botoes.append(botao_recusar)

        caixa.append(botoes)
        dialogo.set_child(caixa)

        self.dialogo_autorizacao = dialogo
        dialogo.connect(
            "close-request",
            self.ao_fechar_dialogo_autorizacao
        )
        dialogo.present()

    def fechar_dialogo_por_timeout(self):

        if self.dialogo_autorizacao is not None:
            self.dialogo_autorizacao.destroy()
            self.dialogo_autorizacao = None

        return False

    def solicitar_autorizacao(self, endereco):
        if self.autorizacao_pendente:
            return False

        self.autorizacao_pendente = True

        self.evento_autorizacao.clear()
        self.resultado_autorizacao = False

        GLib.idle_add(
            self.mostrar_dialogo_autorizacao,
            endereco
        )

        if not self.evento_autorizacao.wait(timeout=180):
            self.autorizacao_pendente = False
            self.resultado_autorizacao = False

            GLib.idle_add(
                self.fechar_dialogo_por_timeout
            )

        return self.resultado_autorizacao



    def responder_autorizacao(self, botao, permitido):

        self.resultado_autorizacao = permitido
        self.autorizacao_pendente = False

        self.evento_autorizacao.set()

        if self.dialogo_autorizacao is not None:
            self.dialogo_autorizacao.destroy()
            self.dialogo_autorizacao = None


    def ao_fechar_dialogo_autorizacao(self, dialogo):

        self.resultado_autorizacao = False
        self.autorizacao_pendente = False

        self.dialogo_autorizacao = None

        self.evento_autorizacao.set()

        return False


    def atualizar_controlador(self, endereco):

        if endereco is None:
            texto = "Nenhum controlador conectado"
            aviso = "AGENTE DE ADMINISTRAÇÃO REMOTA"
        else:
            ip = endereco[0]
            texto = f"Controlador conectado: {ip}"
            aviso = "Esta máquina está sob controle remoto - Trabalho de SO"

        GLib.idle_add(
            self.rotulo_controlador.set_text,
            texto
        )

        GLib.idle_add(
            self.rotulo_aviso.set_text,
            aviso
        )

    def ao_fechar(self, janela):
        self.resultado_autorizacao = False
        self.autorizacao_pendente = False
        self.evento_autorizacao.set()

        encerrar_servidor()
        if self.thread_servidor is not None:
            self.thread_servidor.join(timeout=2)

        return False
if __name__ == "__main__":
    aplicativo = IndicadorControle()

    try:
        aplicativo.run()
    except KeyboardInterrupt:
        aplicativo.ao_fechar(None)
