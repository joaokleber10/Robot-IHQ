import { ROTULO_CASO, ROTULO_EXECUCAO, TOM_CASO } from '../formato'
import type { StatusCaso, StatusExecucao } from '../tipos'

export function SeloCaso({ status }: { status: StatusCaso }) {
  return <span className={`selo ${TOM_CASO[status]}`}>{ROTULO_CASO[status]}</span>
}

const TOM_EXEC: Record<StatusExecucao, string> = {
  conferencia: 'atencao', na_fila: 'neutro', executando: 'ativo', pausada: 'atencao', cancelada: 'neutro', concluida: 'ok',
}

export function SeloExecucao({ status }: { status: StatusExecucao }) {
  return <span className={`selo ${TOM_EXEC[status]}`}>{ROTULO_EXECUCAO[status]}</span>
}
