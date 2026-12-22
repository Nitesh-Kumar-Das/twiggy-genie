export type Diet = 'veg' | 'jain' | 'eggetarian' | 'nonveg'

export const DIETS: Diet[] = ['veg', 'jain', 'eggetarian', 'nonveg']
export const DIET_LABELS: Record<Diet, string> = {
  veg: 'Vegetarian',
  jain: 'Jain',
  eggetarian: 'Eggetarian',
  nonveg: 'Non-vegetarian',
}
export const ALLERGENS = ['dairy', 'gluten', 'soy', 'peanut', 'tree_nut', 'egg', 'shellfish']
export const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Pune', 'Chennai']
export const STATUS_LABELS: Record<string, string> = {
  PLACED: 'Placed',
  ACCEPTED: 'Accepted',
  PREPARING: 'Preparing',
  OUT_FOR_DELIVERY: 'On the way',
  DELIVERED: 'Delivered',
  CANCELLED: 'Cancelled',
}

export type ProfileFields = {
  name: string
  city: string
  address_text: string
  diet: Diet
  allergens: string[]
  default_budget: number
}

export type Profile = ProfileFields & { email: string }

export type AuthOut = { token: string; user: Profile }

export type CartLine = {
  dish_id: string
  name: string
  quantity: number
  unit_price: number
  line_total: number
}

export type Cart = {
  restaurant_name: string | null
  lines: CartLine[]
  total: number
  eta_minutes: number | null
  over_budget: boolean
  warnings: string[]
}

export type Preview = {
  confirmation_id: string
  expires_at: string
  restaurant_name: string
  lines: CartLine[]
  total: number
  eta_minutes: number
  delivery_address: { text: string }
  over_budget: boolean
  requires_amount_ack: boolean
  warnings: string[]
}

export type OrderView = {
  order_id: string
  status: string
  timeline: { status: string; at: string }[]
  eta_minutes: number
  minutes_remaining: number
  restaurant_name: string
  total: number
}

export type ChatMessage = { role: 'user' | 'assistant'; content: string }

export type UsualOrder = { restaurant_name: string; dish_name: string }

type ErrorBody = {
  error?: { message?: string; hint?: string }
  detail?: string | { loc: (string | number)[]; msg: string }[]
}

export class ApiError extends Error {
  status: number

  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

const TOKEN_KEY = 'twiggy_token'
export const CONVERSATION_KEY = 'twiggy_conversation'

export const getToken = () => localStorage.getItem(TOKEN_KEY)

export function setToken(token: string | null) {
  if (token) localStorage.setItem(TOKEN_KEY, token)
  else localStorage.removeItem(TOKEN_KEY)
}

export const rupees = (amount: number) => `₹${amount.toLocaleString('en-IN')}`

function messageOf(body: ErrorBody | null, status: number): string {
  if (body?.error?.message) return [body.error.message, body.error.hint].filter(Boolean).join(' ')
  if (typeof body?.detail === 'string') return body.detail
  if (Array.isArray(body?.detail)) {
    return body.detail.map((d) => `${d.loc.at(-1)}: ${d.msg}`).join('; ')
  }
  return `The server answered ${status}. Try again.`
}

export async function send(
  path: string,
  method = 'GET',
  body?: unknown,
  signal?: AbortSignal,
): Promise<Response> {
  const token = getToken()
  const headers: Record<string, string> = {}
  if (token) headers.Authorization = `Bearer ${token}`
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  const res = await fetch(path, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
    signal,
  })
  if (res.ok) return res
  if (res.status === 401 && token) {
    setToken(null)
    window.location.reload()
  }
  const parsed = (await res.json().catch(() => null)) as ErrorBody | null
  throw new ApiError(messageOf(parsed, res.status), res.status)
}

export async function api<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const res = await send(path, method, body)
  return (res.status === 204 ? undefined : await res.json()) as T
}
