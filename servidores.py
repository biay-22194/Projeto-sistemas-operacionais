from collections import deque
from dataclasses import dataclass, field


@dataclass
class Servidor:
    """Controle de orçamento de um servidor, medido em ticks de CPU."""

    ocorrencia: object
    saldo: int = 0
    reposicoes: deque = field(default_factory=deque)
    pedido: object = None

    def preparar(self, tempo, tem_pedidos):
        ocorrencia = self.ocorrencia
        tarefa = ocorrencia.tarefa
        tipo = tarefa.tipo_servidor
        idade = tempo - tarefa.ingresso
        if idade < 0:
            return

        if tipo == "SS":
            if idade == 0:
                self.saldo = tarefa.duracao
            while self.reposicoes and self.reposicoes[0] <= tempo:
                self.reposicoes.popleft()
                self.saldo += 1
            if tem_pedidos and self.saldo and (
                ocorrencia.estado == "Bloqueada" or tempo >= ocorrencia.prazo_absoluto
            ):
                ocorrencia.inicio = tempo
                ocorrencia.prazo_absoluto = tempo + tarefa.prazo
        else:
            if idade % tarefa.periodo == 0:
                self.saldo = tarefa.duracao
                ocorrencia.inicio = tempo
                ocorrencia.prazo_absoluto = tempo + tarefa.prazo
            if (tipo == "PS" and not tem_pedidos) or tempo >= ocorrencia.prazo_absoluto:
                self.saldo = 0

        ocorrencia.tempo_restante = self.saldo
        if not tem_pedidos or not self.saldo:
            ocorrencia.estado = "Bloqueada"
        elif ocorrencia.estado != "Executando":
            ocorrencia.estado = "Pronta"

    def consumir(self, tempo):
        tarefa = self.ocorrencia.tarefa
        self.saldo -= 1
        self.ocorrencia.tempo_restante = self.saldo
        if tarefa.tipo_servidor == "SS":
            # Cada unidade usada volta exatamente um período após seu consumo.
            self.reposicoes.append(tempo + tarefa.periodo)
