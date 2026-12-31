import { Link, Route, Routes } from 'react-router-dom'

import EmptyState from './components/EmptyState'
import AppLayout from './layouts/AppLayout'
import ApplicationPage from './pages/ApplicationPage'
import ApplicationsPage from './pages/ApplicationsPage'
import ContactsPage from './pages/ContactsPage'
import DashboardPage from './pages/DashboardPage'
import JobDetailPage from './pages/JobDetailPage'
import JobsPage from './pages/JobsPage'
import OutreachEmailPage from './pages/OutreachEmailPage'
import OutreachPage from './pages/OutreachPage'
import ResumeDetailPage from './pages/ResumeDetailPage'
import ResumesPage from './pages/ResumesPage'
import SaveJobPage from './pages/SaveJobPage'
import SettingsPage from './pages/SettingsPage'
import TailoredResumePage from './pages/TailoredResumePage'

export default function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<DashboardPage />} />
        <Route path="jobs" element={<JobsPage />} />
        <Route path="jobs/new" element={<SaveJobPage />} />
        <Route path="jobs/:id" element={<JobDetailPage />} />
        <Route path="resumes" element={<ResumesPage />} />
        <Route path="resumes/:id" element={<ResumeDetailPage />} />
        <Route path="tailored/:id" element={<TailoredResumePage />} />
        <Route path="applications" element={<ApplicationsPage />} />
        <Route path="applications/:id" element={<ApplicationPage />} />
        <Route path="contacts" element={<ContactsPage />} />
        <Route path="outreach" element={<OutreachPage />} />
        <Route path="outreach/:id" element={<OutreachEmailPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route
          path="*"
          element={
            <EmptyState title="Page not found" action={<Link className="btn" to="/">Go to dashboard</Link>}>
              This address does not match any page.
            </EmptyState>
          }
        />
      </Route>
    </Routes>
  )
}
