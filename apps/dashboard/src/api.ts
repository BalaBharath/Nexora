const API = import.meta.env.VITE_API_BASE ?? 'http://127.0.0.1:8000/api'
export async function api<T=any>(path:string, options:RequestInit={}) : Promise<T> {
  const response=await fetch(`${API}${path}`,options)
  const payload=await response.json().catch(()=>({detail:response.statusText}))
  if(!response.ok) throw new Error(payload.detail ?? `Request failed (${response.status})`)
  return payload as T
}
export const post=(path:string, body:unknown={})=>api(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
