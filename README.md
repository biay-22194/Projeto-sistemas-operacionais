# Simulador Visual de Escalonamento de Tarefas — Projeto A

Projeto acadêmico de **Sistemas Operacionais**, desenvolvido em **Python**, para simular tarefas periódicas, aperiódicas e esporádicas em uma ou mais CPUs. A aplicação permite acompanhar a execução por ticks, comparar **RM**, **EDF** e **FIFO** e visualizar o resultado em um **gráfico de Gantt**.

## Funcionalidades

- Importação de arquivos de configuração `.txt` com parâmetros do sistema e das tarefas.
- Representação das tarefas por estruturas do tipo **TCB (Task Control Block)**.
- Escalonamento por **RM** (prioridade associada ao período) e **EDF** (prioridade associada ao prazo absoluto mais próximo).
- Simulação por ticks, com chegada e ativação periódica de tarefas, limitada a **10 ativações por tarefa periódica**.
- Execução em **múltiplas CPUs**, com preempção, controle de quantum e registro da ociosidade.
- Acompanhamento dos estados das tarefas: **Nova, Pronta, Executando, Bloqueada e Concluída**.
- Atendimento de tarefas aperiódicas e esporádicas por servidores BS, PS, DS e SS.
- Teste de escalonabilidade ao carregar um arquivo, incluir ou editar uma tarefa, ou alterar o escalonador, quantum ou número de CPUs.
- Identificação de eventos de **chegada, conclusão e perda de prazo**.
- Interface gráfica para alterar parâmetros do sistema e características das tarefas, com mensagens de validação.
- Execução passo a passo ou automática, com possibilidade de pausar e **retroceder ticks**.
- Armazenamento de estados anteriores (*snapshots*) e continuação após alterações.
- Gráfico de Gantt com cores, identificação de CPUs, estados e marcadores de eventos.
- **Exportação do gráfico completo para PNG**, inclusive em simulações longas.

## Tecnologias e dependências

