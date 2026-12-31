import axios from 'axios'

const client = axios.create({ baseURL: '/api', timeout: 15000 })

// Turn every failure into an Error with a readable message and optional field details.
client.interceptors.response.use(
  (response) => response,
  (cause) => {
    if (axios.isCancel(cause)) throw cause
    const apiError = cause.response?.data?.error
    const error = new Error(
      apiError?.message ??
        (cause.code === 'ECONNABORTED'
          ? 'The server took too long to respond.'
          : 'Could not get a response from the backend. Check that it is running.'),
      { cause },
    )
    error.details = apiError?.details ?? null
    error.status = cause.response?.status
    throw error
  },
)

const get = (url) => (signal) => client.get(url, { signal }).then((response) => response.data)

export const getDashboardSummary = get('/dashboard/summary/')
export const getProfile = get('/profile/')

const UPLOAD_TIMEOUT = 60000
// Changing the profile or a resume scores every job again, which is slow just after the server starts.
const MATCH_TIMEOUT = 120000

export const updateProfile = (data) =>
  client.patch('/profile/', data, { timeout: MATCH_TIMEOUT }).then((response) => response.data)

const toFormData = (values) => {
  const form = new FormData()
  for (const [key, value] of Object.entries(values)) form.append(key, value)
  return form
}

export const getResumes = get('/resumes/')
export const getResume = (id, signal) => get(`/resumes/${id}/`)(signal)
export const uploadResume = (values) =>
  client.post('/resumes/', toFormData(values), { timeout: UPLOAD_TIMEOUT }).then((response) => response.data)
export const replaceResumeFile = (id, file) =>
  client
    .put(`/resumes/${id}/file/`, toFormData({ file }), { timeout: UPLOAD_TIMEOUT })
    .then((response) => response.data)
export const updateResume = (id, data) =>
  client.patch(`/resumes/${id}/`, data, { timeout: MATCH_TIMEOUT }).then((response) => response.data)
export const deleteResume = (id) => client.delete(`/resumes/${id}/`, { timeout: MATCH_TIMEOUT })
export const resumeFileUrl = (id) => `/api/resumes/${id}/file/`

const COLLECT_TIMEOUT = 300000 // Large career sites are read a page at a time.

export const getJobs = (params, signal) => client.get('/jobs/', { params, signal }).then((response) => response.data)
export const getJob = (id, signal) => get(`/jobs/${id}/`)(signal)
export const saveJob = (data) => client.post('/jobs/', data).then((response) => response.data)
export const importJobAlerts = () =>
  client.post('/jobs/import-alerts/', null, { timeout: 120000 }).then((response) => response.data)
export const setJobStatus = (id, status) => client.put(`/jobs/${id}/application/`, { status }).then((response) => response.data)
export const removeSavedJob = (id) => client.delete(`/jobs/${id}/application/`)
export const getJobSources = get('/job-sources/')
export const addJobSource = (data) =>
  client.post('/job-sources/', data, { timeout: UPLOAD_TIMEOUT }).then((response) => response.data)
export const updateJobSource = (id, data) =>
  client.patch(`/job-sources/${id}/`, data).then((response) => response.data)
export const deleteJobSource = (id) => client.delete(`/job-sources/${id}/`, { timeout: UPLOAD_TIMEOUT })
export const collectJobSource = (id) =>
  client.post(`/job-sources/${id}/collect/`, null, { timeout: COLLECT_TIMEOUT }).then((response) => response.data)

const AI_TIMEOUT = 120000

export const getAiStatus = get('/ai/status/')
export const getTailoredResumes = (jobId, signal) =>
  client.get('/tailored-resumes/', { params: jobId ? { job: jobId } : {}, signal }).then((response) => response.data)
export const getTailoredResume = (id, signal) => get(`/tailored-resumes/${id}/`)(signal)
export const createTailoredResume = (data) =>
  client.post('/tailored-resumes/', data, { timeout: AI_TIMEOUT }).then((response) => response.data)
