# Robô IHQ: manual de uso

O robô abre as imuno-histoquímicas no apLIS e as leva até a Microscopia, a partir de uma lista de casos.

## Entrar
<<<<<<< HEAD
- No próprio PC do robô, use o atalho **Robô IHQ** no menu Iniciar (ou na Área de Trabalho): ele liga o robô,
  se estiver desligado, e abre o painel. **Parar o Robô IHQ** desliga.

=======
>>>>>>> origin/main
1. Abra o painel no navegador (o endereço é passado pela equipe, por exemplo `https://PC-DO-ROBO:8000`).
   Se o navegador avisar que a conexão não é particular, confira se o endereço é o do PC do robô e continue
   (ou peça para instalarem o certificado do robô neste PC).
2. Entre com o **mesmo usuário e senha do apLIS**. Só quem a equipe cadastrou como administrador muda configurações.
3. Depois de 5 senhas erradas, o login fica bloqueado por até 15 minutos.
4. Ao terminar, clique em **Sair**: a sessão é encerrada.

## Rodar uma lista
1. Em **Processar lista**, arraste o PDF "Imunos a abrir" ou uma planilha Excel com os números dos casos de origem (126-...).
   Números de IHQ (726-...) são ignorados.
2. Confira a lista, tire ou inclua casos e clique em **Iniciar**.
3. Acompanhe em **Execução**. Cada caso passa por: criar a IHQ, Técnica (supervisor, topografia, parecer e lâminas),
   status Microscopia, diagnóstico "2 - CEC" com o laudo (@IHQ-Geral + laudo do caso de origem) e a interpretação
   dos anticorpos (1º Negativo, demais Positivo).
4. No fim, baixe o relatório. Casos com erro podem ser reprocessados com **Reprocessar erros**.

## O que o robô nunca faz
- Não assina nem libera laudos.
- Não cria uma segunda IHQ se o caso já tiver uma (marca "Já existente").

## Se algo der errado
- **Robô sem sinal** no topo do painel: o computador do robô está desligado ou o robô parou. Avise o responsável.
- **Pausado**: o robô para sozinho depois de 3 casos seguidos com erro ou se o login do apLIS falhar. Veja o motivo no caso e clique em continuar.
- Para conferir antes de cada gravação, ligue **Pedir confirmação antes de cada gravação** em Configurações.
