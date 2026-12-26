import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import {
  ActivityIcon,
  AwardIcon,
  BadgeCheckIcon,
  FlameIcon,
  FlaskConicalIcon,
  TrendingUpIcon,
} from 'lucide-react'
import { type ReactNode, useState } from 'react'
import type { components } from '@/api/generated'
import { http } from '@/api/http'
import { cn } from '@/lib/cn'
import { fmt } from '@/lib/format'
import { useRefetchOn } from '@/lib/ws'
import {
  Progress as Bar,
  Empty,
  ErrorNotice,
  LINK,
  Page,
  PageHeader,
  Panel,
  Segmented,
  Skeleton,
  TEXT_TONE,
  type Tone,
} from '@/ui/kit'
import { DailyOutputChart, FoundToDateChart, Legend } from './charts'

type ProgressData = components['schemas']['Progress']
type Tally = components['schemas']['ProgressTally']
type CalendarDay = components['schemas']['CalendarDay']

const WINDOWS = [
  { value: 30, label: '30d' },
  { value: 90, label: '90d' },
  { value: 180, label: '180d' },
  { value: 365, label: '1y' },
  { value: 0, label: 'All' },
] as const
type Window = (typeof WINDOWS)[number]['value']

const LAB_NAMES: Record<string, string> = {
  outside: 'Outside the harness',
  manual: 'Scripts & manual',
  ga: 'Evolution Lab',
}

const labName = (lab: string) =>
  LAB_NAMES[lab] ??
  lab
    .split('-')
    .map((w) => (w ? w[0]?.toUpperCase() + w.slice(1) : w))
    .join(' ')

export function ProgressScreen() {
  const [days, setDays] = useState<Window>(90)
  const progress = useQuery({
    queryKey: ['progress', days],
    queryFn: () => http.get<ProgressData>(`/api/progress?days=${days}`),
    staleTime: 60_000,
  })
  useRefetchOn('simulations', ['progress'], 30_000)
  const data = progress.data

  return (
    <Page>
      <PageHeader
        title="Progress"
        description="How the research is going: Alphas simulated, passed and submitted, day by day. Read from the vault, so it never spends BRAIN's allowance."
        actions={<Segmented label="Window" items={[...WINDOWS]} value={days} onChange={setDays} />}
      />
      {progress.isError && <ErrorNotice error={progress.error} title="Progress could not load" />}
      {data && data.allTime.simulated === 0 ? (
        <Panel>
          <Empty title="Nothing to chart yet">
            Run a lab from{' '}
            <Link to="/labs" className={LINK}>
              Research Labs
            </Link>{' '}
            or import your history from{' '}
            <Link to="/sync" className={LINK}>
              Sync
            </Link>
            , and your progress shows up here.
          </Empty>
        </Panel>
      ) : (
        <>
          <Tiles data={data} />
          <Panel
            title="Activity"
            description={
              data
                ? `${fmt.int(sum(data.calendar, 'simulated'))} Alphas simulated and ${fmt.int(sum(data.calendar, 'passed'))} passed in the last year`
                : 'The last year, one square a day'
            }
          >
            {data ? <Calendar days={data.calendar} /> : <Skeleton className="h-28 w-full" />}
          </Panel>
          <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
            <Panel
              title="Daily Output"
              description="Alphas simulated each day, and how many of them passed every check"
            >
              {data ? (
                <div className="flex flex-col gap-3">
                  <DailyOutputChart daily={data.daily} />
                  <Legend
                    items={[
                      ['color-ink-tertiary', 'Simulated', 'bar'],
                      ['color-primary', 'Simulated, on a day with a pass', 'bar'],
                      ['color-pnl-positive', 'Passed', 'bar'],
                    ]}
                  />
                </div>
              ) : (
                <Skeleton className="h-80 w-full" />
              )}
            </Panel>
            <Panel
              title="Found to Date"
              description="Passed and submitted Alphas adding up, and the best Sharpe found each day"
            >
              {data ? (
                <div className="flex flex-col gap-3">
                  <FoundToDateChart daily={data.daily} />
                  <Legend
                    items={[
                      ['color-pnl-positive', 'Passed to date'],
                      ['color-primary', 'Submitted to date'],
                      ['color-ink-subtle', "Day's best Sharpe", 'dot'],
                      ['color-status-warning', 'Best Sharpe so far'],
                    ]}
                  />
                </div>
              ) : (
                <Skeleton className="h-96 w-full" />
              )}
            </Panel>
          </div>
          <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
            <Breakdown
              title="By Lab"
              description="Which lab turns the allowance into passing Alphas"
              head="Lab"
              rows={data?.labs.map((l) => ({ key: l.lab, name: labName(l.lab), tally: l }))}
            />
            <Breakdown
              title="By Market"
              description="Where the passing Alphas come from"
              head="Market"
              rows={data?.scopes.map((s) => ({
                key: `${s.region}-${s.delay}-${s.universe}`,
                name: [s.region, s.delay == null ? null : `D${s.delay}`, s.universe]
                  .filter(Boolean)
                  .join(' · '),
                tally: s,
              }))}
            />
          </div>
        </>
      )}
    </Page>
  )
}

