<template>
  <div class="ocr-test">
    <h2>OCR 文字识别</h2>

    <div class="upload-area">
      <input
        type="file"
        ref="fileInput"
        accept="image/*"
        @change="handleFileSelect"
      />
      <button @click="uploadAndProcess" :disabled="!selectedFile || isProcessing">
        {{ isProcessing ? '处理中...' : '上传并识别' }}
      </button>
    </div>

    <div v-if="result" class="result-area">
      <h3>识别结果：</h3>
      <div class="result-text">{{ result }}</div>
    </div>

    <div v-if="error" class="error-area">
      <p style="color: red;">错误：{{ error }}</p>
    </div>
  </div>
</template>

<script>
export default {
  name: 'OcrTest',
  data() {
    return {
      selectedFile: null,
      isProcessing: false,
      result: null,
      error: null
    }
  },
  methods: {
    handleFileSelect(event) {
      this.selectedFile = event.target.files[0]
      this.result = null
      this.error = null
    },

    async uploadAndProcess() {
      if (!this.selectedFile) {
        this.error = '请选择一个图片文件'
        return
      }

      this.isProcessing = true
      this.error = null

      try {
        const formData = new FormData()
        formData.append('image', this.selectedFile)

        const response = await fetch('http://localhost:5000/api/ocr', {
          method: 'POST',
          body: formData
        })

        if (!response.ok) {
          throw new Error(`HTTP error! status: ${response.status}`)
        }

        const data = await response.json()

        if (data.success) {
          this.result = data.text || '未识别到文字'
        } else {
          this.error = data.error || 'OCR 识别失败'
        }
      } catch (err) {
        this.error = err.message || '处理失败'
      } finally {
        this.isProcessing = false
      }
    }
  }
}
</script>

<style scoped>
.ocr-test {
  padding: 20px;
  max-width: 800px;
  margin: 0 auto;
}

.upload-area {
  margin-bottom: 20px;
  padding: 20px;
  border: 2px dashed #ccc;
  border-radius: 8px;
  text-align: center;
}

.upload-area input[type="file"] {
  margin-bottom: 10px;
  display: block;
  margin-left: auto;
  margin-right: auto;
}

.upload-area button {
  padding: 10px 20px;
  background-color: #007bff;
  color: white;
  border: none;
  border-radius: 4px;
  cursor: pointer;
  font-size: 16px;
}

.upload-area button:disabled {
  background-color: #ccc;
  cursor: not-allowed;
}

.result-area {
  margin-top: 20px;
  padding: 15px;
  background-color: #f8f9fa;
  border-radius: 8px;
}

.result-text {
  white-space: pre-wrap;
  font-family: monospace;
  font-size: 14px;
  line-height: 1.5;
}

.error-area {
  margin-top: 20px;
  padding: 15px;
  background-color: #f8d7da;
  border: 1px solid #f5c6cb;
  border-radius: 8px;
  color: #721c24;
}
</style>
