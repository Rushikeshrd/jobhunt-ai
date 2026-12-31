import { Search } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useLocation } from 'react-router-dom'

import useApi from '../hooks/useApi'
import { findContacts, getJobContacts } from '../services/api'
import { CONTACT_TYPES, linkedinSearchUrl } from '../utils/contacts'
import { firstMessage } from '../utils/errors'
import { formatDate } from '../utils/format'
import CompanyWebsite from './CompanyWebsite'
import ConfirmDialog from './ConfirmDialog'
import ContactForm from './ContactForm'
import ContactItem from './ContactItem'
import ErrorState from './ErrorState'
import Skeleton from './Skeleton'

/** HR and referral contacts at the company behind one job. */
export default function ContactsPanel({ job }) {
  const load = useCallback((signal) => getJobContacts(job.id, signal), [job.id])
  const { data, error, loading, retry, refresh } = useApi(load)
  const { hash, key } = useLocation()
  const section = useRef(null)
  const website = useRef(null)
  const ready = Boolean(data)

  useEffect(() => {
    if (hash === '#contacts' && ready) section.current?.scrollIntoView()
  }, [hash, key, ready])

  return (
    <section ref={section} className="mb-6 scroll-mt-6">
      <h2 className="mb-3 font-medium">Contacts at {job.company}</h2>
      {loading && <Skeleton className="h-48" />}
      {error && <ErrorState error={error} onRetry={retry} />}
      {data && (
        <div className="panel divide-y divide-neutral-200">
          <CompanyWebsite key={data.domain} ref={website} job={job} data={data} onChange={refresh} />
          {CONTACT_TYPES.map((type) => (
            <ContactGroup
              key={type.value}
              type={type}
              job={job}
              data={data}
              onChange={refresh}
              onNeedWebsite={() => website.current.ask()}
            />
          ))}
        </div>
      )}
    </section>
  )
}

function ContactGroup({ type, job, data, onChange, onNeedWebsite }) {
  const [busy, setBusy] = useState(false)
  const [adding, setAdding] = useState(false)
  const [error, setError] = useState(null)
  const [provider, setProvider] = useState('')
  const [outcome, setOutcome] = useState(null)
  const [asked, setAsked] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const contacts = data.contacts.filter((contact) => contact.contact_type === type.value)
  const search = data.searches.find((item) => item.contact_type === type.value)

  const find = async () => {
    if (!data.domain) {
      setAsked(true)
      onNeedWebsite()
      return
    }
    setBusy(true)
    setError(null)
    setOutcome(null)
    try {
      setOutcome(await findContacts(job.id, type.value, provider))
      onChange()
    } catch (cause) {
      setError(firstMessage(cause.details) ?? cause.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="p-5" aria-label={type.title}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 className="text-sm font-medium">{type.title}</h3>
        <div className="flex flex-wrap gap-2">
          {data.providers.length > 1 && (
            <select
              className="input w-auto"
              aria-label={`Provider for ${type.title}`}
              disabled={busy}
              value={provider}
              onChange={(event) => setProvider(event.target.value)}
            >
              <option value="">Automatic</option>
              {data.providers.map((item) => (
                <option key={item.key} value={item.key}>
                  {item.label} only
                </option>
              ))}
            </select>
          )}
          {data.providers.length > 0 && (
            <button
              type="button"
              className={search ? 'btn' : 'btn btn-primary'}
              disabled={busy}
              onClick={() => (contacts.length > 0 && data.domain ? setConfirming(true) : find())}
            >
              <Search size={15} aria-hidden="true" />
              {busy ? 'Searching…' : search ? 'Search again' : type.find}
            </button>
          )}
          <button type="button" className="btn" aria-expanded={adding} onClick={() => setAdding(!adding)}>
            Add manually
          </button>
        </div>
      </div>
      {confirming && (
        <ConfirmDialog
          title="Search for more people?"
          confirmLabel="Search anyway"
          onConfirm={() => {
            setConfirming(false)
            find()
          }}
          onCancel={() => setConfirming(false)}
        >
          You already have {contacts.length} {contacts.length === 1 ? 'contact' : 'contacts'} of this type at {job.company}. A new
          search may use credits.
        </ConfirmDialog>
      )}
      {asked && !data.domain && (
        <p role="status" className="mt-3 text-sm text-amber-900">
          Confirm the company website above, then search.
        </p>
      )}
      {error && (
        <p role="alert" className="mt-3 text-sm text-red-700">
          {error}
        </p>
      )}
      {outcome && (
        <p role="status" className="mt-3 text-sm text-neutral-700">
          {outcome.result_count > 0 && `${outcome.providers.at(-1)} returned ${outcome.result_count}. `}
          {outcome.problems.join(' ')}
        </p>
      )}
      {adding && (
        <ContactForm
          job={job}
          type={type.value}
          onCancel={() => setAdding(false)}
          onSaved={() => {
            setAdding(false)
            onChange()
          }}
        />
      )}
      {contacts.length > 0 ? (
        <ul className="mt-2 divide-y divide-neutral-200">
          {contacts.map((contact) => (
            <ContactItem key={contact.id} jobs={[job]} contact={contact} data={data} onChange={onChange} />
          ))}
        </ul>
      ) : (
        !adding && (
          <p className="mt-2 text-sm text-neutral-600">
            {search ? `${search.providers.join(', ')} found nobody at ${search.domain} on ${formatDate(search.searched_at)}.` : type.empty}{' '}
            <a
              className="text-blue-800 underline"
              href={linkedinSearchUrl(job.company, type.linkedin)}
              target="_blank"
              rel="noopener noreferrer"
            >
              Look on LinkedIn
            </a>{' '}
            and add the person here.
          </p>
        )
      )}
    </section>
  )
}
