import { useEffect, useState } from 'react'
import {
  api,
  type Analysis,
  type DefectDraft,
  type Environment,
  type Project,
  type RunResult,
  type ScriptItem,
  type TestRun,
} from '../api.ts'

const runText: Record<string, string> = {
  running: '执行中',
  completed: '已完成',
  failed: '执行失败',
  cancelled: '已取消',
}

const resultText: Record<string, string> = {
  passed: '通过',
  failed: '失败',
  error: '错误',
  skipped: '跳过',
}

export function RunsPage() {
  const [projects, setProjects] = useState<Project[]>([])
  const [projectId, setProjectId] = useState('')
  const [environments, setEnvironments] = useState<Environment[]>([])
  const [environmentId, setEnvironmentId] = useState('')
  const [scripts, setScripts] = useState<ScriptItem[]>([])
  const [scriptId, setScriptId] = useState('')
  const [runs, setRuns] = useState<TestRun[]>([])
  const [current, setCurrent] = useState<TestRun | null>(null)
  const [picked, setPicked] = useState<RunResult | null>(null)
  const [analysis, setAnalysis] = useState<Analysis | null>(null)
  const [draft, setDraft] = useState<DefectDraft | null>(null)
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
    api<Environment[]>(`/projects/${projectId}/environments`)
      .then((rows) => {
        setEnvironments(rows)
        setEnvironmentId(rows[0] ? String(rows[0].id) : '')
      })
      .catch((caught: unknown) => setMessage(caught instanceof Error ? caught.message : '加载失败'))
    api<ScriptItem[]>(`/projects/${projectId}/scripts`)
      .then((rows) => {
        const approved = rows.filter((item) => item.status === 'approved')
        setScripts(approved)
        setScriptId(approved[0] ? String(approved[0].id) : '')
      })
      .catch((caught: unknown) => setMessage(caught instanceof Error ? caught.message : '加载失败'))
    api<TestRun[]>(`/projects/${projectId}/runs`)
      .then(setRuns)
      .catch((caught: unknown) => setMessage(caught instanceof Error ? caught.message : '加载失败'))
  }, [projectId])

  useEffect(() => {
    if (!current || current.status !== 'running') {
      return
    }
    const timer = window.setInterval(() => {
      api<TestRun>(`/projects/${projectId}/runs/${current.id}`)
        .then((run) => {
          setCurrent(run)
          if (run.status !== 'running') {
            api<TestRun[]>(`/projects/${projectId}/runs`).then(setRuns).catch(() => undefined)
          }
        })
        .catch((caught: unknown) => setMessage(caught instanceof Error ? caught.message : '刷新失败'))
    }, 1000)
    return () => window.clearInterval(timer)
  }, [current, projectId])

  async function start() {
    setMessage('')
    setPicked(null)
    try {
      const run = await api<TestRun>(`/projects/${projectId}/runs`, {
        method: 'POST',
        body: JSON.stringify({
          environment_id: Number(environmentId),
          script_id: Number(scriptId),
        }),
      })
      setCurrent(run)
      setRuns(await api<TestRun[]>(`/projects/${projectId}/runs`))
    } catch (caught) {
      setMessage(caught instanceof Error ? caught.message : '执行失败')
    }
  }

  async function openRun(runId: number) {
    const run = await api<TestRun>(`/projects/${projectId}/runs/${runId}`)
    setCurrent(run)
    setPicked(null)
    setAnalysis(null)
    setDraft(null)
  }

  async function analyze() {
    if (!picked) {
      return
    }
    try {
      const created = await api<Analysis>(`/projects/${projectId}/results/${picked.id}/analysis`, {
        method: 'POST',
        body: JSON.stringify({ mode: 'record' }),
      })
      setAnalysis(created)
      setMessage('分析只区分事实、推测和待确认事项')
    } catch (caught) {
      setMessage(caught instanceof Error ? caught.message : '分析失败')
    }
  }

  async function prepareDefect() {
    if (!picked) {
      return
    }
    try {
      setDraft(await api<DefectDraft>(`/projects/${projectId}/results/${picked.id}/defect-draft`, { method: 'POST' }))
    } catch (caught) {
      setMessage(caught instanceof Error ? caught.message : '整理失败')
    }
  }

  async function submitDefect() {
    if (!picked || !draft) {
      return
    }
    try {
      await api(`/projects/${projectId}/defects`, {
        method: 'POST',
        body: JSON.stringify({
          result_id: picked.id,
          title: draft.title,
          description: draft.description,
          steps: draft.steps,
          severity: 'medium',
          priority: 'p2',
        }),
      })
      setDraft(null)
      setMessage('缺陷已提交，状态是待确认')
    } catch (caught) {
      setMessage(caught instanceof Error ? caught.message : '提交失败')
    }
  }

  async function retry() {
    if (!current) {
      return
    }
    try {
      const run = await api<TestRun>(`/projects/${projectId}/runs/${current.id}/retry`, { method: 'POST' })
      setCurrent(run)
      setPicked(null)
      setAnalysis(null)
      setDraft(null)
      setRuns(await api<TestRun[]>(`/projects/${projectId}/runs`))
    } catch (caught) {
      setMessage(caught instanceof Error ? caught.message : '重新执行失败')
    }
  }

  async function cancel() {
    if (!current) {
      return
    }
    const run = await api<TestRun>(`/projects/${projectId}/runs/${current.id}/cancel`, { method: 'POST' })
    setCurrent(run)
  }

  return (
    <section>
      <h1>执行任务</h1>
      <p>只执行已审核脚本，并且只请求所选环境的地址。失败用例会留下响应和断言日志。</p>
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
          环境
          <select value={environmentId} onChange={(event) => setEnvironmentId(event.target.value)}>
            {environments.map((environment) => (
              <option key={environment.id} value={environment.id}>
                {environment.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          脚本
          <select value={scriptId} onChange={(event) => setScriptId(event.target.value)}>
            {scripts.map((script) => (
              <option key={script.id} value={script.id}>
                {script.name}
              </option>
            ))}
          </select>
        </label>
        <button type="button" onClick={() => void start()} disabled={!environmentId || !scriptId}>
          开始执行
        </button>
      </div>
      <ul className="choices">
        {runs.map((run) => (
          <li key={run.id}>
            <button type="button" onClick={() => void openRun(run.id)}>
              #{run.id} {run.script_name} · {run.environment_name} · {runText[run.status] || run.status} · 通过{' '}
              {run.passed_count} 失败 {run.failed_count}
            </button>
          </li>
        ))}
      </ul>
      {current ? (
        <div>
          <h2>
            任务 #{current.id} · {runText[current.status] || current.status}
          </h2>
          <p>
            通过 {current.passed_count}，失败 {current.failed_count}，错误 {current.error_count}，跳过{' '}
            {current.skipped_count}
          </p>
          {current.status === 'running' ? (
            <button type="button" onClick={() => void cancel()}>
              取消任务
            </button>
          ) : (
            <button type="button" onClick={() => void retry()}>
              重新执行
            </button>
          )}
          <table>
            <thead>
              <tr>
                <th>编号</th>
                <th>标题</th>
                <th>结果</th>
                <th>耗时</th>
              </tr>
            </thead>
            <tbody>
              {current.results.map((result) => (
                <tr key={result.id}>
                  <td>{result.case_code}</td>
                  <td>
                    <button type="button" className="quiet" onClick={() => setPicked(result)}>
                      {result.title}
                    </button>
                  </td>
                  <td>{resultText[result.status] || result.status}</td>
                  <td>{result.duration_ms} ms</td>
                </tr>
              ))}
            </tbody>
          </table>
          {picked ? (
            <div>
              <h2>
                {picked.case_code} · {resultText[picked.status] || picked.status}
              </h2>
              <h3>请求</h3>
              <pre>{picked.request_text}</pre>
              <h3>响应</h3>
              <pre>{picked.response_text}</pre>
              {picked.error_text ? (
                <>
                  <h3>失败日志</h3>
                  <pre>{picked.error_text}</pre>
                </>
              ) : null}
              {picked.status === 'failed' || picked.status === 'error' ? (
                <p>
                  <button type="button" onClick={() => void analyze()}>
                    根据记录分析
                  </button>
                  <button type="button" onClick={() => void prepareDefect()}>
                    整理成缺陷
                  </button>
                </p>
              ) : null}
              {analysis ? (
                <div>
                  <h3>事实</h3>
                  <ul>
                    {analysis.facts.map((line) => (
                      <li key={line}>{line}</li>
                    ))}
                  </ul>
                  <h3>推测</h3>
                  <ul>
                    {analysis.inferences.map((line) => (
                      <li key={line}>{line}</li>
                    ))}
                  </ul>
                  <h3>待确认</h3>
                  <ul>
                    {analysis.confirmations.map((line) => (
                      <li key={line}>{line}</li>
                    ))}
                  </ul>
                </div>
              ) : null}
              {draft ? (
                <form
                  onSubmit={(event) => {
                    event.preventDefault()
                    void submitDefect()
                  }}
                >
                  <label>
                    缺陷标题
                    <input value={draft.title} onChange={(event) => setDraft({ ...draft, title: event.target.value })} />
                  </label>
                  <label>
                    描述
                    <textarea
                      rows={6}
                      value={draft.description}
                      onChange={(event) => setDraft({ ...draft, description: event.target.value })}
                    />
                  </label>
                  <button type="submit">提交为待确认缺陷</button>
                </form>
              ) : null}
            </div>
          ) : null}
          <h3>执行日志</h3>
          <pre>{current.log || '还没有日志'}</pre>
        </div>
      ) : null}
    </section>
  )
}
