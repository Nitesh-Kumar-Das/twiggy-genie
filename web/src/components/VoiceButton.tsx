import { useRef, useState } from 'react'
import { LANG } from '../speech'

type Heard = { results: ArrayLike<ArrayLike<{ transcript: string }>> }

type Recognition = {
  lang: string
  interimResults: boolean
  onresult: ((event: Heard) => void) | null
  onerror: ((event: { error: string }) => void) | null
  onend: (() => void) | null
  start: () => void
  stop: () => void
}

type Speech = { SpeechRecognition?: new () => Recognition; webkitSpeechRecognition?: new () => Recognition }

const Recognizer = (window as Speech).SpeechRecognition ?? (window as Speech).webkitSpeechRecognition
const QUIET_ERRORS = ['no-speech', 'aborted']

export default function VoiceButton({
  disabled,
  onHeard,
  onError,
}: {
  disabled: boolean
  onHeard: (text: string) => void
  onError: (error: string) => void
}) {
  const [listening, setListening] = useState(false)
  const current = useRef<Recognition | null>(null)
  if (!Recognizer) return null

  function toggle() {
    if (listening) {
      current.current?.stop()
      return
    }
    const recognition = new Recognizer!()
    recognition.lang = LANG
    recognition.interimResults = false
    recognition.onresult = (event) => {
      const text = event.results[0][0].transcript.trim()
      if (text) onHeard(text)
    }
    recognition.onerror = (event) => {
      if (!QUIET_ERRORS.includes(event.error)) onError(event.error)
    }
    recognition.onend = () => setListening(false)
    current.current = recognition
    setListening(true)
    recognition.start()
  }

  return (
    <button type="button" className="quiet" disabled={disabled} aria-pressed={listening} onClick={toggle}>
      {listening ? 'Listening… tap to stop' : 'Speak'}
    </button>
  )
}
