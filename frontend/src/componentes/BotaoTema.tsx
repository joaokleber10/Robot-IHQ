import { useEffect, useState } from 'react'

type Tema = 'claro' | 'escuro'

function temaInicial(): Tema {
  const salvo = localStorage.getItem('tema')
  if (salvo === 'claro' || salvo === 'escuro') return salvo
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'escuro' : 'claro'
}

export default function BotaoTema() {
  const [tema, setTema] = useState<Tema>(temaInicial)

  useEffect(() => {
    document.documentElement.dataset.tema = tema
    localStorage.setItem('tema', tema)
  }, [tema])

  const escuro = tema === 'escuro'
  return (
    <button type="button" className="botao pequeno tema" aria-pressed={escuro}
      title={escuro ? 'Usar tema claro' : 'Usar tema escuro'}
      onClick={() => setTema(escuro ? 'claro' : 'escuro')}>
      {escuro ? '☀ Tema claro' : '☾ Tema escuro'}
    </button>
  )
}
