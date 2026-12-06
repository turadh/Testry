import { FormEvent, useEffect, useState } from 'react'
import { api, type Project, type Spec } from '../api.ts'

export function ImportPage() {
  const [projects, setProjects] = useState<Project[]>([])
  const [projectId, setProjectId] = useState('')
  const [url, setUrl] = useState('http://127.0.0.1:8000/openapi.json')
  const [specs, setSpecs] = useState<Spec[]>([])
  const [message, setMessage] = useState('')

  useEffect(() => {
    api<Project[]>('/projects')
      .then((rows) => {
        setProjects(rows)
        if (rows[0]) {
          setProjectId(String(rows[0].id))
        }
      })
      .catch((caught: unknown) => setMessage(caught instanceof Error ? caught.message : '加载失败'))
  }, [])

  useEffect(() => {
    if (!projectId) {
      return
    }
    api<Spec[]>(`/projects/${projectId}/specs`)
      .then(setSpecs)
      .catch((caught: unknown) => setMessage(caught instanceof Error ? caught.message : '加载失败'))
  }, [projectId])

  async function onUrl(event: FormEvent) {
    event.preventDefault()
    setMessage('')
    try {
      const spec = await api<Spec>(`/projects/${projectId}/specs/url`, {
        method: 'POST',
        body: JSON.stringify({ url, name: 'OpenAPI' }),
      })
      setMessage(`已导入 ${spec.endpoint_count} 个接口`)
      setSpecs(await api<Spec[]>(`/projects/${projectId}/specs`))
    } catch (caught) {
      setMessage(caught instanceof Error ? caught.message : '导入失败')
    }
  }

  async function onFile(event: FormEvent) {
    event.preventDefault()
    const input = event.currentTarget.querySelector('input[type="file"]') as HTMLInputElement
    const file = input.files?.[0]
    if (!file) {
      setMessage('请选择 JSON 文件')
      return
    }
    setMessage('')
    try {
      const body = new FormData()
      body.set('file', file)
      const spec = await api<Spec>(`/projects/${projectId}/specs/upload`, { method: 'POST', body })
      setMessage(`已导入 ${spec.endpoint_count} 个接口`)
      setSpecs(await api<Spec[]>(`/projects/${projectId}/specs`))
    } catch (caught) {
      setMessage(caught instanceof Error ? caught.message : '导入失败')
    }
  }

  return (
    <section>
      <h1>API 文档导入</h1>
      <p>可以从地址导入，也可以上传 OpenAPI 或 Swagger 的 JSON。地址必须和项目里配置的 Base URL 是同一台机器、同一个端口。</p>
      <label>
        项目
        <select value={projectId} onChange={(event) => setProjectId(event.target.value)}>
          {projects.map((project) => (
            <option key={project.id} value={project.id}>
              {project.name}
            </option>
          ))}
        </select>
      </label>
      <form className="grid" onSubmit={onUrl}>
        <label>
          文档地址
          <input value={url} onChange={(event) => setUrl(event.target.value)} />
        </label>
        <button type="submit">从地址导入</button>
      </form>
      <form className="grid" onSubmit={onFile}>
        <label>
          JSON 文件
          <input type="file" accept="application/json,.json" />
        </label>
        <button type="submit">上传文件</button>
      </form>
      {message ? <p>{message}</p> : null}
      <ul>
        {specs.map((spec) => (
          <li key={spec.id}>
            {spec.name} · {spec.endpoint_count} 个接口
            {spec.error_message ? ` · ${spec.error_message}` : ''}
          </li>
        ))}
      </ul>
    </section>
  )
}
