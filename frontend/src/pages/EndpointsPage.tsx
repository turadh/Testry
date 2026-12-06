import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, type Endpoint, type Project } from '../api.ts'

export function EndpointsPage() {
  const [projects, setProjects] = useState<Project[]>([])
  const [projectId, setProjectId] = useState('')
  const [method, setMethod] = useState('')
  const [q, setQ] = useState('')
  const [rows, setRows] = useState<Endpoint[]>([])
  const [error, setError] = useState('')

  useEffect(() => {
    api<Project[]>('/projects')
      .then((items) => {
        setProjects(items)
        if (items[0]) {
          setProjectId(String(items[0].id))
        }
      })
      .catch((caught: unknown) => setError(caught instanceof Error ? caught.message : '加载失败'))
  }, [])

  useEffect(() => {
    if (!projectId) {
      return
    }
    const params = new URLSearchParams()
    if (method) {
      params.set('method', method)
    }
    if (q) {
      params.set('q', q)
    }
    const query = params.toString()
    api<Endpoint[]>(`/projects/${projectId}/endpoints${query ? `?${query}` : ''}`)
      .then(setRows)
      .catch((caught: unknown) => setError(caught instanceof Error ? caught.message : '加载失败'))
  }, [projectId, method, q])

  return (
    <section>
      <h1>接口列表</h1>
      {error ? <p className="error">{error}</p> : null}
      <div className="grid">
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
        <label>
          方法
          <select value={method} onChange={(event) => setMethod(event.target.value)}>
            <option value="">全部</option>
            {['GET', 'POST', 'PUT', 'PATCH', 'DELETE'].map((item) => (
              <option key={item}>{item}</option>
            ))}
          </select>
        </label>
        <label>
          搜索
          <input value={q} onChange={(event) => setQ(event.target.value)} />
        </label>
      </div>
      <table>
        <thead>
          <tr>
            <th>方法</th>
            <th>路径</th>
            <th>名称</th>
            <th>状态</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((endpoint) => (
            <tr key={endpoint.id}>
              <td>{endpoint.method}</td>
              <td>
                <Link to={`/endpoints/${projectId}/${endpoint.id}`}>{endpoint.path}</Link>
              </td>
              <td>{endpoint.name}</td>
              <td>{endpoint.enabled ? '启用' : '停用'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  )
}
