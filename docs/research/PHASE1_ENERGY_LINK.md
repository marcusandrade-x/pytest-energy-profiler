# Ligação entre Fase 1 e medição energética

A ligação é opcional no orquestrador e deve ser usada na campanha selecionada
pela Fase 1. Informe `--phase1-audit` e `--phase1-archive` juntos em cada
invocação que inicia ou executa a campanha. O CSV de entrada deve ser o
`energy_candidates.csv` correspondente à auditoria portátil. Use um workspace
novo para uma nova seleção. Os arquivos de seleção e o arquivo da Fase 1 devem
ser preservados, inclusive seu manifesto de arquivo.

Antes de executar projetos, a validação confere candidatos, commits e presença
das evidências preservadas. O workspace guarda `phase1_link.json`, com hashes
das entradas e o caminho do arquivo. Uma seleção ou manifesto diferente exige
outro workspace. Uma seleção parcial deve ser explicitada pelos filtros do CLI.
O manifesto da Fase 1 registra as origens; os caminhos do arquivo portátil são
relativos à raiz do arquivo preservado.

Na seleção de 23/11/2026, reaplicamos a regra de 90% com mínimo absoluto 3,
limitado pelo número observado, às fixtures próprias. A classificação anterior
incluía dependências instaladas em `.venv_ready`. O gerador corrige N e U a
partir dos registros de execução já arquivados e preserva os valores originais
na auditoria. A comparação energética usa a mesma classificação e lista as
definições externas excluídas em `excluded_external_phase1_ids`. A seleção
corrigida contém 137 dos 417 projetos auditados.

Após cada repetição com resultados disponíveis, `phase1_comparison.json` compara
o commit, os IDs de testes da primeira execução normal da Fase 1 e as definições
utilizáveis com os resultados energéticos. As definições são relacionadas por
caminho relativo e nome; ausências e correspondências ambíguas são informadas.
O resumo e o estado da comparação são registrados no status e em `runs.csv`.
`phase1_matched_with_ok_row` conta definições relacionadas com ao menos uma
linha cujo status é `ok`: essa contagem não comprova precisão energética.

Na campanha vinculada, divergências parciais geram `phase1_policy_status=partial`.
Fixtures únicas de U cujas linhas têm somente status `ok` e que aparecem no
resumo são preservadas em `phase1_matched_fixtures.csv` e podem entrar no
consolidado de fixtures se a execução também atender aos demais critérios de
qualidade. As ausentes, ambíguas ou com linhas não `ok` não entram nesse CSV;
as diferenças e fixtures adicionais ficam no relatório. A quantidade relacionada
e U são registradas para calcular cobertura, mas ainda não definem M: o critério
de confiabilidade energética depende da calibração.

Se a comparação falhar ou não restar nenhuma fixture relacionada aproveitável,
a repetição fica em `review` e fora da análise principal. Sempre se preservam
os resultados brutos. Divergências parciais também desabilitam
`phase1_aggregate_eligible`: os totais por fase e escopo da execução inteira
ficam em `rq1_review.csv` e `rq2_scopes_review.csv`, separados de `*_all.csv`.
Esses totais incluem toda a execução, não apenas U. A política é identificada
por versão no workspace; não misture resultados de políticas diferentes.

Uma identidade correspondente não comprova mesmo contexto ou mesmo número de
usos por teste. O relatório não valida automaticamente essas relações nem a
precisão energética; investigue-as antes de comparar valores. Quantitativos
herdados do CSV original de mineração são estáticos e não são o denominador U.

## Calibração e limitações

A suíte `calibration_suite` verifica contratos do profiler, tempos e resultados
esperados de testes, inclusive falhas e fixtures parametrizadas. A aprovação
desse controle não mede a exatidão da energia. Em um controle local com
CodeCarbon 3.3.2, o backend reportou `cpu_load` e RAPL indisponível; valores de
energia não representam uma referência física verificada. Muitas fixtures
duraram menos que o intervalo de amostragem de um segundo. Repetições, caches,
ruído e critérios de confiança precisam ser avaliados separadamente, na máquina
de medição, antes de interpretar valores individuais ou agregados.

