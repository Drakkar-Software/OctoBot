import type { NodeEndpoint } from '../transport/urls.js'
import { nodeBaseUrl } from '../transport/urls.js'
import { nodeAuthRequest, type NodeCredentials } from '../transport/rest.js'

/** A node's own copy of the wallet it runs on. `seed` is only set when that
 *  wallet was created from a mnemonic; a node set up from a raw key has the
 *  private key alone. Declared here rather than imported from
 *  `@drakkar.software/octobot-protocol` because the node's setup routes are
 *  not part of its generated model set. */
export type NodeWalletExport = {
  address: string
  private_key: string
  seed?: string | null
}

/** `GET /api/v1/setup/wallet/export` — the wallet behind the credentials being
 *  presented. Only a node paired by an older QR needs this: that code carried a
 *  password rather than the wallet, so the wallet had to be fetched. A current
 *  pairing code is read offline and never reaches here.
 *
 *  `NodeHttpError` statuses worth telling apart: 401 (wrong password, or the
 *  node has no wallet for that address), 403 (asking for someone else's wallet
 *  without being the admin), 503 (node not configured yet). */
export async function fetchNodeWalletExport(
  node: NodeEndpoint,
  credentials: NodeCredentials,
  options: { signal?: AbortSignal; fetch?: typeof fetch } = {},
): Promise<NodeWalletExport> {
  return nodeAuthRequest<NodeWalletExport>(node, credentials, '/setup/wallet/export', options)
}

export type InitStandaloneSetupInput = {
  passphrase: string
  private_key?: string
  name?: string
}

export type InitStandaloneSetupSuccess = {
  address: string
}

export class InitStandaloneSetupError extends Error {
  readonly httpStatus: number

  constructor(httpStatus: number, detail?: string) {
    super(detail ?? `setup init failed (${httpStatus})`)
    this.name = 'InitStandaloneSetupError'
    this.httpStatus = httpStatus
  }
}

export function initStandaloneSetupUrl(node: NodeEndpoint): string {
  return `${nodeBaseUrl(node)}/setup/init`
}

/** `POST /api/v1/setup/init` for standalone node setup (409 = already initialized). */
export async function initStandaloneSetup(
  node: NodeEndpoint,
  input: InitStandaloneSetupInput,
  options?: { signal?: AbortSignal; fetch?: typeof fetch },
): Promise<InitStandaloneSetupSuccess> {
  const fetchImpl = options?.fetch ?? fetch
  const res = await fetchImpl(initStandaloneSetupUrl(node), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      passphrase: input.passphrase,
      node_type: 'standalone',
      ...(input.private_key != null ? { private_key: input.private_key } : {}),
      ...(input.name != null ? { name: input.name } : {}),
    }),
    signal: options?.signal,
  })

  if (res.status === 409) throw new InitStandaloneSetupError(409)
  if (!res.ok) throw new InitStandaloneSetupError(res.status)

  const body = (await res.json()) as InitStandaloneSetupSuccess
  if (!body?.address) throw new InitStandaloneSetupError(res.status, 'missing address in init response')
  return body
}