# Isolamento e execução dos controles

`phase1_runner.py` recebe um launcher como vetor JSON, sem avaliar uma string
como shell. O protocolo do launcher é:

```text
LAUNCHER -- COMANDO ARGUMENTOS...
```

O launcher `sudo_unshare.sh` chama um helper root-owned fixo. O helper cria uma
unit transitória do systemd por comando, com `MemoryHigh`, `MemoryMax` e
`MemorySwapMax`, e nela cria os namespaces de rede/PID, ativa `lo`, limpa grupos
suplementares e executa o comando como `phase1runner`. O supervisor do piloto
permanece fora dessa unit. Se o limite causar OOM, o systemd encerra o grupo do
comando, o helper informa `PHASE1_CGROUP_OOM=1` e o launcher grava um checkpoint
`project_oom_terminated` antes de avançar. Os padrões são 9 GiB de RAM e 3 GiB
de swap por comando pytest (`--project-memory-max-gib` aceita 1–9 GiB e
`--project-swap-max-gib` aceita 0–8 GiB); `MemoryHigh` começa a pressionar em
8 GiB.
Isso limita coleta, setup-plan, setup-only e execuções pytest. A instalação de
dependências usa separadamente `prlimit --as` por processo, sem isolamento de
rede; não há limite agregado do cgroup para a árvore de instalação. Esse limite
de memória virtual herdado pelos filhos não é equivalente a RAM ou swap físico.
O timeout de parede do comando também é propagado à unit via `RuntimeMaxSec`; ao
atingi-lo, systemd encerra o cgroup completo, o helper informa
`PHASE1_CGROUP_TIMEOUT=1` e o launcher registra a fase como timeout. Assim,
encerrar o cliente `systemd-run` não deixa o pytest isolado rodando em segundo
plano nem bloqueia a drenagem de stdout/stderr.

O usuário de estudo não recebe permissão geral para
`sudo` ou `unshare`; o sudoers autoriza somente o helper instalado em
`/usr/local/sbin/phase1-netns-root`.

Instale o helper e a regra restrita com um administrador:

```bash
sudo install -o root -g root -m 0755 phase1/isolators/phase1-netns-root /usr/local/sbin/phase1-netns-root
sudo install -o root -g root -m 0440 phase1/isolators/phase1runner.sudoers /etc/sudoers.d/phase1runner-netns
sudo visudo -cf /etc/sudoers.d/phase1runner-netns
```

O helper confirma que os UID/GID solicitados são os de `phase1runner`, valida
uma lista fixa de variáveis de ambiente, configura `lo` como root e só depois
faz `setpriv --clear-groups` antes de executar o argv recebido. O arquivo
instalado precisa permanecer gravável apenas por root. O host precisa usar
systemd com suporte a `MemoryHigh=`, `MemoryMax=`, `MemorySwapMax=` e
`OOMPolicy=kill`, além de `systemd-run --expand-environment=no` (systemd 254+);
essa opção preserva as expansões `${...}` destinadas ao Bash dentro do helper.
Se a unit limitada não puder ser criada, o helper falha sem executar o comando
do projeto.

## Preparação fora do executor

Crie um usuário de estudo sem segredos e sem associação ao grupo `docker`.
Garanta que o workspace de Fase 1 e o ambiente virtual sejam graváveis por ele.
Instale o ambiente dos controles pela rede, em etapa separada, usando o launcher
`study_user.sh`:

```bash
export PHASE1_RUN_UID="$(id -u phase1runner)"
export PHASE1_RUN_GID="$(id -g phase1runner)"
mkdir -p workspace/phase1
sudo chown "$PHASE1_RUN_UID:$PHASE1_RUN_GID" workspace/phase1
export PHASE1_HOME="$PWD/workspace/phase1/home"
export PHASE1_TMPDIR="$PWD/workspace/phase1/tmp"
mkdir -p "$PHASE1_HOME" "$PHASE1_TMPDIR"
sudo chown "$PHASE1_RUN_UID:$PHASE1_RUN_GID" "$PHASE1_HOME" "$PHASE1_TMPDIR"
phase1/isolators/study_user.sh -- python3 -m venv workspace/phase1/control-venv
phase1/isolators/study_user.sh -- workspace/phase1/control-venv/bin/python -m pip install -r phase1/controls/requirements.txt
```

Scripts de build de pacotes podem executar durante a instalação; por isso ela
roda como o usuário dedicado, com `HOME`/`TMPDIR` isolados e ambiente mínimo,
sem tokens e sem grupo Docker. A instalação tem rede e não conta como teste de
rede isolada.

