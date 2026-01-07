<template>
  <div class="container">
    <!-- 顶部工具栏 (上传与文件列表) -->
    <div class="top-bar">
      <el-upload
        action="#"
        :auto-upload="false"
        :on-change="handleFileChange"
        :show-file-list="false"
        multiple
        accept=".pdf"
      >
        <el-button type="primary" :icon="Plus">上传 PDF 文件</el-button>
      </el-upload>
      
      <div class="file-tags">
        <el-tag 
          v-for="file in fileList" 
          :key="file.id" 
          closable 
          @close="removeFile(file.id)"
          type="info"
        >
          {{ file.name }}
        </el-tag>
      </div>
    </div>

    <div class="main-content">
      <!-- 左侧：文本编辑区域 -->
      <div class="editor-pane">
        <h3>文档编辑区</h3>
        <div
          ref="editorRef"
          class="editor"
          contenteditable="true"
          @contextmenu.prevent="handleContextMenu"
          @click="handleEditorClick"
        >
          <p>这是一个示例文本。请先上传 PDF 文件。</p>
          <p>1. 选中文字 -> 右键 -> 关联 PDF。</p>
          <p>2. 点击生成的蓝色链接，右侧将显示 PDF。</p>
        </div>
      </div>

      <!-- 右侧：PDF 预览区域 -->
      <div class="pdf-pane" v-loading="loading">
        <!-- PDF 顶部工具栏 (新增) -->
        <div class="pdf-header">
          <div class="title-info">
            <span v-if="currentPdfFile" class="pdf-name">
              {{ currentPdfFile.name }} (第 {{ currentPage }} 页)
            </span>
            <span v-else>未选择 PDF</span>
          </div>
          
          <div class="zoom-controls">
            <el-button-group>
              <el-button :icon="ZoomOut" size="small" @click="changeScale(-0.2)" :disabled="!currentPdfFile" />
              <el-button size="small" disabled style="width: 60px">{{ (scale * 100).toFixed(0) }}%</el-button>
              <el-button :icon="ZoomIn" size="small" @click="changeScale(0.2)" :disabled="!currentPdfFile" />
            </el-button-group>
          </div>
        </div>

        <!-- PDF 滚动容器 -->
        <div class="pdf-scroll-container">
          <div class="pdf-canvas-wrapper">
            <canvas ref="pdfCanvas"></canvas>
            <div v-if="!currentPdfFile" class="empty-tip">
              <el-icon :size="40"><Document /></el-icon>
              <p>点击左侧链接预览</p>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 右键菜单与弹窗 -->
    <div
      v-show="menuVisible"
      class="context-menu"
      :style="{ left: menuPos.x + 'px', top: menuPos.y + 'px' }"
    >
      <!-- 情况 B: 选中普通文字时显示 -->
      <div v-if="!isEditMode" class="menu-item" @click="openDialog">
        <el-icon><Link /></el-icon> 关联 PDF 文件与页码
      </div>

      <!-- 情况 A: 选中已存在链接时显示 -->
      <div v-else class="menu-item delete-item" @click="removeAnnotation">
        <el-icon><Delete /></el-icon> 取消标识 (还原文字)
      </div>
    </div>

    <el-dialog
      v-model="dialogVisible"
      title="关联设置"
      width="400px"
      @close="resetSelection"
    >
      <el-form label-position="top">
        <el-form-item label="选择 PDF 文件">
          <el-select 
            v-model="form.selectedFileId" 
            placeholder="请选择文件" 
            style="width: 100%"
            @change="handleFileSelectChange"
          >
            <el-option
              v-for="file in fileList"
              :key="file.id"
              :label="file.name"
              :value="file.id"
            />
          </el-select>
        </el-form-item>
        
        <el-form-item label="选择页码">
          <el-input-number 
            v-model="form.targetPage" 
            :min="1" 
            :max="maxPageForSelected" 
            style="width: 100%"
            :disabled="!form.selectedFileId"
          />
          <div class="tips" v-if="form.selectedFileId">
            该文件共 {{ maxPageForSelected }} 页
          </div>
        </el-form-item>
      </el-form>
      <template #footer>
        <span class="dialog-footer">
          <el-button @click="dialogVisible = false">取消</el-button>
          <el-button type="primary" @click="confirmAnnotation" :disabled="!form.selectedFileId">确定</el-button>
        </span>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, shallowRef, reactive, computed, markRaw } from 'vue';
