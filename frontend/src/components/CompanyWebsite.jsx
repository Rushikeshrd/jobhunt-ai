import { useImperativeHandle, useRef, useState } from 'react'

import { setCompanyDomain, suggestCompanyDomains } from '../services/api'
import { firstMessage } from '../utils/errors'
import Field from './Field'

/** The user confirms the website, because companies with similar names are easily confused. */
export default function CompanyWebsite({ job, data, onChange, ref }) {
  const searchable = data.providers.length > 0
  const [editing, setEditing] = useState(!data.domain)
  const [value, setValue] = useState(data.domain || data.likely_domain)
  const [suggestions, setSuggestions] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  const run = async (action) => {
    setBusy(true)
    setError(null)
    try {
      await action()
    } catch (cause) {
      setError(firstMessage(cause.details) ?? cause.message)
    } finally {
      setBusy(false)
    }
  }
  const suggest = () => run(async () => setSuggestions(await suggestCompanyDomains(job.id)))
  // Searching without a website asks for it here.
  const input = useRef(null)
  useImperativeHandle(ref, () => ({
    ask() {
      input.current?.focus()
      if (!suggestions && !busy) suggest()
    },
  }))
  const save = (event) => {
    event.preventDefault()
    run(async () => {
      await setCompanyDomain(job.id, value)
      setEditing(false)
      onChange()
    })
  }

  return (
    <div className="p-5 text-sm">
      {!searchable && (
        <p className="mb-4 rounded-md bg-amber-50 px-3 py-2 text-amber-900">
          Contact search is not set up. Add a provider key, such as HUNTER_API_KEY, to .env and restart the backend. You can
          still add contacts yourself.
        </p>
      )}
      {searchable && (
        <p className="mb-3 text-neutral-600">
          Searches use credits from {data.providers.map((provider) => provider.label).join(', then ')}.
          {data.providers.length > 1 && ' The next one is tried when one fails, has no credits left or finds nobody.'}
        </p>
      )}
      {!editing ? (
        <p className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <span>
            Website:{' '}
            <a className="text-blue-800 underline" href={`https://${data.domain}`} target="_blank" rel="noopener noreferrer">
              {data.domain}
            </a>
          </span>
          <button type="button" className="text-neutral-600 underline" onClick={() => setEditing(true)}>
            Change
          </button>
        </p>
      ) : (
        <form onSubmit={save}>
          <div className="flex flex-wrap items-start gap-3">
            <div className="min-w-0 flex-1 basis-64">
              <Field
                label="Company website"
                error={error}
                hint={
                  data.domain
                    ? 'Contacts already saved are kept. Delete any from the wrong company.'
                    : 'Check that it belongs to this employer. Contacts are searched at this address.'
                }
              >
                {(control) => (
                  <input
                    {...control}
                    ref={input}
                    className="input"
                    placeholder="example.com"
                    required
                    value={value}
                    onChange={(event) => setValue(event.target.value)}
                  />
                )}
              </Field>
            </div>
            <div className="flex gap-2 sm:mt-6.5">
              <button type="submit" className="btn btn-primary" disabled={busy}>
                Confirm website
              </button>
              {searchable && (
                <button
                  type="button"
                  className="btn"
                  disabled={busy}
                  onClick={suggest}
                >
                  Suggest
                </button>
              )}
              {data.domain && (
                <button type="button" className="btn" disabled={busy} onClick={() => setEditing(false)}>
                  Cancel
                </button>
              )}
            </div>
          </div>
          {suggestions?.length === 0 && <p className="mt-2 text-neutral-600">No suggestions for this company name.</p>}
          {suggestions?.length > 0 && (
            <ul className="mt-2 flex flex-wrap gap-2" aria-label="Suggested websites">
              {suggestions.map((item) => (
                <li key={item.domain}>
                  <button type="button" className="btn px-2.5 py-1" onClick={() => setValue(item.domain)}>
                    {item.domain} <span className="font-normal text-neutral-600">{item.name}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </form>
      )}
    </div>
  )
}