## Validar antes do piloto

```bash
export PHASE1_RUN_UID="$(id -u phase1runner)"
export PHASE1_RUN_GID="$(id -g phase1runner)"
python3 scripts/phase1_runner.py \
  --isolation-launcher-json '["/caminho/absoluto/phase1/isolators/sudo_unshare.sh"]' \
  --python "$PWD/workspace/phase1/control-venv/bin/python" \
  --run-uid "$PHASE1_RUN_UID" --run-gid "$PHASE1_RUN_GID" \
  --workspace "$PWD/workspace/phase1-validation"
```

Execute o runner sob o usuário dedicado (`sudo -u phase1runner ...`); ele se
recusa a iniciar quando UID/GID efetivos não correspondem aos argumentos. Assim,
workspace, HOME temporário, dependências e arquivos de controle pertencem ao
mesmo usuário sem segredos.

O runner executa os controles de UID/grupos, loopback, saída externa e socket
Docker; testa duas coletas, fixture positiva com `--setup-only`, servidor local,
fixture dependente de serviço externo e teste assíncrono. Os comandos pytest são
todos enviados pelo mesmo launcher. Qualquer controle reprovado resulta em
código de saída diferente de zero e impede a liberação do piloto. O relatório é
salvo em `workspace/phase1-validation/validation/isolation_validation.json`.

`phase1-netns-root` também cria um namespace PID e monta `/proc` dentro dele.
O processo de teste permanece com UID não-root. O controle Docker verifica
conexão real ao socket; limpar grupos, por si só, não é considerado prova de
isolamento do socket.

## Smoke check do launcher dinâmico

`scripts/phase1_dynamic_launcher.py` no modo normal primeiro executa
`phase1_runner.py`; se qualquer controle falhar, não clona nem executa projeto.
Com os controles aprovados, clona apenas o primeiro projeto da amostra (ou o
`--project-id` indicado), fixa o SHA e tenta instalar dependências. Cada estratégia usa um
`.venv_attempt_N` novo e um cache `uv` separado, sob o usuário dedicado e com
timeout de 20 minutos. A ordem é `.[test]`, `.`, `requirements-test.txt`,
`requirements-dev.txt` e `requirements.txt`, considerando somente manifests
presentes. Após instalar o projeto, instala as ferramentas de coleta; a primeira
tentativa completa é renomeada para `.venv_ready`. Tentativas malsucedidas são
classificadas no JSON e seus ambientes descartados. Para respeitar projetos com
restrição de Python, o launcher lê `project.requires-python`, a restrição do
Poetry, `setup.cfg:options.python_requires` ou `.python-version`, e filtra
candidatos incompatíveis antes de instalar. Sintaxe desconhecida não elimina
candidatos: eles continuam para que o resolvedor do `uv` decida. O relatório
registra a restrição, sua origem e os candidatos ignorados. Pythons gerenciados
ficam em `/var/tmp/phase1-python-<uid>` por padrão, separado do `HOME` temporário
para que `.venv_ready` continue executável após o smoke. Download, build e
instalação do `uv` ficam serializados para reduzir o pico de memória. O cache e
os artefatos persistentes também usam `/var/tmp` por padrão, evitando ocupar a
RAM de hosts onde `/tmp` seja `tmpfs`; os caminhos podem ser configurados pela
CLI.

Com `.venv_ready`, executa um `--setup-plan` isolado com
`--continue-on-collection-errors`. A saída estruturada fica em
`dynamic_launcher_smoke.json` e o probe em `<project-id>-setup-plan.json`. O
checkout temporário é removido ao fim do processo.

Este smoke check instala dependências e faz o mapeamento inicial, mas ainda não
é a execução completa do piloto: não roda as duas execuções de fixtures, não
compara `--setup-only` com execução normal e não valida o corte K=3. Falhas de
instalação são registradas como `dependency_unresolvable`, separadas das falhas
de coleta e de isolamento.

Para testar somente a cascata de instalação de um projeto, use
`--install-smoke-only`. Esse modo mantém a instalação aberta à rede, exige o UID
dedicado sem grupo Docker, não executa os controles nem testes do projeto, e
preserva o clone e `.venv_ready` em `--artifacts/install-smoke/<project-id>/`.
O relatório `install_smoke_<project-id>.json` contém a estratégia vencedora, a
saída de `uv pip freeze`, a validação de que o ambiente promovido ainda importa
pytest e o resultado do teste de escrita no diretório. Use-o somente para um
projeto por chamada antes de liberar a fila completa.
