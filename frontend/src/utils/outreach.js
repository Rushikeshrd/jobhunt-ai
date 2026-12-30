const STATUSES = {
  draft: { label: 'Draft', className: 'bg-amber-50 text-amber-800' },
  sending: { label: 'Sending', className: 'bg-blue-50 text-blue-800' },
  sent: { label: 'Sent', className: 'bg-green-50 text-green-800' },
  failed: { label: 'Send problem', className: 'bg-red-50 text-red-800' },
}
export const emailStatus = (email) => STATUSES[email.status]
export const kindLabel = (kind) => (kind === 'hr' ? 'HR' : 'Referral')
