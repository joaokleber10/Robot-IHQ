import { dataHora, normalizarNumero, progresso } from './formato'

describe('normalizarNumero', () => {
  it('aceita 4 a 6 dígitos e espaços', () => {
    expect(normalizarNumero(' 126 - 17853 ')).toBe('126-17853')
    expect(normalizarNumero('126-10001')).toBe('126-10001')
  })
  it('recusa formatos errados', () => {
    expect(normalizarNumero('126-33')).toBeNull()
    expect(normalizarNumero('12-3385')).toBeNull()
    expect(normalizarNumero('126-1234567')).toBeNull()
  })
})

describe('progresso', () => {
  it('conta etapas concluídas', () => {
    expect(progresso({ etapa_atual: -1, status: 'na_fila' }, 9)).toBe(0)
    expect(progresso({ etapa_atual: 2, status: 'executando' }, 9)).toBe(33)
    expect(progresso({ etapa_atual: 0, status: 'ja_existente' }, 9)).toBe(100)
  })
})

describe('dataHora', () => {
  it('mostra no fuso de Patos', () => {
    expect(dataHora('2026-12-17T13:05:00Z')).toBe('17/12, 10:05')
    expect(dataHora(null)).toBe('—')
  })
})
