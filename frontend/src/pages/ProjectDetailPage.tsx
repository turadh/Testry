import { FormEvent, useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { api, type Environment, type Project, type Variable } from '../api.ts'

export function ProjectDetailPage() {
  const { projectId } = useParams()
  const [project, setProject] = useState<Project | null>(null)
  const [environments, setEnvironments] = useState<Environment[]>([])
  const [variables, setVariables] = useState<Variable[]>([])
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const [error, setError] = useState('')
  const [environmentForm, setEnvironmentForm] = useState({
    name: '本地环境',
    base_url: 'http://127.0.0.1:8000',
    timeout_seconds: 10,
    is_default: true,
  })
  const [variableForm, setVariableForm] = useState({
    key: '',
    value: '',
    is_secret: true,
  })

  async function reload() {
    const current = await api<Project>(`/projects/${projectId}`)
    const rows = await api<Environment[]>(`/projects/${projectId}/environments`)
    setProject(current)
    setEnvironments(rows)
    const nextId = rows.some((row) => row.id === selectedId) ? selectedId : (rows[0]?.id ?? null)
    setSelectedId(nextId)
    if (nextId) {
      setVariables(
        await api<Variable[]>(`/projects/${projectId}/environments/${nextId}/variables`),
      )
    } else {
      setVariables([])
    }
  }

  useEffect(() => {
    reload().catch((caught: unknown) =>
      setError(caught instanceof Error ? caught.message : '加载失败'),
    )
    // Reload when the project route changes. Environment clicks load variables below.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId])

  useEffect(() => {
    if (!projectId || !selectedId) {
      return
    }
    api<Variable[]>(`/projects/${projectId}/environments/${selectedId}/variables`)
      .then(setVariables)
      .catch((caught: unknown) => setError(caught instanceof Error ? caught.message : '加载失败'))
  }, [projectId, selectedId])

  async function onEnvironment(event: FormEvent) {
    event.preventDefault()
    setError('')
    try {
      await api(`/projects/${projectId}/environments`, {
        method: 'POST',
        body: JSON.stringify({
          ...environmentForm,
          default_headers: {},
        }),
      })
      await reload()
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : '保存失败')
    }
  }

  async function onVariable(event: FormEvent) {
    event.preventDefault()
    if (!selectedId) {
      return
    }
    setError('')
    try {
      await api(`/projects/${projectId}/environments/${selectedId}/variables`, {
        method: 'POST',
        body: JSON.stringify(variableForm),
      })
      setVariableForm({ key: '', value: '', is_secret: true })
      setVariables(
        await api<Variable[]>(`/projects/${projectId}/environments/${selectedId}/variables`),
      )
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : '保存失败')
    }
  }

  async function removeProject() {
    await api(`/projects/${projectId}`, { method: 'DELETE' })
    window.location.assign('/projects')
  }

  return (
    <section>
      <h1>{project?.name ?? '项目'}</h1>
      <p>
        {project?.base_url} · {project?.slug}
      </p>
      <button className="quiet" onClick={removeProject}>
        删除项目
      </button>
      <h2>测试环境</h2>
      <form className="grid" onSubmit={onEnvironment}>
        <label>
          名称
          <input
            value={environmentForm.name}
            onChange={(event) =>
              setEnvironmentForm({ ...environmentForm, name: event.target.value })
            }
          />
        </label>
        <label>
          Base URL
          <input
            value={environmentForm.base_url}
            onChange={(event) =>
              setEnvironmentForm({ ...environmentForm, base_url: event.target.value })
            }
          />
        </label>
        <label>
          超时（秒）
          <input
            type="number"
            value={environmentForm.timeout_seconds}
            onChange={(event) =>
              setEnvironmentForm({
                ...environmentForm,
                timeout_seconds: Number(event.target.value),
              })
            }
          />
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={environmentForm.is_default}
            onChange={(event) =>
              setEnvironmentForm({ ...environmentForm, is_default: event.target.checked })
            }
          />
          默认环境
        </label>
        <button type="submit">添加环境</button>
      </form>
      <ul className="choices">
        {environments.map((environment) => (
          <li key={environment.id}>
            <button type="button" onClick={() => setSelectedId(environment.id)}>
              {environment.name}
              {environment.is_default ? '（默认）' : ''} · {environment.base_url}
            </button>
          </li>
        ))}
      </ul>
      <h2>环境变量</h2>
      <p>敏感变量只保存密文，页面不再显示原值。</p>
      <form className="grid" onSubmit={onVariable}>
        <label>
          变量名
          <input
            value={variableForm.key}
            onChange={(event) => setVariableForm({ ...variableForm, key: event.target.value })}
          />
        </label>
        <label>
          值
          <input
            value={variableForm.value}
            onChange={(event) => setVariableForm({ ...variableForm, value: event.target.value })}
          />
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={variableForm.is_secret}
            onChange={(event) =>
              setVariableForm({ ...variableForm, is_secret: event.target.checked })
            }
          />
          敏感信息
        </label>
        <button type="submit">添加变量</button>
      </form>
      {error ? <p className="error">{error}</p> : null}
      <ul>
        {variables.map((variable) => (
          <li key={variable.id}>
            {variable.key}：{variable.is_secret ? '已加密，不回显' : variable.value}
          </li>
        ))}
      </ul>
    </section>
  )
}