import { ElMessage } from 'element-plus';
import { Plus, Document, ZoomIn, ZoomOut, Delete, Link } from '@element-plus/icons-vue'; // 引入新图标
import * as pdfjsLib from 'pdfjs-dist';

import PdfWorker from 'pdfjs-dist/build/pdf.worker.min.mjs?url';
pdfjsLib.GlobalWorkerOptions.workerSrc = PdfWorker;

// === 状态定义 ===
const fileList = reactive([]); 
const loading = ref(false);
const pdfCanvas = ref(null);

const currentPdfFile = shallowRef(null);
const currentPage = ref(1);
const scale = ref(1.0); // 新增：默认缩放比例

const menuVisible = ref(false);
const menuPos = ref({ x: 0, y: 0 });
const dialogVisible = ref(false);
let savedRange = null;

const form = reactive({ selectedFileId: '', targetPage: 1 });

const maxPageForSelected = computed(() => {
  const file = fileList.find(f => f.id === form.selectedFileId);
  return file ? file.pageCount : 1;
});

// 新增状态：当前正在编辑/选中的链接节点
const activeLinkNode = shallowRef(null);
// 新增计算属性：判断当前是否处于编辑模式（即右键点在了链接上）
const isEditMode = computed(() => !!activeLinkNode.value);

// === 逻辑方法 ===

const handleFileChange = async (uploadFile) => {
  const rawFile = uploadFile.raw;
  if (rawFile.type !== 'application/pdf') return;
  if (fileList.some(f => f.name === rawFile.name)) {
    ElMessage.warning(`文件 ${rawFile.name} 已存在`);
    return;
  }
  const fileReader = new FileReader();
  fileReader.onload = async () => {
    try {
      const typedarray = new Uint8Array(fileReader.result);
      const loadingTask = pdfjsLib.getDocument(typedarray);
      const pdfDoc = await loadingTask.promise;
      fileList.push({
        id: crypto.randomUUID(),
        name: rawFile.name,
        doc: markRaw(pdfDoc),
        pageCount: pdfDoc.numPages
      });
      ElMessage.success(`添加文件: ${rawFile.name}`);
    } catch (error) {
      console.error(error);
      ElMessage.error(`无法解析 ${rawFile.name}`);
    }
  };
  fileReader.readAsArrayBuffer(rawFile);
};

const removeFile = (id) => {
  const index = fileList.findIndex(f => f.id === id);
  if (index > -1) {
    if (currentPdfFile.value && currentPdfFile.value.id === id) {
      currentPdfFile.value = null;
      if (pdfCanvas.value) {
        const ctx = pdfCanvas.value.getContext('2d');
        ctx.clearRect(0, 0, pdfCanvas.value.width, pdfCanvas.value.height);
        pdfCanvas.value.width = 0; 
        pdfCanvas.value.height = 0;
      }
    }
    fileList.splice(index, 1);
  }
};

const handleContextMenu = (e) => {
  // 1. 先重置状态
  activeLinkNode.value = null;
  savedRange = null;

  // 2. 检测点击目标是否是已存在的链接 (或链接内部)
  // 使用 .closest() 方法向上查找最近的 .pdf-link 元素
  const linkNode = e.target.closest('.pdf-link');

  if (linkNode) {
    // === 情况 A: 右键点在了链接上 -> 准备删除 ===
    activeLinkNode.value = linkNode;
    menuVisible.value = true;
  } else {
    // === 情况 B: 右键点在了普通文字上 -> 准备新建 ===
    const selection = window.getSelection();
    // 必须有选区才显示菜单
    if (selection.toString().length === 0) {
      menuVisible.value = false;
      return;
    }
    if (fileList.length === 0) {
      ElMessage.warning('请先上传至少一个 PDF 文件');
      return;
    }
    savedRange = selection.getRangeAt(0);
    menuVisible.value = true;
  }

  // 设置菜单位置
  menuPos.value = { x: e.clientX, y: e.clientY };
  
  // 监听点击关闭菜单
  document.addEventListener('click', closeMenu);
};

const closeMenu = () => {
  menuVisible.value = false;
  activeLinkNode.value = null;
  document.removeEventListener('click', closeMenu);
};

const openDialog = () => {
  dialogVisible.value = true;
  form.selectedFileId = ''; 
  form.targetPage = 1;
};

const handleFileSelectChange = () => {
  form.targetPage = 1;
};

