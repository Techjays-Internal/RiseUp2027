// Runs: every agent run as a readable step-by-step trace. /runs lists them; /runs/:runId shows one.

import { useParams } from 'react-router-dom'
import RunDetail from '../components/runs/RunDetail'
import RunList from '../components/runs/RunList'
import '../components/runs/runs.css'

export default function Runs() {
  const { runId } = useParams()
  return (
    <div className="container runs-page">
      {runId ? <RunDetail key={runId} runId={runId} /> : <RunList />}
    </div>
  )
}
