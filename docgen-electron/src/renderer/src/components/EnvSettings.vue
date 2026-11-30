<template>
  <div class="env-settings">
    <div class="page-header">
      <div class="title-group">
        <h2>环境变量</h2>
        <p class="subtitle">配置全局通用的委托测评单位与联系信息</p>
      </div>
      <div class="actions">
        <el-button type="danger" plain @click="deleteProfile" :disabled="loading || saving || !selectedProfile">删除人员</el-button>
        <el-button type="primary" @click="saveEnv()" :loading="saving" :disabled="loading">
          <el-icon class="el-icon--left"><Check /></el-icon>
          保存配置
        </el-button>
      </div>
    </div>

    <el-card class="settings-card" shadow="hover">
      <template #header>
        <div class="card-header">
          <span>全局占位符变量</span>
        </div>
      </template>

      <el-alert
        v-if="showTips"
        title="选择人员配置后立即应用；点击右侧 ＋ 添加人员，修改后请保存配置"
        type="info"
        show-icon
        :closable="false"
        style="margin-bottom: 20px"
      />

      <el-form label-width="140px" :disabled="loading || saving">
        <el-form-item label="人员配置">
          <div class="profile-picker">
            <el-select :model-value="selectedProfile" filterable placeholder="选择已保存的人员配置" :disabled="!profilesReady || profiles.length === 0" @change="selectProfile">
              <el-option v-for="profile in profiles" :key="profile.name" :label="profile.name" :value="profile.name" />
            </el-select>
            <el-button type="primary" plain :icon="Plus" aria-label="添加人员" title="添加人员" :disabled="!profilesReady" @click="openProfileDialog" />
          </div>
        </el-form-item>
        <el-form-item label="委托测评单位名称">
          <el-input v-model="envVars.CLIENT_COMPANY" placeholder="例如：xxx公司" clearable />
        </el-form-item>

        <el-form-item label="测评联系人">
          <el-input v-model="envVars.EVAL_CONTACT" placeholder="例如：张三" clearable />
        </el-form-item>

        <el-form-item label="联系电话">
          <el-input v-model="envVars.EVAL_PHONE" placeholder="例如：138xxxxxxxx" clearable />
        </el-form-item>
      </el-form>

      <div v-if="showTips" class="tips-box">
        <p><strong>使用说明：</strong></p>
        <ul>
          <li>这些变量会在文档生成时自动替换对应的占位符</li>
          <li>配置保存后会立即写入 <code>.env</code> 并对后续所有文档生成生效</li>
          <li>点击人员配置右侧的 ＋，在弹框中填写并保存，下次从下拉框选择即可切换</li>
          <li>删除人员仅移除备选配置，不会清空当前生效的环境变量</li>
        </ul>
      </div>
    </el-card>

    <el-dialog v-model="profileDialogVisible" title="添加人员" width="520px" :show-close="!saving" :close-on-click-modal="false" :close-on-press-escape="!saving">
      <el-form label-width="140px" :disabled="saving" @submit.prevent="saveProfile">
        <el-form-item label="委托测评单位名称">
          <el-input v-model="profileDraft.CLIENT_COMPANY" placeholder="例如：xxx公司" clearable />
        </el-form-item>
        <el-form-item label="测评联系人">
          <el-input v-model="profileDraft.EVAL_CONTACT" placeholder="例如：张三" clearable />
        </el-form-item>
        <el-form-item label="联系电话">
          <el-input v-model="profileDraft.EVAL_PHONE" placeholder="例如：138xxxxxxxx" clearable />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button :disabled="saving" @click="profileDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveProfile">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Check, Plus } from '@element-plus/icons-vue'
import { useSettings } from '../composables/useSettings'
import { readEnvValues, parseEnvProfiles, upsertEnvProfile, type EnvProfile } from '../utils/envProfiles'

const { showTips, notify } = useSettings()
const PROFILE_STORAGE_KEY = 'docgen-env-profiles'
const envVars = ref(readEnvValues({}))
const appliedValues = ref(readEnvValues({}))
const profiles = ref<EnvProfile[]>([])
const selectedProfile = ref('')
const profilesReady = ref(false)
const loading = ref(true)
const saving = ref(false)
const profileDialogVisible = ref(false)
const profileDraft = ref(readEnvValues({}))
const isCancelled = (e: unknown) => e === 'cancel' || e === 'close'

const persistProfiles = (next: EnvProfile[]) => {
  localStorage.setItem(PROFILE_STORAGE_KEY, JSON.stringify(next))
  profiles.value = next
}

