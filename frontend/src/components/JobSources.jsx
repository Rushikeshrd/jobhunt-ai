import { Pencil, Plus } from 'lucide-react'
import { useState } from 'react'

import useApi from '../hooks/useApi'
import { addJobSource, getJobSources, updateJobSource } from '../services/api'
import { firstMessage } from '../utils/errors'
import { formatDateTime } from '../utils/format'
import ErrorState from './ErrorState'
import Field from './Field'
import Skeleton from './Skeleton'
import TagInput from './TagInput'

const TYPES = [
  { value: 'greenhouse', label: 'Greenhouse company board', address: 'job-boards.greenhouse.io/' },
  { value: 'lever', label: 'Lever company board', address: 'jobs.lever.co/' },
  { value: 'himalayas', label: 'Himalayas remote job search' },
]
const EMPTY_BOARD = { company: '', board: '', title_keywords: [], locations: [] }
const EMPTY_SEARCH = { queries: [], country: '', title_keywords: [], locations: [] }

export default function JobSources() {
  const { data, error, loading, retry } = useApi(getJobSources)
  const [editing, setEditing] = useState(null) // null, 'new' or a source id

  const handleSaved = () => {
    setEditing(null)
    retry()
  }

  return (
    <section className="mt-10">
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold">Job sources</h2>
          <p className="mt-1 text-sm text-neutral-600">Where job openings are collected from.</p>
        </div>
        {editing !== 'new' && (
          <button type="button" className="btn" onClick={() => setEditing('new')}>
            <Plus size={16} aria-hidden="true" />
            Add source
          </button>
        )}
      </div>
      {editing === 'new' && <SourceForm onSaved={handleSaved} onCancel={() => setEditing(null)} />}
      {loading && <Skeleton className="h-40" />}
      {error && <ErrorState error={error} onRetry={retry} />}
      {data?.length === 0 && <p className="panel p-5 text-sm text-neutral-600">No sources yet.</p>}
      {data?.length > 0 && (
        <ul className="panel divide-y divide-neutral-200">
          {data.map((source) => (
            <li key={source.id} className="px-5 py-4">
              {editing === source.id ? (
                <SourceForm source={source} onSaved={handleSaved} onCancel={() => setEditing(null)} />
              ) : (
                <SourceRow source={source} onEdit={() => setEditing(source.id)} onChanged={retry} />
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

function SourceRow({ source, onEdit, onChanged }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  const toggle = async () => {
    setBusy(true)
    setError(null)
    try {
      await updateJobSource(source.id, { is_active: !source.is_active })
      onChanged()
    } catch (cause) {
      setError(cause.message)
      setBusy(false)
    }
  }

  return (
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div className="min-w-0 flex-1 basis-64">
        <p className="font-medium">
          {source.name}
          {!source.is_active && <span className="ml-2 text-sm font-normal text-neutral-600">Paused</span>}
        </p>
        <p className="text-sm text-neutral-600">
          {source.name !== source.collector_label && `${source.collector_label} · `}
          {source.active_jobs} open {source.active_jobs === 1 ? 'job' : 'jobs'} ·{' '}
          {source.last_succeeded_at ? `Collected ${formatDateTime(source.last_succeeded_at)}` : 'Not collected yet'}
        </p>
        {(error || source.last_error) && <p className="mt-1 text-sm text-red-700">{error || source.last_error}</p>}
      </div>
      <div className="flex gap-2">
        <button type="button" className="btn" aria-label={`Edit ${source.name}`} title="Edit" onClick={onEdit}>
          <Pencil size={15} aria-hidden="true" />
        </button>
        <button type="button" className="btn" disabled={busy} aria-label={`${source.is_active ? 'Pause' : 'Resume'} ${source.name}`} onClick={toggle}>
          {source.is_active ? 'Pause' : 'Resume'}
        </button>
      </div>
    </div>
  )
}

function SourceForm({ source, onSaved, onCancel }) {
  const [collector, setCollector] = useState(source?.collector ?? 'greenhouse')
  const [config, setConfig] = useState({
    ...((source?.collector ?? 'greenhouse') === 'himalayas' ? EMPTY_SEARCH : EMPTY_BOARD),
    ...source?.config,
  })
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState(null)
  const type = TYPES.find(({ value }) => value === collector)

  const changeType = (value) => {
    setCollector(value)
    setConfig(value === 'himalayas' ? EMPTY_SEARCH : EMPTY_BOARD)
    setError(null)
  }

  const handleSubmit = async (event) => {
    event.preventDefault()
    setSaving(true)
    setError(null)
    try {
      await (source ? updateJobSource(source.id, { config }) : addJobSource({ collector, config }))
      onSaved()
    } catch (cause) {
      setError(cause)
      setSaving(false)
    }
  }

  const field = (name, label, { tags, hint, ...input } = {}) => (
    <Field key={name} label={label} hint={hint} error={firstMessage(error?.details?.config?.[name])}>
      {(control) =>
        tags ? (
          <TagInput {...control} value={config[name]} onChange={(value) => setConfig((c) => ({ ...c, [name]: value }))} />
        ) : (
          <input
            {...control}
            {...input}
            className="input disabled:bg-neutral-100"
            value={config[name]}
            onChange={(event) => setConfig((c) => ({ ...c, [name]: event.target.value }))}
          />
        )
      }
    </Field>
  )

  return (
    <form onSubmit={handleSubmit} noValidate className={source ? '' : 'panel mb-4 p-5'}>
      <h3 className="mb-4 font-medium">{source ? `Edit ${source.name}` : 'Add a job source'}</h3>
      <fieldset disabled={saving} className="grid min-w-0 gap-5 sm:grid-cols-2">
        {!source && (
          <div className="sm:col-span-2">
            <Field label="Type">
              {(control) => (
                <select {...control} className="input" value={collector} onChange={(event) => changeType(event.target.value)}>
                  {TYPES.map(({ value, label }) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              )}
            </Field>
          </div>
        )}
        {collector === 'himalayas' ? (
          <>
            {field('queries', 'Search for', { tags: true, hint: 'Up to 5 searches, such as python developer.' })}
            {field('country', 'Country code', { maxLength: 2, hint: 'Two capital letters, such as IN. Empty means any country.' })}
          </>
        ) : (
          <>
            {field('company', 'Company name')}
            {field('board', 'Board name', { disabled: Boolean(source), hint: `The part after ${type.address} in the board's address.` })}
          </>
        )}
        {field('title_keywords', 'Keep titles containing', { tags: true, hint: 'Any of these words. Empty keeps all.' })}
        {field('locations', 'Keep locations containing', { tags: true, hint: 'Any of these words. Empty keeps all.' })}
      </fieldset>
      <div className="mt-5 flex flex-wrap items-center gap-3">
        <button type="submit" className="btn btn-primary" disabled={saving}>
          {saving ? 'Checking…' : source ? 'Save source' : 'Add source'}
        </button>
        <button type="button" className="btn" disabled={saving} onClick={onCancel}>
          Cancel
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
