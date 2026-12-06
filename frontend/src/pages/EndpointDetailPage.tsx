import { FormEvent, useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { api, type DebugResult, type Endpoint, type Environment } from '../api.ts'

export function EndpointDetailPage() {
  const { projectId, endpointId } = useParams()
  const [endpoint, setEndpoint] = useState<Endpoint | null>(null)
  const [environments, setEnvironments] = useState<Environment[]>([])
  const [environmentId, setEnvironmentId] = useState('')
  const [bodyText, setBodyText] = useState('')
  const [result, setResult] = useState<DebugResult | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api<Endpoint>(`/projects/${projectId}/endpoints/${endpointId}`)
      .then(setEndpoint)
      .catch((caught: unknown) => setError(caught instanceof Error ? caught.message : '加载失败'))
    api<Environment[]>(`/projects/${projectId}/environments`)
      .then((rows) => {
        setEnvironments(rows)
        const selected = rows.find((item) => item.is_default) ?? rows[0]
        if (selected) {
          setEnvironmentId(String(selected.id))
        }
      })
      .catch((caught: unknown) => setError(caught instanceof Error ? caught.message : '加载失败'))
  }, [projectId, endpointId])

  async function onDebug(event: FormEvent) {
    event.preventDefault()
    setError('')
    let body: unknown = null
    if (bodyText.trim()) {
      try {
        body = JSON.parse(bodyText)
      } catch {
        setError('请求体不是 JSON')
        return
      }
    }
    try {
      setResult(
        await api<DebugResult>(`/projects/${projectId}/endpoints/${endpointId}/debug`, {
          method: 'POST',
          body: JSON.stringify({ environment_id: Number(environmentId), body }),
        }),
      )
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : '调试失败')
    }
  }

  async function toggle() {
    if (!endpoint) {
      return
    }
    const updated = await api<Endpoint>(`/projects/${projectId}/endpoints/${endpointId}`, {
      method: 'PATCH',
      body: JSON.stringify({ enabled: !endpoint.enabled }),
    })
    setEndpoint(updated)
  }

  return (
    <section>
      <h1>
        {endpoint?.method} {endpoint?.path}
      </h1>
      <p>{endpoint?.name}</p>
      <p>{endpoint?.description}</p>
      <button className="quiet" onClick={toggle}>
        {endpoint?.enabled ? '停用接口' : '启用接口'}
      </button>
      <h2>参数</h2>
      <ul>
        {endpoint?.parameters.map((parameter) => (
          <li key={parameter.id}>
            {parameter.location} · {parameter.name} · {parameter.schema_type || '未标注类型'}
            {parameter.required ? ' · 必填' : ''}
          </li>
        ))}
      </ul>
      <h2>响应</h2>
      <ul>
        {endpoint?.responses.map((response) => (
          <li key={response.status}>
            {response.status} {response.description} {response.type}
          </li>
        ))}
      </ul>
      <h2>调试</h2>
      <form className="grid" onSubmit={onDebug}>
        <label>
          环境
          <select value={environmentId} onChange={(event) => setEnvironmentId(event.target.value)}>
            {environments.map((environment) => (
              <option key={environment.id} value={environment.id}>
                {environment.name} · {environment.base_url}
              </option>
            ))}
          </select>
        </label>
        <label>
          JSON 请求体
          <textarea value={bodyText} onChange={(event) => setBodyText(event.target.value)} rows={5} />
        </label>
        <button type="submit">发送请求</button>
      </form>
      {error ? <p className="error">{error}</p> : null}
      {result ? (
        <pre>
          {result.status_code ?? '无状态码'} · {result.elapsed_ms} ms{'\n'}
          {result.url}
          {'\n'}
          {result.error || result.body}
        </pre>
      ) : null}
    </section>
  )
}
