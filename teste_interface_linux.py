from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import customtkinter as ctk
from PIL import Image

import interface
from gantt import GraficoGantt


def widgets(widget):
    yield widget
    for filho in widget.winfo_children():
        yield from widgets(filho)


class InterfaceLinuxTest(unittest.TestCase):
    def test_abertura_simulacao_e_exportacao(self):
        app = ctk.CTk()
        exemplo = Path(__file__).with_name("teste_projeto_b.txt")
        erros = []

        def botao(texto):
            return next(w for w in widgets(app) if isinstance(w, ctk.CTkButton) and w.cget("text") == texto)

        def conferir_tick(tick):
            self.assertTrue(any(
                isinstance(w, ctk.CTkLabel) and w.cget("text") == f"Tick atual: {tick}"
                for w in widgets(app)
            ))

        def testar_janela():
            try:
                app.update_idletasks()
                self.assertTrue(app.winfo_ismapped())
                botao("Carregar Arquivo .TXT").invoke()
                for _ in range(5):
                    botao("Avançar Tick").invoke()
                conferir_tick(5)
                canvas = next(w.canvas for w in widgets(app) if isinstance(w, GraficoGantt))
                itens = [item for item in canvas.find_all() if canvas.type(item) == "rectangle"]
                self.assertTrue(any(canvas.itemcget(item, "outline") == "#f1c40f"
                                    and float(canvas.itemcget(item, "width")) == 3 for item in itens))
                self.assertTrue(any(canvas.itemcget(item, "outline") == "#f1c40f"
                                    and canvas.itemcget(item, "dash") for item in itens))
                botao("Exportar Gantt (PNG)").invoke()
                with Image.open(destino) as imagem:
                    self.assertEqual(imagem.format, "PNG")
                    imagem.verify()
                botao("Retroceder Tick").invoke()
                conferir_tick(4)
                botao("Resetar Simulação").invoke()
                conferir_tick(0)
            except Exception as erro:
                erros.append(erro)
            finally:
                app.destroy()

        with TemporaryDirectory() as pasta:
            destino = Path(pasta) / "gantt.png"
            with (
                patch.object(interface.filedialog, "askopenfilename", return_value=str(exemplo)),
                patch.object(interface.filedialog, "asksaveasfilename", return_value=str(destino)),
                patch.object(interface, "mostrar_alerta_erro", side_effect=lambda _, mensagem: erros.append(AssertionError(mensagem))),
            ):
                mainloop = app.mainloop

                def iniciar_teste():
                    app.after_idle(testar_janela)
                    mainloop()

                app.mainloop = iniciar_teste
                interface.start_interface(app)

        if erros:
            raise erros[0]


if __name__ == "__main__":
    unittest.main()
