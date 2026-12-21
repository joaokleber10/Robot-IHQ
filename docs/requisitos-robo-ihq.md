# Requisitos do sistema: Robô de Imuno-histoquímica (IHQ) do LAPP

| Item | Valor |
|---|---|
| Versão do documento | 1.3 (entrada em PDF ou Excel, formato real da lista) |
| Data | 10/12/2026 |
| Responsável | João |
| Sistema alvo | apLIS (Lacuna Sistemas), produção em `https://lapp.aplis.inf.br` |
| Repositório | `joaokleber10/robot-ihq` |

## 1. Objetivo e escopo

O robô automatiza o fluxo de imuno-histoquímica do LAPP no apLIS, desde o pedido de IHQ feito sobre um caso anatomopatológico de origem (ex.: `126-10001`) até a requisição de IHQ (ex.: `726-xxxx`) chegar ao status **Microscopia**.

**Escopo (fase 1)**

1. Admissão: criar a requisição de IHQ a partir do caso de origem.
2. Técnica: preencher os dados técnicos, incluir as lâminas por anticorpo e avançar o status até Microscopia.
3. Backend em FastAPI (integração com a API apLIS, fila de casos, API REST para o painel).
4. Painel web em React + Vite com TypeScript para disparar execuções, acompanhar o andamento e tratar erros.
5. Empacotamento em Docker e implantação no servidor local do laboratório.

## 2. Contexto e restrições conhecidas

- A **API apLIS** (`/api/integracao.php`, POST JSON `{ver, cmd, dat}`, autenticação HTTP Basic) cobre admissão (`admissaoSalvar`) e consultas (`requisicaoStatus`, `requisicaoListar`, `requisicaoLaudo` etc.). Ela **não** tem comando para avançar etapas técnicas (status, lâminas, anticorpos).
- Por isso o fluxo é **híbrido**: API onde houver comando, automação de navegador (telas `/areas/admissao`, `/areas/tecnica`, `/areas/microscopia`) no restante.
- O robô opera com o **usuário de uma pessoa** do laboratório (não existe usuário de serviço). Toda ação fica registrada no apLIS em nome dessa pessoa.
- A **topografia** é extraída do laudo do caso de origem.
- O **painel de anticorpos é padrão**: os mesmos anticorpos para todos os casos, definidos na configuração.
- O protótipo atual (`robo_ihq.py`, Playwright + pypdf, linha de comando) já executa o fluxo pelas telas e serve de base.

## 3. Atores

| Ator | Papel |
|---|---|
| Operador (técnico/secretaria) | Envia a lista de casos em **PDF ou Excel**, acompanha a execução, resolve erros. |
| Administrador (João) | Configura credenciais, painel padrão, seletores e implantação. |
| apLIS | Sistema de destino (telas e API). |

## 4. Fluxo de negócio automatizado

```
Lista de casos (PDF ou Excel)
   └─> para cada caso de origem (126-xxxx):
         1. Validar caso de origem (existe, é anátomo, sem IHQ já criada)
         2. Ler do laudo de origem: patologista, topografia
         3. Admissão: Revisão Interna / Exame Complementar > exame 6 (IMUNOISTOQUÍMICA INTERNA) > confirmar
            => nasce 726-xxxx em "Microscopia - Seleção de Anticorpo"
         4. Técnica: status "Imunopatologia"; campo Patologista Supervisor = patologista da origem;
            procedimento "Imunoistoquímica"; 1ª topografia; parecer macroscópico (modelo);
            1 lâmina por anticorpo do painel padrão; salvar
         5. Técnica: status "Microscopia"
         6. Conferir status final (via API requisicaoStatus) e registrar resultado
```

## 5. Requisitos funcionais

### 5.1 Entrada de casos

