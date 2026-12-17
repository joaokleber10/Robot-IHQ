import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, mensagemErro } from '../api'
import { useSessao } from '../contexto'
import type { Caso, CasoDetalhe } from '../tipos'

/** Aparece quando o robô parou antes de gravar no apLIS. Nada é gravado sem este clique. */
export default function CartaoConfirmacao({ caso, aoResponder }: { caso: Caso; aoResponder: () => void }) {
  const { etapas } = useSessao()
  const [detalhe, setDetalhe] = useState<CasoDetalhe | null>(null)
  const [enviando, setEnviando] = useState(false)
  const [erro, setErro] = useState('')
  const etapa = caso.aguardando_etapa ?? -1
  const nome = etapas[etapa]?.nome ?? `Etapa ${etapa + 1}`

  const ultimo = detalhe?.eventos.filter((e) => e.etapa === etapa && e.resultado === 'aguardando').at(-1)
  useEffect(() => { api.caso(caso.id).then(setDetalhe).catch(() => {}) }, [caso.id, etapa])

  async function responder(aprovar: boolean) {
    setEnviando(true)
    setErro('')
    try {
      await api.confirmar(caso.id, etapa, aprovar)
      aoResponder()
    } catch (e) {
      setErro(mensagemErro(e))
    } finally {
      setEnviando(false)
    }
  }

  return (
    <section className="cartao confirmar" aria-live="polite">
      <div className="sobretitulo" style={{ color: 'var(--atencao)' }}>Aguardando sua confirmação</div>
      <h2 style={{ marginTop: 6 }}>
        {nome} · <Link to={`/casos/${caso.id}`} className="mono">{caso.original}</Link>
        {caso.ihq_criada && <> → <span className="mono">{caso.ihq_criada}</span></>}
      </h2>
      <p className="pequeno">
        O robô vai gravar esta etapa no apLIS. Confira o caso
        {caso.topografia && <> (topografia <strong>{caso.topografia}</strong>)</>}
        {caso.patologista_supervisor && <>, supervisor <strong>{caso.patologista_supervisor}</strong></>}
        {nome.includes('Salvar') ? <> e as lâminas: <strong>{caso.anticorpos.join(', ')}</strong></> : null}.
      </p>
      {ultimo?.tem_captura && <img src={api.capturaUrl(ultimo.id)} alt="Tela do apLIS antes de gravar" />}
      <div className="acoes" style={{ marginTop: 14 }}>
        <button className="botao primario" disabled={enviando} onClick={() => responder(true)}>Liberar gravação</button>
        <button className="botao perigo" disabled={enviando} onClick={() => responder(false)}>Recusar e marcar erro</button>
      </div>
      {erro && <div className="aviso erro" style={{ marginTop: 10 }}>{erro}</div>}
    </section>
  )
}
