# CustoEnergicoFixtures

Framework de mineração de repositórios e medição dinâmica de consumo energético para suítes de teste Python (`pytest`). O projeto mantém métricas estáticas de código e produz contagens dinâmicas de itens de teste e fixtures observadas pelo pytest, além de orquestrar medições empíricas de energia em nível de *fixtures* e fases de teste com o `CodeCarbon`.

## Resultados da campanha

A pesquisa auditou 417 projetos, selecionou 137 candidatos à medição e obteve duas repetições utilizáveis em 71 projetos. O relatório apresenta a cobertura de 4.273 fixtures, a participação de setup e teardown na energia estimada e as limitações identificadas. [Resultados, tabelas e reprodução dos cálculos](publication/energy-137/README.md) · [Fluxo da pesquisa](docs/RESEARCH_WORKFLOW.md)

## Funcionalidades
- **Mineração Estática:** SLOC de Python com `cloc` (separando arquivos de teste e produção) e estimativas AST de funções de teste e definições de *fixtures*, sem instanciar ambientes.
- **Inventário dinâmico:** contagem independente de itens coletados e fixtures registradas pelo pytest; falhas e proveniência ficam explícitas.
- **Orquestração Dinâmica:** Gerenciamento automático de clonagem em paralelo, criação de *venvs* isolados, instalação de dependências e filtragem de repositórios através de execuções de *baseline*.
- **Energy Profiler:** Plugin customizado para `pytest` que afere o consumo de energia segmentado (setup, test body, teardown) e amortizado por uso de *fixture*.
- **Isolamento de Dados:** Estrutura organizada para separar *scripts* de análise, dados de entrada e diretórios de execução pesada (ignorados no versionamento).

## Estrutura do Projeto
```text
CustoEnergicoFixtures/
├── scripts/
│   ├── static_inventory.py          # Métricas estáticas/AST dos candidatos em candidates.txt
│   ├── dynamic_inventory.py         # inventário dinâmico independente por projeto
│   ├── pytest_inventory_probe.py    # plugin pytest do inventário dinâmico
│   ├── repo_miner.py                # Descoberta opcional de candidatos no GitHub
│   ├── energy_orchestrator.py       # Orquestrador de clones e execuções dinâmicas
│   ├── phase1_catalog*.py            # Catálogo AST e preparação da amostra
│   ├── phase1_dynamic_launcher.py    # Executor do piloto de viabilidade
│   └── phase1_runner.py              # Preflight e execução sob isolamento
├── tools/
│   └── fixture_energy_profiler.py   # Plugin profiler de energia para o pytest
├── calibration_suite/                # Contratos e calibração do profiler
├── configs/                          # Parâmetros padrão documentados da Fase 1
├── tests/phase1/                     # Testes unitários do tooling da Fase 1
├── requirements.txt                   # Dependências Python do tooling/profiler
├── docs/
│   └── projeto_ic_original.pdf       # Proposta que originou o estudo
├── phase1/
│   ├── README.md                     # Índice e convenções da Fase 1
│   ├── docs/                         # Pré-registro, decisões, análises e guias
│   ├── data/
│   │   ├── catalog/                  # Inventário AST e status dos projetos
│   │   ├── pilot/                    # Amostra e auditoria
│   │   └── catalog/archive/          # Snapshots antigos e parciais preservados
│   ├── controls/                     # Projetos de controle do piloto
│   └── isolators/                    # Launchers e helper de rede
├── input_data/
│   ├── mined_projects.csv           # Inventário legado com contagens AST
│   ├── dynamic_inventory.csv        # Saída prevista do inventário dinâmico, quando gerada
│   ├── candidates.txt               # URLs para static_inventory.py
│   ├── mini_lote.csv                # Lote reduzido para validação manual do catálogo
│   └── github_pytest_search.csv     # Saída opcional de repo_miner.py
└── workspace/                       # Clones, logs e saídas locais; ignorado pelo Git
```

O mapa detalhado da Fase 1, incluindo os caminhos dos arquivos vigentes e o
fluxo de execução, está em [`phase1/README.md`](phase1/README.md). Saídas grandes
de execução ficam em `workspace/` ou no diretório de artefatos configurado para
a máquina, não junto ao código versionado. A proposta original está em
[`docs/projeto_ic_original.pdf`](docs/projeto_ic_original.pdf); os critérios
experimentais atuais estão no pré-registro da Fase 1.