const sum = (days: CalendarDay[], key: 'simulated' | 'passed') =>
  days.reduce((total, d) => total + d[key], 0)

function change(now: number, before: number): { text: string; tone: Tone } {
  if (before === 0) return { text: now ? 'new this week' : 'none in two weeks', tone: 'muted' }
  const delta = (now - before) / before
  return {
    text:
      delta >= 1
        ? `${fmt.ratio(now / before, 1)}× the week before`
        : `${delta >= 0 ? '+' : ''}${fmt.pct(delta, 0)} on the week before`,
    tone: delta > 0 ? 'profit' : delta < 0 ? 'loss' : 'muted',
  }
}

function Tiles({ data }: { data: ProgressData | undefined }) {
  const w = data?.window
  const span = data
    ? data.days
      ? `last ${data.days} days`
      : `since ${fmt.date(data.firstDay)}`
    : ''
  const simulatedTrend = data && change(data.last7.simulated, data.prev7.simulated)
  const passedTrend = data && change(data.last7.passed, data.prev7.passed)
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-5">
      <Tile
        icon={<FlaskConicalIcon />}
        label="Simulated"
        value={w && fmt.int(w.simulated)}
        hint={
          simulatedTrend && (
            <>
              {span} · <span className={TEXT_TONE[simulatedTrend.tone]}>{simulatedTrend.text}</span>
            </>
          )
        }
      />
      <Tile
        icon={<BadgeCheckIcon />}
        label="Passed Every Check"
        value={w && fmt.int(w.passed)}
        tone={w?.passed ? 'profit' : 'neutral'}
        extra={w && <YieldBar tally={w} />}
        hint={
          w &&
          passedTrend && (
            <>
              <span className="num">{fmt.pct(w.yieldRate, 2)}</span> yield ·{' '}
              <span className="num">{fmt.int(w.pending)}</span> pending ·{' '}
              <span className={TEXT_TONE[passedTrend.tone]}>{passedTrend.text}</span>
            </>
          )
        }
      />
      <Tile
        icon={<AwardIcon />}
        label="Submitted"
        value={w && fmt.int(w.submitted)}
        tone={w?.submitted ? 'profit' : 'neutral'}
        hint={
          data && (
            <>
              <span className="num">{fmt.int(data.allTime.submitted)}</span> all time ·{' '}
              <Link to="/pool/$tab" params={{ tab: 'submittable' }} className={LINK}>
                Submittable
              </Link>
            </>
          )
        }
      />
      <Tile
        icon={<TrendingUpIcon />}
        label="Best Sharpe"
        value={w && fmt.ratio(w.bestSharpe)}
        hint={
          data && (
            <>
              <span className="num">{fmt.ratio(data.last7.bestSharpe)}</span> this week ·{' '}
              <span className="num">{fmt.ratio(data.allTime.bestSharpe)}</span> all time
            </>
          )
        }
      />
      <Tile
        className="sm:col-span-2 lg:col-span-1"
        icon={data?.streak ? <FlameIcon /> : <ActivityIcon />}
        label="Streak"
        value={
          data && (
            <>
              {fmt.int(data.streak)}
              <span className="text-body text-ink-subtle">
                {' '}
                {data.streak === 1 ? 'day' : 'days'}
              </span>
            </>
          )
        }
        tone={data?.streak ? 'warn' : 'neutral'}
        hint={
          data && (
            <>
              <span className="num">{fmt.int(data.activeDays)}</span> active days in the window
              {data.busiestDay && (
                <>
                  {' · '}busiest <span className="num">{fmt.date(data.busiestDay.day)}</span> (
                  <span className="num">{fmt.int(data.busiestDay.simulated)}</span>)
                </>
              )}
            </>
          )
        }
      />
    </div>
  )
}

