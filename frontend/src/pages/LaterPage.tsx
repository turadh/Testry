import { useParams } from 'react-router-dom'

const titles: Record<string, string> = {
  endpoints: '接口列表',
  import: 'API 文档导入',
  cases: '测试用例',
  scripts: '自动化脚本',
  runs: '执行任务',
  defects: '缺陷管理',
  reports: '测试报告',
}

export function LaterPage() {
  const { topic = '' } = useParams()
  return (
    <section>
      <h1>{titles[topic] ?? '后续阶段'}</h1>
      <p>这一部分属于需求文档里的后面阶段，当前还没有实现，所以这里不放示例数据。</p>
    </section>
  )
}
