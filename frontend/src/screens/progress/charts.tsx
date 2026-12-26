import {
  HistogramSeries,
  type IChartApi,
  LineSeries,
  LineType,
  type Time,
} from 'lightweight-charts'
import { useEffect, useRef } from 'react'
import type { components } from '@/api/generated'
import { baseChart, color } from '@/screens/pool/pnl-chart'

type ProgressDay = components['schemas']['ProgressDay']

const INT = new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 })
const whole = (v: number) => INT.format(v)
const ratio = (v: number) => v.toFixed(2)

type Build = (chart: IChartApi, daily: ProgressDay[]) => void

function DayChart({
  build,
  daily,
  label,
  height,
}: {
  build: Build
  daily: ProgressDay[]
  label: string
  height: string
}) {
  const element = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const node = element.current
    if (!node || daily.length === 0) return
    const chart = baseChart(node)
    chart.applyOptions({ handleScroll: false, handleScale: false })
    build(chart, daily)
    chart.timeScale().fitContent()
    return () => chart.remove()
  }, [build, daily])
  return <div ref={element} role="img" aria-label={label} className={`${height} w-full min-w-0`} />
}

/** Alphas simulated per day (bars lit where a day found a pass), and passes per day below. */
const dailyOutput: Build = (chart, daily) => {
  const lit = color('color-primary')
  const dim = color('color-ink-tertiary')
  chart
    .addSeries(HistogramSeries, {
      priceLineVisible: false,
      lastValueVisible: false,
      priceFormat: { type: 'custom', formatter: whole, minMove: 1 },
    })
    .setData(
      daily.map((d) => ({
        time: d.day as Time,
        value: d.simulated,
        color: d.passed > 0 ? lit : dim,
      })),
    )
  chart
    .addSeries(
      HistogramSeries,
      {
        color: color('color-pnl-positive'),
        priceLineVisible: false,
        lastValueVisible: false,
        priceFormat: { type: 'custom', formatter: whole, minMove: 1 },
      },
      1,
    )
    .setData(daily.map((d) => ({ time: d.day as Time, value: d.passed })))
  chart.panes()[1]?.setStretchFactor(0.4)
}

export function DailyOutputChart({ daily }: { daily: ProgressDay[] }) {
  return (
    <DayChart
      build={dailyOutput}
      daily={daily}
      label="Alphas simulated and passed per day"
      height="h-80"
    />
  )
}

/** Passes and submissions to date, and the best Sharpe each day against the best so far. */
const foundToDate: Build = (chart, daily) => {
  const step = (name: string, pane = 0) =>
    chart.addSeries(
      LineSeries,
      {
        color: color(name),
        lineWidth: 2,
        lineType: LineType.WithSteps,
        priceLineVisible: false,
        lastValueVisible: true,
        priceFormat: { type: 'custom', formatter: whole, minMove: 1 },
      },
      pane,
    )
  step('color-pnl-positive').setData(
    daily.map((d) => ({ time: d.day as Time, value: d.passedToDate })),
  )
  step('color-primary').setData(
    daily.map((d) => ({ time: d.day as Time, value: d.submittedToDate })),
  )

  let best = Number.NEGATIVE_INFINITY
  const record: { time: Time; value: number }[] = []
  const daysBest: { time: Time; value: number }[] = []
  for (const d of daily) {
    if (d.bestSharpe == null) continue
    best = Math.max(best, d.bestSharpe)
    daysBest.push({ time: d.day as Time, value: d.bestSharpe })
    record.push({ time: d.day as Time, value: best })
  }
  chart
    .addSeries(
      LineSeries,
      {
        color: color('color-ink-subtle'),
        lineWidth: 1,
        lineVisible: false,
        pointMarkersVisible: true,
        pointMarkersRadius: 2,
        priceLineVisible: false,
        lastValueVisible: false,
        priceFormat: { type: 'custom', formatter: ratio },
      },
      1,
    )
    .setData(daysBest)
  chart
    .addSeries(
      LineSeries,
      {
        color: color('color-status-warning'),
        lineWidth: 2,
        lineType: LineType.WithSteps,
        priceLineVisible: false,
        lastValueVisible: true,
        priceFormat: { type: 'custom', formatter: ratio },
      },
      1,
    )
    .setData(record)
  chart.panes()[1]?.setStretchFactor(0.6)
}

export function FoundToDateChart({ daily }: { daily: ProgressDay[] }) {
  return (
    <DayChart
      build={foundToDate}
      daily={daily}
      label="Passed and submitted Alphas to date, and the best Sharpe per day"
      height="h-96"
    />
  )
}

export function Legend({ items }: { items: [string, string, ('bar' | 'line' | 'dot')?][] }) {
  return (
    <p className="flex flex-wrap items-center gap-4 text-body-compact text-ink-subtle">
      {items.map(([name, text, shape = 'line']) => (
        <span key={text} className="flex items-center gap-1.5">
          <span
            aria-hidden
            className={
              shape === 'bar'
                ? 'size-2.5 rounded-xs'
                : shape === 'dot'
                  ? 'size-1.5 rounded-pill'
                  : 'h-0.5 w-4'
            }
            style={{ background: `var(--${name})` }}
          />
          {text}
        </span>
      ))}
    </p>
  )
}
