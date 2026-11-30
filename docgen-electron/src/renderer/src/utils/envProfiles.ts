export interface EnvValues {
  CLIENT_COMPANY: string
  EVAL_CONTACT: string
  EVAL_PHONE: string
}

export interface EnvProfile extends EnvValues {
  name: string
}

const validText = (value: unknown): value is string =>
  typeof value === 'string' && !/[\r\n\0]/.test(value)

export const readEnvValues = (data: unknown): EnvValues => {
  if (!data || typeof data !== 'object' || Array.isArray(data)) throw new Error('环境变量格式错误')
  const source = data as Record<string, unknown>
  const result: EnvValues = { CLIENT_COMPANY: '', EVAL_CONTACT: '', EVAL_PHONE: '' }
  for (const key of Object.keys(result) as (keyof EnvValues)[]) {
    const value = source[key] ?? ''
    if (!validText(value)) throw new Error('单位、联系人和电话必须为单行文本')
    result[key] = value.trim()
  }
  return result
}

const profileName = (name: unknown): string => {
  if (!validText(name) || !name.trim()) throw new Error('请输入有效的人员配置名称')
  return name.trim()
}

export const parseEnvProfiles = (data: unknown): EnvProfile[] => {
  if (data === null) return []
  if (!Array.isArray(data)) throw new Error('人员配置格式错误')
  const names = new Set<string>()
  return data.map((item) => {
    const name = profileName(item?.name)
    if (names.has(name)) throw new Error('人员配置名称重复')
    names.add(name)
    return { name, ...readEnvValues(item) }
  })
}

export const upsertEnvProfile = (
  profiles: EnvProfile[], name: string, values: unknown
): EnvProfile[] => {
  const profile = { name: profileName(name), ...readEnvValues(values) }
  return profiles.some((item) => item.name === profile.name)
    ? profiles.map((item) => item.name === profile.name ? profile : item)
    : [...profiles, profile]
}
