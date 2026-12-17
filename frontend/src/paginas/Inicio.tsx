import { useEffect, useRef, useState, type DragEvent, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, mensagemErro } from '../api'
import { SeloExecucao } from '../componentes/Selo'
import { useSessao } from '../contexto'
import { dataHora, normalizarNumero } from '../formato'
import type { ExecucaoDetalhe } from '../tipos'

const ACEITOS = '.pdf,.xlsx,.xlsm,application/pdf,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'

export default function Inicio() {
  const navegar = useNavigate()
  const { saude } = useSessao()
  const [ativa, setAtiva] = useState<ExecucaoDetalhe | null>(null)
  const [arrastando, setArrastando] = useState(false)
  const [enviando, setEnviando] = useState(false)
  const [erro, setErro] = useState('')
  const [avulso, setAvulso] = useState('')
  const entrada = useRef<HTMLInputElement>(null)

  useEffect(() => { api.ativa().then(setAtiva).catch(() => {}) }, [])

  async function enviar(arquivo: File | undefined) {
    if (!arquivo) return
    setErro('')
    setEnviando(true)
    try {
      const ex = await api.enviarLista(arquivo)
      navegar(`/execucoes/${ex.id}`, { state: { avisos: ex.avisos } })
    } catch (e) {
      setErro(mensagemErro(e))
    } finally {
      setEnviando(false)
      if (entrada.current) entrada.current.value = ''
    }
  }

  function soltar(e: DragEvent) {
    e.preventDefault()
    setArrastando(false)
    enviar(e.dataTransfer.files[0])
  }

  async function casoAvulso(e: FormEvent) {
    e.preventDefault()
    const n = normalizarNumero(avulso)
    if (!n) { setErro('Use o formato 126-12345.'); return }
    try {
      const ex = await api.avulsa(n)
      navegar(`/execucoes/${ex.id}`)
    } catch (err) {
      setErro(mensagemErro(err))
    }
  }

  return (
    <>
      <div className="cabeca">
        <div>
          <div className="sobretitulo">Robô IHQ</div>
          <h1>Imuno-histoquímica do dia</h1>
          <p className="sub">Envie a lista de casos de origem (PDF ou Excel). Você confere a lista, inicia, e o robô leva
            cada caso da Admissão até a Microscopia, pedindo sua confirmação antes de gravar no apLIS.</p>
        </div>
        {saude && <div className={`faixa-modo ${saude.modo}`}>
          {saude.modo === 'real' ? 'Modo real: grava no apLIS após sua confirmação' : 'Modo simulação: o apLIS não é acessado'}
        </div>}
      </div>

      {ativa && (
        <div className="aviso info">
          Execução #{ativa.id} <SeloExecucao status={ativa.status} /> com {ativa.contadores.total} casos, iniciada por{' '}
          {ativa.iniciada_por} às {dataHora(ativa.inicio)}. <Link to={`/execucoes/${ativa.id}`}>Acompanhar</Link>
        </div>
      )}

      <div className="duas">
        <section className="cartao">
          <h2>Enviar lista</h2>
          <label className={`soltar ${arrastando ? 'ativo' : ''}`}
            onDragOver={(e) => { e.preventDefault(); setArrastando(true) }}
            onDragLeave={() => setArrastando(false)} onDrop={soltar}>
            <input ref={entrada} type="file" accept={ACEITOS} disabled={enviando}
              onChange={(e) => enviar(e.target.files?.[0])} aria-label="Arquivo da lista de casos" />
            <strong>{enviando ? 'Lendo arquivo…' : 'Arraste o PDF ou a planilha aqui'}</strong>
            ou clique para escolher. Até 10 MB.
          </label>
          <p className="pequeno">Números com prefixo 726 (IHQ já aberta) são ignorados. Casos repetidos entram uma vez.</p>
          <form className="linha-form" onSubmit={casoAvulso} style={{ marginTop: 18 }}>
            <label className="campo">Ou um caso só
              <input className="mono" placeholder="126-12345" value={avulso} onChange={(e) => setAvulso(e.target.value)} />
            </label>
            <button className="botao">Adicionar</button>
          </form>
          {erro && <div className="aviso erro" role="alert" style={{ marginTop: 14 }}>{erro}</div>}
        </section>

        <section className="cartao">
          <h2>Como funciona</h2>
          <ol className="pequeno" style={{ lineHeight: 1.7, paddingLeft: 18 }}>
            <li>O robô lê a lista e mostra os casos para você conferir antes de começar.</li>
            <li>Para cada caso, confere no apLIS se já existe IHQ aberta. Se existir, não cria outra.</li>
            <li>Lê o patologista e a topografia do laudo de origem. Se houver mais de uma topografia, o caso fica pendente
              para você escolher.</li>
            <li>Antes de criar a IHQ, mudar status ou salvar, ele para e espera você liberar no painel.</li>
            <li>No fim, baixe o relatório com o que deu certo, os pendentes e os erros.</li>
          </ol>
        </section>
      </div>
    </>
  )
}
