import customtkinter as ctk
from gantt import GraficoGantt
from CTkTable import CTkTable
from tkinter import TclError, filedialog
from copy import deepcopy
from pathlib import Path
from structs import ESCALONADORES, TCB
from time import perf_counter
from utils import validar_configuracao
from simulator import Simulador

# Lista de estados válidos permitidos para as tarefas do sistema
ESTADOS_VALIDOS = ["Pronta", "Bloqueada", "Concluída"]

# ----------------------------------------------------------------------------------------------------------------------------------------------
# INTERFACE GRÁFICA E POP-UPS
# ----------------------------------------------------------------------------------------------------------------------------------------------
def mostrar_alerta_erro(parent_app, mensagem):
    """
    Exibe uma janela modal (pop-up) de erro para alertar o utilizador sobre alterações recusadas ou falhas de validação.
    Garante o foco na janela e evita problemas de renderização em ambientes Linux.
    """
    popup = ctk.CTkToplevel(parent_app)
    popup.title("Alteração Não Permitida")
    popup.geometry("450x180")
    
    # Configurações para garantir o comportamento modal correto
    popup.transient(parent_app)
    popup.wait_visibility()
    popup.grab_set() 
    popup.focus()

    # Rótulo de mensagem de erro com formatação destacada
    lbl_erro = ctk.CTkLabel(
        popup, 
        text=mensagem, 
        text_color="#FF5555", 
        wraplength=410, 
        font=("Arial", 12),
        justify="left"
    )
    lbl_erro.pack(pady=20, padx=15)

    # Botão de confirmação para fechar a janela modal
    btn_fechar = ctk.CTkButton(popup, text="Entendido", command=popup.destroy, width=110)
    btn_fechar.pack(pady=5)


