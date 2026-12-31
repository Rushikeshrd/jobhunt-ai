import { Plus } from 'lucide-react'
import { useCallback, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

import CollectJobs from '../components/CollectJobs'
import EmptyState from '../components/EmptyState'
import ErrorState from '../components/ErrorState'
import ImportAlerts from '../components/ImportAlerts'
import JobFilters, { DEFAULT_POSTED, FILTER_NAMES } from '../components/JobFilters'
import JobRow from '../components/JobRow'
import Skeleton from '../components/Skeleton'
import useApi from '../hooks/useApi'
import { getJobs, getJobSources } from '../services/api'

const PAGE_SIZE = 25

export default function JobsPage() {
  const [params, setParams] = useSearchParams()
  const [refresh, setRefresh] = useState(0)
  const sources = useApi(getJobSources)
  const applyFilters = (values) =>
    setParams(
      Object.fromEntries(
        Object.entries(values).filter(
          ([name, value]) => value?.trim() && value !== 'match' && !(name === 'posted_within' && value === DEFAULT_POSTED),
        ),
      ),
    )

  return (
    <>
      <header className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <h1 className="text-xl font-semibold">All Jobs</h1>
        <div className="flex flex-wrap items-start gap-3">
          <Link to="/jobs/new" className="btn">
            <Plus size={16} aria-hidden="true" />
            Save a job
          </Link>
          <ImportAlerts
            onDone={() => {
              sources.refresh()
              setRefresh((n) => n + 1)
            }}
          />
          {sources.data && <CollectJobs sources={sources.data} onDone={() => setRefresh((n) => n + 1)} />}
        </div>
      </header>
      {sources.error && <ErrorState error={sources.error} onRetry={sources.retry} />}
      {sources.data && !sources.data.some((source) => source.collector !== 'manual') && (
        <p className="mb-6 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          You have no job sources yet.{' '}
          <Link to="/settings" className="underline">
            Add one in Settings
          </Link>
          .
        </p>
      )}

      <JobFilters params={params} sources={sources.data ?? []} onChange={applyFilters} />

      {/* The key gives each search its own loading state. */}
      <JobList
        key={`${params}|${refresh}`}
        params={params}
        setParams={setParams}
        filtered={FILTER_NAMES.some((name) => params.get(name))}
      />
    </>
  )
}

function JobList({ params, setParams, filtered }) {
  const query = params.toString()
  const load = useCallback(
    (signal) => {
      const { posted_within: posted = DEFAULT_POSTED, ...rest } = Object.fromEntries(new URLSearchParams(query))
      return getJobs(posted === 'any' ? rest : { ...rest, posted_within: posted }, signal)
    },
    [query],
  )
  const { data, error, loading, retry } = useApi(load)
  const page = Number(params.get('page') ?? 1)

  const goTo = (next) => {
    const updated = new URLSearchParams(params)
    updated.set('page', next)
    setParams(updated)
    window.scrollTo(0, 0)
  }

  if (loading) return <Skeleton className="h-96" />
  if (error) return <ErrorState error={error} onRetry={page > 1 && error.status === 404 ? () => goTo(1) : retry} />
  if (data.count === 0) {
    return filtered ? (
      <EmptyState title="No matching jobs">Remove or widen a filter to see more.</EmptyState>
    ) : (
      <EmptyState title="No recent jobs">
        Use Collect jobs to fetch current openings from your sources, or set Posted to Any time to see older ones.
      </EmptyState>
    )
  }

  const pages = Math.ceil(data.count / PAGE_SIZE)
  return (
    <>
      <p className="mb-2 text-sm text-neutral-600">
        {data.count.toLocaleString()} open {data.count === 1 ? 'job' : 'jobs'}
      </p>
      {data.results.every((job) => !job.match) && (
        <p className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          These jobs have no match scores. Upload a resume and save it as reviewed in{' '}
          <Link to="/resumes" className="underline">
            My Resumes
          </Link>
          .
        </p>
      )}
      <ul className="panel divide-y divide-neutral-200">
        {data.results.map((job) => (
          <JobRow key={job.id} job={job} />
        ))}
      </ul>
      {pages > 1 && (
        <nav aria-label="Pages" className="mt-4 flex items-center justify-between text-sm">
          <button type="button" className="btn" disabled={!data.previous} onClick={() => goTo(page - 1)}>
            Previous
          </button>
          <span>
            Page {page} of {pages}
          </span>
          <button type="button" className="btn" disabled={!data.next} onClick={() => goTo(page + 1)}>
            Next
          </button>
        </nav>
      )}
    </>
  )
}
