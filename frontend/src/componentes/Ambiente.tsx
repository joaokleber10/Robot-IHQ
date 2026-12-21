import type { Saude } from '../tipos'

/** Indicadores do ambiente: onde o robô grava, se está ligado e se pede confirmação. */
export default function Ambiente({ saude, confirmar: doPainel }: { saude: Saude | null; confirmar: boolean | null }) {
  const real = saude?.modo === 'real'
  // ROBO_CONFIRMAR=1 no servidor obriga a confirmação mesmo com a opção do painel desligada
  const confirmar = saude?.confirmacao_forcada ? true : doPainel
  return (
    <div className="ambiente" aria-label="Ambiente">
      <span className={`pilula ${real ? 'perigo' : 'info'}`} title={real ? 'As gravações vão para o apLIS do laboratório'
        : 'Nada é enviado ao apLIS'}>
        <span className="ponto" />{saude ? (real ? 'apLIS real' : 'Simulação') : 'Modo…'}
      </span>
      <span className={`pilula ${saude?.worker_online ? 'ok' : 'erro'}`}>
        <span className="ponto" />{saude?.worker_online ? 'Robô ligado' : 'Robô sem sinal'}
      </span>
      {confirmar !== null && (
        <span className={`pilula ${confirmar ? 'atencao' : 'neutro'}`}
          title={confirmar ? 'O robô para antes de cada gravação' : 'O robô processa a lista sozinho'}>
          <span className="ponto" />{confirmar ? 'Com confirmação' : 'Automático'}
        </span>
      )}
    </div>
  )
}
