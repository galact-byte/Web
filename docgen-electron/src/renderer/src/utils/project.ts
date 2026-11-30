import type { ProjectData, ProjectType } from './history'

export const createProjectData = (type: ProjectType = '等保测评'): ProjectData => ({
  项目类型: type,
  项目编号: '',
  项目名称: '',
  单位名称: '',
  委托单位联系人: '',
  委托单位联系方式: '',
  验证测试方式: '自愿放弃验证测试',
  具体业务名称: type === '安全评估' ? '变电站监控' : '',
  业务影响: type === '安全评估' ? '中断' : '中断、停机等',
  影响后果: type === '安全评估' ? '服务器宕机、系统瘫痪' : '业务中断、服务器宕机等情况',
  系统: type === '安全评估' ? [{ 系统名称: '电力监控系统', 系统级别: '三级' }] : []
})

export const changeProjectType = (project: ProjectData, type: ProjectType): void => {
  const previous = createProjectData(project.项目类型)
  const next = createProjectData(type)
  // 仅切换尚未修改的默认内容，不覆盖用户填写的业务和系统。
  for (const field of ['具体业务名称', '业务影响', '影响后果'] as const) {
    if (!project[field].trim() || project[field] === previous[field]) {
      project[field] = next[field]
    }
  }
  if (project.系统.length === 0 || JSON.stringify(project.系统) === JSON.stringify(previous.系统)) {
    project.系统 = next.系统
  }
  project.项目类型 = type
}
