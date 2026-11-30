import { Brain, ChartColumn, Leaf, MessageSquare } from 'lucide-react'
import { APP_NAME } from '../../constants'

const FEATURES = [
  {
    icon: ChartColumn,
    title: 'Forecasts you can trust',
    body: "Google's TimesFM model reads your sales history and predicts tomorrow's demand per product — with a realistic low-to-high range, not a single guess.",
  },
  {
    icon: Leaf,
    title: 'Less waste, fewer stock-outs',
    body: 'Recommendations lean careful for perishables and generous for products that keep. Every number comes with a one-line reason.',
  },
  {
    icon: MessageSquare,
    title: 'Ask your data anything',
    body: '“What are my best sellers this month?” “Which weekday is slowest?” Ask in plain words and get a clear answer from your own numbers.',
  },
  {
    icon: Brain,
    title: 'Assistants that remember',
    body: 'Tell it once that Saturdays are market day or your supplier only delivers Mondays. Every assistant remembers — and you can review or delete what it knows.',
  },
]

const STEPS = [
  ['Tell us about your business', 'A one-minute chat: who you are, what you sell, and your hours.'],
  ['Upload your sales sheet', 'Any CSV or Excel with dates and quantities. 2–3 months works best.'],
  ['Get tomorrow’s plan', 'The planner forecasts each product and tells you how much you need.'],
]

export default function Features() {
  return (
    <>
      <section className="border-y border-zinc-200/70 bg-white">
        <div className="mx-auto max-w-6xl px-4 py-20 sm:px-6">
          <div className="max-w-2xl">
            <p className="text-sm font-semibold text-brand-700">For any business that sells every day</p>
            <h2 className="mt-2 text-3xl font-bold tracking-tight text-zinc-900">
              The analysis a busy owner never has time for
            </h2>
            <p className="mt-4 text-zinc-600">
              Whether you run a café, a pharmacy or a hardware store, {APP_NAME} does the number-crunching every evening
              so tomorrow's order is right the first time.
            </p>
          </div>
          <div className="mt-12 grid gap-6 md:grid-cols-2 lg:grid-cols-4">
            {FEATURES.map(({ icon: Icon, title, body }) => (
              <div key={title} className="rounded-2xl border border-zinc-200/80 bg-zinc-50/50 p-6">
                <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-600 text-white">
                  <Icon className="h-5 w-5" />
                </span>
                <h3 className="mt-5 font-semibold text-zinc-900">{title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-zinc-600">{body}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section id="how-it-works" className="mx-auto max-w-6xl scroll-mt-20 px-4 py-20 sm:px-6">
        <h2 className="text-center text-3xl font-bold tracking-tight text-zinc-900">Up and running in five minutes</h2>
        <ol className="mx-auto mt-12 grid max-w-4xl gap-8 md:grid-cols-3">
          {STEPS.map(([title, body], i) => (
            <li key={title} className="text-center">
              <span className="mx-auto flex h-10 w-10 items-center justify-center rounded-full bg-zinc-900 text-sm font-semibold text-white">
                {i + 1}
              </span>
              <h3 className="mt-4 font-semibold text-zinc-900">{title}</h3>
              <p className="mt-1.5 text-sm text-zinc-600">{body}</p>
            </li>
          ))}
        </ol>
      </section>
    </>
  )
}
