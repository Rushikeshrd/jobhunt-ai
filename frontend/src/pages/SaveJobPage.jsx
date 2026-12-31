import { Bookmark } from 'lucide-react'
import { useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'

import Field from '../components/Field'
import PageHeader from '../components/PageHeader'
import { saveJob } from '../services/api'
import { firstMessage } from '../utils/errors'
import { bookmarkCode, readPage } from '../utils/savedJob'

const FIELDS = [
  { name: 'url', label: 'Job link', type: 'url', required: true, wide: true },
  { name: 'title', label: 'Job title', required: true },
  { name: 'company', label: 'Company', required: true },
  { name: 'location', label: 'Location' },
]
const WORK_MODES = [
  ['', 'Not stated'],
  ['remote', 'Remote'],
  ['hybrid', 'Hybrid'],
  ['onsite', 'On-site'],
]

// React refuses links that run code, so the address is set directly.
const setBookmark = (link) => link?.setAttribute('href', bookmarkCode(window.location.origin))

export default function SaveJobPage() {
  const { hash } = useLocation()
  return (
    <>
      <PageHeader title="Save a job" description="Add a job you found on LinkedIn, Naukri or any other site." />
      {/* The key fills the form again if the bookmark reuses this tab. */}
      <SaveJobForm key={hash} initial={readPage(hash)} />
      <BookmarkHelp />
    </>
  )
}

function SaveJobForm({ initial }) {
  const navigate = useNavigate()
  const [values, setValues] = useState(initial)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const change = (name) => (event) => setValues({ ...values, [name]: event.target.value })

  const submit = async (event) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const job = await saveJob(values)
      navigate(`/jobs/${job.id}`, { replace: true })
    } catch (cause) {
      setError(cause)
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit} className="panel p-5">
      <fieldset disabled={busy} className="grid min-w-0 gap-5 sm:grid-cols-2">
        {FIELDS.map(({ name, label, type = 'text', required, wide }) => (
          <div key={name} className={wide ? 'sm:col-span-2' : ''}>
            <Field label={label} error={firstMessage(error?.details?.[name])}>
              {(control) => (
                <input {...control} type={type} required={required} className="input" value={values[name]} onChange={change(name)} />
              )}
            </Field>
          </div>
        ))}
        <Field label="Work mode">
          {(control) => (
            <select {...control} className="input" value={values.work_mode} onChange={change('work_mode')}>
              {WORK_MODES.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          )}
        </Field>
        <div className="sm:col-span-2">
          <Field
            label="Job description"
            hint="Copy it from the job page. The match score and tailored resume depend on it."
            error={firstMessage(error?.details?.description)}
          >
            {(control) => (
              <textarea
                {...control}
                rows={10}
                maxLength={50000}
                className="input"
                value={values.description}
                onChange={change('description')}
              />
            )}
          </Field>
        </div>
      </fieldset>
      <div className="mt-5 flex flex-wrap items-center gap-3">
        <button type="submit" className="btn btn-primary" disabled={busy}>
          {busy ? 'Saving…' : 'Save job'}
        </button>
        {error && (
          <p role="alert" className="text-sm text-red-700">
            {error.message}
          </p>
        )}
      </div>
    </form>
  )
}

function BookmarkHelp() {
  return (
    <section className="panel mt-6 p-5">
      <h2 className="font-medium">Save with one click</h2>
      <ol className="mt-2 list-decimal space-y-1 pl-5 text-sm text-neutral-600">
        <li>Drag this button to your browser&apos;s bookmarks bar. You only do this once.</li>
        <li>Open a job on LinkedIn or Naukri and select the text of its description.</li>
        <li>Click the bookmark. This form opens with the details filled in. Check them and save.</li>
      </ol>
      <a ref={setBookmark} className="btn mt-4 cursor-grab" onClick={(event) => event.preventDefault()}>
        <Bookmark size={16} aria-hidden="true" />
        Save to JobHunt
      </a>
      <p className="mt-3 text-xs text-neutral-600">
        It takes only the page&apos;s link, its title and the text you selected, and only when you click it. Press Ctrl+Shift+B if
        the bookmarks bar is hidden.
      </p>
    </section>
  )
}
