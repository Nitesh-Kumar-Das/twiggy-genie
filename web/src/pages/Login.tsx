import { type FormEvent, useState } from 'react'
import { type AuthOut, api } from '../api'

type Props = { onSignedIn: (auth: AuthOut) => void; onSignup: () => void }

export default function Login({ onSignedIn, onSignup }: Props) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      onSignedIn(await api<AuthOut>('/api/auth/login', 'POST', { email, password }))
    } catch (err) {
      setError((err as Error).message)
      setBusy(false)
    }
  }

  return (
    <div className="view">
      <form className="form auth" onSubmit={submit}>
        <h1 className="wordmark">Twiggy Genie</h1>
        <p className="lede">Order food by chatting. You see the bill before anything is ordered.</p>
        <label>
          Email
          <input type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
        </label>
        <label>
          Password
          <input
            type="password"
            required
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </label>
        {error && <p className="warn" role="alert">{error}</p>}
        <button disabled={busy}>{busy ? 'Logging in…' : 'Log in'}</button>
        <p>
          New here?{' '}
          <button type="button" className="link" onClick={onSignup}>
            Create an account
          </button>
        </p>
      </form>
    </div>
  )
}
