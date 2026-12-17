import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { SessaoCtx } from '../contexto'
import type { Caso } from '../tipos'
import CartaoConfirmacao from './CartaoConfirmacao'

const caso: Caso = {
  id: 7, execucao_id: 1, original: '126-10001', linha_planilha: null, ihq_criada: '726-4001',
  anticorpos: ['P63', 'CK7'], topografia: 'Pele', topografias_encontradas: ['Pele'],
  patologista_supervisor: '[PATOLOGISTA]', status: 'aguardando_confirmacao', etapa_atual: 5, aguardando_etapa: 6,
  tentativas: 0, erro_tipo: null, erro_msg: null, atualizado_em: '2026-12-17T12:00:00Z',
}
const etapas = ['Validar', 'Ler', 'Criar', 'Imuno', 'Preencher', 'Lâminas', 'Salvar a Técnica', 'Micro', 'Conferir']
  .map((nome, indice) => ({ nome, indice, tela: 'Técnica', grava: [2, 3, 6, 7].includes(indice) }))

it('libera a gravação da etapa que está aguardando', async () => {
  const f = vi.spyOn(globalThis, 'fetch').mockImplementation(async () =>
    new Response(JSON.stringify({ ...caso, eventos: [] }), { status: 200 }))
  const aoResponder = vi.fn()
  render(
    <MemoryRouter>
      <SessaoCtx.Provider value={{ usuario: { id: 1, nome: 'joao', papel: 'admin', ativo: true }, etapas, saude: null }}>
        <CartaoConfirmacao caso={caso} aoResponder={aoResponder} />
      </SessaoCtx.Provider>
    </MemoryRouter>)
  expect(screen.getByText(/P63, CK7/)).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Liberar gravação' }))
  await vi.waitFor(() => expect(aoResponder).toHaveBeenCalled())
  const post = f.mock.calls.find(([u]) => String(u).endsWith('/casos/7/confirmar'))!
  expect(JSON.parse(String(post[1]!.body))).toEqual({ etapa: 6, aprovar: true })
})