| ID | Requisito | Prioridade |
|---|---|---|
| RF-01 | Receber a lista de casos em **PDF** (formato usado hoje no laboratório) **ou Excel** (`.xlsx`) e ler todos os números de requisição de origem no padrão `126-NNNNN` (regex `\d{3}-\d{4,5}`; o número após o hífen pode ter 4 ou 5 dígitos). | Alta |
| RF-02 | Mostrar ao operador a lista extraída para conferência antes de iniciar (remover/adicionar casos). | Alta |
| RF-03 | Aceitar também um caso avulso, digitado no painel. | Média |
| RF-04 | Avisar o operador sobre números **duplicados** e números com **formato inválido**, indicando onde estão (página do PDF ou linha da planilha). Duplicados entram na fila uma única vez. | Alta |
| RF-04a | Leitura do PDF pelo **texto** (sem OCR), independente da posição: o arquivo real não tem cabeçalho e traz os números em grade de 10 colunas, lidos coluna a coluna. Os números são classificados pelo primeiro dígito, porque o prefixo muda a cada ano (126/726 em 2026, 127/727 em 2027): `1AA-` = caso de origem, entra na fila. Números `7AA-` são IHQs **já abertas** no apLIS (a 2ª página do PDF real traz esses números) e são **ignorados** sem gerar aviso. Qualquer outro prefixo é avisado. | Alta |
| RF-04b | Leitura do Excel: primeira aba, todas as células de texto; mesma regra de padrão e prefixo do PDF, sem exigir cabeçalho nem coluna fixa. | Alta |
| RF-04c | Mostrar no painel o total de casos de origem lidos e quantos números foram ignorados, para o operador conferir com o arquivo. | Média |

### 5.2 Processamento

| ID | Requisito | Prioridade |
|---|---|---|
| RF-05 | Processar os casos **um a um**, em fila. Um erro num caso não interrompe os demais. | Alta |
| RF-06 | Antes de criar a IHQ, verificar se já existe IHQ para o caso de origem (no banco local e no apLIS) e não criar duplicata (**idempotência**). | Alta |
| RF-07 | Extrair do laudo de origem o patologista responsável e a topografia. Se houver mais de uma topografia ou nenhuma, marcar o caso como **pendente de decisão** em vez de chutar. | Alta |
| RF-08 | Executar a etapa de Admissão (exame `6`, IMUNOISTOQUÍMICA INTERNA) e capturar o número da IHQ criada. | Alta |
| RF-09 | Executar a etapa Técnica: status Imunopatologia, campo Patologista Supervisor (patologista do caso de origem), procedimento, topografia, parecer macroscópico a partir do modelo `{original}`, uma lâmina para cada anticorpo do **painel padrão**, salvar. | Alta |
| RF-10 | Mudar o status para Microscopia e confirmar o status final pela API (`requisicaoStatus`). | Alta |
| RF-11 | Retomar um caso interrompido a partir da última etapa concluída (estado por etapa salvo no banco). | Alta |
| RF-12 | Modo **passo a passo**: pausar antes de cada gravação no apLIS e aguardar confirmação no painel. | Média |
| RF-13 | Modo **simulação/mapeamento**: percorrer as telas sem gravar nada e gerar `mapa_telas.json` (sem dados de paciente). | Média |
| RF-14 | Usar a API apLIS sempre que existir comando equivalente (consultas de status, listagem, laudo), e o navegador apenas onde a API não cobre. | Média |

### 5.3 Tratamento de erros

| ID | Requisito | Prioridade |
|---|---|---|
| RF-15 | Classificar cada falha: login, caso não encontrado, dado ausente no laudo, tela mudou (seletor), tempo esgotado, erro do apLIS. | Alta |
| RF-16 | Em erro, salvar captura de tela e trecho do log ligados ao caso. | Alta |
| RF-17 | Repetir automaticamente falhas transitórias (tempo esgotado, rede) até N vezes configuráveis; não repetir erros de dado. | Média |
| RF-18 | Gerar ao fim da execução um relatório separando casos **ok**, **erro** e **pendentes de decisão**. | Alta |
| RF-19 | Permitir reprocessar, pelo painel, só os casos com erro. | Alta |

### 5.4 Painel (React + Vite)

