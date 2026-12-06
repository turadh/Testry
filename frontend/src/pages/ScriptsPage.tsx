import { FormEvent, useEffect, useState } from 'react'
import { api, type Project, type ScriptItem } from '../api.ts'

const statusText: Record<string, string> = {
  pending_review: '待审核',
  approved: '已通过',
  rejected: '已拒绝',
}

export function ScriptsPage() {
  const [projects, setProjects] = useState<Project[]>([])
  const [projectId, setProjectId] = useState('')
  const [scripts, setScripts] = useState<ScriptItem[]>([])
  const [selected, setSelected] = useState<ScriptItem | null>(null)
  const [source, setSource] = useState('')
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
    api<ScriptItem[]>(`/projects/${projectId}/scripts`)
      .then((rows) => {
        setScripts(rows)
        if (rows[0]) {
          openScript(rows[0].id)
        } else {
          setSelected(null)
          setSource('')
        }
      })
      .catch((caught: unknown) => setMessage(caught instanceof Error ? caught.message : '加载失败'))
  }, [projectId])

  async function openScript(scriptId: number) {
    const detail = await api<ScriptItem>(`/projects/${projectId}/scripts/${scriptId}`)
    setSelected(detail)
    setSource(detail.source || '')
  }

  async function generate() {
    setMessage('')
    try {
      const created = await api<ScriptItem>(`/projects/${projectId}/scripts/generate`, { method: 'POST' })
      setScripts(await api<ScriptItem[]>(`/projects/${projectId}/scripts`))
      setSelected(created)
      setSource(created.source || '')
      setMessage('已根据审核通过的用例生成脚本，执行前还需要审核脚本')
    } catch (caught) {
      setMessage(caught instanceof Error ? caught.message : '生成失败')
    }
  }

  async function save(event: FormEvent) {
    event.preventDefault()
    if (!selected) {
      return
    }
    try {
      const updated = await api<ScriptItem>(`/projects/${projectId}/scripts/${selected.id}`, {
        method: 'PUT',
        body: JSON.stringify({ source }),
      })
      setSelected(updated)
      setScripts(await api<ScriptItem[]>(`/projects/${projectId}/scripts`))
      setMessage(`已保存为第 ${updated.version} 版，需要重新审核`)
    } catch (caught) {
      setMessage(caught instanceof Error ? caught.message : '保存失败')
    }
  }

  async function review(status: 'approved' | 'rejected') {
    if (!selected) {
      return
    }
    try {
      const updated = await api<ScriptItem>(`/projects/${projectId}/scripts/${selected.id}/review`, {
        method: 'POST',
        body: JSON.stringify({ status }),
      })
      setSelected(updated)
      setScripts(await api<ScriptItem[]>(`/projects/${projectId}/scripts`))
      setMessage(status === 'approved' ? '脚本已通过，可以执行' : '脚本已拒绝')
    } catch (caught) {
      setMessage(caught instanceof Error ? caught.message : '审核失败')
    }
  }

  return (
    <section>
      <h1>自动化脚本</h1>
      <p>只使用已经审核通过的用例。脚本里不能写绝对地址或系统命令，审核通过后才会执行。</p>
      {message ? <p>{message}</p> : null}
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
        <button type="button" onClick={() => void generate()}>
          从已审核用例生成
        </button>
      </div>
      <ul className="choices">
        {scripts.map((script) => (
          <li key={script.id}>
            <button type="button" onClick={() => void openScript(script.id)}>
              {script.name} · 第 {script.version} 版 · {statusText[script.status] || script.status}
            </button>
          </li>
        ))}
      </ul>
      {selected ? (
        <form onSubmit={(event) => void save(event)}>
          <p>
            {selected.name} · {statusText[selected.status] || selected.status}
          </p>
          <label>
            脚本
            <textarea rows={18} value={source} onChange={(event) => setSource(event.target.value)} />
          </label>
          <button type="submit">保存修改</button>
          <button type="button" onClick={() => void review('approved')}>
            审核通过
          </button>
          <button type="button" onClick={() => void review('rejected')}>
            拒绝
          </button>
        </form>
      ) : null}
    </section>
  )
}
