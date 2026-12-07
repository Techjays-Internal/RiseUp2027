import '../components/home/home.css'
import BringYourModel from '../components/home/BringYourModel'
import Closing from '../components/home/Closing'
import EvalStrip from '../components/home/EvalStrip'
import Hero from '../components/home/Hero'
import RecentRuns from '../components/home/RecentRuns'
import Safety from '../components/home/Safety'
import Sandbox from '../components/home/Sandbox'
import Steps from '../components/home/Steps'

export default function Home() {
  return (
    <div className="home">
      <title>Luna · Fix ceiling-void clashes, verified</title>
      <Hero />
      <Steps />
      <BringYourModel />
      <Sandbox />
      <Safety />
      <EvalStrip />
      <RecentRuns />
      <Closing />
    </div>
  )
}
