import { request } from '../api/client'

const upload = (path, file) => {
  const form = new FormData()
  form.append('file', file)
  return request(path, { method: 'POST', body: form })
}

// ---- seller ----
export const getCatalog = () => request('/seller/catalog')
export const uploadCatalog = (file) => upload('/seller/catalog', file)
export const getSellerOrders = () => request('/seller/orders')
export const orderAction = (id, action) => request(`/seller/orders/${id}/action`, { method: 'POST', body: { action } })
export const getSellerThreads = () => request('/seller/threads')

// ---- buyer ----
export const uploadPurchaseList = (file) => upload('/procurement/lists', file)
export const listPurchaseLists = () => request('/procurement/lists')
export const startRun = (listId, chatSessionId) =>
  request('/procurement/runs', { method: 'POST', body: { list_id: listId, chat_session_id: chatSessionId || null } })
export const listRuns = () => request('/procurement/runs')
export const getRun = (id) => request(`/procurement/runs/${id}`)
export const getBuyerOrders = () => request('/procurement/orders')

// ---- shared ----
export const getThread = (id) => request(`/threads/${id}`)