| ID | Requisito | Prioridade |
|---|---|---|
| RF-20 | Upload do PDF ou da planilha Excel, conferência da lista e botão para iniciar a execução. | Alta |
| RF-21 | Acompanhamento em tempo real: caso atual, etapa atual, contadores ok/erro/pendente (atualização por SSE ou WebSocket do backend; polling curto como alternativa). | Alta |
| RF-22 | Histórico de execuções com filtro por data, status e número do caso; abrir log e captura de cada erro. | Alta |
| RF-23 | Informar a topografia de um caso pendente e reenviá-lo. | Média |
| RF-24 | Botões para pausar, retomar e cancelar a fila (cancelar termina o caso atual com segurança antes de parar). | Média |
| RF-25 | Tela de configuração: painel padrão de anticorpos, modelo do parecer, tempos de espera. Credenciais **não** são editáveis pelo painel. | Baixa |
| RF-26 | Exportar o relatório de uma execução em CSV. | Média |
| RF-27 | Visual alinhado à identidade do LAPP (ardósia `#5C7784`, cinza-azulado `#D7E0E2`, texto `#54595F`, fonte Roboto). | Baixa |

### 5.5 Backend (FastAPI)

| ID | Requisito | Prioridade |
|---|---|---|
| RF-28 | Expor uma API REST versionada (`/api/v1`) consumida pelo painel: login, execuções, casos, upload da lista (PDF ou Excel), comandos (pausar/retomar/cancelar), logs e capturas, configuração. | Alta |
| RF-29 | Concentrar o **cliente da API apLIS** (HTTP Basic, POST `{ver, cmd, dat}`) num módulo único, usado tanto pelos endpoints quanto pelo worker. | Alta |
| RF-30 | Publicar documentação OpenAPI automática (`/docs`) acessível só na rede interna e só para administradores. | Média |
| RF-31 | Enviar ao painel os eventos de andamento (SSE ou WebSocket). | Média |
| RF-32 | Validar todas as entradas com Pydantic (formato `\d{3}-\d{4,5}`, tipo do arquivo `.pdf` ou `.xlsx` conferido pelo conteúdo, tamanho máximo configurável). | Alta |
| RF-33 | Habilitar **CORS** no FastAPI (`CORSMiddleware`) liberando apenas as origens do painel, lidas da variável `CORS_ORIGINS` (ex.: `http://robo-ihq.lapp.local`, `http://localhost:5173` em desenvolvimento). Nunca usar `*` junto com credenciais. | Alta |

## 6. Requisitos não funcionais

| ID | Categoria | Requisito |
|---|---|---|
| RNF-01 | Confiabilidade | Nenhum caso pode ficar "meio feito" sem registro: cada etapa grava início/fim no banco antes de passar à próxima. |
| RNF-02 | Confiabilidade | O robô nunca grava no apLIS dados que não conseguiu ler com certeza; na dúvida, o caso vai para pendente. |
| RNF-03 | Desempenho | Meta inicial de até 2 min por caso em condições normais; tempo de espera por tela configurável (padrão 15 s). |
| RNF-04 | Carga | Uma única execução ativa por vez (o usuário do apLIS é de uma pessoa; sessões paralelas podem derrubar a sessão dela). |
| RNF-05 | Segurança | Credenciais só em `.env` (ou Docker secrets), nunca no código, no banco, nos logs ou no repositório. |
| RNF-06 | Privacidade (LGPD) | Logs, capturas, banco e perfil do navegador contêm dados de pacientes: ficam só em volume local, fora do Git, com retenção configurável (sugestão: 90 dias) e limpeza automática. |
| RNF-07 | Privacidade | O painel exige login próprio (usuários locais com senha em hash, sessão por cookie HttpOnly ou JWT de curta duração emitido pelo FastAPI) e escuta apenas na rede interna do laboratório. |
| RNF-08 | Auditoria | Registrar quem iniciou cada execução, quando, quais casos e o resultado de cada etapa. |
| RNF-09 | Manutenibilidade | Seletores de tela, nomes de status, código do exame e modelos de texto ficam em `config.json`, sem precisar alterar código. |
| RNF-10 | Manutenibilidade | Backend em Python 3.11+, tipado, com testes (pytest) para leitura do PDF e da planilha (usando o PDF real anonimizado como caso de teste), leitura do laudo, regras de idempotência e endpoints. Frontend em TypeScript com lint (ESLint) e testes de componentes (Vitest). |
| RNF-11 | Observabilidade | Log estruturado (JSON) por execução e por caso, com nível configurável. |
| RNF-12 | Usabilidade | Mensagens de erro em português claro, dizendo o que o operador deve fazer. |
| RNF-13 | Portabilidade | Produção no servidor local do laboratório via Docker; o mesmo compose sobe em máquina de desenvolvimento (Linux, ou Windows com Docker Desktop + WSL2). |
| RNF-14 | Disponibilidade | O servidor fica ligado no expediente; os serviços sobem sozinhos após reinício do servidor. |

