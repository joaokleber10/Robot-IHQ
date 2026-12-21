import { useState, type FormEvent } from 'react'
import { Link, useLocation, useParams } from 'react-router-dom'
import { api, mensagemErro } from '../api'
import Cabecalho from '../componentes/Cabecalho'
import CartaoConfirmacao from '../componentes/CartaoConfirmacao'
import Icone from '../componentes/Icone'
import Contadores from '../componentes/Contadores'
import { SeloCaso, SeloExecucao } from '../componentes/Selo'
import { useSessao } from '../contexto'
import { dataHora, normalizarNumero, progresso } from '../formato'
import { useExecucao } from '../useExecucao'

export default function ExecucaoPagina() {
  const id = Number(useParams().id)
  const avisosEnvio = (useLocation().state as { avisos?: string[] } | null)?.avisos ?? []
  const { etapas, saude, usuario } = useSessao()
  const { ex, setEx, erro: erroCarga, recarregar } = useExecucao(id)
  const [erro, setErro] = useState('')
  const [novo, setNovo] = useState('')
  const [ciente, setCiente] = useState(false)

  if (erroCarga) return <div className="aviso erro">{erroCarga}</div>
  if (!ex) return <p className="pequeno">Carregando…</p>

  const avisos = ex.avisos.length ? ex.avisos : avisosEnvio
  const conferencia = ex.status === 'conferencia'
  const ativa = ['na_fila', 'executando', 'pausada'].includes(ex.status)
  const real = ex.modo === 'real'
  const aguardando = ex.casos.filter((c) => c.status === 'aguardando_confirmacao')

  async function fazer(f: () => Promise<unknown>) {
    setErro('')
    try { await f(); await recarregar() } catch (e) { setErro(mensagemErro(e)) }
  }

  async function adicionar(e: FormEvent) {
    e.preventDefault()
    const n = normalizarNumero(novo)
    if (!n) { setErro('Use o formato 126-12345.'); return }
    await fazer(async () => { setEx(await api.adicionarCaso(id, n)); setNovo('') })
  }

  return (
    <>
      <Cabecalho
        trilha={<>Execução #{ex.id} · {ex.origem_arquivo ?? 'caso avulso'}</>}
        titulo={conferencia ? 'Confira a lista' : ativa ? 'Acompanhando o robô' : 'Resultado da execução'}
        descricao={<><SeloExecucao status={ex.status} /> Criada por {ex.iniciada_por} em {dataHora(ex.criada_em)}
          {ex.fim && <> · terminou {dataHora(ex.fim)}</>} · modo {real ? 'apLIS real' : 'simulação'}
          {ex.aplis_usuario && <> · login do apLIS: <strong>{ex.aplis_usuario}</strong></>}</>}
        acoes={<>
          {ex.status === 'executando' || ex.status === 'na_fila'
            ? <button className="botao" onClick={() => fazer(() => api.acao(id, 'pausar'))}><Icone nome="pausa" tamanho={16} />Pausar</button> : null}
          {ex.status === 'pausada' && <button className="botao primario" onClick={() => fazer(() => api.acao(id, 'retomar'))}>Retomar</button>}
          {(ativa || conferencia) && <button className="botao perigo" onClick={() => fazer(() => api.acao(id, 'cancelar'))}>Cancelar</button>}
          {ex.status === 'concluida' && ex.contadores.erro > 0 &&
            <button className="botao" onClick={() => fazer(() => api.acao(id, 'reprocessar-erros'))}>Reprocessar erros</button>}
          {!conferencia && <a className="botao" href={api.relatorioUrl(id)}><Icone nome="arquivo" tamanho={16} />Baixar relatório</a>}
        </>} />

      {erro && <div className="aviso erro" role="alert">{erro}</div>}
      {avisos.length > 0 && (
        <div className="aviso atencao"><strong>Avisos da leitura do arquivo</strong>
          <ul>{avisos.map((a) => <li key={a}>{a}</li>)}</ul></div>
      )}
      {ativa && saude && !saude.worker_online && (
        <div className="aviso erro">O robô está sem sinal. Verifique se o serviço "robo" está rodando no servidor.</div>
      )}
      {ex.status === 'pausada' && <div className="aviso atencao">Execução pausada. O robô pausa sozinho em falha de login ou depois de vários casos seguidos com erro: confira o motivo nos casos e retome.</div>}

      {aguardando.map((c) => <CartaoConfirmacao key={`${c.id}-${c.aguardando_etapa}`} caso={c} aoResponder={recarregar} />)}

      <Contadores c={ex.contadores} />

      {conferencia && (
        <section className="cartao">
          <div className="cartao-cabeca"><div><h2>Antes de iniciar</h2><p>Inclua casos que faltaram ou remova os que não devem entrar.</p></div></div>
          <form className="linha-form" onSubmit={adicionar}>
            <label className="campo">Adicionar caso
              <input className="mono" placeholder="126-12345" value={novo} onChange={(e) => setNovo(e.target.value)} />
            </label>
            <button className="botao">Adicionar</button>
          </form>
          {real && (
            <p className="pequeno">{usuario.aplis_conectado
              ? <>O robô vai entrar no apLIS com o seu login, <strong>{usuario.nome}</strong>.</>
              : <>Você entrou com a senha do painel: o robô usa a conta do apLIS configurada no servidor.</>}</p>
          )}
          {real && (
            <label className="caixa-ciente">
              <input type="checkbox" checked={ciente} onChange={(e) => setCiente(e.target.checked)} />
              Confirmo que esta lista deve ser processada no apLIS real.
            </label>
          )}
          <div className="acoes">
            <button className="botao primario" disabled={ex.casos.length === 0 || (real && !ciente)}
              onClick={() => fazer(() => api.iniciar(id))}>Iniciar com {ex.casos.length} casos</button>
          </div>
        </section>
      )}

      <section className="cartao">
        <div className="cartao-cabeca"><div><h2>Casos</h2><p>{ex.casos.length} na lista. Clique no número para ver as etapas.</p></div></div>
        <div className="rolagem">
          <table className="tabela">
            <thead><tr><th>Caso de origem</th><th>IHQ</th><th>Etapa</th><th>Situação</th><th>Detalhe</th><th /></tr></thead>
            <tbody>
              {ex.casos.map((c) => (
                <tr key={c.id}>
                  <td className="mono"><Link to={`/casos/${c.id}`}>{c.original}</Link>
                    {c.linha_planilha && <div className="pequeno">linha {c.linha_planilha}</div>}</td>
                  <td className="mono">{c.ihq_criada ?? '—'}</td>
                  <td className="col-etapa">
                    <div className="pequeno">{etapas[c.etapa_atual]?.nome ?? 'Não iniciado'}</div>
                    <div className="barra"><div style={{ width: `${progresso(c, etapas.length)}%` }} /></div>
                  </td>
                  <td><SeloCaso status={c.status} /></td>
                  <td className="pequeno col-detalhe">{c.erro_msg ?? c.topografia ?? ''}</td>
                  <td>{conferencia &&
                    <button className="botao pequeno" onClick={() => fazer(async () => setEx(await api.removerCaso(id, c.id)))}>
                      Remover</button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {ex.casos.length === 0 && <div className="vazio">Nenhum caso na lista.</div>}
        </div>
      </section>
    </>
  )
}
