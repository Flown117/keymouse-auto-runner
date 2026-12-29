# 键鼠动作自动执行器（KeyMouseRunner）

一个运行在 Windows 上的可视化键鼠自动化小工具：像搭积木一样添加“等待、输入文本、按键、组合键、鼠标移动/点击/拖拽/滚轮、批量输入”等动作，点击“运行”后程序自动最小化，并按顺序向当前前台窗口发送键盘和鼠标操作。

界面使用 Python 标准库 `tkinter` 构建，**运行时不需要任何第三方 Python 依赖**；打包后的安装版不需要安装 Python。

![主界面](docs/screenshot.png)

## 功能特性

- **可视化动作序列**：在右侧填写参数并添加动作，在左侧上移、下移、删除或清空。
- **完整的键鼠操作**：等待、输入文本、按键、组合键、批量输入、鼠标移动、相对移动、点击、拖拽、滚轮滚动。
- **虚拟键盘点选**：为“按键”动作提供屏幕虚拟键盘，直接点击键帽即可填入键名，无需记忆 `enter`、`f5`、`ctrl` 等写法。
- **屏幕坐标拾取**：鼠标类动作都可以点击“直接获取坐标”，在全屏半透明遮罩上左键选点；右键可撤销、删除或完成。
- **批量数据输入**：支持手动粘贴空格/换行分隔的数据，或从记事本 `.txt` 文件导入数据，每项之间自动按 Tab。
- **运行保护**：运行前可设置延迟；运行期间可从任务栏恢复窗口并点击“停止”，在动作/批量数据项之间安全中断。
- **高 DPI 适配**：界面按系统缩放比例调整，在 125% / 150% / 200% 等显示缩放下保持完整可用。
- **标准 Windows 打包**：提供一键构建脚本、NSIS 安装包、PyInstaller 程序目录以及 GitHub Actions 自动发布工作流。

## 安装与下载

在 GitHub 仓库的 **Releases** 页面下载最新版本：

| 文件 | 说明 |
| --- | --- |
| `KeyMouseRunner_Setup_v1.0.0.exe` | 安装版（推荐）。默认安装到 `%LOCALAPPDATA%\Programs\KeyMouseRunner`，无需管理员权限，会创建开始菜单快捷方式，可选创建桌面快捷方式。安装目录内包含本 README、LICENSE 和 CHANGELOG。 |
| `KeyMouseRunner_v1.0.0_windows_x64.zip` | 便携版。解压后进入 `KeyMouseRunner` 文件夹运行 `KeyMouseRunner.exe`（请保留同目录的 `_internal` 文件夹），不写入注册表，适合放在 U 盘或临时使用。 |
| `SHA256SUMS.txt` | 上述发布文件的 SHA-256 校验值。 |

> 当前构建面向 64 位 Windows 10 / 11。首次运行安装包或程序时，Windows SmartScreen 可能提示“Windows 已保护你的电脑”，请确认文件来源后选择“更多信息 → 仍要运行”。

## 快速开始

1. 打开程序，在右侧“添加动作”中选择动作类型并填写参数。
2. 点击 **添加动作**，动作会出现在左侧“动作序列”中；可以继续添加多个动作并调整顺序。
3. 设置“运行前延迟”（默认 1 秒），给切换目标窗口留出时间。
4. 点击右上角 **运行**。程序会先最小化，延迟后开始向当前前台窗口发送操作。
5. 执行完成后窗口会自动恢复并提示结果。需要中途停止时，从任务栏恢复窗口，点击 **停止**；程序会在当前动作或当前批量数据项完成后中断。

> 程序模拟的是系统级键盘/鼠标输入，执行前请先点击目标窗口使其成为前台窗口，并在执行期间不要移动鼠标或抢焦点。

## 动作说明

| 动作 | 参数 | 说明 |
| --- | --- | --- |
| 等待 | 秒数 | 停顿指定时间，可被“停止”中断。 |
| 输入文本 | 文本、字符间隔（秒） | 向当前窗口逐字输入，支持中文和 Unicode 字符。 |
| 按键 | 键名、次数、间隔（秒） | 按下并释放单个键；可点击“键盘选择”在虚拟键盘中点选。 |
| 组合键 | 按键（用 `+` 或 `,` 分隔） | 同时按下多个键，例如 `ctrl+v`、`ctrl+shift+esc`。 |
| 批量输入（空格分隔，自动 Tab） | 数据、字符间隔、最后一项后按 Tab（0/1） | 按空白字符（空格/换行）切分数据，每项输入完成后按 Tab。 |
| 批量输入（从记事本导入，自动 Tab） | `txt` 文件路径、字符间隔、最后一项后按 Tab（0/1） | 在添加动作时读取文件内容并切分；运行前修改文件不会自动更新，需要重新添加动作。 |
| 鼠标移动到 | X、Y、耗时（秒） | 平滑移动鼠标到指定屏幕坐标。 |
| 鼠标相对移动 | ΔX、ΔY、耗时（秒） | 以当前位置为起点相对移动；坐标拾取时选两个点会自动换算位移。 |
| 鼠标点击 | 按键（left/right/middle）、次数、X、Y | X/Y 留空表示在当前位置点击；支持左键、右键、中键。 |
| 鼠标拖拽 | 起点 X/Y、终点 X/Y、耗时（秒） | 从起点按住并拖动到终点。 |
| 滚轮滚动 | 格数、X、Y | 正数向上滚动，负数向下滚动；X/Y 可选，指定后会先移动到该位置。 |

### 支持的键名

