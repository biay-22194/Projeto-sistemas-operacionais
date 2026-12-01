from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from simulator import Simulador
from structs import ESCALONADORES, RateMonotonic, TCB
from utils import validar_configuracao


def tarefa(id, ingresso=0, duracao=1, periodo=10, prazo=10, eventos=()):
    return TCB(id, "red", ingresso, duracao, periodo, prazo, eventos)


def executar(simulador):
    while not simulador.finalizado:
        simulador.avancar_tick()
    return simulador.historico


class ProjetoBTest(unittest.TestCase):
    def test_arquivo_e_tres_escalonadores(self):
        caminho = Path(__file__).with_name("teste_projeto_b.txt")
        configuracao, dados, erro = validar_configuracao(caminho)
        self.assertIsNone(erro)
        for classe in ESCALONADORES.values():
            with self.subTest(algoritmo=classe.__name__):
                simulador = Simulador([TCB(*linha) for linha in dados], classe(2), int(configuracao[2]))
                executar(simulador)
                chegadas = [
                    e["tempo"] for e in simulador.eventos_gantt
                    if e["tarefa"] == "e1" and e["tipo"] == "Chegada"
                ]
                self.assertEqual(chegadas, [2, 7, 14])
                self.assertEqual(simulador.ativacoes["a1"], 1)
                self.assertEqual(simulador.ativacoes["t1"], 10)

    def test_regras_de_cada_servidor(self):
        for nome, esperado in {
            "BS1": [1, 5, 6],
            "PS1": [5, 6, 10],
            "DS1": [1, 2, 5],
            "SS1": [1, 2, 6],
        }.items():
            with self.subTest(servidor=nome):
                simulador = Simulador([
                    tarefa(nome, duracao=2, periodo=5, prazo=5),
                    tarefa("A", ingresso=1, duracao=3, periodo=0, prazo=20),
                    tarefa("P", ingresso=2 if nome == "BS1" else 0,
                           duracao=3 if nome == "BS1" else 1, periodo=10, prazo=10),
                ], RateMonotonic(2))
                historico = executar(simulador)
                ticks = [r["tempo"] for r in historico if r["tarefa"] == "A" and r["estado"] == "Executando"]
                self.assertEqual(ticks, esperado)

    def test_multicpu_exclusividade_e_retrocesso(self):
        simulador = Simulador([
            tarefa("DS1", duracao=2, periodo=5),
            tarefa("SS1", duracao=2, periodo=5),
            tarefa("A", duracao=3, periodo=0),
        ], RateMonotonic(2), 2)
        historico = list(executar(simulador))
        execucoes = [r for r in historico if r["tarefa"] == "A" and r["estado"] == "Executando"]
        self.assertEqual(len(execucoes), 3)
        self.assertEqual(len({r["tempo"] for r in execucoes}), 3)
        for registro in execucoes:
            self.assertTrue(any(
                r["tarefa"] == registro["servidor"] and r["tempo"] == registro["tempo"]
                and r["cpu"] == registro["cpu"] for r in historico
            ))
        simulador.carregar_estado(1)
        self.assertEqual(executar(simulador), historico)

    def test_recusa_intervalo_invalido_e_prazo_impossivel(self):
        with TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "teste.txt"
            caminho.write_text("rm;2;1\nE;red;10;1;-5;10;0,4\n", encoding="utf-8")
            self.assertIn("intervalo mínimo", validar_configuracao(caminho)[2])
        with self.assertRaisesRegex(ValueError, "configure ao menos um servidor"):
            Simulador([tarefa("A", periodo=0)], RateMonotonic(2))
        with self.assertRaisesRegex(ValueError, "perderia o prazo"):
            Simulador([
                tarefa("PS1", periodo=5, prazo=5),
                tarefa("A", ingresso=1, periodo=0, prazo=2),
            ], RateMonotonic(2))

    def test_admissao_em_execucao(self):
        simulador = Simulador([tarefa("P")], RateMonotonic(2))
        simulador.avancar_tick()
        proposta = simulador.criar_proposta()
        nova = tarefa("A", ingresso=1, periodo=0, prazo=1)
        proposta.tarefas.append(nova)
        proposta.ativacoes[nova.id] = 0
        with self.assertRaises(ValueError):
            proposta.testar_escalonabilidade()
        servidor = tarefa("DS1", ingresso=1, periodo=5)
        proposta.tarefas.append(servidor)
        proposta.ativacoes[servidor.id] = 0
        proposta.criar_servidor(servidor)
        proposta.testar_escalonabilidade()
        executar(proposta)
        self.assertEqual([t.id for t in simulador.tarefas], ["P"])
        self.assertEqual(proposta.ativacoes["A"], 1)

    def test_servidor_nao_pode_comprometer_prazo_periodico(self):
        with self.assertRaisesRegex(ValueError, "tarefa P, ativação 1"):
            Simulador([
                tarefa("P", duracao=2, periodo=10, prazo=2),
                tarefa("DS1", periodo=4, prazo=4),
                tarefa("A", periodo=0, prazo=8),
            ], RateMonotonic(2))


if __name__ == "__main__":
    unittest.main()