## 7. Arquitetura e stack

| Camada | Tecnologia |
|---|---|
| Backend | Python 3.11+, **FastAPI** (Uvicorn), Pydantic |
| Integração apLIS | Cliente `httpx` dentro do backend, HTTP Basic |
| Automação de telas | **Playwright** (Chromium) |
| Leitura da lista | `pdfplumber` (PDF) e `openpyxl` (Excel) |
| Banco | **SQLite** (modo WAL), acesso via SQLAlchemy/SQLModel, migrações com Alembic |
| Frontend | **React + Vite** com **TypeScript**, build estático |
| Servidor web | Nginx servindo o build do React e fazendo proxy de `/api` para o FastAPI |
| Comunicação frontend-backend | REST/JSON, com **CORS** configurado no FastAPI |
| Configuração | `config.json` + variáveis de ambiente (`.env`) |
| Empacotamento | **Docker** + Docker Compose |
| Hospedagem | **Servidor local do laboratório** |

**Componentes**

- `api` (FastAPI): endpoints para o painel, CORS, cliente da API apLIS, autenticação, gravação das execuções e enfileiramento dos casos.
- `robo` (worker Python + Playwright): consome a fila de casos do SQLite e executa as etapas no navegador. Usa o mesmo código do backend (modelos e cliente apLIS), mas roda em processo separado para que uma travada do Chromium não derrube a API.
- `web` (Nginx + build React): entrega o painel e encaminha `/api/*` para o serviço `api`.
- `api` e `robo` se comunicam **pelo banco** (tabela de fila + tabela de comandos pausar/retomar/cancelar). Como o SQLite é um arquivo, os dois montam o **mesmo volume** e só o `robo` executa casos (uma execução por vez).

**Modelo de dados mínimo (SQLite)**

- `execucao` (id, iniciada_por, inicio, fim, origem_arquivo, status)
- `caso` (id, execucao_id, original, ihq_criada, anticorpos, topografia, patologista_supervisor, status, etapa_atual, tentativas, erro_tipo, erro_msg)
- `evento` (id, caso_id, etapa, inicio, fim, resultado, captura_path)
- `comando` (id, tipo, criado_em, consumido_em)
- `usuario` (id, nome, senha_hash, papel [operador/admin], ativo)

## 8. Requisitos de ambiente e containerização (Docker)

### 8.1 Imagem

| ID | Requisito |
|---|---|
| RA-01 | Imagem **backend** a partir da imagem oficial do Playwright para Python (`mcr.microsoft.com/playwright/python:vX.Y.Z-noble`), com a **mesma versão** do pacote `playwright` fixada no `requirements.txt`. Serve aos serviços `api` e `robo`; muda só o comando (`uvicorn ...` ou `python -m robo.worker`). |
| RA-02 | Imagem **frontend** em multi-stage build: estágio `node:22-alpine` roda `npm ci && npm run build` (Vite) e o estágio final `nginx:alpine` serve só a pasta `dist/` com a configuração de proxy para `/api`. |
| RA-03 | Dependências com versões fixadas: `requirements.txt` com `==` (ou lockfile) e `package-lock.json` no frontend. |
| RA-04 | Processo roda como usuário não root dentro do container. |
| RA-05 | Fuso horário `America/Fortaleza` (Patos-PB) e locale `pt_BR.UTF-8` configurados na imagem. |
| RA-06 | Arquivos `.dockerignore` excluindo `.env`, `dados/`, `logs/`, `*.xlsx`, `*.pdf`, `.git`, `node_modules/`. |

### 8.2 Docker Compose

