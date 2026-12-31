import { APPLICATION_STATUSES } from '../utils/jobs'
import Field from './Field'

const TEXT_FILTERS = [
  { name: 'role', label: 'Job role' },
  { name: 'company', label: 'Company' },
  { name: 'location', label: 'Location' },
]
/** Old jobs are hidden unless the user asks for them. RECENT_DAYS in the backend is the same. */
export const DEFAULT_POSTED = '30'

const CHOICES = [
  {
    name: 'posted_within',
    label: 'Posted',
    options: [
      [DEFAULT_POSTED, 'Last 30 days'],
      ['1', 'Last 24 hours'],
      ['7', 'Last 7 days'],
      ['14', 'Last 14 days'],
      ['90', 'Last 90 days'],
      ['any', 'Any time'],
    ],
  },
  {
    name: 'max_experience',
    label: 'Experience needed',
    options: [
      ['', 'Any'],
      ['1', 'Up to 1 year'],
      ['3', 'Up to 3 years'],
      ['5', 'Up to 5 years'],
      ['8', 'Up to 8 years'],
    ],
  },
  {
    name: 'min_score',
    label: 'Match score',
    options: [
      ['', 'Any'],
      ['50', '50% or more'],
      ['60', '60% or more'],
      ['75', '75% or more'],
    ],
  },
  {
    name: 'work_mode',
    label: 'Work mode',
    options: [
      ['', 'Any'],
      ['remote', 'Remote'],
      ['hybrid', 'Hybrid'],
      ['onsite', 'On-site'],
    ],
  },
  {
    name: 'status',
    label: 'Status',
    options: [['', 'Any'], ['none', 'Not tracked'], ...APPLICATION_STATUSES.map(({ value, label }) => [value, label])],
  },
]
const SORTING = [
  ['match', 'Highest match'],
  ['latest', 'Latest jobs'],
  ['company', 'Company name'],
]

export const FILTER_NAMES = [...TEXT_FILTERS, ...CHOICES, { name: 'source' }].map(({ name }) => name)

/** Choices apply at once; text applies on Enter or Search. `onChange` gets the new values. */
export default function JobFilters({ params, sources, onChange }) {
  const values = Object.fromEntries(params)
  const submit = (event) => {
    event.preventDefault()
    const typed = Object.fromEntries(new FormData(event.currentTarget))
    onChange(typed)
  }

  const select = (name, label, options) => (
    <Field key={name} label={label}>
      {(control) => (
        <select
          {...control}
          name={name}
          className="input"
          value={values[name] ?? options[0][0]}
          onChange={(event) => onChange({ ...Object.fromEntries(new FormData(event.target.form)), [name]: event.target.value })}
        >
          {options.map(([value, text]) => (
            <option key={value} value={value}>
              {text}
            </option>
          ))}
        </select>
      )}
    </Field>
  )

  return (
    <form role="search" aria-label="Filter jobs" onSubmit={submit} className="panel mb-5 p-4">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {TEXT_FILTERS.map(({ name, label }) => (
          <Field key={`${name}:${values[name] ?? ''}`} label={label}>
            {(control) => <input {...control} name={name} type="search" className="input" defaultValue={values[name] ?? ''} />}
          </Field>
        ))}
        {CHOICES.map(({ name, label, options }) => select(name, label, options))}
        {select('source', 'Source', [['', 'All sources'], ...sources.map((source) => [source.id, source.name])])}
        {select('sort', 'Sort by', SORTING)}
      </div>
      <div className="mt-4 flex gap-3">
        <button type="submit" className="btn">
          Search
        </button>
        {FILTER_NAMES.some((name) => values[name]) && (
          <button type="button" className="btn" onClick={() => onChange({ sort: values.sort })}>
            Clear filters
          </button>
        )}
      </div>
    </form>
  )
}
