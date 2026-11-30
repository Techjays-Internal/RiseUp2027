import { ArrowRight, Sparkles } from 'lucide-react'
import { Link } from 'react-router'
import { APP_NAME, ROUTES } from '../../constants'
import Button from '../ui/Button.jsx'
import PlanPreview from './PlanPreview.jsx'

const BUSINESS_TYPES = ['Cafés', 'Grocers', 'Bakeries', 'Pharmacies', 'Restaurants', 'Retail shops', 'Distributors']

export default function Hero() {
  return (
    <section className="relative overflow-hidden">
      {/* soft background glow */}
      <div className="pointer-events-none absolute inset-x-0 -top-40 -z-10 flex justify-center blur-3xl" aria-hidden="true">
        <div className="h-[28rem] w-[56rem] rounded-full bg-gradient-to-tr from-brand-200 via-brand-100 to-amber-100 opacity-60" />
      </div>

      <div className="mx-auto grid max-w-6xl items-center gap-12 px-4 pt-16 pb-20 sm:px-6 lg:grid-cols-2 lg:pt-24">
        <div>
          <span className="inline-flex items-center gap-2 rounded-full border border-brand-200 bg-white/70 px-3 py-1 text-xs font-medium text-brand-800">
            <Sparkles className="h-3.5 w-3.5" />
            AI demand planning for small &amp; growing businesses
          </span>
          <h1 className="mt-6 text-4xl font-bold tracking-tight text-zinc-900 sm:text-5xl lg:text-[3.4rem] lg:leading-[1.05]">
            Know what your business
            <span className="block text-brand-700">needs tomorrow.</span>
          </h1>
          <p className="mt-6 max-w-xl text-lg leading-relaxed text-zinc-600">
            Upload your past sales and {APP_NAME} tells you how much of each product to stock, prepare or order for
            tomorrow — so you waste less, sell out less, and stop running your business on guesswork.
          </p>
          <div className="mt-8 flex flex-wrap items-center gap-3">
            <Button as={Link} to={ROUTES.login} size="lg" rightIcon={ArrowRight}>
              Start free
            </Button>
            <Button as="a" href="#how-it-works" size="lg" variant="secondary">
              See how it works
            </Button>
          </div>
          <div className="mt-8">
            <p className="text-xs font-medium text-zinc-500">Built for</p>
            <ul className="mt-2 flex flex-wrap gap-1.5">
              {BUSINESS_TYPES.map((b) => (
                <li key={b} className="rounded-full bg-white px-2.5 py-1 text-xs text-zinc-600 ring-1 ring-zinc-200">
                  {b}
                </li>
              ))}
            </ul>
          </div>
        </div>

        <PlanPreview />
      </div>
    </section>
  )
}
