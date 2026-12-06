import { useEffect, useState } from 'react'
import { api, type Project, type ReportItem, type TestRun } from '../api.ts'

export function ReportsPage() {
  const [projects, setProjects] = useState<Project[]>([])
  const [projectId, setProjectId] = useState('')
  const [runs, setRuns] = useState<TestRun[]>([])
  const [runId, setRunId] = useState('')
  const [reports, setReports] = useState<ReportItem[]>([])
  const [current, setCurrent] = useState<ReportItem | null>(null)
  const [left, setLeft] = useState('')
  const [right, setRight] = useState('')
  const [compare, setCompare] = useState('')
  const [message, setMessage] = useState('')

  function loadReports(id: string) {
    return api<ReportItem[]>(`/projects/${id}/reports`).then(setReports)
  }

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
    api<TestRun[]>(`/projects/${projectId}/runs`)
      .then((items) => {
        const finished = items.filter((item) => item.status !== 'running')
        setRuns(finished)
        setRunId(finished[0] ? String(finished[0].id) : '')
      })
      .catch((caught: unknown) => setMessage(caught instanceof Error ? caught.message : '加载失败'))
    loadReports(projectId).catch((caught: unknown) => setMessage(caught instanceof Error ? caught.message : '加载失败'))
  }, [projectId])

  async function generate() {
    setMessage('')
    try {
      const created = await api<ReportItem>(`/projects/${projectId}/runs/${runId}/report`, { method: 'POST' })
      setCurrent(created)
      await loadReports(projectId)
      setMessage('报告已按这次执行的结果生成')
    } catch (caught) {
      setMessage(caught instanceof Error ? caught.message : '生成失败')
    }
  }

  async function openReport(reportId: number) {
    setCurrent(await api<ReportItem>(`/projects/${projectId}/reports/${reportId}`))
  }

  function download() {
    if (!current?.html) {
      return
    }
    const blob = new Blob([current.html], { type: 'text/html;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `${current.title}.html`
    link.click()
    URL.revokeObjectURL(url)
  }

  async function compareReports() {
    const result = await api<{
      pass_rate_left: number
      pass_rate_right: number
      failed_left: number
      failed_right: number
      open_defects_left: number
      open_defects_right: number
    }>(`/projects/${projectId}/reports/compare?left=${left}&right=${right}`)
    setCompare(
      `通过率 ${Math.round(result.pass_rate_left * 1000) / 10}% → ${Math.round(result.pass_rate_right * 1000) / 10}%，失败 ${result.failed_left} → ${result.failed_right}，未关闭缺陷 ${result.open_defects_left} → ${result.open_defects_right}`,
    )
  }

  const snapshot = current?.snapshot

  return (
    <section>
      <h1>测试报告</h1>
      <p>报告保存的是生成当时的执行结果、失败详情和分析，不会用后来的数字回填。</p>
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
          执行任务
          <select value={runId} onChange={(event) => setRunId(event.target.value)}>
            {runs.map((run) => (
              <option key={run.id} value={run.id}>
                #{run.id} {run.environment_name}
              </option>
            ))}
          </select>
        </label>
        <button type="button" onClick={() => void generate()} disabled={!runId}>
          生成报告
        </button>
      </div>
      <ul className="choices">
        {reports.map((report) => (
          <li key={report.id}>
            <button type="button" onClick={() => void openReport(report.id)}>
              {report.title} · {report.environment_name} · {report.created_by}
            </button>
          </li>
        ))}
      </ul>
      {snapshot ? (
        <div>
          <h2>{current?.title}</h2>
          <p>
            总计 {snapshot.total}，通过 {snapshot.passed}，失败 {snapshot.failed}，错误 {snapshot.errors}，跳过{' '}
            {snapshot.skipped}，通过率 {Math.round(snapshot.pass_rate * 1000) / 10}%
          </p>
          <p>
            请求涉及 {snapshot.endpoint_hit} 个路径，项目共有 {snapshot.endpoint_total} 个接口。未关闭缺陷{' '}
            {snapshot.open_defects} 条。
          </p>
          <button type="button" onClick={download}>
            导出 HTML
          </button>
          {snapshot.failures.map((item) => (
            <article key={item.code}>
              <h3>
                {item.code} {item.title}
              </h3>
              <pre>{item.response}</pre>
            </article>
          ))}
          {snapshot.analyses.map((item) => (
            <article key={item.code}>
              <h3>{item.code} 分析</h3>
              <p>事实：{item.facts.join(' ')}</p>
              <p>推测：{item.inferences.join(' ') || '无'}</p>
              <p>待确认：{item.confirmations.join(' ')}</p>
            </article>
          ))}
        </div>
      ) : null}
      <h2>对比两次报告</h2>
      <div className="grid">
        <label>
          较早
          <select value={left} onChange={(event) => setLeft(event.target.value)}>
            <option value="">选择</option>
            {reports.map((report) => (
              <option key={report.id} value={report.id}>
                {report.title}
              </option>
            ))}
          </select>
        </label>
        <label>
          较晚
          <select value={right} onChange={(event) => setRight(event.target.value)}>
            <option value="">选择</option>
            {reports.map((report) => (
              <option key={report.id} value={report.id}>
                {report.title}
              </option>
            ))}
          </select>
        </label>
        <button type="button" onClick={() => void compareReports()} disabled={!left || !right}>
          对比
        </button>
      </div>
      {compare ? <p>{compare}</p> : null}
    </section>
  )
}
