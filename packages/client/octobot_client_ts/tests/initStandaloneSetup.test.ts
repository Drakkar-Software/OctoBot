import { beforeEach, describe, expect, it, vi } from 'vitest'
import { API_PREFIX } from '../src/transport/constants.js'
import {
  InitStandaloneSetupError,
  initStandaloneSetup,
  initStandaloneSetupUrl,
} from '../src/node-api/setup.js'

const fetchMock = vi.fn()
vi.stubGlobal('fetch', fetchMock)

describe('initStandaloneSetupUrl', () => {
  it('uses nodeBaseUrl and /setup/init', () => {
    expect(initStandaloneSetupUrl({ host: 'localhost', port: 8000, secure: false })).toBe(
      `http://localhost:8000${API_PREFIX}/setup/init`,
    )
  })
})

describe('initStandaloneSetup', () => {
  const node = { host: 'localhost', port: 8000, secure: false }

  beforeEach(() => {
    fetchMock.mockReset()
  })

  it('posts standalone init and returns address', async () => {
    fetchMock.mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ address: '0xabc' }),
    })

    const result = await initStandaloneSetup(node, { passphrase: 'hunter2', private_key: '0x01' })
    expect(result.address).toBe('0xabc')
    expect(fetchMock).toHaveBeenCalledWith(
      `http://localhost:8000${API_PREFIX}/setup/init`,
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({
          passphrase: 'hunter2',
          node_type: 'standalone',
          private_key: '0x01',
        }),
      }),
    )
  })

  it('surfaces 409 without parsing body', async () => {
    fetchMock.mockResolvedValue({ ok: false, status: 409 })
    await expect(initStandaloneSetup(node, { passphrase: 'hunter2' })).rejects.toBeInstanceOf(
      InitStandaloneSetupError,
    )
    await expect(initStandaloneSetup(node, { passphrase: 'hunter2' })).rejects.toMatchObject({ httpStatus: 409 })
  })
})