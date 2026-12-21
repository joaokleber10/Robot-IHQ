<div align="center">

<img src="frontend/public/lapp-logo.png" alt="Lapp" height="64">

# Robô IHQ

**Automação do fluxo de imuno-histoquímica no apLIS, da Admissão até a Microscopia.**

![Versão](https://img.shields.io/badge/vers%C3%A3o-1.2.0-2563eb)
[![CI](https://github.com/joaokleber10/robot-ihq/actions/workflows/ci.yml/badge.svg)](https://github.com/joaokleber10/robot-ihq/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12%2B-3776ab?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-61dafb?logo=react&logoColor=black)
![Playwright](https://img.shields.io/badge/Playwright-2ead33?logo=playwright&logoColor=white)
![Uso interno](https://img.shields.io/badge/uso-interno-lightgrey)

</div>

---

O Robô IHQ recebe a lista diária de casos de origem (PDF "Imunos a abrir" ou planilha Excel), abre a IHQ de cada caso
no apLIS e a conduz pelas etapas de Admissão, Imunopatologia e Microscopia. Um painel web permite conferir a lista antes
de começar, acompanhar cada caso em tempo real, liberar gravações uma a uma quando desejado e baixar o relatório no fim.

<p align="center">
  <img src="docs/imagens/painel.png" alt="Painel do Robô IHQ nos temas claro e escuro" width="100%">
</p>

## Sumário

- [Principais recursos](#principais-recursos)
- [Arquitetura](#arquitetura)
- [Fluxo de cada caso](#fluxo-de-cada-caso)
- [Segurança](#segurança)
- [Instalação no Windows](#instalação-no-windows-recomendado)
- [Instalação com Docker](#instalação-com-docker)
- [Configuração](#configuração)
- [Uso](#uso)
- [Desenvolvimento](#desenvolvimento)
- [Estrutura do repositório](#estrutura-do-repositório)
- [Documentação](#documentação)

## Principais recursos

- **Entrada flexível:** lê PDF ou planilha, ignora números de IHQ, remove repetidos e mostra avisos do que foi descartado.
- **Sem duplicidade:** antes de criar uma IHQ, verifica se o caso de origem já tem uma IHQ aberta (de qualquer ano).
- **Retomada segura:** cada caso retoma da última etapa concluída; etapas que gravam nunca são repetidas automaticamente.
- **Confirmação opcional:** modo em que o robô para antes de cada gravação e espera *Liberar gravação* no painel.
- **Pausa automática:** em falha de login ou após vários casos seguidos com erro (padrão: 3).
- **Rastreabilidade:** histórico de execuções, eventos por caso, captura de tela após cada gravação e relatório CSV.
- **Login do apLIS:** cada pessoa entra no painel com o próprio usuário do apLIS, e o robô opera com esse login.
- **Modo simulação:** treina e testa todo o fluxo sem acessar o apLIS.
- **Painel responsivo** com tema claro e escuro.

## Arquitetura

```mermaid
flowchart LR
    U([Usuário]) -->|navegador| P[Painel<br/>React + Vite]
    P -->|REST + SSE /api/v1| A[API<br/>FastAPI]
    A <--> DB[(SQLite<br/>SQLModel + Alembic)]
    W[Worker<br/>Playwright] <--> DB
    W -->|telas| T[apLIS<br/>interface web]
    A -->|somente leitura| L[apLIS<br/>API de integração]
    W -->|somente leitura| L
```

| Componente | Pasta | Tecnologia | Responsabilidade |
|---|---|---|---|
| Painel | `frontend/` | React 19, Vite, TypeScript | Envio da lista, acompanhamento, confirmações, configurações e histórico |
| API | `backend/app/` | FastAPI, SQLModel, Alembic | Autenticação, filas de execução, leitura de arquivos, eventos em tempo real |
| Worker | `backend/robo/` | Playwright (Chromium) | Consome a fila e executa as etapas nas telas do apLIS |
| Legado | `legado/` | Python | Versão de linha de comando, mantida só para o mapeamento de telas (`--mapear`) |

## Fluxo de cada caso

```mermaid
flowchart TD
    A[Validar caso de origem e<br/>checar IHQ existente] --> B[Ler patologista e<br/>topografia do laudo]
    B --> C[Criar IHQ<br/>Admissão]
    C --> D[Status Imunopatologia]
    D --> E[Supervisor, procedimento,<br/>topografia, parecer e lâminas]
    E --> F[Salvar e status Microscopia]
    F --> G[Diagnóstico 2 - CEC e<br/>Laudo Microscópico @IHQ-Geral]
    G --> H[Interpretação dos anticorpos<br/>1º Negativo, demais Positivo]
    H --> I[Conferir status final]
```

- Uma lâmina é incluída por anticorpo.
- O Laudo Microscópico recebe uma linha em branco, o modelo **@IHQ-Geral** terminando em ":", outra linha em branco e o
  laudo microscópico do caso de origem.
- Com mais de uma topografia no laudo, o robô usa a **primeira** e anota as demais. O caso fica *Pendente* para que outra
  topografia possa ser escolhida no painel.
- O robô **nunca assina nem libera** laudos.

### Numeração

O prefixo muda a cada ano: `1AA-` identifica caso de origem (126 em 2026, 127 em 2027) e `7AA-` identifica IHQ
(726, 727...). O robô decide apenas pelo primeiro dígito, portanto não precisa de ajuste na virada do ano.

## Segurança

> [!IMPORTANT]
> O modo padrão é **simulação** (`ROBO_MODO=simulacao`): o robô não acessa o apLIS. No **modo real** ele processa a
> lista inteira sem confirmação por caso, a menos que *Pedir confirmação antes de cada gravação* esteja ligado em
> Configurações (ou `ROBO_CONFIRMAR=1`).

- A API de integração do apLIS é usada **apenas para leitura** (status e laudo); comandos que gravam são bloqueados no código.
- A senha do apLIS fica cifrada na memória da API e, enquanto a lista roda, na execução; é apagada ao final.
  Nenhuma senha aparece no código, nos logs ou no painel.
- No Windows o painel roda em **HTTPS** com um certificado próprio do PC do robô (criado na instalação, em
  `backend\dados\tls\`), e o cookie de sessão só trafega por HTTPS. Assim a senha do apLIS não passa aberta pela rede.
- Quem entra com o login do apLIS é **operador**; só os usuários listados em `ADMINS_APLIS` são administradores.
- Depois de **5 senhas erradas** para o mesmo usuário (ou 20 do mesmo computador) em 15 minutos, o login fica
  bloqueado por até 15 minutos, sem consultar o apLIS.
- **Sair** encerra a sessão de verdade: o cookie daquele usuário deixa de valer em todos os navegadores.
- Banco de dados, capturas de tela, logs e perfil do navegador **nunca** vão para o Git. Capturas e logs são apagados
  após `RETENCAO_DIAS` (padrão: 90).
- Os seletores das telas (`backend/config.padrao.json`) devem ser **calibrados** com uma requisição de teste, com o
  responsável acompanhando, antes do uso em casos reais.

## Instalação no Windows (recomendado)

**Pré-requisitos:** Windows 10/11 com internet. Se faltar Python 3.12+ ou Node.js 20+, o `Instalar.bat` instala
pelo `winget` (o Windows pode pedir confirmação).

Copie a pasta do projeto para o computador do laboratório e, na pasta `windows/`:

| Passo | Ação |
|---|---|
<<<<<<< HEAD
| 1 | Execute **`Instalar.bat`**. Ele instala o que faltar, prepara o ambiente do robô, o navegador e o painel, e pergunta: quem são os **administradores** (usuários do apLIS), se o robô vai **operar o apLIS de verdade** ou só simular, se pode **confiar no certificado** do painel, e se quer atalho na Área de Trabalho e **ligar junto com o Windows**. No fim mostra a senha reserva do `admin`. |
| 2 | Use o atalho **Robô IHQ** (menu Iniciar ou Área de Trabalho): liga o robô, se estiver desligado, e abre `https://localhost:8000`. **Parar o Robô IHQ** desliga. Os `.bat` de iniciar e parar continuam funcionando. |
| 3 | Para liberar na rede do laboratório (como administrador): `windows\liberar-na-rede.ps1`. Nos outros PCs: `https://NOME-DO-PC:8000` |
=======
| 1 | Execute **`Instalar.bat`**: cria o ambiente, instala o navegador do robô, gera o painel e cria o `.env` com segredo e senha do admin. |
| 2 | Edite o `.env` e defina `ROBO_MODO=real` para operar o apLIS (mantenha `simulacao` para treinar). |
| 3 | **`Iniciar Robo IHQ.bat`** liga tudo e **`Parar Robo IHQ.bat`** desliga. O painel fica em `https://localhost:8000`. |
| 4 | Para iniciar junto com o Windows: `powershell -ExecutionPolicy Bypass -File windows\iniciar-com-windows.ps1` |
| 5 | Para liberar na rede do laboratório (como administrador): `windows\liberar-na-rede.ps1`. Nos outros PCs: `https://NOME-DO-PC:8000` |
>>>>>>> origin/main

- **Aviso de certificado:** na primeira vez, o navegador avisa que a conexão "não é particular", porque o certificado
  é do próprio PC do robô. Para tirar o aviso de vez, copie `backend\dados\tls\painel.crt` para cada PC, abra o arquivo,
  clique em *Instalar certificado* > *Máquina local* > *Autoridades de Certificação Raiz Confiáveis*. Nunca copie o
  `painel.key`. Se o nome ou o IP do PC do robô mudar, apague os dois arquivos da pasta `tls` e inicie de novo.
- Endereços antigos com `http://` param de abrir: use `https://`.
- Logs em `backend\logs\` (`api.log` e `robo.log`).
- Para atualizar: `git pull` (ou copie a pasta nova por cima, mantendo `.env` e `backend\dados`), depois `Instalar.bat`. O `.env` existente é mantido.
- O computador precisa ficar ligado e com o usuário logado enquanto o robô trabalha. Uma lista roda por vez; as demais aguardam na fila.

## Instalação com Docker

```bash
cp .env.exemplo .env          # preencha SESSION_SECRET, ADMIN_SENHA_INICIAL e PAINEL_PORTA
docker compose up -d --build
```

Acesse `http://IP_DO_SERVIDOR:8080` e entre com `ADMIN_USUARIO` / `ADMIN_SENHA_INICIAL`. Para operar o apLIS de verdade,
defina `ROBO_MODO=real` e rode `docker compose up -d` novamente.

O `docker-compose.yml` sobe três serviços (`web`, `api` e `robo`) que compartilham o volume `dados`.
No Docker o painel sai em HTTP: para usar na rede, coloque HTTPS na frente (no nginx do serviço `web` ou num proxy)
e defina `COOKIE_SEGURO=1`.

## Configuração

Variáveis do `.env` (modelo completo em [`.env.exemplo`](.env.exemplo)):

| Variável | Padrão | Descrição |
|---|---|---|
| `ROBO_MODO` | `simulacao` | `simulacao` ou `real` |
| `ROBO_CONFIRMAR` | `0` | `1` força confirmação no painel antes de cada gravação |
| `APLIS_URL` | `https://lapp.aplis.inf.br` | Endereço do apLIS |
| `APLIS_USUARIO` / `APLIS_SENHA` | vazio | Conta opcional, usada só por quem entra com a senha do painel (ex.: admin) |
| `ADMINS_APLIS` | vazio | Usuários do apLIS que entram como administradores, separados por vírgula; os demais são operadores |
| `SESSION_SECRET` | **obrigatório** | Segredo da sessão, com no mínimo 32 caracteres aleatórios |
| `ADMIN_USUARIO` / `ADMIN_SENHA_INICIAL` | `admin` / vazio | Primeiro administrador, criado se não houver usuários |
| `CORS_ORIGINS` | `http://localhost:8080` | Origens permitidas para o painel, separadas por vírgula |
| `COOKIE_SEGURO` | `0` | `1` quando o painel estiver atrás de HTTPS (o `Iniciar Robo IHQ.bat` já define `1`) |
| `RETENCAO_DIAS` | `90` | Dias de retenção de capturas de tela e logs |
| `PAINEL_PORTA` | `127.0.0.1:8080` | Endereço do painel no Docker (`IP_DO_SERVIDOR:8080` na rede interna) |

Gere um segredo com:

```bash
python -c "import secrets;print(secrets.token_urlsafe(48))"
```

As opções de operação (confirmação, limite de erros seguidos, anticorpos, seletores) são ajustadas em
**Painel e configurações** e partem de [`backend/config.padrao.json`](backend/config.padrao.json).

## Uso

1. **Processar lista:** arraste o PDF "Imunos a abrir" ou a planilha, ou digite um caso avulso.
2. **Conferir:** remova ou adicione casos e clique em *Iniciar*.
3. **Acompanhar:** os casos avançam um por um. Com a confirmação ligada, um cartão amarelo pede para liberar ou recusar cada gravação.
4. **Concluir:** baixe o **relatório CSV**. Se houver erros, use *Reprocessar erros*; o robô retoma da última etapa concluída.

| Situação | Significado |
|---|---|
| Concluído | IHQ criada e levada até a Microscopia |
| Já existente | O caso já tinha IHQ aberta; nada foi criado |
| Pendente | Precisa de decisão no painel (ex.: escolher a topografia) |
| Erro | Falha na etapa indicada; pode ser reprocessado |

O passo a passo para a equipe está no [manual do usuário](docs/manual-do-usuario.md).

## Desenvolvimento

**Backend**

```bash
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
export SESSION_SECRET=$(python -c "import secrets;print(secrets.token_urlsafe(40))") ADMIN_SENHA_INICIAL=troque-esta
alembic upgrade head
uvicorn app.main:app --reload    # API em :8000 (documentação em /api/v1/docs, só admin)
python -m robo                   # worker em modo simulação
pytest
```

**Painel**

```bash
cd frontend
npm install
npm run dev                      # :5173, com proxy de /api para :8000
npm run lint && npm test && npm run build
```

**Simulador:** o último dígito do caso define o caminho: `0` já tem IHQ, `7` tem duas topografias (usa a primeira),
`9` não existe no apLIS e os demais vão até a Microscopia.

**Integração contínua:** cada pull request e cada push na `main` rodam `pytest` no backend e lint, testes e build no
painel ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)).

## Estrutura do repositório

```text
robot-ihq/
├── backend/
│   ├── app/              # API FastAPI (rotas, autenticação, leitura de PDF/Excel, cliente apLIS)
│   ├── robo/             # Worker: regras, executor e telas do apLIS (Playwright)
│   ├── migrations/       # Migrações Alembic
│   ├── tests/            # Testes (pytest)
│   └── config.padrao.json
├── frontend/             # Painel React + Vite + TypeScript
├── windows/              # Scripts de instalação e operação no Windows
├── legado/               # Robô v1 de linha de comando (mapeamento de telas)
├── docs/                 # Manual do usuário e requisitos
└── docker-compose.yml
```

## Documentação

- [Manual do usuário](docs/manual-do-usuario.md)
- [Requisitos do Robô IHQ](docs/requisitos-robo-ihq.md)
- [Robô v1 e modo de mapeamento](legado/README.md)

---

<sub>Projeto de uso interno do Lapp. Não contém nem deve receber dados de pacientes.</sub>
