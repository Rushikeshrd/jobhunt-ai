import { Plus } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'

import ContactForm from '../components/ContactForm'
import ContactItem from '../components/ContactItem'
import EmptyState from '../components/EmptyState'
import ErrorState from '../components/ErrorState'
import Field from '../components/Field'
import PageHeader from '../components/PageHeader'
import Skeleton from '../components/Skeleton'
import useApi from '../hooks/useApi'
import { getContactDirectory } from '../services/api'
import { CONTACT_TYPES } from '../utils/contacts'

/** Everyone the user has saved, so a company is not searched twice. */
export default function ContactsPage() {
  const { data, error, loading, retry, refresh } = useApi(getContactDirectory)
  const [adding, setAdding] = useState(false)
  const [search, setSearch] = useState('')
  const [type, setType] = useState('')

  const words = search.toLowerCase().split(/\s+/).filter(Boolean)
  const matches = (company, contact) => {
    const text = [company.name, contact.name, contact.designation, contact.email].join(' ').toLowerCase()
    return (!type || contact.contact_type === type) && words.every((word) => text.includes(word))
  }
  const visible = (data?.companies ?? [])
    .map((company) => ({ ...company, shown: company.contacts.filter((contact) => matches(company, contact)) }))
    .filter((company) => company.shown.length > 0)

  return (
    <>
      <PageHeader title="Contacts" description="HR and employees you have saved. Each one is available on every job at their company." />
      {loading && <Skeleton className="h-64" />}
      {error && <ErrorState error={error} onRetry={retry} />}
      {data && (
        <div className="mb-6">
          <button type="button" className="btn btn-primary" aria-expanded={adding} onClick={() => setAdding(!adding)}>
            <Plus size={15} aria-hidden="true" />
            Add contact
          </button>
          {adding && (
            <ContactForm
              companyNames={data.company_names}
              onCancel={() => setAdding(false)}
              onSaved={() => {
                setAdding(false)
                refresh()
              }}
            />
          )}
        </div>
      )}
      {data?.companies.length === 0 && (
        <EmptyState title="No contacts yet" action={<Link className="btn" to="/jobs">Go to All Jobs</Link>}>
          People you find or add on a job page appear here. You can also add someone you already know.
        </EmptyState>
      )}
      {data?.companies.length > 0 && (
        <>
          <div className="mb-4 grid gap-4 sm:grid-cols-[1fr_16rem]">
            <Field label="Search">
              {(control) => (
                <input
                  {...control}
                  type="search"
                  className="input"
                  placeholder="Company, name, job title or email"
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                />
              )}
            </Field>
            <Field label="Type">
              {(control) => (
                <select {...control} className="input" value={type} onChange={(event) => setType(event.target.value)}>
                  <option value="">All</option>
                  {CONTACT_TYPES.map(({ value, title }) => (
                    <option key={value} value={value}>
                      {title}
                    </option>
                  ))}
                </select>
              )}
            </Field>
          </div>
          {visible.length === 0 && <p className="panel p-5 text-sm text-neutral-600">No saved contact matches.</p>}
          {visible.map((company) => (
            <CompanyContacts key={company.id} company={company} providers={data.providers} onChange={refresh} />
          ))}
        </>
      )}
    </>
  )
}

function CompanyContacts({ company, providers, onChange }) {
  const { jobs } = company
  return (
    <section className="panel mb-4 p-5" aria-label={company.name}>
      <h2 className="font-medium">{company.name}</h2>
      <p className="mt-0.5 text-sm text-neutral-600">
        {jobs.length > 0
          ? `${jobs.length} ${jobs.length === 1 ? 'job' : 'jobs'} to write about`
          : 'The app has no jobs from this company yet. Emails are written about a job, so you can write once one is collected.'}
      </p>
      {CONTACT_TYPES.map(({ value, title }) => {
        const people = company.shown.filter((contact) => contact.contact_type === value)
        return (
          people.length > 0 && (
            <div key={value} className="mt-4">
              <h3 className="text-sm font-medium text-neutral-600">{title}</h3>
              <ul className="divide-y divide-neutral-200">
                {people.map((contact) => (
                  <ContactItem
                    key={contact.id}
                    jobs={jobs}
                    contact={contact}
                    data={{ providers, domain: company.domain }}
                    onChange={onChange}
                  />
                ))}
              </ul>
            </div>
          )
        )
      })}
    </section>
  )
}