export const updateTailoredResume = (id, content) =>
  client.patch(`/tailored-resumes/${id}/`, { content }).then((response) => response.data)
export const finalizeTailoredResume = (id) =>
  client
    .post(`/tailored-resumes/${id}/finalize/`, { confirmed: true }, { timeout: UPLOAD_TIMEOUT })
    .then((response) => response.data)
export const copyTailoredResume = (id) =>
  client.post(`/tailored-resumes/${id}/copy/`).then((response) => response.data)
export const deleteTailoredResume = (id) => client.delete(`/tailored-resumes/${id}/`)
export const tailoredFileUrl = (id, kind) => `/api/tailored-resumes/${id}/file/${kind}/`

const LOOKUP_TIMEOUT = 75000
const CONTACT_TIMEOUT = 180000 // Several providers may be asked in turn.

const post = (url, data, timeout = LOOKUP_TIMEOUT) =>
  client.post(url, data, { timeout }).then((response) => response.data)

export const getJobContacts = (jobId, signal) => get(`/jobs/${jobId}/contacts/`)(signal)
export const addContact = (jobId, data) => post(`/jobs/${jobId}/contacts/`, data)
export const getContactDirectory = get('/contacts/')
export const addDirectoryContact = (data) => post('/contacts/', data)
export const findContacts = (jobId, type, provider) =>
  post(`/jobs/${jobId}/contacts/search/`, { contact_type: type, provider }, CONTACT_TIMEOUT)
export const suggestCompanyDomains = (jobId) =>
  client.get(`/jobs/${jobId}/contacts/domain/`, { timeout: LOOKUP_TIMEOUT }).then((response) => response.data)
export const setCompanyDomain = (jobId, domain) => client.put(`/jobs/${jobId}/contacts/domain/`, { domain })
export const verifyContact = (id) => post(`/contacts/${id}/verify/`, undefined, CONTACT_TIMEOUT)
export const findContactEmail = (id) => post(`/contacts/${id}/find-email/`, undefined, CONTACT_TIMEOUT)
export const markBounced = (id) => post(`/contacts/${id}/bounced/`)
export const undoBounced = (id) => client.delete(`/contacts/${id}/bounced/`)
export const deleteContact = (id) => client.delete(`/contacts/${id}/`)

export const getOutreach = get('/outreach/')
export const getOutreachEmail = (id, signal) => get(`/outreach/${id}/`)(signal)
export const createOutreachEmail = (job, contact) => post('/outreach/', { job, contact })
export const createFollowUp = (id) => post(`/outreach/${id}/follow-up/`)
export const updateOutreachEmail = (id, data) => client.patch(`/outreach/${id}/`, data).then((response) => response.data)
export const deleteOutreachEmail = (id) => client.delete(`/outreach/${id}/`)
export const suggestOutreachBody = (id) =>
  client.post(`/outreach/${id}/suggest/`, null, { timeout: AI_TIMEOUT }).then((response) => response.data)
// Longer than the backend's own limits, so the result is normally known.
export const sendOutreachEmail = (id, updatedAt) =>
  client
    .post(`/outreach/${id}/send/`, { confirmed: true, updated_at: updatedAt }, { timeout: 150000 })
    .then((response) => response.data)

export const getGmailStatus = get('/gmail/')
export const connectGmail = (read = false) => client.post('/gmail/', { read }).then((response) => response.data)
export const sendTestEmail = () => post('/gmail/test/')
export const disconnectGmail = () => client.delete('/gmail/', { timeout: LOOKUP_TIMEOUT }).then((response) => response.data)

export const getApplications = get('/applications/')
export const getApplication = (id, signal) => get(`/applications/${id}/`)(signal)
export const updateApplication = (id, data) => client.patch(`/applications/${id}/`, data).then((response) => response.data)
export const deleteApplication = (id) => client.delete(`/applications/${id}/`)
