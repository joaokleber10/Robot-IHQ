import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, mensagemErro } from '../api'
import { SeloExecucao } from '../componentes/Selo'
import { dataHora, ROTULO_EXECUCAO } from '../formato'
import type { Execucao, StatusExecucao } from '../tipos'

export default function Historico() {
  const [filtro, setFiltro] = useState<{ status: StatusExecucao | ''; desde: string; ate: string; caso: string }>(
    { status: '', desde: '', ate: '', caso: '' })
  const [lista, setLista] = useState<Execucao[] | null>(null)
  const [erro, setErro] = useState('')

  useEffect(() => {
    const t = setTimeout(() => api.historico(filtro).then(setLista).catch((e) => setErro(mensagemErro(e))), 250)
    return () => clearTimeout(t)
  }, [filtro])

  const mudar = (k: keyof typeof filtro) => (e: { target: { value: string } }) => setFiltro({ ...filtro, [k]: e.target.value })

  return (
    <>
      <div className="cabeca"><div><div className="sobretitulo">Robô IHQ</div><h1>Histórico</h1></div></div>
      <section className="cartao">
        <div className="linha-form">
          <label className="campo">Caso ou IHQ<input className="mono" value={filtro.caso} onChange={mudar('caso')} placeholder="126-…" /></label>
          <label className="campo">Situação
            <select value={filtro.status} onChange={mudar('status')}>
              <option value="">Todas</option>
              {Object.entries(ROTULO_EXECUCAO).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
          <label className="campo">De<input type="date" value={filtro.desde} onChange={mudar('desde')} /></label>
          <label className="campo">Até<input type="date" value={filtro.ate} onChange={mudar('ate')} /></label>
        </div>
      </section>
      {erro && <div className="aviso erro">{erro}</div>}
      <section className="cartao rolagem">
        <table className="tabela">
          <thead><tr><th>#</th><th>Criada</th><th>Por</th><th>Arquivo</th><th>Situação</th><th>Casos</th><th>Ok</th><th>Pend.</th><th>Erro</th></tr></thead>
          <tbody>
            {lista?.map((e) => (
              <tr key={e.id}>
                <td><Link to={`/execucoes/${e.id}`}>#{e.id}</Link></td>
                <td>{dataHora(e.criada_em)}</td><td>{e.iniciada_por}</td>
                <td className="pequeno">{e.origem_arquivo ?? 'avulso'}</td>
                <td><SeloExecucao status={e.status} /></td>
                <td>{e.contadores.total}</td><td>{e.contadores.ok}</td><td>{e.contadores.pendente}</td><td>{e.contadores.erro}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {lista?.length === 0 && <div className="vazio">Nenhuma execução encontrada.</div>}
      </section>
    </>
  )
}