const confirmAnnotation = () => {
  if (!savedRange || !form.selectedFileId) return;
  const selection = window.getSelection();
  selection.removeAllRanges();
  selection.addRange(savedRange);

  const span = document.createElement('span');
  span.className = 'pdf-link';
  span.setAttribute('data-file-id', form.selectedFileId);
  span.setAttribute('data-pdf-page', form.targetPage);
  span.innerText = savedRange.toString();
  
  const file = fileList.find(f => f.id === form.selectedFileId);
  if (file) {
    span.setAttribute('title', `跳转至: ${file.name} - 第${form.targetPage}页`);
  }

  savedRange.deleteContents();
  savedRange.insertNode(span);
  selection.removeAllRanges();
  dialogVisible.value = false;
  savedRange = null;
  ElMessage.success('已添加关联');
};

const resetSelection = () => {
  savedRange = null;
};

// === 新增：取消标识（删除链接） ===
const removeAnnotation = () => {
  if (activeLinkNode.value) {
    // 获取链接内的纯文本
    const textContent = activeLinkNode.value.innerText;
    
    // 创建一个纯文本节点
    const textNode = document.createTextNode(textContent);
    
    // 使用 replaceWith 将 span 替换为纯文本节点
    activeLinkNode.value.replaceWith(textNode);
    
    // 清理状态
    activeLinkNode.value = null;
    menuVisible.value = false;
    
    ElMessage.success('已取消标识');
  }
};

const handleEditorClick = (e) => {
  const target = e.target;
  if (target.classList.contains('pdf-link')) {
    const fileId = target.getAttribute('data-file-id');
    const pageNum = parseInt(target.getAttribute('data-pdf-page'));
    if (!fileId || !pageNum) return;
    const targetFile = fileList.find(f => f.id === fileId);
    if (targetFile) {
      // 每次点击链接，重置回默认比例（或者你可以选择保持上一次比例）
      // scale.value = 1.0; 
      renderPdfPage(targetFile, pageNum);
    } else {
      ElMessage.error('关联的文件已被删除');
    }
  }
};

// === 新增：缩放控制 ===
const changeScale = (delta) => {
  if (!currentPdfFile.value) return;
  const newScale = scale.value + delta;
  // 限制缩放范围 0.5 - 3.0
  if (newScale >= 0.5 && newScale <= 3.0) {
    scale.value = parseFloat(newScale.toFixed(1));
    renderPdfPage(currentPdfFile.value, currentPage.value);
  }
};

// 修改 renderPdfPage 方法
const renderPdfPage = async (fileObj, pageNum) => {
  if (pageNum > fileObj.pageCount) return;
  
  loading.value = true;
  try {
    currentPdfFile.value = fileObj;
    currentPage.value = pageNum;

    const page = await fileObj.doc.getPage(pageNum);
    
    // === 核心修复开始 ===
    
    // 1. 获取设备像素比 (通常是 1, 1.5, 2, 3)
    // 为了保证清晰度，我们至少使用 2，如果屏幕更高则用屏幕的
    const dpr = window.devicePixelRatio || 1;
    
    // 2. 计算实际渲染的缩放比例
    // 我们希望渲染的像素是：(用户设定的缩放 scale) * (设备像素比 dpr)
    // 这样 Canvas 的像素密度就足够高了
    const renderViewport = page.getViewport({ scale: scale.value * dpr });
    
    // 3. 计算 CSS 显示的尺寸 (这就是用户看到的物理大小)
    // 这里只用 scale.value，不乘 dpr
    const displayViewport = page.getViewport({ scale: scale.value });

    const canvas = pdfCanvas.value;
    const context = canvas.getContext('2d');
    
    // 4. 设置 Canvas 的【绘图缓冲区】尺寸 (大尺寸，高分辨率)
    canvas.width = renderViewport.width;
    canvas.height = renderViewport.height;

    // 5. 设置 Canvas 的【CSS 显示】尺寸 (小尺寸，适配布局)
    canvas.style.width = `${displayViewport.width}px`;
    canvas.style.height = `${displayViewport.height}px`;

    // 6. 渲染上下文缩放
    // 因为 Canvas 变大了 dpr 倍，我们需要让绘制的内容也放大 dpr 倍
    // 注意：pdfjs 的 renderViewport 已经包含了 scale * dpr，
    // 所以通常不需要 context.scale，直接传 renderViewport 即可。
    
    const renderContext = {
      canvasContext: context,
      viewport: renderViewport, // 使用高清的 viewport 进行渲染
      // 可选：开启 transform 以获得更好的文本渲染效果
      enableWebGL: true 
    };
    
    // === 核心修复结束 ===
    
    await page.render(renderContext).promise;
  } catch (err) {
    console.error(err);
    ElMessage.error('渲染失败');
  } finally {
    loading.value = false;
  }
};

