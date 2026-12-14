import { join } from 'node:path'
import { mkdirSync, writeFileSync, mkdtempSync } from 'node:fs'
import { windows, root } from '../platform.mjs'
const command = join(root, 'runtime', 'bin', windows ? 'node.exe' : 'node')
const entry = join(root, 'server.mjs')
const name = 'oxxultus-docs-standalone'
const folder = join(root, 'connection-examples')
mkdirSync(folder, { recursive: true })
const destination = mkdtempSync(join(folder, 'local-'))
const save = (name, text) =>
  writeFileSync(join(destination, name), text + '\n', { encoding: 'utf8', flag: 'wx' })
for (const [client, extra] of [
  ['t3', ['--t3']],
  ['desktop', []],
]) {
  const args = [entry, ...extra]
  save(client + '.json', JSON.stringify({ mcpServers: { [name]: { command, args } } }, null, 2))
}
save(
  'codex.toml',
  [
    '[mcp_servers.' + name + ']',
    'command = ' + JSON.stringify(command),
    'args = ' + JSON.stringify([entry]),
    'tool_timeout_sec = 180',
  ].join('\n'),
)
console.log('Example configuration files only. Existing connections unchanged.\n' + destination)
