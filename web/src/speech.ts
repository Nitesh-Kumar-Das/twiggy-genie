export const LANG = 'en-IN'

export function speak(text: string) {
  if (!('speechSynthesis' in window) || !text.trim()) return
  const utterance = new SpeechSynthesisUtterance(text.replace(/[*_#`•]/g, ''))
  utterance.lang = LANG
  window.speechSynthesis.cancel()
  window.speechSynthesis.speak(utterance)
}
