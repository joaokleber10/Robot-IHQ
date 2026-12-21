import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import Login from './Login'

afterEach(() => vi.restoreAllMocks())

it('mostra a mensagem do servidor quando a senha está errada', async () => {
  vi.spyOn(globalThis, 'fetch').mockResolvedValue(
    new Response(JSON.stringify({ detail: 'Usuário ou senha incorretos.' }), { status: 401 }))
  const aoEntrar = vi.fn()
  render(<Login aoEntrar={aoEntrar} />)
  await userEvent.type(screen.getByLabelText('Usuário'), 'joao')
  await userEvent.type(screen.getByLabelText('Senha'), 'errada')
  await userEvent.click(screen.getByRole('button', { name: 'Entrar' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Usuário ou senha incorretos.')
  expect(aoEntrar).not.toHaveBeenCalled()
})

it('entra e envia cookie junto', async () => {
  const f = vi.spyOn(globalThis, 'fetch').mockResolvedValue(
    new Response(JSON.stringify({ id: 1, nome: 'joao', papel: 'admin', ativo: true }), { status: 200 }))
  const aoEntrar = vi.fn()
  render(<Login aoEntrar={aoEntrar} />)
  await userEvent.type(screen.getByLabelText('Usuário'), 'joao')
  await userEvent.type(screen.getByLabelText('Senha'), 'certa-123')
  await userEvent.click(screen.getByRole('button', { name: 'Entrar' }))
  await vi.waitFor(() => expect(aoEntrar).toHaveBeenCalled())
  expect(f.mock.calls[0][1]).toMatchObject({ credentials: 'include', method: 'POST' })
})
