# Robô v1 (linha de comando)

Primeira versão, sem painel. Fica aqui só para o **modo de mapeamento**, usado na calibração dos seletores
com o João acompanhando (`--mapear` só lê as telas, não grava nada):

```
cp ../backend/config.padrao.json config.json
pip install -r requirements.txt
python robo_ihq.py --mapear 126-XXXXX --ihq 726-XXXX
```

O sistema em uso é o da raiz do repositório (painel + API + worker).
