# Robô IHQ (apLIS)

Leva um caso de imuno-histoquímica da **Admissão** até a **Microscopia** no apLIS, repetindo o que é feito à mão:

1. **Admissão:** abre a requisição de origem, vai em *Revisão Interna / Exame Complementar*, escolhe o exame 6 (Imunoistoquímica Interna) e confirma. Nasce a requisição 726-xxxx.
2. **Técnica:** muda o status para *Imunopatologia*, preenche o patologista supervisor (o mesmo do caso de origem), o procedimento, a topografia (tirada do laudo de origem), o parecer macroscópico e uma lâmina por anticorpo. Depois salva e muda o status para *Microscopia*.

## Instalação no Windows (uma vez só)

1. Instale o Python 3.11 ou mais novo em https://www.python.org/downloads/ e marque **"Add Python to PATH"**.
2. Copie esta pasta `robo-ihq` para o computador, por exemplo `C:\robo-ihq`.
3. Abra o **Prompt de Comando** nessa pasta e rode:
   ```
   pip install -r requirements.txt
   python -m playwright install chromium
   ```
4. Copie `.env.exemplo` para `.env` e coloque o usuário e a senha do apLIS. Esse arquivo fica só no seu computador. Se preferir, deixe-o em branco: o robô abre a tela de login e espera você entrar.

## Primeiro uso: mapear as telas (não grava nada)

O robô foi escrito a partir do vídeo. Antes de usar de verdade, rode o mapeamento com um caso de origem e uma IHQ que já existe:

```
python robo_ihq.py --mapear 126-3385 --ihq 726-5062
```

Ele gera `mapa_telas.json` com a estrutura dos campos e botões. Não leva valores dos campos, e nomes em maiúsculas ficam ocultados. Mande esse arquivo para o Claude ajustar os seletores.

## Uso

Lista do dia em PDF (o robô lê os números das requisições de origem, como `126-3385`, e faz um por um):
```
python robo_ihq.py --pdf lista_do_dia.pdf
```

Um caso só:
```
python robo_ihq.py --original 126-3385
```

Todos os casos usam o **painel padrão** de anticorpos definido em `painel_anticorpos` no `config.json`. Para trocar o painel numa execução: `--anticorpos "P63,S100,CK7"`.

Também aceita uma planilha CSV (veja `casos_exemplo.csv`; a coluna de anticorpos é opcional, separe com `|`):
```
python robo_ihq.py --lote casos.csv
```

Opções:
- `--passo-a-passo`: pausa antes de cada gravação no apLIS (recomendado nos primeiros dias).
- `--topografia "Mama esquerda"`: força a topografia quando o laudo de origem tem mais de uma.
- `--supervisor "Nome"`: força o patologista supervisor.
- `--invisivel`: roda sem mostrar a janela do navegador.

## Resultados

- `resultado.csv`: uma linha por caso, com o número da IHQ criada e o status (ok/erro). Um caso que já deu ok não é refeito se rodar o lote de novo.
- `logs/`: log detalhado de cada execução e um print da tela quando algo dá errado.

Atenção: `logs/`, `resultado.csv` e `.perfil_navegador/` têm dados de pacientes. Não compartilhe essas pastas.

## Ajustes

Os nomes de status, o código do exame, o modelo do parecer e os seletores das telas ficam em `config.json`.