/** Yield against BRAIN's 0.1% target, the bar full at ten times it. */
function YieldBar({ tally }: { tally: Tally }) {
  const target = 0.001
  return (
    <Bar
      value={tally.yieldRate == null ? 0 : tally.yieldRate / (target * 10)}
      label="Yield against ten times the 0.1% target"
      mark={{ at: 0.1, label: 'The 0.1% yield target' }}
    />
  )
}

function Tile({
  icon,
  label,
  value,
  hint,
  extra,
  tone = 'neutral',
  className = '',
}: {
  icon: ReactNode
  label: string
  value: ReactNode
  hint?: ReactNode
  extra?: ReactNode
  tone?: Tone
  className?: string
}) {
  return (
    <Panel className={className} bodyClassName="flex h-full flex-col justify-between gap-3">
      <div className="flex min-h-5 items-center gap-2">
        <span className="text-ink-subtle [&_svg]:size-3.5">{icon}</span>
        <span className="text-caption font-medium uppercase tracking-wide text-ink-subtle">
          {label}
        </span>
      </div>
      {value == null ? (
        <div className="flex flex-col gap-2">
          <Skeleton className="h-6 w-28" />
          <Skeleton className="h-4 w-40" />
        </div>
      ) : (
        <div className="flex flex-col gap-2">
          <span className={cn('num text-headline font-semibold leading-none', TEXT_TONE[tone])}>
            {value}
          </span>
          {extra}
          {hint && <span className="text-body-compact text-ink-subtle">{hint}</span>}
        </div>
      )}
    </Panel>
  )
}

const MONTH = new Intl.DateTimeFormat('en-US', { month: 'short', timeZone: 'UTC' })
const WEEKDAYS = ['', 'Mon', '', 'Wed', '', 'Fri', '']
const utc = (day: string) => new Date(`${day}T00:00:00Z`)

/** A year of days, a column a week, shaded by how much was simulated (square root, so a quiet
 * day still shows next to the busiest); a ring marks a day that found a pass. */
