# ncm2mp3

将 `.ncm` 格式文件转换为标准 `.mp3` / `.flac` 文件，并保留歌曲元数据（标题、艺术家、专辑、封面图片）。

## 项目结构

```
ncm2mp3/
├── input/          # 将 .ncm 文件放在这里
├── output/         # 转换后的文件输出到这里
├── ncm2mp3.py
├── requirements.txt
└── README.md
```

## 安装依赖

```bash
pip install -r requirements.txt
```

## 使用方法

```bash
# 最简单的用法：将 .ncm 文件放入 input/ 目录，直接运行
python ncm2mp3.py

# 转换单个文件（输出到 output/ 目录）
python ncm2mp3.py song.ncm

# 批量转换多个文件
python ncm2mp3.py song1.ncm song2.ncm song3.ncm

# 转换指定目录下所有 .ncm 文件
python ncm2mp3.py -d /path/to/ncm/

# 递归搜索子目录
python ncm2mp3.py -d /path/to/ncm/ -r

# 指定输出目录
python ncm2mp3.py song.ncm -o /path/to/output/
```

## 输出格式

程序会根据 NCM 文件内的元数据自动判断输出格式（MP3 或 FLAC）。

## 常见问题

### 拷贝到 U 盘 / 播放器后出现 `._xxx.mp3` 错误文件

macOS 将文件拷贝到 FAT32 / exFAT 格式的 U 盘时，会自动生成 `._` 开头的隐藏文件（Apple Double 文件，用于存储 macOS 扩展属性）。这些文件在 Finder 中不可见，但车机或其他非 macOS 设备会扫描到它们并尝试播放，导致报错。

**拷贝完成后，在终端执行以下命令清理：**

```bash
# 方法一：使用 macOS 自带的 dot_clean 合并并删除 ._ 文件
dot_clean /Volumes/你的U盘名称

# 方法二：手动删除所有 ._ 文件和 .DS_Store
find /Volumes/你的U盘名称 -maxdepth 1 -name "._*" -delete
find /Volumes/你的U盘名称 -maxdepth 1 -name ".DS_Store" -delete
```

## 免责声明

本程序仅供个人学习和研究使用，请勿用于商业用途。使用本程序所产生的一切后果由使用者自行承担，作者不承担任何责任。请尊重音乐版权，支持正版音乐。
