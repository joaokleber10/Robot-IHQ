import type { ReactNode } from 'react'

/** Cabeçalho padrão das páginas: trilha curta, título, descrição e ações à direita. */
export default function Cabecalho({ trilha, titulo, descricao, acoes }: {
  trilha?: ReactNode; titulo: ReactNode; descricao?: ReactNode; acoes?: ReactNode
}) {
  return (
    <header className="cabeca">
      <div className="cabeca-texto">
        {trilha && <div className="sobretitulo">{trilha}</div>}
        <h1>{titulo}</h1>
        {descricao && <p className="sub">{descricao}</p>}
      </div>
      {acoes && <div className="acoes">{acoes}</div>}
    </header>
  )
}
