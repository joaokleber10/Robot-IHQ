import { useEffect, useState, type FormEvent } from 'react'
import { api, mensagemErro } from '../api'
import Cabecalho from '../componentes/Cabecalho'
import Icone from '../componentes/Icone'
import { useSessao } from '../contexto'
import type { Config, Usuario } from '../tipos'

export default function Configuracao() {
  const { usuario } = useSessao()
  const admin = usuario.papel === 'admin'
  const [cfg, setCfg] = useState<Config | null>(null)
  const [novoAc, setNovoAc] = useState('')
  const [msg, setMsg] = useState<{ tipo: 'info' | 'erro'; texto: string } | null>(null)
  const [usuarios, setUsuarios] = useState<Usuario[]>([])
  const [nu, setNu] = useState({ nome: '', senha: '', papel: 'operador' })
  const [podeDesligar, setPodeDesligar] = useState(false)
  const [desligar, setDesligar] = useState<'nada' | 'confirmar' | 'desligando' | 'desligado'>('nada')

  useEffect(() => {
    api.config().then(setCfg).catch((e) => setMsg({ tipo: 'erro', texto: mensagemErro(e) }))
    if (admin) api.usuarios().then(setUsuarios).catch(() => {})
    if (admin) api.saude().then((h) => setPodeDesligar(!!h.pode_desligar)).catch(() => {})
  }, [admin])

  if (!cfg) return msg ? <div className="aviso erro">{msg.texto}</div> : <p className="pequeno">Carregando…</p>

  function mover(i: number, d: number) {
    const l = [...cfg!.painel_anticorpos]
    const j = i + d
    if (j < 0 || j >= l.length) return
    ;[l[i], l[j]] = [l[j], l[i]]
    setCfg({ ...cfg!, painel_anticorpos: l })
  }

  async function salvar(e: FormEvent) {
    e.preventDefault()
    try {
      setCfg(await api.salvarConfig(cfg!))
      setMsg({ tipo: 'info', texto: 'Salvo. Vale para as próximas listas enviadas.' })
    } catch (err) {
      setMsg({ tipo: 'erro', texto: mensagemErro(err) })
    }
  }

  async function desligarRobo() {
    setDesligar('desligando')
    try {
      await api.desligar()
      setDesligar('desligado')
    } catch (err) {
      setDesligar('nada')
      setMsg({ tipo: 'erro', texto: mensagemErro(err) })
    }
  }

  async function criarUsuario(e: FormEvent) {
    e.preventDefault()
    try {
      await api.criarUsuario(nu.nome.trim(), nu.senha, nu.papel)
      setUsuarios(await api.usuarios())
      setNu({ nome: '', senha: '', papel: 'operador' })
    } catch (err) {
      setMsg({ tipo: 'erro', texto: mensagemErro(err) })
    }
  }

  return (
    <>
      <Cabecalho trilha="Painel e configurações" titulo="Como o robô trabalha"
        descricao={admin ? 'As mudanças valem para as próximas listas enviadas.' : 'Só administradores alteram estas configurações.'} />
      {msg && <div className={`aviso ${msg.tipo}`} role="status">{msg.texto}</div>}

      <form className="config" onSubmit={salvar}>
        <section className="cartao">
          <div className="cartao-cabeca">
            <div><h2>Painel de anticorpos</h2><p>Uma lâmina por anticorpo, nesta ordem, em todos os casos. Na Microscopia, o 1º
              recebe Negativo e os demais Positivo.</p></div>
            <span className="contagem">{cfg.painel_anticorpos.length}</span>
          </div>
          <ol className="lista-anticorpos">
            {cfg.painel_anticorpos.map((a, i) => (
              <li key={a}>
                <span className="ordem">{i + 1}</span>
                <span className="nome">{a}</span>
                {admin && <span className="botoes">
                  <button type="button" className="botao-icone" aria-label={`Subir ${a}`} disabled={i === 0}
                    onClick={() => mover(i, -1)}><Icone nome="cima" tamanho={16} /></button>
                  <button type="button" className="botao-icone" aria-label={`Descer ${a}`}
                    disabled={i === cfg.painel_anticorpos.length - 1} onClick={() => mover(i, 1)}><Icone nome="baixo" tamanho={16} /></button>
                  <button type="button" className="botao-icone perigo" aria-label={`Remover ${a}`}
                    onClick={() => setCfg({ ...cfg, painel_anticorpos: cfg.painel_anticorpos.filter((x) => x !== a) })}>
                    <Icone nome="lixo" tamanho={16} /></button>
                </span>}
              </li>
            ))}
          </ol>
          {admin && <div className="linha-form">
            <label className="campo"><span className="visualmente-oculto">Novo anticorpo</span>
              <input placeholder="Nome como no cadastro do apLIS" value={novoAc} onChange={(e) => setNovoAc(e.target.value)} /></label>
            <button type="button" className="botao" disabled={!novoAc.trim() || cfg.painel_anticorpos.includes(novoAc.trim())}
              onClick={() => { setCfg({ ...cfg, painel_anticorpos: [...cfg.painel_anticorpos, novoAc.trim()] }); setNovoAc('') }}>
              <Icone nome="mais" tamanho={16} />Incluir</button>
          </div>}
        </section>

        <div className="coluna">
          <section className="cartao">
            <div className="cartao-cabeca"><div><h2>Preenchimento da Técnica</h2><p>O que o robô escreve em cada IHQ.</p></div></div>
            <div className="campos">
              <label className="campo">Patologista supervisor
                <input value={cfg.patologista_supervisor} disabled={!admin}
                  onChange={(e) => setCfg({ ...cfg, patologista_supervisor: e.target.value })} />
                <small>Vazio usa o patologista do laudo de origem.</small>
              </label>
              <label className="campo">Modelo do parecer macroscópico
                <textarea value={cfg.modelo_parecer} disabled={!admin}
                  onChange={(e) => setCfg({ ...cfg, modelo_parecer: e.target.value })} />
                <small><code>{'{original}'}</code> vira o número do caso de origem.</small>
              </label>
            </div>
          </section>

          <section className="cartao">
            <div className="cartao-cabeca"><div><h2>Execução</h2><p>Segurança e tolerância a falhas.</p></div></div>
            <div className="campos">
              <label className={`interruptor ${cfg.confirmar_gravacoes ? 'ligado' : ''}`}>
                <input type="checkbox" role="switch" checked={cfg.confirmar_gravacoes} disabled={!admin}
                  onChange={(e) => setCfg({ ...cfg, confirmar_gravacoes: e.target.checked })} />
                <span className="trilho" aria-hidden="true"><span /></span>
                <span><strong>Pedir confirmação antes de cada gravação</strong>
                  <small>Desligado, o robô processa a lista inteira sozinho. Ligue para calibrar ou acompanhar casos.</small></span>
              </label>
              <div className="tres">
                <label className="campo">Espera por tela
                  <span className="com-sufixo"><input type="number" min={2} max={120} value={cfg.tempo_espera_ms / 1000} disabled={!admin}
                    onChange={(e) => setCfg({ ...cfg, tempo_espera_ms: Number(e.target.value) * 1000 })} /><em>s</em></span>
                </label>
                <label className="campo">Novas tentativas
                  <input type="number" min={0} max={5} value={cfg.max_tentativas} disabled={!admin}
                    onChange={(e) => setCfg({ ...cfg, max_tentativas: Number(e.target.value) })} />
                </label>
                <label className="campo">Pausar após erros
                  <span className="com-sufixo"><input type="number" min={0} max={50} value={cfg.pausar_apos_erros_seguidos}
                    disabled={!admin} onChange={(e) => setCfg({ ...cfg, pausar_apos_erros_seguidos: Number(e.target.value) })} />
                    <em>casos</em></span>
                </label>
              </div>
              <small className="pequeno">Tentativas valem só para falhas temporárias. Pausar com 0 desliga a pausa automática.</small>
            </div>
          </section>
        </div>

        {admin && <div className="barra-salvar"><span className="pequeno">Revise antes de salvar.</span>
          <button className="botao primario"><Icone nome="check" tamanho={16} />Salvar configurações</button></div>}
      </form>

      {admin && (
        <section className="cartao">
          <div className="cartao-cabeca"><div><h2>Usuários do painel</h2><p>Quem pode enviar listas e acompanhar o robô.</p></div></div>
          <ul className="lista-usuarios">
            {usuarios.map((u) => (
              <li key={u.id}><span className="avatar" aria-hidden="true">{u.nome.slice(0, 2).toUpperCase()}</span>
                <strong>{u.nome}</strong>
                <span className={`selo ${u.papel === 'admin' ? 'ativo' : 'neutro'}`}>{u.papel === 'admin' ? 'Administrador' : 'Operador'}</span>
              </li>
            ))}
          </ul>
          <form className="linha-form" onSubmit={criarUsuario}>
            <label className="campo">Nome<input value={nu.nome} onChange={(e) => setNu({ ...nu, nome: e.target.value })} required /></label>
            <label className="campo">Senha (mín. 8)<input type="password" autoComplete="new-password" value={nu.senha} minLength={8}
              onChange={(e) => setNu({ ...nu, senha: e.target.value })} required /></label>
            <label className="campo">Papel
              <select value={nu.papel} onChange={(e) => setNu({ ...nu, papel: e.target.value })}>
                <option value="operador">Operador</option><option value="admin">Administrador</option>
              </select></label>
            <button className="botao"><Icone nome="usuario" tamanho={16} />Criar usuário</button>
          </form>
        </section>
      )}

      {admin && podeDesligar && (
        <section className="cartao">
          <div className="cartao-cabeca"><div><h2>Desligar o robô</h2>
            <p>Desliga o robô e este painel no computador do robô. Para ligar de novo, use o atalho Robô IHQ naquele computador.</p></div></div>
          {desligar === 'desligado' ? (
            <div className="aviso info" role="status">Robô desligado. Esta página para de responder; para voltar, ligue pelo atalho Robô IHQ.</div>
          ) : desligar === 'nada' ? (
            <button type="button" className="botao perigo" onClick={() => setDesligar('confirmar')}>
              <Icone nome="pausa" tamanho={16} />Desligar robô</button>
          ) : (
            <div className="linha-form">
              <span>Tem certeza? Se uma lista estiver rodando, ela para no caso atual.</span>
              <button type="button" className="botao perigo" disabled={desligar === 'desligando'} onClick={desligarRobo}>
                {desligar === 'desligando' ? 'Desligando…' : 'Sim, desligar'}</button>
              <button type="button" className="botao" disabled={desligar === 'desligando'} onClick={() => setDesligar('nada')}>Cancelar</button>
            </div>
          )}
        </section>
      )}
    </>
  )
}