</script>

<style scoped>
/* 修复布局：使用 flex:1 和 overflow hidden 组合 */
.container {
  display: flex;
  flex-direction: column;
  height: 90vh; /* 确保有固定高度 */
  padding: 20px;
  box-sizing: border-box;
  overflow: hidden; /* 防止最外层出现滚动条 */
}

.top-bar {
  flex-shrink: 0; /* 防止顶部被压缩 */
  margin-bottom: 15px;
  display: flex;
  align-items: center;
  gap: 15px;
  flex-wrap: wrap;
}

.file-tags {
  display: flex;
  gap: 10px;
}

.main-content {
  display: flex;
  flex: 1; /* 占据剩余空间 */
  gap: 20px;
  min-height: 0; /* 关键：Firefox/Chrome flex容器由于内容过多导致溢出的修复 */
}

/* 左侧编辑器 */
.editor-pane {
  flex: 1;
  display: flex;
  flex-direction: column;
  border: 1px solid #dcdfe6;
  border-radius: 4px;
  background: #fff;
  overflow: hidden; /* 内部滚动 */
}

.editor-pane h3 {
  flex-shrink: 0;
  padding: 10px;
  margin: 0;
  background: #f5f7fa;
  border-bottom: 1px solid #dcdfe6;
  font-size: 14px;
}

.editor {
  flex: 1;
  padding: 20px;
  outline: none;
  overflow-y: auto; /* 文本过多时滚动 */
  line-height: 1.8;
}

/* 右侧 PDF 区域 */
.pdf-pane {
  flex: 1;
  display: flex;
  flex-direction: column;
  border: 1px solid #dcdfe6;
  border-radius: 4px;
  background: #fff;
  overflow: hidden; /* 关键：确保内部子元素滚动条生效 */
}

/* PDF 顶部头：包含标题和缩放按钮 */
.pdf-header {
  flex-shrink: 0;
  padding: 8px 15px;
  background: #f5f7fa;
  border-bottom: 1px solid #dcdfe6;
  display: flex;
  justify-content: space-between;
  align-items: center;
  height: 40px;
}

.pdf-name {
  font-size: 14px;
  font-weight: bold;
  color: #303133;
  /* 文本超长省略 */
  max-width: 200px; 
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  display: inline-block;
  vertical-align: middle;
}

/* PDF 滚动容器：核心修复点 */
.pdf-scroll-container {
  flex: 1;
  overflow: auto; /* 允许出现滚动条 */
  background: #525659;
  position: relative;
  display: flex;
  /* 保证内容少时居中，内容大时靠左开始滚动 */
  align-items: flex-start; 
  justify-content: center;
  padding: 20px;
}

.pdf-canvas-wrapper {
  box-shadow: 0 4px 12px rgba(0,0,0,0.3);
  /* 确保 Canvas 块状显示，避免基线对齐导致的空隙 */
  display: block; 
  background-color: #fff;
}

.empty-tip {
  color: #fff;
  text-align: center;
  margin-top: 50px;
}

/* 链接样式 */
:deep(.pdf-link) {
  color: #409eff;
  cursor: pointer;
  border-bottom: 1px dashed #409eff;
  background-color: rgba(64, 158, 255, 0.1);
  padding: 0 4px;
}
:deep(.pdf-link:hover) {
  background-color: #409eff;
  color: #fff;
}

/* 右键菜单 */
.context-menu {
  position: fixed;
  background: #fff;
  border: 1px solid #e4e7ed;
  box-shadow: 0 2px 12px 0 rgba(0,0,0,0.1);
  border-radius: 4px;
  padding: 5px 0;
  z-index: 2000;
  min-width: 150px;
}
.menu-item {
  padding: 10px 15px;
  font-size: 14px;
  cursor: pointer;
  color: #606266;
  display: flex; /* 让图标和文字对齐 */
  align-items: center;
  gap: 8px;
  transition: background 0.1s;
}

.menu-item:hover {
  background: #ecf5ff;
  color: #409eff;
}

/* 红色删除项样式 */
.delete-item:hover {
  background: #fef0f0;
  color: #f56c6c;
}
</style>