- Python 3
- Tkinter (interface gráfica básica)
- [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter) (componentes da interface)
- [CTkTable](https://github.com/Akascape/CTkTable) (tabelas)
- [Pillow](https://pillow.readthedocs.io/) (exportação para PNG)

O Tkinter costuma vir com instalações de Python para Windows; em algumas distribuições Linux, pode ser necessário instalar o pacote do sistema (`python3-tk`).

## Rodar no Linux Mint

Baixe a branch `projeto-B` e abra um terminal na pasta que contém `main.py`. Use Python 3.10 ou superior. Se o Tkinter ou a criação do ambiente virtual não estiverem disponíveis, instale `python3-tk` e `python3-venv`.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py
```

Clique em **Carregar Arquivo .TXT** e selecione `teste_projeto_b.txt` para experimentar. Para exportar o Gantt em PNG no Mint, instale o Ghostscript com `sudo apt install ghostscript`.


## Formato do arquivo de configuração

O simulador lê um arquivo de texto com **campos separados por ponto e vírgula (`;`)**. A primeira linha configura o sistema; as linhas seguintes descrevem as tarefas.

**Primeira linha:**

```text
algoritmo;quantum;quantidade_cpus
```

- `algoritmo`: `rm`, `edf` ou `fifo`.
- `quantum`: inteiro maior que zero.
- `quantidade_cpus`: inteiro maior que zero.

**Demais linhas:**

```text
id;cor;ingresso;duracao;periodo;prazo;lista_eventos
```

- `id`: identificador único da tarefa.
- `cor`: nome de cor reconhecido pela interface (por exemplo, `red`, `blue`, `green`) ou código hexadecimal válido.
- `ingresso`: tick inicial de chegada (não negativo).
- `duracao`: quantidade de ticks de CPU exigidos por ativação (maior que zero).
- `periodo`: positivo para tarefas periódicas; zero para tarefas aperiódicas que chegam uma vez; negativo para tarefas esporádicas, cujo intervalo mínimo é o valor absoluto desse campo.
- `prazo`: prazo relativo para concluir cada ativação (maior que zero).
- `lista_eventos`: para tarefas esporádicas, contém os instantes de chegada relativos ao ingresso, separados por vírgulas. Uma tarefa com ingresso `10`, período `-5` e lista `0,5,12` chega nos ticks `10`, `15` e `22`. Para as demais tarefas, use `[]`.

**Exemplo (`exemplo.txt`):**

```text
rm;2;2
A;red;0;2;5;5;[]
B;blue;0;3;10;10;[]
C;green;0;1;8;8;[]
```

O prazo absoluto de cada ativação é calculado a partir do instante dessa ativação mais o prazo relativo. O programa registra uma perda de prazo caso a ocorrência ainda não tenha sido concluída quando o prazo é atingido.

## Servidores e teste de escalonabilidade

Use um ID com prefixo e número inteiro, como `BS1`, `PS1`, `DS1` ou `SS1`. O ingresso define quando o servidor pode começar a atender, a duração define o orçamento de CPU e o período controla a reposição. Para BS, PS e DS, o prazo limita a janela de atendimento de cada período. Para SS, o prazo relativo é usado na prioridade EDF durante o atendimento.

| Servidor | Política |
|---|---|
| BS | Usa somente CPUs que ficariam ociosas, dentro do orçamento da janela. |
| PS | Repõe o orçamento no início de cada período e descarta a sobra assim que a fila fica vazia. |
| DS | Repõe o orçamento no início de cada período e pode usar a sobra até o fim da janela. |
| SS | Preserva a sobra e repõe cada tick consumido um período após o uso. A reposição por tick é a variante conservadora usada neste simulador. |

Os servidores compartilham uma fila. Um servidor retira um pedido enquanto o atende. Se deixar de executar, o pedido volta a ficar disponível. O Gantt usa borda grossa para o servidor e borda tracejada para a tarefa atendida, com o mesmo número de CPU nos dois blocos.

A admissão soma a utilização das tarefas periódicas e dos servidores que reservam CPU. Em seguida, simula a carga configurada até o fim e recusa a configuração se uma ocorrência perder o prazo. O teste cobre as dez ativações das tarefas periódicas, a chegada única das aperiódicas, os instantes fornecidos para as esporádicas e a política dos servidores. Para alterações durante a execução, o teste parte do tick atual.

Carregue `teste_projeto_b.txt` na interface para ver um exemplo misto. No formulário, use **Adicionar Tarefa** para incluir uma tarefa ou servidor durante a execução.

## Como utilizar

1. Execute `main.py`.
2. Clique em **Carregar Arquivo .TXT** e selecione uma configuração.
3. Confira o algoritmo, o quantum, o número de CPUs e as tarefas cadastradas.
4. Use **Avançar Tick** para simular uma unidade de tempo, ou **Execução Automática** para avançar continuamente; o botão permite pausar.
5. Acompanhe os estados na tabela e as execuções no gráfico de Gantt.
6. Use **Retroceder Tick** para consultar estados anteriores. É possível editar características de tarefas e prosseguir a partir do estado restaurado.
7. Clique em **Exportar Gantt (PNG)** para escolher o local de salvamento da imagem.

## Interpretação do gráfico de Gantt

- **Retângulos coloridos:** execução de uma tarefa; o número indica a CPU utilizada.
- **Contorno com `P`:** tarefa pronta.
- **Retângulo cinza com `X`:** tarefa bloqueada.
- **Triângulo verde:** chegada/ativação.
- **Marcador azul:** conclusão.
- **`X` vermelho:** perda de prazo.

As tarefas são organizadas por identificador no eixo vertical; o eixo horizontal representa os ticks da simulação.

## Testes manuais do Projeto A

Durante a revisão final, foram executados testes manuais de:

| Categoria | Casos verificados |
|---|---|
| Escalonamento | RM e EDF; chegada de tarefa mais prioritária; preempção |
| Multiprocessamento | Execução com duas CPUs e tarefas concorrentes |
| Prioridades | Empate em RM e preferência por tarefa já em execução |
| Prazos | Detecção de perda de deadline e continuidade da tarefa |
| Entradas inválidas | Algoritmo inválido, zero CPUs, quantum nulo/negativo, duração nula/negativa, período negativo, prazo zero, campos faltantes, valor não numérico e arquivo vazio |
| Identificadores | Teste com IDs diferentes; foi adicionada validação para IDs repetidos, cuja rejeição deve ser confirmada na revisão final |
| Histórico | Retrocesso, edição da cor e da duração, continuação e recálculo do histórico após edição |
| Exportação | Gantt em PNG e exportação de simulação longa, com verificação visual dos ticks, CPUs e marcadores |

Os testes confirmam os **cenários executados**, mas não substituem uma bateria automatizada de testes nem garantem ausência de defeitos em todos os casos possíveis.

## Estrutura do projeto

```text
Projeto-sistemas-operacionais/
├── main.py          # Ponto de entrada
├── interface.py     # Interface e controles do usuário
├── simulator.py     # Relógio, ocorrências, CPUs, histórico e eventos
├── servidores.py    # Orçamentos e reposições dos servidores
├── structs.py       # TCB e algoritmos RM/EDF
├── utils.py         # Leitura e validação dos arquivos .txt
├── gantt.py         # Desenho e exportação do gráfico
├── teste_*.txt      # Configurações de teste (quando presentes)
└── README.md        # Documentação
```

## Observações

- Os resultados podem depender das características das tarefas, dos prazos e da quantidade de CPUs.
- O projeto foi desenvolvido para fins didáticos, como representação simplificada de conceitos de escalonamento de Sistemas Operacionais.
