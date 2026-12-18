import { useState, type FormEvent } from 'react'
import { api, mensagemErro } from '../api'
import BotaoTema from '../componentes/BotaoTema'
import type { Usuario } from '../tipos'

export default function Login({ aoEntrar }: { aoEntrar: (u: Usuario) => void }) {
  const [usuario, setUsuario] = useState('')
  const [senha, setSenha] = useState('')
  const [erro, setErro] = useState('')
  const [enviando, setEnviando] = useState(false)

  async function entrar(e: FormEvent) {
    e.preventDefault()
    setErro('')
    setEnviando(true)
    try {
      aoEntrar(await api.login(usuario.trim(), senha))
    } catch (err) {
      setErro(mensagemErro(err))
    } finally {
      setEnviando(false)
    }
  }

  return (
    <div className="tela-login">
      <div className="tema-login"><BotaoTema /></div>
      <form className="cartao" onSubmit={entrar}>
        <img src="/lapp-logo.png" alt="Lapp" />
        <div className="login-titulo"><h1>Robô IHQ</h1><p className="pequeno">Use o mesmo usuário e senha do apLIS.</p></div>
        <label className="campo">Usuário
          <input autoComplete="username" value={usuario} onChange={(e) => setUsuario(e.target.value)} required autoFocus />
        </label>
        <label className="campo">Senha
          <input type="password" autoComplete="current-password" value={senha} onChange={(e) => setSenha(e.target.value)} required />
        </label>
        {erro && <div className="aviso erro" role="alert">{erro}</div>}
        <p className="pequeno nota-login">A senha é conferida no apLIS e usada pelo robô só nas listas que você iniciar.
          Ela não fica salva no painel.</p>
        <button className="botao primario" disabled={enviando}>{enviando ? 'Entrando…' : 'Entrar'}</button>
      </form>
    </div>
  )
}
