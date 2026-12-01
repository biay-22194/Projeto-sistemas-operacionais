import re

from structs import ESCALONADORES, TCB


def validar_configuracao(caminho_selecionado):
    """Lê os parâmetros do SO e das tarefas, preservando os campos vazios."""
    try:
        with open(caminho_selecionado, encoding="utf-8-sig") as arquivo:
            linhas = [(n, l.strip()) for n, l in enumerate(arquivo, 1) if l.strip()]
    except (OSError, UnicodeError) as erro:
        return None, None, f"Erro ao ler arquivo: {erro}"

    if len(linhas) < 2:
        return None, None, "O arquivo deve conter a configuração do SO e pelo menos uma tarefa."

    numero, cabecalho = linhas[0]
    try:
        campos = cabecalho.removesuffix(";").split(";")
        if len(campos) > 3:
            raise ValueError("informe até 3 parâmetros do SO")
        algoritmo, quantum, cpus = (
            valor.strip() or padrao
            for valor, padrao in zip(campos + [""] * (3 - len(campos)), ("RM", "2", "1"))
        )
        if algoritmo.upper() not in ESCALONADORES:
            raise ValueError(f"algoritmo inválido: {algoritmo}")
        if int(quantum) <= 0 or int(cpus) <= 0:
            raise ValueError("quantum e quantidade de CPUs devem ser maiores que zero")
    except ValueError as erro:
        return None, None, f"Erro na linha {numero}: {erro}."

    tarefas = []
    ids = set()
    for numero, linha in linhas[1:]:
        campos = linha.removesuffix(";").split(";", 6)
        campos = [campo.strip() for campo in campos]
        campos.extend([""] * (7 - len(campos)))
        identificador, cor, ingresso, duracao, periodo, prazo, eventos = campos
        identificador = identificador.lower()

        try:
            if not identificador:
                raise ValueError("informe o ID da tarefa")
            if identificador in ids:
                raise ValueError(f"ID duplicado: {identificador}")
            ingresso = int(ingresso or 0)
            duracao = int(duracao or 1)
            periodo = int(periodo or duracao)
            prazo = int(prazo or abs(periodo) or duracao)
            if ingresso < 0 or duracao <= 0 or prazo <= 0:
                raise ValueError("ingresso deve ser não negativo, e duração e prazo devem ser positivos")
            if periodo < 0:
                eventos = TCB(identificador, cor, ingresso, duracao, periodo, prazo, eventos).instantes_esporadicos()
        except ValueError as erro:
            return None, None, f"Erro na linha {numero}: {erro}."

        ids.add(identificador)
        cor = (cor or "red").lower()
        if re.fullmatch(r"[0-9a-f]{6}", cor):
            cor = "#" + cor
        tarefas.append([identificador, cor, ingresso, duracao, periodo, prazo, eventos or "[]"])

    return [algoritmo.lower(), quantum, cpus], tarefas, None
