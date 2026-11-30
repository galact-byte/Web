const fs = require('node:fs')
const path = require('node:path')
const Module = require('node:module')
const ts = require('typescript')
const { test } = require('node:test')
const assert = require('node:assert/strict')

const filename = path.resolve(__dirname, '../src/renderer/src/utils/envProfiles.ts')
const loaded = new Module(filename, module)
loaded.filename = filename
loaded.paths = module.paths
loaded._compile(ts.transpileModule(fs.readFileSync(filename, 'utf8'), {
  compilerOptions: { module: ts.ModuleKind.CommonJS }
}).outputText, filename)
const { readEnvValues, parseEnvProfiles, upsertEnvProfile } = loaded.exports
const alice = { CLIENT_COMPANY: '示例测评公司', EVAL_CONTACT: '联系人甲', EVAL_PHONE: '00000000001' }
const bob = { ...alice, EVAL_CONTACT: '联系人乙', EVAL_PHONE: '00000000002' }

test('既有环境变量可读取，只保留生成器使用的字段', () => {
  assert.deepEqual(readEnvValues({ ...alice, OTHER: 'ignored' }), alice)
  assert.deepEqual(readEnvValues({}), { CLIENT_COMPANY: '', EVAL_CONTACT: '', EVAL_PHONE: '' })
  assert.deepEqual(parseEnvProfiles(null), [])
})

test('人员配置按名称新增和更新，不修改其他人员或原始列表', () => {
  const original = [{ name: '甲', ...alice }]
  const next = upsertEnvProfile(original, ' 乙 ', bob)
  assert.deepEqual(next, [{ name: '甲', ...alice }, { name: '乙', ...bob }])
  const updated = upsertEnvProfile(next, '甲', { ...alice, EVAL_PHONE: '00000000003' })
  assert.equal(updated.length, 2)
  assert.equal(updated[0].EVAL_PHONE, '00000000003')
  assert.deepEqual(updated[1], { name: '乙', ...bob })
  assert.equal(original[0].EVAL_PHONE, '00000000001')
  assert.deepEqual(readEnvValues(next[1]), bob)
})

test('配置可往返 JSON，空值可保留且各人员独立', () => {
  const profiles = upsertEnvProfile([{ name: '甲', ...alice }], '乙', {})
  const restored = parseEnvProfiles(JSON.parse(JSON.stringify(profiles)))
  assert.equal(restored[0].EVAL_CONTACT, '联系人甲')
  assert.equal(restored[1].EVAL_CONTACT, '')
  const values = readEnvValues(restored[0])
  values.EVAL_CONTACT = '已修改'
  assert.equal(restored[0].EVAL_CONTACT, '联系人甲')
})

test('损坏或重名的配置须报错，不得静默覆盖或丢弃', () => {
  for (const value of [{}, 'bad', [null], [{ name: '' }], [{ name: '甲', EVAL_PHONE: 123 }],
    [{ name: '甲', ...alice }, { name: '甲', ...bob }]]) {
    assert.throws(() => parseEnvProfiles(value))
  }
  assert.throws(() => upsertEnvProfile([], '  ', alice))
})

test('环境变量不能借换行注入额外配置项', () => {
  for (const value of ['甲\nCLIENT_COMPANY=invalid', '甲\r乙', '甲\0乙']) {
    assert.throws(() => readEnvValues({ ...alice, EVAL_CONTACT: value }))
    assert.throws(() => upsertEnvProfile([], value, alice))
  }
})
