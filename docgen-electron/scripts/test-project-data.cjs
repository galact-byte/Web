// 通过现有 TypeScript 编译器加载公共数据接口，不增加测试依赖。
const fs = require('node:fs')
const path = require('node:path')
const Module = require('node:module')
const ts = require('typescript')
const { test } = require('node:test')
const assert = require('node:assert/strict')

function loadTypeScript(relative) {
  const filename = path.resolve(__dirname, '../src/renderer/src/utils', relative)
  const compiled = ts.transpileModule(fs.readFileSync(filename, 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS }
  }).outputText
  const loaded = new Module(filename, module)
  loaded.filename = filename
  loaded.paths = module.paths
  loaded._compile(compiled, filename)
  return loaded.exports
}

const { createProjectData, changeProjectType } = loadTypeScript('project.ts')
const { isSingleHistoryEntry } = loadTypeScript('history.ts')

test('安评新项目具有可直接生成的系统和业务默认值', () => {
  const project = createProjectData('安全评估')
  assert.equal(project.项目名称, '')
  assert.equal(project.单位名称, '')
  assert.equal(project.具体业务名称, '变电站监控')
  assert.equal(project.业务影响, '中断')
  assert.equal(project.影响后果, '服务器宕机、系统瘫痪')
  assert.deepEqual(project.系统, [{ 系统名称: '电力监控系统', 系统级别: '三级' }])
  assert.notEqual(project.系统, createProjectData('安全评估').系统)
})

test('类型切换更新默认值，并保留用户已填写的内容', () => {
  const project = createProjectData()
  changeProjectType(project, '安全评估')
  assert.equal(project.具体业务名称, '变电站监控')
  assert.equal(project.系统[0].系统名称, '电力监控系统')
  changeProjectType(project, '等保测评')
  assert.equal(project.业务影响, '中断、停机等')
  assert.deepEqual(project.系统, [])
  project.具体业务名称 = '自定义业务'
  project.系统 = [{ 系统名称: '自定义系统', 系统级别: '二级' }]
  changeProjectType(project, '安全评估')
  assert.equal(project.具体业务名称, '自定义业务')
  assert.equal(project.系统[0].系统名称, '自定义系统')
})

test('无项目名称的单位历史和旧版项目历史均可读取', () => {
  assert.equal(isSingleHistoryEntry({ data: { 单位名称: '示例单位', 项目名称: '' } }), true)
  assert.equal(isSingleHistoryEntry({ data: { 项目名称: '旧项目' } }), true)
  assert.equal(isSingleHistoryEntry({ data: { 单位名称: '  ', 项目名称: '' } }), false)
  assert.equal(isSingleHistoryEntry({ mode: 'multi', data: { projects: [] } }), false)
})
