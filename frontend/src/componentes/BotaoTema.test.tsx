import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, expect, test } from 'vitest'
import BotaoTema from './BotaoTema'

beforeEach(() => {
  localStorage.clear()
  document.documentElement.dataset.tema = 'claro'
})

test('troca o tema e guarda a escolha', () => {
  render(<BotaoTema />)
  fireEvent.click(screen.getByRole('button', { name: 'Escuro' }))
  expect(document.documentElement.dataset.tema).toBe('escuro')
  expect(localStorage.getItem('tema')).toBe('escuro')
  expect(screen.getByRole('button', { name: 'Escuro' })).toHaveAttribute('aria-pressed', 'true')
  fireEvent.click(screen.getByRole('button', { name: 'Claro' }))
  expect(document.documentElement.dataset.tema).toBe('claro')
})
