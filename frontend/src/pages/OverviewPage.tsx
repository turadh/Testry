import { useEffect, useState } from 'react'
import { api, type Summary } from '../api.ts'

const labels: Array<[keyof Summary, string]> = [
  ['project_count', '测试项目'],
  ['environment_count', '测试环境'],
  ['endpoint_count', '接口'],
  ['case_count', '测试用例'],
  ['automated_case_count', '自动化用例'],
  ['run_count', '执行次数'],
  ['passed_count', '通过'],
  ['failed_count', '失败'],
  ['open_defect_count', '待处理缺陷'],
]

export function OverviewPage() {
  const [summary, setSummary] = useState<Summary | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api<Summary>('/dashboard/summary')
      .then(setSummary)
      .catch((caught: unknown) => setError(caught instanceof Error ? caught.message : '加载失败'))
  }, [])

  return (
    <section>
      <h1>测试概览</h1>
      <p>数字来自当前账号的真实记录。未关闭缺陷只统计待确认、待修复、修复中和待回归。</p>
      {error ? <p className="error">{error}</p> : null}
      <div className="stats">
        {labels.map(([key, label]) => (
          <article key={key}>
            <span>{label}</span>
            <strong>{summary ? summary[key] : '…'}</strong>
          </article>
        ))}
      </div>
    </section>
  )
}
