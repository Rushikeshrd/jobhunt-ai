export const formatDate = (value) => new Date(value).toLocaleDateString(undefined, { dateStyle: 'medium' })
export const formatDateTime = (value) =>
  new Date(value).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
