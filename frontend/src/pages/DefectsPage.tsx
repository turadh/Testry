import { FormEvent, useEffect, useState } from 'react'
import { api, type DefectItem, type Project } from '../api.ts'

const statusText: Record<string, string> = {
  pending_confirm: '待确认',
  to_fix: '待修复',
  fixing: '修复中',
  retest: '待回归',
  closed: '已关闭',
  not_defect: '非缺陷',
}

export function DefectsPage() {
  const [projects, setProjects] = useState<Project[]>([])
  const [projectId, setProjectId] = useState('')
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState('')
  const [rows, setRows] = useState<DefectItem[]>([])
  const [selected, setSelected] = useState<DefectItem | null>(null)
  const [message, setMessage] = useState('')

  useEffect(() => {
    api<Project[]>('/projects')
      .then((items) => {
        setProjects(items)
        if (items[0]) {
          setProjectId(String(items[0].id))
        }
      })
      .catch((caught: unknown) => setMessage(caught instanceof Error ? caught.message : '加载失败'))
  }, [])

  useEffect(() => {
    if (!projectId) {
      return
    }
    const params = new URLSearchParams()
    if (query.trim()) {
      params.set('q', query.trim())
    }
    if (status) {
      params.set('status', status)
    }
    const suffix = params.toString() ? `?${params.toString()}` : ''
    api<DefectItem[]>(`/projects/${projectId}/defects${suffix}`)
      .then(setRows)
      .catch((caught: unknown) => setMessage(caught instanceof Error ? caught.message : '加载失败'))
  }, [projectId, query, status])

  async function save(event: FormEvent) {
    event.preventDefault()
    if (!selected) {
      return
    }
    try {
      const updated = await api<DefectItem>(`/projects/${projectId}/defects/${selected.id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          title: selected.title,
          description: selected.description,
          steps: selected.steps,
          severity: selected.severity,
          priority: selected.priority,
          assignee: selected.assignee,
          status: selected.status,
        }),
      })
      setSelected(updated)
      setMessage('缺陷已更新')
      const params = new URLSearchParams()
      if (query.trim()) {
        params.set('q', query.trim())
      }
      if (status) {
        params.set('status', status)
      }
      const suffix = params.toString() ? `?${params.toString()}` : ''
      setRows(await api<DefectItem[]>(`/projects/${projectId}/defects${suffix}`))
    } catch (caught) {
      setMessage(caught instanceof Error ? caught.message : '保存失败')
    }
  }

  return (
    <section>
      <h1>缺陷管理</h1>
      <p>从失败结果提交的缺陷默认是待确认。改成待修复、已关闭或非缺陷都要人工确认。</p>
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
        <label>
          搜索
          <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="编号、标题或路径" />
        </label>
        <label>
          状态
          <select value={status} onChange={(event) => setStatus(event.target.value)}>
            <option value="">全部</option>
            {Object.entries(statusText).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
      </div>
      <ul className="choices">
        {rows.map((row) => (
          <li key={row.id}>
            <button type="button" onClick={() => setSelected(row)}>
              {row.code} · {row.title} · {statusText[row.status] || row.status}
            </button>
          </li>
        ))}
      </ul>
      {selected ? (
        <form onSubmit={(event) => void save(event)}>
          <p>
            {selected.code} · {selected.endpoint_path || '未关联路径'} · 创建人 {selected.creator_name}
          </p>
          <label>
            标题
            <input value={selected.title} onChange={(event) => setSelected({ ...selected, title: event.target.value })} />
          </label>
          <label>
            描述
            <textarea
              rows={6}
              value={selected.description}
              onChange={(event) => setSelected({ ...selected, description: event.target.value })}
            />
          </label>
          <label>
            状态
            <select value={selected.status} onChange={(event) => setSelected({ ...selected, status: event.target.value })}>
              {Object.entries(statusText).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label>
            负责人
            <input
              value={selected.assignee}
              onChange={(event) => setSelected({ ...selected, assignee: event.target.value })}
            />
          </label>
          <h3>实际结果</h3>
          <pre>{selected.actual_result}</pre>
          <h3>预期结果</h3>
          <pre>{selected.expected_result}</pre>
          <button type="submit">保存</button>
        </form>
      ) : null}
    </section>
  )
}
