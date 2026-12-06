import { FormEvent, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, type Project } from '../api.ts'

const empty = {
  name: '',
  slug: '',
  description: '',
  base_url: 'http://127.0.0.1:8000',
}

export function ProjectsPage() {
  const [projects, setProjects] = useState<Project[]>([])
  const [form, setForm] = useState(empty)
  const [error, setError] = useState('')

  async function reload() {
    setProjects(await api<Project[]>('/projects'))
  }

  useEffect(() => {
    reload().catch((caught: unknown) =>
      setError(caught instanceof Error ? caught.message : '加载失败'),
    )
  }, [])

  async function onCreate(event: FormEvent) {
    event.preventDefault()
    setError('')
    try {
      await api('/projects', {
        method: 'POST',
        body: JSON.stringify({
          ...form,
          system_type: 'web_api',
          status: 'active',
        }),
      })
      setForm(empty)
      await reload()
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : '创建失败')
    }
  }

  return (
    <section>
      <h1>测试项目</h1>
      <form className="grid" onSubmit={onCreate}>
        <label>
          名称
          <input
            value={form.name}
            onChange={(event) => setForm({ ...form, name: event.target.value })}
          />
        </label>
        <label>
          标识
          <input
            value={form.slug}
            onChange={(event) => setForm({ ...form, slug: event.target.value })}
          />
        </label>
        <label>
          Base URL
          <input
            value={form.base_url}
            onChange={(event) => setForm({ ...form, base_url: event.target.value })}
          />
        </label>
        <label>
          描述
          <input
            value={form.description}
            onChange={(event) => setForm({ ...form, description: event.target.value })}
          />
        </label>
        <button type="submit">创建项目</button>
      </form>
      {error ? <p className="error">{error}</p> : null}
      <table>
        <thead>
          <tr>
            <th>名称</th>
            <th>标识</th>
            <th>地址</th>
            <th>状态</th>
          </tr>
        </thead>
        <tbody>
          {projects.map((project) => (
            <tr key={project.id}>
              <td>
                <Link to={`/projects/${project.id}`}>{project.name}</Link>
              </td>
              <td>{project.slug}</td>
              <td>{project.base_url}</td>
              <td>{project.status === 'active' ? '进行中' : '已归档'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  )
}
