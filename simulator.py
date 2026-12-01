from dataclasses import dataclass
from fractions import Fraction
import copy
from itertools import groupby
import random
from servidores import Servidor

@dataclass
class Ocorrencia:
    """
    Representa uma instância específica de uma tarefa periódica ou aperiódica.
    Cada ativação de uma tarefa gera uma nova ocorrência com prazos e durações próprios.
    """
    tarefa: object             # Referência à TCB (Task Control Block) original
    numero: int                # Número sequencial da ativação (ex: 1/10, 2/10)
    inicio: int                # Tick de relógio em que a ocorrência foi ativada
    prazo_absoluto: int        # Tick limite para conclusão (inicio + prazo_relativo)
    tempo_restante: int        # Unidades de tempo de CPU ainda necessárias para concluir
    estado: str = "Pronta"     # Estado atual da ocorrência (Pronta, Executando, Bloqueada, Concluída)
    perdeu_prazo: bool = False # Indicador de violação de prazo limite (deadline miss)


class Simulador:
    """
    Motor central de simulação do Sistema Operacional Multitarefa.
    Gere o relógio global, a alocação de CPUs, a execução do escalonador,
    o registo de eventos e o histórico para navegação no tempo (debugger).
    """

    def __init__(self, tarefas: list, algoritmo, qtde_cpus: int = 1):
        """Inicializa as estruturas de dados e prepara o estado inicial da simulação (Tick 0)."""
        self.tempo_global = 0         # Relógio global do sistema (medido em ticks)
        self.tarefas = tarefas         # Lista de TCBs registradas no sistema
        self.algoritmo = algoritmo     # Instância do algoritmo de escalonamento (RM ou EDF)

        # Validação do valor do quantum de tempo
        if self.algoritmo.quantum is not None and self.algoritmo.quantum <= 0:
            raise ValueError("O quantum deve ser um número inteiro maior que zero.")

        self.ocorrencias = []          # Lista de todas as ocorrências de tarefas ativadas
        self.servidores = {}
        self.em_teste = False
        self.semente_sorteio = random.getrandbits(64)
        self.finalizado = False        # Flag que sinaliza o encerramento da simulação
        self.historico = []            # Registo dos estados em cada tick para o Gráfico de Gantt
        self.eventos_gantt = []        # Eventos pontuais (Chegada, Conclusão, Perda de Prazo)
        self.snapshots = []            # Histórico de estados completos para recuar/avançar ticks
        self._historico_completo = self.historico
        self._eventos_completos = self.eventos_gantt

        if qtde_cpus < 1:
            raise ValueError("A quantidade de CPUs deve ser maior que zero.")
        
        self.qtde_cpus = qtde_cpus

        # Estado dos processadores e contadores de uso de quantum e ociosidade
        self.cpus = [None] * self.qtde_cpus
        self.tempo_desligado = [0] * self.qtde_cpus
        self.tempo_no_quantum = [0] * self.qtde_cpus

        # Registro do número de ativações realizadas para cada tarefa
        self.ativacoes = {t.id: 0 for t in tarefas}

        # Prepara prioridades estáticas no escalonador (caso aplicável, ex: Rate Monotonic)
        self.algoritmo.preparar_tarefas(tarefas)

        # Configuração inicial dos atributos de execução das TCBs
        for tarefa in tarefas:
            tarefa.estado = "Nova"
            tarefa.tempo_execucao = 0
            tarefa.tempo_espera = 0
            tarefa.tempo_restante = tarefa.duracao

            if tarefa.tipo_servidor:
                self.criar_servidor(tarefa)

        # Salva o snapshot inicial do sistema no instante 0
        self.testar_escalonabilidade()
        self.salvar_estado()

    def criar_servidor(self, tarefa):
        ocorrencia = Ocorrencia(tarefa, 1, tarefa.ingresso, tarefa.ingresso + tarefa.prazo, 0, "Bloqueada")
        self.servidores[tarefa.id] = Servidor(ocorrencia)

    def criar_proposta(self):
        """Copia o estado editável e reaproveita os registros antigos, que são imutáveis."""
        return copy.deepcopy(self, {
            id(self.snapshots): list(self.snapshots),
            id(self._historico_completo): self._historico_completo,
            id(self._eventos_completos): self._eventos_completos,
            id(self.historico): list(self.historico),
            id(self.eventos_gantt): list(self.eventos_gantt),
        })

    def testar_escalonabilidade(self):
        """Verifica todos os prazos da carga finita com o escalonador e CPUs configurados."""
        tem_servidor = bool(self.servidores)
        utilizacao = Fraction(0)
        for tarefa in self.tarefas:
            if tarefa.tipo_servidor:
                if not 0 < tarefa.duracao <= min(tarefa.periodo, tarefa.prazo):
                    raise ValueError(f"Servidor {tarefa.id}: o orçamento deve caber no período e no prazo.")
            elif tarefa.periodo <= 0:
                if not tem_servidor:
                    raise ValueError(f"Tarefa {tarefa.id}: configure ao menos um servidor.")
                if tarefa.periodo < 0:
                    tarefa.instantes_esporadicos()
            if tarefa.duracao > tarefa.prazo:
                raise ValueError(f"Tarefa {tarefa.id}: a duração excede o prazo.")
            if tarefa.periodo > 0 and tarefa.tipo_servidor != "BS":
                utilizacao += Fraction(tarefa.duracao, tarefa.periodo)
        if utilizacao > self.qtde_cpus:
            raise ValueError("Carga não escalonável: a utilização reservada ultrapassa a capacidade das CPUs.")

        # A cópia mantém o estado das CPUs e dos servidores, mas descarta os registros.
        listas = (self.snapshots, self.historico, self.eventos_gantt,
                  self._historico_completo, self._eventos_completos)
        teste = copy.deepcopy(self, {id(lista): [] for lista in listas})
        teste.em_teste = True
        teste.finalizado = False
        teste.verificar_prazos()
        while not teste.finalizado:
            teste.avancar_tick()

    def ajustar_cpus(self, quantidade):
        """Mantém os processadores remanescentes e devolve tarefas das CPUs removidas à fila."""
        for ocorrencia in self.cpus[quantidade:]:
            if ocorrencia is not None and ocorrencia.estado == "Executando":
                ocorrencia.estado = "Pronta"

        adicionais = max(0, quantidade - len(self.cpus))
        self.cpus = self.cpus[:quantidade] + [None] * adicionais
        self.tempo_no_quantum = self.tempo_no_quantum[:quantidade] + [0] * adicionais
        self.tempo_desligado = self.tempo_desligado[:quantidade] + [0] * adicionais
        self.qtde_cpus = quantidade

    def ativar_tarefas(self):
        """
        Verifica o relógio global e ativa novas ocorrências de tarefas periódicas.
        Respeita o limite do projeto de no máximo 10 ativações por tarefa.
        """
        for tarefa in self.tarefas:
            if tarefa.tipo_servidor:
                continue

            quantidade = self.ativacoes[tarefa.id]
            if tarefa.periodo < 0:
                instantes = tarefa.instantes_esporadicos()
                if quantidade >= len(instantes):
                    continue
                proxima_ativacao = tarefa.ingresso + instantes[quantidade]
            else:
                if quantidade >= (10 if tarefa.periodo > 0 else 1):
                    continue
                proxima_ativacao = tarefa.ingresso + quantidade * tarefa.periodo

            # Se o tempo atual atingiu o momento de ingresso, gera a ocorrência
            if self.tempo_global >= proxima_ativacao:
                ocorrencia = Ocorrencia(
                    tarefa=tarefa,
                    numero=quantidade + 1,
                    inicio=proxima_ativacao,
                    prazo_absoluto=proxima_ativacao + tarefa.prazo,
                    tempo_restante=tarefa.duracao
                )
                self.ocorrencias.append(ocorrencia)
                self.ativacoes[tarefa.id] += 1

                # Registra o evento visual de chegada no Gantt
                self.eventos_gantt.append({
                    "tempo": self.tempo_global,
                    "tarefa": tarefa.id,
                    "ocorrencia": ocorrencia.numero,
                    "tipo": "Chegada"
                })

    def escalonar(self):
        """
        Aplica a lógica do algoritmo de escalonamento (RM ou EDF) e distribui
        as tarefas prontas prioritárias entre as CPUs disponíveis, aplicando critérios de desempate.
        """
        # Seleciona apenas as ocorrências que estão aptas a executar
        fila = sorted(
            (o for o in self.ocorrencias if o.tarefa.periodo <= 0 and o.estado in ("Pronta", "Executando")),
            key=lambda o: (o.inicio, o.prazo_absoluto, o.tarefa.id, o.numero),
        )
        aptas = [
            o for o in self.ocorrencias
            if o.tarefa.periodo > 0 and o.estado in ("Pronta", "Executando")
        ]
        for servidor in self.servidores.values():
            servidor.preparar(self.tempo_global, bool(fila))
            if servidor.ocorrencia.estado in ("Pronta", "Executando"):
                aptas.append(servidor.ocorrencia)

        em_execucao = {id(o) for o in self.cpus if o is not None}

        def chave_selecao(o):
            return (
                o.tarefa.tipo_servidor == "BS",
                self.algoritmo.chave_prioridade(o),
                id(o) not in em_execucao,
                o.prazo_absoluto,
                o.tarefa.ingresso,
                o.tarefa.duracao,
            )

        aptas.sort(key=chave_selecao)
        selecionadas = []
        vagas_servidores = len(fila)
        for _, grupo in groupby(aptas, key=chave_selecao):
            vagas = self.qtde_cpus - len(selecionadas)
            if not vagas:
                break
            empatadas = list(grupo)
            max_servidores = min(vagas, vagas_servidores)
            houve_sorteio = (
                len(empatadas) > vagas
                or sum(bool(o.tarefa.tipo_servidor) for o in empatadas) > max_servidores
            )
            if houve_sorteio:
                # A previsão de prazos e a execução precisam repetir o mesmo sorteio.
                random.Random(self.semente_sorteio + self.tempo_global).shuffle(empatadas)
            for ocorrencia in empatadas:
                if ocorrencia.tarefa.tipo_servidor:
                    if not vagas_servidores:
                        continue
                    vagas_servidores -= 1
                selecionadas.append(ocorrencia)
                vagas -= 1
                if houve_sorteio:
                    self.eventos_gantt.append({
                        "tempo": self.tempo_global,
                        "tarefa": ocorrencia.tarefa.id,
                        "ocorrencia": ocorrencia.numero,
                        "tipo": "Sorteio",
                    })
                if not vagas:
                    break

        # Mapeamento e distribuição das tarefas selecionadas entre os núcleos de CPU
        novas_cpus = [None] * self.qtde_cpus
        
        # 1. Tenta manter a tarefa na mesma CPU onde já estava executando (afinidade)
        for i in range(self.qtde_cpus):
            ocorrencia_atual = self.cpus[i]
            if any(o is ocorrencia_atual for o in selecionadas):
                novas_cpus[i] = ocorrencia_atual
                selecionadas = [
                    o for o in selecionadas
                    if o is not ocorrencia_atual
                ]
        
        # 2. Preenche os núcleos ociosos restantes com as tarefas selecionadas
        for i in range(self.qtde_cpus):
            if novas_cpus[i] is None and selecionadas:
                novas_cpus[i] = selecionadas.pop(0)

        # Atualiza os estados das ocorrências
        for ocorrencia in aptas:
            if ocorrencia.estado == "Executando":
                ocorrencia.estado = "Pronta"

        for ocorrencia in novas_cpus:
            if ocorrencia is not None:
                ocorrencia.estado = "Executando"

        # Reinicia o contador de quantum caso a CPU tenha trocado de tarefa
        for i in range(self.qtde_cpus):
            tarefa_anterior = self.cpus[i]
            nova_tarefa = novas_cpus[i]

            if tarefa_anterior is not nova_tarefa:
                self.tempo_no_quantum[i] = 0

        self.cpus = novas_cpus
        return self.distribuir_pedidos(fila)

    def distribuir_pedidos(self, fila):
        """Um servidor mantém seu pedido enquanto executa e o devolve ao ser preemptado."""
        em_execucao = {id(o) for o in self.cpus if o is not None}
        prontos = {id(o) for o in fila}
        atribuidos = set()
        for servidor in self.servidores.values():
            if id(servidor.ocorrencia) in em_execucao and id(servidor.pedido) in prontos:
                atribuidos.add(id(servidor.pedido))
            else:
                servidor.pedido = None

        disponiveis = (o for o in fila if id(o) not in atribuidos)
        for ocorrencia in self.cpus:
            if ocorrencia is not None and ocorrencia.tarefa.tipo_servidor:
                servidor = self.servidores[ocorrencia.tarefa.id]
                if servidor.pedido is None:
                    servidor.pedido = next(disponiveis)
        return disponiveis

    def executar(self):
        """
        Simula a passagem de 1 tick de relógio de processamento em cada CPU.
        Atualiza os tempos de execução, trata conclusão e esgotamento do quantum.
        """
        for i in range(self.qtde_cpus):
            ocorrencia = self.cpus[i]

            # Processamento de CPU Ociosa/Desligada
            if ocorrencia is None:
                self.tempo_desligado[i] += 1
                self.tempo_no_quantum[i] = 0
                continue

            self.tempo_no_quantum[i] += 1
            servidor = self.servidores.get(ocorrencia.tarefa.id)
            if servidor:
                pedido = servidor.pedido
                self.registrar_execucao(ocorrencia, i, servidor=ocorrencia.tarefa.id)
                self.registrar_execucao(pedido, i, servidor=ocorrencia.tarefa.id)
                pedido.estado = "Executando"
                self.processar_pedido(pedido)
                servidor.consumir(self.tempo_global)
                if pedido.estado == "Concluída":
                    servidor.pedido = None
            else:
                self.registrar_execucao(ocorrencia, i)
                self.processar_pedido(ocorrencia)

            if ocorrencia.tempo_restante <= 0:
                self.cpus[i] = None
                self.tempo_no_quantum[i] = 0
                if servidor:
                    ocorrencia.estado = "Bloqueada"
            elif (
                self.algoritmo.quantum is not None
                and self.tempo_no_quantum[i] >= self.algoritmo.quantum
            ):
                ocorrencia.estado = "Pronta"
                self.cpus[i] = None
                self.tempo_no_quantum[i] = 0

    def registrar_execucao(self, ocorrencia, cpu, servidor=None):
        ocorrencia.tarefa.tempo_execucao += 1
        if not self.em_teste:
            self.historico.append({
                "tempo": self.tempo_global, "cpu": cpu, "tarefa": ocorrencia.tarefa.id,
                "ocorrencia": ocorrencia.numero, "estado": "Executando", "servidor": servidor,
            })

    def processar_pedido(self, ocorrencia):
        ocorrencia.tempo_restante -= 1
        if ocorrencia.tempo_restante <= 0:
            self.concluir_ocorrencia(ocorrencia, self.tempo_global + 1)

    def concluir_ocorrencia(self, ocorrencia, tempo):
        ocorrencia.estado = "Concluída"
        ocorrencia.tempo_restante = 0
        self.eventos_gantt.append({
            "tempo": tempo, "tarefa": ocorrencia.tarefa.id,
            "ocorrencia": ocorrencia.numero, "tipo": "Conclusão",
        })

    def atualizar_estados(self):
        """
        Consolida o estado geral de cada TCB com base no estado das suas ocorrências ativas.
        Permite que a tabela de tarefas exiba o estado macro atual (Ex: Executando, Pronta, Concluída).
        """
        for tarefa in self.tarefas:
            if tarefa.tipo_servidor:
                ocorrencia = self.servidores[tarefa.id].ocorrencia
                tarefa.estado = ocorrencia.estado if self.tempo_global > tarefa.ingresso else "Nova"
                tarefa.tempo_restante = ocorrencia.tempo_restante
                continue

            pendentes = [
                o for o in self.ocorrencias
                if o.tarefa is tarefa and o.estado != "Concluída"
            ]

            tarefa.tempo_restante = sum(o.tempo_restante for o in pendentes)

            if pendentes:
                if any(o.estado == "Executando" for o in pendentes):
                    tarefa.estado = "Executando"
                elif any(o.estado == "Pronta" for o in pendentes):
                    tarefa.estado = "Pronta"
                elif all(o.estado == "Bloqueada" for o in pendentes):
                    tarefa.estado = "Bloqueada"
            elif self.ativacoes[tarefa.id] == tarefa.total_ativacoes:
                tarefa.estado = "Concluída"
            else:
                tarefa.estado = "Nova"

    def salvar_estado(self):
        """
        Cria uma cópia profunda (deep copy) do estado atual do simulador.
        Utilizado para permitir a funcionalidade de recuar/avançar no tempo (debugger).
        """
        estado_atual = copy.deepcopy({
            "tempo_global": self.tempo_global,
            "tarefas": self.tarefas,
            "ocorrencias": self.ocorrencias,
            "servidores": self.servidores,
            "algoritmo": self.algoritmo,
            "finalizado": self.finalizado,
            "total_historico": len(self.historico),
            "total_eventos": len(self.eventos_gantt),
            "cpus": self.cpus,
            "tempo_desligado": self.tempo_desligado,
            "tempo_no_quantum": self.tempo_no_quantum,
            "ativacoes": self.ativacoes
        })
        
        # Se a simulação recuou e o utilizador avançou gerando um novo futuro, descarta o histórico posterior
        if len(self.snapshots) > self.tempo_global:
            self.snapshots = self.snapshots[:self.tempo_global]
            
        # Os registros dos ticks são acrescentados ao fim e nunca são editados.
        self._historico_completo = self.historico
        self._eventos_completos = self.eventos_gantt
        self.snapshots.append(estado_atual)

    def carregar_estado(self, tempo):
        """Restaura todas as variáveis da simulação para o estado guardado num tick específico."""
        if 0 <= tempo < len(self.snapshots):
            estado = copy.deepcopy(self.snapshots[tempo])
            self.tempo_global = estado["tempo_global"]
            self.tarefas = estado["tarefas"]
            self.ocorrencias = estado["ocorrencias"]
            self.servidores = estado["servidores"]
            self.algoritmo = estado["algoritmo"]
            self.finalizado = estado["finalizado"]
            self.historico = self._historico_completo[:estado["total_historico"]]
            self.eventos_gantt = self._eventos_completos[:estado["total_eventos"]]
            self.cpus = estado["cpus"]
            self.tempo_desligado = estado["tempo_desligado"]
            self.tempo_no_quantum = estado["tempo_no_quantum"]
            self.ativacoes = estado["ativacoes"]
            self.qtde_cpus = len(self.cpus)

    def verificar_prazos(self):
        """Verifica se alguma ocorrência em aberto ultrapassou o seu prazo limite absoluto (deadline)."""
        for ocorrencia in self.ocorrencias:
            if (
                ocorrencia.estado != "Concluída"
                and not ocorrencia.perdeu_prazo
                and self.tempo_global >= ocorrencia.prazo_absoluto
            ):
                if self.em_teste:
                    raise ValueError(
                        f"Carga não escalonável: tarefa {ocorrencia.tarefa.id}, "
                        f"ativação {ocorrencia.numero}, perderia o prazo no tick {self.tempo_global}."
                    )
                ocorrencia.perdeu_prazo = True
                self.eventos_gantt.append({
                    "tempo": self.tempo_global,
                    "tarefa": ocorrencia.tarefa.id,
                    "ocorrencia": ocorrencia.numero,
                    "tipo": "Perda de prazo"
                })               
                
                print(f"  PRAZO PERDIDO: tarefa {ocorrencia.tarefa.id}, ativação {ocorrencia.numero}")

    def verificar_fim(self):
        """Avalia se todas as tarefas do sistema foram concluídas para encerrar a simulação."""
        self.finalizado = all(tarefa.tipo_servidor or tarefa.estado == "Concluída" for tarefa in self.tarefas)

    def avancar_tick(self):
        """
        Executa a sequência completa de passos de um ciclo de relógio (Tick):
        1. Ativação de novas instâncias de tarefas.
        2. Escalonamento e alocação de CPUs.
        3. Registro de tarefas prontas/bloqueadas no histórico.
        4. Processamento da execução nas CPUs.
        5. Incremento do relógio e verificação de prazos/término.
        6. Gravação do snapshot para o histórico de navegação temporal.
        """
        if self.finalizado:
            return

        self.ativar_tarefas()
        for ocorrencia in self.ocorrencias:
            if ocorrencia.tarefa.periodo <= 0 and ocorrencia.estado == "Executando":
                ocorrencia.estado = "Pronta"
        fila = self.escalonar()

        # Guarda o registro das tarefas que permaneceram em espera/bloqueio neste tick
        if not self.em_teste:
            for ocorrencia in self.ocorrencias:
                if not (
                    ocorrencia.estado == "Bloqueada"
                    or (ocorrencia.tarefa.periodo > 0 and ocorrencia.estado == "Pronta")
                ):
                    continue
                self.historico.append({
                    "tempo": self.tempo_global,
                    "cpu": None,
                    "tarefa": ocorrencia.tarefa.id,
                    "ocorrencia": ocorrencia.numero,
                    "estado": ocorrencia.estado
                })

        self.executar()
        if not self.em_teste:
            for ocorrencia in fila:
                self.historico.append({
                    "tempo": self.tempo_global, "cpu": None, "tarefa": ocorrencia.tarefa.id,
                    "ocorrencia": ocorrencia.numero, "estado": "Pronta",
                })
        if not any(o.tarefa.periodo <= 0 and o.estado in ("Pronta", "Executando") for o in self.ocorrencias):
            for servidor in self.servidores.values():
                if servidor.ocorrencia.tarefa.tipo_servidor == "PS":
                    servidor.saldo = servidor.ocorrencia.tempo_restante = 0
                    servidor.ocorrencia.estado = "Bloqueada"
        self.tempo_global += 1

        self.verificar_prazos()
        self.atualizar_estados()
        self.verificar_fim()
        if not self.em_teste:
            self.salvar_estado()