| ID | Requisito |
|---|---|
| RA-07 | `docker-compose.yml` com três serviços: `api` (FastAPI na porta interna 8000), `robo` (worker Playwright) e `web` (Nginx com o React, porta 80/443). Só o `web` publica porta no servidor; `api` fica acessível apenas pela rede interna do compose. |
| RA-08 | Volumes compartilhados por `api` e `robo`: `dados/` (SQLite), `logs/` (logs e capturas). Volume só do `robo`: `perfil_navegador/` (sessão do Chromium). |
| RA-09 | Credenciais e segredos (usuário/senha do apLIS, chave de sessão do FastAPI) e a lista `CORS_ORIGINS` via `env_file: .env` ou Docker secrets; `.env` fora do Git e da imagem. O `web` não recebe credenciais. |
| RA-10 | `restart: unless-stopped` em todos os serviços e `healthcheck`: `api` em `GET /api/v1/health`; `robo` por arquivo de batimento atualizado a cada N segundos; `web` por HTTP na raiz. `web` depende de `api` saudável. |
| RA-11 | Porta do `web` publicada só na interface da rede interna do laboratório, nunca exposta à internet. HTTPS com certificado interno recomendado. |
| RA-12 | `shm_size` de pelo menos 1 GB (ou `ipc: host`) no serviço `robo`, para o Chromium não travar. |
| RA-13 | Limites de recursos sugeridos: `robo` 2 GB de RAM, `api` 512 MB, `web` 128 MB. |
| RA-13a | Ambiente de desenvolvimento: `docker-compose.override.yml` com o Vite dev server (hot reload) e proxy para a `api`, sem afetar a produção. |

Esboço do compose de produção:

```yaml
services:
  api:
    build: { context: ./backend }
    command: uvicorn app.main:app --host 0.0.0.0 --port 8000
    env_file: .env
    volumes: [./dados:/app/dados, ./logs:/app/logs]
    restart: unless-stopped
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/v1/health')"]

  robo:
    build: { context: ./backend }
    command: python -m robo.worker
    env_file: .env
    shm_size: 1gb
    volumes: [./dados:/app/dados, ./logs:/app/logs, ./perfil_navegador:/app/perfil_navegador]
    restart: unless-stopped

  web:
    build: { context: ./frontend }
    ports: ["IP_DA_REDE_INTERNA:80:80"]
    depends_on: { api: { condition: service_healthy } }
    restart: unless-stopped
```

### 8.3 Navegador dentro do container

| ID | Requisito |
|---|---|
| RA-14 | O robô roda o Chromium em modo **headless** por padrão. |
| RA-15 | O login no apLIS é automático com as credenciais do `.env` (no container não há janela para o operador digitar). Se o apLIS pedir captcha ou 2FA, o caso para com erro de login e avisa no painel. |
| RA-16 | O modo passo a passo usa confirmação **pelo painel** (não por janela do navegador). |
| RA-17 | Opcional para depuração: serviço extra com Xvfb + noVNC para ver o navegador do robô pelo browser, desligado por padrão. |

### 8.4 Rede e host

| ID | Requisito |
|---|---|
| RA-18 | A hospedagem é o **servidor local do laboratório**. Ele precisa alcançar `https://lapp.aplis.inf.br` (telas e `/api/integracao.php`). O ambiente de nuvem usado no desenvolvimento não alcança o apLIS, então os testes reais acontecem no servidor ou num computador da rede do laboratório. |
| RA-19 | Servidor mínimo: 4 núcleos, 4 GB de RAM livres para os containers, 20 GB de disco, Linux de preferência, Docker Engine 24+ com Compose v2. Se o servidor for Windows: Docker Desktop com WSL2. |
| RA-19a | Os computadores do laboratório acessam o painel pelo navegador em `http://IP_OU_NOME_DO_SERVIDOR`. Sugestão: um nome no DNS interno (ex.: `robo-ihq.lapp.local`). |
| RA-20 | Backup diário do volume `dados/` (SQLite, via `sqlite3 .backup` para não copiar o arquivo no meio de uma gravação) com retenção definida, guardado fora do servidor. |
| RA-20a | Atualização de versão: `git pull && docker compose build && docker compose up -d`, com as migrações do Alembic rodando na subida da `api`. |

### 8.5 Estrutura sugerida do repositório