function Calendar({ days }: { days: CalendarDay[] }) {
  const first = days[0]
  if (!first) return null
  const pad = utc(first.day).getUTCDay()
  const cells: (CalendarDay | null)[] = [...Array.from({ length: pad }, () => null), ...days]
  const weeks: (CalendarDay | null)[][] = []
  for (let i = 0; i < cells.length; i += 7) weeks.push(cells.slice(i, i + 7))
  const most = Math.max(1, ...days.map((d) => d.simulated))
  const level = (n: number) => (n === 0 ? 0 : Math.max(1, Math.ceil(Math.sqrt(n / most) * 10)))
  let lastMonth = -1

  return (
    <div className="flex flex-col gap-3">
      <div className="overflow-x-auto">
        <div className="inline-flex gap-2">
          <div className="grid grid-rows-[1rem_repeat(7,0.75rem)] gap-[3px] text-caption text-ink-tertiary">
            <span />
            {WEEKDAYS.map((d, i) => (
              <span key={i} className="leading-3">
                {d}
              </span>
            ))}
          </div>
          {weeks.map((week, w) => {
            const start = week.find(Boolean)
            const month = start ? utc(start.day).getUTCMonth() : lastMonth
            const label = month !== lastMonth && w > 0 ? MONTH.format(utc(start?.day ?? '')) : ''
            lastMonth = month
            return (
              <div key={w} className="grid grid-rows-[1rem_repeat(7,0.75rem)] gap-[3px]">
                <span className="w-3 overflow-visible whitespace-nowrap text-caption text-ink-tertiary">
                  {label}
                </span>
                {week.map((day, d) =>
                  day ? (
                    <span
                      key={d}
                      title={`${fmt.date(day.day)}: ${fmt.int(day.simulated)} simulated, ${fmt.int(day.passed)} passed`}
                      className={cn(
                        'size-3 rounded-[2px]',
                        level(day.simulated) === 0 && 'bg-surface-3',
                        day.passed > 0 && 'ring-1 ring-primary-hover',
                      )}
                      style={
                        level(day.simulated)
                          ? { background: `var(--color-pyramid-${level(day.simulated)})` }
                          : undefined
                      }
                    />
                  ) : (
                    <span key={d} className="size-3" />
                  ),
                )}
              </div>
            )
          })}
        </div>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-3 text-body-compact text-ink-subtle">
        <span className="flex items-center gap-1.5">
          <span className="size-3 rounded-[2px] bg-surface-3 ring-1 ring-primary-hover" />a day that
          found a pass
        </span>
        <span className="flex items-center gap-1">
          Less
          <span className="size-3 rounded-[2px] bg-surface-3" />
          {[2, 4, 6, 8, 10].map((n) => (
            <span
              key={n}
              className="size-3 rounded-[2px]"
              style={{ background: `var(--color-pyramid-${n})` }}
            />
          ))}
          More
        </span>
      </div>
    </div>
  )
}

function Breakdown({
  title,
  description,
  head,
  rows,
}: {
  title: string
  description: string
  head: string
  rows: { key: string; name: string; tally: Tally }[] | undefined
}) {
  const most = Math.max(1, ...(rows ?? []).map((r) => r.tally.simulated))
  return (
    <Panel title={title} description={description} bodyClassName="p-0">
      {!rows ? (
        <Skeleton className="m-4 h-40" />
      ) : rows.length === 0 ? (
        <Empty title="Nothing in this window">Pick a longer window above.</Empty>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-body-compact">
            <thead className="text-caption uppercase tracking-wide text-ink-subtle">
              <tr className="border-b border-hairline">
                <th className="px-4 py-2 text-left font-medium">{head}</th>
                <th className="px-3 py-2 text-right font-medium">Simulated</th>
                <th className="px-3 py-2 text-right font-medium">Passed</th>
                <th className="px-3 py-2 text-right font-medium">Yield</th>
                <th className="px-3 py-2 text-right font-medium">Submitted</th>
                <th className="px-4 py-2 text-right font-medium">Best Sharpe</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(({ key, name, tally }) => (
                <tr key={key} className="border-b border-hairline-subtle last:border-0">
                  <td className="px-4 py-2">
                    <div className="flex min-w-36 flex-col gap-1">
                      <span className="text-ink">{name}</span>
                      <span className="h-1 overflow-hidden rounded-pill bg-surface-2">
                        <span
                          className="block h-full rounded-pill bg-ink-tertiary"
                          style={{ width: `${(tally.simulated / most) * 100}%` }}
                        />
                      </span>
                    </div>
                  </td>
                  <td className="num px-3 py-2 text-right text-ink-muted">
                    {fmt.int(tally.simulated)}
                  </td>
                  <td
                    className={cn(
                      'num px-3 py-2 text-right',
                      tally.passed ? TEXT_TONE.profit : 'text-ink-subtle',
                    )}
                  >
                    {fmt.int(tally.passed)}
                  </td>
                  <td
                    className={cn(
                      'num px-3 py-2 text-right',
                      (tally.yieldRate ?? 0) >= 0.001 ? TEXT_TONE.profit : 'text-ink-subtle',
                    )}
                  >
                    {fmt.pct(tally.yieldRate, 2)}
                  </td>
                  <td className="num px-3 py-2 text-right text-ink-muted">
                    {fmt.int(tally.submitted)}
                  </td>
                  <td className="num px-4 py-2 text-right text-ink-muted">
                    {fmt.ratio(tally.bestSharpe)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  )
}