可以使用虚拟键盘，也可以手动填写：`a`–`z`、`0`–`9`、`f1`–`f12`、`enter`、`esc`、`tab`、`space`、`backspace`、`delete`、方向键、`ctrl`、`shift`、`alt`、`win`、`home`、`end`、`pageup`、`pagedown` 以及常见符号键。键名不区分大小写。

## 虚拟键盘

在“按键”动作的“键名”输入框旁点击 **键盘选择**，会弹出屏幕虚拟键盘：

![虚拟键盘](docs/keyboard.png)

点击键帽即可把对应键名填入输入框并关闭窗口；按 `Esc` 或点击“取消”放弃选择。

## 屏幕坐标拾取

所有鼠标类动作下方都有 **直接获取坐标** 按钮。点击后程序会用一层全屏半透明遮罩覆盖当前虚拟桌面：

- **左键**：在鼠标位置添加一个坐标点。
- **右键**：打开菜单，可执行“撤销”“删除指定点/删除最后一点”“完成”“取消”。
- **Esc**：取消本次获取。
- 移动到所需点数后点击“完成”，坐标会自动填入对应字段：
  - 鼠标移动 / 点击 / 滚轮：填入鼠标位置的 `X`、`Y`。
  - 鼠标相对移动：依次选择两个点，自动换算 `ΔX`、`ΔY`。
  - 鼠标拖拽：依次选择起点和终点。

多显示器环境下遮罩会覆盖整个虚拟桌面，支持负数坐标。

## 从源码运行

环境要求：Windows 10/11、Python 3.9 及以上（安装 Python 时勾选 `tcl/tk`，官方安装包默认包含）。

```powershell
python -m pip install -r requirements.txt
python action_runner.py
```

如果不想显示命令行窗口，也可以使用：

```powershell
pythonw action_runner.py
```

源码文件：

- `action_runner.py`：可视化界面、动作编排与执行调度
- `simulate_keyboard.py`：键盘输入模拟（SendInput）
- `simulate_mouse.py`：鼠标移动、点击、拖拽、滚轮（SendInput）

## 构建安装包

构建需要 Windows、Python 3.9+、PyInstaller 和 NSIS 3.x。NSIS 仅用于生成安装包，普通用户运行程序时不依赖 NSIS。

```powershell
# 1. 安装打包工具
python -m pip install -r requirements-dev.txt
winget install --id NSIS.NSIS

# 2. 一键构建
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

构建产物位于 `release/`：

- `release/KeyMouseRunner_Setup_v1.0.0.exe`
- `release/KeyMouseRunner_v1.0.0_windows_x64.zip`
- `release/SHA256SUMS.txt`

也可以指定版本号：

```powershell
.\build.ps1 -Version 1.2.0
```

打包流程会把 `README.md`、`LICENSE`、`CHANGELOG.md` 放到安装目录，并通过 NSIS 创建开始菜单快捷方式和卸载入口。修改版本号时同时更新 `VERSION` 文件（GitHub Actions 会在推送 `v*` 标签时自动读取版本）。

打包采用 PyInstaller 目录模式（`onedir`），发布时请保持 `KeyMouseRunner.exe` 与 `_internal` 文件夹在同一目录，不要单独移动 exe。

## 上传到 GitHub

推荐将“源码仓库”和“安装包文件”分开管理：

1. 将本目录初始化为 Git 仓库并推送到 GitHub（`build/`、`dist/`、`release/` 已在 `.gitignore` 中忽略）。
2. 推送 `v1.0.0` 标签，或在 GitHub 的 **Actions** 页面手动运行 `Build Windows Release` 工作流。
3. 工作流会自动生成安装包、便携包和校验文件，并创建 GitHub Release 附件；也可以在 Releases 页面手动上传 `release/` 下的文件。

示例：

```powershell
git init
git add .
git commit -m "Release v1.0.0"
git branch -M main
git remote add origin https://github.com/<你的用户名>/<仓库名>.git
git push -u origin main
git tag v1.0.0
git push origin v1.0.0
```

## 项目结构

```text
keymouse-auto-runner/
├─ action_runner.py               # 主程序（tkinter 界面）
├─ simulate_keyboard.py           # 键盘模拟模块
├─ simulate_mouse.py              # 鼠标模拟模块
├─ packaging/
│  ├─ app.ico                     # 程序图标
│  ├─ make_icon.py                # 图标生成脚本（需要 Pillow）
│  ├─ setup.nsi                   # NSIS 安装包脚本
│  └─ version_info.template.txt   # Windows 文件版本信息模板
├─ docs/                          # README 截图
├─ .github/workflows/
│  └─ build-release.yml           # 自动构建与发布工作流
├─ build.ps1                      # 本地一键构建脚本
├─ requirements.txt               # 运行时依赖（无第三方包）
├─ requirements-dev.txt           # 打包/图标工具
├─ VERSION                        # 当前版本号
├─ CHANGELOG.md
├─ LICENSE
└─ README.md
```

## 使用说明与限制

- 本工具通过 Windows `SendInput` 模拟输入，目标窗口必须处于前台并拥有键盘焦点；后台窗口不会被输入。
- 目标程序如果以管理员权限运行，普通权限的本工具可能无法向其发送输入（Windows UIPI 限制）；可在需要时以管理员身份运行本工具。
- 部分游戏、远程桌面、虚拟机或带有反作弊/输入过滤的软件可能忽略模拟输入，这属于目标程序自身行为。
- 批量输入按空白字符（空格、换行、Tab）切分，因此单个数据项内不能包含空格；需要输入含空格的整段文本时请使用“输入文本”动作。
- “停止”按钮会在当前动作/批量项完成后生效；较长的文本输入会先完成，再中断后续动作。

## 许可证

本项目使用 MIT License，详见 [LICENSE](LICENSE)。
