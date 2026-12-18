import { useEffect, useRef, useState, type DragEvent, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, mensagemErro } from '../api'
import Cabecalho from '../componentes/Cabecalho'
import Icone from '../componentes/Icone'
import { SeloExecucao } from '../componentes/Selo'
import { dataHora, normalizarNumero } from '../formato'
import type { ExecucaoDetalhe } from '../tipos'

const ACEITOS = '.pdf,.xlsx,.xlsm,application/pdf,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'

export default function Inicio() {
  const navegar = useNavigate()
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
      <Cabecalho trilha="Processar lista" titulo="Imuno-histoquímica do dia"
        descricao="Envie a lista de casos de origem. Você confere, inicia, e o robô leva cada caso da Admissão até a Microscopia." />

      {ativa && (
        <div className="aviso info aviso-acao">
          <span>Execução #{ativa.id} <SeloExecucao status={ativa.status} /> com {ativa.contadores.total} casos, iniciada por{' '}
            {ativa.iniciada_por} às {dataHora(ativa.inicio)}.</span>
          <Link className="botao pequeno" to={`/execucoes/${ativa.id}`}>Acompanhar</Link>
        </div>
      )}

      <div className="duas">
        <section className="cartao">
          <div className="cartao-cabeca">
            <div><h2>Enviar lista</h2><p>PDF ou planilha com os números 126-… dos casos de origem.</p></div>
          </div>
          <label className={`soltar ${arrastando ? 'ativo' : ''} ${enviando ? 'enviando' : ''}`}
            onDragOver={(e) => { e.preventDefault(); setArrastando(true) }}
            onDragLeave={() => setArrastando(false)} onDrop={soltar}>
            <input ref={entrada} type="file" accept={ACEITOS} disabled={enviando}
              onChange={(e) => enviar(e.target.files?.[0])} aria-label="Arquivo da lista de casos" />
            <span className="soltar-icone">{enviando ? <span className="girando" /> : <Icone nome="enviar" tamanho={26} />}</span>
            <strong>{enviando ? 'Lendo o arquivo…' : arrastando ? 'Solte para enviar' : 'Arraste o arquivo aqui'}</strong>
            <span>ou <u>clique para escolher</u></span>
            <span className="formatos"><span>PDF</span><span>XLSX</span><span>até 10 MB</span></span>
          </label>
          <p className="pequeno nota">Números de IHQ (726, 727…) são ignorados e casos repetidos entram uma vez.</p>

          <div className="divisor"><span>ou um caso só</span></div>
          <form className="linha-form" onSubmit={casoAvulso}>
            <label className="campo"><span className="visualmente-oculto">Número do caso</span>
              <input className="mono" placeholder="126-12345" value={avulso} onChange={(e) => setAvulso(e.target.value)} />
            </label>
            <button className="botao"><Icone nome="mais" tamanho={16} />Adicionar</button>
          </form>
          {erro && <div className="aviso erro" role="alert">{erro}</div>}
        </section>

        <section className="cartao">
          <div className="cartao-cabeca"><div><h2>Como funciona</h2><p>O que o robô faz em cada caso da lista.</p></div></div>
          <ol className="passos">
            <li><strong>Você confere a lista</strong>O robô lê o arquivo e mostra os casos antes de começar.</li>
            <li><strong>Checa se já existe IHQ</strong>Se o caso já tem IHQ aberta no apLIS, não cria outra.</li>
            <li><strong>Abre e prepara a IHQ</strong>Usa o supervisor e a 1ª topografia do laudo, inclui as lâminas do painel.</li>
            <li><strong>Leva até a Microscopia</strong>Preenche diagnóstico e laudo microscópico e marca a interpretação dos anticorpos. Não assina o laudo.</li>
            <li><strong>Relatório no fim</strong>Baixe o que deu certo, os pendentes e os erros. Erros seguidos pausam a fila.</li>
          </ol>
        </section>
      </div>
    </>
  )
}
