export type ToolResult = { ok: boolean; summary: string; latency_ms: number }

type Props = { name: string; args: unknown; result?: ToolResult }

export default function TraceCard({ name, args, result }: Props) {
  const state = result ? (result.ok ? 'ok' : 'failed') : 'running'
  return (
    <details className={`trace trace-${state}`}>
      <summary>
        <span className="trace-name">{name}</span>
        <span className="trace-state">
          {result ? `${result.ok ? 'done' : 'failed'} in ${result.latency_ms} ms` : 'running…'}
        </span>
      </summary>
      <pre className="trace-body">{JSON.stringify(args, null, 2)}</pre>
      {result && <p className="trace-result">{result.summary}</p>}
    </details>
  )
}
