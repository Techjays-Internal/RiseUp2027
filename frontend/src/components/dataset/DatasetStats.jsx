import { CalendarDays, Package, ShoppingBasket, TriangleAlert } from 'lucide-react'
import { formatDate, formatQty } from '../../utils/format'
import StatCard from '../ui/StatCard.jsx'

export default function DatasetStats({ summary }) {
  const top = summary.items[0]
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      <StatCard
        label="History"
        icon={CalendarDays}
        value={`${summary.days} days`}
        hint={`${formatDate(summary.start_date, { short: true })} – ${formatDate(summary.end_date, { short: true })}`}
      />
      <StatCard label="Products tracked" icon={Package} value={summary.item_count} hint={summary.layout === 'wide' ? 'Wide sheet' : 'Long sheet'} />
      <StatCard
        label="Best seller"
        icon={ShoppingBasket}
        tone="brand"
        value={top?.item ?? '–'}
        hint={top ? `${formatQty(top.daily_mean, top.unit)} / day` : ''}
      />
      <StatCard
        label="Waste data"
        icon={TriangleAlert}
        tone={summary.has_waste_data ? 'warning' : 'neutral'}
        value={summary.has_waste_data ? 'Included' : 'Not in file'}
        hint={summary.has_waste_data ? 'Used to trim perishables' : 'Add a "wasted" or "unsold" column'}
      />
    </div>
  )
}