O [mapa dos scripts](scripts/README.md) explica a função de cada componente e
quais ferramentas analisam artefatos já produzidos.

O [fluxo da pesquisa e a política de dados](docs/RESEARCH_WORKFLOW.md) registram
o estado atual, as pendências da medição e a organização persistente dos artefatos.

## Tecnologias e Ferramentas
- Python 3.x
- [cloc](https://github.com/AlDanial/cloc) (Count Lines of Code)
- [CodeCarbon](https://codecarbon.io/) (Estimativa de emissões e energia)
- [pytest](https://docs.pytest.org/) (Framework de testes)
- Bibliotecas internas: `ast`, `subprocess`, `csv`, `requests`

## Como executar

O repositório inclui `input_data/mined_projects.csv`, o inventário legado com contagens AST. `scripts/dynamic_inventory.py` usa suas URLs e metadados, clona cada projeto e coleta dinamicamente os itens e fixtures registrados pelo pytest, sem depender da Phase 1. Ele grava `input_data/dynamic_inventory.csv` e um CSV separado com SHA e proveniência. Os caminhos padrão dos scripts são ancorados na pasta do projeto, então não dependem do diretório atual do terminal.

### 1. Preparação do Sistema
Instale o utilitário `cloc` no seu sistema operacional (necessário para a análise estática):
```bash
sudo apt install cloc  # Debian/Ubuntu/Mint
sudo dnf install cloc  # Fedora
```

### 2. Ambiente Virtual e Dependências
Crie o ambiente virtual e instale as bibliotecas necessárias:
```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Para preparar outra máquina Linux para a execução do piloto isolado, siga
[`phase1/docs/SETUP_NEW_DEVICE.md`](phase1/docs/SETUP_NEW_DEVICE.md). O arquivo
`requirements.txt` instala dependências Python; ele não instala os binários do
sistema, o usuário dedicado nem a configuração de namespaces/rede.

Os controles isolados também requerem Linux, `systemd`/cgroups, `unshare`,
`ip`, `setpriv`, `sudo` e o helper e sudoers instalados conforme o guia. A
instalação do projeto precisa de `prlimit` (util-linux) e acesso à rede; as
fases pytest só são liberadas após os controles de isolamento. O limite
`prlimit --as` da instalação é **por processo e de memória virtual**, não é um
limite agregado de RAM ou swap. A configuração do host e os limites de cgroup
devem ser validados na máquina de laboratório.

### Configuração e verificação local

Os parâmetros padrão estão em [`configs/phase1_default.json`](configs/phase1_default.json).
A precedência é **CLI > `PHASE1_CONFIG_*` > arquivo**. `PHASE1_STORAGE_ROOT`
define a base dos artefatos e caches quando os respectivos caminhos não são
informados; o padrão histórico permanece `/var/tmp`. `.env.example` documenta
nomes de variáveis, mas não é carregado automaticamente. O diretório do projeto
e o arquivo de configuração precisam estar acessíveis ao usuário dedicado.
Para reproduzir uma execução registre, além do commit, o fingerprint, parâmetros
efetivos e ambiente; intervalos em `requirements.txt` não fixam todas as versões.

Verificação unitária sem root e sem rede:

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest -q tests/phase1
python scripts/phase1_dynamic_launcher.py --help
python scripts/generate_pilot.py --help
```

A matriz de calibração e o preflight privilegiado têm requisitos próprios e não
são cobertos por esses comandos. A diferença entre os catálogos AST está em
[`docs/research/CATALOG_SEMANTICS.md`](docs/research/CATALOG_SEMANTICS.md).

Para reproduzir a amostra piloto em um destino novo, passe `--output` e
`--audit` a `scripts/generate_pilot.py`. Não sobrescreva os CSVs históricos. A
seleção exige revisão das divergências catalogadas; na verificação local, a
amostra só foi gerada após reconhecer explicitamente a divergência `needle`:

```bash
REVIEW_DIR="$(mktemp -d)"
python scripts/generate_pilot.py \
  --output "$REVIEW_DIR/sample.csv" \
  --audit "$REVIEW_DIR/audit.csv" \
  --acknowledge-zero-fixture needle
```

Esse reconhecimento reflete apenas a revisão da versão de dados existente;
revise-o novamente se a entrada mudar. `/tmp` aqui é uma área descartável de
verificação, não o destino para evidências da pesquisa.

Para preservar evidências, `scripts/archive_research_artifacts.py` cria uma
cópia nova com `archive_manifest.json` e `SHA256SUMS`; os caminhos, omissões e
condições de acesso estão no [fluxo da pesquisa](docs/RESEARCH_WORKFLOW.md).
O arquivo é verificado novamente com `sha256sum -c SHA256SUMS` dentro do
diretório de destino. A cópia não remove as origens nem substitui backup externo.

### 3. Fluxo de Execução

**Campanha de Medição de Energia (Principal)**
O comando abaixo ilustra o orquestrador e seu CSV de entrada. Antes da campanha
energética da pesquisa, é necessário concluir e validar a seleção pela Fase 1,
a correspondência das fixtures e a calibração das medições:
```bash
python scripts/energy_orchestrator.py rodar --resultados input_data/dynamic_inventory.csv --workspace workspace --reps 2 --jobs 2 --timeout-factor 8.0
```
Para a campanha selecionada pela Fase 1, use as opções `--phase1-audit` e
`--phase1-archive` descritas em [Ligação entre Fase 1 e medição energética](docs/research/PHASE1_ENERGY_LINK.md).
Esse vínculo registra a comparação por repetição; ele não substitui a
validação da calibração nem a verificação do isolamento energético.
O CSV de entrada padrão do orquestrador é `input_data/dynamic_inventory.csv` e o profiler padrão é `tools/fixture_energy_profiler.py`. Os resultados consolidados serão gerados em `workspace/resultados/`, incluindo contagens e cobertura agregadas de fixtures por repetição.

**Geração do inventário dinâmico por projeto**
O inventário dinâmico é uma etapa independente anterior à Phase 1 e à medição de energia. Para cada URL, cria um ambiente descartável com perfis de dependência de teste/desenvolvimento, tenta as versões Python configuradas e executa duas coletas `pytest --collect-only`. Não executa os testes nem mede energia. Exemplo conservador, com um projeto por vez:
```bash
python scripts/dynamic_inventory.py \
  --input input_data/mined_projects.csv \
  --output input_data/dynamic_inventory.csv \
  --workspace workspace/dynamic_inventory \
  --workers 1
```
O executável `uv` precisa estar no `PATH`; para usar `venv`/`pip` do sistema, passe `--uv ""` e garanta que as versões informadas em `--python-candidates` estejam instaladas localmente.
`num_tests` é o número de IDs distintos coletados pelo pytest, preenchido quando as duas coletas terminam sem erros e têm os mesmos IDs. `num_fixtures` conta definições de fixture do próprio repositório registradas pelo pytest nas mesmas condições; fixtures declaradas mas não reconhecidas/registradas pela suíte não entram nesse universo. Valores parciais ou instáveis ficam vazios no CSV principal e são preservados na proveniência. O `dynamic_inventory_provenance.csv` guarda SHA, versão Python, estratégia de instalação, estado das coletas e hashes dos conjuntos de IDs. O orquestrador exige esse sidecar para medir o mesmo commit. O profiler de energia reporta, separadamente, quantas fixtures foram registradas, acionadas e tiveram ao menos uma linha de energia com status `ok`.

O analyzer salva um checkpoint por projeto e pode retomar após interrupção com `--resume`. O padrão `--workers 1` limita a concorrência; aumente-o apenas quando a máquina tiver memória e disco suficientes. Para inspecionar erros de instalação/coleta, consulte `workspace/dynamic_inventory/projects/*/project_result.json`.

**(Opcional) Mineração de Novos Repositórios**
Para calcular as métricas estáticas de novos projetos, adicione uma URL GitHub por linha em `input_data/candidates.txt` e rode:
```bash
python scripts/static_inventory.py
```
O `static_inventory.py` grava/atualiza `input_data/mined_projects.csv` com as métricas estáticas e AST. O inventário dinâmico usa esse CSV como entrada e grava sua saída em outro arquivo, sem sobrescrevê-lo. A descoberta automática de candidatos no GitHub é uma etapa separada e opcional: `python scripts/repo_miner.py` grava `input_data/github_pytest_search.csv`, que contém evidências de uso do pytest, não as métricas do projeto. Copie as URLs escolhidas para `candidates.txt` antes de analisá-las.

**(Opcional) Calibração do profiler**
Na pasta do projeto, execute a matriz de versões do pytest com:
```bash
./calibration_suite/contract_matrix.sh
```
Ela instala versões isoladas do pytest via `uv` e executa a suíte de calibração com o profiler em `tools/`.
