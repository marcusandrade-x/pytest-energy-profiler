# Mapa dos scripts

Este diretório contém pontos de entrada e componentes carregados por eles. Os
caminhos atuais também são usados por campanhas e instalações existentes.

## Inventário dos projetos

| Arquivo | Papel |
| --- | --- |
| `repo_miner.py` | Busca candidatos no GitHub. |
| `static_inventory.py` | Produz métricas estáticas, incluindo contagens baseadas em AST. |
| `dynamic_inventory.py` | Inventário dinâmico independente: itens coletados e fixtures registradas pelo pytest. |
| `pytest_inventory_probe.py` | Plugin pytest que coleta os identificadores para o inventário dinâmico. |

Contagens estáticas e dinâmicas têm definições diferentes. A coleta dinâmica
depende do ambiente e pode ser parcial; consulte seus registros de proveniência
antes de comparar valores.
Quando a entrada contém `commit_sha`, o inventário tenta coletar aquele commit;
sem ele, registra o HEAD clonado. As contagens são relativas à coleta naquele
ambiente. Fixtures observadas, utilizáveis e medidas são conjuntos de etapas
posteriores e não são inferidos por `--collect-only`.

## Fase 1: catálogo e campanha

| Arquivo | Papel |
| --- | --- |
| `phase1_catalog.py` | Funções para o catálogo estático. |
| `phase1_catalog_batch.py` | Ferramentas para processamento em lote do catálogo. |
| `generate_pilot.py` | Seleção auditável da amostra piloto. |
| `phase1_dynamic_launcher.py` | Coordena instalação, coleta, execuções e checkpoints. |
| `phase1_runner.py` | Executa os controles de isolamento. |
| `phase1_network_check.py` | Verifica rede e identidade dentro do isolamento. |
| `phase1_probe.py` | Plugin pytest que registra coleta e eventos de fixtures. |
| `run_guarded_pilot.sh` | Wrapper para execução protegida do piloto. |

O launcher, os controles e o plugin são componentes separados porque são
executados em processos e contextos distintos. As regras, os comandos e as
limitações estão em [Fase 1](../phase1/README.md) e na documentação vinculada.

## Análise e medição

| Arquivo | Papel |
| --- | --- |
| `archive_research_artifacts.py` | Copia evidências para um arquivo novo e verifica checksums, sem excluir os originais. |
| `phase1_dependency_failure_analysis.py` | Agrupa falhas de instalação dos artefatos. |
| `phase1_isolation_failure_analysis.py` | Agrupa falhas dos controles de isolamento. |
| `phase1_pilot_eligibility_analysis.py` | Analisa N/U e sensibilidade dos critérios K/p. |
| `phase1_energy_manifest.py` | Gera a seleção por projeto e uma auditoria a partir dos relatórios finais da Fase 1. |
| `phase1_measurement_audit.py` | Compara evidências preservadas da Fase 1 com uma execução do profiler. |
| `validate_phase1_energy_inputs.py` | Confere URLs, commits e disponibilidade dos artefatos dos candidatos à medição. |
| `energy_orchestrator.py` | Coordena ambientes e execuções de medição energética. |

O plugin de medição está em [`tools/fixture_energy_profiler.py`](../tools/fixture_energy_profiler.py).
As análises de campanha usam artefatos existentes; seus resultados dependem da
completude desses registros e não corrigem automaticamente projetos com falhas.
