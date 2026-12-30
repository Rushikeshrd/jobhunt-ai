import { Link, useSearchParams } from 'react-router-dom'

import EmptyState from '../components/EmptyState'
import ErrorState from '../components/ErrorState'
import JobStatusSelect from '../components/JobStatusSelect'
import PageHeader from '../components/PageHeader'
import Skeleton from '../components/Skeleton'
import useApi from '../hooks/useApi'
import { getApplications } from '../services/api'
import { formatDate, formatDateTime } from '../utils/format'
import { APPLICATION_STATUSES, statusLabel } from '../utils/jobs'

export default function ApplicationsPage() {
  const { data, error, loading, retry, refresh } = useApi(getApplications)
  const [params, setParams] = useSearchParams()
  const chosen = params.get('status') ?? ''

  if (loading || error || !data.length) {
    return (
      <>
        <PageHeader title="Applications" />
        {loading && <Skeleton className="h-64" />}
        {error && <ErrorState error={error} onRetry={retry} />}
        {data && (
          <EmptyState title="No applications yet" action={<Link className="btn" to="/jobs">Go to All Jobs</Link>}>
            Save a job or set its status, and it will be tracked here.
          </EmptyState>
        )}
      </>
    )
  }

  const count = (status) => data.filter((item) => item.status === status).length
  const tabs = [{ value: '', label: 'All' }, ...APPLICATION_STATUSES.filter(({ value }) => count(value) || value === chosen)]
  const visible = data.filter((item) => !chosen || item.status === chosen)

  return (
    <>
      <PageHeader title="Applications" description="Every job you are tracking, most recently updated first." />
      <div className="mb-4 flex flex-wrap gap-2" role="group" aria-label="Filter by status">
        {tabs.map(({ value, label }) => (
          <button
            key={value}
            type="button"
            aria-pressed={value === chosen}
            className={`btn ${value === chosen ? 'border-blue-700 bg-blue-50 hover:bg-blue-50' : ''}`}
            onClick={() => setParams(value ? { status: value } : {})}
          >
            {label} <span className="text-neutral-600 tabular-nums">{value ? count(value) : data.length}</span>
          </button>
        ))}
      </div>
      {visible.length === 0 && <p className="panel p-5 text-sm text-neutral-600">No jobs are marked {statusLabel(chosen)}.</p>}
      {visible.length > 0 && (
        <ul className="panel divide-y divide-neutral-200">
          {visible.map((item) => (
            <ApplicationRow key={item.id} item={item} onChange={refresh} />
          ))}
        </ul>
      )}
    </>
  )
}

function ApplicationRow({ item, onChange }) {
  const facts = [
    item.applied_at && `Applied ${formatDate(item.applied_at)}`,
    item.resume && `Resume: ${item.resume.label}`,
    item.contact && `Contact: ${item.contact.name}`,
  ].filter(Boolean)
  return (
    <li className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3 px-5 py-4">
      <div className="min-w-0 flex-1 basis-72">
        <Link to={`/applications/${item.id}`} className="font-medium break-words text-blue-800 hover:underline">
          {item.job.title}
        </Link>
        <p className="text-sm">{item.job.company}</p>
        {facts.length > 0 && <p className="mt-0.5 text-sm break-words text-neutral-600">{facts.join(' · ')}</p>}
        {item.notes && <p className="mt-1 line-clamp-2 text-sm break-words">{item.notes}</p>}
        <p className="mt-1 text-xs text-neutral-600">
          Updated {formatDateTime(item.updated_at)}
          {!item.job.is_active && ' · Job no longer listed'}
        </p>
      </div>
      <div className="w-52">
        <JobStatusSelect
          key={item.status}
          job={{ id: item.job.id, application_status: item.status }}
          label={`Status of ${item.job.title} at ${item.job.company}`}
          onChange={onChange}
        />
      </div>
    </li>
  )
}
