import type { Contadores as C } from '../tipos'

export default function Contadores({ c }: { c: C }) {
  const itens: [string, number, string][] = [
    ['Casos na lista', c.total, 'neutro'], ['Concluídos', c.ok, 'ok'], ['Na fila', c.na_fila + c.executando, 'ativo'],
    ['Pendentes', c.pendente, 'atencao'], ['Com erro', c.erro, 'erro'], ['Já existentes', c.ja_existente, 'neutro'],
  ]
  return (
    <div className="grade">
      {itens.map(([nome, v, tom]) => (
        <div className={`numero ${tom}`} key={nome}><span>{nome}</span><strong>{v}</strong></div>
      ))}
    </div>
  )
}
