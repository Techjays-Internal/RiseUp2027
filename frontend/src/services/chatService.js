import { request } from '../api/client'

export function listChats() {
  return request('/chats')
}

export function getStarterSuggestions() {
  return request('/chats/suggestions')
}

/** Start a chat, optionally with files attached. */
export function createChat(datasetIds = [], purchaseListIds = []) {
  return request('/chats', { method: 'POST', body: { dataset_ids: datasetIds, purchase_list_ids: purchaseListIds } })
}

export function getChat(id) {
  return request(`/chats/${id}`)
}

/** Rename and/or replace the attached files. */
export function updateChat(id, { title, datasetIds, purchaseListIds } = {}) {
  const body = {}
  if (title !== undefined) body.title = title
  if (datasetIds !== undefined) body.dataset_ids = datasetIds
  if (purchaseListIds !== undefined) body.purchase_list_ids = purchaseListIds
  return request(`/chats/${id}`, { method: 'PATCH', body })
}

export function deleteChat(id) {
  return request(`/chats/${id}`, { method: 'DELETE' })
}

export function sendChatMessage(id, content) {
  return request(`/chats/${id}/messages`, { method: 'POST', body: { content } })
}
