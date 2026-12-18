import { useEffect, useState, type FormEvent } from 'react'
import { api, mensagemErro } from '../api'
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

  useEffect(() => {
    api.config().then(setCfg).catch((e) => setMsg({ tipo: 'erro', texto: mensagemErro(e) }))
    if (admin) api.usuarios().then(setUsuarios).catch(() => {})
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
      <div className="cabeca"><div><div className="sobretitulo">Robô IHQ</div><h1>Painel e configurações</h1>
        {!admin && <p className="sub">Só administradores alteram estas configurações.</p>}</div></div>
      {msg && <div className={`aviso ${msg.tipo}`} role="status">{msg.texto}</div>}

      <form className="duas" onSubmit={salvar}>
        <section className="cartao">
          <h2>Painel de anticorpos</h2>
          <p className="pequeno">Uma lâmina por anticorpo, nesta ordem, em todos os casos.</p>
          <ul style={{ listStyle: 'none', padding: 0, margin: '12px 0', display: 'flex', flexDirection: 'column', gap: 6 }}>
            {cfg.painel_anticorpos.map((a, i) => (
              <li key={a} className="chip" style={{ justifyContent: 'space-between', borderRadius: 10 }}>
                <span>{i + 1}. {a}</span>
                {admin && <span>
                  <button type="button" aria-label={`Subir ${a}`} onClick={() => mover(i, -1)}>↑</button>
                  <button type="button" aria-label={`Descer ${a}`} onClick={() => mover(i, 1)}>↓</button>
                  <button type="button" aria-label={`Remover ${a}`}
                    onClick={() => setCfg({ ...cfg, painel_anticorpos: cfg.painel_anticorpos.filter((x) => x !== a) })}>×</button>
                </span>}
              </li>
            ))}
          </ul>
          {admin && <div className="linha-form">
            <label className="campo">Novo anticorpo<input value={novoAc} onChange={(e) => setNovoAc(e.target.value)} /></label>
            <button type="button" className="botao" disabled={!novoAc.trim() || cfg.painel_anticorpos.includes(novoAc.trim())}
              onClick={() => { setCfg({ ...cfg, painel_anticorpos: [...cfg.painel_anticorpos, novoAc.trim()] }); setNovoAc('') }}>
              Incluir</button>
          </div>}
        </section>
        <section className="cartao" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          <h2>Parâmetros</h2>
          <label className="campo">Patologista supervisor de todas as IHQs (vazio = o do laudo de origem)
            <input value={cfg.patologista_supervisor} disabled={!admin}
              onChange={(e) => setCfg({ ...cfg, patologista_supervisor: e.target.value })} />
          </label>
          <label className="campo">Modelo do parecer macroscópico ({'{original}'} vira o número do caso)
            <textarea value={cfg.modelo_parecer} disabled={!admin}
              onChange={(e) => setCfg({ ...cfg, modelo_parecer: e.target.value })} />
          </label>
          <div className="linha-form">
            <label className="campo">Espera máxima por tela (segundos)
              <input type="number" min={2} max={120} value={cfg.tempo_espera_ms / 1000} disabled={!admin}
                onChange={(e) => setCfg({ ...cfg, tempo_espera_ms: Number(e.target.value) * 1000 })} />
            </label>
            <label className="campo">Novas tentativas em falha temporária
              <input type="number" min={0} max={5} value={cfg.max_tentativas} disabled={!admin}
                onChange={(e) => setCfg({ ...cfg, max_tentativas: Number(e.target.value) })} />
            </label>
          </div>
          <label className="pequeno" style={{ display: 'flex', gap: 8, alignItems: 'flex-start' }}>
            <input type="checkbox" checked={cfg.confirmar_gravacoes} disabled={!admin}
              onChange={(e) => setCfg({ ...cfg, confirmar_gravacoes: e.target.checked })} />
            <span><strong>Pedir confirmação antes de cada gravação no apLIS.</strong> Desligado, o robô processa a lista
              inteira sozinho. Ligue durante a calibração ou para acompanhar casos específicos.</span>
          </label>
          <label className="campo">Pausar depois de quantos casos seguidos com erro (0 = nunca)
            <input type="number" min={0} max={50} value={cfg.pausar_apos_erros_seguidos} disabled={!admin}
              onChange={(e) => setCfg({ ...cfg, pausar_apos_erros_seguidos: Number(e.target.value) })} />
          </label>
          {admin && <div className="acoes"><button className="botao primario">Salvar configurações</button></div>}
        </section>
      </form>

      {admin && (
        <section className="cartao">
          <h2>Usuários do painel</h2>
          <table className="tabela"><tbody>
            {usuarios.map((u) => <tr key={u.id}><td>{u.nome}</td><td>{u.papel === 'admin' ? 'Administrador' : 'Operador'}</td></tr>)}
          </tbody></table>
          <form className="linha-form" onSubmit={criarUsuario} style={{ marginTop: 14 }}>
            <label className="campo">Nome<input value={nu.nome} onChange={(e) => setNu({ ...nu, nome: e.target.value })} required /></label>
            <label className="campo">Senha (mín. 8)<input type="password" autoComplete="new-password" value={nu.senha} minLength={8}
              onChange={(e) => setNu({ ...nu, senha: e.target.value })} required /></label>
            <label className="campo">Papel
              <select value={nu.papel} onChange={(e) => setNu({ ...nu, papel: e.target.value })}>
                <option value="operador">Operador</option><option value="admin">Administrador</option>
              </select></label>
            <button className="botao">Criar usuário</button>
          </form>
        </section>
      )}
    </>
  )
}