```
robot-ihq/
├── docker-compose.yml
├── docker-compose.override.yml   # só desenvolvimento
├── .env.exemplo
├── config.json
├── backend/
│   ├── Dockerfile                # base Playwright Python
│   ├── requirements.txt
│   ├── app/                      # FastAPI: rotas, auth, modelos, cliente apLIS
│   ├── robo/                     # worker: fila, etapas, Playwright
│   ├── alembic/                  # migrações do SQLite
│   └── tests/
├── frontend/
│   ├── Dockerfile                # build com Node + Nginx
│   ├── nginx.conf                # serve dist/ e proxy /api -> api:8000
│   ├── package.json
│   ├── vite.config.ts
│   └── src/
├── dados/                        # volume (fora do Git)
└── logs/                         # volume (fora do Git)
```

## 9. Critérios de aceite da fase 1

1. Com uma lista (PDF ou Excel) de 10 casos reais, o robô cria as 10 IHQs, todas chegam a Microscopia com patologista supervisor, topografia, parecer e as lâminas do painel padrão corretos, conferidos por uma pessoa no apLIS.
2. Enviar a mesma lista de novo não cria nenhuma IHQ duplicada.
3. Um caso com número inexistente e um caso com duas topografias aparecem como erro e pendente, sem afetar os outros. Números duplicados e inválidos na lista são avisados antes de iniciar.
4. Derrubar o container no meio de um caso e subir de novo retoma o caso da etapa certa, sem duplicar.
5. `docker compose up -d` no servidor do laboratório sobe `api`, `robo` e `web` sem passos manuais além de preencher o `.env`, e o painel abre pelo navegador de outro computador da rede.
6. Nenhum log, captura ou arquivo do repositório contém a senha do apLIS.
7. O painel, servido pelo endereço configurado em `CORS_ORIGINS`, consegue chamar a API; uma origem fora da lista é bloqueada pelo navegador.

## 10. Pontos em aberto

| # | Ponto | Quem decide |
|---|---|---|
| 1 | ~~Como os anticorpos chegam ao robô.~~ **Decidido:** painel padrão, igual para todos os casos. Falta confirmar a lista final (hoje: P63, S100, CK7, CK20, MART-1 (Melan A), Cromogranina A). | João |
| 2 | ~~Formato da lista.~~ **Decidido:** PDF (exemplo recebido em 17/12: 2 páginas, sem cabeçalho, grade de 10 colunas) e também Excel. Falta um Excel de exemplo, se ele for usado. | João |
| 3 | Regra quando o laudo de origem tem mais de uma topografia: sempre a primeira, ou sempre perguntar? | Patologista |
| 4 | ~~Qual computador vai hospedar o Docker.~~ **Decidido:** servidor local do laboratório. Falta saber o sistema operacional, a capacidade e se ele já roda Docker. | João / TI |
| 5 | Usar o usuário de uma pessoa tem impacto de auditoria e LGPD. Vale pedir à Lacuna um usuário de serviço ou um endpoint para avançar etapas técnicas. | João / Lacuna |
| 6 | O apLIS de produção usa captcha, 2FA ou expira sessão em pouco tempo? Isso afeta o login automático no container. | João (testar) |
| 7 | Credenciais da API (HTTP Basic) são as mesmas do usuário das telas ou precisam ser liberadas pela Lacuna? | Lacuna |
| 8 | Macroscopista: preencher ou deixar vazio (hoje vazio no `config.json`). | João |
| 9 | Tarefa extra na Microscopia (fase 2): diagnóstico, "Diagnóstico Positivo" e texto do laudo micro. Especificação a enviar. | João |
| 10 | Prazo de retenção de logs e capturas com dados de pacientes. | João / responsável LGPD |
| 11 | Quem pode acessar o painel e se precisa de mais de um login. | João |
| 12 | O painel usa HTTP simples na rede interna ou HTTPS com certificado interno? | João / TI |
| 13 | ~~Uso dos números `726` da 2ª página do PDF.~~ **Decidido (17/12):** os `726` são IHQs já abertas; a lista os ignora e só os casos `126` importam. | João |

## 11. Glossário

- **Caso de origem:** requisição anatomopatológica original (`126-xxxx`).
- **IHQ:** requisição de imuno-histoquímica criada a partir do caso de origem (`726-xxxx`).
- **Painel padrão:** lista fixa de anticorpos aplicada a todos os casos, definida na configuração.
- **Pendente de decisão:** caso em que o robô parou por falta de um dado confiável e espera uma pessoa decidir.