def start_interface(app=None):
    """
    Função principal que inicializa a interface gráfica, constrói os formulários,
    associa os eventos aos botões e gere o ciclo de vida do simulador.
    """
    # Configuração global do tema visual da aplicação
    ctk.set_appearance_mode("dark")
    
    if app is None:
        app = ctk.CTk()
    app.title("Simulador Visual de Sistema Operacional")
    app.geometry("1100x750")
    
    # 1. Valores Padrão do Sistema Operacional
    VALORES_PADRAO_SO = {
        "algoritmo": "RM",
        "quantum": 2,
        "cpus": 1
    }
    config_so = VALORES_PADRAO_SO.copy()

    # 2. INJEÇÃO DE TAREFAS PADRÃO (
    tcbs_do_sistema = [
        TCB(id="T1", cor="red", ingresso=0, duracao=3, periodo=10, prazo=10, lista_eventos=[]),
        TCB(id="T2", cor="blue", ingresso=2, duracao=2, periodo=6, prazo=6, lista_eventos=[])
    ]
    
    # Variáveis de controle do simulador e da interface gráfica
    simulador = None
    tabela_so_widget = None  
    tabela_tarefas_widget = None
    label_tick = None

    # -------------------------------------------------------------------------
    # RENDERIZAÇÃO DAS TABELAS INFORMATIVAS
    # -------------------------------------------------------------------------
    def atualizar_tabela_so():
        """Atualiza a tabela visual com os parâmetros atuais do SO (Algoritmo, Quantum, CPUs e Estado)."""
        nonlocal tabela_so_widget
        
        # Destrói o widget anterior para evitar sobreposição
        if tabela_so_widget is not None:
            tabela_so_widget.destroy()

        status_sim = f"Rodando (Tick {simulador.tempo_global})" if simulador else "Aguardando Início"
        dados_so = [
            ["Algoritmo", "Quantum", "Qtd. CPUs", "Estado do Simulador"],
            [
                config_so["algoritmo"].upper(),
                str(config_so["quantum"]),
                str(config_so["cpus"]),
                status_sim
            ]
        ]

        # Criação da nova tabela formatada
        tabela_so_widget = CTkTable(
            master=frame_tabela_so_container,
            values=dados_so,
            header_color="#1f538d",
            colors=["#2b2b2b", "#333333"]
        )
        tabela_so_widget.pack(expand=True, fill="both", padx=5, pady=5)

    def atualizar_tabela_tarefas():
        """Atualiza a tabela com o conjunto de tarefas e as suas respetivas características e estados."""
        nonlocal tabela_tarefas_widget
        
        if tabela_tarefas_widget is not None:
            tabela_tarefas_widget.destroy()

        dados_tarefas = [["ID", "Cor", "Ingresso", "Duração", "Período", "Prazo", "Estado Atual"]]
        
        # Preenche as linhas da tabela com os atributos de cada TCB
        for t in tcbs_do_sistema:
            estado_atual = getattr(t, 'estado', 'Nova')
            dados_tarefas.append([
                str(t.id),
                str(t.cor),
                str(t.ingresso),
                str(t.duracao),
                str(t.periodo),
                str(t.prazo),
                str(estado_atual)
            ])

        tabela_tarefas_widget = CTkTable(
            master=frame_tabela_tarefas_container, 
            values=dados_tarefas, 
            header_color="#1f538d",
            colors=["#2b2b2b", "#333333"]
        )
        tabela_tarefas_widget.pack(expand=True, fill="both", padx=5, pady=5)

    def carregar_simulador_inicial():
        """Instancia o objeto Simulador com as configurações atuais e as tarefas ativas."""
        nonlocal simulador, tcbs_do_sistema
        if not tcbs_do_sistema:
            simulador = None
            return

        alg_nome = config_so["algoritmo"].upper()
        quantum_val = config_so["quantum"]
        cpus_val = config_so["cpus"]

        escalonador = ESCALONADORES[alg_nome](quantum=quantum_val)

        # Inicialização do motor de simulação
        simulador = Simulador(
            tarefas=deepcopy(tcbs_do_sistema),
            algoritmo=escalonador,
            qtde_cpus=cpus_val
        )
        tcbs_do_sistema = simulador.tarefas
        label_tick.configure(text="Tick atual: 0")

    # -------------------------------------------------------------------------
    # MODIFICAÇÕES ANTES E DURANTE A EXECUÇÃO COM VALIDAÇÃO SEMÂNTICA 
    # -------------------------------------------------------------------------
    def aceitar_proposta(proposta):
        """Adota a mudança somente depois de verificar a carga restante."""
        nonlocal simulador, tcbs_do_sistema
        proposta.atualizar_estados()
        proposta.testar_escalonabilidade()
        proposta.verificar_fim()
        proposta.salvar_estado()
        parar_execucao_automatica()
        simulador = proposta
        tcbs_do_sistema = simulador.tarefas
        atualizar_graficos_e_tabelas()

    def sincronizar_configuracao():
        config_so.update(
            algoritmo=next(nome for nome, classe in ESCALONADORES.items()
                           if isinstance(simulador.algoritmo, classe)),
            quantum=simulador.algoritmo.quantum,
            cpus=simulador.qtde_cpus,
        )
        combo_algoritmo.set(config_so["algoritmo"])
        for campo, chave in ((entry_so_quantum, "quantum"), (entry_so_cpus, "cpus")):
            campo.delete(0, "end")
            campo.insert(0, str(config_so[chave]))
        atualizar_tabela_so()

    def aplicar_config_so():
        """Verifica alterações no algoritmo, quantum e número de CPUs."""
        try:
            nome = combo_algoritmo.get().strip().upper()
            quantum = int(entry_so_quantum.get() or config_so["quantum"])
            cpus = int(entry_so_cpus.get() or config_so["cpus"])
            if quantum < 1 or cpus < 1:
                raise ValueError("Quantum e quantidade de CPUs devem ser maiores que zero.")
            proposta = simulador.criar_proposta()
            proposta.ajustar_cpus(cpus)
            proposta.algoritmo = ESCALONADORES[nome](quantum=quantum)
            proposta.algoritmo.preparar_tarefas(proposta.tarefas)
            aceitar_proposta(proposta)
            sincronizar_configuracao()
            label_status.configure(text="Configurações do SO atualizadas.", text_color="#55FF55")
        except ValueError as erro:
            mostrar_alerta_erro(app, str(erro))

    def salvar_tarefa(criar=False):
        """Cria ou edita uma tarefa sem alterar a simulação em caso de recusa."""
        identificador = entry_id.get().strip()
        campos = (entry_cor, entry_ingresso, entry_duracao, entry_periodo, entry_prazo, entry_eventos)
        cor, ingresso, duracao, periodo, prazo, eventos = (campo.get().strip() for campo in campos)
        estado = entry_estado.get().strip().capitalize()

        try:
            if not identificador:
                raise ValueError("Informe o ID da tarefa.")
            proposta = simulador.criar_proposta()
            tarefa = next((t for t in proposta.tarefas if t.id.lower() == identificador.lower()), None)
            if criar:
                if tarefa is not None:
                    raise ValueError(f"Já existe uma tarefa com o ID {identificador}.")
                tarefa = TCB(identificador, "red", proposta.tempo_global, 1, 1, 1, [])
            elif tarefa is None:
                raise ValueError(f"Tarefa {identificador} não encontrada.")

            if cor:
                try:
                    app.winfo_rgb(cor)
                except TclError:
                    cor = "#" + cor
                    app.winfo_rgb(cor)

            inicio = int(ingresso) if ingresso else tarefa.ingresso
            custo = int(duracao) if duracao else tarefa.duracao
            intervalo = int(periodo) if periodo else tarefa.periodo
            limite = int(prazo) if prazo else (abs(intervalo) or custo if criar else tarefa.prazo)
            if inicio < 0 or custo <= 0 or limite <= 0:
                raise ValueError("Ingresso deve ser não negativo, e duração e prazo devem ser positivos.")

            ativada = proposta.ativacoes.get(tarefa.id, 0) > 0
            servidor_ativo = tarefa.tipo_servidor and proposta.tempo_global > tarefa.ingresso
            if (ativada or servidor_ativo) and (inicio != tarefa.ingresso or intervalo != tarefa.periodo or eventos):
                raise ValueError("Ingresso, período e eventos só podem mudar antes da primeira ativação.")
            if not (ativada or servidor_ativo) and inicio < proposta.tempo_global:
                raise ValueError("O ingresso de uma tarefa nova ou ainda não ativada não pode ficar no passado.")
            if servidor_ativo and (custo != tarefa.duracao or limite != tarefa.prazo):
                raise ValueError("Orçamento e prazo do servidor só podem mudar antes da primeira ativação.")
            if estado and (criar or tarefa.tipo_servidor or estado not in ESTADOS_VALIDOS):
                raise ValueError("Para uma tarefa comum já ativa, use Pronta, Bloqueada ou Concluída.")

            ativas = [o for o in proposta.ocorrencias if o.tarefa is tarefa and o.estado != "Concluída"]
            if estado and not ativas:
                raise ValueError("A tarefa precisa ter uma ocorrência ativa para mudar de estado.")
            for ocorrencia in ativas:
                restante = ocorrencia.tempo_restante + custo - tarefa.duracao
                if restante <= 0 and estado != "Concluída":
                    raise ValueError("A nova duração deve superar o tempo que a ocorrência já executou.")
                ocorrencia.tempo_restante = restante
                ocorrencia.prazo_absoluto = ocorrencia.inicio + limite
                if estado == "Concluída":
                    proposta.concluir_ocorrencia(ocorrencia, proposta.tempo_global)
                elif estado:
                    ocorrencia.estado = estado

            tarefa.cor = cor or tarefa.cor
            tarefa.ingresso = inicio
            tarefa.duracao = custo
            tarefa.periodo = intervalo
            tarefa.prazo = limite
            tarefa.lista_eventos = eventos or tarefa.lista_eventos
            if intervalo < 0:
                tarefa.lista_eventos = tarefa.instantes_esporadicos()
            if criar:
                proposta.tarefas.append(tarefa)
                proposta.ativacoes[tarefa.id] = 0
            if tarefa.tipo_servidor and not servidor_ativo:
                proposta.criar_servidor(tarefa)

            proposta.algoritmo.preparar_tarefas(proposta.tarefas)
            aceitar_proposta(proposta)
            for campo in (entry_id, entry_estado, *campos):
                campo.delete(0, "end")
            label_status.configure(text=f"Tarefa {identificador} salva.", text_color="#55FF55")
        except (ValueError, TclError) as erro:
            mostrar_alerta_erro(app, str(erro))

    def abrir_seletor_de_arquivo():
        nonlocal simulador, tcbs_do_sistema
        caminho = filedialog.askopenfilename(
            title="Selecione o arquivo de configuração",
            filetypes=[("Arquivos de Texto", "*.txt"), ("Todos os Arquivos", "*.*")],
        )
        if not caminho:
            return
        cfg_so, lista_tarefas, erro = validar_configuracao(caminho)
        if erro:
            mostrar_alerta_erro(app, erro)
            return

        try:
            tarefas = [TCB(*valores) for valores in lista_tarefas]
            for tarefa in tarefas:
                try:
                    app.winfo_rgb(tarefa.cor)
                except TclError:
                    raise ValueError(f"Cor inválida para a tarefa {tarefa.id}: {tarefa.cor}.") from None
            algoritmo, quantum, cpus = cfg_so
            proposta = Simulador(tarefas, ESCALONADORES[algoritmo.upper()](int(quantum)), int(cpus))
        except ValueError as erro:
            mostrar_alerta_erro(app, str(erro))
            return

        parar_execucao_automatica()
        simulador = proposta
        tcbs_do_sistema = proposta.tarefas
        sincronizar_configuracao()
        atualizar_graficos_e_tabelas()
        label_status.configure(
            text=f"Arquivo carregado: {Path(caminho).name} | Tarefas: {len(tarefas)}",
            text_color="#55FF55",
        )

    # CONTROLO DE TEMPO DA SIMULAÇÃO
    # -------------------------------------------------------------------------
    execucao_automatica_ativa = False
    chamada_automatica = None

    def retroceder_simulacao():
        """Recua o tempo da simulação em 1 tick, restaurando o estado guardado no histórico."""
        if simulador is None or simulador.tempo_global == 0:
            return
        
        parar_execucao_automatica()
        simulador.carregar_estado(simulador.tempo_global - 1)

        #sincroniza as tarefas da interface com as tarefas restauradas pelo simulador
        nonlocal tcbs_do_sistema
        tcbs_do_sistema = simulador.tarefas
        sincronizar_configuracao()
        atualizar_graficos_e_tabelas()

    def avancar_simulacao():
        """Avança a simulação em 1 tick de relógio e atualiza a interface."""
        if simulador is None:
            mostrar_alerta_erro(app, "Carregue um arquivo de configuração primeiro para iniciar a simulação.")
            return
            
        parar_execucao_automatica()
        simulador.avancar_tick()
        atualizar_graficos_e_tabelas()

    def parar_execucao_automatica():
        nonlocal execucao_automatica_ativa, chamada_automatica
        execucao_automatica_ativa = False
        if chamada_automatica is not None:
            app.after_cancel(chamada_automatica)
            chamada_automatica = None
        btn_auto.configure(text="Execução Automática", fg_color="#8e44ad", hover_color="#732d91")

    def resetar_simulacao():
        """Reinicia no tick zero usando os parâmetros e tarefas atuais."""
        parar_execucao_automatica()
        try:
            carregar_simulador_inicial()
        except ValueError as erro:
            mostrar_alerta_erro(app, str(erro))
            return
        atualizar_graficos_e_tabelas()
        label_status.configure(text="Simulação reiniciada.", text_color="#55FF55")

    def alternar_execucao_automatica():
        nonlocal execucao_automatica_ativa
        if execucao_automatica_ativa:
            parar_execucao_automatica()
            atualizar_graficos_e_tabelas()
        elif simulador is not None and not simulador.finalizado:
            execucao_automatica_ativa = True
            btn_auto.configure(text="Pausar", fg_color="#e74c3c", hover_color="#c0392b")
            executar_loop_automatico()

    def executar_loop_automatico():
        """Processa um lote curto de ticks e devolve o controle à interface."""
        nonlocal chamada_automatica
        chamada_automatica = None
        limite = perf_counter() + 0.015
        while not simulador.finalizado:
            simulador.avancar_tick()
            if perf_counter() >= limite:
                break

        if simulador.finalizado:
            parar_execucao_automatica()
            atualizar_graficos_e_tabelas()
        else:
            chamada_automatica = app.after(1, executar_loop_automatico)

    def atualizar_graficos_e_tabelas():
        """Redesenha todos os componentes visuais do Gantt, tabelas e rótulos de estado."""
        grafico_gantt.desenhar_eixos(tcbs_do_sistema, simulador.tempo_global)
        grafico_gantt.desenhar_execucoes(tcbs_do_sistema, simulador.historico)
        grafico_gantt.desenhar_estados(tcbs_do_sistema, simulador.historico)
        grafico_gantt.desenhar_eventos(tcbs_do_sistema, simulador.eventos_gantt)
        grafico_gantt.desenhar_legenda()       

        label_tick.configure(text=f"Tick atual: {simulador.tempo_global}")
        atualizar_tabela_so()
        atualizar_tabela_tarefas()

        # Interrompe a execução automática e alerta o utilizador se a simulação tiver finalizado
        if getattr(simulador, 'finalizado', False):
            label_status.configure(text="Simulação finalizada!", text_color="#55FF55")
            if execucao_automatica_ativa:
                parar_execucao_automatica()
    
    def exportar_gantt_png():
        """Abre a caixa de diálogo para salvar a imagem PNG do gráfico de Gantt em alta definição."""
        if simulador is None:
            mostrar_alerta_erro(
                app,
                "Exportação não permitida:\nCarregue e execute uma simulação antes de exportar o gráfico."
            )
            return
        caminho = filedialog.asksaveasfilename(
            title="Salvar gráfico de Gantt",
            defaultextension=".png",
            filetypes=[("Imagem PNG", "*.png")]
        )
        if not caminho:
            return
        try:
            grafico_gantt.exportar_png(
                tarefas=tcbs_do_sistema,
                historico=simulador.historico,
                eventos=simulador.eventos_gantt,
                tempo_maximo=simulador.tempo_global,
                caminho=caminho
            )
            label_status.configure(
                text=f"Gráfico exportado com sucesso em:\n{caminho}",
                text_color="#55FF55"
            )
        except Exception as e:
            mostrar_alerta_erro(
                app,
                f"Erro ao exportar o gráfico:\n{str(e)}"
            )

    # -------------------------------------------------------------------------
    # LAYOUT E CONSTRUÇÃO DOS PAINÉIS DA INTERFACE
    # -------------------------------------------------------------------------
    painel_esquerdo = ctk.CTkFrame(app, width=420)
    painel_esquerdo.pack(side="left", fill="both", padx=10, pady=10)

    painel_direito = ctk.CTkFrame(app)
    painel_direito.pack(side="right", fill="both", expand=True, padx=10, pady=10)

    # --- PAINEL ESQUERDO: CONTROLES E FORMULÁRIOS ---
    titulo = ctk.CTkLabel(painel_esquerdo, text="Painel de Controle", font=("Arial", 18, "bold"))
    titulo.pack(pady=(10, 5))

    btn_carregar = ctk.CTkButton(painel_esquerdo, text="Carregar Arquivo .TXT", command=abrir_seletor_de_arquivo)
    btn_carregar.pack(pady=10)

    btn_resetar = ctk.CTkButton(painel_esquerdo, text="Resetar Simulação", command=resetar_simulacao)
    btn_resetar.pack(pady=(0, 5))

    label_status = ctk.CTkLabel(painel_esquerdo, text="Aguardando arquivo...", justify="center", wraplength=320)
    label_status.pack(pady=5)

    frame_scroll_forms = ctk.CTkScrollableFrame(painel_esquerdo)
    frame_scroll_forms.pack(fill="both", expand=True, padx=5, pady=10)

    # 1. Formulário do Sistema Operacional
    lbl_so_titulo = ctk.CTkLabel(
        frame_scroll_forms, 
        text="Configuração do SO", 
        font=("Arial", 14, "bold"),
        wraplength=300,
        anchor="w"
    )
    lbl_so_titulo.pack(fill="x", padx=10, pady=(10, 5))

    ctk.CTkLabel(frame_scroll_forms, text="Algoritmo de Escalonamento:", font=("Arial", 12)).pack(anchor="w", padx=10)
    combo_algoritmo = ctk.CTkOptionMenu(frame_scroll_forms, values=list(ESCALONADORES))
    combo_algoritmo.set(VALORES_PADRAO_SO["algoritmo"])
    combo_algoritmo.pack(fill="x", padx=10, pady=(0, 5))

    ctk.CTkLabel(frame_scroll_forms, text="Quantum:", font=("Arial", 12)).pack(anchor="w", padx=10)
    entry_so_quantum = ctk.CTkEntry(frame_scroll_forms)
    entry_so_quantum.insert(0, str(VALORES_PADRAO_SO["quantum"]))
    entry_so_quantum.pack(fill="x", padx=10, pady=(0, 5))

    ctk.CTkLabel(frame_scroll_forms, text="Quantidade de CPUs:", font=("Arial", 12)).pack(anchor="w", padx=10)
    entry_so_cpus = ctk.CTkEntry(frame_scroll_forms)
    entry_so_cpus.insert(0, str(VALORES_PADRAO_SO["cpus"]))
    entry_so_cpus.pack(fill="x", padx=10, pady=(0, 5))

    btn_aplicar_so = ctk.CTkButton(frame_scroll_forms, text="Aplicar Modificações no SO", command=aplicar_config_so, fg_color="#1f538d")
    btn_aplicar_so.pack(pady=10)

    ctk.CTkFrame(frame_scroll_forms, height=2, fg_color="#333333").pack(fill="x", padx=10, pady=10)

    # 2. Formulário de Edição/Configuração de Tarefas
    lbl_form_titulo = ctk.CTkLabel(
        frame_scroll_forms, 
        text="Adicionar / Modificar Tarefa",
        font=("Arial", 14, "bold"),
        wraplength=300,
        anchor="w"
    )
    lbl_form_titulo.pack(fill="x", padx=10, pady=5)

    def criar_campo(label_text, placeholder=""):
        """Função auxiliar para construir rótulos e campos de texto padronizados."""
        lbl = ctk.CTkLabel(frame_scroll_forms, text=label_text, font=("Arial", 12))
        lbl.pack(anchor="w", padx=10, pady=(5, 0))
        entry = ctk.CTkEntry(frame_scroll_forms, placeholder_text=placeholder, text_color="#FBFFFF")
        entry.pack(fill="x", padx=10, pady=(0, 5))
        return entry

    entry_id = criar_campo("ID da tarefa (obrigatório):", "Ex: T1")
    entry_estado = criar_campo("Novo Estado:", "Pronta, Bloqueada, Concluída")
    entry_cor = criar_campo("Nova Cor:", "Ex: Azul")
    entry_ingresso = criar_campo("Novo Ingresso:", "Ex: 0")
    entry_duracao = criar_campo("Nova Duração:", "Ex: 4")
    entry_periodo = criar_campo("Novo Período:", "Ex: 10")
    entry_prazo = criar_campo("Novo Prazo:", "Ex: 8")
    entry_eventos = criar_campo("Chegadas esporádicas:", "Ex: 0,5,12")

    btn_atualizar = ctk.CTkButton(frame_scroll_forms, text="Salvar Alterações na Tarefa", command=salvar_tarefa, fg_color="#1f538d")
    btn_atualizar.pack(pady=(10, 5))
    btn_adicionar = ctk.CTkButton(frame_scroll_forms, text="Adicionar Tarefa", command=lambda: salvar_tarefa(criar=True))
    btn_adicionar.pack(pady=(0, 10))

    # --- PAINEL DIREITO: TABELAS, VISUALIZAÇÃO GANTT E CONTROLO ---
    lbl_tabela_so = ctk.CTkLabel(painel_direito, text="Configurações Atuais do Sistema Operacional", font=("Arial", 16, "bold"))
    lbl_tabela_so.pack(pady=(10, 5))

    frame_tabela_so_container = ctk.CTkFrame(painel_direito, fg_color="transparent")
    frame_tabela_so_container.pack(fill="x", padx=10, pady=5)

    lbl_tabela_tarefas = ctk.CTkLabel(painel_direito, text="Tabela de Tarefas e Características", font=("Arial", 16, "bold"))
    lbl_tabela_tarefas.pack(pady=(15, 5))

    frame_tabela_tarefas_container = ctk.CTkScrollableFrame(painel_direito)
    frame_tabela_tarefas_container.pack(fill="both", expand=True, padx=10, pady=5)

    # Barra inferior de controlo fixada na parte inferior
    frame_controle = ctk.CTkFrame(painel_direito, fg_color="transparent")
    frame_controle.pack(side="bottom", fill="x", pady=10)

    label_tick = ctk.CTkLabel(frame_controle, text="Tick atual: 0", font=("Arial", 14, "bold"))
    label_tick.pack(side="left", padx=20)

    btn_auto = ctk.CTkButton(frame_controle, text="Execução Automática", command=alternar_execucao_automatica, fg_color="#8e44ad", hover_color="#732d91")
    btn_auto.pack(side="right", padx=10)

    btn_avancar = ctk.CTkButton(frame_controle, text="Avançar Tick", command=avancar_simulacao, fg_color="#27ae60", hover_color="#219150")
    btn_avancar.pack(side="right", padx=10)
    
    btn_retroceder = ctk.CTkButton(frame_controle, text="Retroceder Tick", command=retroceder_simulacao, fg_color="#f39c12", hover_color="#d68910")
    btn_retroceder.pack(side="right", padx=10)

    btn_exportar = ctk.CTkButton(
        frame_controle,
        text="Exportar Gantt (PNG)",
        command=exportar_gantt_png,
        fg_color="#34495e",
        hover_color="#2c3e50"
    )
    btn_exportar.pack(side="right", padx=10)

    # Área do gráfico de Gantt com scrollbar horizontal
    lbl_gantt = ctk.CTkLabel(painel_direito, text="Gráfico de Gantt", font=("Arial", 16, "bold"))
    lbl_gantt.pack(pady=(10, 5))
    
    frame_scroll_gantt = ctk.CTkScrollableFrame(painel_direito, orientation="horizontal", fg_color="transparent")
    frame_scroll_gantt.pack(fill="both", expand=True, padx=10, pady=5)

    # Instanciação do componente do Gráfico de Gantt
    grafico_gantt = GraficoGantt(frame_scroll_gantt)
    grafico_gantt.pack(fill="both", expand=True)

    # Execuções de arranque: renderiza as tabelas e inicializa o simulador
    atualizar_tabela_so()
    atualizar_tabela_tarefas()
    carregar_simulador_inicial()

    # Inicia o loop principal de eventos da interface gráfica
    app.mainloop()

if __name__ == "__main__":
    start_interface()
