import { useCallback, useEffect, useState } from 'react'
import { NavLink, Route, Routes } from 'react-router-dom'
import { api } from './api'
import BotaoTema from './componentes/BotaoTema'
import { SessaoCtx } from './contexto'
import CasoPagina from './paginas/Caso'
import Configuracao from './paginas/Configuracao'
import ExecucaoPagina from './paginas/Execucao'
import Historico from './paginas/Historico'
import Inicio from './paginas/Inicio'
import Login from './paginas/Login'
import type { Etapa, Saude, Usuario } from './tipos'

export default function App() {
  const [usuario, setUsuario] = useState<Usuario | null | undefined>(undefined)
  const [etapas, setEtapas] = useState<Etapa[]>([])
  const [saude, setSaude] = useState<Saude | null>(null)

  useEffect(() => {
    api.eu().then(setUsuario).catch(() => setUsuario(null))
  }, [])

  useEffect(() => {
    if (!usuario) return
    api.etapas().then(setEtapas).catch(() => {})
    const ler = () => api.saude().then(setSaude).catch(() => setSaude(null))
    ler()
    const t = setInterval(ler, 15000)
    return () => clearInterval(t)
  }, [usuario])

  const sair = useCallback(async () => {
    await api.logout().catch(() => {})
    setUsuario(null)
  }, [])

  if (usuario === undefined) return null
  if (!usuario) return <Login aoEntrar={setUsuario} />

  return (
    <SessaoCtx.Provider value={{ usuario, etapas, saude }}>
      <div className="app">
        <aside className="lateral">
          <img src="/lapp-logo.png" alt="Lapp" />
          <nav className="menu" aria-label="Menu">
            <NavLink to="/" end>Processar lista</NavLink>
            <NavLink to="/historico">Histórico</NavLink>
            <NavLink to="/configuracao">Painel e configurações</NavLink>
          </nav>
          <div className="rodape-lateral">
            <div>
              <span className={`luz ${saude?.worker_online ? 'on' : 'off'}`} />
              <strong>Robô {saude?.worker_online ? 'ligado' : 'sem sinal'}</strong>
            </div>
            Modo <strong>{saude?.modo === 'real' ? 'apLIS real' : 'simulação'}</strong>
            <br />
            {usuario.nome} · <button className="botao pequeno" style={{ marginTop: 8 }} onClick={sair}>Sair</button>
            <div style={{ marginTop: 10 }}><BotaoTema /></div>
          </div>
        </aside>
        <main>
          <Routes>
            <Route path="/" element={<Inicio />} />
            <Route path="/execucoes/:id" element={<ExecucaoPagina />} />
            <Route path="/casos/:id" element={<CasoPagina />} />
            <Route path="/historico" element={<Historico />} />
            <Route path="/configuracao" element={<Configuracao />} />
            <Route path="*" element={<p>Página não encontrada.</p>} />
          </Routes>
        </main>
      </div>
    </SessaoCtx.Provider>
  )
}
