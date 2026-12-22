export type Papel = 'operador' | 'admin'
export type StatusExecucao = 'conferencia' | 'na_fila' | 'executando' | 'pausada' | 'cancelada' | 'concluida'
export type StatusCaso =
  | 'na_fila' | 'executando' | 'aguardando_confirmacao' | 'ok' | 'erro' | 'pendente' | 'ja_existente' | 'cancelado'

export interface Usuario {
  id: number; nome: string; papel: Papel; ativo: boolean; origem?: 'local' | 'aplis'; aplis_conectado?: boolean
}

export interface Evento {
  id: number; etapa: number; nome_etapa: string; inicio: string; fim: string | null
  resultado: 'em_andamento' | 'ok' | 'erro' | 'pendente' | 'aguardando'; mensagem: string | null; tem_captura: boolean
}

export interface Caso {
  id: number; execucao_id: number; original: string; linha_planilha: number | null; ihq_criada: string | null
  anticorpos: string[]; topografia: string | null; topografias_encontradas: string[]
  patologista_supervisor: string | null; status: StatusCaso; etapa_atual: number; aguardando_etapa: number | null
  tentativas: number; erro_tipo: string | null; erro_msg: string | null; atualizado_em: string
}

export interface CasoDetalhe extends Caso { eventos: Evento[] }

export interface Contadores {
  total: number; na_fila: number; executando: number; ok: number; erro: number
  pendente: number; ja_existente: number; cancelado: number
}

export interface Execucao {
  id: number; iniciada_por: string; criada_em: string; inicio: string | null; fim: string | null
  origem_arquivo: string | null; status: StatusExecucao; modo: string; contadores: Contadores
  aplis_usuario?: string | null
}

export interface ExecucaoDetalhe extends Execucao { casos: Caso[]; avisos: string[] }

export interface Etapa { indice: number; nome: string; tela: string; grava: boolean }

export interface Config {
  painel_anticorpos: string[]; modelo_parecer: string; tempo_espera_ms: number; max_tentativas: number
  confirmar_gravacoes: boolean; pausar_apos_erros_seguidos: number; patologista_supervisor: string
}

export interface Saude { ok: boolean; modo: string; worker_online: boolean; worker_ultimo_sinal_s: number | null; confirmacao_forcada?: boolean; pode_desligar?: boolean }
