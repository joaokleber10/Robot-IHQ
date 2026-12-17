import type { Contadores as C } from '../tipos'

export default function Contadores({ c }: { c: C }) {
  const itens: [string, number, string?][] = [
    ['Casos na lista', c.total], ['Concluídos', c.ok, 'var(--ok)'], ['Na fila', c.na_fila + c.executando],
    ['Pendentes', c.pendente, 'var(--atencao)'], ['Com erro', c.erro, 'var(--erro)'], ['Já existentes', c.ja_existente],
  ]
  return (
    <div className="grade">
      {itens.map(([nome, v, cor]) => (
        <div className="numero" key={nome}><span>{nome}</span><strong style={{ color: cor }}>{v}</strong></div>
      ))}
    </div>
  )
}
