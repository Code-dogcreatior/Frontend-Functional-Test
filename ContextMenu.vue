<template>
  <el-dialog
    v-model="visible"
    title="设置测试用例列"
    width="400px"
    :close-on-click-modal="false"
  >
    <div class="dialog-content">
      <p v-if="!isTestCaseCol">确定要将列 <strong>{{ colLabel }}</strong> 设置为测试用例列吗？</p>
      <p v-else>确定要取消列 <strong>{{ colLabel }}</strong> 的测试用例列标识吗？</p>
      <p class="hint" v-if="!isTestCaseCol">注意：只能设置一列为测试用例列</p>
    </div>
    <template #footer>
      <el-button @click="handleCancel">取消</el-button>
      <el-button type="primary" @click="handleConfirm">{{ isTestCaseCol ? '取消标识' : '确定' }}</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { ref, watch } from 'vue'

const props = defineProps({
  modelValue: {
    type: Boolean,
    default: false
  },
  colLabel: {
    type: String,
    default: ''
  },
  isTestCaseCol: {
    type: Boolean,
    default: false
  }
})

const emit = defineEmits(['update:modelValue', 'confirm', 'cancel'])

const visible = ref(false)

watch(() => props.modelValue, (val) => {
  visible.value = val
})

watch(visible, (val) => {
  emit('update:modelValue', val)
})

const handleConfirm = () => {
  emit('confirm')
  visible.value = false
}

const handleCancel = () => {
  visible.value = false
}
</script>

<style scoped>
.dialog-content {
  padding: 20px 0;
}

.dialog-content p {
  margin: 10px 0;
  font-size: 14px;
  color: #606266;
}

.dialog-content strong {
  color: #409eff;
  font-weight: 600;
}

.hint {
  color: #909399;
  font-size: 12px;
  margin-top: 15px;
}
</style>

