import type {
  Caso, CasoDetalhe, Config, Etapa, Execucao, ExecucaoDetalhe, Saude, StatusExecucao, Usuario,
} from './tipos'

// Mesmo endereço do painel (nginx faz o proxy). Em outro host, defina VITE_API_URL e o CORS do backend.
export const BASE = `${import.meta.env.VITE_API_URL ?? ''}/api/v1`

export class ErroApi extends Error {
  constructor(public status: number, mensagem: string) { super(mensagem) }
}

async function req<T>(caminho: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {}
  if (init.body && !(init.body instanceof FormData)) headers['Content-Type'] = 'application/json'
  const r = await fetch(BASE + caminho, { credentials: 'include', ...init, headers })
  if (r.status === 204) return undefined as T
  const corpo = await r.json().catch(() => null)
  if (!r.ok) {
    const det = corpo?.detail
    const msg = typeof det === 'string' ? det
      : Array.isArray(det) ? det.map((d: { msg: string }) => d.msg.replace(/^Value error, /, '')).join(' ')
        : `Erro ${r.status}`
    throw new ErroApi(r.status, msg)
  }
  return corpo as T
}

const json = (corpo: unknown, method = 'POST'): RequestInit => ({ method, body: JSON.stringify(corpo) })

export const api = {
  login: (usuario: string, senha: string) => req<Usuario>('/auth/login', json({ usuario, senha })),
  logout: () => req<void>('/auth/logout', { method: 'POST' }),
  eu: () => req<Usuario>('/auth/eu'),
  saude: () => req<Saude>('/health'),
  desligar: () => req<{ desligando: boolean }>('/sistema/desligar', { method: 'POST' }),
  etapas: () => req<Etapa[]>('/etapas'),

  enviarLista: (arquivo: File) => {
    const fd = new FormData()
    fd.append('arquivo', arquivo)
    return req<ExecucaoDetalhe>('/listas', { method: 'POST', body: fd })
  },
  avulsa: (original: string) => req<ExecucaoDetalhe>('/execucoes/avulsa', json({ original })),
  adicionarCaso: (id: number, original: string) => req<ExecucaoDetalhe>(`/execucoes/${id}/casos`, json({ original })),
  removerCaso: (id: number, casoId: number) => req<ExecucaoDetalhe>(`/execucoes/${id}/casos/${casoId}`, { method: 'DELETE' }),
  iniciar: (id: number) => req<Execucao>(`/execucoes/${id}/iniciar`, { method: 'POST' }),
  acao: (id: number, acao: 'pausar' | 'retomar' | 'cancelar' | 'reprocessar-erros') =>
    req<Execucao>(`/execucoes/${id}/${acao}`, { method: 'POST' }),
  execucao: (id: number) => req<ExecucaoDetalhe>(`/execucoes/${id}`),
  ativa: () => req<ExecucaoDetalhe | null>('/execucoes/ativa'),
  historico: (f: { status?: StatusExecucao | ''; desde?: string; ate?: string; caso?: string }) => {
    const q = new URLSearchParams(Object.entries(f).filter(([, v]) => v) as [string, string][])
    return req<Execucao[]>(`/execucoes?${q}`)
  },
  relatorioUrl: (id: number) => `${BASE}/execucoes/${id}/relatorio.csv`,

  caso: (id: number) => req<CasoDetalhe>(`/casos/${id}`),
  confirmar: (id: number, etapa: number, aprovar: boolean) => req<CasoDetalhe>(`/casos/${id}/confirmar`, json({ etapa, aprovar })),
  topografia: (id: number, topografia: string) => req<CasoDetalhe>(`/casos/${id}/topografia`, json({ topografia })),
  capturaUrl: (eventoId: number) => `${BASE}/eventos/${eventoId}/captura`,

  config: () => req<Config>('/config'),
  salvarConfig: (c: Config) => req<Config>('/config', json(c, 'PUT')),
  usuarios: () => req<Usuario[]>('/usuarios'),
  criarUsuario: (nome: string, senha: string, papel: string) => req<Usuario>('/usuarios', json({ nome, senha, papel })),
}

export type { Caso }

export function mensagemErro(e: unknown): string {
  return e instanceof ErroApi ? e.message : 'Não foi possível falar com o servidor.'
}
