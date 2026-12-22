import { type FormEvent, useState } from 'react'
import { type AuthOut, type ProfileFields, api } from '../api'
import { ProfileForm } from './Profile'

type Props = { onSignedIn: (auth: AuthOut) => void; onLogin: () => void }

const START: ProfileFields = {
  name: '',
  city: 'Bengaluru',
  address_text: '',
  diet: 'veg',
  allergens: [],
  default_budget: 500,
}

export default function Signup({ onSignedIn, onLogin }: Props) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [profile, setProfile] = useState(START)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      onSignedIn(await api<AuthOut>('/api/auth/signup', 'POST', { email, password, ...profile }))
    } catch (err) {
      setError((err as Error).message)
      setBusy(false)
    }
  }

  return (
    <div className="view">
      <form className="form auth" onSubmit={submit}>
        <h1 className="wordmark">Twiggy Genie</h1>
        <p className="lede">Your diet and allergies are checked on every dish Genie adds.</p>
        <label>
          Email
          <input type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
        </label>
        <label>
          Password, at least 8 characters
          <input
            type="password"
            required
            minLength={8}
            autoComplete="new-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </label>
        <ProfileForm value={profile} onChange={setProfile} />
        {error && <p className="warn" role="alert">{error}</p>}
        <button disabled={busy}>{busy ? 'Creating your account…' : 'Create account'}</button>
        <p>
          Have an account?{' '}
          <button type="button" className="link" onClick={onLogin}>
            Log in
          </button>
        </p>
      </form>
    </div>
  )
}