O controle `calibration_suite/short_fixture_probe.py` mede setups sintéticos
de 5, 20, 100 e 500 ms de CPU, executados em blocos de uma ou 16 operações,
com um controle de trabalho zero por tamanho de bloco. Rode cada repetição em
um processo novo. `summarize_short_fixture_probe.py` calcula a diferença para
o controle da mesma repetição, divide pelo número de operações e apresenta
mediana, intervalo interquartil e contagem de diferenças positivas.
O controle testa estabilidade para esse tipo de carga. A reinicialização
do processo não limpa os caches do sistema e o ensaio não representa fixtures
de I/O, teardown ou serviços externos.

No laboratório, os oito casos com trabalho tiveram diferença positiva em
todas as seis repetições, frente ao controle sem trabalho do mesmo tamanho
de bloco. Para 5 ms, a mediana foi de 0,0692 J/op em operações isoladas e
0,0700 J/op em blocos de 16. O intervalo interquartil caiu de 0,0407 para
0,00191 J/op, de cerca de 59% para 2,7% da mediana. Em 20 ms, a dispersão
ficou abaixo de 1% da mediana nas duas condições e o bloco também apresentou
dispersão ligeiramente maior. O ganho com agregação depende da carga. As
saídas do ensaio estão em
`/home/phase1runner/workspace/energy-calibration.cgShXbAy/summary.txt`.

Esses resultados sustentam uma leitura descritiva dos setups sintéticos com
`cpu_load`. Eles medem a repetibilidade da estimativa e não estabelecem
exatidão em joules nem um corte universal para fixtures reais. Preserve os
registros de curta duração para análise por faixa de duração. Repetir trabalho
dentro do mesmo setup é um controle de laboratório. Agregar instâncias reais
exige considerar escopo, reutilização e estado de cache.

O baseline e as repetições da campanha vinculada exigem
`--isolation-launcher /caminho/absoluto/sudo_unshare.sh` e execução como
`phase1runner`. Use o helper privilegiado da Fase 1 já instalado no laboratório.
O orquestrador verifica os namespaces, o loopback, a identidade, os limites
do cgroup e o timeout do systemd antes de iniciar a execução. O workspace
registra os hashes do launcher e do helper em `energy_isolation.json`.
Os valores padrão são 9 GiB de RAM e 3 GiB de swap por comando de teste.
O backend energético continua sendo solicitado em modo `cpu_load`.

Antes da amostra real, execute este controle a partir da raiz do repositório.
Ele usa uma cópia do orquestrador acessível ao usuário dedicado e o launcher
instalado para a campanha anterior.

```bash
ENERGY_CTL="$(sudo -u phase1runner mktemp -d /var/tmp/energy-isolation-check.XXXXXXXX)" &&
sudo install -o phase1runner -g phase1runner -m 0644 \
  scripts/energy_orchestrator.py "$ENERGY_CTL/energy_orchestrator.py" &&
sudo -u phase1runner /usr/bin/python3 "$ENERGY_CTL/energy_orchestrator.py" \
  verificar-isolamento --workspace "$ENERGY_CTL" \
  --isolation-launcher /var/tmp/phase1-pilot-b39a78c/phase1/isolators/sudo_unshare.sh
```

O comando exibe a configuração verificada e grava `isolation_preflight.log`.
Use um workspace persistente e acessível a `phase1runner` para os dados da
amostra. O clone e a instalação usam a rede sob a conta dedicada e ficam fora
do namespace e dos limites de cgroup do baseline e da medição.

Use `stage_energy_campaign.py` para preparar a seleção completa e ordenar os
projetos do lote piloto com `--first`. O pacote grava os hashes das origens e
leva apenas os campos dos JSONs de execução lidos pela comparação. O arquivo
original da Fase 1 permanece como evidência completa. O executor
`run_linked_energy_campaign.sh` usa a versão menor de Python registrada para
cada projeto e mantém duas repetições em série. Execute com
`--max-projects-this-run 5` para o lote inicial e repita sem esse argumento
para processar os projetos pendentes no mesmo manifesto. O executor verifica
o espaço antes de cada projeto e pausa abaixo de 10 GiB livres.