const saveEnv = async (name = selectedProfile.value, source: unknown = envVars.value) => {
  saving.value = true
  let envSaved = false
  try {
    const values = readEnvValues(source)
    const next = name ? upsertEnvProfile(profiles.value, name, values) : null
    const result = await window.api.saveEnv(values)
    if (!result.success) throw new Error(result.message || '无法写入 .env')
    envSaved = true
    envVars.value = { ...values }
    appliedValues.value = { ...values }
    if (next) {
      persistProfiles(next)
      selectedProfile.value = name.trim()
    }
    notify('success', name ? '人员配置已保存并应用' : '环境变量保存成功')
    return true
  } catch (e) {
    if (envSaved) selectedProfile.value = ''
    ElMessage.error((envSaved ? '环境变量已保存，但人员配置保存失败: ' : '保存失败: ') + e)
    return false
  } finally {
    saving.value = false
  }
}

const openProfileDialog = () => {
  profileDraft.value = { CLIENT_COMPANY: envVars.value.CLIENT_COMPANY, EVAL_CONTACT: '', EVAL_PHONE: '' }
  profileDialogVisible.value = true
}

const saveProfile = async () => {
  if (saving.value) return
  saving.value = true
  try {
    const values = readEnvValues(profileDraft.value)
    const name = values.EVAL_CONTACT || values.CLIENT_COMPANY || values.EVAL_PHONE
    if (!name) throw new Error('请至少填写一项人员信息')
    if (profiles.value.some((p) => p.name === name)) {
      await ElMessageBox.confirm(`将更新「${name}」的配置，是否继续？`, '覆盖人员配置', {
        confirmButtonText: '更新', cancelButtonText: '取消', type: 'warning'
      })
    }
    if (await saveEnv(name, values)) profileDialogVisible.value = false
  } catch (e) {
    if (!isCancelled(e)) ElMessage.error('添加失败: ' + e)
  } finally {
    saving.value = false
  }
}

const selectProfile = async (name: string) => {
  if (name === selectedProfile.value) return
  const profile = profiles.value.find((p) => p.name === name)
  if (!profile) return
  saving.value = true
  try {
    if (JSON.stringify(envVars.value) !== JSON.stringify(appliedValues.value)) {
      await ElMessageBox.confirm('当前修改尚未保存，切换人员将替换这些修改。', '切换人员配置', {
        confirmButtonText: '切换', cancelButtonText: '取消', type: 'warning'
      })
    }
    const values = readEnvValues(profile)
    const result = await window.api.saveEnv(values)
    if (!result.success) throw new Error(result.message || '无法写入 .env')
    envVars.value = { ...values }
    appliedValues.value = { ...values }
    selectedProfile.value = name
    notify('success', '人员配置已切换并应用')
  } catch (e) {
    if (!isCancelled(e)) ElMessage.error('切换失败，当前配置未改变: ' + e)
  } finally {
    saving.value = false
  }
}

const deleteProfile = async () => {
  saving.value = true
  try {
    await ElMessageBox.confirm(`删除「${selectedProfile.value}」的备选配置？当前环境变量将保留。`, '删除人员配置', {
      confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning'
    })
    persistProfiles(profiles.value.filter((p) => p.name !== selectedProfile.value))
    selectedProfile.value = ''
    notify('success', '人员配置已删除，当前环境变量保持不变')
  } catch (e) {
    if (!isCancelled(e)) ElMessage.error('删除失败: ' + e)
  } finally {
    saving.value = false
  }
}

onMounted(async () => {
  try {
    profiles.value = parseEnvProfiles(JSON.parse(localStorage.getItem(PROFILE_STORAGE_KEY) || 'null'))
    profilesReady.value = true
  } catch (e) {
    ElMessage.error('人员配置读取失败，原数据未覆盖: ' + e)
  }
  try {
    const result = await window.api.loadEnv()
    if (result.success && result.data) {
      envVars.value = readEnvValues(result.data)
      appliedValues.value = { ...envVars.value }
      selectedProfile.value = profiles.value.find((p) =>
        JSON.stringify(readEnvValues(p)) === JSON.stringify(envVars.value))?.name || ''
    }
  } catch (e) {
    ElMessage.error('加载环境变量失败: ' + e)
  } finally {
    loading.value = false
  }
})
</script>

<style scoped>
.env-settings {
  max-width: 880px;
}

.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 18px;
  flex-wrap: wrap;
  gap: 12px;
}

.title-group h2 {
  font-size: 20px;
  color: var(--text-main, #1f2937);
  margin-bottom: 4px;
}

.subtitle {
  font-size: 13px;
  color: var(--el-text-color-secondary);
  margin: 0;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-weight: 600;
  font-size: 16px;
}

.settings-card {
  border-radius: 12px;
}

.profile-picker {
  display: flex;
  gap: 8px;
  width: 100%;
}

.profile-picker .el-select {
  flex: 1;
  min-width: 0;
}

.tips-box {
  margin-top: 24px;
  padding: 16px;
  background: var(--el-fill-color-light);
  border-radius: 8px;
  font-size: 14px;
  color: var(--el-text-color-regular);
}

.tips-box p {
  margin: 0 0 8px 0;
  font-weight: 500;
}

.tips-box ul {
  margin: 0;
  padding-left: 20px;
}

.tips-box li {
  margin-bottom: 6px;
}
</style>
