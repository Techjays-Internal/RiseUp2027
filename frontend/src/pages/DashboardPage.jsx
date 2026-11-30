import { CalendarClock, MessageSquare, Package } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import CleaningStatus from '../components/dataset/CleaningStatus.jsx'
import DataQualityCard from '../components/dataset/DataQualityCard.jsx'
import DatasetPicker from '../components/dataset/DatasetPicker.jsx'
import DatasetStats from '../components/dataset/DatasetStats.jsx'
import ItemsTable from '../components/dataset/ItemsTable.jsx'
import SalesInsights from '../components/insights/SalesInsights.jsx'
import UploadDropzone from '../components/dataset/UploadDropzone.jsx'
import PlanCard from '../components/plan/PlanCard.jsx'
import Alert from '../components/ui/Alert.jsx'
import Badge from '../components/ui/Badge.jsx'
import Button from '../components/ui/Button.jsx'
import { Card, CardBody, CardHeader } from '../components/ui/Card.jsx'
import Spinner from '../components/ui/Spinner.jsx'
import { ROUTES } from '../constants'
import { useAuth } from '../context/AuthContext.jsx'
import { useDatasetSeries } from '../hooks/useDatasetSeries'
import { useDatasets } from '../hooks/useDatasets'
import { formatDate, greeting } from '../utils/format'

export default function DashboardPage() {
  const { profile } = useAuth()
  const { datasets, selectedId, select, summary, loading, error, upload, retry } = useDatasets()
  const [showUpload, setShowUpload] = useState(false)
  const ready = summary?.status === 'ready'
  const { series, loading: seriesLoading } = useDatasetSeries(ready ? summary.id : null)
  const firstName = profile?.owner_name?.split(' ')[0]

  const handleUpload = async (file) => {
    await upload(file)
    setShowUpload(false)
  }

  if (loading) {
    return (
      <div className="flex justify-center py-24">
        <Spinner label="Loading your files…" />
      </div>
    )
  }

  return (
    <div className="space-y-6">
      {/* Row 1: greeting + the two main actions */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="min-w-0">
          <h2 className="text-2xl font-bold tracking-tight text-zinc-900">
            {greeting()}
            {firstName ? `, ${firstName}` : ''}
          </h2>
          <p className="mt-1 text-sm text-zinc-500">
            {datasets.length
              ? 'Here’s how your business is doing, and what you need tomorrow.'
              : 'Upload your sales history to get your first plan.'}
          </p>
        </div>
        {ready && (
          <div className="flex shrink-0 items-center gap-2">
            <Button
              variant="secondary"
              leftIcon={CalendarClock}
              onClick={() => document.getElementById('plan')?.scrollIntoView({ behavior: 'smooth', block: 'start' })}
            >
              Tomorrow's plan
            </Button>
            <Button as={Link} to={`${ROUTES.chat}?file=${selectedId}`} variant="dark" leftIcon={MessageSquare}>
              Ask about this file
            </Button>
          </div>
        )}
      </div>

      {/* Row 2: which file the page is showing */}
      {datasets.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-zinc-200/80 bg-white px-4 py-3 shadow-card">
          <div className="flex min-w-0 items-center gap-3">
            <span className="hidden text-xs font-medium text-zinc-500 sm:inline">Sales file</span>
            <DatasetPicker datasets={datasets} selectedId={selectedId} onSelect={select} onUploadClick={() => setShowUpload((v) => !v)} />
          </div>
          {ready && (
            <p className="text-xs text-zinc-500">
              {formatDate(summary.start_date, { short: true })} – {formatDate(summary.end_date, { short: true })} ·{' '}
              {summary.days} days · {summary.item_count} products
            </p>
          )}
          {summary?.status === 'cleaning' && <Badge tone="warning" dot>Cleaning…</Badge>}
          {summary?.status === 'failed' && <Badge tone="danger" dot>Needs attention</Badge>}
        </div>
      )}

      {error && <Alert>{error}</Alert>}

      {(datasets.length === 0 || showUpload) && (
        <Card>
          <CardHeader
            title={datasets.length ? 'Upload another file' : 'Upload your sales history'}
            description="Daily sales per product. At least 14 days; 60+ days gives better forecasts."
          />
          <CardBody>
            <UploadDropzone onUpload={handleUpload} />
          </CardBody>
        </Card>
      )}

      {summary && !ready && (
        <CleaningStatus summary={summary} onRetry={retry} onUploadNew={() => setShowUpload(true)} />
      )}

      {ready && (
        <>
          <DatasetStats summary={summary} />
          <DataQualityCard cleaning={summary.cleaning} />
          {series && (
            <div className={seriesLoading ? 'pointer-events-none opacity-50 transition-opacity' : 'transition-opacity'}>
              <SalesInsights key={series.dataset_id} series={series} />
            </div>
          )}
          <div id="plan" className="scroll-mt-24">
            <PlanCard datasetId={summary.id} />
          </div>
          <Card>
            <CardHeader
              icon={Package}
              title="Products in this file"
              description={`${summary.item_count} products · ${summary.days} days`}
            />
            <CardBody>
              <ItemsTable items={summary.items} series={seriesLoading ? null : series} />
            </CardBody>
          </Card>
        </>
      )}
    </div>
  )
}
