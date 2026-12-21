import { useCallback, useEffect, useState } from 'react'
import { NavLink, Route, Routes, useLocation } from 'react-router-dom'
import { api } from './api'
import Ambiente from './componentes/Ambiente'
import BotaoTema from './componentes/BotaoTema'
import Icone, { type NomeIcone } from './componentes/Icone'
import { SessaoCtx } from './contexto'
import CasoPagina from './paginas/Caso'
import Configuracao from './paginas/Configuracao'
import ExecucaoPagina from './paginas/Execucao'
import Historico from './paginas/Historico'
import Inicio from './paginas/Inicio'
import Login from './paginas/Login'
import type { Etapa, Saude, Usuario } from './tipos'

const MENU: [string, string, NomeIcone][] = [
  ['/', 'Processar lista', 'enviar'],
  ['/historico', 'Histórico', 'historico'],
  ['/configuracao', 'Painel e configurações', 'config'],
]

export default function App() {
  const [usuario, setUsuario] = useState<Usuario | null | undefined>(undefined)
  const [etapas, setEtapas] = useState<Etapa[]>([])
  const [saude, setSaude] = useState<Saude | null>(null)
  const [confirmar, setConfirmar] = useState<boolean | null>(null)
  // No celular o menu é uma gaveta: guarda em que página foi aberto, e fecha sozinho ao trocar de página.
  const local = useLocation()
  const [abertoEm, setAbertoEm] = useState<string | null>(null)
  const menuAberto = abertoEm === local.pathname
  const setMenuAberto = (v: boolean) => setAbertoEm(v ? local.pathname : null)

  useEffect(() => {
    api.eu().then(setUsuario).catch(() => setUsuario(null))
  }, [])

  useEffect(() => {
    if (!usuario) return
    api.etapas().then(setEtapas).catch(() => {})
    const ler = () => {
      api.saude().then(setSaude).catch(() => setSaude(null))
      api.config().then((c) => setConfirmar(c.confirmar_gravacoes)).catch(() => {})
    }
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

  const iniciais = usuario.nome.slice(0, 2).toUpperCase()

  return (
    <SessaoCtx.Provider value={{ usuario, etapas, saude }}>
      <div className={`app ${menuAberto ? 'menu-aberto' : ''}`}>
        <aside className="lateral" id="menu-lateral">
          <div className="marca-app">
            <span className="logo"><img src="/lapp-logo.png" alt="Lapp" /></span>
            <div><strong>Robô IHQ</strong><span>Imuno-histoquímica</span></div>
            <button className="botao-icone so-celular" aria-label="Fechar menu" onClick={() => setMenuAberto(false)}>
              <Icone nome="fechar" /></button>
          </div>

          <nav className="menu" aria-label="Menu">
            <span className="menu-titulo">Trabalho</span>
            {MENU.map(([para, nome, icone]) => (
              <NavLink key={para} to={para} end={para === '/'}><Icone nome={icone} />{nome}</NavLink>
            ))}
          </nav>

          <div className="rodape-lateral">
            <div className={`estado-robo ${saude?.worker_online ? 'on' : 'off'}`}>
              <Icone nome="robo" />
              <div>
                <strong>{saude?.worker_online ? 'Robô ligado' : 'Robô sem sinal'}</strong>
                <span>{saude?.modo === 'real' ? 'Gravando no apLIS real' : 'Simulação, sem acessar o apLIS'}</span>
              </div>
            </div>
            <BotaoTema />
            <div className="usuario">
              <span className="avatar" aria-hidden="true">{iniciais}</span>
              <div><strong>{usuario.nome}</strong><span>{usuario.papel === 'admin' ? 'Administrador' : 'Operador'}
                {usuario.aplis_conectado ? ' · apLIS conectado' : ''}</span></div>
              <button className="botao-icone" onClick={sair} aria-label="Sair" title="Sair"><Icone nome="sair" /></button>
            </div>
          </div>
        </aside>
        <div className="veu" onClick={() => setMenuAberto(false)} aria-hidden="true" />

        <div className="conteudo">
          <div className="barra-topo">
            <button className="botao-icone so-celular" aria-label="Abrir menu" aria-controls="menu-lateral"
              aria-expanded={menuAberto} onClick={() => setMenuAberto(true)}><Icone nome="menu" /></button>
            <span className="titulo-celular so-celular">Robô IHQ</span>
            <Ambiente saude={saude} confirmar={confirmar} />
          </div>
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
      </div>
    </SessaoCtx.Provider>
  )
}
