import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, mensagemErro } from '../api'
import { SeloCaso } from '../componentes/Selo'
import { useSessao } from '../contexto'
import { dataHora } from '../formato'
import type { CasoDetalhe, Evento } from '../tipos'

function marca(etapa: number, caso: CasoDetalhe, eventos: Evento[]): [string, string] {
  const ultimo = eventos.filter((e) => e.etapa === etapa).at(-1)
  if (caso.aguardando_etapa === etapa && caso.status === 'aguardando_confirmacao') return ['aguardando', '!']
  if (etapa <= caso.etapa_atual) return ['ok', '✓']
  if (ultimo?.resultado === 'erro') return ['erro', '×']
  if (ultimo?.resultado === 'em_andamento') return ['atual', '•']
  return ['', String(etapa + 1)]
}

export default function CasoPagina() {
  const id = Number(useParams().id)
  const { etapas } = useSessao()
  const [caso, setCaso] = useState<CasoDetalhe | null>(null)
  const [erro, setErro] = useState('')
  const [topo, setTopo] = useState('')

  const carregar = useCallback(() => api.caso(id).then(setCaso).catch((e) => setErro(mensagemErro(e))), [id])
  useEffect(() => { carregar() }, [carregar])
  useEffect(() => {
    if (!caso || !['executando', 'na_fila', 'aguardando_confirmacao'].includes(caso.status)) return
    const t = setInterval(carregar, 3000)
    return () => clearInterval(t)
  }, [caso, carregar])

  if (erro && !caso) return <div className="aviso erro">{erro}</div>
  if (!caso) return <p className="pequeno">Carregando…</p>

  async function salvarTopografia(e: FormEvent) {
    e.preventDefault()
    setErro('')
    try { setCaso(await api.topografia(id, topo)) } catch (err) { setErro(mensagemErro(err)) }
  }

  const podeEscolher = ['pendente', 'erro'].includes(caso.status)

  return (
    <>
      <div className="cabeca">
        <div>
          <div className="sobretitulo"><Link to={`/execucoes/${caso.execucao_id}`}>Execução #{caso.execucao_id}</Link></div>
          <h1 className="mono">{caso.original}{caso.ihq_criada && <> → {caso.ihq_criada}</>}</h1>
          <p className="sub"><SeloCaso status={caso.status} /> Atualizado {dataHora(caso.atualizado_em)}
            {caso.tentativas > 0 && <> · {caso.tentativas} tentativa(s)</>}</p>
        </div>
      </div>
      {caso.erro_msg && <div className={`aviso ${caso.status === 'pendente' ? 'atencao' : 'erro'}`}>{caso.erro_msg}</div>}
      {erro && <div className="aviso erro">{erro}</div>}

      <div className="duas">
        <section className="cartao">
          <h2>Dados que vão para a IHQ</h2>
          <dl className="pequeno" style={{ lineHeight: 1.8, margin: '14px 0 0' }}>
            <dt>Patologista supervisor</dt><dd><strong>{caso.patologista_supervisor ?? '—'}</strong></dd>
            <dt>Topografia</dt><dd><strong>{caso.topografia ?? '—'}</strong></dd>
            <dt>Lâminas ({caso.anticorpos.length})</dt>
            <dd><div className="chips">{caso.anticorpos.map((a) => <span className="chip" key={a}>{a}</span>)}</div></dd>
          </dl>
          {podeEscolher && (
            <form onSubmit={salvarTopografia} style={{ marginTop: 18, display: 'flex', flexDirection: 'column', gap: 10 }}>
              <strong>Escolher topografia e devolver à fila</strong>
              {caso.topografias_encontradas.map((t) => (
                <label key={t} className="pequeno" style={{ display: 'flex', gap: 8 }}>
                  <input type="radio" name="topo" checked={topo === t} onChange={() => setTopo(t)} />{t}
                </label>
              ))}
              <label className="campo">Ou digite
                <input value={topo} onChange={(e) => setTopo(e.target.value)} />
              </label>
              <button className="botao primario" disabled={topo.trim().length < 2}>Salvar e voltar para a fila</button>
            </form>
          )}
        </section>

        <section className="cartao">
          <h2>Etapas</h2>
          <ol className="linha-tempo">
            {etapas.map((et) => {
              const [cls, simbolo] = marca(et.indice, caso, caso.eventos)
              const evs = caso.eventos.filter((e) => e.etapa === et.indice)
              return (
                <li key={et.indice}>
                  <span className={`marca ${cls}`}>{simbolo}</span>
                  <div>
                    <strong>{et.nome}</strong> <span className="pequeno">· {et.tela}{et.grava && ' · grava no apLIS'}</span>
                    {evs.map((e) => (
                      <div key={e.id} className="pequeno">
                        {dataHora(e.inicio)} — {e.mensagem ?? e.resultado}
                        {e.tem_captura && <> · <a href={api.capturaUrl(e.id)} target="_blank" rel="noreferrer">ver tela</a></>}
                      </div>
                    ))}
                  </div>
                </li>
              )
            })}
          </ol>
        </section>
      </div>
    </>
  )
}
