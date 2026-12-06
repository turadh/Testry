import { FormEvent, useEffect, useState } from 'react'
import { api, type CaseItem, type Endpoint, type Point, type Project } from '../api.ts'

export function CasesPage() {
  const [projects, setProjects] = useState<Project[]>([])
  const [projectId, setProjectId] = useState('')
  const [endpoints, setEndpoints] = useState<Endpoint[]>([])
  const [endpointId, setEndpointId] = useState('')
  const [cases, setCases] = useState<CaseItem[]>([])
  const [points, setPoints] = useState<Point[]>([])
  const [selected, setSelected] = useState<CaseItem | null>(null)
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
    api<Endpoint[]>(`/projects/${projectId}/endpoints`)
      .then((rows) => {
        setEndpoints(rows)
        setEndpointId(rows[0] ? String(rows[0].id) : '')
      })
      .catch((caught: unknown) => setMessage(caught instanceof Error ? caught.message : '加载失败'))
    api<CaseItem[]>(`/projects/${projectId}/cases`)
      .then(setCases)
      .catch((caught: unknown) => setMessage(caught instanceof Error ? caught.message : '加载失败'))
  }, [projectId])

  useEffect(() => {
    if (!projectId || !endpointId) {
      return
    }
    api<Point[]>(`/projects/${projectId}/endpoints/${endpointId}/test-points`)
      .then(setPoints)
      .catch(() => setPoints([]))
  }, [projectId, endpointId, cases])

  async function generate(mode: 'contract' | 'ai') {
    setMessage('')
    try {
      const created = await api<CaseItem[]>(
        `/projects/${projectId}/endpoints/${endpointId}/generate`,
        { method: 'POST', body: JSON.stringify({ mode }) },
      )
      setCases(await api<CaseItem[]>(`/projects/${projectId}/cases`))
      setSelected(created[0] ?? null)
      setMessage(`生成了 ${created.length} 条待审核用例`)
    } catch (caught) {
      setMessage(caught instanceof Error ? caught.message : '生成失败')
    }
  }

  async function save(event: FormEvent) {
    event.preventDefault()
    if (!selected) {
      return
    }
    const updated = await api<CaseItem>(`/projects/${projectId}/cases/${selected.id}`, {
      method: 'PATCH',
      body: JSON.stringify({
        title: selected.title,
        steps: selected.steps,
        assertion: selected.assertion,
        expected_status: selected.expected_status,
        priority: selected.priority,
      }),
    })
    setSelected(updated)
    setCases(await api<CaseItem[]>(`/projects/${projectId}/cases`))
    setMessage('已保存')
  }

  async function review(status: 'approved' | 'rejected') {
    if (!selected) {
      return
    }
    const updated = await api<CaseItem>(`/projects/${projectId}/cases/${selected.id}/review`, {
      method: 'POST',
      body: JSON.stringify({ status }),
    })
    setSelected(updated)
    setCases(await api<CaseItem[]>(`/projects/${projectId}/cases`))
  }

  return (
    <section>
      <h1>测试用例</h1>
      <p>根据接口文档生成的用例会标成“文档事实”，默认待审核。文档没写的状态码不会被写成确定结果。</p>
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
          接口
          <select value={endpointId} onChange={(event) => setEndpointId(event.target.value)}>
            {endpoints.map((endpoint) => (
              <option key={endpoint.id} value={endpoint.id}>
                {endpoint.method} {endpoint.path}
              </option>
            ))}
          </select>
        </label>
        <button type="button" onClick={() => generate('contract')}>
          根据接口文档生成
        </button>
        <button type="button" onClick={() => generate('ai')}>
          让 AI 生成
        </button>
      </div>
      <h2>测试点</h2>
      <ul>
        {points.map((point) => (
          <li key={point.id}>
            {point.source === 'fact' ? '文档事实' : '需要确认'} · {point.title}
          </li>
        ))}
      </ul>
      <table>
        <thead>
          <tr>
            <th>编号</th>
            <th>标题</th>
            <th>状态码</th>
            <th>来源</th>
            <th>审核</th>
          </tr>
        </thead>
        <tbody>
          {cases.map((item) => (
            <tr key={item.id}>
              <td>{item.code}</td>
              <td>
                <button className="quiet" type="button" onClick={() => setSelected(item)}>
                  {item.title}
                </button>
              </td>
              <td>{item.expected_status}</td>
              <td>{item.basis === 'fact' ? '文档事实' : '模型推测'}</td>
              <td>{item.status === 'approved' ? '已通过' : item.status === 'rejected' ? '已拒绝' : '待审核'}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {selected ? (
        <form className="grid" onSubmit={save}>
          <h2>编辑 {selected.code}</h2>
          <label>
            标题
            <input
              value={selected.title}
              onChange={(event) => setSelected({ ...selected, title: event.target.value })}
            />
          </label>
          <label>
            步骤
            <textarea
              rows={4}
              value={selected.steps}
              onChange={(event) => setSelected({ ...selected, steps: event.target.value })}
            />
          </label>
          <label>
            预期状态码
            <input
              type="number"
              value={selected.expected_status}
              onChange={(event) =>
                setSelected({ ...selected, expected_status: Number(event.target.value) })
              }
            />
          </label>
          <button type="submit">保存修改</button>
          <button type="button" onClick={() => review('approved')}>
            审核通过
          </button>
          <button type="button" className="quiet" onClick={() => review('rejected')}>
            拒绝
          </button>
        </form>
      ) : null}
    </section>
  )
}
