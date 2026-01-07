import os
import fitz  # PyMuPDF
from service.PPOCR_api import GetOcrApi

# --- 配置区 ---
INPUT_FILE = os.path.abspath("test.pdf")       # 输入文件
OUTPUT_FILE = os.path.abspath("test_ocr_full.pdf") # 输出文件
FONT_PATH = os.path.abspath("simhei.ttf")      # 字体路径
ZOOM_FACTOR = 2  # 缩放系数 (2=2倍图, 3=3倍图，越高越清晰但也越慢)

# 全局关闭调试框
DEBUG_DRAW_BOX = False 

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ocr_exe_path = os.path.normpath(os.path.join(BASE_DIR, 'PaddleOCR', 'PaddleOCR-json.exe'))

def run_full_pdf_ocr():
    # 1. 基础检查
    if not os.path.exists(INPUT_FILE):
        print(f"错误: 找不到输入文件 {INPUT_FILE}")
        return
    if not os.path.exists(FONT_PATH):
        print(f"错误: 找不到字体文件 {FONT_PATH}")
        return

    # 2. 初始化 OCR 引擎 (只启动一次，循环使用)
    print(f"正在启动 OCR 引擎...")
    ocr_api = GetOcrApi(ocr_exe_path)

    src_doc = None
    dst_doc = None

    try:
        src_doc = fitz.open(INPUT_FILE)
        dst_doc = fitz.open() # 创建一个空的输出 PDF
        
        total_pages = len(src_doc)
        print(f"文档共有 {total_pages} 页，开始处理...")

        # --- 循环处理每一页 ---
        for page_index, src_page in enumerate(src_doc):
            print(f"\n>>> 正在处理第 {page_index + 1} / {total_pages} 页...")
            
            rect = src_page.rect
            temp_img = os.path.abspath(f"temp_ocr_{page_index}.png")

            try:
                # --- A. 渲染图片 ---
                # matrix 控制分辨率，alpha=False 生成不透明图片(稍微快点)
                pix = src_page.get_pixmap(matrix=fitz.Matrix(ZOOM_FACTOR, ZOOM_FACTOR), alpha=False)
                pix.save(temp_img)

                # --- B. 调用 OCR ---
                result = ocr_api.run(temp_img)

                # --- C. 创建新页面并构建 ---
                new_page = dst_doc.new_page(width=rect.width, height=rect.height)
                
                # 1. 插入底图 (原样保留视觉效果)
                new_page.insert_image(rect, pixmap=pix)

                # 2. 处理 OCR 结果
                if result.get('code') == 100:
                    data = result.get('data', [])
                    print(f"    识别到 {len(data)} 行文本，正在写入...")
                    
                    tw = fitz.TextWriter(rect)
                    user_font = fitz.Font(fontfile=FONT_PATH)
                    
                    for item in data:
                        text = item.get('text', '').strip()
                        box = item.get('box', [])
                        
                        if not text or len(box) != 4:
                            continue

                        # 坐标转换
                        x0 = min(box[0][0], box[3][0]) / ZOOM_FACTOR
                        # y0 = min(box[0][1], box[1][1]) / ZOOM_FACTOR # y0暂时用不到，只要高度
                        x1 = max(box[1][0], box[2][0]) / ZOOM_FACTOR
                        y1 = max(box[2][1], box[3][1]) / ZOOM_FACTOR
                        
                        # 计算字号和基线
                        box_height = y1 - (min(box[0][1], box[1][1]) / ZOOM_FACTOR)
                        fontsize = box_height 
                        baseline_y = y1 

                        try:
                            # 写入缓冲区
                            tw.append((x0, baseline_y), text, font=user_font, fontsize=fontsize)
                        except Exception as w_err:
                            print(f"    [忽略] 写入异常: {w_err}")

                    # 3. 统一写入隐形文字
                    tw.write_text(new_page, render_mode=3)
                
                else:
                    print(f"    [提示] 本页 OCR 未识别到内容或出错: {result.get('msg')}")

            except Exception as page_err:
                print(f"    [错误] 处理第 {page_index+1} 页时发生异常: {page_err}")
            
            finally:
                # 每一页处理完后，立即删除临时图片，节省空间
                if os.path.exists(temp_img):
                    try: os.remove(temp_img)
                    except: pass

        # --- 循环结束，保存文件 ---
        print("\n正在保存最终 PDF...")
        # garbage=4: 彻底清理未使用的对象, deflate=True: 压缩流
        dst_doc.save(OUTPUT_FILE, garbage=4, deflate=True)
        print(f"全部完成！输出文件: {OUTPUT_FILE}")

    except Exception as e:
        print(f"致命错误: {e}")
    finally:
        if 'ocr_api' in locals():
            pass
        if src_doc: src_doc.close()
        if dst_doc: dst_doc.close()

if __name__ == '__main__':
    run_full_pdf_ocr()