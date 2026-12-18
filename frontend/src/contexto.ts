import { createContext, useContext } from 'react'
import type { Etapa, Saude, Usuario } from './tipos'

export interface Sessao { usuario: Usuario; etapas: Etapa[]; saude: Saude | null }

export const SessaoCtx = createContext<Sessao | null>(null)

export function useSessao(): Sessao {
  const s = useContext(SessaoCtx)
  if (!s) throw new Error('useSessao fora do provedor')
  return s
}
