import { ArrowRight } from 'lucide-react'
import { Link } from 'react-router'
import Features from '../components/landing/Features.jsx'
import Hero from '../components/landing/Hero.jsx'
import PublicHeader from '../components/layout/PublicHeader.jsx'
import Button from '../components/ui/Button.jsx'
import Logo from '../components/ui/Logo.jsx'
import { ROUTES } from '../constants'

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-white">
      <PublicHeader />
      <main>
        <Hero />
        <Features />

        <section className="px-4 pb-20 sm:px-6">
          <div className="mx-auto max-w-5xl overflow-hidden rounded-3xl bg-zinc-900 px-8 py-14 text-center sm:px-16">
            <h2 className="text-3xl font-bold tracking-tight text-white">Stop guessing tomorrow's order</h2>
            <p className="mx-auto mt-3 max-w-xl text-zinc-300">
              Create your account, tell the assistant about your business, and get your first plan in minutes.
            </p>
            <Button as={Link} to={ROUTES.login} size="lg" className="mt-8" rightIcon={ArrowRight}>
              Get started
            </Button>
          </div>
        </section>
      </main>

      <footer className="border-t border-zinc-200/70">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-3 px-4 py-8 text-sm text-zinc-500 sm:flex-row sm:px-6">
          <Logo />
          <p>Rise Up 2027 · Built with LangGraph, TimesFM &amp; FastAPI · Synthetic demo data only</p>
        </div>
      </footer>
    </div>
  )
}
