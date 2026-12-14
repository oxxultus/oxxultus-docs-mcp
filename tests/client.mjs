import { Client } from '@modelcontextprotocol/sdk/client/index.js'
import { StdioClientTransport } from '@modelcontextprotocol/sdk/client/stdio.js'
import { fileURLToPath } from 'node:url'
import { setTimeout as delay } from 'node:timers/promises'
import assert from 'node:assert/strict'
export async function client(t3 = false) {
  const c = new Client({ name: 'oxxultus-diagnostics', version: '1.0' })
  await c.connect(
    new StdioClientTransport({
      command: process.execPath,
      args: [fileURLToPath(new URL('../server.mjs', import.meta.url)), ...(t3 ? ['--t3'] : [])],
      stderr: 'ignore',
    }),
  )
  const call = async (name, args = {}) => {
    const r = await c.callTool({ name, arguments: args }, undefined, { timeout: 120000 })
    assert(!r.isError, name + ' ' + String(r.content?.[0]?.text).slice(0, 220))
    return r
  }
  return { c, call }
}
export async function until(read, match) {
  for (let i = 0; i < 240; i++) {
    const result = await read()
    if (match(result)) return result
    await delay(500)
  }
  throw Error('Preview timeout')
}
