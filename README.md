# Robô IHQ (apLIS) · v1.2

Leva casos de imuno-histoquímica da **Admissão** até a **Microscopia** no apLIS, a partir de uma lista
de casos de origem em **PDF ou Excel**, com um painel web para conferir, acompanhar e liberar cada gravação.

| Parte | Pasta | O que faz |
|---|---|---|
| Painel | `frontend/` | React + Vite + TypeScript, servido pelo nginx |
| API | `backend/app/` | FastAPI + SQLite (SQLModel, Alembic) |
| Robô (worker) | `backend/robo/` | Lê a fila no banco e executa as etapas (Playwright) |

## Segurança (leia antes de ligar)

- **Modo padrão é simulação** (`ROBO_MODO=simulacao`): o robô não acessa o apLIS. Serve para treinar e testar o painel.
- No **modo real** (`ROBO_MODO=real`) o robô processa a lista inteira **sozinho**, sem confirmação por caso.
  Para calibrar ou acompanhar, ligue *Pedir confirmação antes de cada gravação* em Configurações (ou `ROBO_CONFIRMAR=1`
  no `.env`): aí ele para antes de criar a IHQ, mudar status e salvar, e espera *Liberar gravação*.
- O robô **pausa sozinho** em falha de login ou depois de vários casos seguidos com erro (padrão 3), e etapas que
  gravam nunca são repetidas automaticamente. No modo real, guarda uma captura da tela depois de cada gravação.
- Antes de criar uma IHQ, o robô procura se o caso de origem **já tem uma IHQ (7AA-..., de qualquer ano) aberta**. Se tiver, marca
  *Já existente* e não cria outra.
- A API do apLIS é usada **só para leitura** (status e laudo). Comandos que gravam são bloqueados no código.
- Cada pessoa entra no painel com o **próprio login do apLIS** (conferido na API do apLIS). A senha fica cifrada na memória
  da API e, enquanto a lista roda, na execução; é apagada no fim. Nada de senha no código, nos logs ou no painel.
- Banco, capturas de tela, logs e perfil do navegador ficam no volume `dados` e **nunca** vão para o Git. Capturas e logs
  são apagados depois de `RETENCAO_DIAS` (padrão 90).
- Os seletores das telas (`backend/config.padrao.json`) **precisam ser calibrados** com uma requisição de teste,
  com o responsável acompanhando, antes do uso em casos reais.

## Instalar num computador Windows do laboratório (recomendado)

Precisa de Python 3.12+ e Node.js 20+. Na pasta `windows/`:

1. **`Instalar.bat`**: cria o ambiente, instala o navegador do robô, gera o painel e cria o `.env` (com segredo e senha do admin).
2. Edite o `.env`: `ROBO_MODO=real` para operar o apLIS (deixe `simulacao` para treinar).
3. **`Iniciar Robo IHQ.bat`** liga tudo; **`Parar Robo IHQ.bat`** desliga. O painel fica em `http://localhost:8000`.
4. Ligar sozinho com o Windows: `powershell -ExecutionPolicy Bypass -File windows\iniciar-com-windows.ps1`.
5. Abrir para a rede do laboratório (como administrador): `windows\liberar-na-rede.ps1`. Nos outros PCs: `http://NOME-DO-PC:8000`.

Logs em `backend\logs\` (`api.log`, `robo.log`). Atualizar: `git pull`, `Instalar.bat`, `Iniciar Robo IHQ.bat`.
O computador precisa ficar ligado e com o usuário logado enquanto o robô trabalha. Uma lista roda de cada vez; as outras esperam na fila.

## Subir num servidor com Docker

```bash
cp .env.exemplo .env        # preencha SESSION_SECRET, ADMIN_SENHA_INICIAL e PAINEL_PORTA
docker compose up -d --build
```

Abra `http://IP_DO_SERVIDOR:8080` e entre com `ADMIN_USUARIO` / `ADMIN_SENHA_INICIAL`. Para operar o apLIS de verdade,
preencha `APLIS_USUARIO` e `APLIS_SENHA`, troque `ROBO_MODO=real` e rode `docker compose up -d` de novo.

## Numeração

O prefixo muda a cada ano: `1AA-` é caso de origem (126 em 2026, 127 em 2027) e `7AA-` é IHQ (726, 727...).
O robô decide só pelo primeiro dígito, então não precisa de ajuste na virada do ano. Um caso de 2026 pode
receber uma IHQ 727 em 2027.

## Uso

1. **Processar lista:** arraste o PDF ("Imunos a abrir") ou a planilha. Números de IHQ (começam com 7: 726, 727...) são ignorados,
   repetidos entram uma vez, e o painel mostra avisos do que foi descartado.
2. **Conferir:** remova ou adicione casos e clique em *Iniciar*.
3. **Acompanhar:** os casos andam um por um. Se a confirmação estiver ligada, aparece um cartão amarelo para liberar (ou recusar) cada gravação.
4. Com mais de uma topografia no laudo, o robô usa a **primeira** e anota as outras no caso. Casos pendentes ou com erro podem receber outra topografia no painel e voltar para a fila.
5. No fim, baixe o **relatório CSV** e, se houver erros, use *Reprocessar erros*. O robô retoma da última etapa concluída.

Etapas de cada caso: validar origem e checar IHQ existente (API) → ler patologista e topografia do laudo (API) →
criar IHQ (Admissão) → status Imunopatologia → preencher supervisor, procedimento, topografia e parecer →
incluir uma lâmina por anticorpo → salvar → status Microscopia → Diagnóstico Microscópico "2 - CEC" e Laudo Microscópico
(linha em branco, modelo @IHQ-Geral terminando em ":", linha em branco e o laudo microscópico do caso de origem) →
marcar a interpretação dos anticorpos (1º Negativo, demais Positivo) → conferir status (API). O robô **nunca assina nem libera** o laudo.

## Desenvolvimento

```bash
# backend
cd backend && python -m venv .venv && . .venv/bin/activate && pip install -r requirements-dev.txt
export SESSION_SECRET=$(python -c "import secrets;print(secrets.token_urlsafe(40))") ADMIN_SENHA_INICIAL=troque-esta
alembic upgrade head
uvicorn app.main:app --reload          # API em :8000 (docs em /api/v1/docs, só admin)
python -m robo                         # worker (simulação)
pytest

# painel
cd frontend && npm install && npm run dev   # :5173, com proxy de /api para :8000
npm run lint && npm test && npm run build
```

No simulador, o último dígito do caso escolhe o caminho: `0` já tem IHQ, `7` tem duas topografias (usa a primeira),
`9` não existe no apLIS, os demais vão até a Microscopia.

Requisitos completos: [docs/requisitos-robo-ihq.md](docs/requisitos-robo-ihq.md).
