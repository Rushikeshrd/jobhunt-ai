import { useCallback } from 'react'
import { Link } from 'react-router-dom'

import EmptyState from '../components/EmptyState'
import ErrorState from '../components/ErrorState'
import { DEFAULT_POSTED } from '../components/JobFilters'
import JobRow from '../components/JobRow'
import PageHeader from '../components/PageHeader'
import Skeleton from '../components/Skeleton'
import useApi from '../hooks/useApi'
import { getDashboardSummary, getJobs } from '../services/api'

const METRICS = [
  { key: 'total_jobs', label: 'Jobs collected', to: '/jobs' },
  { key: 'relevant_jobs', label: 'Relevant jobs' },
  { key: 'saved_jobs', label: 'Saved jobs', to: '/applications?status=saved' },
  { key: 'applications_submitted', label: 'Applications submitted', to: '/applications' },
  { key: 'emails_sent', label: 'Outreach emails sent', to: '/outreach' },
]

export default function DashboardPage() {
  const { data, error, loading, retry, refresh } = useApi(getDashboardSummary)

  return (
    <>
      <PageHeader title="Dashboard" />
      {error ? (
        <ErrorState error={error} onRetry={retry} />
      ) : (
        <>
          <dl aria-busy={loading} className="panel mb-6 grid grid-cols-2 gap-y-5 px-5 py-4 sm:grid-cols-3 lg:grid-cols-5">
            {METRICS.map(({ key, label, to }) => (
              <div key={key}>
                <dt className="text-sm text-neutral-600">
                  {to ? (
                    <Link to={to} className="hover:underline">
                      {label}
                    </Link>
                  ) : (
                    label
                  )}
                </dt>
                <dd className="mt-1 text-2xl font-semibold tabular-nums">
                  {loading ? <Skeleton className="h-8 w-12" /> : data[key].toLocaleString()}
                </dd>
                {key === 'relevant_jobs' && data && (
                  <dd className="text-xs text-neutral-600">{data.relevant_threshold}% match or more, last 30 days</dd>
                )}
              </div>
            ))}
          </dl>
          {data?.total_jobs > 0 && <TopMatches threshold={data.relevant_threshold} onStatusChange={refresh} />}
          {data?.total_jobs === 0 && (
            <EmptyState title="No jobs collected yet" action={
                <div className="flex flex-wrap justify-center gap-3">
                  <Link to="/jobs" className="btn btn-primary">Collect jobs</Link>
                  <Link to="/resumes" className="btn">Upload resumes</Link>
                </div>
              }>
              Collect openings from your job sources, and upload your resumes to see how well each job fits.
            </EmptyState>
          )}
        </>
      )}
    </>
  )
}

const TOP_COUNT = 8

/** The best matches the user has not acted on yet. */
function TopMatches({ threshold, onStatusChange }) {
  const load = useCallback((signal) => getJobs({ sort: 'match', min_score: threshold, status: 'none', posted_within: DEFAULT_POSTED }, signal), [threshold])
  const { data, error, loading, retry } = useApi(load)

  return (
    <section>
      <div className="mb-3 flex items-baseline justify-between gap-4">
        <h2 className="font-medium">Best matches to review</h2>
        <Link to="/jobs" className="text-sm text-blue-800 hover:underline">
          View all jobs
        </Link>
      </div>
      {loading && <Skeleton className="h-96" />}
      {error && <ErrorState error={error} onRetry={retry} />}
      {data?.count === 0 && (
        <EmptyState title="No strong matches to review" action={<Link to="/resumes" className="btn">Check my resumes</Link>}>
          Jobs from the last 30 days scoring {threshold}% or more appear here until you save them. Scores need at least one reviewed resume.
        </EmptyState>
      )}
      {data?.count > 0 && (
        <ul className="panel divide-y divide-neutral-200">
          {data.results.slice(0, TOP_COUNT).map((job) => (
            <JobRow key={job.id} job={job} onStatusChange={onStatusChange} />
          ))}
        </ul>
      )}
    </section>
  )
}
