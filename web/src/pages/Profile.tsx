import { type FormEvent, useState } from 'react'
import { ALLERGENS, CITIES, DIET_LABELS, DIETS, type Profile, type ProfileFields, api } from '../api'
import RecentOrders from '../components/RecentOrders'

type FormProps = { value: ProfileFields; onChange: (value: ProfileFields) => void }

export function ProfileForm({ value, onChange }: FormProps) {
  const set = <K extends keyof ProfileFields>(key: K, field: ProfileFields[K]) =>
    onChange({ ...value, [key]: field })
  const toggle = (allergen: string) =>
    set(
      'allergens',
      value.allergens.includes(allergen)
        ? value.allergens.filter((a) => a !== allergen)
        : [...value.allergens, allergen],
    )
  return (
    <>
      <label>
        Name
        <input required maxLength={100} value={value.name} onChange={(e) => set('name', e.target.value)} />
      </label>
      <label>
        City
        <select value={value.city} onChange={(e) => set('city', e.target.value)}>
          {CITIES.map((city) => (
            <option key={city}>{city}</option>
          ))}
        </select>
      </label>
      <label>
        Delivery address
        <textarea
          required
          rows={2}
          maxLength={300}
          value={value.address_text}
          onChange={(e) => set('address_text', e.target.value)}
        />
      </label>
      <fieldset>
        <legend>Diet</legend>
        <div className="choices">
          {DIETS.map((diet) => (
            <label key={diet}>
              <input type="radio" name="diet" checked={value.diet === diet} onChange={() => set('diet', diet)} />
              {DIET_LABELS[diet]}
            </label>
          ))}
        </div>
      </fieldset>
      <fieldset>
        <legend>Allergies</legend>
        <p className="hint">Genie never adds a dish that contains one of these.</p>
        <div className="choices">
          {ALLERGENS.map((allergen) => (
            <label key={allergen}>
              <input
                type="checkbox"
                checked={value.allergens.includes(allergen)}
                onChange={() => toggle(allergen)}
              />
              {allergen.replace('_', ' ')}
            </label>
          ))}
        </div>
      </fieldset>
      <label>
        Usual budget per order, in rupees
        <input
          type="number"
          required
          min={1}
          max={100000}
          value={value.default_budget}
          onChange={(e) => set('default_budget', Number(e.target.value))}
        />
      </label>
    </>
  )
}

const fieldsOf = (p: Profile): ProfileFields => ({
  name: p.name,
  city: p.city,
  address_text: p.address_text,
  diet: p.diet,
  allergens: p.allergens,
  default_budget: p.default_budget,
})

type Props = { me: Profile; onSaved: (profile: Profile) => void }

export default function ProfilePage({ me, onSaved }: Props) {
  const [form, setForm] = useState(fieldsOf(me))
  const [status, setStatus] = useState('')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  async function save(event: FormEvent) {
    event.preventDefault()
    setSaving(true)
    setStatus('')
    setError('')
    try {
      onSaved(await api<Profile>('/api/me', 'PUT', form))
      setStatus('Saved. Genie uses these from your next message.')
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="view">
      <form className="form" onSubmit={save}>
        <h2>Your profile</h2>
        <p className="muted">Signed in as {me.email}</p>
        <ProfileForm value={form} onChange={setForm} />
        {error && <p className="warn" role="alert">{error}</p>}
        {status && <p role="status">{status}</p>}
        <button disabled={saving}>{saving ? 'Saving…' : 'Save changes'}</button>
      </form>
      <RecentOrders />
    </div>
  )
}
