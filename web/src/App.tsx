import { useEffect, useState } from 'react'
import { type AuthOut, CONVERSATION_KEY, type Profile, api, getToken, setToken } from './api'
import Chat from './pages/Chat'
import Login from './pages/Login'
import ProfilePage from './pages/Profile'
import Signup from './pages/Signup'

type Page = 'login' | 'signup' | 'chat' | 'profile'

export default function App() {
  const [page, setPage] = useState<Page>(getToken() ? 'chat' : 'login')
  const [me, setMe] = useState<Profile | null>(null)
  const [problem, setProblem] = useState('')

  useEffect(() => {
    if (!getToken()) return
    api<Profile>('/api/me')
      .then(setMe)
      .catch((err: Error) => setProblem(`Twiggy could not be reached: ${err.message} Reload to try again.`))
  }, [])

  function signedIn(auth: AuthOut) {
    setToken(auth.token)
    localStorage.removeItem(CONVERSATION_KEY)
    setMe(auth.user)
    setPage('chat')
  }

  function logOut() {
    api('/api/auth/logout', 'POST')
      .catch(() => undefined)
      .finally(() => {
        setToken(null)
        localStorage.removeItem(CONVERSATION_KEY)
        setMe(null)
        setPage('login')
      })
  }

  if (page === 'login') return <Login onSignedIn={signedIn} onSignup={() => setPage('signup')} />
  if (page === 'signup') return <Signup onSignedIn={signedIn} onLogin={() => setPage('login')} />

  return (
    <div className="app">
      <header className="top">
        <h1 className="brand">Twiggy Genie</h1>
        <nav aria-label="Main">
          <button aria-current={page === 'chat' ? 'page' : undefined} onClick={() => setPage('chat')}>
            Chat
          </button>
          <button aria-current={page === 'profile' ? 'page' : undefined} onClick={() => setPage('profile')}>
            Profile
          </button>
          <button onClick={logOut}>Log out</button>
        </nav>
      </header>
      {!me ? (
        <p className="view" role={problem ? 'alert' : 'status'}>
          {problem || 'Loading your profile…'}
        </p>
      ) : page === 'profile' ? (
        <ProfilePage me={me} onSaved={setMe} />
      ) : (
        <Chat me={me} onProfile={() => setPage('profile')} />
      )}
    </div>
  )
}
