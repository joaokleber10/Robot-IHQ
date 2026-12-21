import { useEffect, useState } from 'react'
import Icone from './Icone'

type Tema = 'claro' | 'escuro'

function temaInicial(): Tema {
  const atual = document.documentElement.dataset.tema
  if (atual === 'claro' || atual === 'escuro') return atual
  const salvo = localStorage.getItem('tema')
  if (salvo === 'claro' || salvo === 'escuro') return salvo
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'escuro' : 'claro'
}

/** Seletor de tema em dois segmentos (Claro | Escuro). A escolha fica salva no navegador. */
export default function BotaoTema() {
  const [tema, setTema] = useState<Tema>(temaInicial)

  useEffect(() => {
    document.documentElement.dataset.tema = tema
    localStorage.setItem('tema', tema)
  }, [tema])

  return (
    <div className="seletor-tema" role="group" aria-label="Tema">
      {(['claro', 'escuro'] as const).map((t) => (
        <button key={t} type="button" aria-pressed={tema === t} onClick={() => setTema(t)}>
          <Icone nome={t === 'claro' ? 'sol' : 'lua'} tamanho={15} />{t === 'claro' ? 'Claro' : 'Escuro'}
        </button>
      ))}
    </div>
  )
}
