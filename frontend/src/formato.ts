import type { Caso, StatusCaso, StatusExecucao } from './tipos'

const fuso = 'America/Fortaleza'

export function dataHora(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : iso + 'Z')
  return d.toLocaleString('pt-BR', { timeZone: fuso, day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })
}

export const ROTULO_CASO: Record<StatusCaso, string> = {
  na_fila: 'Na fila', executando: 'Executando', aguardando_confirmacao: 'Aguardando você', ok: 'Concluído',
  erro: 'Erro', pendente: 'Pendente', ja_existente: 'Já existente', cancelado: 'Cancelado',
}

export const ROTULO_EXECUCAO: Record<StatusExecucao, string> = {
  conferencia: 'Em conferência', na_fila: 'Na fila', executando: 'Executando', pausada: 'Pausada',
  cancelada: 'Cancelada', concluida: 'Concluída',
}

export const TOM_CASO: Record<StatusCaso, 'neutro' | 'ativo' | 'atencao' | 'ok' | 'erro'> = {
  na_fila: 'neutro', executando: 'ativo', aguardando_confirmacao: 'atencao', ok: 'ok', erro: 'erro',
  pendente: 'atencao', ja_existente: 'neutro', cancelado: 'neutro',
}

/** Percentual de etapas concluídas de um caso (0 a 100). */
export function progresso(caso: Pick<Caso, 'etapa_atual' | 'status'>, totalEtapas: number): number {
  if (caso.status === 'ok' || caso.status === 'ja_existente') return 100
  if (totalEtapas <= 0) return 0
  return Math.round((Math.max(caso.etapa_atual + 1, 0) / totalEtapas) * 100)
}

export const NUMERO_CASO = /^\d{3}-\d{4,6}$/

export function normalizarNumero(texto: string): string | null {
  const m = texto.trim().match(/^(\d{3})\s*-\s*(\d{4,6})$/)
  return m ? `${m[1]}-${m[2]}` : null
}
