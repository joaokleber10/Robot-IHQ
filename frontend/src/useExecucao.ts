import { useCallback, useEffect, useState } from 'react'
import { api, BASE } from './api'
import type { ExecucaoDetalhe } from './tipos'

const ATIVAS = ['na_fila', 'executando', 'pausada']

/** Carrega a execução e, enquanto ela estiver ativa, acompanha ao vivo (SSE, com recarga de segurança). */
export function useExecucao(id: number) {
  const [ex, setEx] = useState<ExecucaoDetalhe | null>(null)
  const [erro, setErro] = useState('')

  const recarregar = useCallback(async () => {
    try {
      setEx(await api.execucao(id))
      setErro('')
    } catch (e) {
      setErro(e instanceof Error ? e.message : 'Erro ao carregar.')
    }
  }, [id])

  useEffect(() => {
    let vivo = true
    api.execucao(id).then((e) => { if (vivo) setEx(e) })
      .catch((e) => { if (vivo) setErro(e instanceof Error ? e.message : 'Erro ao carregar.') })
    return () => { vivo = false }
  }, [id])

  const ativa = ex ? ATIVAS.includes(ex.status) : false
  useEffect(() => {
    if (!ativa) return
    const fonte = new EventSource(`${BASE}/stream`, { withCredentials: true })
    fonte.addEventListener('execucao', (ev) => {
      const dado = JSON.parse((ev as MessageEvent).data) as { execucao: ExecucaoDetalhe | null }
      if (dado.execucao?.id === id) setEx((atual) => ({ ...dado.execucao!, avisos: atual?.avisos ?? [] }))
      else recarregar()  // terminou ou outra execução ficou ativa
    })
    const seguranca = setInterval(recarregar, 20000)
    return () => { fonte.close(); clearInterval(seguranca) }
  }, [ativa, id, recarregar])

  return { ex, setEx, erro, recarregar }
}
